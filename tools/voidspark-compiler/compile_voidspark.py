#!/usr/bin/env python3
"""Turn Voidspark's APL family into rotation *data* in our shape (roadmap item 264).

The design contract (user, verbatim, roadmap row 264 (decisions + the contract)): the port's unit is
**one `bot_rotation_strategies` row per (strategy, spec)** - the policy knobs plus a **rotation column
holding a compiled DSL** (answer 1: *"DSL rows now"*, which pulls item 267's format forward). The
strategy abstraction stays a GoF `BotRotationStrategy` whose implementations' content is data:
loaded and cached once, selected per class/spec/role, executed by one generic evaluator, with **no
per-strategy C++ added**. Patch 0215 is that seam; this compiler fills the data. See `README.md`
for the DSL grammar and the stage contract.

Why a compiler and not hand-authored rows: the mine ships **39 per-spec APLs (1 086 rules) plus 13
per-class baselines at spec 0 (159 rules) = 52 rule tables / 1 245 rules**. One spec by hand is one roadmap item
(~24 rotation + ~20 condition rows + spell-id verification), so the family is ~39 such items and
degrades quadratically; the *gates* are a small enumerable vocabulary, so the mapping is per rule,
not per file (some rules are ordinary C++ with multi-branch `if` rotations and must be **refused**).

The output is a per-spec **refusal report** (rules seen, rows
drafted, every refusal with its reason), all-or-nothing per spec; **nothing is applied
automatically**.

The sources live inside Voidspark's 11.7 MB packaging patch, not on disk (that repo
has no `src/` tree, and a `grep` over the patch stops at ~4 MB while its core hunks sit past line
266k - so this reads it by line, never by grep).

Usage:
    compile_voidspark.py --inventory                            # the family: files, rules, verbs
    compile_voidspark.py --dump-spell-names build/vs-ids.tsv    # the id oracle (see below)
    compile_voidspark.py --dsl --spell-names build/vs-ids.tsv --out build/voidspark
    compile_voidspark.py --dsl --spell-names build/vs-ids.tsv --publish   # + the committed tree

The id oracle is the **server's** spell data, which is the client's `SpellName` DB2 *including the
WDC5 copy table*: 974 (Earth Shield), 23922 (Shield Slam) and 12294 (Mortal Strike) exist only as
copy ids, so a TSV built from the DB2's own record list alone is missing them and refuses all 52
specs for unknown ids. `--dump-spell-names` reads through `dev-tools/wowdb2`'s `by_id` (414 004
ids) and is the only supported producer of the file item 264's answer 5 validates against.

`--publish` turns the `--dsl` drafts into committed rows: one
`<tree>/contrib/bots/rotations/voidspark/<spec>_<slug>.dsl` per clean spec, with the header directives
`compile_dsl.py` reads. It validates every file *before* writing any (never a half-written tree) and
never overwrites a differing row - the new text lands beside it as `<dest>.reimport`.
"""

from __future__ import annotations

import os
import re
import sys
from collections import Counter

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "lib"))
from pycommon import add_rotation_dsl, add_wowdb2, atomic_write, class_id, framework_tree, parser, repo_root, rotations_dir  # noqa: E402

REPO = str(repo_root())
TREE = str(framework_tree())   # `--tree DIR`, else $SRC, else <root>/trinitycore: --publish writes into it
add_rotation_dsl(TREE)
import dslcheck  # noqa: E402  (the reference parser: the emitted text must be covered by its grammar)
sys.path.insert(0, _HERE)
from aplmap import (Refusal, Walker, collect_gates, drop_conflicting, render, simplify, split_args, strip_comments,  # noqa: E402
                    translate_action, translate_action_arms, translate_body, value_helper_node)
DEFAULT_PATCH = os.path.join(
    REPO, "third-party-cores", "Voidspark", "patches",
    "0001-Port-Playerbot-V2-to-TrinityCore-12.1.0.69404.patch",
)

