#!/usr/bin/env python3
"""A reference parser for the rotation DSL.

The importers emit DSL *text* and the C++ evaluator reads it; this file verifies that every rule is
covered by the grammar both sides implement.

The grammar here is **the specification**, executable: `--dsl` runs it over every rule it
publishes and refuses a spec whose text it cannot parse, and the C++ evaluator implements the same
productions. It is strict about *shape* and about *names*: the gate, symbol and set vocabularies
are declared below (and cross-checked against the engine's own tables by
`engine_table_disagreements()` / `--check-engine`), so a typo'd gate is refused here rather than at
load - the engine's loader refuses an unknown gate all-or-nothing per `(strategy, spec)`, so a typo
that passed this parser would cost a spec its whole rotation at the next boot.

    rule    := 'when' expr '->' action
    expr    := ternary
    ternary := or ( '?' expr ':' expr )?
    or      := and ( 'or' and )*
    and     := not ( 'and' not )*
    not     := 'not' not | cmp
    cmp     := add ( ('<=' | '>=' | '<' | '>' | '==' | '!=') add )?
    add     := mul ( ('+' | '-') mul )*
    mul     := atom ( ('*' | '/') atom )*
    atom    := '(' expr ')' | gate | number | symbol | derived
    gate    := NAME [ '(' expr {',' expr} ')' ]
    quant   := ('any' | 'count' | 'first') '(' set ',' expr ')'
                                                           # a set name, then an expr over its
                                                           # fields; `first` returns the first
                                                           # matching element (a unit), so it is
                                                           # legal in target position too
    symbol  := NAME                                        # a constant the engine's SYMBOLS[] holds
    derived := NAME                                        # a *derived spell*: its value is the
                                                           # bot's own (`taunt` today), so no
                                                           # constant table can carry it - the
                                                           # engine resolves it per bot at eval time
    id      := number | derived
    action  := 'cast' id [target] [empower] [pool] | 'pet_cast' id [target]
             | 'cast_at' id 'at' target [empower]
    pool    := 'pool'                                   # on 'cast' only: a refusal for lack of
                                                        # power ends the tick on this rule
    empower := 'empower' number                         # release an empower spell at
                                                        # rank N (omitted = max); the engine checks
                                                        # the spell is an empower and N is in range
             | 'start_attack' target ('else' target)*
             | 'noop'                                   # fire nothing (an explicit idle rule)
             | 'use_item' category                      # item 666: use the strongest usable
                                                        # bag item of the category on the bot
                                                        # itself; falls through when none is
                                                        # usable (empty bags, cooldown)
             | 'use_trinket'                            # use the first ready on-use effect of
                                                        # the bot's equipped trinkets (an enemy
                                                        # target: the victim); falls through when
                                                        # none is ready
             | 'cancel_cast'                            # interrupt the bot's in-flight cast;
                                                        # an engine verb (no id, no target)
    target  := 'victim' | 'current_target' | 'untaunted' | 'interruptible' | 'kick'
             | 'lowest_ally' | 'lowest_mana_ally' | 'group_tank' | 'attacker'
             | 'nearby_enemy' | 'self' | 'focus' | 'party_member'
             | first '(' set ',' expr ')'               # the aggregate element is a unit, so
                                                        # `first` is a target as well as an atom
                                                        # (`DoBeaconOfFaith`: the first member
                                                        # without the beacon aura)
             # … or any gate `dsl_vocab.GATES` declares with kind 'ptr' (`POINTER_GATES`): a
             # pointer-returning gate *names a unit selection*, so one production covers the
             # family's own picks (`lowest_friend`, `cc_target`, the `dispel_*` walks, …)
             # 'party_member' is the party member that most needs the step's spell - the party's
             # *tank* whenever it is inside the rule's band, else the lowest-health member - skipping anyone not actually hurt, who
             # already carries the rule's target-aura-missing aura, or who is already the target of
             # a heal in flight. Distinct from 'lowest_ally' (no tank preference, no in-flight
             # skip), and its candidate-side gates filter the *candidate list*, not one picked
             # member (see `BotRotationMgr::ResolvePartyHealTarget`).

A committed document — `bot_rotations_dsl/<strategy>/<spec>_<slug>.dsl` — is **the source of one
`bot_rotation_strategies` row**: a leading header of directives (the row's own columns) and then the
rotation. `strategy` and `spec` are required; every other directive is a policy column, and its
absence means the column's NULL (inherit `Bot.Assist.*`) or default, never a guess:

    strategy voidspark
    spec 73
    comment Voidspark tank rotation (warrior Protection)
    hold_tank_swing 0
    out_of_melee_rotation 1
    when knows(355) and ready(355) and untaunted_enemy -> cast 355 untaunted

The SQL is generated from these files (the DSL is the source; the compiler is a build step), so a
tuning edit is a file edit and never a C++ change — a new *gate* is the one thing that is engine
surface. `spec 0` is the strategy's "any" row.

Usage: `parse_document(text)` -> (directives, [(line number, source line, error), ...]) for a
committed file; `parse(text)` -> the same for a bare rotation (an importer's draft, no header).
"""

