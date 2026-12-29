#!/usr/bin/env python3
"""Offline scenarios for the merge-queue drainer (item 720). `tools/queue/drain selftest` runs this.

Each scenario builds its own temp tree: a framework-clone-like git repo (branch `bots` + `slice/iN` heads), a temp
roadmap master (`ROADMAP_ROOT`), a temp landing lock, a per-scenario daemon socket name, and fake `guard`/`docker`/`build`/`promote`/`watch`/`claude`/
`notify-send`/`usage` commands that append to one calls file. Nothing touches the real clone, stack or master and no
model is called. Last line: `selftest: K/N ok`. Every scenario but `daemon` enqueues in-process (WOW_QUEUE_DIRECT)
and drains with `drain run`; `daemon` goes through `roadmap queue add` -> the on-demand `drain serve` (item 736).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ROADMAP = ROOT / "tools/roadmap/roadmap"
DRAIN = ROOT / "tools/queue/drain"
ROTATION_DSL = "contrib/bots/rotations/native/warrior_arms.dsl"
WORK = ROOT / "framework/work"
IMG = "trinitycore/trinitycore"

FAKES = {
    "integrate": '''#!/bin/bash
echo "integrate $1" >> "$CALLS"
echo "env-of-integrate WOW_PRUNE=${WOW_PRUNE-unset}" >> "$CALLS"
git -C "$SRC" checkout -q "$BRANCH" || exit 1
commits=$(git -C "$SRC" rev-list --reverse "$BRANCH..$1")
[ -n "$commits" ] || exit 0
git -C "$SRC" cherry-pick $commits
''',
    "build": '''#!/bin/bash
echo "build $(date +%s.%N) $(git -C "$SRC" rev-parse bots)" >> "$CALLS"
[ -n "$FAKE_BUILD_SLEEP" ] && sleep "$FAKE_BUILD_SLEEP"
echo "build-end $(date +%s.%N)" >> "$CALLS"
if [ -e "$SRC/BREAK" ]; then echo "fake compile error: BREAK present"; exit 1; fi
exit 0
''',
    # `promote --check` of the integrated batch: blocked while $T/checkfail holds blocker lines (the guards' report shape).
    "check": '''#!/bin/bash
echo "check $(git -C "$SRC" rev-parse bots)" >> "$CALLS"
# a companion branch's boss-event compiler reaches the guards as a file; the call log records its first line.
[ -n "$WOW_GUARDS_EXTRA_COMPILER" ] && echo "compiler $(head -1 "$WOW_GUARDS_EXTRA_COMPILER")" >> "$CALLS"
# $T/needkey: the key the code reads; unset in main's conf and in the companion copies means a blocker.
if [ -e "$T/needkey" ]; then
    key=$(cat "$T/needkey")
    { git -C "$WOW_QUEUE_REPO" show main:configs/worldserver.conf; for f in ${WOW_GUARDS_EXTRA_CONF//:/ }; do cat "$f"; done; } | grep -q "^$key=" || {
        echo "verdict  : BLOCKED - 1 check(s) failed"; echo "  - 1 conf key(s) the code reads are unset in configs/worldserver.conf ($key)"; exit 78; }
fi
[ -e "$T/checkfail" ] || exit 0
echo "verdict  : BLOCKED - check(s) failed"
sed 's/^/  - /' "$T/checkfail"
exit 78
''',
    "promote": '''#!/bin/bash
echo "promote $(git -C "$SRC" rev-parse bots)" >> "$CALLS"
if [ -e "$T/promote-refuse" ]; then
    echo "verdict  : BLOCKED - 1 check(s) failed"; echo "  - $(cat "$T/promote-refuse")"; exit 78
fi
[ -n "$WOW_QUEUE_REPO" ] && echo "confat-promote $(git -C "$WOW_QUEUE_REPO" show main:configs/worldserver.conf)" >> "$CALLS"
exit 0
''',
    "isolate": '#!/bin/bash\necho "isolate $*" >> "$CALLS"\n',
    "watch": '''#!/bin/bash
echo "watch" >> "$CALLS"
if [ -e "$T/watchfail" ]; then echo "watch: worldserver crash-looping"; exit 1; fi
echo "watch: ok"
if [ -e "$T/watchlog" ]; then echo "log: 1 ERROR/WARN line(s) match no allowlist pattern (not a failure)"; echo "  Server.log: ERROR odd spell"; fi
exit 0
''',
    "prune": '#!/bin/bash\necho "prune" >> "$CALLS"\n',
    "docker": '#!/bin/bash\necho "docker $*" >> "$CALLS"\n',
    "claude": '#!/bin/bash\necho "claude $*" | tr "\\n" " " >> "$CALLS"\necho >> "$CALLS"\necho PASS\n',
    "notify": '#!/bin/bash\necho "notify $*" >> "$NOTIFY"\n',
    "guard": '#!/bin/bash\nif [ -e "$T/guardfail" ]; then echo "${@: -1} is in flight: a fake stack is up" >&2; exit 1; fi\necho "${@: -1}"\n',
    # `usage pace --json` prints $T/pace.json (default: plan billing on an even-ish pace); `ledger add` is recorded.
    "usage": '''#!/bin/bash
echo "usage $*" >> "$CALLS"
if [ "$1" = pace ]; then
    if [ -e "$T/pace.json" ]; then cat "$T/pace.json"; else echo '{"billing_choice": "plan", "plan_pace": 0.9}'; fi
fi
exit 0
''',
    # tools/tidy/tidy: `needs` = the diff adds a .cpp file; `after` is recorded (the drain does not wait for it).
    "tidy": '''#!/bin/bash
if [ "$1" = needs ]; then
    git -C "$SRC" diff --name-only "$3..$5" | grep -q '[.]cpp$' && { echo "tidy: needs the gate: a .cpp"; exit 0; }
    echo "tidy: no C++"; exit 1
fi
echo "lock-of-tidy ${WOW_LANDING_LOCK_HELD-unset} pool ${WOW_TIDY_POOL-unset}" >> "$CALLS"
echo "tidy $*" >> "$CALLS"
exit 1
''',
    # the boss-event compiler: writes the SQL file, or fails while $T/regenfail exists.
    "bossevents": '''#!/bin/bash
echo "bossevents $*" >> "$CALLS"
[ -e "$T/regenfail" ] && { echo "no scripts"; exit 1; }
mkdir -p "$(dirname "$4")"; echo "-- regenerated" > "$4"
''',
}


class Scenario:
    def __init__(self, name):
        self.name = name
        self.t = Path(tempfile.mkdtemp(prefix=f"drain-{name}-"))
        t = self.t
        (t / "bin").mkdir()
        for k, body in FAKES.items():
            f = t / "bin" / k
            f.write_text(body)
            f.chmod(0o755)
        self.src = t / "clone"
        self.calls = t / "calls.log"
        self.calls.touch()
        self.env = dict(
            os.environ, T=str(t), SRC=str(self.src), BRANCH="bots", CALLS=str(self.calls), NOTIFY=str(t / "notify.log"),
            ROADMAP_ROOT=str(t / "rm"), RUNTIME_ROOT=str(t / "runtime"), WOW_STATE_DIR=str(t / "state"),
            WOW_TRANSCRIPT_ROOTS="", WOW_LANDING_LOCK=str(t / "runtime/locks/landing.lock"),
            WOW_QUEUE_DIRECT="1", WOW_QUEUE_SOCKET=f"wow-queue-selftest-{t.name}", WOW_QUEUE_GRACE="2",
            WOW_QUEUE_DAEMON_CMD=f"{DRAIN} serve", WOW_QUEUE_GUARD_CMD=str(t / "bin/guard"), WOW_QUEUE_LOG_DIR=str(t / "runtime/queue/logs"),
            WOW_QUEUE_INTEGRATE_CMD=str(t / "bin/integrate"),
            WOW_QUEUE_BUILD_CMD=str(t / "bin/build"), WOW_QUEUE_PROMOTE_CMD=str(t / "bin/promote"), WOW_QUEUE_CHECK_CMD=str(t / "bin/check"),
            WOW_QUEUE_WATCH_CMD=str(t / "bin/watch"), WOW_QUEUE_PRUNE_CMD=str(t / "bin/prune"), WOW_QUEUE_DOCKER=str(t / "bin/docker"),
            WOW_QUEUE_CLAUDE_CMD=str(t / "bin/claude"), WOW_NOTIFY_CMD=str(t / "bin/notify"),
            WOW_USAGE_CMD=str(t / "bin/usage"), WOW_QUEUE_BOSS_EVENT_CMD=str(t / "bin/bossevents"), WOW_QUEUE_TIDY_CMD=str(t / "bin/tidy"), WOW_QUEUE_COMPOSE_FILE=str(t / "compose.yml"),
            GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t",
            GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
        self.env.pop("WOW_LANDING_LOCK_HELD", None)
        self.env.pop("WOW_CLAUDE_BILLING", None)
        self.env.pop("ROADMAP_DB", None)
        self.env.pop("WOW_ROADMAP_CMD", None)
        (t / "runtime/locks").mkdir(parents=True)
        (t / "rm").mkdir()
        self.rm("import", "-", input=json.dumps(
            {"num": 900, "qualifier": "", "aliases": "", "lifecycle": "closed", "priority": 3, "depends_on": [], "note": "seed",
             "what": "", "delivered": "seed", "artifact": "", "pointer": "—", "date": "2026-01-01"}) + "\n")
        self.git("init", "-q", "-b", "bots", str(self.src), cwd=t)
        (self.src / "base.txt").write_text("base\n")
        (self.src / ROTATION_DSL).parent.mkdir(parents=True)
        (self.src / ROTATION_DSL).write_text("rotation v1\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.git("branch", "base")

    # ---- helpers
    def git(self, *a, cwd=None):
        p = subprocess.run(["git", *a] if a[0] == "init" else ["git", "-C", str(cwd or self.src), *a],
                           capture_output=True, text=True, env=self.env, cwd=cwd if a[0] == "init" else None)
        assert p.returncode == 0, f"git {a}: {p.stderr}"
        return p.stdout.strip()

    def rm(self, *a, input=None, check=True):
        p = subprocess.run([str(ROADMAP), *a], capture_output=True, text=True, env=self.env, input=input)
        if check:
            assert p.returncode == 0, f"roadmap {a}: {p.stdout}{p.stderr}"
        return p

    def branch(self, name, files):
        """slice/iN from `base` adding `files` {path: text}."""
        self.git("checkout", "-q", "-b", name, "base")
        for path, text in files.items():
            f = self.src / path
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text)
        self.git("add", "-A")
        self.git("commit", "-qm", f"head {name}")
        self.git("checkout", "-q", "bots")

    def item(self, num, branch_files, plan=None, verdict="auto", accept="pass", lifecycle="in-progress"):
        """An item a session has claimed (default) with a slice head, a wow_slice run and its acceptance row."""
        self.rm("add", "--num", str(num), "--lifecycle", lifecycle, "--what", f"item {num}")
        if branch_files is not None:
            self.branch(f"slice/i{num}", branch_files)
        self.rm("run", "add", str(num), "--route", "sonnet", "--agent", "wow_slice", "--started", "2026-10-01T00:00:00Z",
                "--ended", "2026-10-01T00:10:00Z", "--source", f"manual")
        self.rm("run", "acceptance", str(num), accept, "--source", "selftest")
        if plan:
            pf = self.t / f"plan{num}.md"
            pf.write_text(plan)
            self.rm("vplan", "set", str(num), "--verdict", verdict, "--file", str(pf))

    def add(self, num, *extra):
        return self.rm("queue", "add", str(num), "--kind", "slice", *extra, check=False)

    def drain(self, **env):
        p = subprocess.run([str(DRAIN), "run"], capture_output=True, text=True, env=dict(self.env, **env))
        assert p.returncode == 0, f"drain run: {p.stdout}{p.stderr}"
        return p.stdout

    def lifecycle(self, num):
        return self.rm("show", str(num), "--fields", "lifecycle").stdout.strip().split()[-1]

    def qstate(self, num):
        rows = [r for r in json.loads(self.rm("--json", "queue", "status", "--all").stdout) if r["num"] == num]
        return rows[-1]["state"] if rows else None

    def lines(self, prefix):
        return [ln for ln in self.calls.read_text().splitlines() if ln.startswith(prefix)]

    def promoted(self):
        """refs/promoted/bots, or "" when unset."""
        p = subprocess.run(["git", "-C", str(self.src), "rev-parse", "--verify", "-q", "refs/promoted/bots"],
                           capture_output=True, text=True, env=self.env)
        return p.stdout.strip()

    def bots_files(self):
        return set(self.git("ls-tree", "-r", "--name-only", "bots").splitlines())

    # ---- the root repository (main + configs/), for repo heads and companion conf branches
    def root(self):
        r = self.t / "root"
        self.git("init", "-q", "-b", "main", str(r), cwd=self.t)
        (r / "configs").mkdir()
        (r / "configs/worldserver.conf").write_text("A=1\n")
        (r / "notes.txt").write_text("n\n")
        self.git("add", "-A", cwd=r)
        self.git("commit", "-qm", "base", cwd=r)
        self.env.update(WOW_QUEUE_REPO=str(r), WOW_QUEUE_ISOLATE_CMD=str(self.t / "bin/isolate"))
        return r

    def root_branch(self, name, files, move_main=True):
        """`name` from main adding `files`; main then gains a commit so the merge is a real two-parent merge."""
        r = self.t / "root"
        self.git("checkout", "-q", "-b", name, "main", cwd=r)
        for path, text in files.items():
            (r / path).parent.mkdir(parents=True, exist_ok=True)
            (r / path).write_text(text)
        self.git("add", "-A", cwd=r)
        self.git("commit", "-qm", f"head {name}", cwd=r)
        self.git("checkout", "-q", "main", cwd=r)
        if move_main:
            (r / "notes.txt").write_text(f"moved by {name}\n")
            self.git("commit", "-qam", f"main moves past {name}", cwd=r)

    def main_conf(self):
        return self.git("show", "main:configs/worldserver.conf", cwd=self.t / "root")

    def done(self):
        shutil.rmtree(self.t, ignore_errors=True)


def expect(cond, msg):
    if not cond:
        raise AssertionError(msg)


def two_sessions():
    s = Scenario("two")
    s.item(1, {"a.txt": "a\n"})
    s.item(2, {"b.txt": "b\n"})
    # gates: wrong sha and non-auto --auto are refusals (exit 2, one line); the run's acceptance row is not one
    r = s.add(1, "--sha", "deadbeef")
    expect(r.returncode == 2 and "tip" in r.stderr, f"wrong sha not refused: {r.stderr}")
    r = s.rm("queue", "add", "1", "--kind", "slice", "--auto", check=False)
    expect(r.returncode == 2 and "auto" in r.stderr, f"--auto without an auto plan not refused: {r.stderr}")
    procs = [subprocess.Popen([str(ROADMAP), "queue", "add", str(n), "--kind", "slice"], env=s.env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True) for n in (1, 2)]
    for p in procs:
        out, err = p.communicate()
        expect(p.returncode == 0, f"queue add failed: {out}{err}")
    queued = [f"slice/i{r['num']}" for r in sorted(json.loads(s.rm("--json", "queue", "status").stdout), key=lambda r: r["id"])]
    expect(sorted(queued) == ["slice/i1", "slice/i2"], queued)
    s.drain()
    expect([ln.split()[1] for ln in s.lines("integrate")] == queued, f"order: {s.lines('integrate')} vs {queued}")
    expect(len(s.lines("promote")) == 1, f"promote count {len(s.lines('promote'))}")
    expect(s.promoted() == s.git("rev-parse", "bots"), f"promoted ref {s.promoted()!r} is not the landed tip")
    expect(len(s.lines("prune")) == 1, f"one prune for the batch: {s.lines('prune')}")
    expect({"a.txt", "b.txt"} <= s.bots_files(), s.bots_files())
    expect(s.lifecycle(1) == "verified" and s.lifecycle(2) == "verified", (s.lifecycle(1), s.lifecycle(2)))
    expect(s.qstate(1) == "landed" and s.qstate(2) == "landed", "queue rows not landed")
    expect(len(s.lines("docker tag")) >= 1 and f"{IMG}:local {IMG}:prev" in s.lines("docker tag")[0], s.lines("docker"))
    expect(Path(s.env["NOTIFY"]).read_text().count("landed") == 2, "expected two landed notifications")
    out = s.drain()
    expect("nothing queued" in out, out)
    s.done()


def conflict():
    s = Scenario("conflict")
    s.item(1, {"shared.txt": "A\n", "a.txt": "a\n"})
    s.item(2, {"shared.txt": "C\n"})
    s.item(3, {"b.txt": "b\n"})
    for n in (1, 2, 3):
        r = s.add(n)
        expect(r.returncode == 0, r.stderr)
    s.drain()
    expect(s.qstate(2) == "failed", s.qstate(2))
    log = s.rm("queue", "log", "2").stdout
    expect("replay" in log and "conflict" in log.lower(), log)
    expect(s.lifecycle(2) == "in-progress", s.lifecycle(2))
    expect(s.lifecycle(1) == "verified" and s.lifecycle(3) == "verified", (s.lifecycle(1), s.lifecycle(3)))
    files = s.bots_files()
    expect({"a.txt", "b.txt", "shared.txt"} <= files, files)
    expect(s.git("show", "bots:shared.txt") == "A", "bots kept C's shared.txt")
    expect(s.git("status", "--porcelain") == "", "clone left dirty by the aborted cherry-pick")
    expect(len(s.lines("promote")) == 1, "promote count")
    s.done()


def auto_vplan():
    s = Scenario("auto")
    s.item(1, {"a.txt": "a\n"}, plan="1. Run `echo hello-queue`. Expected: exit 0 and `hello-queue` in the output.\n")
    s.item(2, {"b.txt": "b\n"}, plan="1. Run `echo status ok`. Expected: the output reports a healthy status.\n")
    for n in (1, 2):
        r = s.rm("queue", "add", str(n), "--kind", "slice", "--auto", check=False)
        expect(r.returncode == 0, r.stderr)
    s.drain()
    expect(s.lifecycle(1) == "verified", f"mechanical item is {s.lifecycle(1)}")
    expect(s.lifecycle(2) == "verified", f"judged item is {s.lifecycle(2)}")
    claude = s.lines("claude")
    expect(len(claude) == 1 and "healthy status" in claude[0], f"claude calls: {claude}")
    expect("hello-queue" not in claude[0], "the exact-match item went to the judge")
    expect("--output-format json" in claude[0] and "--max-budget-usd" not in claude[0], f"plan judge argv: {claude}")
    expect(s.lines("usage pace --json") and not s.lines("usage ledger"), "a plan-billed judge wrote the API ledger")
    s.done()


def auto_quota():
    # under auto, a plan choice with the weekly pace over 1.3 defers the judge and leaves the item verifying
    s2 = Scenario("auto-quota")
    s2.item(1, {"a.txt": "a\n"}, plan="1. Run `echo status ok`. Expected: the output reports a healthy status.\n")
    (s2.t / "pace.json").write_text('{"billing_choice": "plan", "plan_pace": 1.4, "h5": 99.0}')
    expect(s2.rm("queue", "add", "1", "--kind", "slice", "--auto", check=False).returncode == 0, "add")
    expect(s2.rm("record", "1", "--note-by", "human", "--note", "HAND-OFF: keep me", check=False).returncode == 0, "note")
    s2.drain()
    expect(s2.lifecycle(1) == "verifying", s2.lifecycle(1))
    shown = s2.rm("show", "1").stdout
    expect("HAND-OFF: keep me" in shown and "queue" in shown, f"a drain note replaced the item's notes: {shown}")
    expect("judge deferred (quota)" in s2.rm("show", "1", "--fields", "note").stdout, "no quota note")
    expect(not s2.lines("claude"), "claude called despite the quota gate")
    s2.done()


def auto_quota_api():
    # WOW_CLAUDE_BILLING=api: the judge bills the API key, so a full plan does not defer it, and each call is capped
    s2a = Scenario("auto-quota-api")
    s2a.env["WOW_CLAUDE_BILLING"] = "api"
    s2a.item(1, {"a.txt": "a\n"}, plan="1. Run `echo status ok`. Expected: the output reports a healthy status.\n")
    (s2a.t / "pace.json").write_text('{"billing_choice": "plan", "plan_pace": 1.4}')
    expect(s2a.rm("queue", "add", "1", "--kind", "slice", "--auto", check=False).returncode == 0, "add")
    s2a.drain()
    expect(s2a.lifecycle(1) == "verified", f"api-billed judge item is {s2a.lifecycle(1)}")
    claude = s2a.lines("claude")
    expect(len(claude) == 1 and "--max-budget-usd" in claude[0], f"api judge calls: {claude}")
    expect(not s2a.lines("usage pace"), "an explicit api billing asked usage pace")
    s2a.done()


def auto_pace():
    # a plan pace under 1.3 (here 1.2, over the old 5h-style reserve) does not defer; an unknown pace never does
    for name, pace in (("auto-pace-ok", '{"billing_choice": "plan", "plan_pace": 1.2}'),
                       ("auto-pace-unknown", '{"billing_choice": "plan", "plan_pace": null}')):
        sp = Scenario(name)
        sp.item(1, {"a.txt": "a\n"}, plan="1. Run `echo status ok`. Expected: the output reports a healthy status.\n")
        (sp.t / "pace.json").write_text(pace)
        expect(sp.rm("queue", "add", "1", "--kind", "slice", "--auto", check=False).returncode == 0, "add")
        sp.drain()
        expect(sp.lifecycle(1) == "verified", f"{name}: {sp.lifecycle(1)}")
        sp.done()


def auto_api_ledger():
    # auto choosing api: the judge goes on the API key, its json result is parsed and its cost lands in the ledger
    s2b = Scenario("auto-api-ledger")
    s2b.item(1, {"a.txt": "a\n"}, plan="1. Run `echo status ok`. Expected: the output reports a healthy status.\n")
    (s2b.t / "pace.json").write_text('{"billing_choice": "api", "plan_pace": 1.9}')
    (s2b.t / "bin/claude").write_text('#!/bin/bash\necho "claude $*" | tr "\\n" " " >> "$CALLS"\necho >> "$CALLS"\n'
                                      'echo "a warning on stderr" >&2\n'
                                      'echo \'{"type":"result","result":"Looks fine.\\nPASS","total_cost_usd":0.0123}\'\n')
    expect(s2b.rm("queue", "add", "1", "--kind", "slice", "--auto", check=False).returncode == 0, "add")
    s2b.drain()
    expect(s2b.lifecycle(1) == "verified", f"api auto judge item is {s2b.lifecycle(1)}")
    claude = s2b.lines("claude")
    expect(len(claude) == 1 and "--max-budget-usd" in claude[0] and "--output-format json" in claude[0], claude)
    ledger = s2b.lines("usage ledger add")
    expect(ledger == ["usage ledger add --tool drain-judge --cost 0.0123 --model sonnet --note item 1"], ledger)
    s2b.done()


def auto_api_fail_json():
    # a json FAIL verdict and a failing ledger write: the item fails on the verdict, the ledger never breaks the drain
    s2c = Scenario("auto-api-fail-json")
    s2c.item(1, {"a.txt": "a\n"}, plan="1. Run `echo status ok`. Expected: the output reports a healthy status.\n")
    (s2c.t / "pace.json").write_text('{"billing_choice": "api", "plan_pace": 1.0}')
    (s2c.t / "bin/claude").write_text('#!/bin/bash\necho \'{"type":"result","result":"FAIL: no healthy status","total_cost_usd":0.02}\'\n')
    (s2c.t / "bin/usage").write_text('#!/bin/bash\n[ "$1" = pace ] && cat "$T/pace.json" && exit 0\nexit 9\n')
    expect(s2c.rm("queue", "add", "1", "--kind", "slice", "--auto", check=False).returncode == 0, "add")
    s2c.drain()
    expect(s2c.lifecycle(1) == "auto-verify-failed", s2c.lifecycle(1))
    s2c.done()


def auto_fail():
    # a FAIL from the judge parks the item in auto-verify-failed (still shipped), never back at open
    s3 = Scenario("auto-fail")
    s3.item(1, {"a.txt": "a\n"}, plan="1. Run `echo status ok`. Expected: the output reports a healthy status.\n")
    (s3.t / "bin/claude").write_text('#!/bin/bash\necho "claude $*" | tr "\\n" " " >> "$CALLS"\necho >> "$CALLS"\n'
                                     'echo "FAIL: no healthy status"\n')
    expect(s3.rm("queue", "add", "1", "--kind", "slice", "--auto", check=False).returncode == 0, "add")
    s3.drain()
    expect(s3.lifecycle(1) == "auto-verify-failed", s3.lifecycle(1))
    s3.done()


def auto_timeout():
    # a step that times out FAILs, even when its own command text holds the expected span
    s4 = Scenario("auto-timeout")
    s4.item(1, {"a.txt": "a\n"}, plan="1. Run `sleep 5; echo PASS bot=1`. Expected: `PASS bot=` in the output.\n")
    expect(s4.rm("queue", "add", "1", "--kind", "slice", "--auto", check=False).returncode == 0, "add")
    s4.drain(WOW_QUEUE_STEP_TIMEOUT="1")
    expect(s4.lifecycle(1) == "auto-verify-failed", f"timed-out step left the item {s4.lifecycle(1)}")
    expect(not s4.lines("claude"), "a timed-out step went to the judge")
    s4.done()


def auto_nonzero():
    # a nonzero exit with the span in its real output is never passed mechanically: the judge sees the rc
    s5 = Scenario("auto-nonzero")
    s5.item(1, {"a.txt": "a\n"}, plan="1. Run `echo PASS bot=1; exit 3`. Expected: `PASS bot=` in the output.\n")
    expect(s5.rm("queue", "add", "1", "--kind", "slice", "--auto", check=False).returncode == 0, "add")
    s5.drain()
    claude = s5.lines("claude")
    expect(len(claude) == 1 and "(exit 3)" in claude[0], f"nonzero step not judged with its rc: {claude}")
    s5.done()


def lock():
    s = Scenario("lock")
    s.item(1, {"a.txt": "a\n"})
    expect(s.add(1).returncode == 0, "add")
    env = dict(s.env, FAKE_BUILD_SLEEP="4")
    d = subprocess.Popen([str(DRAIN), "run"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    deadline = time.time() + 60
    while not s.lines("build ") and time.time() < deadline:
        time.sleep(0.1)
    expect(s.lines("build "), "drain never reached its build")
    wenv = dict(env, SRC=str(s.src))
    nw = subprocess.run([str(WORK), "integrate", "--no-wait"], env=wenv, capture_output=True, text=True)
    expect(nw.returncode == 3, f"--no-wait rc {nw.returncode}: {nw.stdout}{nw.stderr}")
    w = subprocess.Popen([str(WORK), "integrate", "slice/none"], env=wenv, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True)
    d_out, _ = d.communicate(timeout=120)
    drain_end = time.time()
    w_out, _ = w.communicate(timeout=120)
    work_end = time.time()
    expect(d.returncode == 0, f"drain rc {d.returncode}: {d_out}")
    expect("waiting for the landing lock (held by pid" in w_out and "queue drain" in w_out, f"no waiting line: {w_out[:400]}")
    build_end = float(s.lines("build-end")[0].split()[1])
    expect(work_end >= build_end and work_end >= drain_end - 0.5, "manual integrate finished before the drain released")
    expect(s.lifecycle(1) == "verified", s.lifecycle(1))
    s.done()


def rollback_bisect():
    s = Scenario("rb")
    s.item(1, {"a.txt": "a\n"})
    s.item(2, {"BREAK": "x\n"})
    s.item(3, {"c.txt": "c\n"})
    for n in (1, 2, 3):
        expect(s.add(n).returncode == 0, f"add {n}")
    s.drain()
    expect(s.qstate(2) == "failed" and s.qstate(1) == "landed" and s.qstate(3) == "landed",
           [s.qstate(n) for n in (1, 2, 3)])
    expect("fake compile error" in s.rm("queue", "log", "2").stdout, "build log not saved")
    files = s.bots_files()
    expect({"a.txt", "c.txt"} <= files and "BREAK" not in files, files)
    expect(s.lifecycle(2) == "in-progress" and s.lifecycle(1) == "verified", "lifecycles")
    expect(len(s.lines("promote")) == 1, "one promote for the surviving heads")
    landed_tip = s.git("rev-parse", "bots")
    expect(s.promoted() == landed_tip and len(s.lines("prune")) == 1, (s.promoted(), s.lines("prune")))
    # a batch whose live watch fails: retag :prev, bots back to prev_sha, every head failed with the migrations line
    sql = "sql/updates/world/master/2026_10_18_00_world.sql"
    s.item(4, {sql: "-- m\n", "d.txt": "d\n"})
    s.item(5, {"e.txt": "e\n"})
    for n in (4, 5):
        expect(s.add(n).returncode == 0, f"add {n}")
    pre = s.git("rev-parse", "bots")
    Path(s.t / "watchfail").touch()
    s.drain()
    expect(s.git("rev-parse", "bots") == pre, "bots not reset to the pre-batch sha")
    # a rolled-back batch leaves the slice branches, the promoted ref and the prune alone
    expect(all(s.git("rev-parse", "--verify", f"slice/i{n}") for n in (4, 5)), "a rolled-back slice branch is gone")
    expect(s.promoted() == landed_tip, f"promoted ref moved on a rolled-back batch: {s.promoted()}")
    expect(len(s.lines("prune")) == 1, f"prune ran for a rolled-back batch: {s.lines('prune')}")
    rows = [r for r in json.loads(s.rm("--json", "queue", "status", "--all").stdout) if r["num"] in (4, 5)]
    expect(all(r["state"] == "failed" and r["prev_sha"] == pre for r in rows), rows)
    for n in (4, 5):
        log = s.rm("queue", "log", str(n)).stdout
        expect("migrations applied by this batch stay applied: 2026_10_18_00_world.sql" in log, log[-400:])
        expect(s.lifecycle(n) == "in-progress", s.lifecycle(n))
    tags = s.lines("docker tag")
    expect(f"docker tag {IMG}:prev {IMG}:local" in tags, tags)
    expect(any(ln.startswith("docker compose") and "up" in ln for ln in s.lines("docker")), "no re-stand")
    expect(len(s.lines("promote")) == 2, "second batch promoted once")
    s.done()


def promote_refused():
    """`work promote` refusing in its guards (exit 78, before any re-stand) on a schema batch: the batch is undone
    without a restart or a hold, bots is back to before it and the promoted ref stays."""
    s = Scenario("refuse")
    s.item(1, {"a.txt": "a\n"})
    expect(s.add(1).returncode == 0, "add 1")
    s.drain()
    base = s.git("rev-parse", "bots")
    expect(s.qstate(1) == "landed" and s.promoted() == base, "setup")
    sql = "sql/updates/characters/master/2026_10_20_03_characters.sql"
    s.item(2, {sql: "CREATE TABLE `bot_x` (id INT);\n"})
    s.item(3, {"c.txt": "c\n"})
    for n in (2, 3):
        expect(s.add(n).returncode == 0, f"add {n}")
    Path(s.t / "promote-refuse").write_text("migrations: characters: a.sql would run after b.sql and overwrite its rows")
    out = s.drain()
    hold = s.t / "runtime/queue/HOLD"
    expect(not hold.exists(), "a pre-restart refusal wrote HOLD")
    expect(not any(ln.startswith("docker compose") for ln in s.lines("docker")), s.lines("docker"))
    expect(s.git("rev-parse", "bots") == base and s.promoted() == base, ("bots/promoted moved", s.promoted()))
    expect(f"docker tag {IMG}:prev {IMG}:local" in s.lines("docker tag"), s.lines("docker tag"))
    for n in (2, 3):
        log = s.rm("queue", "log", str(n)).stdout
        expect(s.qstate(n) == "failed" and "promotion guards refused" in log and "would run after b.sql" in log, (n, log[-300:]))
        expect("HELD" not in log and s.lifecycle(n) == "in-progress", (n, log[-300:]))
    # the next batch is not refused
    (s.t / "promote-refuse").unlink()
    s.item(4, {"d.txt": "d\n"})
    expect(s.add(4).returncode == 0, "add 4")
    s.drain()
    expect(s.qstate(4) == "landed", s.qstate(4))
    # a failed watch after the re-stand on the same kind of batch still holds
    s.item(5, {"sql/updates/characters/master/2026_10_20_04_characters.sql": "ALTER TABLE t ADD c INT;\n"})
    expect(s.add(5).returncode == 0, "add 5")
    Path(s.t / "watchfail").touch()
    s.drain()
    expect(hold.exists(), "a failed watch on a schema batch must still hold")
    s.done()


def rotation_blame():
    """A promotion blocker naming a rotation source blames the head that modified it, not the head that added no
    file the blocker names."""
    s = Scenario("rotblame")
    s.item(1, {ROTATION_DSL: "rotation v2\n"})
    s.item(2, {"T_b": "b\n"})
    for n in (1, 2):
        expect(s.add(n).returncode == 0, f"add {n}")
    Path(s.t / "bin/check").write_text(f'''#!/bin/bash
echo "check $(git -C "$SRC" rev-parse bots)" >> "$CALLS"
if grep -q 'rotation v2' "$SRC/{ROTATION_DSL}"; then
    echo "verdict  : BLOCKED - 1 check(s) failed"; echo "  - rotation migrations are stale: stale: x y: {ROTATION_DSL} - no migration"; exit 78
fi
''')
    s.drain()
    expect(s.qstate(1) == "failed" and s.qstate(2) == "landed", [s.qstate(n) for n in (1, 2)])
    s.done()


def guards_beside_build():
    """The promotion guards run on the integrated batch beside its build: a blocker naming one head's migration fails
    that head only and the rest is built again; an unattributed blocker fails the batch. A refused batch never reaches
    the promote, and :local is the previous image again."""
    s = Scenario("check")
    m1 = "sql/updates/world/master/2026_10_18_00_world.sql"
    s.item(1, {m1: "DELETE FROM t WHERE id=1;\n"})
    s.item(2, {"T_b": "b\n"})
    for n in (1, 2):
        expect(s.add(n).returncode == 0, f"add {n}")
    pre = s.git("rev-parse", "bots")
    Path(s.t / "checkfail").write_text("migrations: world: 2026_10_18_00_world.sql would run after b.sql and overwrite its rows\n")
    s.drain()
    expect(s.qstate(1) == "failed" and s.qstate(2) == "failed", [s.qstate(n) for n in (1, 2)])
    expect(not s.lines("tidy after") and not s.lines("promote") and not s.lines("docker compose"), "a refused batch went on")
    expect(s.lines("docker tag")[-1] == f"docker tag {IMG}:prev {IMG}:local", s.lines("docker tag"))
    expect(len(s.lines("check ")) == 2 or s.qstate(2) == "failed", s.lines("check "))
    log = s.rm("queue", "log", "2").stdout
    expect("promotion guards refused" in log, log[-300:])
    expect(s.git("rev-parse", "bots") == pre, "bots not restored")
    # only the offending head fails when its migration is named; the rest builds and lands
    (s.t / "calls.log").write_text("")
    s.item(3, {"sql/updates/world/master/2026_10_18_01_world.sql": "DELETE FROM t WHERE id=2;\n"})
    s.item(4, {"T_d": "d\n"})
    for n in (3, 4):
        expect(s.add(n).returncode == 0, f"add {n}")
    Path(s.t / "checkfail").write_text("migrations: world: 2026_10_18_01_world.sql would run after b.sql and overwrite its rows\n")
    # the fake check stops failing once the offending head is out of the tree
    fake = s.t / "bin/check"
    fake.write_text('''#!/bin/bash
echo "check $(git -C "$SRC" rev-parse bots)" >> "$CALLS"
if [ -e "$SRC/sql/updates/world/master/2026_10_18_01_world.sql" ]; then
    echo "verdict  : BLOCKED - 1 check(s) failed"; sed 's/^/  - /' "$T/checkfail"; exit 78
fi
''')
    s.drain()
    expect(s.qstate(3) == "failed" and s.qstate(4) == "landed", [s.qstate(n) for n in (3, 4)])
    expect(len(s.lines("check ")) == 2 and len(s.lines("build ")) == 2 and len(s.lines("promote")) == 1
           and s.lines("build ")[-1].split()[2] == s.lines("promote ")[0].split()[1],
           (s.lines("check "), s.lines("build "), s.lines("promote")))
    files = s.bots_files()
    expect("T_d" in files and "sql/updates/world/master/2026_10_18_01_world.sql" not in files, files)
    s.done()


def phase_times():
    """The guards run while the image builds, a build beside a refusal is waited
    for, and the landing's phases are recorded for `drain phases`."""
    s = Scenario("phases")
    s.item(1, {"a.txt": "a\n"})
    s.item(2, {"src/b.cpp": "b\n", "src/b.h": "b\n"})
    for n in (1, 2):
        expect(s.add(n).returncode == 0, f"add {n}")
    s.env["FAKE_BUILD_SLEEP"] = "2"
    promote = s.t / "bin/promote"
    promote.write_text(promote.read_text().replace("exit 0\n", 'echo "  phase boot $(date +%s.%N | cut -c1-12) 18.2"\nexit 0\n'))
    s.drain()
    expect([s.qstate(n) for n in (1, 2)] == ["landed"] * 2, [s.qstate(n) for n in (1, 2)])
    order = [ln.split()[0] for ln in s.calls.read_text().splitlines() if ln.split()[0] in ("check", "build", "build-end", "promote")]
    expect(order.index("check") < order.index("build-end") < order.index("promote"), f"the guards waited for the build: {order}")
    expect(len(s.lines("build ")) == 1, s.lines("build "))
    row = json.loads((s.t / "runtime/queue/phases.jsonl").read_text())
    secs = {n: sec for n, _, sec in row["phases"]}
    expect({"replay", "guards", "build", "boot", "watch"} <= set(secs), secs)
    expect(secs["build"] >= 2 and secs["boot"] == 18.2 and row["total"] >= secs["build"], row)
    expect((row["items"], row["cpp"], row["headers"]) == ([1, 2], 1, 1), row)
    shown = subprocess.run([str(DRAIN), "phases"], env=s.env, capture_output=True, text=True)
    expect(shown.returncode == 0 and "median" in shown.stdout and "boot" in shown.stdout, shown.stdout + shown.stderr)
    # a batch that fails its watch is no landing: no row
    s.item(3, {"c.txt": "c\n"})
    expect(s.add(3).returncode == 0, "add 3")
    (s.t / "watchfail").touch()
    s.drain()
    expect(len((s.t / "runtime/queue/phases.jsonl").read_text().splitlines()) == 1, "a rolled-back batch was recorded")
    s.done()