# The four emitter verbs the whole family uses (measured: cast 1 125, cast_at 65, start_attack 24,
# pet_cast 11 - `--inventory` is the authority, this is the sanity check). A rule whose action calls
# anything else cannot be expressed as one of our steps.
EMITTER_VERBS = ("cast_at", "cast", "start_attack", "pet_cast")
VERB_RE = re.compile(r"\b(" + "|".join(EMITTER_VERBS) + r")\s*\(")

# The spell ids the family names that build 69933 does not carry (verified against the client's
# `SpellName` DB2 by `--dump-spell-names`): a `knows(id)` gate for any of them is false and the
# matching cast can never happen, so a rule refused for one is dead, not unmappable. The names are
# hard-coded so the refusal report does not depend on the client data being present at run time.
HARMLESS_SPELL_NAMES = {
    121411: "Crimson Tempest",
    152173: "Serenity",
    152262: "Seraphim",
    196937: "Ghostly Strike",
    203538: "Blessing of Kings",
    205385: "Shadow Crash",
}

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
    # A leading attribute (`[[nodiscard]]` in the shared `ApCrowdControl.h`) must not hide the
    # definition: without this the header-only `ApInPvp`/`CanBeCCd`/`PickOffTargetCC` were
    # invisible to the shared table and surfaced as "unknown snapshot call ApInPvp()".
    r"(?:^|\n)(?:(?:\[\[[^\]]*\]\]|static|inline|constexpr)\s+)*"
    r"(?P<ret>[A-Za-z_][\w:]*(?:\s*<[^;{}()]*>)?(?:\s+const)?\s*\*{0,2})\s+"
    r"(?P<name>\w+)\s*\(([^()]*)\)\s*\{")
CONST_RE = re.compile(r"constexpr\s+[A-Za-z_][\w:]*\s+(\w+)\s*=\s*([0-9']+)\s*;")
REGISTER_ROT_RE = re.compile(r"RegisterRotation\s*\(\s*(CLASS_\w+)\s*,\s*(\w+)\s*,")


def iter_functions(text):
    """{name: (return type, params, body)} for every brace-matched function in the unit."""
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
        out[m.group("name")] = (m.group("ret").strip(), m.group(3), text[i:j - 1])
    return out