from __future__ import annotations

import os
import re

from dsl_vocab import ELEMENT_FIELDS, GATES

TARGETS = frozenset((
    "victim", "current_target", "untaunted", "interruptible", "kick", "lowest_ally",
    "lowest_mana_ally", "group_tank", "attacker", "nearby_enemy", "self", "focus",
    # native's `target_type = 3` (tank-first, else lowest health, skipping a heal in flight) - see
    # the production comment above; `lowest_ally` is a different selection.
    "party_member",
))
# A gate whose declared kind is "ptr" names a unit selection, so it is both an expression atom
# (its truthiness) and an action target. `dsl_vocab.GATES` is the single source: a new pointer
# gate is added once and both positions accept it. One rule, no per-token list.
POINTER_GATES = frozenset(name for name, (kind, _arity) in GATES.items() if kind == "ptr")
ACTIONS = frozenset(("cast", "pet_cast", "cast_at", "start_attack", "noop", "cancel_cast",
                     "cancel_channel", "use_item", "use_trinket"))
# The consumable categories `use_item` takes; the engine picks the strongest usable item of the
# category in the bot's bags.
ITEM_CATEGORIES = frozenset(("drink", "food", "heal_potion", "mana_potion", "healthstone"))
# Item 810: a target block (`bot_rotations_dsl/_targeting/`) engages, rests or holds and does
# nothing else; a rotation never engages or rests (the engine's `ParseMode`).
TARGETING_ACTIONS = frozenset(("engage", "rest", "noop"))
# The aggregate forms: `any` / `count` reduce to a bool / an int, while `first` *returns* the first
# element of the set matching the expr (a unit) - which is why it is legal in target position too.
QUANTIFIERS = frozenset(("any", "count", "first"))
# Item 810: the target blocks' rankings - shaped like `first`, an element (a unit).
RANKINGS = frozenset(("nearest", "lowest_hp", "edge"))
KEYWORDS = frozenset(("when", "and", "or", "not", "else", "at")) | QUANTIFIERS | RANKINGS | TARGETS

# ------------------------------------------------------------------------------------------------
# The engine's vocabulary. Shape and names are both checked here because they are checked in
# different places otherwise: this parser is what `tools/rotation-dsl/compile_dsl.py` and the
# voidspark importer run over every published rule, while the C++ loader
# (`BotRotationMgr::Load` -> `BotRotationDsl::Parse`) refuses a rotation naming a gate no engine
# predicate answers, **all-or-nothing per (strategy, spec)**. A typo'd gate therefore used to pass
# `compile_dsl.py --check` and cost that spec its entire rotation at the next boot.
#
# `dsl_vocab.GATES` is the family's declared gate set (what the mappers emit); the engine's own
# `GATES[]` adds the names its mapper derives off the family's pointer fields and the fields of a
# quantifier element, and it is the **authority** - `engine_table_disagreements()` re-reads
# `GATES[]`/`SYMBOLS[]`/`SETS[]` from the C++ source and reports every name the two sides disagree
# about, so this copy cannot drift silently (`--check-engine`).
# ------------------------------------------------------------------------------------------------
_ENGINE_TABLE = "trinitycore/src/server/game/Bots/BotRotationMgr.cpp"

# The names the engine's `GATES[]` carries beyond `dsl_vocab.GATES`: the derived reads off the
# family's pointer fields (`lowest_hp_on_map_*`) and the fields of a quantifier element
# (`any(target_auras, remaining_ms < 3000)`).
DERIVED_GATES = frozenset((
    "lowest_hp_on_map_online", "lowest_hp_on_map_hp", "lowest_hp_on_map_max_hp",
    "lowest_hp_on_map_hp_pct", "lowest_hp_on_map_guid",
    "hp", "max_hp", "hp_pct", "guid", "alive", "spell_id", "stacks", "remaining_ms",
    "duration_ms",
    # item 810: the target blocks' element facts
    "distance", "pack", "is_objective", "attacking_me", "level_diff",
    # item 995
    "incoming_pct",
    # item 1033 phase C
    "deadly", "deadly_by_ability", "external_claimed",
))

ENGINE_GATES = frozenset(GATES) | DERIVED_GATES

# The enum constants a bare name may be (`BotRotationMgr.cpp`'s `SYMBOLS[]`): the family's globals
# plus the values its own vocabulary compares against.
ENGINE_SYMBOLS = frozenset((
    "true", "false", "unknown", "none", "self", "tank", "healer", "damage", "dps",
    "POWER_MANA", "POWER_RAGE", "POWER_FOCUS", "POWER_ENERGY", "POWER_COMBO_POINTS", "POWER_RUNES",
    "POWER_RUNIC_POWER", "POWER_SOUL_SHARDS", "POWER_LUNAR_POWER", "POWER_HOLY_POWER",
    "POWER_ALTERNATE", "POWER_MAELSTROM", "POWER_CHI", "POWER_INSANITY", "POWER_ARCANE_CHARGES",
    "POWER_FURY", "POWER_PAIN", "POWER_ESSENCE",
    "lead_absorb", "lead_external", "lead_heal",
))