def tidy_after():
    """The clang-tidy run starts after a landing that changes C++, never blocks or fails it, and is
    not started for a batch that did not land."""
    s = Scenario("tidy")

    def runs(n):
        for _ in range(50):   # the run is detached
            if len(s.lines("tidy after")) >= n:
                break
            time.sleep(0.1)
        return s.lines("tidy after")

    s.item(1, {"a.txt": "a\n"})
    s.item(2, {"b.cpp": "b\n"})
    s.item(3, {"c.txt": "c\n"})
    for n in (1, 2, 3):
        expect(s.add(n).returncode == 0, f"add {n}")
    pre = s.git("rev-parse", "bots")
    s.drain()
    expect([s.qstate(n) for n in (1, 2, 3)] == ["landed"] * 3, [s.qstate(n) for n in (1, 2, 3)])
    expect(runs(1) == [f"tidy after --base {pre} --tip {s.git('rev-parse', 'bots')} --repo {s.src} --items 1,2,3"], s.lines("tidy"))
    expect(s.lines("lock-of-tidy") == ["lock-of-tidy unset pool queue"], f"the run must not claim the batch's landing lock: {s.lines('lock-of-tidy')}")
    envs = s.lines("env-of-integrate")
    expect(envs and all(e == "env-of-integrate WOW_PRUNE=0" for e in envs), f"integrate must carry WOW_PRUNE=0: {envs}")
    expect(len(s.lines("prune")) == 1, f"one prune for the batch: {s.lines('prune')}")
    # no C++ changed: no run; the watch lists a log line: the head lands with a note
    (s.t / "watchlog").touch()
    s.item(4, {"d.txt": "d\n"})
    expect(s.add(4).returncode == 0, "add 4")
    s.drain()
    expect("ERROR odd spell" in s.rm("show", "4").stdout, "the live log line is not a note on the item")
    # C++ changed, the live watch fails: no run
    s.item(5, {"e.cpp": "e\n"})
    expect(s.add(5).returncode == 0, "add 5")
    (s.t / "watchfail").touch()
    s.drain()
    time.sleep(0.5)
    expect(s.qstate(4) == "landed" and s.qstate(5) == "failed" and len(runs(1)) == 1, s.lines("tidy"))
    s.done()


