#!/usr/bin/env python3
"""Guard: a change to BotEventLog's table definitions bumps BotEventLog::SCHEMA_VERSION.

The event log's SQLite file is created by the binary; a file written under another SCHEMA_VERSION
(PRAGMA user_version) is moved aside and a new one started (docs/structured-log-design.md, 'Store and
writer'). A table or index change that keeps the version opens the old file and its CREATE ... IF NOT
EXISTS statements leave the old tables in place, so every INSERT naming a new column fails at run time.

The schema is the SCHEMA_SQL initializer in BotEventLog.cpp plus the body of every #define it names
(BOT_TOTALS_COLS), reduced to its string literals and identifiers: a comment or whitespace change is not
a schema change. Each pair (base, target) fails when the schema differs and SCHEMA_VERSION does not.

Pairs checked in the trinitycore clone (absent clone: the fixtures alone run, and say so):
  - the working tree against HEAD             (an uncommitted edit)
  - `bots` against the published bundle tip   (a commit on `bots` not yet in framework/bots.bundle)
  - every `slice/*` branch against its merge-base with `bots` (what a landing would bring)

Stdlib only; the fixtures build throwaway git repos under $TMPDIR. Exit 1 on any failure.
"""

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CPP = "src/server/game/Bots/BotEventLog.cpp"
HDR = "src/server/game/Bots/BotEventLog.h"

VERSION_RE = re.compile(r"\bSCHEMA_VERSION\s*=\s*(\d+)\s*;")
# A C/C++ token stream good enough for an initializer of string literals and macro names.
TOKEN_RE = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|[A-Za-z_]\w*|;|.', re.S)


class Unreadable(Exception):
    pass


def tokens(text):
    """Code tokens of `text`: comments and whitespace dropped, string literals and identifiers kept."""
    return [t for t in TOKEN_RE.findall(text) if t.strip() and not t.startswith(("//", "/*"))]


def macro_bodies(cpp):
    """#define NAME -> its body (continuation lines joined)."""
    out = {}
    lines = cpp.split("\n")
    i = 0
    while i < len(lines):
        m = re.match(r"\s*#\s*define\s+([A-Za-z_]\w*)\b(.*)", lines[i])
        if m:
            body = [m.group(2)]
            while body[-1].rstrip().endswith("\\") and i + 1 < len(lines):
                body[-1] = body[-1].rstrip()[:-1]
                i += 1
                body.append(lines[i])
            out[m.group(1)] = "\n".join(body)
        i += 1
    return out


def schema_of(cpp):
    """The schema fingerprint: the SCHEMA_SQL initializer's tokens, each macro it names expanded."""
    m = re.search(r"\bSCHEMA_SQL\s*=", cpp)
    if not m:
        raise Unreadable(f"no SCHEMA_SQL initializer in {CPP}")
    init = []
    for t in tokens(cpp[m.end():]):
        if t == ";":
            break
        init.append(t)
    else:
        raise Unreadable(f"SCHEMA_SQL in {CPP} has no closing ';'")
    if not any(t.startswith('"') and "CREATE" in t for t in init):
        raise Unreadable(f"SCHEMA_SQL in {CPP} has no CREATE statement")
    macros = macro_bodies(cpp)
    out = []
    for t in init:
        out.extend(tokens(macros[t]) if t in macros else [t])
    return out


def version_of(hdr):
    found = VERSION_RE.findall(hdr)
    if len(found) != 1:
        raise Unreadable(f"{HDR}: expected one 'SCHEMA_VERSION = N;', found {len(found)}")
    return int(found[0])