class HelperMap(dict):
    """Lazy, memoised, cycle-guarded translation of the unit's own `bool Helper(ctx)` functions.

    A call is inlined *with its arguments bound*: `WoundedFriendCount(ctx, 50)` translates the
    helper's body with `below_pct = 50`, not with the definition's own default. A numeric argument
    binds into `consts` (so it folds like any other constant), anything else into `aliases` (so a
    helper passing a caller's expression through composes). A helper whose return type is not
    `bool` is a *value* - a picked spell id, a pointer, a count - not a predicate: inlining it as
    a boolean would render a rule like `ready((knows(A) or knows(B)))` that compares a selection
    to a number, so it is refused instead.
    """

    def __init__(self, funcs, consts, unit):
        super().__init__()
        self.funcs, self.consts, self.unit, self.busy = funcs, consts, unit, set()
        self.cache = {}

    def __contains__(self, key):
        return key in self.funcs

    def __getitem__(self, key):
        return self.resolve(key, [])

    def resolve(self, key, args):
        # `repr` (not `render`): a braced `initializer_list` argument is a `("list", [...])` node
        # no expression renderer knows, and the cache key only has to be stable within the run.
        sig = (key, tuple(repr(a) for a in args))
        if sig in self.cache:
            return self.cache[sig]
        if key in self.busy:
            raise Refusal(f"helper {key}() recurses")
        ret, params, body = self.funcs[key]
        is_bool = ret.replace("inline ", "").replace("static ", "").strip() == "bool"
        # An `initializer_list` helper (`PickKnownAndReady(ctx, {A, B, C})`) is the one non-bool
        # helper that inlines soundly: the braced list is constant and the body's
        # `for (id : ids) if (knows(id) && ready(id)) return id;` unrolls to a pure OR chain (see
        # `aplmap.Walker.run`), so `PickKnownAndReady(...) != 0` renders the right predicate. Used
        # as a *value* (`e.cast(sid)`) it still refuses - a spell id is not a constant then.
        if not is_bool and "initializer_list" not in params:
            # item 266: a helper the mapper declares as a value node (a count over party members,
            # a pointer selector, a derived spell pick, the squared target distance) resolves to
            # that node instead of the branch refusal.
            declared = value_helper_node(key, args, self.consts, body)
            if declared is not None:
                if not args:
                    dict.__setitem__(self, key, declared)
                self.cache[sig] = declared
                return declared
            # A *value* helper (a picked id, a count, a resource) inlines soundly only when its
            # body is one expression: the early-return machinery folds a multi-`return` body into
            # boolean `and`/`or`, which the DSL evaluates as 0/1, so `PickKnown(...)` would render
            # `ready((knows(a) and 200) or ...)` - the id is gone. One `return`, no branch keyword,
            # and the body is a plain value expression (`Rage(ctx)` -> `power(1)`).
            plain = strip_comments(body)
            if len(TRUE_RETURN_RE.findall(plain)) != 1 or re.search(r"\b(if|for|while|switch)\b", plain):
                raise Refusal(f"helper {key}() returns {ret} through a branch (a value, not a "
                              f"predicate, and not a single expression)")
        self.busy.add(key)
        try:
            consts, aliases = self.bind(params, args)
            node = translate_body(body, consts, aliases, self.unit, self)
        finally:
            self.busy.discard(key)
        self.cache[sig] = node
        if not args:
            dict.__setitem__(self, key, node)
        return node

    def bind(self, params, args):
        """A helper call's `(consts, aliases)`: the call site's arguments bound into the helper's
        parameters (numeric -> constant, anything else -> alias, `ctx` dropped), falling back to
        the definition's own default when the caller omits one."""
        consts = dict(self.consts)
        aliases = {}
        passed = list(args)
        ctxarg = ("ctxarg",)
        for prm in split_args(params):
            prm = prm.strip()
            if not prm:
                continue
            pname = prm.split("=")[0].strip().split()[-1]
            if pname == "ctx":
                continue
            if not passed:
                if "=" in prm:
                    try:
                        consts[pname] = int(prm.split("=", 1)[1].strip().rstrip("uU"))
                    except ValueError:
                        pass
                continue
            node = passed.pop(0)
            if node == ctxarg:
                continue
            if node[0] == "num":
                consts[pname] = node[1]
            else:
                aliases[pname] = node
        return consts, aliases

    def arms(self, key, args):
        """A *value* helper's `(guard, value)` arms, or None when they cannot be enumerated.

        This is the action side of the same walk `resolve` does for predicates: `PickKnownAndReady`,
        `BestShadowstepSpell`, `PickHamstringTarget`, `PickHammerOfJusticeTarget`, ... Each arm is
        one return with its guard; the caller emits one DSL rule per arm. A bool helper is never a
        value (None), and a body the walker cannot reduce also refuses (None) - never a guess.
        """
        if key not in self.funcs:
            return None
        ret, params, body = self.funcs[key]
        if ret.replace("inline ", "").replace("static ", "").strip() == "bool":
            return None
        if key in self.busy:
            return None
        declared = value_helper_node(key, args, self.consts, body)
        if declared is not None:
            # A declared value helper (`PickHealTarget` -> the `lowest_friend` gate,
            # `BestShadowstepSpell` -> the `shadowstep` derived pick): one unguarded arm.
            return [(("num", 1), declared)]
        consts, aliases = self.bind(params, args)
        self.busy.add(key)
        try:
            return Walker(consts, aliases, self.unit, self).arms(body)
        except Refusal:
            return None
        finally:
            self.busy.discard(key)