# The aggregate sets `any(<set>, ...)` / `count(<set>, ...)` iterate (`BotRotationMgr.cpp`'s
# `SETS[]`; `nearby_enemies` is its alias for the same set as `alive_nearby_enemies`).
ENGINE_SETS = frozenset((
    "attackers", "alive_attackers", "fightable_attackers", "alive_nearby_enemies",
    "nearby_enemies", "own_auras", "target_auras",
    "party_members",                      # item 266: the member aggregate (group + self)
    "in_the_way", "objectives", "party_fights",   # item 810: the target blocks' candidate sets
    "in_range",                                   # item 811: the ranged stand-and-pull set
))

# The names read off a quantifier **element** rather than the bot (`GATES[]`'s rows whose third
# column is `true`, reached by `Evaluate`'s `ElementField` dispatch before the scalar path). The
# two sides are compared like the tables above: a name the vocabulary declares an element field
# that the engine has no element case for is the silent-misread class - the mapper emits a bare
# name the family read off the member, and the rule reads the bot instead (`role` and
# `is_casting`, 2026-10-05).
ENGINE_ELEMENT_FIELDS = frozenset(ELEMENT_FIELDS)

# The **derived spells** a bare name may be (`BotRotationMgr.cpp`'s `DERIVED_SPELLS[]`). A derived
# spell is not a constant - its value is resolved from the bot itself (roadmap item 269), which is
# why it is a vocabulary of its own and not a `SYMBOLS[]` row. `taunt` is the class's own taunt
# spell, read from the class's ability data, so one rule line serves every class that has one
# instead of six ids pasted into every rotation.
ENGINE_DERIVED_SPELLS = frozenset((
    "taunt",
    # item 266 value-helper picks (one derived name per purpose; the engine resolves the
    # ordered variant list per bot, like `taunt`)
    "demon_spikes", "fiery_brand", "fel_devastation", "sigil_of_flame", "throw_glaive",
    "corruption", "soulstone", "immolate", "shadowstep", "roll_the_bones", "shuriken_storm",
    "bloodlust", "blade_dance",
))

_ENGINE_TABLES = (
    # (the C++ table, its declaration text, one entry, the vocabulary declared above)
    # A row's trailing columns beyond the name are tolerated (an arity, a flag): a column the engine
    # adds must not break the cross-check before this parser learns to read it.
    ("GATES", "GATES[] =",
     re.compile(r'\{\s*"([A-Za-z0-9_]+)"\s*,\s*G_[A-Za-z0-9_]+\s*,\s*(?:true|false)\s*(?:,\s*\d+\s*)?\}'),
     ENGINE_GATES),
    ("SYMBOLS", "SYMBOLS[] =", re.compile(r'\{\s*"([A-Za-z0-9_]+)"\s*,\s*-?\d+\s*\}'),
     ENGINE_SYMBOLS),
    ("SETS", "SETS[] =", re.compile(r'\{\s*"([A-Za-z0-9_]+)"\s*,\s*Set::[A-Za-z]+\s*\}'),
     ENGINE_SETS),
    # The element fields are `GATES[]`'s `true` rows - the same table read through the third
    # column, so the two declarations above cannot drift apart.
    ("ELEMENT_FIELDS", "GATES[] =",
     re.compile(r'\{\s*"([A-Za-z0-9_]+)"\s*,\s*G_[A-Za-z0-9_]+\s*,\s*true\s*(?:,\s*\d+\s*)?\}'),
     ENGINE_ELEMENT_FIELDS),
    ("DERIVED_SPELLS", "DERIVED_SPELLS[] =",
     re.compile(r'\{\s*"([A-Za-z0-9_]+)"\s*,\s*(?:[A-Za-z_][A-Za-z0-9_]*::)*DerivedSpell::[A-Za-z_]+\s*\}'),
     ENGINE_DERIVED_SPELLS),
    # The parser's `target()` accepts `TARGETS | POINTER_GATES`, so a pointer gate name must also
    # resolve as an engine target (`ParseTarget` consults `TARGET_TABLE`). `TARGET_TABLE` names
    # the explicit grammar targets; the engine promotes its pointer gates to `TARGET_TABLE` rows.
    ("TARGET_TABLE", "TARGET_TABLE[] =",
     re.compile(r'\{\s*"([A-Za-z0-9_]+)"\s*,\s*(?:[A-Za-z_][A-Za-z0-9_]*::)*TargetKind::[A-Za-z0-9_]+\s*\}'),
     frozenset(TARGETS | POINTER_GATES)),
)