def boss_event_regenerated():
    """A stale bot_boss_event_cast SQL is regenerated on bots and the batch lands; one that cannot be regenerated
    fails the batch, and bots goes back."""
    s = Scenario("bossev")
    sql = "sql/updates/characters/bots/bots_2_data_bot_boss_event_cast.sql"
    s.item(1, {sql: "-- old\n", "a.txt": "a\n"})
    (s.t / "bin/check").write_text(f'''#!/bin/bash
echo "check $(git -C "$SRC" rev-parse bots)" >> "$CALLS"
if ! grep -q regenerated "$SRC/{sql}"; then
    echo "verdict  : BLOCKED - 1 check(s) failed"; echo "  - bot_boss_event_cast SQL is stale against bots's boss scripts"; exit 78
fi
''')
    pre = s.git("rev-parse", "bots")
    expect(s.add(1).returncode == 0, "add 1")
    (s.t / "regenfail").touch()
    s.drain()
    expect(s.qstate(1) == "failed" and s.git("rev-parse", "bots") == pre, "a failed regeneration must fail the batch")
    expect(len(s.lines("bossevents")) == 1 and not s.lines("promote"), s.lines("bossevents"))
    (s.t / "regenfail").unlink()
    expect(s.add(1).returncode == 0, "add 1 again")
    s.drain()
    expect(s.qstate(1) == "landed", s.rm("queue", "log", "1").stdout[-400:])
    expect(s.git("show", f"bots:{sql}") == "-- regenerated", "the regenerated file is not on bots")
    tip = s.git("rev-parse", "bots")
    expect(s.lines("build ")[-1].split()[2] == tip, "built another tip")
    s.done()


