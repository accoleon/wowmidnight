#!/usr/bin/env python3
"""bounded_out_selftest.py - selftest for tools/lib/bounded_out.py, the Python port of the
bounded model-facing output contract (roadmap item 384). Offline: no docker, no network, no model.

Vectors (mirrored by tools/tests/bounded-out.sh and bounded-out.test.ts): long success, long
failure with the error in the middle, short output unchanged (verdict + text, no file line),
retrieval of the named full-output file, and stdout/stderr merged.

Invoked by tools/tests/bounded-out-py.sh.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "lib"))
import bounded_out  # noqa: E402

FAILED = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global FAILED
    if ok:
        print(f"PASS  {name}")
    else:
        print(f"FAIL  {name}\n      {detail}", file=sys.stderr)
        FAILED = 1


def contains(name: str, needle: bytes, haystack: bytes) -> None:
    check(name, needle in haystack, f"missing {needle!r} in {haystack!r}")


def absent(name: str, needle: bytes, haystack: bytes) -> None:
    check(name, needle not in haystack, f"unexpected {needle!r} in {haystack!r}")


def path_of(text: bytes) -> str:
    for line in text.split(b"\n"):
        if line.startswith(b"full output: "):
            return line.split(b" ", 2)[2].split(b" (", 1)[0].decode()
    return ""


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["CLAUDE_SCRATCHPAD"] = str(Path(tmp) / "scratch")

        # --- 1. long success: elision + readable full file --------------------------
        long = b"".join(b"line %d\n" % i for i in range(1, 101))
        out = bounded_out.render("long-py", 0, long)
        contains("long success: verdict", b"ok long-py exit=0", out)
        check("long success: verdict is first line", out.split(b"\n", 1)[0] == b"ok long-py exit=0")
        contains("long success: elision marker", b"lines elided", out)
        contains("long success: tail kept", b"line 100\n", out)
        absent("long success: head cut", b"\nline 1\n", out)
        contains("long success: full-output path", b"full output:", out)
        ok_path = path_of(out)
        check("long success: full file exists", bool(ok_path) and os.path.isfile(ok_path), ok_path)
        if ok_path and os.path.isfile(ok_path):
            check("long success: full file complete", Path(ok_path).read_bytes() == long)
            contains("long success: full file has first line", b"line 1\n", Path(ok_path).read_bytes())

        # --- 2. long failure, error in the middle -----------------------------------
        fail_text = (
            b"".join(b"pre %d\n" % i for i in range(1, 21))
            + b"ERROR: boom happened here\n"
            + b"".join(b"post %d\n" % i for i in range(1, 61))
        )
        out = bounded_out.render("long-failure-py", 7, fail_text)
        contains("long failure: wrapped exit code", b"fail long-failure-py exit=7", out)
        contains("long failure: first error kept", b"ERROR: boom happened here", out)
        contains("long failure: tail kept", b"post 60\n", out)
        absent("long failure: the first line is cut", b"\npre 1\n", out)
        contains("long failure: elision marker", b"lines elided", out)
        contains("long failure: full-output path", b"full output:", out)
        fail_path = path_of(out)
        check("long failure: full file exists", bool(fail_path) and os.path.isfile(fail_path), fail_path)
        if fail_path and os.path.isfile(fail_path):
            check("long failure: full file complete", Path(fail_path).read_bytes() == fail_text)
            contains("long failure: full file keeps the error",
                     b"ERROR: boom happened here", Path(fail_path).read_bytes())

        # --- 3. short output unchanged (verdict + text, no file line) ----------------
        short = b"alpha\nbeta\n"
        out = bounded_out.render("short-py", 0, short)
        contains("short: verdict", b"ok short-py exit=0", out)
        contains("short: first line", b"alpha", out)
        contains("short: last line", b"beta", out)
        absent("short: no elision marker", b"lines elided", out)
        absent("short: no full-output path", b"full output:", out)

        # --- 4. retrieval: the named file holds the full text ------------------------
        check("retrieval: named file readable", bool(ok_path) and os.access(ok_path, os.R_OK), ok_path)
        if ok_path and os.path.isfile(ok_path):
            check("retrieval: named file is the full text", Path(ok_path).read_bytes() == long)

        # --- 5. stdout/stderr merged (the caller merges; both survive) ---------------
        merged = b"to-stdout\n" + b"to-stderr\n"
        out = bounded_out.render("merged-py", 0, merged)
        contains("merged: stdout present", b"to-stdout", out)
        contains("merged: stderr present", b"to-stderr", out)

    print("bounded-out-py " + ("OK" if FAILED == 0 else "FAILED"))
    return FAILED


if __name__ == "__main__":
    sys.exit(main())
