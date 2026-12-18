#!/usr/bin/env python3
"""Guard: the active `Bot.*` keys of configs/bots.d/bots.conf match the keys the bot framework's C++ reads.

Conf side: every uncommented `Bot.<...> =` line.
Code side: every complete string literal `"Bot.<name>"` (letters, digits, `_`, `.`) in the trinitycore
clone's committed `bots` branch under src/ (`git grep`, so a dirty working tree does not change the verdict),
after `//` comments are removed. The literal is taken wherever it stands - an argument of a `sConfigMgr->Get*`
call or an entry of a table of key names - so a cached config struct that reads its keys through a table is
covered the same way. A literal that is a prefix (ends in `.`) or a message (has a space or other text) is not a
key and is skipped.

Runtime-built keys: a key built at run time has no literal; RUNTIME_PATTERNS lists the conf keys allowed without
one, each with its reason. A conf key that is read nowhere, or a code key absent from the conf, fails (one line
each). With no clone, or with --fixtures, only the fixtures run and say so. Stdlib only. Exit 1 on any failure.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONF = ROOT / "configs" / "bots.d" / "bots.conf"

# regex -> reason; a conf key that matches needs no literal in the code.
RUNTIME_PATTERNS = {
    r"Bot\.StartFastForward\.(?!Starts$|Alliance$|Horde$)[A-Za-z0-9_]+\.(Maps|Quests|Spells|WaitSeconds)":
        "BotQuestMgr.cpp builds `\"Bot.StartFastForward.\" + <start> + \".\" + <field>` for each name in Bot.StartFastForward.Starts",
}

CONF_RE = re.compile(r"^\s*(Bot\.[A-Za-z0-9_.]+)\s*=")
LITERAL_RE = re.compile(r'"(Bot\.[A-Za-z0-9_.]*[A-Za-z0-9_])"')


def conf_keys(text):
    return {m.group(1) for line in text.splitlines() if (m := CONF_RE.match(line))}


def strip_comment(line):
    """Cut a trailing `//` comment that is not inside a string literal."""
    in_str = False
    i = 0
    while i < len(line):
        c = line[i]
        if in_str:
            if c == "\\":
                i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif line.startswith("//", i):
            return line[:i]
        i += 1
    return line


def code_keys(lines):
    """-> {key: 'path:line'} (first site) from (path, lineno, text) tuples."""
    out = {}
    for path, no, text in lines:
        s = text.lstrip()
        if s.startswith(("*", "/*")):
            continue
        for m in LITERAL_RE.finditer(strip_comment(text)):
            out.setdefault(m.group(1), f"{path}:{no}")
    return out


def runtime_allowed(key):
    return any(re.fullmatch(p, key) for p in RUNTIME_PATTERNS)


def compare(conf, code):
    fails = []
    for k in sorted(conf):
        if k not in code and not runtime_allowed(k):
            fails.append(f"conf key {k} is read nowhere in the bots branch: remove it from bots.conf or read it")
    for k in sorted(code):
        if k not in conf:
            fails.append(f"code key {k} ({code[k]}) is missing from bots.conf: add it")
    return fails


def read_code(ref):
    tc = ROOT / "trinitycore"
    p = subprocess.run(["git", "-C", str(tc), "grep", "-n", "-I", '"Bot\\.', ref, "--", "src"],
                       capture_output=True, text=True)
    if p.returncode not in (0, 1):
        return None
    lines = []
    for row in p.stdout.splitlines():
        rest = row[len(ref) + 1:]
        path, no, text = rest.split(":", 2)
        lines.append((path, int(no), text))
    return lines


# ---------------------------------------------------------------------------------------------- fixtures

CONF_FIX = """
# Bot.Commented.Key = 1
Bot.A.One = 1
Bot.B.Two = "x"
Bot.StartFastForward.Starts = "Foo"
Bot.StartFastForward.Foo.Maps = "1"
"""
CODE_FIX = [
    ("a.cpp", 1, 'x = sConfigMgr->GetBoolDefault("Bot.A.One", false);'),
    ("a.cpp", 2, 'static constexpr char const* KEYS[] = { "Bot.B.Two", "Bot.StartFastForward.Starts" };'),
    ("a.cpp", 3, '// sConfigMgr->GetIntDefault("Bot.Commented.Key", 1);'),
    ("a.cpp", 4, 'f("Bot.A.One is off"); auto p = "Bot.StartFastForward." + n + ".";'),
]


def fixtures(report):
    conf = conf_keys(CONF_FIX)
    code = code_keys(CODE_FIX)
    report(conf == {"Bot.A.One", "Bot.B.Two", "Bot.StartFastForward.Starts", "Bot.StartFastForward.Foo.Maps"},
           "fixture: active conf keys only (comment skipped)")
    report(set(code) == {"Bot.A.One", "Bot.B.Two", "Bot.StartFastForward.Starts"},
           "fixture: literals from calls and tables; comment, message and prefix skipped")
    report(compare(conf, code) == [], "fixture: matching set with a runtime-built key passes")
    report(compare(conf - {"Bot.B.Two"}, code) == [
        "code key Bot.B.Two (a.cpp:2) is missing from bots.conf: add it"], "fixture: code key missing from conf fails")
    report(compare(conf | {"Bot.C.Dead"}, code) == [
        "conf key Bot.C.Dead is read nowhere in the bots branch: remove it from bots.conf or read it"],
        "fixture: unread conf key fails")
    report(compare({"Bot.StartFastForward.Starts", "Bot.StartFastForward.Foo.Maps", "Bot.StartFastForward.Foo.Nope"},
                   {"Bot.StartFastForward.Starts": "x"}) != [], "fixture: unknown runtime field fails")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fixtures", action="store_true", help="fixtures only (hermetic)")
    ap.add_argument("--ref", default="bots", help="trinitycore ref to read (default bots)")
    args = ap.parse_args()
    bad = 0

    def report(ok, line):
        nonlocal bad
        print(("ok    " if ok else "FAIL  ") + line)
        bad += not ok

    fixtures(report)
    lines = None if args.fixtures else read_code(args.ref)
    if lines is None:
        print(f"NOTE  {'--fixtures' if args.fixtures else f'no ref {args.ref} in the trinitycore clone'}: only the fixtures ran")
    else:
        conf = conf_keys(CONF.read_text())
        code = code_keys(lines)
        fails = compare(conf, code)
        for f in fails:
            print("FAIL  " + f)
        bad += len(fails)
        if not fails:
            print(f"ok    {len(conf)} conf keys match {len(code)} code literals (+ runtime-built keys)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
