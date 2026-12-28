"""The slice worldservers this host runs and how many it has room for.

The live server (`wowmidnight-*`) is not counted. The room ends at `max_servers`, or earlier when the available memory
does not hold what one more server needs: the anonymous memory of the largest running slice's worldserver and db.
Stdlib only.
"""
import re
import subprocess

DEFAULT_NEED = 8 * 2 ** 30      # what one more server needs while no running one can be measured
NAME_RE = re.compile(r"wow-(.+)-(worldserver|db)")
CGROUPS = ("/sys/fs/cgroup/system.slice/docker-{}.scope/memory.stat", "/sys/fs/cgroup/docker/{}/memory.stat")


def containers():
    """{slice: {"worldserver" | "db": container id}} of the running slice containers; None when docker does not answer."""
    try:
        p = subprocess.run(["docker", "ps", "--no-trunc", "--format", "{{.ID}} {{.Names}}"],
                           capture_output=True, text=True, timeout=1)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if p.returncode != 0:
        return None
    out = {}
    for line in p.stdout.splitlines():
        cid, _, name = line.partition(" ")
        m = NAME_RE.fullmatch(name)
        if m:
            out.setdefault(m[1], {})[m[2]] = cid
    return out


def anon_bytes(cid, cgroups=CGROUPS):
    """The container's anonymous memory, 0 when unreadable (its page cache is reclaimable, so it is not counted)."""
    for path in cgroups:
        try:
            with open(path.format(cid)) as f:
                return next(int(line.split()[1]) for line in f if line.startswith("anon "))
        except (OSError, ValueError, StopIteration):
            continue
    return 0


def available_bytes(path="/proc/meminfo"):
    with open(path) as f:
        return next(int(line.split()[1]) * 1024 for line in f if line.startswith("MemAvailable:"))


def capacity(servers, available, need, max_servers):
    """The `pace --json` fields of `servers` running worldservers."""
    cap = min(int(max_servers), servers + int(available // need))
    return {"host_servers": servers, "host_server_cap": cap, "host_server_room": cap - servers,
            "host_mem_available_gb": round(available / 2 ** 30, 1), "host_server_need_gb": round(need / 2 ** 30, 1)}


def status(max_servers):
    """-> (capacity fields, names of the slices whose worldserver runs), or ({}, set()) when it cannot be read."""
    found = containers()
    if found is None:
        return {}, set()
    names = {n for n, c in found.items() if "worldserver" in c}
    need = max((sum(anon_bytes(cid) for cid in found[n].values()) for n in names), default=0) or DEFAULT_NEED
    try:
        available = available_bytes()
    except (OSError, ValueError, StopIteration):
        return {}, set()
    return capacity(len(names), available, need, max_servers), names
