"""Whether the Claude Code session that owns a subagent transcript is still running.

Claude Code keeps `<config>/sessions/<pid>.json` (`pid`, `sessionId`, `procStart`) for each running session.
`procStart` is field 22 of `/proc/<pid>/stat`, the process start time in clock ticks, so a reused pid does not
match. A subagent run lives and dies with its parent session; a headless `claude -p` run may not register, so a
transcript with no registry entry for its parent counts as live only while it is being written.

Used by tools/usage/usage (live_slices) and tools/progress/progress (load_run).
"""
import json
import os
from pathlib import Path

UNREGISTERED_LIVE_S = 20 * 60   # an unregistered parent's transcript stays live this long after its last write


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