def unit_tables(text):
    consts = {m.group(1): int(m.group(2).replace("'", "")) for m in CONST_RE.finditer(text)}
    return consts, iter_functions(text)


def shared_tables(files):
    """The `Combat/Apl/*.h` helpers every spec unit may call but does not define.

    `ApHealHelpers.h` (`ShouldCancelHealForSwapImpl`/`DoCancelHealForSwap`), `ApDispelHelpers.h`
    (`DispelTargetWithPriority`) and `ApCrowdControl.h` (`CanBeCCd`) are header-only shared
    helpers; the per-unit scan cannot see them. Merged as a fallback - a unit's own definition of
    a name wins (`Apl_Baseline_Common.h`'s helpers are also duplicated into every spec unit).
    """
    consts, funcs = {}, {}
    for path, text in files.items():
        if "Combat/Apl/" not in path or not path.endswith((".h", ".hpp")):
            continue
        c, f = unit_tables(text)
        consts.update(c)
        funcs.update(f)
    return consts, funcs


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


def map_unit(path, text, spell_names=None, shared=None):
    """One translation unit -> {spec, class, rules, refusals, harmless, spells, fidelity}.

    A rule refused *only* because its spell id is absent from the `--spell-names` oracle is
    `harmless`, not hard: `knows(id)` is false on this build and the cast can never happen, so the
    rule is dead weight the rotation may drop. It is not emitted and is reported separately. Any
    other refusal stays hard and blocks the whole spec (all-or-nothing).
    """
    consts, funcs = unit_tables(text)
    if shared is not None:
        # The header-only helpers (`ApHealHelpers.h`'s `ShouldCancelHealForSwapImpl`,
        # `ApDispelHelpers.h`'s `DispelTargetWithPriority`, `ApCrowdControl.h`'s `CanBeCCd`)
        # resolve here; the unit's own definitions win when a name exists in both
        # (`Apl_Baseline_Common.h`'s helpers are also duplicated into every spec unit).
        consts = {**shared[0], **consts}
        funcs = {**shared[1], **funcs}
    helpers = HelperMap(funcs, consts, path)
    reg = REGISTER_ROT_RE.search(text)
    spec = consts.get(reg.group(2)) if reg else None
    cls = class_id(reg.group(1)) if reg else None
    rules, refusals, harmless, spells, gates, fidelity = [], [], [], [], set(), []
    source_rules = mapped_sources = harmless_sources = 0
    for _arr, triples in parse_rules(text):
        for should, do, label in triples:
            source_rules += 1
            try:
                expr = translate_body(funcs[should][2], consts, {}, path, helpers)
                arms = translate_action_arms(funcs[do][2], consts, {}, path, helpers)
            except Refusal as e:
                refusals.append((should, do, label, str(e), ""))
                continue
            except KeyError as e:
                refusals.append((should, do, label, f"no definition for {e}", ""))
                continue
            # The mapper renders a rule per source rule; the fourth invariant is that every
            # *mapped* rule parses under the executable grammar. A mapping that produced a name
            # the DSL does not declare (an inferable cast target the grammar has no token for, a
            # `<gate>_<field>` spelling no gate answers) is a refusal here, not a rule that fails
            # in the evaluator: the conformance error would otherwise sit in a refused spec's
            # report and look like a tree-wide defect instead of "this rule did not map".
            # One source action can be several DSL rules: a *picked* action (its spell id or target
            # comes from a value helper) emits one rule per return branch, each with that branch's
            # guard (see `translate_action_arms`). Every arm must parse or the whole source rule is
            # refused - the arms are validated as a set before any is kept.
            emitted, bad = [], None
            for guard, action in arms:
                expr2 = expr if guard is None else simplify(("and", drop_conflicting(expr, guard), guard))
                line = f"when {render(expr2)} -> {action}"
                try:
                    dslcheck.parse_rule(line)
                except SyntaxError as exc:
                    bad = (f"rendered DSL is not conformant: {exc}", line)
                    break
                emitted.append((line, action, expr2))
            if bad is not None:
                refusals.append((should, do, label, bad[0], bad[1]))
                continue
            src = funcs[should][2] if should in funcs else ""
            want, got = true_returns(src), count_ors(expr)
            fidelity.append((should, want, got))
            kept_before = len(rules)
            for line, action, expr2 in emitted:
                rule_spell = None
                toks = action.split()
                if len(toks) > 1 and toks[1].isdigit():
                    rule_spell = int(toks[1])
                    spells.append(rule_spell)
                if spell_names is not None and rule_spell is not None and rule_spell not in spell_names:
                    # The id is absent from this build's spell data: the arm is dead, not
                    # unmappable. Dropping it keeps the rotation honest (a cast the bot can never
                    # take) and lets a spec whose only losses are such arms publish.
                    harmless.append((should, do, label, rule_spell))
                    continue
                rules.append((label, line, should, expr2))
                collect_gates(expr2, gates)
            if len(rules) == kept_before:
                # Every arm of this source rule was dead weight (spell id absent from the build).
                harmless_sources += 1
    # Source-rule accounting: each source rule is exactly one of mapped / hard-refused / harmless.
    # `len(m["rules"])` is the *emitted DSL rule* count (a picked action can yield several), so the
    # report prints the source-rule numbers here and the emitted count as `arms=`.
    mapped_sources = source_rules - len(refusals) - harmless_sources
    missing = sorted({s for s in spells if spell_names is not None and s not in spell_names})
    return dict(path=path, spec=spec, cls=cls, rules=rules, refusals=refusals,
                harmless=harmless, spells=sorted(set(spells)), missing=missing, gates=sorted(gates),
                fidelity=fidelity, source_rules=source_rules, mapped_sources=mapped_sources,
                harmless_sources=harmless_sources, dsl_errors=[])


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
    # A spec publishes when every rule either mapped or is `harmless` (its spell id is absent from
    # this build, so the rule is dead); only a *hard* refusal blocks it. `m["missing"]` is
    # informational - every id in it belongs to a harmless rule, never to a mapped one.
    ok = (not m["refusals"] and m["spec"] and m["cls"] and not fidelity_failures(m))
    if not ok:
        return False, label
    lines = [
        f"# voidspark <- {os.path.basename(source)}   (roadmap item 264, stage 2 draft)",
        f"# class={m['cls']} spec={m['spec']} rules={m['source_rules']}"
        + (f" arms={len(m['rules'])}" if len(m["rules"]) != m["source_rules"] else "")
        + (f" (harmless omitted: {len(m['harmless'])})" if m.get("harmless") else ""),
        f"# first match wins; the grammar is contrib/bots/rotation-dsl/dslcheck.py (it parses this file)",
    ]
    for lbl, line, _fn, _ast in m["rules"]:
        lines.append(f"# {lbl}")
        lines.append(line)
    text = "\n".join(lines) + "\n"
    m["dsl_errors"] = dslcheck.parse(text)
    if m["dsl_errors"]:
        return False, label
    atomic_write(os.path.join(out_dir, label + ".dsl"), text)
    return True, label