# `GATES[]`'s optional fourth column: the minimum number of arguments the gate's body reads (the
# engine declares it; a gate without the column reads none). A call with fewer arguments is refused,
# because the bodies answer `node.Args.empty() ? 0` - i.e. a call like `has_aura()` would be a rule
# that is silently always false, the same failure class as the typo'd gate this module refuses.
_GATE_ENTRY_RE = re.compile(r'\{\s*"([A-Za-z0-9_]+)"\s*,\s*G_[A-Za-z0-9_]+\s*,\s*(?:true|false)\s*'
                            r'(?:,\s*(\d+)\s*)?\}')


def _resolve_engine_table(path=None):
    """The `BotRotationMgr.cpp` to read (its `BotRotationMgr*.{h,cpp}` siblings are read with it): the caller's path, else `$DSL_ENGINE_CPP`, else the repo
    root's live tree. The variable is how a slice validates a rotation against the engine in its own
    tree before that engine is integrated (roadmap item 471: a new gate and its first rule ship in
    the same slice)."""
    override = os.environ.get("DSL_ENGINE_CPP")
    if not path and override and not os.path.isfile(override):
        # An absent default tree means "no engine to check against"; a named one that is absent is
        # a typo, and skipping the check would pass the very rotation the variable was set to test.
        raise SystemExit(f"DSL_ENGINE_CPP={override}: no such file")
    return path or override or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))), _ENGINE_TABLE)


def _read_engine_text(resolved):
    """The engine text: the resolved `BotRotationMgr.cpp` plus its sibling `BotRotationMgr*.h` /
    `BotRotationMgr*.cpp` files in the same directory (a table may live in `BotRotationMgrInternal.h`
    after a split). Each table ends at its own `\n    };`, so the concatenation parses per table."""
    here = os.path.dirname(resolved)
    names = sorted(n for n in os.listdir(here or ".")
                   if n.startswith("BotRotationMgr") and n.endswith((".h", ".cpp"))
                   and os.path.join(here, n) != resolved)
    parts = []
    for path in [resolved] + [os.path.join(here, n) for n in names]:
        with open(path, encoding="utf-8") as fh:
            parts.append(fh.read())
    return "\n".join(parts)


def _cpp_table_body(text, header):
    """One `constexpr …[] = { … };` table's body, or None when the table is not there."""
    at = text.find(header)
    if at < 0:
        return None
    end = text.find("\n    };", at)
    return text[at:end if end > 0 else len(text)]


def _cpp_table(text, header, entry_re):
    """One `constexpr …[] = { … };` table of the engine text (`BotRotationMgr.cpp` and siblings) -> the names it declares."""
    body = _cpp_table_body(text, header)
    if body is None:
        return None
    return frozenset(match.group(1) for match in entry_re.finditer(body))


def _engine_arity(text):
    """`GATES[]` -> {gate: minimum arguments its body reads}, from the optional fourth column."""
    body = _cpp_table_body(text, "GATES[] =")
    if body is None:
        return None
    return {match.group(1): int(match.group(2) or 0) for match in _GATE_ENTRY_RE.finditer(body)}


def load_engine_arity(path=None):
    """The engine's declared gate arities -> {gate: min args}, `{}` when the tree or column is
    absent (the parser then checks no arity rather than guessing at one)."""
    resolved = _resolve_engine_table(path)
    if not os.path.isfile(resolved):
        return {}
    declared = _engine_arity(_read_engine_text(resolved))
    return {name: count for name, count in (declared or {}).items() if count}


ENGINE_ARITY = load_engine_arity()


def engine_arity_summary(path=None):
    """(gates in `GATES[]`, gates declaring an arity), or None when there is no tree to read."""
    resolved = _resolve_engine_table(path)
    if not os.path.isfile(resolved):
        return None
    declared = _engine_arity(_read_engine_text(resolved)) or {}
    return (len(declared), sum(1 for count in declared.values() if count))


def engine_table_disagreements(path=None):
    """The declared vocabulary vs the engine's own tables -> [(table, side, names), ...].

    The C++ tables are the authority, so this is the drift alarm for the declarations above: an
    empty list means they agree. `path=None` resolves `_ENGINE_TABLE` against the repo root; a
    checkout that carries the tools without the tree returns None (nothing to compare).
    """
    resolved = _resolve_engine_table(path)
    if not os.path.isfile(resolved):
        return None
    text = _read_engine_text(resolved)

    out = []
    for label, header, entry_re, declared in _ENGINE_TABLES:
        engine = _cpp_table(text, header, entry_re)
        if engine is None:
            out.append((label, "table not found", [header]))
            continue
        if engine - declared:
            out.append((label, "engine only", sorted(engine - declared)))
        if declared - engine:
            out.append((label, "declared only", sorted(declared - engine)))
    return out


_TOKEN_RE = re.compile(r"""
    \s*(?:
      (?P<arrow>->)
    | (?P<ternary>[?:])
    | (?P<op><=|>=|==|!=|<|>|\+|-|\*|/)
    | (?P<punct>[(),])
    | (?P<num>\d+)
    | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
    )""", re.X)


def tokenize(text):
    out, i = [], 0
    while i < len(text):
        m = _TOKEN_RE.match(text, i)
        if not m:
            raise SyntaxError(f"no token at offset {i}: {text[i:i + 24]!r}")
        i = m.end()
        out.append((m.lastgroup, m.group(m.lastgroup)))
    return out