def verdict(base, target):
    """(ok, line) for two {cpp, hdr} snapshots; a side without the files has no schema to compare."""
    if base is None or target is None:
        return True, "BotEventLog absent on one side - nothing to compare"
    try:
        bs, bv = schema_of(base["cpp"]), version_of(base["hdr"])
        ts, tv = schema_of(target["cpp"]), version_of(target["hdr"])
    except Unreadable as e:
        return False, f"unreadable: {e} (fix this guard's parser, never skip it)"
    if bs == ts:
        return True, f"schema unchanged (v{tv})"
    if bv == tv:
        return False, (f"the tables/indexes in {CPP} changed but BotEventLog::SCHEMA_VERSION is still {tv}"
                       f" - bump it in {HDR}")
    return True, f"schema changed, SCHEMA_VERSION {bv} -> {tv}"


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def at_rev(repo, rev):
    """{cpp, hdr} at a commit, or None when the files do not exist there."""
    snap = {}
    for key, path in (("cpp", CPP), ("hdr", HDR)):
        r = git(repo, "show", f"{rev}:{path}")
        if r.returncode != 0:
            return None
        snap[key] = r.stdout
    return snap


def in_tree(repo):
    cpp, hdr = Path(repo, CPP), Path(repo, HDR)
    if not (cpp.is_file() and hdr.is_file()):
        return None
    return {"cpp": cpp.read_text(), "hdr": hdr.read_text()}


def bundle_tip(root):
    bundle = root / "framework" / "bots.bundle"
    if not bundle.is_file():
        return ""
    r = subprocess.run(["git", "bundle", "list-heads", str(bundle)], capture_output=True, text=True)
    m = re.search(r"^([0-9a-f]{40})\s", r.stdout, re.M)
    return m.group(1) if m else ""


def pairs(root):
    """(label, base snapshot, target snapshot) for every pair the clone offers."""
    tc = root / "trinitycore"
    if git(tc, "rev-parse", "--git-dir").returncode != 0:
        return None
    out = [("working tree vs HEAD", at_rev(tc, "HEAD"), in_tree(tc))]
    tip = bundle_tip(root)
    if tip and git(tc, "merge-base", "--is-ancestor", tip, "bots").returncode == 0:
        out.append((f"bots vs bundle {tip[:10]}", at_rev(tc, tip), at_rev(tc, "bots")))
    else:
        print("NOTE  bots vs bundle: no framework/bots.bundle whose tip is an ancestor of bots - pair skipped")
    branches = git(tc, "for-each-ref", "--format=%(refname:short)", "refs/heads/slice/").stdout.split()
    for b in branches:
        base = git(tc, "merge-base", "bots", b).stdout.strip()
        if base:
            out.append((f"{b} vs merge-base with bots", at_rev(tc, base), at_rev(tc, b)))
    return out


# ---------------------------------------------------------------------------------------------- fixtures

FIX_CPP = '''namespace
{
#define BOT_TOTALS_COLS \\
        "  dead_ms INTEGER, odometer_yd REAL"
#define BOT_TOTALS_SET \\
        "dead_ms = ?"

    char const* const SCHEMA_SQL =
        "CREATE TABLE IF NOT EXISTS run ("
        "  run_id INTEGER PRIMARY KEY, label TEXT);"
        // a comment
        "CREATE TABLE IF NOT EXISTS trip (id INTEGER PRIMARY KEY," BOT_TOTALS_COLS ");"
        "CREATE INDEX IF NOT EXISTS trip_guid ON trip (id);";

    bool Exec(char const* sql) { return sql != nullptr; }
}
'''
FIX_HDR = "class BotEventLog\n{\n    static constexpr int32 SCHEMA_VERSION = 3;\n};\n"