# ---------------------------------------------------------------------------------------------
# `--publish`: the committed tree. `emit_spec` writes a *draft* (a bare rotation, no header); a
# published spec is the row file `contrib/bots/rotations/voidspark/<spec>_<slug>.dsl` that
# `compile_dsl.py` reads. The slug mirrors `contrib/bots/rotations/native/` (spec 73 -> `protection`),
# so a Voidspark row lines up with the hand-authored native row for the same spec.
# ---------------------------------------------------------------------------------------------
PUBLISH_DIR = os.path.join(str(rotations_dir(TREE)), "voidspark")
NATIVE_DIR = os.path.join(str(rotations_dir(TREE)), "native")
PUBLISH_FILENAME_RE = re.compile(r"^(\d+)_(.+)\.dsl$")


def publish_slug(spec, source):
    """The committed slug: the native row's when one exists, else the APL name's.

    `Apl_Warrior_Protection.cpp` -> `warrior_protection`; spec 73 -> `protection` (its native row).
    """
    if os.path.isdir(NATIVE_DIR):
        hits = sorted(f for f in os.listdir(NATIVE_DIR)
                      if f.startswith(f"{spec}_") and f.endswith(".dsl"))
        if hits:
            return hits[0][len(str(spec)) + 1:-len(".dsl")]
    base = os.path.basename(source).rsplit(".", 1)[0]
    if base.startswith("Apl_"):
        base = base[len("Apl_"):]
    return base.lower() or "spec"