class _Parser:
    """Recursive descent over the productions above. Raises SyntaxError; never recovers."""

    def __init__(self, tokens, targeting=False):
        self.toks, self.i = tokens, 0
        self.targeting = targeting

    # -- token helpers ------------------------------------------------------------------------
    def text(self):
        return self.toks[self.i][1] if self.i < len(self.toks) else None

    def kind(self):
        return self.toks[self.i][0] if self.i < len(self.toks) else None

    def take(self, text=None):
        if self.i >= len(self.toks):
            raise SyntaxError("unexpected end of rule")
        tok = self.toks[self.i]
        if text is not None and tok[1] != text:
            raise SyntaxError(f"expected {text!r}, got {tok[1]!r}")
        self.i += 1
        return tok

    def at_end(self):
        return self.i >= len(self.toks)

    # -- grammar ------------------------------------------------------------------------------
    def rule(self):
        self.take("when")
        self.expr()
        self.take("->")
        self.action()
        if not self.at_end():
            if self.text() == "pool" and self.targeting:
                raise SyntaxError("'pool' is only valid on cast, not in a target block")
            raise SyntaxError(f"trailing {self.text()!r} after the action")

    def expr(self):
        self.disjunction()
        if self.text() == "?":
            self.take("?"); self.expr(); self.take(":"); self.expr()

    def disjunction(self):
        self.conjunction()
        while self.text() == "or":
            self.take(); self.conjunction()

    def conjunction(self):
        self.negation()
        while self.text() == "and":
            self.take(); self.negation()

    def negation(self):
        while self.text() == "not":
            self.take()
        self.comparison()

    def comparison(self):
        self.sum()
        while self.text() in ("<=", ">=", "<", ">", "==", "!="):
            self.take(); self.sum()

    def sum(self):
        self.product()
        while self.text() in ("+", "-"):
            self.take(); self.product()

    def product(self):
        self.atom()
        while self.text() in ("*", "/"):
            self.take(); self.atom()

    def quantifier(self, name):
        """`<name>(<set>, <expr>)` - the aggregate production (`any` / `count` / `first`). The set
        is a bare name from the engine's `SETS[]`; the rest is an expression over the element's
        fields. `first` is the only one whose *value* is an element, so `target()` reuses this."""
        self.take("(")
        if self.kind() != "name":
            raise SyntaxError(f"{name}() needs a set name, got {self.text()!r}")
        set_name = self.take()[1]
        if set_name not in ENGINE_SETS:
            raise SyntaxError(f"unknown set {set_name!r} in {name}() "
                              f"(expected one of {sorted(ENGINE_SETS)})")
        self.take(",")
        self.expr()
        self.take(")")

    def atom(self):
        if self.at_end():
            raise SyntaxError("unexpected end of rule in an expression")
        if self.text() == "(":
            self.take("("); self.expr(); self.take(")"); return
        if self.kind() == "num":
            self.take(); return
        if self.kind() != "name":
            raise SyntaxError(f"unexpected {self.text()!r} in an expression")
        name = self.take()[1]
        if (name in QUANTIFIERS or name in RANKINGS) and self.text() == "(":
            # any(<set>, <expr>) / count(<set>, <expr>) / first(<set>, <expr>), and item 810's
            # nearest / lowest_hp / edge(<set>, <expr>).
            self.quantifier(name)
            return
        if name == "carries" and self.text() == "(":
            # Item 668: `carries(<category>)` takes a `use_item` category name, not an expression.
            self.take("(")
            if self.kind() != "name" or self.text() not in ITEM_CATEGORIES:
                raise SyntaxError(f"carries needs a category (one of {sorted(ITEM_CATEGORIES)}), "
                                  f"got {self.text()!r}")
            self.take()
            self.take(")")
            return
        if self.text() == "(":
            if name not in ENGINE_GATES:
                raise SyntaxError(f"unknown gate {name!r} (the engine's gate vocabulary is "
                                  f"{_ENGINE_TABLE}'s GATES[]; a new gate is engine surface)")
            self.take("(")
            args = 0
            if self.text() != ")":
                self.expr()
                args = 1
                while self.text() == ",":
                    self.take(); self.expr()
                    args += 1
            self.take(")")
            minimum = ENGINE_ARITY.get(name, 0)
            if args < minimum:
                raise SyntaxError(f"gate {name!r} takes at least {minimum} argument(s), got {args} "
                                  f"(the engine's body reads {minimum}; the loader refuses a rotation "
                                  f"whose gate reads fewer)")
            return
        if name not in ENGINE_GATES and name not in ENGINE_SYMBOLS \
                and name not in ENGINE_DERIVED_SPELLS:
            raise SyntaxError(f"unknown name {name!r} in an expression (not a gate, a symbol, a "
                              f"derived spell or a quantifier element field)")

    def action(self):
        verb = self.take()[1]
        if self.targeting:
            if verb not in TARGETING_ACTIONS:
                raise SyntaxError(f"a target block only engages, rests or holds, got {verb!r} "
                                  f"(expected one of {sorted(TARGETING_ACTIONS)})")
            if verb == "engage":
                self.target()
            elif verb == "rest":
                # `rest ready`: hold until `ready_for_combat` is true (item 669).
                if self.kind() == "name" and self.text() == "ready":
                    self.take()
                    return
                # `rest [mana] <pct>`: the resource the hold waits on (health when omitted).
                if self.kind() == "name" and self.text() == "mana":
                    self.take()
                if self.kind() != "num" or not 1 <= int(self.text()) <= 100:
                    raise SyntaxError(f"'rest' needs a percentage 1..100, got {self.text()!r}")
                self.take()
            return
        if verb in ("engage", "rest"):
            raise SyntaxError(f"{verb!r} is a target-block verb, not a rotation action")
        if verb not in ACTIONS:
            raise SyntaxError(f"unknown action {verb!r} (expected one of {sorted(ACTIONS)})")
        if verb in ("noop", "cancel_cast", "cancel_channel", "use_trinket"):
            # No-argument verbs: `noop` fires nothing (an explicit idle rule), `cancel_cast`
            # interrupts the bot's in-flight cast and `cancel_channel` (item 669) ends its current
            # channel and stands it up from a food or drink aura, `use_trinket` uses the first ready
            # on-use effect of the bot's equipped trinkets - none takes an id or a target.
            return
        if verb == "use_item":
            # Item 666: one category name, no target - the item is always used on the bot itself.
            if self.kind() != "name" or self.text() not in ITEM_CATEGORIES:
                raise SyntaxError(f"use_item needs a category (one of {sorted(ITEM_CATEGORIES)}), "
                                  f"got {self.text()!r}")
            self.take()
            return
        if verb == "start_attack":
            self.target()
            while self.text() == "else":
                self.take(); self.target()
            return
        # The spell id is a number, or one of the engine's derived spells (`taunt`): the name is
        # kept as-is and the engine resolves it against the bot at evaluation time.
        if self.kind() != "num" and not (self.kind() == "name"
                                         and self.text() in ENGINE_DERIVED_SPELLS):
            raise SyntaxError(f"{verb} needs a spell id (a number, or a derived spell such as "
                              f"'taunt'), got {self.text()!r}")
        literal = self.kind() == "num"
        self.take()
        if verb == "cast_at":
            self.take("at"); self.target()
        elif not self.at_end() and self.text() not in ("empower", "pool"):
            self.target()
        self.empower(verb, literal)
        self.pool(verb)

    def pool(self, verb):
        # Item 1294: the optional last tail `pool` - when the core refuses the cast only for lack
        # of power, the rotation ends its tick on this rule instead of trying a cheaper spell.
        if self.at_end() or self.text() != "pool":
            return
        if verb != "cast":
            raise SyntaxError(f"'pool' is only valid on cast, not {verb}")
        self.take()

    def empower(self, verb, literal):
        # Item 516: the optional trailing `empower N` - the rank an empower spell is released at.
        # The spell-side checks (is an empower spell, N within its stage count) need DB2, so the
        # engine's `ParseEmpower` makes them at load; the syntax is checked here.
        if self.at_end() or self.text() != "empower":
            return
        if verb == "pet_cast":
            raise SyntaxError("'empower' is only valid on cast and cast_at")
        if not literal:
            raise SyntaxError("'empower' needs a literal spell id")
        self.take()
        if self.kind() != "num":
            raise SyntaxError(f"'empower' needs a rank number, got {self.text()!r}")
        if int(self.take()[1]) < 1:
            raise SyntaxError("'empower' rank must be >= 1")

    def target(self):
        if self.kind() != "name":
            raise SyntaxError(f"expected a target, got {self.text()!r}")
        name = self.take()[1]
        if (name == "first" or name in RANKINGS) and self.text() == "(":
            # `first(<set>, <expr>)` *is* an element (a unit), so the aggregate is also a target -
            # `cast 20473 first(party_members, not has_aura(53563))` (DoBeaconOfFaith).
            self.quantifier(name)
            return
        if name not in TARGETS and name not in POINTER_GATES:
            raise SyntaxError(f"unknown target {name!r} (expected one of "
                              f"{sorted(TARGETS | POINTER_GATES)})")
        if name in POINTER_GATES and self.text() == "(":
            # Item 344: a pointer gate in target position carries the same arguments as in
            # expression position (`cast 96231 kick_target(in_battleground or in_arena, 5)`,
            # `cast 527 dispel_candidate(1)`, `cast 8921 enemy_without_my_aura(8921, 40)`): the
            # engine's `ParseTarget` parses the call with `ParseExpr`, so one gate body answers both
            # positions and the cast lands on the member the predicate picked. The engine's declared
            # arity applies here exactly as it does in an expression.
            self.take("(")
            args = 0
            if self.text() != ")":
                self.expr()
                args = 1
                while self.text() == ",":
                    self.take(); self.expr()
                    args += 1
            self.take(")")
            minimum = ENGINE_ARITY.get(name, 0)
            if args < minimum:
                raise SyntaxError(f"gate {name!r} takes at least {minimum} argument(s), got {args} "
                                  f"(the engine's body reads {minimum}; the loader refuses a rotation "
                                  f"whose gate reads fewer)")


