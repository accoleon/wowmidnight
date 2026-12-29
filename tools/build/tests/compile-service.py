#!/usr/bin/env python3
"""compile-service.py's own rules, without a container or a compiler: what it builds ahead, who gets the next job, what it
forgets. The service runs as this user beside a fake compile-tree.sh, which holds one job for as long as the tree's file
`work` says; compile-slot, compile-clone.sh, git and inotify are the real ones.

Usage: tools/build/tests/compile-service.py
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1]
FAKE = r'''#!/usr/bin/env bash
# SRC BUILD OUT UID:GID
echo "building $1"
[ ! -e "$1/src/broken" ] || { echo "error: broken"; exit 1; }
n="$(cat "$1/src/jobs" 2>/dev/null || echo 1)"
for i in $(seq "$n"); do
    "$CCACHE_PREFIX" /bin/sh -c "echo \"\$(date +%s%N) $COMPILE_TREE\" >> '$LOG'; exec sleep $(cat "$1/src/work" 2>/dev/null || echo 0.05)" &
    printf '# /src/src/a%s.cpp\ncache_miss\n' "$i" >> "$CCACHE_STATSLOG"
done
wait
printf '# /src/src/b.cpp\ndirect_cache_hit\n' >> "$CCACHE_STATSLOG"
'''
passed = 0


def ok(what, cond, detail=""):
    global passed
    if not cond:
        print(f"FAIL  {what} {detail}\n--- service\n{(T / 'service.log').read_text()}")
        sys.exit(1)
    passed += 1
    print(f"PASS  {passed} {what}")


def git(*args, cwd):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.hooksPath=/dev/null", *args], cwd=cwd,
                          check=True, capture_output=True, text=True).stdout.strip()


def call(**req):
    s = socket.socket(socket.AF_UNIX)
    s.connect(str(ROOT / "compiler.sock"))
    f = s.makefile("rw")
    f.write(json.dumps(req) + "\n")
    f.flush()
    out = [json.loads(line) for line in f]
    return out[-1], [o["line"] for o in out[:-1]]


def builds(tree, kind=None):
    p = ROOT / "builds.jsonl"
    rows = [json.loads(line) for line in p.read_text().splitlines()] if p.exists() else []
    return [r for r in rows if r["tree"] == tree and kind in (None, r["kind"])]


def until(cond, secs=10):
    end = time.time() + secs
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


def idle():
    time.sleep(0.4)   # longer than COMPILE_SETTLE
    return until(lambda: call(op="status")[0]["active"] == 0, 15)


def add_slice(name):
    d = STACKS / name
    d.mkdir()
    git("worktree", "add", "-q", "-b", f"slice/{name}", str(d / "tree"), "bots", cwd=REPO)
    (d / ".env").touch()
    return d / "tree"


T = Path(tempfile.mkdtemp(dir=os.environ.get("TMPDIR")))
ROOT, STACKS, REPO = T / "compile", T / "stacks", T / "repo"
service = None
try:
    for d in (ROOT, STACKS, REPO / "src/sub", REPO / "cmake", T / "bin"):
        d.mkdir(parents=True)
    (REPO / "src/a.cpp").write_text("a\n")
    (REPO / "cmake/x.cmake").write_text("x\n")
    (REPO / "CMakeLists.txt").write_text("x\n")
    (REPO / "src/sub/b.cpp").write_text("b\n")
    git("init", "-q", "-b", "bots", cwd=REPO)
    git("add", "-A", cwd=REPO)
    git("commit", "-qm", "init", cwd=REPO)
    for f in ("compile-service.py", "compile-slot", "compile-clone.sh"):
        shutil.copy(BUILD / f, T / "bin")
    (T / "bin/compile-tree.sh").write_text(FAKE.replace("$LOG", str(T / "jobs.log")))
    s1 = add_slice("s1")
    (ROOT / "gone/build").mkdir(parents=True)
    service = subprocess.Popen(
        [sys.executable, str(T / "bin/compile-service.py"), "--root", str(ROOT), "--stacks", str(STACKS), "--gitdir",
         str(REPO / ".git"), "--uid", str(os.getuid()), "--gid", str(os.getgid()), "--jobs", "2", "--grace", "1.5"],
        env={**os.environ, "COMPILE_SETTLE": "0.2", "COMPILE_SLOTS": str(T / "slots.sock"), "CCACHE_DIR": str(T), "CCACHE_SLOPPINESS": "x", "CCACHE_MAXSIZE": "1G"},
        stdout=open(T / "service.log", "w"), stderr=subprocess.STDOUT)
    until((ROOT / "compiler.sock").exists)

    ok("a slice that is there at the start is built", until(lambda: builds("s1", "ahead")))
    ok("the objects of a slice that is gone are deleted", not (ROOT / "gone").exists())
    idle()
    n = len(builds("s1"))
    for i in range(5):
        (s1 / "src/sub/b.cpp").write_text(f"{i}\n")
        time.sleep(0.05)
    idle()
    ok("five quick writes are one build ahead", len(builds("s1")) == n + 1, builds("s1"))
    (s1 / "src/new/deep").mkdir(parents=True)
    idle()
    n = len(builds("s1"))
    (s1 / "src/new/deep/c.cpp").write_text("c\n")
    idle()
    ok("a file in a new directory is seen", len(builds("s1")) == n + 1)
    (s1 / "README").write_text("x\n")
    idle()
    ok("a file outside the sources is not", len(builds("s1")) == n + 1)

    r, lines = call(op="build", tree="s1")
    ok("a request answers with the output and the counts", (r["rc"], r["compiled"], r["cached"], r["files"]) == (0, 1, 1, ["src/a1.cpp"])
       and lines == [f"building {s1}"], (r, lines))
    (s1 / "src/broken").touch()
    r, lines = call(op="build", tree="s1")
    ok("a failed build answers its code and its error", r["rc"] == 1 and "error: broken" in lines)
    (s1 / "src/broken").unlink()
    ok("an unknown tree is an error", "no tree 'nope'" in call(op="build", tree="nope")[0]["error"])

    s2 = add_slice("s2")
    ok("a new slice is found and built", until(lambda: builds("s2", "ahead")))
    idle()

    # s2 has six jobs of 0.5 s ahead for the two there are; a request for s1 gets the next free one
    (s2 / "src/work").write_text("0.5")
    (s2 / "src/jobs").write_text("6")
    until(lambda: call(op="status")[0]["waiting"] >= 3)
    (T / "jobs.log").write_text("")
    r, _ = call(op="build", tree="s1")
    order = [line.split()[1] for line in (T / "jobs.log").read_text().splitlines()]
    ok("a request gets the next free job before a build ahead", r["rc"] == 0 and "s1" in order[:2] and r["seconds"] < 1.2, (order, r))
    ok("no more jobs run than there are", call(op="status")[0]["running"] <= 2)
    idle()

    # who waits for a tree lends it their urgency: s1's build ahead overtakes s2's when s1 is asked for
    (s1 / "src/jobs").write_text("4")
    (s1 / "src/work").write_text("0.3")
    (s2 / "src/a.cpp").write_text("again\n")
    until(lambda: call(op="status")[0]["waiting"] >= 6)
    (T / "jobs.log").write_text("")
    t = threading.Thread(target=call, kwargs={"op": "build", "tree": "s1"})
    t.start()
    t.join(20)
    order = [line.split()[1] for line in (T / "jobs.log").read_text().splitlines()]
    ok("a build ahead that somebody waits for goes first", order[:3].count("s1") >= 2, order)
    idle()

    # a killed compile gives its job back
    long = f"30.{os.getpid():07d}"   # a sleep of this test only
    (s2 / "src/work").write_text(long)
    (s2 / "src/jobs").write_text("2")
    ok("two compiles hold both jobs", until(lambda: call(op="status")[0]["running"] == 2))
    until(lambda: subprocess.run(["pkill", "-KILL", "-xf", f"sleep {long}"], check=False).returncode == 0)
    ok("a killed compile gives its job back", until(lambda: call(op="status")[0]["running"] == 0, 5))
    (s2 / "src/work").unlink()
    (s2 / "src/jobs").unlink()
    (s1 / "src/work").unlink()
    (s1 / "src/jobs").unlink()
    idle()

    (REPO / "src/a.cpp").write_text("bots moved\n")
    git("commit", "-qam", "bots", cwd=REPO)
    n = len(builds("merge"))
    git("add", "src/sub/b.cpp", cwd=s1)
    git("commit", "-qm", "work", cwd=s1)
    ok("a commit compiles its merge with bots", until(lambda: len(builds("merge")) > n))
    merged = ROOT / "merge/src/src"
    ok("the merge holds both sides", ((merged / "a.cpp").read_text(), (merged / "sub/b.cpp").read_text()) == ("bots moved\n", "4\n"))
    idle()
    n = len(builds("merge"))
    git("commit", "-q", "--amend", "-m", "same content", cwd=s1)
    idle()
    ok("a merge with equal content is not compiled twice", len(builds("merge")) == n)
    (s1 / "src/a.cpp").write_text("conflict\n")
    git("commit", "-qam", "conflict", cwd=s1)
    ok("a head that conflicts is skipped", until(lambda: "s1: does not merge" in (T / "service.log").read_text()) and len(builds("merge")) == n)

    shutil.rmtree(STACKS / "s2")
    ok("the objects of a removed slice are deleted", until(lambda: not (ROOT / "s2").exists()))
    with open(T / "bin/compile-service.py", "a") as f:
        f.write("# changed\n")
    ok("the service starts again on its changed code", until(lambda: "the code changed" in (T / "service.log").read_text(), 15))
    until(lambda: (T / "service.log").read_text().count("jobs, trees in") == 2)
    ok("and answers", call(op="status")[0]["jobs"] == 2)
    time.sleep(2)
    ok("it stays while there is a slice", service.poll() is None)
    shutil.rmtree(STACKS / "s1")
    ok("it ends when there is none", until(lambda: service.poll() == 0) and not (ROOT / "compiler.sock").exists())
    print(f"\ncompile-service: {passed} assertions passed")
finally:
    if service:
        service.kill()
    shutil.rmtree(T, ignore_errors=True)