def publish_document(source, m):
    """One published spec's committed row file: the family's policy header, a provenance block,
    then the mapped rotation (the draft's rule lines, unchanged)."""
    comment = (f"Voidspark {os.path.basename(source).rsplit('.', 1)[0]} "
               f"(spec {m['spec']}, class {m['cls']}): imported rotation")
    lines = [
        "strategy voidspark",
        f"spec {m['spec']}",
        f"comment {comment}",
        # The family's tank-shaped policy, exactly the committed 73 row's header. The engine reads
        # `out_of_melee_rotation` only for the party tank (`BotRotationMgr.cpp`), so it is inert for
        # a non-tank spec.
        "hold_tank_swing 0",
        "wait_for_attack_ms 0",
        "out_of_melee_rotation 1",
        "",
        f"# Imported from Voidspark's {os.path.basename(source)} (spec {m['spec']}, class "
        f"{m['cls']}) by",
        f"# `tools/voidspark-compiler --dsl --publish` ({len(m['rules'])} rules, all mapped; see",
        "# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it",
        "# directly, then run the DSL compiler to regenerate the SQL. Re-import only when",
        "# third-party-cores/Voidspark is updated.",
        "",
    ]
    for label, line, _should, _expr in m["rules"]:
        lines.append(f"# {label}")
        lines.append(line)
    return "\n".join(lines) + "\n"


def publish_specs(published, directory):
    """Validate every file, then write them - never a half-written tree.

    The validation is `dslcheck.parse_document` (the executable grammar) plus the name/dir
    agreement `compile_dsl.py` enforces (the `strategy` directive is the directory, the filename's
    leading number is the `spec`). Any problem aborts *all* writes and is returned instead. A
    destination that exists and differs is a hand-tuned row: it is never overwritten - the new text
    lands beside it as `<dest>.reimport`.
    """
    want_dir = os.path.basename(os.path.normpath(directory))
    plan, problems = [], []
    for _label, m in published:
        slug = publish_slug(m["spec"], m["path"])
        filename = f"{m['spec']}_{slug}.dsl"
        dest = os.path.join(directory, filename)
        text = publish_document(m["path"], m)
        directives, errors = dslcheck.parse_document(text)
        for lineno, line, err in errors:
            problems.append(f"{dest}:{lineno}: {err}\n    {line}" if line else f"{dest}: {err}")
        if errors:
            continue
        if directives.get("strategy") != want_dir:
            problems.append(f"{dest}: `strategy {directives.get('strategy')}` disagrees with "
                            f"directory {want_dir!r}")
        match = PUBLISH_FILENAME_RE.match(filename)
        if not match or int(match.group(1)) != directives.get("spec"):
            problems.append(f"{dest}: filename {filename!r} disagrees with "
                            f"`spec {directives.get('spec')}`")
        plan.append((dest, text))
    if problems:
        return None, problems
    os.makedirs(directory, exist_ok=True)
    written, kept = [], []
    for dest, text in plan:
        if os.path.exists(dest):
            with open(dest, encoding="utf-8") as fh:
                if fh.read() == text:
                    kept.append((dest, "up to date"))
                    continue
            atomic_write(dest + ".reimport", text)
            kept.append((dest + ".reimport", "destination differs - never overwritten"))
            continue
        atomic_write(dest, text)
        written.append((dest, "new"))
    return (written, kept), []


