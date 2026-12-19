#!/usr/bin/env python3
"""Guard: the guide-step actions the compiler writes match the ones the server parses.

The server maps a bot_guide_step action string with ParseGuideAction in BotGuideMgr.cpp
(`if (action == "x") return BotGuideAction::Y;`); any other string becomes BotGuideAction::Other and the
bot stops at that step (the no-handler stop). The compiler (tools/guide-compiler/compile_guides.py) writes
those strings; a mismatch shows up only at run time. This check derives both sets statically and compares
them in both directions.

Compiler side (AST, not regex): every string literal assigned to a variable named `action`, to a
`["action"]` subscript, or to an `"action"` dict key / `action=` keyword; plus the values of a module-level
dict that an `action = MAP.get(...)` assignment reads (ZYGOR_VERB_ACTIONS). An assignment the AST cannot
resolve to literals fails. Both guide sources (`--source zygor` and `--source rxp`) lower to the one leveling
parser, so one set covers them.

A ParseGuideAction case nothing in the compiler emits is a fact that must carry an entry (with a reason) in
EXCEPTIONS below, and an entry that no longer matches a finding fails as stale:
  - parsed-unemitted   a ParseGuideAction case the compiler no longer writes (the raw RestedXP verbs of the old
                       passthrough, which the RestedXP front end now lowers to the Zygor verb set)
An action the compiler emits with no ParseGuideAction case always fails.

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

EXCEPTIONS = {
    ("parsed-unemitted", "goto"):
        "a legacy case of the raw RestedXP passthrough; the compiler lowers `.goto` to the step's coordinates",
    ("parsed-unemitted", "mob"):
        "a legacy case of the raw RestedXP passthrough; the compiler lowers `.mob` to a kill row",
    ("parsed-unemitted", "complete"):
        "a legacy case of the raw RestedXP passthrough; the compiler lowers `.complete` to a bound row or an objective row",
    ("parsed-unemitted", "target"):
        "a legacy case of the raw RestedXP passthrough; the compiler lowers `.target` to a talk row",
    ("parsed-unemitted", "zone"):
        "a legacy case of the raw RestedXP passthrough; the compiler drops `.zone` (no row)",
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
    """-> dict(zygor=set, dynamic=[(func, line, text)], errors=[str])."""
    tree = ast.parse(src)
    dicts = _module_str_dicts(tree)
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
    return dict(zygor=zygor, dynamic=dynamic, errors=[])


# ------------------------------------------------------------------------------------------ server side

def derive_server(cpp):
    """The action strings ParseGuideAction maps (its body only)."""
    m = re.search(r"\bParseGuideAction\s*\([^)]*\)\s*\{", cpp)
    if not m:
        raise ValueError(f"no ParseGuideAction function in {CPP}")
    depth, i = 1, m.end()
    while i < len(cpp) and depth:
        depth += {"{": 1, "}": -1}.get(cpp[i], 0)
        i += 1
    cases = set(re.findall(r'\baction\s*==\s*"([^"]*)"', cpp[m.end():i]))
    if not cases:
        raise ValueError(f"ParseGuideAction in {CPP} has no `action == \"x\"` case")
    return cases


# ---------------------------------------------------------------------------------------------- compare

def compare(comp, parsed, exceptions):
    """-> (failures, facts): `facts` are the (kind, action) pairs found that the exceptions table must cover."""
    fails = [f"compiler: {e}" for e in comp["errors"]]
    for func, line, text in comp["dynamic"]:
        fails.append(f"compiler: line {line} in {func or '<module>'} assigns an action the AST cannot resolve to "
                     f"literals ({text}); add a literal map or extend this check")
    zy = comp["zygor"]
    for a in sorted(zy - parsed):
        fails.append(f"the compiler emits '{a}' but ParseGuideAction has no case: the bot stops at that step (no-handler stop)")
    facts = {("parsed-unemitted", a) for a in parsed - zy}
    for fact in sorted(facts):
        if fact not in exceptions:
            fails.append(f"ParseGuideAction has a case '{fact[1]}' that nothing in the compiler emits: add it to EXCEPTIONS "
                         f"with a reason, or remove the case")
    for fact in sorted(set(exceptions) - facts):
        fails.append(f"stale EXCEPTIONS entry {fact[0]} '{fact[1]}': no such finding any more; remove it")
    return fails, facts


# ---------------------------------------------------------------------------------------------- fixtures

COMPILER_FIX = '''
MAP = {"x": "kill", "y": "talk"}
def zyg(s):
    action = None
    if s: action = "accept"
    else: action = MAP.get(s)
    rec = {"action": action}
    r["action"] = "tip"
    return {"order": 1, "action": "ding"}
'''
CPP_FIX = '''
BotGuideAction ParseGuideAction(std::string const& action)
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
FIX_EXC = {("parsed-unemitted", "goto"): "fixture"}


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
    report(any("'orphan'" in f and "nothing" in f for f in fails), "fixture: a seeded ParseGuideAction case no one emits fails")
    fails, _ = compare(derive_compiler(COMPILER_FIX + '\ndef f():\n    action = other()\n'), parsed, FIX_EXC)
    report(any("cannot resolve" in f for f in fails), "fixture: an unresolvable action assignment fails")
    fails, _ = compare(comp, parsed, {})
    report(sum("nothing in the compiler emits" in f for f in fails) == 1, "fixture: a ParseGuideAction case with no EXCEPTIONS entry fails")
    fails, _ = compare(comp, parsed, {**FIX_EXC, ("parsed-unemitted", "kill"): "x"})
    report(any("stale" in f for f in fails), "fixture: a stale EXCEPTIONS entry fails")


# ---------------------------------------------------------------------------------------------- main

def read_cpp(ref):
    tc = ROOT / "trinitycore"
    p = subprocess.run(["git", "-C", str(tc), "show", f"{ref}:{CPP}"], capture_output=True, text=True)
    return p.stdout if p.returncode == 0 else None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fixtures", action="store_true", help="fixtures only (hermetic)")
    ap.add_argument("--ref", default="bots", help="the clone ref to read ParseGuideAction from (default bots)")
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
            print(f"ParseGuideAction ({args.ref}): {sorted(parsed)}")
            for k, a in sorted(facts):
                print(f"exception {k} {a}: {EXCEPTIONS.get((k, a), '-')}")
        for f in found:
            report(False, f)
        report(not found, f"{args.ref}: {len(comp['zygor'])} compiler actions, {len(parsed)} ParseGuideAction cases, "
                          f"{len(found)} finding(s)")
    print(f"guide-action-sync: {'FAIL' if fails else 'ok'} ({fails} failing)")
    return 1 if fails else 0


if __name__ == "__main__":
    os.environ.pop("GIT_DIR", None)
    sys.exit(main())
