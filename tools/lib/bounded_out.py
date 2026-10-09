"""bounded_out.py - stdlib port of the shared bounded model-facing output contract
(roadmap item 384), twin of `tools/lib/bounded-out.sh` and `tools/lib/bounded-out.ts`.

The first line is a VERDICT (`ok|fail <what> exit=N`), then the relevant evidence - the FIRST
error line(s) plus the LAST ~25 lines, with an explicit elision marker - and, when anything was
cut, a last line naming the full output file. Default bound: ~3000 bytes / 40 lines total.

Authoritative `--json` output is NOT this: it stays on stdout, unbounded, separate from the
human text. This module bounds the human text only.

The full output goes to
  ${CLAUDE_SCRATCHPAD:-/tmp/claude-$(id -u)}/wow-cli-out/<what>-<UTC>-<pid>.log
when that directory is creatable, else ${XDG_RUNTIME_DIR:-/tmp}/wow-cli-out/. Never inside the
repo. Files older than 24 h in that directory are swept on every write.
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path

LIMIT = 40
MAX_BYTES = 3000
TAIL = 25
ERR_CONTEXT = 5

# The first line that looks like an error becomes the head of the error block.
_ERR_RE = re.compile(
    rb"error|fail|fatal|exception|cannot|undefined reference|not found",
    re.IGNORECASE,
)


def _slug(what: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "-", what)


def _candidate_dirs() -> list[Path]:
    base = os.environ.get("CLAUDE_SCRATCHPAD") or f"/tmp/claude-{os.getuid()}"
    xdg = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
    return [Path(base) / "wow-cli-out", Path(xdg) / "wow-cli-out"]


def _writable_dir() -> Path | None:
    for dir_ in _candidate_dirs():
        try:
            dir_.mkdir(parents=True, exist_ok=True)
            return dir_
        except OSError:
            continue
    return None


def _sweep(dir_: Path) -> None:
    """Delete *.log older than 24 h in the directory, best effort."""
    try:
        now = time.time()
        for entry in dir_.glob("*.log"):
            try:
                if now - entry.stat().st_mtime > 24 * 60 * 60:
                    entry.unlink()
            except OSError:
                pass
    except OSError:
        pass


def store_full_output(what: str, data: bytes) -> str | None:
    """Persist the full text; return the absolute path, or None when no directory is writable."""
    dir_ = _writable_dir()
    if dir_ is None:
        return None
    _sweep(dir_)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    path = dir_ / f"{_slug(what)}-{stamp}-{os.getpid()}.log"
    try:
        path.write_bytes(data)
    except OSError:
        return None
    return str(path)


def _split_lines(text: bytes) -> list[bytes]:
    if not text:
        return []
    if text.endswith(b"\n"):
        text = text[:-1]
    return text.split(b"\n")


def line_count(data: bytes) -> int:
    """The number of lines the contract would report for `data` (matches `render`/the bash twin)."""
    return len(_split_lines(data))


def is_over_bound(data: bytes, *, limit: int = LIMIT, max_bytes: int = MAX_BYTES) -> bool:
    """True when `data` would be cut by the default bound (used to skip the render when short)."""
    return len(_split_lines(data)) > limit or len(data) > max_bytes


def render(
    what: str,
    exit_code: int,
    data: bytes | str,
    *,
    limit: int = LIMIT,
    max_bytes: int = MAX_BYTES,
    tail: int = TAIL,
    err_context: int = ERR_CONTEXT,
    full: bool = False,
) -> bytes:
    """Render merged stdout+stderr `data` under the bounded contract.

    `exit_code` is the wrapped command's; it is reported in the verdict and never changed here.
    When anything was cut the full text is written to a file and its path appended as the last
    line.
    """
    if isinstance(data, str):
        data = data.encode("utf-8", "surrogateescape")

    verdict = "ok" if exit_code == 0 else "fail"
    head = f"{verdict} {what} exit={exit_code}".encode()
    total = len(_split_lines(data))
    nbytes = len(data)

    if full or (total <= limit and nbytes <= max_bytes):
        out = head + b"\n" + data
        if data and not data.endswith(b"\n"):
            out += b"\n"
        return out

    lines = _split_lines(data)
    tail_n = min(tail, limit)
    err_idx = -1
    if exit_code != 0:
        for idx, line in enumerate(lines):
            if _ERR_RE.search(line):
                err_idx = idx
                break

    have_err = False
    err_count = 0
    if err_idx >= 0:
        err_ctx = min(err_context, limit)
        err_count = min(err_ctx, total - err_idx)
        have_err = err_count > 0
        if limit - err_count < tail_n:
            tail_n = limit - err_count
    tail_n = max(0, min(tail_n, total))
    tail_start = total - tail_n
    if have_err and tail_start <= err_idx:
        tail_n = min(total - err_idx, limit)
        tail_start = total - tail_n
        err_count = 0
        have_err = False

    selected: list[int] = []
    if have_err:
        selected.extend(range(err_idx, err_idx + err_count))
    selected.extend(range(tail_start, total))

    def shown_bytes() -> int:
        return sum(len(lines[i]) + 1 for i in selected)

    while len(selected) > 1 and shown_bytes() > max_bytes:
        selected.pop(0)

    shown = len(selected)
    elided = total - shown
    out: list[bytes] = [head]

    if elided <= 0:
        out.extend(lines[i] for i in selected)
    elif shown == 0:
        out.append(f"… {elided} lines elided …".encode())
    else:
        split = -1
        for i in range(1, len(selected)):
            if selected[i] != selected[i - 1] + 1:
                split = i
                break
        if split < 0:
            out.append(f"… {elided} lines elided …".encode())
            out.extend(lines[i] for i in selected)
        else:
            out.extend(lines[selected[i]] for i in range(split))
            out.append(f"… {elided} lines elided …".encode())
            out.extend(lines[selected[i]] for i in range(split, len(selected)))

    path = store_full_output(what, data)
    if path:
        out.append(f"full output: {path} ({nbytes} bytes, {total} lines)".encode())
    return b"\n".join(out) + b"\n"
