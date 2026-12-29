#!/usr/bin/python3
"""compile-service - the one compiler of this host: watches the source trees and compiles what changed.

It is the main process of the container `wowmidnight-compiler` (tools/build/compiler creates it). It runs as root to
give each build a mount namespace (compile-tree.sh); the build itself runs as the host user. Stdlib only.

Trees, by name:
  <slice>   STACKS/<slice>/tree, for every directory with a .env
  release   ROOT/release/src, the revision a landing builds (tools/build/release-container.sh checks it out)
  merge     ROOT/merge/src, bots with the committed head of one slice merged in: what a landing of it would compile
Objects are in ROOT/<name>/build, published executables in ROOT/<name>/out. The directory of a removed slice is deleted.

A build runs ahead: SETTLE seconds after the last change of a slice's src/, cmake/, CMakeLists.txt or HEAD. A request
(`tools/build/compiler build <name>`) waits for the build under way in that tree, then builds what is left. When a
slice's HEAD or bots moves, the merge of the two is compiled in the tree `merge`, for the objects it leaves in ccache.

Jobs: each real compile asks for one (compile-slot, through ccache's prefix command). There is one per processor. A free
job goes to the most urgent build - release, then request, then ahead, then merge - and among equals to the tree with
the fewest. Whoever waits for a tree lends it their urgency.

Socket ROOT/compiler.sock, one JSON object per line. {"op": "build", "tree": T, "env": {...}} is answered with
{"line": ...} for each line of output, then {"rc", "compiled", "cached", "seconds", "waited", "files"}.
{"op": "status"} and {"op": "reset", "tree": T} are answered with one object.
The service sleeps until the kernel reports a change: nothing in it polls. It starts again on changed code of its own,
between builds, and ends after --grace seconds without a slice and a build; whoever needs it starts it (compiler up).
Each build appends a line to ROOT/builds.jsonl and keeps its output in ROOT/<name>/build.log.
"""
import argparse
import asyncio
import collections
import ctypes
import hashlib
import json
import os
import re
import shutil
import signal
import struct
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SETTLE = float(os.environ.get("COMPILE_SETTLE", "0.7"))
RELEASE, REQUEST, AHEAD, MERGE = range(4)
KIND = ["release", "request", "ahead", "merge"]
SLOTS = os.environ.get("COMPILE_SLOTS", "/run/compile-slots.sock")
NAME = re.compile(r"[a-zA-Z0-9_-][a-zA-Z0-9._-]*")
# The settings of a tree's configure a request may carry; they stay with the tree (tools/tsan/tsan).
ENV_KEYS = ("TRINITY_BUILD_TYPE", "TRINITY_BUILD_TESTING", "TRINITY_USE_CCACHE", "TRINITY_EXTRA_CMAKE_ARGS")


def say(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


class Inotify:
    """Recursive watches; `callback(key)` for every change under a directory added with that key."""
    CLOSE_WRITE, MOVED, CREATE, DELETE = 0x8, 0xC0, 0x100, 0x200
    ONLYDIR, ISDIR, OVERFLOW, IGNORED = 0x01000000, 0x40000000, 0x4000, 0x8000

    def __init__(self, callback, overflow):
        self.libc = ctypes.CDLL(None, use_errno=True)
        self.fd = self.libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), "inotify_init1")
        self.callback, self.overflow = callback, overflow
        self.dirs = {}   # watch descriptor -> (key, path, only these names or None, recursive)
        asyncio.get_running_loop().add_reader(self.fd, self.read)

    def add(self, key, path, names=None, recursive=True):
        mask = self.CLOSE_WRITE | self.MOVED | self.CREATE | self.DELETE | self.ONLYDIR
        wd = self.libc.inotify_add_watch(self.fd, os.fsencode(path), mask)
        if wd < 0:
            if ctypes.get_errno() == 28:   # ENOSPC: fs.inotify.max_user_watches
                raise OSError(28, "no inotify watch left (fs.inotify.max_user_watches)")
            return
        self.dirs[wd] = (key, str(path), names, recursive)
        if recursive:
            with os.scandir(path) as it:
                for e in it:
                    if e.is_dir(follow_symlinks=False):
                        self.add(key, e.path)

    def drop(self, key):
        for wd in [w for w, d in self.dirs.items() if d[0] == key]:
            self.libc.inotify_rm_watch(self.fd, wd)
            del self.dirs[wd]

    def read(self):
        try:
            data = os.read(self.fd, 1 << 18)
        except BlockingIOError:
            return
        at, keys = 0, set()
        while at < len(data):
            wd, mask, _, size = struct.unpack_from("iIII", data, at)
            name = os.fsdecode(data[at + 16:at + 16 + size].rstrip(b"\0"))
            at += 16 + size
            if mask & self.OVERFLOW:
                return self.overflow()
            if mask & self.IGNORED:
                self.dirs.pop(wd, None)
            if wd not in self.dirs:
                continue
            key, path, names, recursive = self.dirs[wd]
            if names is not None and name not in names:
                continue
            if recursive and mask & self.ISDIR and mask & (self.CREATE | 0x80):
                try:
                    self.add(key, os.path.join(path, name))
                except FileNotFoundError:
                    pass
            # A file created is not written yet: its close or its rename follows.
            if mask & self.ISDIR or not mask & self.CREATE:
                keys.add(key)
        for key in keys:
            self.callback(key)