def parse_rule(text, targeting=False):
    """Parse one rule; raise SyntaxError with a message naming what did not match. \a targeting
    parses a target block's rule (item 810: `engage` / `rest` / `noop`)."""
    _Parser(tokenize(text), targeting).rule()


# ------------------------------------------------------------------------------------------------
# The committed document: `bot_rotations_dsl/<strategy>/<spec>_<slug>.dsl` is **the source of a
# `bot_rotation_strategies` row** - the rotation (the rules) plus the row's own columns (the header
# directives), so a tuning edit is a file edit and the SQL is generated from it. An absent policy
# directive means the column's NULL (inherit `Bot.Assist.*`) or its default, never a guess.
# ------------------------------------------------------------------------------------------------
DIRECTIVES = {
    "strategy": "text",             # the row's `name`; must match the directory it lives in
    "spec": "int",                  # the row's `spec_id`; 0 is the strategy's "any" row
    "comment": "text",              # the row's `comment`
    "threat_ceiling": "float",      # `threat_ceiling` (NULL = inherit Bot.Assist.ThreatCeiling)
    "threat_ceiling_aoe": "float",  # `threat_ceiling_aoe` (NULL = inherit)
    "hold_tank_swing": "flag",      # 0/1
    "wait_for_attack_ms": "int",    # NULL = inherit Bot.Assist.WaitForAttack
    "out_of_melee_rotation": "flag",  # 0/1
    "posture": "posture",           # melee | ranged (NULL = the engine's class/spec posture)
    # `posture_from <spell id>`: the row's `posture` applies once the bot knows this spell; before
    # that the bot takes the engine's role/class posture, as if the row had none (NULL = always).
    "posture_from": "int",
    # Item 810: `target <situation> <block>` maps one of the target layer's situations to a block
    # of `bot_rotations_dsl/_targeting/` - a `bot_target_strategies` row, not a column; repeatable,
    # once per situation.
    "target": "mapping",
    # Item 669: `ready <condition>` is the spec's ready_for_combat condition (rule-condition
    # grammar), the row's `ready` column; a file without one takes `_shared/ready.dsl`'s.
    "ready": "condition",
}
# The target layer's situations (`BotTargetMgr.cpp`'s `SITUATION_NAMES`).
SITUATIONS = ("travelling", "objective_area", "grinding", "grab_and_go", "approach")
# The `posture` directive's values (`BotAI::ResolveCombatPosture` reads the row's column after the
# party tank/healer role checks).
POSTURES = ("melee", "ranged")
REQUIRED_DIRECTIVES = ("strategy", "spec")
POLICY_DIRECTIVES = ("threat_ceiling", "threat_ceiling_aoe", "hold_tank_swing",
                     "wait_for_attack_ms", "out_of_melee_rotation", "posture", "posture_from")