def fixtures():
    """(name, expected ok, base, target) - the Done-when cases and the parser's edges."""
    base = {"cpp": FIX_CPP, "hdr": FIX_HDR}

    def edit(cpp=None, hdr=None):
        return {"cpp": cpp if cpp is not None else FIX_CPP, "hdr": hdr if hdr is not None else FIX_HDR}

    col = FIX_CPP.replace("label TEXT", "label TEXT, build TEXT")
    idx = FIX_CPP.replace("trip (id)", "trip (id, label)")
    mac = FIX_CPP.replace("odometer_yd REAL\"", "odometer_yd REAL, repaths INTEGER\"")
    setonly = FIX_CPP.replace('"dead_ms = ?"', '"dead_ms = ?, odometer_yd = ?"')
    cosmetic = FIX_CPP.replace("// a comment", "// another comment\n        // and one more").replace(
        '"  run_id', '  "  run_id')
    bump = FIX_HDR.replace("= 3;", "= 4;")
    return [
        ("a new column without a bump fails", False, base, edit(cpp=col)),
        ("a new column with a bump passes", True, base, edit(cpp=col, hdr=bump)),
        ("an index change without a bump fails", False, base, edit(cpp=idx)),
        ("a column added through BOT_TOTALS_COLS without a bump fails", False, base, edit(cpp=mac)),
        ("a column added through BOT_TOTALS_COLS with a bump passes", True, base, edit(cpp=mac, hdr=bump)),
        ("an UPDATE-only macro (BOT_TOTALS_SET) change passes", True, base, edit(cpp=setonly)),
        ("a comment/whitespace change passes", True, base, edit(cpp=cosmetic)),
        ("a bump alone passes", True, base, edit(hdr=bump)),
        ("no SCHEMA_SQL fails (never a silent pass)", False, base, edit(cpp="int x;\n")),
        ("two SCHEMA_VERSION definitions fail", False, base, edit(hdr=FIX_HDR + FIX_HDR)),
        ("a side without BotEventLog passes", True, None, base),
    ]


def fixture_repo(tmp):
    """The git-level path: a repo with `bots`, a slice branch and a dirty tree, checked through pairs()."""
    root = Path(tmp, "root")
    tc = root / "trinitycore"
    (tc / Path(CPP).parent).mkdir(parents=True)
    env_git = ["-c", "user.email=t@t", "-c", "user.name=t"]

    def g(*a):
        subprocess.run(["git", "-C", str(tc), *env_git, *a], check=True, capture_output=True)

    def write(cpp, hdr):
        Path(tc, CPP).write_text(cpp)
        Path(tc, HDR).write_text(hdr)

    g("init", "-q", "-b", "bots")
    write(FIX_CPP, FIX_HDR)
    g("add", "-A")
    g("commit", "-qm", "base")
    col = FIX_CPP.replace("label TEXT", "label TEXT, build TEXT")
    g("checkout", "-qb", "slice/unbumped")
    write(col, FIX_HDR)
    g("commit", "-qam", "column, no bump")
    g("checkout", "-qb", "slice/bumped", "bots")
    write(col, FIX_HDR.replace("= 3;", "= 4;"))
    g("commit", "-qam", "column, bump")
    g("checkout", "-q", "bots")
    write(col, FIX_HDR)  # dirty working tree, no bump
    return {label: verdict(b, t)[0] for label, b, t in pairs(root)}


def main():
    fails = 0

    def report(ok, line):
        nonlocal fails
        fails += not ok
        print(("PASS  " if ok else "FAIL  ") + line)

    for name, want, base, target in fixtures():
        got, why = verdict(base, target)
        report(got == want, f"fixture: {name} ({why})")
    with tempfile.TemporaryDirectory(prefix="bot-event-log-schema.") as tmp:
        got = fixture_repo(tmp)
    want = {"working tree vs HEAD": False, "slice/bumped vs merge-base with bots": True,
            "slice/unbumped vs merge-base with bots": False}
    report(got == want, f"fixture repo: pairs() verdicts {got}")

    found = pairs(ROOT)
    if found is None:
        print(f"NOTE  no trinitycore clone under {ROOT}: only the fixtures ran")
    for label, base, target in found or []:
        ok, why = verdict(base, target)
        report(ok, f"trinitycore {label}: {why}")
    print(f"bot-event-log-schema: {'FAIL' if fails else 'ok'} ({fails} failing)")
    return 1 if fails else 0


if __name__ == "__main__":
    os.environ.pop("GIT_DIR", None)
    sys.exit(main())