def daemon():
    """Item 736: `queue add` starts the daemon, gets the gate's refusal back synchronously, an add during a landing
    lands in the next batch, an orphaned `landing` row is failed, and the daemon exits after its grace."""
    s = Scenario("daemon")
    s.env.pop("WOW_QUEUE_DIRECT")
    env = dict(s.env, FAKE_BUILD_SLEEP="3")   # the daemon inherits the first client's env
    for n, f in ((1, "a"), (2, "b"), (3, "c"), (4, "d")):
        s.item(n, {f"{f}.txt": f"{f}\n"})

    def add(n, **kw):
        return subprocess.run([str(ROADMAP), "queue", "add", str(n), "--kind", "slice"], env=dict(env, **kw),
                              capture_output=True, text=True)

    def wait(cond, what, secs=30):
        end = time.time() + secs
        while time.time() < end:
            if cond():
                return
            time.sleep(0.2)
        raise AssertionError(f"timed out waiting for {what}; daemon log:\n" + log())

    def log():
        p = s.t / "runtime/queue/daemon.log"
        return p.read_text() if p.exists() else "(no daemon log)"

    def up():
        return "not running" not in subprocess.run([str(DRAIN), "status"], env=env, capture_output=True, text=True).stdout

    (s.t / "guardfail").touch()
    r = add(1)
    expect(r.returncode == 2 and "in flight" in r.stderr, f"guard refusal not synchronous: {r.returncode} {r.stderr}")
    expect(s.qstate(1) is None, "a refused head was inserted")
    expect(up(), "queue add did not start the daemon")
    (s.t / "guardfail").unlink()
    r = add(1)
    expect(r.returncode == 0 and "enqueued" in r.stdout, f"add 1: {r.stdout}{r.stderr}")
    wait(lambda: s.lines("build"), "batch 1 to start building")
    r = add(2)   # batch 1 is mid-build: this one must not be dropped
    expect(r.returncode == 0, f"add 2 during a landing: {r.stdout}{r.stderr}")
    wait(lambda: s.qstate(1) == "landed" and s.qstate(2) == "landed", "items 1 and 2 to land")
    expect(len(s.lines("promote")) == 2, f"expected two batches, got promotes {s.lines('promote')}")
    wait(lambda: not up(), "the daemon to exit after its grace", secs=15)
    s.rm("queue", "add", "3", "--kind", "slice", "--direct")   # an orphan: a lander that died mid-landing
    s.rm("queue", "set", "3", "--state", "landing", "--batch-id", "dead")
    expect(add(4).returncode == 0, "add 4 (respawn) failed")
    wait(lambda: s.qstate(4) == "landed", "item 4 to land after a respawn")
    expect(s.qstate(3) == "failed" and s.lifecycle(3) == "in-progress", (s.qstate(3), s.lifecycle(3)))
    wait(lambda: not up(), "the second daemon to exit", secs=15)
    s.done()


