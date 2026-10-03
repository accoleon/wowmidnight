#!/usr/bin/env python3
"""Turn Voidspark's APL family into rotation *data* in our shape (roadmap item 264).

The design contract (user, verbatim, roadmap row 264 (decisions + the contract)): the port's unit is
**one `bot_rotation_strategies` row per (strategy, spec)** - the policy knobs plus a **ladder column
holding a compiled DSL** (answer 1: *"DSL rows now"*, which pulls item 267's format forward). The
strategy abstraction stays a GoF `BotRotationStrategy` whose implementations' content is data:
loaded and cached once, selected per class/spec/role, executed by one generic evaluator, with **no
per-strategy C++ added**. Patch 0215 is that seam; this compiler fills the data. See `README.md`
for the DSL grammar and the stage contract.

Why a compiler and not hand-authored rows: the mine ships **39 per-spec APLs (1 086 rules) plus 13
per-class baselines at spec 0 (159 rules) = 52 rule tables / 1 245 rules**
(`docs/history/third-party-cores-voidspark-apl-family-findings.md`). One spec by hand is one roadmap item
(~24 rotation + ~20 condition rows + spell-id verification), so the family is ~39 such items and
degrades quadratically; the *gates* are a small enumerable vocabulary, so the mapping is per rule,
not per file (some rules are ordinary C++ with multi-branch `if` ladders and must be **refused**).

Architecture copied from `tools/rotation-compiler/compile_classcodex.py`: a per-spec **refusal
report** (rules seen, rows drafted, every refusal with its reason), all-or-nothing per spec;
**nothing is applied automatically**.

The sources live inside Voidspark's 11.7 MB packaging patch, not on disk (see AGENTS.md: that repo
has no `src/` tree, and a `grep` over the patch stops at ~4 MB while its core hunks sit past line
266k - so this reads it by line, never by grep).

Usage:
    compile_voidspark.py --inventory                            # the family: files, rules, verbs
    compile_voidspark.py --dump-spell-names build/vs-ids.tsv    # the id oracle (see below)
    compile_voidspark.py --dsl --spell-names build/vs-ids.tsv --out build/voidspark

The id oracle is the **server's** spell data, which is the client's `SpellName` DB2 *including the
WDC5 copy table*: 974 (Earth Shield), 23922 (Shield Slam) and 12294 (Mortal Strike) exist only as
copy ids, so a TSV built from the DB2's own record list alone is missing them and refuses all 52
specs for unknown ids. `--dump-spell-names` reads through `dev-tools/wowdb2`'s `by_id` (414 004
ids) and is the only supported producer of the file item 264's answer 5 validates against.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections import Counter

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(_HERE))
sys.path.insert(0, os.path.join(REPO, "tools", "rotation-dsl"))
import dslcheck  # noqa: E402  (the reference parser: the emitted text must be covered by its grammar)
sys.path.insert(0, _HERE)
from aplmap import (Refusal, collect_gates, render, split_args, strip_comments, translate_action, translate_body)  # noqa: E402
DEFAULT_PATCH = os.path.join(
    REPO, "third-party-cores", "Voidspark", "patches",
    "0001-Port-Playerbot-V2-to-TrinityCore-12.1.0.69404.patch",
)

# The four emitter verbs the whole family uses (measured: cast 1 125, cast_at 65, start_attack 24,
# pet_cast 11 - `--inventory` is the authority, this is the sanity check). A rule whose action calls
# anything else cannot be expressed as one of our steps.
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


# ---------------------------------------------------------------------------------------------
# Stage 2: the mapper. Rules -> DSL, plus the refusal report. All-or-nothing per spec (roadmap
# item 264, user-decided): a spec is published only when every rule translated.
# ---------------------------------------------------------------------------------------------
FUNC_HEAD_RE = re.compile(
    r"(?:^|\n)(?:(?:static|inline)\s+)*"
    r"(?P<ret>[A-Za-z_][\w:]*(?:\s*<[^;{}()]*>)?(?:\s+const)?\s*\*{0,2})\s+"
    r"(?P<name>\w+)\s*\(([^()]*)\)\s*\{")
CONST_RE = re.compile(r"constexpr\s+[A-Za-z_][\w:]*\s+(\w+)\s*=\s*([0-9']+)\s*;")
REGISTER_ROT_RE = re.compile(r"RegisterRotation\s*\(\s*(CLASS_\w+)\s*,\s*(\w+)\s*,")


def iter_functions(text):
    """{name: body} for every function whose body is brace-matched (the family's own layout)."""
    out = {}
    for m in FUNC_HEAD_RE.finditer(text):
        i, depth, j = m.end(), 1, m.end()
        while j < len(text) and depth:
            if text[j] == "{":
                depth += 1
            elif text[j] == "}":
                depth -= 1
            j += 1
        if depth:
            continue
        out[m.group("name")] = (m.group(3), text[i:j - 1])
    return out

CLASS_IDS = {
    "WARRIOR": 1, "PALADIN": 2, "HUNTER": 3, "ROGUE": 4, "PRIEST": 5,
    "DEATHKNIGHT": 6, "SHAMAN": 7, "MAGE": 8, "WARLOCK": 9,
    "MONK": 10, "DRUID": 11, "DEMONHUNTER": 12, "EVOKER": 13,
}


def class_id(enum_name: str):
    """`CLASS_DEATH_KNIGHT` and `CLASS_DEATHKNIGHT` are the same class."""
    return CLASS_IDS.get(enum_name.replace("CLASS_", "").replace("_", ""))


class HelperMap(dict):
    """Lazy, memoised, cycle-guarded translation of the unit's own `bool Helper(ctx)` functions."""

    def __init__(self, funcs, consts, unit):
        super().__init__()
        self.funcs, self.consts, self.unit, self.busy = funcs, consts, unit, set()

    def __contains__(self, key):
        return key in self.funcs

    def __getitem__(self, key):
        if dict.__contains__(self, key):
            return dict.__getitem__(self, key)
        if key in self.busy:
            raise Refusal(f"helper {key}() recurses")
        self.busy.add(key)
        try:
            params, body = self.funcs[key]
            consts = dict(self.consts)
            for prm in split_args(params):
                if "=" in prm:
                    pname = prm.split("=")[0].strip().split()[-1]
                    try:
                        consts[pname] = int(prm.split("=", 1)[1].strip().rstrip("uU"))
                    except ValueError:
                        pass
            node = translate_body(body, consts, {}, self.unit, self)
        finally:
            self.busy.discard(key)
        dict.__setitem__(self, key, node)
        return node


def unit_tables(text):
    consts = {m.group(1): int(m.group(2).replace("'", "")) for m in CONST_RE.finditer(text)}
    return consts, iter_functions(text)


TRUE_RETURN_RE = re.compile(r"\breturn\b[^;]*")


def true_returns(body: str) -> int:
    """`return` statements that can yield true (a false/0 return is a guard, not a disjunct)."""
    n = 0
    for m in TRUE_RETURN_RE.finditer(strip_comments(body)):
        tail = m.group(0)[len("return"):].strip().rstrip(";").strip()
        if tail in ("false", "0", ""):
            continue
        n += 1
    return n


def count_ors(node) -> int:
    """Top-level disjuncts of a translated predicate (early-return style yields one per return)."""
    if node[0] == "or":
        return count_ors(node[1]) + count_ors(node[2])
    return 1


def map_unit(path, text, spell_names=None):
    """One translation unit -> {spec, class, rules, refusals, spells, missing, fidelity}."""
    consts, funcs = unit_tables(text)
    helpers = HelperMap(funcs, consts, path)
    reg = REGISTER_ROT_RE.search(text)
    spec = consts.get(reg.group(2)) if reg else None
    cls = class_id(reg.group(1)) if reg else None
    rules, refusals, spells, gates, fidelity = [], [], [], set(), []
    for _arr, triples in parse_rules(text):
        for should, do, label in triples:
            try:
                expr = translate_body(funcs[should][1], consts, {}, path, helpers)
                action = translate_action(funcs[do][1], consts, {}, path, helpers)
            except Refusal as e:
                refusals.append((should, do, label, str(e), ""))
                continue
            except KeyError as e:
                refusals.append((should, do, label, f"no definition for {e}", ""))
                continue
            src = funcs[should][1] if should in funcs else ""
            want, got = true_returns(src), count_ors(expr)
            fidelity.append((should, want, got))
            line = f"when {render(expr)} -> {action}"
            rules.append((label, line, should, expr))
            collect_gates(expr, gates)
            for tok in action.split()[1:2]:
                if tok.isdigit():
                    spells.append(int(tok))
    missing = sorted({s for s in spells if spell_names is not None and s not in spell_names})
    return dict(path=path, spec=spec, cls=cls, rules=rules, refusals=refusals,
                spells=sorted(set(spells)), missing=missing, gates=sorted(gates),
                fidelity=fidelity, dsl_errors=[])


def fidelity_failures(m):
    """A rule counted as mapped must carry every disjunct its predicate can return."""
    return [(fn, want, got) for fn, want, got in m["fidelity"] if got < want]


def emit_spec(out_dir, m, source, spell_names):
    """Write one spec's .dsl (or its refusal report) - all-or-nothing per spec.

    The third invariant (with `rules == mapped + refused` and the disjunct check): the text that
    would be written must be covered by the grammar in `dslcheck.py`. Nothing validated that before
    the position-form bug - a rule the mapper rendered as `cast_at <id> at victim_info_x` sat in the
    published spec although the grammar has no token for that target, and a slice implementing the
    documented grammar would have failed on the artifact rather than on its own code.
    """
    label = f"{os.path.basename(source).rsplit('.', 1)[0]}"
    ok = (not m["refusals"] and not m["missing"] and m["spec"] and m["cls"]
          and not fidelity_failures(m))
    if not ok:
        return False, label
    lines = [
        f"# voidspark <- {os.path.basename(source)}   (roadmap item 264, stage 2 draft)",
        f"# class={m['cls']} spec={m['spec']} rules={len(m['rules'])}",
        f"# first match wins; the grammar is tools/rotation-dsl/dslcheck.py (it parses this file)",
    ]
    for lbl, line, _fn, _ast in m["rules"]:
        lines.append(f"# {lbl}")
        lines.append(line)
    text = "\n".join(lines) + "\n"
    m["dsl_errors"] = dslcheck.parse(text)
    if m["dsl_errors"]:
        return False, label
    with open(os.path.join(out_dir, label + ".dsl"), "w") as fh:
        fh.write(text)
    return True, label


SPELL_NAME_DBC = "SpellName"


def dump_spell_names(path, dbc_dir):
    """Write the `--spell-names` TSV from the server's own spell data.

    The client's `SpellName` DB2 carries a *copy table*: ids that name an existing record - 974
    (Earth Shield), 23922 (Shield Slam), 12294 (Mortal Strike) - are in `by_id` and **not** in the
    DB2's own record list, and the server resolves every one of them. Reading the record list here
    is the trap: that TSV lacks those ids and every spec refuses for unknown spell ids.
    """
    sys.path.insert(0, os.path.join(REPO, "dev-tools", "wowdb2"))
    from wowdb2 import open_table  # noqa: E402

    db2 = open_table(SPELL_NAME_DBC, directory=dbc_dir)
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    count = 0
    with open(path, "w") as fh:
        for spell_id, record in db2.by_id.items():
            if spell_id is None:
                continue
            fh.write(f"{spell_id}\t{record.get('Name') or ''}\n")
            count += 1
    return count


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--patch", default=DEFAULT_PATCH)
    ap.add_argument("--out", default=os.path.join(REPO, "build", "voidspark"))
    ap.add_argument("--inventory", action="store_true",
                    help="print the family's files/rules/verbs and the totals; write nothing")
    ap.add_argument("--dsl", action="store_true",
                    help="map every rule to the rotation DSL; write one .dsl per clean spec plus "
                         "the refusal report (all-or-nothing per spec)")
    ap.add_argument("--spell-names", default=None,
                    help="TSV of '<id>\\t<name>' from the server's spell data; every emitted "
                         "spell id is checked against it and an unknown id refuses its spec. "
                         "Produce it with --dump-spell-names, never with a raw DB2 record scan")
    ap.add_argument("--dump-spell-names", default=None, metavar="TSV",
                    help="write the id oracle (one '<id>\\t<name>' line per spell the server knows) "
                         "and exit; reads dev-tools/wowdb2 'SpellName' through by_id, which "
                         "includes the WDC5 copy ids")
    ap.add_argument("--dbc", default=os.path.join(REPO, "data", "dbc", "enUS"),
                    help="client DBC/DB2 directory for --dump-spell-names")
    args = ap.parse_args()

    if args.dump_spell_names:
        print(f"wrote {dump_spell_names(args.dump_spell_names, args.dbc)} spell id(s) to "
              f"{args.dump_spell_names}")
        return

    if not os.path.exists(args.patch):
        sys.exit(f"no patch at {args.patch} (refresh with the wow_framework tool's cores.pull op)")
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

    if not args.dsl:
        sys.exit("nothing to do: pass --inventory (measure the family) or --dsl (map to the DSL)")

    spell_names = None
    if args.spell_names:
        spell_names = {}
        with open(args.spell_names) as fh:
            for ln in fh:
                parts = ln.rstrip("\n").split("\t")
                if len(parts) >= 2 and parts[0].strip().isdigit():
                    spell_names[int(parts[0])] = parts[1]

    os.makedirs(args.out, exist_ok=True)
    aps = {p: t for p, t in files.items()
           if os.path.basename(p).startswith("Apl_") and "kRules" in t}
    ported, refused, rep = [], [], []
    all_spells = set()
    for path, text in sorted(aps.items()):
        m = map_unit(path, text, spell_names)
        all_spells.update(m["spells"])
        is_spec = os.path.basename(path).startswith("Apl_") and "Baseline" not in path
        if not m["spec"] or not m["cls"]:
            refused.append((path, "no RegisterRotation() with a resolvable class and spec"))
            continue
        ok, label = emit_spec(args.out, m, path, spell_names)
        rep.append((label, m))
        (ported if ok else refused).append((label, m))

    with open(os.path.join(args.out, "spell-ids.txt"), "w") as fh:
        for s in sorted(all_spells):
            fh.write(f"{s}\t{spell_names.get(s, '?') if spell_names else '?'}\n")

    with open(os.path.join(args.out, "refusals.md"), "w") as fh:
        fh.write("# Voidspark -> rotation DSL: refusal report (roadmap item 264, stage 2)\n\n")
        if spell_names is None:
            fh.write("**Spell ids were NOT validated** (no --spell-names): a spec's ids are "
                     "unchecked, so `missing` is empty by construction.\n\n")
        fh.write(f"mapped (all-or-nothing: **published**): {len(ported)}\n\n")
        fh.write(f"refused (nothing written): {len(refused)}\n\n")
        for label, m in refused:
            if isinstance(m, str):
                fh.write(f"## {label}\n\n{m}\n\n")
                continue
            ff = fidelity_failures(m)
            fh.write(f"## {label}\n\nrules={len(m['rules'])} refused={len(m['refusals'])}"
                     f" mapped+refused={len(m['rules']) + len(m['refusals'])}"
                     f" missing_spells={m['missing'] or '-'}\n\n")
            for fn, want, got in ff:
                fh.write(f"- **FIDELITY** `{fn}`: {want} true-returning path(s) in the source, "
                         f"{got} disjunct(s) emitted\n")
            if ff:
                fh.write("\n")
            for lineno, line, err in m.get("dsl_errors") or ():
                fh.write(f"- **DSL CONFORMANCE** line {lineno}: {err}\n    `{line}`\n")
            if m.get("dsl_errors"):
                fh.write("\n")
            for should, do, lbl, why, _ in m["refusals"]:
                fh.write(f"- `{should}` -> `{do}` ({lbl!r}): {why}\n")
            if m["missing"]:
                fh.write(f"- unknown spell ids: {m['missing']}\n")
            fh.write("\n")
        fh.write("## mapped specs\n\n")
        for label, m in ported:
            fh.write(f"- {label}: spec={m['spec']} class={m['cls']} rules={len(m['rules'])}"
                     f" spells={len(m['spells'])}\n")

    print(f"apl units with rules : {len(aps)}")
    print(f"specs published      : {len(ported)}")
    print(f"specs refused        : {len(refused)}")
    print(f"spell ids emitted    : {len(all_spells)}"
          + ("" if spell_names is None else f" (unknown: {sorted({s for s in all_spells if s not in spell_names})})"))
    conform = sum(len(m["rules"]) for _l, m in ported)
    conform_errs = sum(len(m.get("dsl_errors") or ())
                       for _l, m in ported + refused if isinstance(m, dict))
    print(f"dsl conformance      : {conform} published rule(s) parsed by dslcheck.py"
          f" ({conform_errs} error(s))")
    print(f"wrote {args.out}/{{*.dsl, refusals.md, spell-ids.txt}}")
    for label, m in ported:
        print(f"  published {label:<34} spec={m['spec']:<6} rules={len(m['rules'])}")


if __name__ == "__main__":
    main()