class Tree:
    def __init__(self, service, name, src):
        self.name, self.src, self.dir = name, src, service.root / name
        self.lock = asyncio.Lock()
        self.claims = collections.Counter()   # urgency -> who waits for or runs a build
        self.running = 0                      # jobs held
        self.timer = None
        self.last = None

    def urgency(self):
        return min((c for c, n in self.claims.items() if n), default=MERGE)

    def env(self):
        try:
            return json.loads((self.dir / "env.json").read_text())
        except FileNotFoundError:
            return {}


class Service:
    def __init__(self, a):
        self.root, self.stacks, self.gitdir = Path(a.root), Path(a.stacks), Path(a.gitdir)
        self.uid, self.gid, self.jobs = a.uid, a.gid, a.jobs or os.cpu_count()
        self.trees = {n: Tree(self, n, self.root / n / "src") for n in ("release", "merge")}
        self.slices = set()
        self.waiting = []          # (tree, writer) that ask for a job
        self.free = self.jobs
        self.heads = collections.OrderedDict()   # slices whose merge with bots is to be compiled, the latest last
        self.heads_wake = asyncio.Event()
        self.merged = collections.OrderedDict()  # tree ids compiled in `merge`
        self.active = 0            # builds and requests under way
        self.tasks = set()
        self.code = self.digest()
        self.grace, self.idle = a.grace, None

    # ---- jobs
    async def slot(self, reader, writer):
        tree = self.trees.get((await reader.readline()).decode().strip())
        if tree is None:
            return writer.close()
        entry = (tree, writer)
        self.waiting.append(entry)
        self.grant()
        await reader.read()   # returns when the compiler ends
        if entry in self.waiting:
            self.waiting.remove(entry)
        else:
            self.free += 1
            tree.running -= 1
        writer.close()
        self.grant()

    def grant(self):
        while self.free and self.waiting:
            entry = min(self.waiting, key=lambda e: (e[0].urgency(), e[0].running))
            self.waiting.remove(entry)
            entry[1].write(b"1")
            entry[0].running += 1
            self.free -= 1

    # ---- builds
    async def build(self, tree, urgency, emit=lambda line: None, env=None):
        asked = time.time()
        tree.claims[urgency] += 1
        self.active += 1
        self.rest()
        self.grant()
        try:
            async with tree.lock:
                if env is not None:
                    self.mkdir(tree.dir)
                    self.write(tree.dir / "env.json", json.dumps(env))
                return await self.compile(tree, urgency, emit, asked)
        finally:
            tree.claims[urgency] -= 1
            self.active -= 1
            self.reload()
            self.rest()

    async def compile(self, tree, urgency, emit, asked):
        started = time.time()
        stats = tree.dir / "ccache.log"
        self.mkdir(tree.dir / "build")
        stats.unlink(missing_ok=True)
        env = {"PATH": os.environ["PATH"], "MODE": "release" if tree.name == "release" else "slice", "JOBS": str(self.jobs),
               "PUBLISH": str(int(urgency == REQUEST)), "GIT_OPTIONAL_LOCKS": "0",
               "CCACHE_DIR": os.environ["CCACHE_DIR"], "CCACHE_MOUNT_DIR": os.environ["CCACHE_DIR"],
               "CCACHE_SLOPPINESS": os.environ["CCACHE_SLOPPINESS"], "CCACHE_MAXSIZE": os.environ["CCACHE_MAXSIZE"],
               "CCACHE_STATSLOG": str(stats), "CCACHE_PREFIX": str(HERE / "compile-slot"),
               "COMPILE_SLOTS": SLOTS, "COMPILE_TREE": tree.name, **tree.env()}
        proc = await asyncio.create_subprocess_exec(
            "bash", str(HERE / "compile-tree.sh"), str(tree.src), str(tree.dir / "build"), str(tree.dir / "out"),
            f"{self.uid}:{self.gid}", env=env, limit=1 << 24,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        with open(tree.dir / "build.log", "wb") as log:
            async for line in proc.stdout:
                log.write(line)
                text = line.decode(errors="replace").rstrip("\n")
                emit(text if len(text) < 1000 else f"{text[:160]} ... ({len(text)} characters, whole in build.log)")
        rc = await proc.wait()
        files, cached, source = [], 0, ""
        for line in stats.read_text().splitlines() if stats.exists() else []:
            if line.startswith("# "):
                source = line[2:]
            elif line == "cache_miss":
                files.append(source.removeprefix("/src/"))
            elif line in ("direct_cache_hit", "preprocessed_cache_hit"):
                cached += 1
        tree.last = {"at": int(started), "tree": tree.name, "kind": KIND[urgency], "rc": rc, "compiled": len(files),
                     "cached": cached, "seconds": round(time.time() - started, 1), "waited": round(started - asked, 1)}
        with open(self.root / "builds.jsonl", "a") as f:
            f.write(json.dumps({**tree.last, "files": files[:200]}) + "\n")
        say(f"{tree.name}: {KIND[urgency]} rc {rc}, {len(files)} compiled, {cached} cached, {tree.last['seconds']} s")
        return {**tree.last, "files": files}

    def mkdir(self, path):
        for p in [*reversed(path.parents), path]:
            if p.is_relative_to(self.root) and not p.exists():
                p.mkdir()
                os.chown(p, self.uid, self.gid)

    def write(self, path, text):
        path.write_text(text)
        os.chown(path, self.uid, self.gid)

    def spawn(self, coro):
        task = asyncio.create_task(coro)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    # ---- what changed
    def changed(self, key):
        """A watch fired: `stacks`, `code`, `bots`, `head:<slice>` or a slice's name."""
        if key == "stacks":
            return self.scan()
        if key == "code":
            return self.reload()
        if key == "bots":
            for name in self.slices:
                self.want_merge(name)
            return
        name = key.removeprefix("head:")
        if key != name:
            self.want_merge(name)
        tree = self.trees.get(name)
        if tree is None:
            return
        if tree.timer:
            tree.timer.cancel()
        tree.timer = asyncio.get_running_loop().call_later(SETTLE, self.ahead, tree)

    def ahead(self, tree):
        tree.timer = None
        # A build ahead that waits for the lock already reads whatever changes until it starts.
        if tree.claims[AHEAD] < 1 + tree.lock.locked():
            self.spawn(self.build(tree, AHEAD))

    def scan(self):
        """The slices there are now: watch the new ones, forget the removed ones."""
        for d in self.stacks.iterdir():   # a new slice gets its .env last
            if d.is_dir() and not (d / ".env").exists():
                self.inotify.add("stacks", d, names={".env"}, recursive=False)
        now = {d.name for d in self.stacks.iterdir()
               if NAME.fullmatch(d.name) and d.name not in ("release", "merge")
               and (d / ".env").is_file() and (d / "tree/.git").is_file()}
        for name in now - self.slices:
            src = self.stacks / name / "tree"
            try:
                git = Path((src / ".git").read_text().removeprefix("gitdir: ").strip())
                for sub in ("src", "cmake"):
                    self.inotify.add(name, src / sub)
                self.inotify.add(name, src, names={"CMakeLists.txt"}, recursive=False)
                self.inotify.add(f"head:{name}", git / "logs", names={"HEAD"}, recursive=False)
            except FileNotFoundError:   # half made or half removed: the next scan sees it
                self.forget(name)
                continue
            self.trees[name] = Tree(self, name, src)
            say(f"{name}: watched")
            self.changed(f"head:{name}")
        self.slices |= now & self.trees.keys()
        for name in self.slices - now:
            say(f"{name}: gone")
            self.forget(name)
            self.slices.discard(name)
            tree = self.trees.pop(name)
            if tree.timer:
                tree.timer.cancel()
            self.heads.pop(name, None)
        for d in self.root.iterdir():
            if d.is_dir() and d.name not in self.trees and d.name not in now:
                shutil.rmtree(d, ignore_errors=True)
        self.rest()

    def rest(self):
        """End after `grace` seconds in which there is no slice and no build."""
        if self.idle:
            self.idle.cancel()
            self.idle = None
        if not self.slices and not self.active:
            self.idle = asyncio.get_running_loop().call_later(self.grace, self.end)

    def end(self):
        say("no slice and no build: ending (tools/build/compiler starts it again)")
        (self.root / "compiler.sock").unlink(missing_ok=True)
        os._exit(0)

    def forget(self, name):
        self.inotify.drop(name)
        self.inotify.drop(f"head:{name}")

    def overflow(self):
        say("the kernel dropped change events: every tree is built again")
        for name in list(self.slices):
            self.changed(f"head:{name}")

    # ---- the merge of bots and a slice's head
    def want_merge(self, name):
        self.heads[name] = None
        self.heads.move_to_end(name)
        self.heads_wake.set()

    async def git(self, *args, cwd=None):
        env = {"PATH": os.environ["PATH"], "HOME": "/tmp", "GIT_OPTIONAL_LOCKS": "0",
               **{f"GIT_{w}_{k}": v for w in ("AUTHOR", "COMMITTER") for k, v in (("NAME", "compiler"), ("EMAIL", "compiler@localhost"))}}
        proc = await asyncio.create_subprocess_exec(*args, cwd=cwd, env=env, user=self.uid, group=self.gid,
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        out = (await proc.communicate())[0].decode(errors="replace").strip()
        return proc.returncode, out

    async def merges(self):
        tree = self.trees["merge"]
        while True:
            if not self.heads:
                self.heads_wake.clear()
                await self.heads_wake.wait()
            await asyncio.sleep(SETTLE)   # a rebase moves HEAD once per commit
            name = self.heads.popitem()[0]
            if name in self.slices:
                try:
                    await self.merge(tree, name)
                except OSError as exc:
                    say(f"{name}: merge with bots not compiled: {exc}")

    async def merge(self, tree, name):
        self.mkdir(tree.dir)
        clone = str(tree.src)
        rc, bots = await self.git("git", "-C", str(self.gitdir), "rev-parse", "refs/heads/bots")
        rh, head = await self.git("git", "-C", str(self.stacks / name / "tree"), "rev-parse", "HEAD")
        if rc or rh or (await self.git("git", "-C", str(self.gitdir), "merge-base", "--is-ancestor", head, bots))[0] == 0:
            return
        if not tree.src.is_dir():
            await self.git("bash", str(HERE / "compile-clone.sh"), str(self.gitdir), clone, "bots", bots)
        rc, out = await self.git("git", "-C", clone, "merge-tree", "--write-tree", bots, head)
        if rc:
            return say(f"{name}: does not merge with bots cleanly, nothing compiled ahead")
        if out in self.merged:
            return
        rc, commit = await self.git("git", "-C", clone, "commit-tree", "-p", bots, "-p", head, "-m", f"bots + {name}", out)
        if rc == 0:
            async with tree.lock:
                rc, commit = await self.git("bash", str(HERE / "compile-clone.sh"), str(self.gitdir), clone, "bots", commit)
        if rc:
            return say(f"{name}: merge with bots not checked out: {commit}")
        if (await self.build(tree, MERGE))["rc"] == 0:
            self.merged[out] = None
            await self.git("git", "-C", clone, "-c", "gc.autoDetach=false", "gc", "--auto", "--quiet")
            while len(self.merged) > 200:
                self.merged.popitem(last=False)

    # ---- the socket
    async def client(self, reader, writer):
        def send(obj):
            if not writer.is_closing():
                writer.write((json.dumps(obj) + "\n").encode())
        try:
            line = await reader.readline()
            if not line:   # somebody only asked whether the service is up
                return
            req = json.loads(line)
            op, tree = req.get("op"), self.trees.get(req.get("tree"))
            if op != "status" and tree is None:
                self.scan()
                tree = self.trees.get(req.get("tree"))
            if op == "status":
                send(self.status())
            elif tree is None:
                send({"rc": 2, "error": f"no tree '{req.get('tree')}' (a slice needs a .env and a tree/)"})
            elif op == "build":
                env = {k: v for k, v in (req.get("env") or {}).items() if k in ENV_KEYS}
                send(await self.build(tree, RELEASE if tree.name == "release" else REQUEST,
                                      lambda line: send({"line": line}), env))
            elif op == "reset":
                async with tree.lock:
                    shutil.rmtree(tree.dir / "build", ignore_errors=True)
                    shutil.rmtree(tree.dir / "out", ignore_errors=True)
                send({"rc": 0})
            else:
                send({"rc": 2, "error": f"unknown op '{op}'"})
            await writer.drain()
        except (ConnectionError, ValueError) as exc:
            say(f"request failed: {exc!r}")
        finally:
            writer.close()

    def status(self):
        return {"rc": 0, "jobs": self.jobs, "running": self.jobs - self.free, "waiting": len(self.waiting),
                "active": self.active, "watches": len(self.inotify.dirs),
                "trees": [{"tree": t.name, "building": t.lock.locked(), "jobs": t.running, "last": t.last}
                          for t in self.trees.values()]}

    def digest(self):
        return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()

    def reload(self):
        """Start again on changed code of this file, between builds. Every other script is read when it runs."""
        try:
            if self.active or self.digest() == self.code:
                return
            compile(Path(__file__).read_text(), __file__, "exec")
        except (OSError, SyntaxError):   # half written: its last write comes back here
            return
        say("the code changed: starting again")
        os.execv(sys.executable, [sys.executable, "-I", *sys.argv])

    async def run(self):
        ccache = os.environ["CCACHE_DIR"]
        if os.stat(ccache).st_uid != self.uid:
            os.chown(ccache, self.uid, self.gid)
        self.inotify = Inotify(self.changed, self.overflow)
        self.inotify.add("stacks", self.stacks, recursive=False)
        self.inotify.add("code", HERE, names={Path(__file__).name}, recursive=False)
        self.inotify.add("bots", self.gitdir / "logs/refs/heads", names={"bots"}, recursive=False)
        for path, handler in ((SLOTS, self.slot), (str(self.root / "compiler.sock"), self.client)):
            Path(path).unlink(missing_ok=True)
            await asyncio.start_unix_server(handler, path, limit=1 << 20, backlog=1024)
            os.chmod(path, 0o666 if path == SLOTS else 0o600)
            os.chown(path, self.uid, self.gid)
        say(f"{self.jobs} jobs, trees in {self.stacks}, objects in {self.root}")
        log = self.root / "builds.jsonl"
        if log.exists() and log.stat().st_size > 8 << 20:
            self.write(log, "\n".join(log.read_text().splitlines()[-5000:]) + "\n")
        self.scan()
        await self.merges()


async def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--root", required=True)
    p.add_argument("--stacks", required=True)
    p.add_argument("--gitdir", required=True)
    p.add_argument("--uid", type=int, required=True)
    p.add_argument("--gid", type=int, required=True)
    p.add_argument("--jobs", type=int, default=0)
    p.add_argument("--grace", type=float, default=600)
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, lambda: os._exit(0))
    await Service(p.parse_args()).run()


if __name__ == "__main__":
    asyncio.run(main())