def split_document(text):
    """A file -> (directives, [(lineno, rule)], [(lineno, line, error)]).

    The directives are the leading block; a directive line after the first rule is an error (a
    header that drifts into the rotation is a tuning mistake, not a feature). Syntax only - the
    required-directive check belongs to `parse_document`, so a bare rotation (the importer's output
    before it is committed) still parses.
    """
    directives, rules, errors = {}, [], []
    header = True
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        name = line.split(None, 1)[0]
        if name in DIRECTIVES:
            if not header:
                errors.append((lineno, line, f"directive {name!r} after the first rule"))
                continue
            value = line.split(None, 1)[1].strip() if len(line.split(None, 1)) > 1 else ""
            kind = DIRECTIVES[name]
            if kind == "mapping":
                parts = value.split()
                mapping = directives.setdefault(name, {})
                if len(parts) != 2:
                    errors.append((lineno, line, f"{name} needs '<situation> <block>', got {value!r}"))
                elif parts[0] not in SITUATIONS:
                    errors.append((lineno, line, f"unknown situation {parts[0]!r} (expected one of "
                                                 f"{list(SITUATIONS)})"))
                elif not re.fullmatch(r"[a-z0-9_]{1,64}", parts[1]):
                    errors.append((lineno, line, f"block name {parts[1]!r} is not [a-z0-9_]{{1,64}}"))
                elif parts[0] in mapping:
                    errors.append((lineno, line, f"situation {parts[0]!r} is mapped twice"))
                else:
                    mapping[parts[0]] = (lineno, parts[1])
                continue
            if name in directives:
                errors.append((lineno, line, f"duplicate directive {name!r}"))
            elif kind == "condition":
                error = condition_error(value)
                if error:
                    errors.append((lineno, line, f"{name} {error}"))
                else:
                    directives[name] = value
            elif kind == "text" and name == "comment":
                directives[name] = value
            elif kind == "text":
                if not value:
                    errors.append((lineno, line, f"{name} needs a value"))
                else:
                    directives[name] = value
            elif kind == "float":
                try:
                    directives[name] = float(value)
                except ValueError:
                    errors.append((lineno, line, f"{name} must be a number, got {value!r}"))
            elif kind == "posture":
                if value not in POSTURES:
                    errors.append((lineno, line, f"{name} must be one of {', '.join(POSTURES)}, got {value!r}"))
                else:
                    directives[name] = value
            elif kind == "flag":
                if value not in ("0", "1"):
                    errors.append((lineno, line, f"{name} must be 0 or 1, got {value!r}"))
                else:
                    directives[name] = int(value)
            else:
                if not re.fullmatch(r"-?\d+", value):
                    errors.append((lineno, line, f"{name} must be an integer, got {value!r}"))
                else:
                    directives[name] = int(value)
            continue
        header = False
        rules.append((lineno, line))
    return directives, rules, errors