def daemon_reload():
    """The daemon's code changes during a landing: that batch lands, the daemon restarts before the next one, and the
    head queued meanwhile lands."""
    s = Scenario("reload")
    s.env.pop("WOW_QUEUE_DIRECT")
    code = s.t / "code"
    code.write_text("v1")
    s.env.update(FAKE_BUILD_SLEEP="2", WOW_QUEUE_CODE=str(code))

    def log():
        return "".join(p.read_text() for p in s.t.rglob("daemon.log"))

    def wait(cond, what, secs=60):
        end = time.time() + secs
        while not cond():
            expect(time.time() < end, f"timed out waiting for {what}; daemon log:\n{log()}")
            time.sleep(0.2)

    for n, f in ((1, "a"), (2, "b")):
        s.item(n, {f"{f}.txt": f"{f}\n"})
    expect(s.add(1).returncode == 0, "add 1")
    wait(lambda: s.lines("build"), "batch 1 to start building")
    code.write_text("v2")
    expect(s.add(2).returncode == 0, "add 2")
    wait(lambda: s.qstate(1) == "landed" and s.qstate(2) == "landed", "items 1 and 2 to land")
    text = log()
    expect(text.count("restarting on it") == 1 and text.count("listening") == 2, text)
    expect(text.index("item 1: landed") < text.index("restarting on it") < text.index("item 2: replayed"), text)
    wait(lambda: "queue empty - exiting" in log(), "the restarted daemon to exit after its grace")
    s.done()