SPELL_NAME_DBC = "SpellName"


def dump_spell_names(path, dbc_dir):
    """Write the `--spell-names` TSV from the server's own spell data.

    The client's `SpellName` DB2 carries a *copy table*: ids that name an existing record - 974
    (Earth Shield), 23922 (Shield Slam), 12294 (Mortal Strike) - are in `by_id` and **not** in the
    DB2's own record list, and the server resolves every one of them. Reading the record list here
    is the trap: that TSV lacks those ids and every spec refuses for unknown spell ids.
    """
    add_wowdb2()
    from wowdb2 import open_table  # noqa: E402

    db2 = open_table(SPELL_NAME_DBC, directory=dbc_dir)
    count = 0

    def lines():
        nonlocal count
        for spell_id, record in db2.by_id.items():
            if spell_id is None:
                continue
            count += 1
            yield f"{spell_id}\t{record.get('Name') or ''}\n"

    atomic_write(path, lines())
    return count


def main():
    ap = parser(__doc__)
    ap.add_argument("--patch", default=DEFAULT_PATCH)
    ap.add_argument("--tree", default=TREE,
                    help="the framework tree whose dslcheck.py and contrib/bots/rotations/ this reads and --publish "
                         "writes (default $SRC, else <root>/trinitycore); name a slice's stacks/active/<name>/tree, "
                         "never the live clone")
    ap.add_argument("--out", default=os.path.join(REPO, "build", "voidspark"))
    ap.add_argument("--inventory", action="store_true",
                    help="print the family's files/rules/verbs and the totals; write nothing")
    ap.add_argument("--dsl", action="store_true",
                    help="map every rule to the rotation DSL; write one .dsl per clean spec plus "
                         "the refusal report (all-or-nothing per spec)")
    ap.add_argument("--publish", nargs="?", const=PUBLISH_DIR, default=None, metavar="DIR",
                    help="after --dsl, also write each clean spec into the committed tree "
                         f"(default {os.path.relpath(PUBLISH_DIR, REPO)}) as <spec>_<slug>.dsl, the "
                         "row file compile_dsl.py reads: the family policy header, a provenance "
                         "block, then the rotation. Every file is validated first (dslcheck "
                         "parse_document + the name/dir agreement) and nothing is written if any "
                         "fails; a differing destination is kept and the new text lands beside it "
                         "as <dest>.reimport, never overwriting a hand-tuned row")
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
    shared = shared_tables(files)
    for path, text in sorted(aps.items()):
        m = map_unit(path, text, spell_names, shared)
        all_spells.update(m["spells"])
        is_spec = os.path.basename(path).startswith("Apl_") and "Baseline" not in path
        if not m["spec"] or not m["cls"]:
            refused.append((path, "no RegisterRotation() with a resolvable class and spec"))
            continue
        ok, label = emit_spec(args.out, m, path, spell_names)
        rep.append((label, m))
        (ported if ok else refused).append((label, m))

    atomic_write(os.path.join(args.out, "spell-ids.txt"),
                 (f"{s}\t{spell_names.get(s, '?') if spell_names else '?'}\n"
                  for s in sorted(all_spells)))

    report = []
    report.append("# Voidspark -> rotation DSL: refusal report (roadmap item 264, stage 2)\n\n")
    if spell_names is None:
        report.append("**Spell ids were NOT validated** (no --spell-names): a spec's ids are "
                      "unchecked, so `missing` is empty by construction.\n\n")
    report.append(f"mapped (all-or-nothing: **published**): {len(ported)}\n\n")
    report.append(f"refused (nothing written): {len(refused)}\n\n")
    for label, m in refused:
        if isinstance(m, str):
            report.append(f"## {label}\n\n{m}\n\n")
            continue
        ff = fidelity_failures(m)
        # Source-rule terms: `rules` counts the APL's own rules, `arms` the emitted DSL rules a
        # picked action expands to. The fidelity invariant is per source rule, so this header
        # keeps `rules == mapped + hard_refused + harmless` in those terms.
        report.append(f"## {label}\n\nrules={m['source_rules']}"
                      f" mapped={m['mapped_sources']} hard_refused={len(m['refusals'])}"
                      f" harmless={m['harmless_sources']}"
                      f" (mapped+hard+harmless={m['mapped_sources'] + len(m['refusals']) + m['harmless_sources']})"
                      f" arms={len(m['rules'])}"
                      f" missing_spells={m['missing'] or '-'}\n\n")
        for fn, want, got in ff:
            report.append(f"- **FIDELITY** `{fn}`: {want} true-returning path(s) in the source, "
                          f"{got} disjunct(s) emitted\n")
        if ff:
            report.append("\n")
        for lineno, line, err in m.get("dsl_errors") or ():
            report.append(f"- **DSL CONFORMANCE** line {lineno}: {err}\n    `{line}`\n")
        if m.get("dsl_errors"):
            report.append("\n")
        for should, do, lbl, why, _ in m["refusals"]:
            report.append(f"- `{should}` -> `{do}` ({lbl!r}): {why}\n")
        for should, do, lbl, spell_id in m.get("harmless") or ():
            report.append(f"- harmless `{should}` -> `{do}` ({lbl!r}): spell {spell_id} "
                          f"({HARMLESS_SPELL_NAMES.get(spell_id, 'absent from this build')}) is not "
                          f"in this build - rule omitted, not a refusal\n")
        report.append("\n")
    report.append("## mapped specs\n\n")
    for label, m in ported:
        report.append(f"- {label}: spec={m['spec']} class={m['cls']} rules={m['source_rules']}"
                      + (f" arms={len(m['rules'])}" if len(m["rules"]) != m["source_rules"] else "")
                      + f" spells={len(m['spells'])}"
                      + (f" harmless={len(m['harmless'])}" if m.get("harmless") else "") + "\n")
    atomic_write(os.path.join(args.out, "refusals.md"), "".join(report))

    print(f"apl units with rules : {len(aps)}")
    print(f"specs published      : {len(ported)}")
    print(f"specs refused        : {len(refused)}")
    harmless_total = sum(m["harmless_sources"] for _l, m in ported + refused if isinstance(m, dict))
    print(f"harmless rule(s)     : {harmless_total} (spell id absent from this build; rule omitted)")
    print(f"spell ids emitted    : {len(all_spells)}"
          + ("" if spell_names is None else f" (unknown: {sorted({s for s in all_spells if s not in spell_names})})"))
    conform = sum(len(m["rules"]) for _l, m in ported)
    conform_errs = sum(len(m.get("dsl_errors") or ())
                       for _l, m in ported + refused if isinstance(m, dict))
    print(f"dsl conformance      : {conform} published rule(s) parsed by dslcheck.py"
          f" ({conform_errs} error(s))")
    print(f"wrote {args.out}/{{*.dsl, refusals.md, spell-ids.txt}}")
    for label, m in ported:
        print(f"  published {label:<34} spec={m['spec']:<6} rules={m['source_rules']}"
              + (f" arms={len(m['rules'])}" if len(m["rules"]) != m["source_rules"] else "")
              + (f" harmless={len(m['harmless'])}" if m.get("harmless") else ""))

    if args.publish is not None:
        result, problems = publish_specs(ported, args.publish)
        if result is None:
            print(f"publish: REFUSED - nothing written, {len(problems)} problem(s):")
            for p in problems:
                print(f"  {p}")
        else:
            written, kept = result
            print(f"publish: {len(written)} new, {len(kept)} kept -> {args.publish}")
            for path, note in written + kept:
                print(f"  {note:<42} {path}")


if __name__ == "__main__":
    main()
