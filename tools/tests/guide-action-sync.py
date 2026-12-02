#!/usr/bin/env python3
"""Guard: the guide-step actions the compiler writes match the ones the server parses.

The server maps a bot_guide_step action string with ParseAction in BotGuideMgr.cpp
(`if (action == "x") return BotGuideAction::Y;`); any other string becomes BotGuideAction::Other and the
bot stops at that step (the no-handler stop). The compiler (tools/guide-compiler/compile_guides.py) writes
those strings; a mismatch shows up only at run time. This check derives both sets statically and compares
them in both directions.

Compiler side (AST, not regex): every string literal assigned to a variable named `action`, to a
`["action"]` subscript, or to an `"action"` dict key / `action=` keyword; plus the values of a module-level
dict that an `action = MAP.get(...)` assignment reads (ZYGOR_VERB_ACTIONS). An assignment the AST cannot
resolve to literals fails, except the one RXP passthrough site inside parse_rxp_steps.

RXP side: parse_rxp_steps passes every `.<word>` RXP action not in RXP_IGNORED through, so the set is
open-ended. RXP output is `--source rxp`, which the bots do not use. The declared subset is
RXP_CORE_ACTIONS; each fact about it that departs from the Zygor path must carry an entry (with a
reason) in EXCEPTIONS below, and an entry that no longer matches a finding fails as stale:
  - rxp-core-ignored   an RXP_CORE_ACTIONS entry that RXP_IGNORED drops (never emitted)
  - rxp-core-unparsed  an RXP_CORE_ACTIONS entry with no ParseAction case
  - parsed-rxp-only    a ParseAction case only the RXP core emits (the Zygor path never does)
An action the Zygor path emits with no ParseAction case, or a ParseAction case nothing emits, always fails.

The server side is read from the trinitycore clone's committed `bots` branch (`git show`); with no clone,
or with --fixtures, the fixtures alone run and say so. Stdlib only. Exit 1 on any failure.
"""

import argparse
import ast
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMPILER = ROOT / "tools" / "guide-compiler" / "compile_guides.py"
CPP = "src/server/game/Bots/BotGuideMgr.cpp"
RXP_FUNC = "parse_rxp_steps"

EXCEPTIONS = {
    ("rxp-core-ignored", "isQuestTurnedIn"):
        "RXP_CORE_ACTIONS lists it but RXP_IGNORED drops it, so the RXP path never emits it; "
        "ParseAction has no case for it either",
    ("parsed-rxp-only", "goto"):
        "the Zygor path carries coordinates in columns, never as a goto row; only RXP (--source rxp, unused by bots) emits it",
    ("parsed-rxp-only", "mob"):
        "the Zygor path writes kill rows; only RXP (--source rxp, unused by bots) emits mob",
    ("parsed-rxp-only", "complete"):
        "the Zygor path writes objective rows; only RXP (--source rxp, unused by bots) emits complete",
    ("parsed-rxp-only", "target"):
        "only RXP (--source rxp, unused by bots) emits target",
    ("parsed-rxp-only", "zone"):
        "only RXP (--source rxp, unused by bots) emits zone",
}


# ---------------------------------------------------------------------------------------- compiler side

def _module_str_dicts(tree):
    """Module-level NAME = {str: str, ...} dicts: name -> set of values."""
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict) and node.value.values \
                and all(isinstance(v, ast.Constant) and isinstance(v.value, str) for v in node.value.values):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    out[t.id] = {v.value for v in node.value.values}
    return out


def _module_str_sets(tree, names):
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id in names:
                    out[t.id] = set(ast.literal_eval(node.value))
    return out


def _is_action_target(t):
    if isinstance(t, ast.Name):
        return t.id == "action"
    return isinstance(t, ast.Subscript) and isinstance(t.slice, ast.Constant) and t.slice.value == "action"


def _resolve(value, dicts):
    """(literals, dynamic descriptions) of an expression assigned as an action."""
    if isinstance(value, ast.Constant):
        return ({value.value} if isinstance(value.value, str) else set()), []
    if isinstance(value, ast.IfExp):
        a, b = _resolve(value.body, dicts), _resolve(value.orelse, dicts)
        return a[0] | b[0], a[1] + b[1]
    if isinstance(value, ast.BoolOp):
        lits, dyn = set(), []
        for v in value.values:
            sub_lits, sub_dyn = _resolve(v, dicts)
            lits |= sub_lits
            dyn += sub_dyn
        return lits, dyn
    if (isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) and value.func.attr == "get"
            and isinstance(value.func.value, ast.Name) and value.func.value.id in dicts):
        return set(dicts[value.func.value.id]), []
    return set(), [ast.unparse(value)]


