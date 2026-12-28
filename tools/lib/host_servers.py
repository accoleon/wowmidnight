"""The slice worldservers this host runs and how many it has room for.

The live server (`wowmidnight-*`) is not counted. The room ends at `max_servers`, or earlier when the available memory
does not hold what one more server needs: the anonymous memory of the largest running slice's worldserver and db.

One Claude Code session has a share of that room. A server belongs to the session that started it (`record`, one file
per slice: pid, process start time, session id). A server without a record counts to the total only, and a caller with
no Claude session above it has no share limit.
Stdlib only.
"""
import os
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


def _read(path):
    try:
        with open(path, errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _stat_fields(proc, pid):
    """The /proc stat fields from field 3 on (the comm in field 2 may hold spaces)."""
    return _read(f"{proc}/{pid}/stat").rpartition(")")[2].split()


def _is_session(proc, pid):
    """A Claude Code session process (stack.sh claude_session_proc): not the daemon or a pty host."""
    try:
        exe = os.readlink(f"{proc}/{pid}/exe")
    except OSError:
        exe = ""
    if _read(f"{proc}/{pid}/comm").strip() != "claude" and "/claude/versions/" not in exe:
        return False
    return _read(f"{proc}/{pid}/cmdline").split("\0")[1:2] not in (["daemon"], ["bg-pty-host"])


def caller(env=None, proc=None):
    """{"pid", "start", "id"} of the Claude Code session this process works for, or None without one above it.

    The outermost session in the ancestry: a session that another one launched as its child (a dispatched run)
    counts for the launcher. The id is CLAUDE_CODE_SESSION_ID, which belongs to the nearest session, so it is left
    empty when the two differ.
    """
    env = os.environ if env is None else env
    proc = proc or env.get("STACK_PROC_ROOT") or "/proc"
    sessions, pid = [], os.getppid()
    while pid > 1 and len(sessions) < 64:
        fields = _stat_fields(proc, pid)
        if len(fields) < 20:
            break
        if _is_session(proc, pid):
            sessions.append((pid, fields[19]))
        pid = int(fields[1])
    if not sessions:
        return None
    sid = env.get("CLAUDE_CODE_SESSION_ID", "") if len(sessions) == 1 else ""
    return {"pid": sessions[-1][0], "start": sessions[-1][1], "id": sid}


def same_session(a, b):
    """The same process (its id changes on /clear) or the same id (the pid changes on a resume)."""
    return bool(a and b) and ((a["pid"], a["start"]) == (b["pid"], b["start"]) or bool(a["id"]) and a["id"] == b["id"])


def record(records, name, who):
    """Write whose server slice `name`'s is; without a session, drop an earlier start's record. Fail-soft."""
    path = os.path.join(records, name)
    try:
        if who is None:
            os.remove(path)
            return
        os.makedirs(records, exist_ok=True)
        with open(path, "w") as f:
            f.write(f"{who['pid']}\n{who['start']}\n{who['id']}\n")
    except OSError:
        pass


def owner(records, name):
    lines = _read(os.path.join(records, name)).split("\n")
    if len(lines) < 3 or not lines[0].isdigit():
        return None
    return {"pid": int(lines[0]), "start": lines[1], "id": lines[2]}


def by_session(records, names):
    """[(owner or None, [slice, ...])] of the running servers; None holds those without a record."""
    groups, rest = [], []
    for name in sorted(names):
        who = owner(records, name)
        if who is None:
            rest.append(name)
            continue
        group = next((g for g in groups if any(same_session(who, o) for o in g[0])), None)
        if group is None:
            groups.append(([who], [name]))
        else:
            group[0].append(who)
            group[1].append(name)
    return [(g[0][0], g[1]) for g in groups] + ([(None, rest)] if rest else [])


def share(doc, names, records, who, per_session):
    """Add the caller's share to `capacity`'s document: `host_server_room` becomes the smaller of both rooms."""
    mine = None
    if who is not None:
        mine = sorted(n for n in names if same_session(owner(records, n), who))
    doc.update(host_server_total_room=doc["host_server_room"], host_server_session_cap=int(per_session),
               host_servers_session=None if mine is None else len(mine))
    if mine is not None:
        doc["host_server_room"] = min(doc["host_server_room"], int(per_session) - len(mine))
    return doc, mine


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