def plan_shapes():
    """A step that writes "Expected" before its command still runs it; `queue add` refuses a plan whose step has
    no expected text of its own (a plan-level paragraph is no step's expectation)."""
    s = Scenario("shapes")
    s.item(1, {"a.txt": "a\n"}, plan="1. Before. Expected output: `shape-ok` in the output.\n   `echo shape-ok`\n")
    s.item(2, {"b.txt": "b\n"}, plan="1. Status: `echo status ok`. Expected: the output reports a healthy status.\n")
    for n in (1, 2):
        r = s.rm("queue", "add", str(n), "--kind", "slice", "--auto", check=False)
        expect(r.returncode == 0, r.stderr)
    s.drain()
    expect(s.lifecycle(1) == "verified", f"expected-before-command item is {s.lifecycle(1)}")
    claude = s.lines("claude")
    expect(any("echo shape-ok" in c for c in claude) and not any("ran `` " in c for c in claude), f"claude calls: {claude}")
    pf = s.t / "plan-level.md"
    pf.write_text("Expected: the output reports a healthy status.\n\n1. Status:\n   `echo status ok`\n")
    r = s.rm("vplan", "set", "2", "--verdict", "auto", "--file", str(pf), check=False)
    expect(r.returncode == 2 and "no expected text of their own" in r.stderr, f"plan-level expectation accepted: {r.stderr}")
    s.done()


def schema_hold():
    """A failed watch on a batch that DROPs a table is held, never rolled back onto the old binary."""
    s = Scenario("hold")
    sql = "sql/updates/characters/master/2026_10_20_03_characters.sql"
    s.item(1, {sql: "-- DROP TABLE in a comment only\nCREATE TABLE `bot_condition` (id INT);\nDROP TABLE `bot_travel_gate`;\n"})
    s.item(2, {"b.txt": "b\n"})
    for n in (1, 2):
        expect(s.add(n).returncode == 0, f"add {n}")
    pre = s.git("rev-parse", "bots")
    Path(s.t / "watchfail").touch()
    out = s.drain()
    post = s.git("rev-parse", "bots")
    expect(post != pre and {"b.txt", sql} <= s.bots_files(), "bots must stay on the promoted tip")
    expect(s.promoted() == post and not s.lines("prune"), ("a held batch is the live revision", s.promoted(), s.lines("prune")))
    expect(not any(f"{IMG}:prev {IMG}:local" in ln for ln in s.lines("docker tag")), s.lines("docker tag"))
    expect(not any(ln.startswith("docker compose") for ln in s.lines("docker")), "the worldserver was re-stood")
    for n in (1, 2):
        expect(s.qstate(n) == "failed" and s.lifecycle(n) == "in-progress", (n, s.qstate(n), s.lifecycle(n)))
        expect("HELD, not rolled back" in s.rm("queue", "log", str(n)).stdout, f"log {n}")
    hold = s.t / "runtime/queue/HOLD"
    expect(hold.exists() and "2026_10_20_03_characters.sql" in hold.read_text(), out[-400:])
    # while held, a slice head is refused without a build or a promote
    s.item(3, {"c.txt": "c\n"})
    expect(s.add(3).returncode == 0, "add 3")
    builds = len(s.lines("build "))
    s.drain()
    expect(s.qstate(3) == "failed" and "queue HELD" in s.rm("queue", "log", "3").stdout, s.qstate(3))
    expect(len(s.lines("build ")) == builds and s.git("rev-parse", "bots") == post, "a held queue built/moved bots")
    r = subprocess.run([str(DRAIN), "release"], capture_output=True, text=True, env=s.env)
    expect(r.returncode == 0 and not hold.exists(), r.stdout + r.stderr)
    # counterfactual: a data-only migration (DELETE+INSERT) still rolls back
    s.item(4, {"sql/updates/world/master/2026_10_21_00_world.sql": "DELETE FROM t WHERE id=1;\nINSERT INTO t VALUES (1);\n"})
    expect(s.add(4).returncode == 0, "add 4")
    s.drain()
    expect(s.git("rev-parse", "bots") == post and not hold.exists(), "data-only batch must roll back, not hold")
    expect(s.promoted() == post and not s.lines("prune"), "a rolled-back data-only batch moved the promoted ref or pruned")
    expect(f"docker tag {IMG}:prev {IMG}:local" in s.lines("docker tag"), s.lines("docker tag"))
    s.done()