def derive_compiler(src):
    """-> dict(zygor=set, rxp_core=set, rxp_ignored=set, dynamic=[(func, line, text)], errors=[str])."""
    tree = ast.parse(src)
    dicts = _module_str_dicts(tree)
    sets = _module_str_sets(tree, {"RXP_CORE_ACTIONS", "RXP_IGNORED"})
    errors = [f"compile_guides.py has no {n} set literal" for n in ("RXP_CORE_ACTIONS", "RXP_IGNORED") if n not in sets]
    zygor, dynamic = set(), []

    def note(value, func, line):
        lits, dyn = _resolve(value, dicts)
        zygor.update(lits)
        dynamic.extend((func, line, d) for d in dyn)

    def walk(node, func):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            func = node.name
        if isinstance(node, ast.Assign) and any(_is_action_target(t) for t in node.targets):
            note(node.value, func, node.lineno)
        elif isinstance(node, ast.Dict):
            for k, v in zip(node.keys, node.values):
                # `"action": action` re-reads the tracked variable; anything else is resolved here
                if isinstance(k, ast.Constant) and k.value == "action" and not (isinstance(v, ast.Name) and v.id == "action"):
                    note(v, func, v.lineno)
        elif isinstance(node, ast.Call):
            for kw in node.keywords:
                if kw.arg == "action" and not (isinstance(node.func, ast.Attribute) and node.func.attr == "add_argument"):
                    note(kw.value, func, kw.value.lineno)
        for child in ast.iter_child_nodes(node):
            walk(child, func)

    walk(tree, None)
    rxp_sites = [d for d in dynamic if d[0] == RXP_FUNC]
    if len(rxp_sites) != 1:
        errors.append(f"expected exactly one passthrough assignment in {RXP_FUNC}, found {len(rxp_sites)}")
    return dict(zygor=zygor, rxp_core=sets.get("RXP_CORE_ACTIONS", set()),
                rxp_ignored=sets.get("RXP_IGNORED", set()),
                dynamic=[d for d in dynamic if d[0] != RXP_FUNC], errors=errors)


# ------------------------------------------------------------------------------------------ server side

def derive_server(cpp):
    """The action strings ParseAction maps (its body only)."""
    m = re.search(r"\bParseAction\s*\([^)]*\)\s*\{", cpp)
    if not m:
        raise ValueError(f"no ParseAction function in {CPP}")
    depth, i = 1, m.end()
    while i < len(cpp) and depth:
        depth += {"{": 1, "}": -1}.get(cpp[i], 0)
        i += 1
    cases = set(re.findall(r'\baction\s*==\s*"([^"]*)"', cpp[m.end():i]))
    if not cases:
        raise ValueError(f"ParseAction in {CPP} has no `action == \"x\"` case")
    return cases


# ---------------------------------------------------------------------------------------------- compare

def compare(comp, parsed, exceptions):
    """-> (failures, facts): `facts` are the (kind, action) pairs found that the exceptions table must cover."""
    fails = [f"compiler: {e}" for e in comp["errors"]]
    for func, line, text in comp["dynamic"]:
        fails.append(f"compiler: line {line} in {func or '<module>'} assigns an action the AST cannot resolve to "
                     f"literals ({text}); add a literal map or extend this check")
    zy, core, ign = comp["zygor"], comp["rxp_core"], comp["rxp_ignored"]
    for a in sorted(zy - parsed):
        fails.append(f"the compiler emits '{a}' but ParseAction has no case: the bot stops at that step (no-handler stop)")
    facts = set()
    for a in sorted(core):
        if a in ign:
            facts.add(("rxp-core-ignored", a))
        elif a not in parsed:
            facts.add(("rxp-core-unparsed", a))
    eff = core - ign
    for a in sorted(parsed - zy):
        if a in eff:
            facts.add(("parsed-rxp-only", a))
        else:
            fails.append(f"ParseAction has a case '{a}' that nothing in the compiler emits")
    for fact in sorted(facts):
        if fact not in exceptions:
            fails.append(f"unlisted RXP fact {fact[0]} '{fact[1]}': add it to EXCEPTIONS with a reason, or fix the code")
    for fact in sorted(set(exceptions) - facts):
        fails.append(f"stale EXCEPTIONS entry {fact[0]} '{fact[1]}': no such finding any more; remove it")
    return fails, facts


# ---------------------------------------------------------------------------------------------- fixtures

COMPILER_FIX = '''
RXP_IGNORED = {"tip", "skip"}
RXP_CORE_ACTIONS = {"accept", "goto", "dead"}
MAP = {"x": "kill", "y": "talk"}
def parse_rxp_steps(g):
    action = m.group(1)
def zyg(s):
    action = None
    if s: action = "accept"
    else: action = MAP.get(s)
    rec = {"action": action}
    r["action"] = "tip"
    return {"order": 1, "action": "ding"}
'''
CPP_FIX = '''
BotGuideAction ParseAction(std::string const& action)
{
    if (action == "accept") return A;
    if (action == "kill")   return K;
    if (action == "talk")   return T;
    if (action == "tip")    return P;
    if (action == "ding")   return D;
    if (action == "goto")   return G;
    return Other;
}
'''
FIX_EXC = {("rxp-core-unparsed", "dead"): "fixture", ("parsed-rxp-only", "goto"): "fixture"}


