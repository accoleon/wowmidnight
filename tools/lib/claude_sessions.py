"""Whether the Claude Code session that owns a subagent transcript is still running.

Claude Code keeps `<config>/sessions/<pid>.json` (`pid`, `sessionId`, `procStart`) for each running session.
`procStart` is field 22 of `/proc/<pid>/stat`, the process start time in clock ticks, so a reused pid does not
match. A subagent run lives and dies with its parent session; a headless `claude -p` run may not register, so a
transcript with no registry entry for its parent counts as live only while it is being written.

A run also ends without its parent: Claude Code stops writing its transcript when the user interrupts it (a
harness row `[Request interrupted by user for tool use]` closes the file and `.meta.json` gets no `finished`), so
`run_end` reads the transcript's tail, and a run unwritten for IDLE_END_S is treated as ended too.

Used by tools/usage/usage (live_slices) and tools/progress/progress (load_run).
"""
import json
import os
from pathlib import Path

UNREGISTERED_LIVE_S = 20 * 60   # an unregistered parent's transcript stays live this long after its last write
IDLE_END_S = 45 * 60            # an unfinished run unwritten this long has ended; a slice's longest quiet wait (a build) is ~30 min
TAIL_BYTES = 8192
INTERRUPT_TEXT = "[Request interrupted by user"


def proc_start(pid):
    """Field 22 of /proc/<pid>/stat as a string, or None when the pid does not exist."""
    try:
        with open(f"/proc/{int(pid)}/stat") as f:
            stat = f.read()
    except (OSError, ValueError):
        return None
    fields = stat[stat.rindex(")") + 2:].split()   # the comm field may hold spaces and parentheses
    return fields[19] if len(fields) > 19 else None


def registered_sessions(config_dir):
    """{sessionId: alive} from `<config_dir>/sessions/*.json`; alive is the pid existing with the same procStart."""
    out = {}
    for p in Path(config_dir, "sessions").glob("*.json"):
        try:
            rec = json.loads(p.read_text())
            sid, pid, start = rec["sessionId"], rec["pid"], str(rec["procStart"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
        out[sid] = out.get(sid, False) or proc_start(pid) == start
    return out


def config_dir_of(transcript):
    """<config> of `<config>/projects/<project>/<session>/subagents/agent-*.jsonl`."""
    return Path(transcript).parents[4]


def parent_state(transcript, mtime, now, registry=None):
    """'alive' (a live registered parent), 'unregistered' (no registry entry and written within
    UNREGISTERED_LIVE_S: treated as live) or 'gone' (a dead parent, or an old unregistered transcript).
    `registry` is registered_sessions() of the transcript's config dir, read here when omitted."""
    if registry is None:
        registry = registered_sessions(config_dir_of(transcript))
    session = Path(transcript).parents[1].name
    if session in registry:
        return "alive" if registry[session] else "gone"
    return "unregistered" if now - mtime <= UNREGISTERED_LIVE_S else "gone"


def parent_gone(transcript, mtime, now, registry=None):
    return parent_state(transcript, mtime, now, registry) == "gone"


def last_row(transcript):
    """The transcript's last JSON row (a dict), reading only its final TAIL_BYTES; None when unreadable."""
    try:
        with open(transcript, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - TAIL_BYTES))
            data = f.read()
    except OSError:
        return None
    for line in reversed(data.decode("utf-8", errors="replace").splitlines()):
        try:
            row = json.loads(line)
        except ValueError:
            continue    # a partial first line of the tail, or a torn write
        if isinstance(row, dict):
            return row
    return None


def is_interrupt_row(row):
    """A harness row that closes a run the user stopped (TaskStop, Esc): type user, text `[Request interrupted ...`."""
    if not isinstance(row, dict) or row.get("type") != "user":
        return False
    content = (row.get("message") or {}).get("content")
    if isinstance(content, list):
        content = "".join(b.get("text", "") for b in content if isinstance(b, dict))
    return isinstance(content, str) and content.startswith(INTERRUPT_TEXT)


def run_end(transcript, mtime, now, finished=False):
    """Why an unfinished run is over: 'finished' (the meta says so), 'interrupted' (its last row is an interruption)
    or 'idle' (unwritten for IDLE_END_S); None while it runs."""
    if finished:
        return "finished"
    if now - mtime > IDLE_END_S:
        return "idle"
    return "interrupted" if is_interrupt_row(last_row(transcript)) else None