def conf_slice():
    """A slice head with a companion conf branch lands as one landing: the conf is merged into main before the one
    promote; a failed watch reverts that merge on main and fails the head."""
    s = Scenario("conf-slice")
    r = s.root()
    s.item(1, {"a.txt": "a\n"})
    s.root_branch("work/i1", {"configs/worldserver.conf": "A=2\n"})
    out = s.rm("queue", "add", "1", "--kind", "slice", "--conf-branch").stdout
    expect("conf work/i1" in out, out)
    row = json.loads(s.rm("--json", "queue", "status").stdout)[0]
    expect(row["conf_branch"] == "work/i1" and row["conf_sha"] == s.git("rev-parse", "work/i1", cwd=r), row)
    s.drain()
    expect(s.qstate(1) == "landed", s.qstate(1))
    expect(s.main_conf() == "A=2", f"conf not on main: {s.main_conf()}")
    expect(s.lines("confat-promote") == ["confat-promote A=2"], f"conf not on main before the promote: {s.lines('confat-promote')}")
    expect(len(s.lines("promote ")) == 1 and "isolate remove i1" in s.lines("isolate"), (s.lines("promote "), s.lines("isolate")))
    expect(not any(ln.startswith("docker compose") for ln in s.lines("docker")), "a landed batch restarted outside the promote")
    s.done()
    # a failed watch: the merge is reverted on main (a revert commit; main had moved), the head fails
    s = Scenario("conf-slice-fail")
    r = s.root()
    s.item(1, {"a.txt": "a\n"})
    s.root_branch("work/i1", {"configs/worldserver.conf": "A=2\n"})
    expect(s.rm("queue", "add", "1", "--kind", "slice", "--conf-branch", "work/i1").returncode == 0, "add")
    pre = s.git("rev-parse", "bots")
    Path(s.t / "watchfail").touch()
    s.drain()
    expect(s.qstate(1) == "failed" and s.lifecycle(1) == "in-progress", (s.qstate(1), s.lifecycle(1)))
    expect(s.lines("confat-promote") == ["confat-promote A=2"], "the conf was not merged for the promote")
    expect(s.main_conf() == "A=1", f"conf merge not reverted on main: {s.main_conf()}")
    expect(s.git("show", "-s", "--format=%s", "main", cwd=r).startswith("Revert"), s.git("log", "--oneline", cwd=r))
    expect(s.git("show", "main:notes.txt", cwd=r) == "moved by work/i1", "the revert dropped main's later commit")
    expect(s.git("rev-parse", "bots") == pre, "bots not reset")
    expect(any(ln.startswith("docker compose") and "up" in ln for ln in s.lines("docker")), "no re-stand")
    expect(not s.lines("isolate") and s.git("rev-parse", "--verify", "work/i1", cwd=r), "the conf branch was removed")
    s.done()


def tool_branch():
    """A companion branch that changes the boss-event compiler hands the guards its copy before the merge; a branch
    that touches another file under tools/ is refused at the gate."""
    s = Scenario("tool-branch")
    s.root()
    s.item(1, {"a.txt": "a\n"})
    rel = "tools/boss-event-compiler/compile_boss_events.py"
    s.root_branch("work/i1", {rel: "# compiler-v2\n"})
    out = s.rm("queue", "add", "1", "--kind", "slice", "--tool-branch", "work/i1").stdout
    expect("conf work/i1" in out, out)
    s.drain()
    expect(s.qstate(1) == "landed", s.qstate(1))
    expect(s.lines("compiler ") == ["compiler # compiler-v2"], s.lines("compiler "))
    s.done()
    s = Scenario("tool-branch-outside")
    s.root()
    s.item(1, {"a.txt": "a\n"})
    s.root_branch("work/i1", {rel: "# compiler-v2\n", "tools/other/x.py": "x\n"})
    res = s.rm("queue", "add", "1", "--kind", "slice", "--conf-branch", "work/i1", check=False)
    expect(res.returncode == 2 and "outside configs/ and tools/boss-event-compiler/" in res.stderr, res.stderr)
    s.done()


def conf_check():
    """The guards of a batch see a head's companion conf branch: the key its code reads is set by the branch, so the
    head passes before the merge; without the branch the same head is refused, and main is untouched."""
    s = Scenario("conf-check")
    r = s.root()
    s.item(1, {"a.txt": "a\n"})
    s.root_branch("work/i1", {"configs/worldserver.conf": "A=1\nNewKey=5\n"})
    Path(s.t / "needkey").write_text("NewKey")
    expect(s.rm("queue", "add", "1", "--kind", "slice", "--conf-branch", "work/i1").returncode == 0, "add")
    s.drain()
    expect(s.qstate(1) == "landed", s.qstate(1))
    expect(s.main_conf() == "A=1\nNewKey=5", s.main_conf())
    s.done()
    s = Scenario("conf-check-missing")
    r = s.root()
    s.item(1, {"a.txt": "a\n"})
    Path(s.t / "needkey").write_text("NewKey")
    expect(s.rm("queue", "add", "1", "--kind", "slice").returncode == 0, "add")
    s.drain()
    expect(s.qstate(1) == "failed" and not s.lines("promote "), (s.qstate(1), s.lines("promote ")))
    expect(s.main_conf() == "A=1", s.main_conf())
    s.done()


def conf_repo():
    """A repo head whose diff touches configs/ restarts live and watches; one that does not lands as before."""
    s = Scenario("conf-repo")
    r = s.root()
    s.item(3, None)
    s.root_branch("work/i3", {"configs/worldserver.conf": "A=3\n"})
    expect(s.rm("queue", "add", "3", "--kind", "repo").returncode == 0, "add 3")
    s.drain()
    expect(s.qstate(3) == "landed", s.qstate(3))
    expect(s.main_conf() == "A=3", s.main_conf())
    restarts = [ln for ln in s.lines("docker") if ln.startswith("docker compose") and "up" in ln]
    expect(len(restarts) == 1 and len(s.lines("watch")) == 1 and "isolate remove i3" in s.lines("isolate"),
           (restarts, s.lines("watch"), s.lines("isolate")))
    expect(not s.lines("promote"), "a repo head promoted")
    # no conf: no restart, no watch
    s.item(5, None)
    s.root_branch("work/i5", {"other.txt": "o\n"})
    expect(s.rm("queue", "add", "5", "--kind", "repo").returncode == 0, "add 5")
    s.drain()
    expect(s.qstate(5) == "landed" and "isolate remove i5" in s.lines("isolate"), s.qstate(5))
    expect(len([ln for ln in s.lines("docker") if ln.startswith("docker compose")]) == 1 and len(s.lines("watch")) == 1,
           "a repo head without a configs/ change restarted or watched")
    s.done()
    # a failed watch: reverted on main, restarted again, the head failed and its branch kept
    s = Scenario("conf-repo-fail")
    r = s.root()
    s.item(3, None)
    s.root_branch("work/i3", {"configs/worldserver.conf": "A=3\n"})
    expect(s.rm("queue", "add", "3", "--kind", "repo").returncode == 0, "add 3")
    Path(s.t / "watchfail").touch()
    s.drain()
    expect(s.qstate(3) == "failed" and s.lifecycle(3) == "in-progress", (s.qstate(3), s.lifecycle(3)))
    expect(s.main_conf() == "A=1", s.main_conf())
    expect(len([ln for ln in s.lines("docker") if ln.startswith("docker compose") and "up" in ln]) == 2, s.lines("docker"))
    expect(not s.lines("isolate") and s.git("rev-parse", "--verify", "work/i3", cwd=r), "the failed head's branch was removed")
    expect("crash-looping" in s.rm("queue", "log", "3").stdout, "watch output not in the head log")
    s.done()


