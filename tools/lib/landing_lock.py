#!/usr/bin/env python3
"""landing_lock - the ONE repo lock every landing takes (item 720).

`$RUNTIME_ROOT/locks/landing.lock` (override: $WOW_LANDING_LOCK) is flock'd by `framework/work integrate|promote`,
`tools/isolate/isolate remove` and the merge-queue drainer, so two landings never interleave. The holder writes
`pid<TAB>what<TAB>since` into the sidecar `<lock>.holder` so a waiter can name it. A manual landing blocks waiting
(printing `waiting for the landing lock (held by pid P: <what>)` once); `--no-wait` exits 3 instead.

A process the holder spawned inherits $WOW_LANDING_LOCK_HELD=<holder pid> and does not lock again (the drainer runs
`work integrate` while it holds the lock for the whole drain).

Python: `with landing_lock.hold("what", wait=True): ...`. Anything else: `landing_lock.py exec --what W [--no-wait] -- CMD...`
runs CMD under the lock and exits with its status (the Bun isolate CLI uses this). Stdlib only.
"""
import fcntl
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

HELD_ENV = "WOW_LANDING_LOCK_HELD"
EXIT_BUSY = 3


def runtime_root():
    if os.environ.get("RUNTIME_ROOT"):
        return Path(os.environ["RUNTIME_ROOT"])
    here = Path(__file__).resolve().parent
    out = subprocess.run(["git", "-C", str(here), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                         capture_output=True, text=True)
    main = Path(out.stdout.strip()).parent if out.returncode == 0 and out.stdout.strip() else here.parents[1]
    return main.parent / "wowmidnight-runtime"


def lock_path():
    return Path(os.environ["WOW_LANDING_LOCK"]) if os.environ.get("WOW_LANDING_LOCK") \
        else runtime_root() / "locks" / "landing.lock"


def _pid_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def holder(path=None):
    """(pid, what, since) from the sidecar, or None."""
    side = Path(str(path or lock_path()) + ".holder")
    try:
        pid, what, since = side.read_text().rstrip("\n").split("\t", 2)
        return int(pid), what, since
    except (OSError, ValueError):
        return None


class Busy(Exception):
    pass


@contextmanager
def hold(what, wait=True, out=sys.stdout):
    """Take the landing lock for the block. Re-entrant for a child of the holder. Raises Busy when not wait."""
    held = os.environ.get(HELD_ENV)
    if held and held.isdigit() and _pid_alive(int(held)):
        yield
        return
    path = lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            h = holder(path)
            who = f"pid {h[0]}: {h[1]}" if h else "unknown holder"
            if not wait:
                print(f"landing lock busy (held by {who})", file=sys.stderr)
                raise Busy(who)
            print(f"waiting for the landing lock (held by {who})", file=out, flush=True)
            fcntl.flock(fd, fcntl.LOCK_EX)
        side = Path(str(path) + ".holder")
        side.write_text(f"{os.getpid()}\t{what}\t{time.strftime('%Y-%m-%dT%H:%M:%S%z')}\n")
        os.environ[HELD_ENV] = str(os.getpid())
        try:
            yield
        finally:
            os.environ.pop(HELD_ENV, None)
            try:
                side.unlink()
            except OSError:
                pass
    finally:
        os.close(fd)   # releases the flock


def main(argv):
    if not argv or argv[0] != "exec" or "--" not in argv:
        print("usage: landing_lock.py exec --what W [--no-wait] -- CMD...", file=sys.stderr)
        return 2
    i = argv.index("--")
    opts, cmd = argv[1:i], argv[i + 1:]
    what = opts[opts.index("--what") + 1] if "--what" in opts else " ".join(cmd)[:80]
    try:
        with hold(what, wait="--no-wait" not in opts):
            return subprocess.run(cmd).returncode
    except Busy:
        return EXIT_BUSY


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
