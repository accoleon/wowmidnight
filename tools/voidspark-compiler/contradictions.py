#!/usr/bin/env python3
"""A contradiction pass over a compiled rotation (roadmap item 345).

`dslcheck.py` proves a rule *parses* and that every name in it exists. It cannot see that a rule's
own predicate is **unsatisfiable**, and the 2026-10-05 Voidspark publish carried 26 rules that are:
three can never fire at all, and twenty-three more carry one dead `or`-branch. They exist because
the mapper merges an `else`-branch guard into its neighbour and leaves the sibling's condition
referring to the branch's own variable, so the emitted predicate reads `A or (not A and B)` and
then `... and not A` (or `X` / `not X` flat, one conjunct apart). The rule is well-formed, the
names are declared, the engine loads it, and the ability silently never casts in that case.

The pass is exact for the shapes the mapper emits: a rule is reported when one of its
conjunctive-normal-form alternatives demands two literals that cannot both hold. A **dead** rule
has every alternative unsatisfiable (the rotation falls through it); a **partial** one keeps a live
alternative and loses only that branch's case. Text-level only - no engine, no DB.

    contradictions.py [path ...]        # default: <tree>/contrib/bots/rotations (--tree DIR, else $SRC, else <repo>/trinitycore)
    contradictions.py --json
    contradictions.py --dead-only       # exit 1 only on a rule that can never fire

Exit 1 when it finds a contradiction (0 when clean). It is wired into `./check.sh`'s fast tier
(`tools/tests/run-all.sh`); the family is green since item 345 fixed the mapper's branch merge.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from pycommon import add_rotation_dsl, framework_tree, rotation_dsl_dir, rotations_dir  # noqa: E402

if not (rotation_dsl_dir() / "dslcheck.py").is_file():
    print(f"skip  {rotation_dsl_dir()} is not in the framework tree ($SRC, else <root>/trinitycore; --tree DIR)")
    sys.exit(0)
add_rotation_dsl()
import dslcheck  # noqa: E402  (the one lexer + the committed-document splitter)

_MAX_ALTERNATIVES = 4096  # a predicate this wide is left opaque rather than expanded


def _render(toks):
    """Token list -> canonical text (stable across the two sides of a comparison)."""
    parts, prev_kind = [], None
    for kind, text in toks:
        if text == "(":
            parts.append("(" if (not parts or prev_kind in ("name", "num")) else " (")
        elif text in "),":
            parts.append(text)
        elif not parts or parts[-1].endswith("("):
            parts.append(text)
        else:
            parts.append(" " + text)
        prev_kind = kind
    return "".join(parts)


def _split_on(toks, keyword):
    """Split a token list on `and`/`or` at the current nesting depth (never inside a call)."""
    out, depth, cur = [], 0, []
    for tok in toks:
        text = tok[1]
        if text == "(":
            depth += 1
        elif text == ")":
            depth -= 1
        if depth == 0 and tok[0] == "name" and text == keyword:
            out.append(cur)
            cur = []
            continue
        cur.append(tok)
    out.append(cur)
    return out


def _wrapped(toks):
    """True when the first `(` closes on the last token - i.e. the list is one parenthesised group."""
    if not toks or toks[0][1] != "(":
        return False
    depth = 0
    for i, tok in enumerate(toks):
        if tok[1] == "(":
            depth += 1
        elif tok[1] == ")":
            depth -= 1
            if depth == 0:
                return i == len(toks) - 1
    return False


def _strip_outer(toks):
    while _wrapped(toks):
        toks = toks[1:-1]
    return toks


def dnf(toks, depth=0):
    """Predicate tokens -> a list of conjunct sets (one per way the predicate can hold)."""
    if depth > 40:
        return [frozenset([_render(toks)])]
    toks = _strip_outer(toks)
    disjuncts = _split_on(toks, "or")
    if len(disjuncts) > 1:
        out = []
        for part in disjuncts:
            out.extend(dnf(part, depth + 1))
        return out
    conjuncts = _split_on(toks, "and")
    if len(conjuncts) > 1:
        acc = [frozenset()]
        for part in conjuncts:
            acc = [kept | extra for kept in acc for extra in dnf(part, depth + 1)]
            if len(acc) > _MAX_ALTERNATIVES:
                return [frozenset([_render(toks)])]
        return acc
    return [frozenset([_render(toks)])]


def _conflict(alternative):
    """The literal pair that cannot both hold in this alternative, or None."""
    for lit in alternative:
        if lit.startswith("not "):
            base = lit[4:].strip()
            if base in alternative:
                return base
    return None


def contradictions_in_rule(line):
    """A committed `.dsl` rule line -> (alternatives, [unsatisfiable witnesses])."""
    toks = dslcheck.tokenize(line)
    arrow = next((i for i, t in enumerate(toks) if t[0] == "arrow"), None)
    if arrow is None:
        return 0, []
    predicate = toks[1:arrow] if toks and toks[0][1] == "when" else toks[:arrow]
    if not predicate:
        return 0, []
    alternatives = dnf(predicate)
    return len(alternatives), [w for w in map(_conflict, alternatives) if w]


def scan_file(path):
    """One `.dsl` file -> [ {line, predicate, alternatives, unsat, fully_dead, witness}, ... ]."""
    _directives, rules, _errors = dslcheck.split_document(Path(path).read_text())
    out = []
    for lineno, line in rules:
        # `include _shared/<name>.dsl` is compile_dsl's directive, not a rule; the shared block is
        # a `.dsl` under the same tree, so its own rules are scanned where they are written.
        if line.split(None, 1)[0] == "include":
            continue
        total, witnesses = contradictions_in_rule(line)
        if not witnesses:
            continue
        out.append({
            "line": lineno,
            "alternatives": total,
            "unsat": len(witnesses),
            "fully_dead": len(witnesses) == total,
            "witness": witnesses[0],
            "rule": line,
        })
    return out


def main(argv=None):
    tree = framework_tree()
    ap = argparse.ArgumentParser(description="Flag unsatisfiable predicates in a compiled rotation.")
    ap.add_argument("paths", nargs="*", help=".dsl files or directories (default: <tree>/contrib/bots/rotations)")
    ap.add_argument("--tree", default=str(tree), help="the framework tree (default $SRC, else <root>/trinitycore)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--dead-only", action="store_true", help="exit 1 only on a rule that can never fire")
    args = ap.parse_args(argv)

    targets = [Path(p) for p in args.paths] or [rotations_dir(tree)]
    files = []
    for target in targets:
        files.extend(sorted(target.rglob("*.dsl")) if target.is_dir() else [target])

    findings = [(str(f), rows) for f, rows in ((f, scan_file(f)) for f in files) if rows]
    rules = sum(len(dslcheck.split_document(f.read_text())[1]) for f in files)

    if args.json:
        json.dump({"files": len(files), "rules": rules,
                   "findings": [{"file": f, "rules": rows} for f, rows in findings]},
                  sys.stdout, indent=2)
        print()
    else:
        for f, rows in findings:
            for row in rows:
                kind = "DEAD " if row["fully_dead"] else "part "
                print(f"{kind} {os.path.relpath(f, tree)}:{row['line']}  "
                      f"alts={row['alternatives']} unsat={row['unsat']}  witness={row['witness']}")
        dead = sum(1 for _f, rows in findings for r in rows if r["fully_dead"])
        some = sum(len(rows) for _f, rows in findings)
        print(f"\n{len(files)} file(s), {rules} rule(s): {dead} dead, {some - dead} with a dead branch")

    failing = sum(1 for _f, rows in findings for r in rows if r["fully_dead"]) if args.dead_only \
        else sum(len(rows) for _f, rows in findings)
    return 1 if failing else 0


if __name__ == "__main__":
    sys.exit(main())
