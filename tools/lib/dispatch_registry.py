"""The run registry of tools/dispatch/dispatch: one directory per dispatched run under $RUNTIME_ROOT/dispatch/.

`<run>/meta.json` holds the run's agent, model, item, description, session id, config dir, cwd and, while a
`claude-api -p` process runs, its `pid` and `proc_start` (field 22 of /proc/<pid>/stat, so a reused pid does not
match). A run is live while `ended_at` is null and that pid exists with that start time; a dead pid is not live
even when the dispatcher was killed before it could write `ended_at`.

The run's transcript is the top-level session transcript `<config_dir>/projects/<project>/<session_id>.jsonl`
(a dispatched run is its own session, not an Agent-tool subagent).

Used by tools/dispatch/dispatch, tools/usage/usage (live_slices_split, agents) and tools/progress/progress.
Stdlib only.
"""
import json
import os
from pathlib import Path

import claude_sessions

META = "meta.json"
PROMPTS = "prompts"   # the hook's redirected prompts; not a run


def runs_dir(runtime_root):
    return Path(runtime_root) / "dispatch"


def load_runs(root):
    """Every run's meta dict (with `run` = its directory name and `dir`), oldest first; unreadable ones skipped."""
    out = []
    root = Path(root)
    if not root.is_dir():
        return out
    for d in sorted(root.iterdir()):
        if not d.is_dir() or d.name == PROMPTS:
            continue
        try:
            meta = json.loads((d / META).read_text())
        except (OSError, ValueError):
            continue
        if isinstance(meta, dict):
            meta["run"], meta["dir"] = d.name, str(d)
            out.append(meta)
    return out


def is_live(meta):
    """True while the run's claude process runs: no `ended_at`, and its pid exists with the recorded start time."""
    if meta.get("ended_at") or not meta.get("pid") or meta.get("proc_start") is None:
        return False
    return claude_sessions.proc_start(meta["pid"]) == str(meta["proc_start"])


def live_runs(root, agent=None):
    return [m for m in load_runs(root) if is_live(m) and (agent is None or m.get("agent") == agent)]


def transcript(meta, configs=()):
    """The run's session transcript, or None before Claude Code wrote it: `<cfg>/projects/*/<session_id>.jsonl`
    under the run's `config_dir` (else each of `configs`); the most recently written one."""
    sid = meta.get("session_id")
    if not sid:
        return None
    dirs = [meta["config_dir"]] if meta.get("config_dir") else list(configs)
    hits = []
    for cfg in dirs:
        hits += [p for p in Path(cfg, "projects").glob(f"*/{sid}.jsonl") if p.is_file()]
    return max(hits, key=os.path.getmtime) if hits else None