def conf_gate():
    """`queue add` refuses a companion whose diff leaves configs/, whose tip moved, or that rides a repo head; a head
    whose companion moves after the approval fails without a merge."""
    s = Scenario("conf-gate")
    r = s.root()
    s.item(1, {"a.txt": "a\n"})
    s.root_branch("work/i1", {"configs/worldserver.conf": "A=2\n", "notes.txt": "x\n"})
    res = s.rm("queue", "add", "1", "--kind", "slice", "--conf-branch", check=False)
    expect(res.returncode == 2 and "outside configs/" in res.stderr and "notes.txt" in res.stderr, res.stderr)
    s.git("checkout", "-q", "work/i1", cwd=r)
    s.git("reset", "-q", "--hard", "main", cwd=r)
    (r / "configs/worldserver.conf").write_text("A=2\n")
    s.git("commit", "-qam", "conf only", cwd=r)
    tip = s.git("rev-parse", "HEAD", cwd=r)
    s.git("checkout", "-q", "main", cwd=r)
    res = s.rm("queue", "add", "1", "--kind", "slice", "--conf-branch", "--conf-sha", "deadbeef", check=False)
    expect(res.returncode == 2 and "not the approved" in res.stderr, res.stderr)
    res = s.rm("queue", "add", "1", "--kind", "slice", "--conf-branch", "work/none", check=False)
    expect(res.returncode == 2 and "does not exist" in res.stderr, res.stderr)
    s.item(2, None)
    s.root_branch("work/i2", {"configs/worldserver.conf": "A=9\n"}, move_main=False)
    res = s.rm("queue", "add", "2", "--kind", "repo", "--conf-branch", "work/i2", check=False)
    expect(res.returncode == 2 and "slice head" in res.stderr, res.stderr)
    expect(s.qstate(1) is None and s.qstate(2) is None, "a refused add inserted a row")
    expect(s.rm("queue", "add", "1", "--kind", "slice", "--conf-branch", "--conf-sha", tip[:10], check=False).returncode == 0, "add")
    # the companion moves after the approval: the head fails, nothing is merged or promoted
    s.git("checkout", "-q", "work/i1", cwd=r)
    (r / "configs/worldserver.conf").write_text("A=7\n")
    s.git("commit", "-qam", "late edit", cwd=r)
    s.git("checkout", "-q", "main", cwd=r)
    s.drain()
    expect(s.qstate(1) == "failed" and "moved after approval" in s.rm("queue", "log", "1").stdout, s.qstate(1))
    expect(s.main_conf() == "A=1" and not s.lines("promote"), (s.main_conf(), s.lines("promote")))
    # an unclean main fails the head before anything is replayed or built
    expect(s.rm("queue", "add", "1", "--kind", "slice", "--conf-branch", check=False).returncode == 0, "add again")
    (r / "configs/worldserver.conf").write_text("A=dirty\n")
    (s.t / "calls.log").write_text("")
    s.drain()
    expect(s.qstate(1) == "failed" and "uncommitted changes" in s.rm("queue", "log", "1").stdout, s.qstate(1))
    expect(not s.lines("env-of-integrate") and not s.lines("build "), "an unclean main was found after the replay")
    s.done()


def reap_stacks():
    """After a landed batch: a landed head's stopped, clean stack is reaped; a running or dirty one is left."""
    s = Scenario("reap")
    trees = {}
    for n in (1, 2, 3):
        s.item(n, {f"f{n}.txt": "x\n"})
        trees[n] = s.t / f"tree{n}"
        s.git("worktree", "add", "-q", str(trees[n]), f"slice/i{n}")
    (trees[3] / "leftover.txt").write_text("uncommitted\n")
    fake = s.t / "bin/stack"
    fake.write_text("""#!/bin/bash
if [ "$1" = list ]; then
    echo "SLICE BRANCH STATE BOTS AGE CLIENT HOLD"
    echo "i1 slice/i1 exited - 1h - held"
    echo "i2 slice/i2 running 5 1h - -"
    echo "i3 slice/i3 exited - 1h - -"
else
    echo "stack $*" >> "$CALLS"
fi
""")
    fake.chmod(0o755)
    for n in (1, 2, 3):
        expect(s.add(n).returncode == 0, "add")
    out = s.drain(WOW_QUEUE_STACK_CMD=str(fake))
    expect([s.qstate(n) for n in (1, 2, 3)] == ["landed"] * 3, out)
    calls = [ln for ln in s.lines("") if ln.startswith("stack ") or ln == "prune"]
    expect(calls == ["stack rm i1 --keep-branch", "prune"], calls)
    expect("stack i2 left: it is running" in out and "is not clean" in out, out)
    s.done()


def umbrella():
    s = Scenario("umbrella")
    s.item(1, {"a.txt": "a\n"}, plan="1. Run `echo hello-queue`. Expected: exit 0 and `hello-queue` in the output.\n")
    s.rm("record", "1", "--qualifier", "umbrella")
    s.item(2, {"b.txt": "b\n"}, plan="1. Run `echo hello-queue`. Expected: exit 0 and `hello-queue` in the output.\n")
    for n in (1, 2):
        expect(s.rm("queue", "add", str(n), "--kind", "slice", "--auto", check=False).returncode == 0, "add")
    s.drain()
    expect(s.qstate(1) == "landed", f"umbrella queue row is {s.qstate(1)}")
    expect(s.lifecycle(1) == "in-progress", f"umbrella item is {s.lifecycle(1)}")
    shown = s.rm("show", "1").stdout
    expect("integrated" in shown and "plan passed after landing" in shown, f"umbrella evidence missing: {shown}")
    expect(s.lifecycle(2) == "verified", f"plain item is {s.lifecycle(2)}")
    s.done()


SCENARIOS = [("umbrella", umbrella), ("reap-stacks", reap_stacks), ("two-sessions", two_sessions), ("conflict", conflict), ("auto-vplan", auto_vplan), ("auto-quota", auto_quota), ("auto-quota-api", auto_quota_api), ("auto-pace", auto_pace), ("auto-api-ledger", auto_api_ledger), ("auto-api-fail-json", auto_api_fail_json), ("auto-fail", auto_fail), ("auto-timeout", auto_timeout), ("auto-nonzero", auto_nonzero), ("plan-shapes", plan_shapes), ("lock", lock),
             ("rollback-bisect", rollback_bisect), ("schema-hold", schema_hold), ("tidy-after", tidy_after), ("boss-event-regenerated", boss_event_regenerated), ("promote-refused", promote_refused), ("guards-beside-build", guards_beside_build), ("phase-times", phase_times), ("rotation-blame", rotation_blame), ("daemon", daemon), ("daemon-reload", daemon_reload),
             ("conf-slice", conf_slice), ("conf-check", conf_check), ("tool-branch", tool_branch), ("conf-repo", conf_repo), ("conf-gate", conf_gate)]


JOBS = 6   # scenarios at once; each has its own temp repositories, roadmap and socket


def run_one(name):
    """One scenario in this process -> its exit code."""
    try:
        dict(SCENARIOS)[name]()
        print(f"ok {name}", flush=True)
        return 0
    except Exception as exc:   # noqa: BLE001 - report every scenario
        print(f"FAIL {name}: {exc}", flush=True)
        return 1


def main():
    """`selftest.py [scenario]...`: one named scenario runs here, several (default all) each in a process of its own."""
    names = sys.argv[1:] or [n for n, _ in SCENARIOS]
    unknown = [n for n in names if n not in dict(SCENARIOS)]
    if unknown:
        print(f"unknown scenario(s): {', '.join(unknown)}")
        return 2
    if len(names) == 1:
        return run_one(names[0])

    def child(name):
        p = subprocess.run([sys.executable, __file__, name], capture_output=True, text=True)
        print((p.stdout + p.stderr).rstrip(), flush=True)
        return p.returncode == 0

    with ThreadPoolExecutor(JOBS) as pool:
        ok = sum(pool.map(child, names))
    print(f"selftest: {ok}/{len(names)} ok")
    return 0 if ok == len(names) else 1


if __name__ == "__main__":
    sys.exit(main())
