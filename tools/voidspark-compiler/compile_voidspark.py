#!/usr/bin/env python3
"""Turn Voidspark's APL family into rotation *data* in our shape (roadmap item 264).

The design contract (user, verbatim, roadmap row 264 (decisions + the contract)): a
`BotRotationStrategy` abstraction with `native`/`voidspark` as implementations **whose content is
sql rows** - the `bot_strategy` policy row plus the `bot_rotation`/`bot_rotation_condition`
ladders - loaded and cached once, selected per class/spec/role, executed by the existing generic
walker, with **no per-strategy C++ added**. Patch 0215 is that seam; this compiler fills the data.

Why a compiler and not hand-authored rows: the mine ships **39 per-spec APLs (1 086 rules) plus 13
per-class baselines at spec 0 (159 rules) = 52 rule tables / 1 245 rules**
(`docs/third-party-cores/voidspark-apl-family-findings.md`). One spec by hand is one roadmap item
(~24 rotation + ~20 condition rows + spell-id verification), so the family is ~39 such items and
degrades quadratically; the *gates* are a small enumerable vocabulary, so the mapping is per rule,
not per file (some rules are ordinary C++ with multi-branch `if` ladders and must be **refused**).

Architecture copied from `tools/rotation-compiler/compile_classcodex.py`: draft SQL plus a
per-spec **refusal report** (rules seen, rows drafted, every refusal with its reason) and
`--safe-only`; **nothing is applied automatically**.

The sources live inside Voidspark's 11.7 MB packaging patch, not on disk (see AGENTS.md: that repo
has no `src/` tree, and a `grep` over the patch stops at ~4 MB while its core hunks sit past line
266k - so this reads it by line, never by grep).

Usage:
    compile_voidspark.py --inventory                 # the family: files, rules, verbs, and the oracle
    compile_voidspark.py --safe-only --out build/voidspark/   # draft SQL + refusal report
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections import Counter

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_PATCH = os.path.join(
    REPO, "third-party-cores", "Voidspark", "patches",
    "0001-Port-Playerbot-V2-to-TrinityCore-12.1.0.69404.patch",
)

# The four emitter verbs the whole family uses (measured: cast 1 125, cast_at 64, start_attack 25,
# pet_cast 11). A rule whose action calls anything else cannot be expressed as one of our steps.
EMITTER_VERBS = ("cast_at", "cast", "start_attack", "pet_cast")
VERB_RE = re.compile(r"\b(" + "|".join(EMITTER_VERBS) + r")\s*\(")

APL_FILE_RE = re.compile(r"^[+ ]*\+\+\+ b/(?P<path>\S+)")
RULE_ARRAY_RE = re.compile(
    r"ApRule\s+const\s+(?P<name>\w+)\s*\[\s*\]\s*=\s*(?P<body>\{.*?\n\s*\}\s*;)", re.S
)
RULE_TRIPLE_RE = re.compile(
    r"\{\s*(?P<should>\w+)\s*,\s*(?P<do>\w+)\s*,\s*\"(?P<label>[^\"]*)\"\s*\}", re.S
)
REGISTER_RE = re.compile(r"RegisterApl(?:Baseline)?(?:_\w+)?\s*\(\s*(?P<spec>\w+)")


def read_patch(path):
    """The patch's added lines, file by file: {path: text}, without the leading '+'."""
    files, cur, buf = {}, None, []
    with open(path, encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            m = APL_FILE_RE.match(line)
            if m:
                if cur:
                    files[cur] = "".join(buf)
                cur, buf = m.group("path"), []
                continue
            if cur is None:
                continue
            if line.startswith("diff --git"):
                files[cur] = "".join(buf)
                cur, buf = None, []
                continue
            if line.startswith("+"):
                buf.append(line[1:])
            elif line.startswith(" "):
                buf.append(line[1:])
    if cur:
        files[cur] = "".join(buf)
    return files


def parse_rules(text):
    """[(array name, [(should, do, label)])] - every ApRule array in one translation unit."""
    out = []
    for m in RULE_ARRAY_RE.finditer(text):
        triples = [
            (t.group("should"), t.group("do"), t.group("label"))
            for t in RULE_TRIPLE_RE.finditer(m.group("body"))
        ]
        if triples:
            out.append((m.group("name"), triples))
    return out


def classify(path):
    """(kind, class, spec) from the file's name - the family's own layout."""
    stem = os.path.basename(path).rsplit(".", 1)[0]
    if stem == "Apl_Baseline":
        return "registry", None, None
    if stem.startswith("Apl_Baseline_"):
        return "baseline", stem[len("Apl_Baseline_"):], 0
    if stem.startswith("Apl_"):
        parts = stem[len("Apl_"):].split("_")
        return "spec", parts[0], "_".join(parts[1:]) or None
    return "helper", None, None


def inventory(files):
    """Per-file rule counts and verbs, plus the totals the findings doc measured."""
    rows = []
    for path, text in sorted(files.items()):
        if not os.path.basename(path).startswith("Apl_"):
            continue
        kind, cls, spec = classify(path)
        arrays = parse_rules(text)
        rules = sum(len(t) for _n, t in arrays)
        if not rules:
            continue
        verbs = Counter(v for v in VERB_RE.findall(text))
        rows.append({
            "path": path, "kind": kind, "class": cls, "spec": spec,
            "arrays": len(arrays), "rules": rules,
            "verbs": dict(verbs),
            "registers": sorted({m.group("spec") for m in REGISTER_RE.finditer(text)}),
        })
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--patch", default=DEFAULT_PATCH)
    ap.add_argument("--out", default=os.path.join(REPO, "build", "voidspark"))
    ap.add_argument("--inventory", action="store_true",
                    help="print the family's files/rules/verbs and the totals; write nothing")
    ap.add_argument("--safe-only", action="store_true",
                    help="draft only the rules the converter can map exactly (the rest are refused)")
    args = ap.parse_args()

    if not os.path.exists(args.patch):
        sys.exit(f"no patch at {args.patch} (refresh with the wow-update-third-party-cores tool)")
    files = read_patch(args.patch)
    rows = inventory(files)

    by_kind = Counter(r["kind"] for r in rows)
    total_rules = sum(r["rules"] for r in rows)
    spec_rules = sum(r["rules"] for r in rows if r["kind"] == "spec")
    base_rules = sum(r["rules"] for r in rows if r["kind"] == "baseline")

    if args.inventory:
        print(f"apl files read: {len(files)} (Apl_*: {sum(1 for p in files if os.path.basename(p).startswith('Apl_'))})")
        for r in rows:
            print(f"  {r['kind']:<8} {r['class'] or '-':<10} {r['spec'] or '-':<22} "
                  f"{r['rules']:>3} rule(s) in {r['arrays']} array(s)  verbs={r['verbs']}")
        print()
        print(f"per-spec APLs   : {by_kind['spec']:>3} files / {spec_rules:>4} rules")
        print(f"class baselines : {by_kind['baseline']:>3} files / {base_rules:>4} rules")
        print(f"TOTAL           : {by_kind['spec'] + by_kind['baseline']:>3} rule tables / {total_rules:>4} rules")
        print(f"emitter verbs   : {dict(sum((Counter(r['verbs']) for r in rows), Counter()))}")
        print()
        print("the findings doc measured 39 per-spec APLs / 1 086 rules + 13 baselines / 159 rules "
              "= 52 tables / 1 245 rules")
        return

    if not args.safe_only:
        sys.exit("nothing to do: pass --inventory (measure the family) or --safe-only (draft the rows)")

    os.makedirs(args.out, exist_ok=True)
    print("drafting is not implemented yet: the mapper (predicate -> our condition vocabulary) is "
          "the next stage; --inventory is the measured half")


if __name__ == "__main__":
    main()
