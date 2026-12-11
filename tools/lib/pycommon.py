#!/usr/bin/env python3
"""Shared bootstrap and SQL helpers for the `tools/` compilers.

Every compiler under `tools/` needs the same three things before it can do any work: the repository
root resolved from its own file (never the CWD), `dev-tools/wowdb2` on `sys.path` so
`from wowdb2 import open_table` resolves, and the one class-name -> class-id table. Each used to
carry a private copy, and the copies already drifted once (`CLASS_DEATH_KNIGHT` vs
`CLASS_DEATHKNIGHT`); this module is the single one.

Importing it reads no repository state. From `tools/<dir>/x.py`:

    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
    from pycommon import add_wowdb2, atomic_write, parser, repo_root, sql_literal
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

# --- the repository -----------------------------------------------------------


def repo_root() -> Path:
    """The repository root, resolved from this file so the CWD never matters."""
    return Path(__file__).resolve().parents[2]


def framework_tree(argv=None) -> Path:
    """The framework (TrinityCore `bots`) tree the rotation sources and compiler live in.

    `--tree DIR` / `--tree=DIR` in `argv` (default `sys.argv`) wins, then `$SRC`, then `<repo>/trinitycore`. A
    script that imports the compiler needs the tree before its parser runs, so this scans `argv` itself.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    for i, a in enumerate(args):
        if a == "--tree" and i + 1 < len(args):
            return Path(args[i + 1]).resolve()
        if a.startswith("--tree="):
            return Path(a[len("--tree="):]).resolve()
    return Path(os.environ.get("SRC") or repo_root() / "trinitycore").resolve()


def rotation_dsl_dir(tree=None) -> Path:
    """`<tree>/contrib/bots/rotation-dsl`, the compiler and `dslcheck.py`."""
    return Path(tree or framework_tree()) / "contrib" / "bots" / "rotation-dsl"


def rotations_dir(tree=None) -> Path:
    """`<tree>/contrib/bots/rotations`, the `.dsl` sources."""
    return Path(tree or framework_tree()) / "contrib" / "bots" / "rotations"


def add_rotation_dsl(tree=None) -> str:
    """Prepend the tree's rotation-dsl directory to `sys.path` (idempotent) for `import dslcheck`; exits with a
    one-line message when the tree has none."""
    path = rotation_dsl_dir(tree)
    if not (path / "dslcheck.py").is_file():
        sys.exit(f"no {path}/dslcheck.py: point --tree (or $SRC) at a framework tree whose branch carries the rotation DSL")
    # The tree is the live framework clone: a __pycache__ there is an untracked file that refuses the next promote.
    sys.dont_write_bytecode = True
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
    return str(path)


def add_sys_path(relative: str) -> str:
    """Prepend `<repo>/<relative>` to `sys.path` (idempotent); returns it as a str."""
    path = str(repo_root() / relative)
    if path not in sys.path:
        sys.path.insert(0, path)
    return path


def add_wowdb2() -> str:
    """Put `dev-tools/wowdb2` on `sys.path` for `from wowdb2 import open_table` (roadmap item 51)."""
    return add_sys_path(os.path.join("dev-tools", "wowdb2"))


# --- arguments ----------------------------------------------------------------


def parser(description: str, **kwargs) -> argparse.ArgumentParser:
    """An ArgumentParser that keeps a compiler's multi-paragraph docstring verbatim."""
    kwargs.setdefault("formatter_class", argparse.RawDescriptionHelpFormatter)
    return argparse.ArgumentParser(description=description, **kwargs)


# --- classes ------------------------------------------------------------------

# The one class-name -> class id table (the DB `class` column / `ChrSpecialization.ClassID`).
CLASS_IDS = {
    "WARRIOR": 1, "PALADIN": 2, "HUNTER": 3, "ROGUE": 4, "PRIEST": 5,
    "DEATHKNIGHT": 6, "SHAMAN": 7, "MAGE": 8, "WARLOCK": 9, "MONK": 10,
    "DRUID": 11, "DEMONHUNTER": 12, "EVOKER": 13,
}


def class_id(enum_name: str):
    """`CLASS_DEATH_KNIGHT` and `CLASS_DEATHKNIGHT` are the same class."""
    return CLASS_IDS.get(str(enum_name).replace("CLASS_", "").replace("_", ""))


# --- SQL literals -------------------------------------------------------------


def _escape_ansi(text):
    return text.replace("\\", "\\\\").replace("'", "''")


def _escape_quote(text):
    return text.replace("'", "''")


def _escape_mysql(text):
    """The server's default sql_mode escaping (backslash escapes)."""
    return (text.replace("\\", "\\\\")
                .replace("'", "\\'")
                .replace("\n", "\\n")
                .replace("\r", "\\r")
                .replace("\x00", "\\0"))


_ESCAPES = {"ansi": _escape_ansi, "quote": _escape_quote, "mysql": _escape_mysql}


def sql_escape(text, mode="ansi") -> str:
    """`text` escaped for a MySQL string literal.

    `mode` is the dialect of the consumer: "ansi" doubles the backslash and the quote (it reads
    back under NO_BACKSLASH_ESCAPES too), "quote" doubles the quote only (for a value that cannot
    carry a backslash), "mysql" uses the server's default backslash escapes.
    """
    return _ESCAPES[mode](str(text))


def sql_literal(value, mode="ansi", numeric=(int,)) -> str:
    """`value` as a SQL token: `NULL`, a bare number, or a quoted string literal.

    `numeric` is the types emitted as a bare number - `(int,)` for the DSL compilers, which quote
    a float directive the way they always have, `(int, float)` for the guide compiler's columns.
    """
    if value is None:
        return "NULL"
    if isinstance(value, numeric):
        return str(value)
    return "'" + sql_escape(value, mode) + "'"


# --- output -------------------------------------------------------------------


def atomic_write(path, text, *, encoding="utf-8", newline=None) -> str:
    """Write `text` to `path` through a temp file in the same directory + `os.replace`.

    A reader never sees a half-written file and a failed write leaves the old one intact. `text`
    may be a `str` or an iterable of `str` chunks, so a large artifact streams without being
    buffered in memory. The temp file takes the target's mode (or the mode a plain
    `open(path, "w")` would have created), so this is a drop-in for it.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(handle, "w", encoding=encoding, newline=newline) as fh:
            if isinstance(text, str):
                fh.write(text)
            else:
                for chunk in text:
                    fh.write(chunk)
        try:
            mode = path.stat().st_mode & 0o777
        except OSError:
            umask = os.umask(0)
            os.umask(umask)
            mode = 0o666 & ~umask
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return str(path)