def fixtures(report):
    comp = derive_compiler(COMPILER_FIX)
    report(comp["zygor"] == {"accept", "kill", "talk", "tip", "ding"} and not comp["dynamic"] and not comp["errors"],
           f"fixture: derived compiler set {sorted(comp['zygor'])}")
    parsed = derive_server(CPP_FIX)
    report(parsed == {"accept", "kill", "talk", "tip", "ding", "goto"}, f"fixture: derived server set {sorted(parsed)}")
    fails, _ = compare(comp, parsed, FIX_EXC)
    report(not fails, f"fixture: consistent sets pass {fails}")
    seeded = COMPILER_FIX.replace('r["action"] = "tip"', 'r["action"] = "frobnicate"')
    fails, _ = compare(derive_compiler(seeded), parsed, FIX_EXC)
    report(any("emits 'frobnicate'" in f for f in fails), "fixture: a seeded unknown compiler action fails")
    orphan = CPP_FIX.replace("return Other;", 'if (action == "orphan") return O;\n return Other;')
    fails, _ = compare(comp, derive_server(orphan), FIX_EXC)
    report(any("'orphan'" in f and "nothing" in f for f in fails), "fixture: a seeded ParseAction case no one emits fails")
    fails, _ = compare(derive_compiler(COMPILER_FIX + '\ndef f():\n    action = other()\n'), parsed, FIX_EXC)
    report(any("cannot resolve" in f for f in fails), "fixture: an unresolvable action assignment fails")
    fails, _ = compare(comp, parsed, {})
    report(sum("unlisted RXP fact" in f for f in fails) == 2, "fixture: an RXP gap with no EXCEPTIONS entry fails")
    fails, _ = compare(comp, parsed, {**FIX_EXC, ("parsed-rxp-only", "kill"): "x"})
    report(any("stale" in f for f in fails), "fixture: a stale EXCEPTIONS entry fails")
    moved = COMPILER_FIX.replace('RXP_IGNORED = {"tip", "skip"}', 'RXP_IGNORED = {"tip", "dead"}')
    fails, _ = compare(derive_compiler(moved), parsed, FIX_EXC)
    report(any("stale" in f for f in fails) and any("rxp-core-ignored" in f for f in fails),
           "fixture: an RXP_CORE action moved into RXP_IGNORED changes the facts")


# ---------------------------------------------------------------------------------------------- main

def read_cpp(ref):
    tc = ROOT / "trinitycore"
    p = subprocess.run(["git", "-C", str(tc), "show", f"{ref}:{CPP}"], capture_output=True, text=True)
    return p.stdout if p.returncode == 0 else None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fixtures", action="store_true", help="fixtures only (hermetic)")
    ap.add_argument("--ref", default="bots", help="the clone ref to read ParseAction from (default bots)")
    ap.add_argument("--show", action="store_true", help="print the derived sets")
    args = ap.parse_args()
    fails = 0

    def report(ok, line):
        nonlocal fails
        fails += not ok
        print(("PASS  " if ok else "FAIL  ") + line)

    fixtures(report)
    cpp = None if args.fixtures else read_cpp(args.ref)
    if cpp is None:
        why = "--fixtures" if args.fixtures else f"no {CPP} at '{args.ref}' in the trinitycore clone"
        print(f"NOTE  {why}: only the fixtures ran")
    else:
        comp = derive_compiler(COMPILER.read_text())
        parsed = derive_server(cpp)
        found, facts = compare(comp, parsed, EXCEPTIONS)
        if args.show:
            print(f"compiler (Zygor path): {sorted(comp['zygor'])}")
            print(f"RXP_CORE_ACTIONS: {sorted(comp['rxp_core'])}")
            print(f"ParseAction ({args.ref}): {sorted(parsed)}")
            for k, a in sorted(facts):
                print(f"exception {k} {a}: {EXCEPTIONS.get((k, a), '-')}")
        for f in found:
            report(False, f)
        report(not found, f"{args.ref}: {len(comp['zygor'])} compiler actions, {len(parsed)} ParseAction cases, "
                          f"{len(found)} finding(s)")
    print(f"guide-action-sync: {'FAIL' if fails else 'ok'} ({fails} failing)")
    return 1 if fails else 0


if __name__ == "__main__":
    os.environ.pop("GIT_DIR", None)
    sys.exit(main())