def condition_error(value):
    """The refusal for a `ready <condition>` value, or None when it is a valid condition.

    The condition is the rule grammar's expression (everything between `when` and `->`); it must
    not name `ready_for_combat`, the gate this condition defines.
    """
    if not value:
        return "needs a condition"
    try:
        parser = _Parser(tokenize(value))
        parser.expr()
        if not parser.at_end():
            raise SyntaxError(f"trailing {parser.text()!r} after the condition")
    except SyntaxError as exc:
        return f"is not a condition: {exc}"
    if any(kind == "name" and text == "ready_for_combat" for kind, text in tokenize(value)):
        return "must not reference ready_for_combat (it is this condition's own result)"
    return None


def parse(text, targeting=False):
    """Every non-comment, non-directive line of a document -> [(line number, line, error), ...].
    \a targeting parses a target block (item 810)."""
    _directives, rules, errors = split_document(text)
    bad = list(errors)
    for lineno, line in rules:
        try:
            parse_rule(line, targeting)
        except SyntaxError as exc:
            bad.append((lineno, line, str(exc)))
    return sorted(bad)


def parse_document(text):
    """A committed `.dsl` file -> (directives, [(line number, line, error), ...]).

    Checks the header is complete (`strategy`, `spec`) before the rules, and every rule.
    """
    directives, rules, errors = split_document(text)
    for name in REQUIRED_DIRECTIVES:
        if name not in directives:
            errors.append((0, "", f"missing required directive {name!r}"))
    for lineno, line in rules:
        try:
            parse_rule(line)
        except SyntaxError as exc:
            errors.append((lineno, line, str(exc)))
    return directives, sorted(errors)



if __name__ == "__main__":
    import sys

    if "--check-engine" in sys.argv[1:]:
        # The drift alarm for the vocabulary declared above: the engine's own `GATES[]`,
        # `SYMBOLS[]` and `SETS[]` are the authority, and a name either side has and the other
        # does not is reported here rather than surfacing as a rotation the loader refuses. An
        # optional path lets a slice check its *worktree's* copy (the default is the live tree).
        rest = [arg for arg in sys.argv[1:] if arg != "--check-engine"]
        if rest and not os.path.isfile(rest[0]):
            print(f"check-engine: {rest[0]} is not a file")
            sys.exit(1)
        resolved = _resolve_engine_table(rest[0] if rest else None)
        summary = engine_arity_summary(rest[0] if rest else None)
        if summary:
            print(f"check-engine: arity declared on {summary[1]} of {summary[0]} gate(s)"
                  + ("" if summary[1] else " - a short-arg call is NOT checked yet"))
        disagreements = engine_table_disagreements(rest[0] if rest else None)
        if disagreements is None:
            print(f"check-engine: {resolved} is not in this checkout - nothing to compare")
            sys.exit(0)
        for label, side, names in disagreements:
            print(f"check-engine: {label} {side}: {', '.join(names)}")
        print(f"check-engine: {resolved} - "
              + ("the declared vocabulary agrees" if not disagreements
                 else f"{len(disagreements)} disagreement(s)"))
        sys.exit(1 if disagreements else 0)

    exit_code = 0
    for path in sys.argv[1:]:
        with open(path) as fh:
            text = fh.read()
        # A committed document carries its row's header directives; a bare rotation (an importer's
        # draft, before it is written into `bot_rotations_dsl/`) does not, and is checked as rules.
        directives, _rules, _header_errors = split_document(text)
        if directives:
            directives, problems = parse_document(text)
        else:
            problems = parse(text)
        for lineno, line, error in problems:
            where = f"{path}:{lineno}" if lineno else path
            print(f"{where}: {error}\n    {line}" if line else f"{where}: {error}")
        print(f"{path}: {len(problems)} conformance error(s)"
              + (f", strategy={directives.get('strategy')} spec={directives.get('spec')}"
                 if directives else ""))
        exit_code |= 1 if problems else 0
    sys.exit(exit_code)
