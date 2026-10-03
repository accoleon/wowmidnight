#!/usr/bin/env python3
"""Compile the `native` rotation into `bot_rotation_strategies.ladder` DSL text.

The port's runtime representation is one `characters.bot_rotation_strategies` row per
(strategy, spec) whose `ladder` column carries the DSL `tools/rotation-dsl/` defines
(item 264, the row's DDL in its README).  `native` (Blizzard's Single Button Assistant,
`bot_rotation` + the hand-authored `bot_rotation_condition` layer) has to arrive in the same
representation or the engine keeps two loaders, so this tool emits it.

Where the rows are (the authority, main agent 2026-09-30)

  * the **step sequence and `min_level`** come from the LIVE `characters.bot_rotation` rows
    (`strategy = 'native'`).  The DB2 compiler (`compile_rotations.py`) is the base, but the
    branch migrations re-author individual ladders after the last import
    (`trinitycore/sql/updates/characters/master/2026_09_29_95_..._holy_paladin_ladder.sql`
    replaced spec 65's, `..._2026_09_29_96_..._icicles_ladder.sql` shifted spec 64's), and the
    contract is "play exactly what the rows play today" - so the live rows win and the
    compiler's own output is a *cross-check* this tool prints (`--check`'s drift section),
    never silently mixed in;
  * the **gates** come from the LIVE `bot_rotation_condition` rows (`enabled = 1`), and where a
    step has no row there, from the engine's own derived defaults
    (`BotRotationMgr.cpp`'s `DefaultGatesPass`).

Both come from the running stack by default (`docker exec wowmidnight-db mysql ...`); a caller
who needs the generation reproducible without the stack dumps them once with `--dump-live FILE`
and feeds them back with `--live-rows FILE`.

Usage

    emit_native_dsl.py [--out FILE] [--check] [--dbc DIR]
    emit_native_dsl.py --dump-live build/rotation/native_rows.tsv
    emit_native_dsl.py --live-rows build/rotation/native_rows.tsv --check

Default `--out` is `build/rotation/native_dsl.sql` (the generated SQL is client-derived local
data and is never committed, like `rotations.sql`).  `--check` emits the file, reads the ladders
*back out of the SQL text*, and verifies every one of them against the live rows: one rule per
step, the spell sequence, `min_level`, the target and every gate; it also runs the text through
`dslcheck.py` (the executable grammar) and prints the compiler's drift.  Exit code 1 on any
mismatch, 0 when every ladder is either green or a reported refusal.

A spec that cannot be fully expressed is **refused with its rule and its reason** - listed in
the report (`--report`, default `build/rotation/native-report.md`) and marked in the ladder
itself with a `# REFUSED` comment - never emitted with a guess.  The refusal classes are named
in the report; the live data has none today.
"""

import argparse
import datetime
import os
import re
import subprocess
import sys

_REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(_REPO, "tools", "rotation-dsl"))

import dsl_vocab  # noqa: E402  (the declared gate vocabulary)
import dslcheck  # noqa: E402  (the executable grammar)

sys.path.insert(0, os.path.join(_REPO, "tools", "rotation-compiler"))
import compile_rotations as cr  # noqa: E402  (the DB2 base; import has no side effect)

STRATEGY = "native"
DB_CONTAINER = "wowmidnight-db"

# The strategy's "any" row: `bot_rotation_strategies` resolution walks exact `(name, spec)` ->
# `(name, 0)` -> refuse (item 264's answer 2), so this row is what the strategy's policy *is* for
# every spec it does not name. It carries no rules on purpose.
ANY_SPEC = 0

# The fixed radius the walker counts hostiles in around the step's target
# (`BotRotationMgr.cpp`: `constexpr float AOE_COUNT_RANGE = 10.0f`, used by `min_targets`,
# `max_targets` and the `pile_targets` clause).
AOE_COUNT_RANGE = 10

# `bot_rotation_condition` columns, in the order the engine's SELECT reads them
# (`CHAR_SEL_BOT_ROTATION_CONDITIONS`).
COND_COLUMNS = (
    "spec_id", "spell_id", "target_type", "min_targets", "max_targets",
    "self_aura", "self_aura_stacks", "self_aura_remaining_max_ms", "self_aura_missing",
    "target_aura", "target_aura_stacks", "target_aura_remaining_max_ms", "target_aura_missing",
    "target_hp_max", "target_hp_min", "self_hp_max", "self_hp_min",
    "min_power", "max_power", "target_casting",
    "min_range", "pile_targets", "self_hp_max_pile", "in_combat",
)
_FLOAT_COLUMNS = frozenset(("min_range",))

ROTATION_SQL = ("SELECT spec_id, step_index, spell_id, min_level FROM `bot_rotation` "
                "WHERE strategy = 'native' ORDER BY spec_id, step_index")
CONDITION_SQL = ("SELECT " + ", ".join("`%s`" % c for c in COND_COLUMNS) +
                 " FROM `bot_rotation_condition` WHERE strategy = 'native' AND enabled = 1 "
                 "ORDER BY spec_id, spell_id")
STRATEGY_SQL = ("SELECT name, comment, threat_ceiling, threat_ceiling_aoe, hold_tank_swing, "
                "wait_for_attack_ms, peel_taunt, out_of_melee_ladder FROM `bot_strategy` "
                "WHERE name = 'native'")

# `bot_rotation_condition`.`target_type` (BotRotationTarget) -> the DSL action's target token.
TARGET_TYPE_TOKENS = {
    0: "self",          # None:          the cast target is the bot (target-side gates read the victim)
    1: "victim",        # Enemy:         the bot's victim
    2: "self",          # Self:          the bot
    3: "party_member",  # PartyMember:   tank-first, else lowest health, skipping an aura/heal in flight
    4: "untaunted",     # PeelEnemy:     an enemy on a party member this bot holds nothing on
    5: "lowest_ally",   # LowAlly:       the member about to die
}
TARGET_TYPE_NAMES = {
    0: "None", 1: "Enemy", 2: "Self", 3: "PartyMember", 4: "PeelEnemy", 5: "LowAlly",
}

# `bot_rotation_condition`.`in_combat` is the BotRotationCombat enum, not a flag.
COMBAT_NAMES = {0: "Any", 1: "InCombat", 2: "OutOfCombat"}

# ---------------------------------------------------------------------------------------------
# The engine surface native needs that `dsl_vocab.GATES` did not carry.  One gate per predicate,
# named from the native column (or from the engine's own derived-default decision) it
# serializes.  `verify_gates()` below refuses to emit anything not declared here and in
# `dsl_vocab.GATES`.
# ---------------------------------------------------------------------------------------------
NEW_GATES = {
    # `bot_rotation`.`min_level`: the walker's `bot->GetLevel() < step.MinLevel` skip.
    "self_level": ("int", 0, "`bot_rotation`.`min_level`"),
    # `bot_rotation_condition` columns.
    "self_aura_remaining": ("int", 1, "`self_aura_remaining_max_ms` (ms left on the bot's aura)"),
    "self_power": ("int", 0, "`min_power` / `max_power` (`bot->GetPower(bot->GetPowerType())`)"),
    "target_hp_pct": ("int", 0, "`target_hp_max` / `target_hp_min`"),
    "target_aura": ("bool", 1, "`target_aura` (`target_aura_missing` is `not target_aura(id)`)"),
    "target_aura_stacks": ("int", 1, "`target_aura_stacks`"),
    "target_aura_remaining": ("int", 1, "`target_aura_remaining_max_ms`"),
    "target_enemies_within": ("int", 1,
                              "`min_targets` / `max_targets` / `pile_targets` (hostiles within "
                              "N yards of the step's target)"),
    "target_distance": ("int", 0, "`min_range` (yards to the step's target)"),
    # The derived defaults of a step with no `bot_rotation_condition` row
    # (`BotRotationMgr.cpp`'s `DefaultGatesPass` / `DefaultGateResult`).  Each folds the
    # spell-data half of its clause (is the spell positive? is it a heal? is it a
    # periodic-damage spell? does it apply a weapon enchant? is it a rogue poison?) into the
    # gate so that one AND-set expresses *both* the positive and the negative branch the
    # engine takes.
    "own_aura_up": ("bool", 1, "derived default (no row): `DefaultGateResult::OwnAuraUp`"),
    "weapon_imbued": ("bool", 1, "derived default (no row): `DefaultGateResult::WeaponImbued`"),
    "poison_class_up": ("bool", 1, "derived default (no row): `DefaultGateResult::PoisonAlreadyUp`"),
    "heal_not_needed": ("bool", 1, "derived default (no row): `DefaultGateResult::HealNotNeeded`"),
    "dot_still_running": ("bool", 1, "derived default (no row): `DefaultGateResult::DotStillRunning`"),
}

# The default-path clause set, in the engine's order: `DefaultGatesPass` checks the aura, the
# weapon enchant, the poison and the heal floor for a positive spell, and the DoT refresh window
# for a negative one.  Emitting all five for every row-less step is exact because each gate is
# false for a spell the engine's clause does not apply to (see NEW_GATES).
DEFAULT_GATES = ("own_aura_up", "weapon_imbued", "poison_class_up", "heal_not_needed", "dot_still_running")


# ---------------------------------------------------------------------------------------------
# the row source
# ---------------------------------------------------------------------------------------------

def read_db(sql, container):
    """The `mysql -N` TSV output of \a sql, as a list of field lists."""
    result = subprocess.run(
        ["docker", "exec", container, "mysql", "-uroot", "-ptrinitycore", "-N", "characters", "-e", sql],
        capture_output=True, text=True)
    if result.returncode:
        raise SystemExit("error: reading the live rows failed: %s" % (result.stderr.strip() or "exit %d" % result.returncode))
    rows = []
    for line in result.stdout.splitlines():
        if not line.strip():
            continue
        rows.append(line.split("\t"))
    return rows


def _cast(value, column):
    if value == "NULL":
        return None
    return float(value) if column in _FLOAT_COLUMNS else int(value)


def load_rows(container):
    """(steps, conditions, strategy) straight from the running stack."""
    steps = {}
    for spec, index, spell, level in read_db(ROTATION_SQL, container):
        steps.setdefault(int(spec), []).append((int(index), int(spell), int(level)))
    for spec in steps:
        steps[spec].sort()

    conditions = {}
    for fields in read_db(CONDITION_SQL, container):
        row = {column: _cast(value, column) for column, value in zip(COND_COLUMNS, fields)}
        conditions.setdefault(int(row.pop("spec_id")), {})[int(row.pop("spell_id"))] = row

    strategy_rows = read_db(STRATEGY_SQL, container)
    if not strategy_rows:
        raise SystemExit("error: `bot_strategy` carries no '%s' row" % STRATEGY)
    if len(strategy_rows) > 1:
        raise SystemExit("error: `bot_strategy` carries %d '%s' rows" % (len(strategy_rows), STRATEGY))
    name, comment, ceiling, ceiling_aoe, hold, wait, peel, oom = strategy_rows[0]
    strategy = {
        "name": name, "comment": comment,
        "threat_ceiling": None if ceiling == "NULL" else float(ceiling),
        "threat_ceiling_aoe": None if ceiling_aoe == "NULL" else float(ceiling_aoe),
        "hold_tank_swing": int(hold), "wait_for_attack_ms": None if wait == "NULL" else int(wait),
        "peel_taunt": int(peel), "out_of_melee_ladder": int(oom),
    }
    return steps, conditions, strategy


def dump_rows(steps, conditions, strategy, path):
    """Write the row source as a TSV a later run can consume with `--live-rows`."""
    lines = ["# native-dsl row source v1 - regenerate with emit_native_dsl.py --dump-live",
             "# rotation\t" + "\t".join(("spec_id", "step_index", "spell_id", "min_level")),
             "# condition\t" + "\t".join(COND_COLUMNS),
             "# strategy\t" + "\t".join(("name", "comment", "threat_ceiling", "threat_ceiling_aoe",
                                          "hold_tank_swing", "wait_for_attack_ms", "peel_taunt",
                                          "out_of_melee_ladder"))]
    for spec in sorted(steps):
        for index, spell, level in steps[spec]:
            lines.append("rotation\t%d\t%d\t%d\t%d" % (spec, index, spell, level))
    for spec in sorted(conditions):
        for spell in sorted(conditions[spec]):
            row = conditions[spec][spell]
            values = [spec, spell] + [row[column] for column in COND_COLUMNS[2:]]
            lines.append("condition\t" + "\t".join("NULL" if v is None else
                                                   ("%g" % v if isinstance(v, float) else str(v))
                                                   for v in values))
    keys = ("name", "comment", "threat_ceiling", "threat_ceiling_aoe", "hold_tank_swing",
            "wait_for_attack_ms", "peel_taunt", "out_of_melee_ladder")
    lines.append("strategy\t" + "\t".join("NULL" if strategy[key] is None else
                                          ("%g" % strategy[key] if isinstance(strategy[key], float)
                                           else str(strategy[key]))
                                          for key in keys))
    _write(path, "\n".join(lines) + "\n")


def read_row_source(path):
    """Read back a `--dump-live` file."""
    steps, conditions = {}, {}
    strategy = None
    for lineno, line in enumerate(_read(path).splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split("\t")
        kind = fields[0]
        if kind == "rotation":
            spec, index, spell, level = (int(v) for v in fields[1:5])
            steps.setdefault(spec, []).append((index, spell, level))
        elif kind == "condition":
            row = {column: _cast(value, column) for column, value in zip(COND_COLUMNS, fields[1:])}
            conditions.setdefault(int(row.pop("spec_id")), {})[int(row.pop("spell_id"))] = row
        elif kind == "strategy":
            name, comment, ceiling, ceiling_aoe, hold, wait, peel, oom = fields[1:9]
            strategy = {
                "name": name, "comment": comment,
                "threat_ceiling": None if ceiling == "NULL" else float(ceiling),
                "threat_ceiling_aoe": None if ceiling_aoe == "NULL" else float(ceiling_aoe),
                "hold_tank_swing": int(hold),
                "wait_for_attack_ms": None if wait == "NULL" else int(wait),
                "peel_taunt": int(peel), "out_of_melee_ladder": int(oom),
            }
        else:
            raise SystemExit("error: %s:%d: unknown row kind %r" % (path, lineno, kind))
    for spec in steps:
        steps[spec].sort()
    if strategy is None:
        raise SystemExit("error: %s carries no `strategy` line" % path)
    return steps, conditions, strategy


def _read(path):
    with open(path) as handle:
        return handle.read()


def _write(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w") as handle:
        handle.write(text)


# ---------------------------------------------------------------------------------------------
# names (comments only; the ladder's rules never depend on them)
# ---------------------------------------------------------------------------------------------

def load_names(dbc_dir):
    """(spell_names, spec_names, class_names); empty on a machine without the client DB2."""
    if not dbc_dir or not os.path.isdir(dbc_dir):
        return {}, {}, {}
    try:
        sys.path.insert(0, os.path.join(_REPO, "dev-tools", "wowdb2"))
        from wowdb2 import open_table  # noqa: E402
    except ImportError:
        return {}, {}, {}

    spells = {}
    table = open_table("SpellName", directory=dbc_dir)
    for spell_id in set(table.by_id):
        record = table.by_id[spell_id]
        name = record.get("Name")
        if name:
            spells[spell_id] = name

    specs = {}
    for record in open_table("ChrSpecialization", directory=dbc_dir).records:
        name = record.get("Name")
        if name:
            specs[record.id] = name

    classes = {}
    for record in open_table("ChrClasses", directory=dbc_dir).records:
        name = record.get("Name")
        if name:
            classes[record.id] = name
    return spells, specs, classes


# ---------------------------------------------------------------------------------------------
# emission: one rule per step
# ---------------------------------------------------------------------------------------------

def verify_gates():
    """Every gate this tool emits must be declared, in `dsl_vocab.GATES`, with the same arity."""
    problems = []
    for name, (kind, arity, _why) in NEW_GATES.items():
        declared = dsl_vocab.GATES.get(name)
        if declared is None:
            problems.append("%s: not in dsl_vocab.GATES" % name)
        elif declared != (kind, arity):
            problems.append("%s: dsl_vocab.GATES declares %r, this tool emits %r" % (name, declared, (kind, arity)))
    for name in ("knows", "ready", "has_aura", "aura_stacks", "in_combat", "self_hp_pct",
                 "victim", "interruptible_caster"):
        if name not in dsl_vocab.GATES:
            problems.append("%s: reused from the family but absent from dsl_vocab.GATES" % name)
    for token in sorted(set(TARGET_TYPE_TOKENS.values())):
        if token not in dslcheck.TARGETS:
            problems.append("target token %r: not in dslcheck.TARGETS" % token)
    return problems


def emit_step(spell, min_level, cond):
    """One `bot_rotation` step -> its rule text.

    Returns (clauses, action, refusal, notes): \a refusal is a reason string when the step
    cannot be expressed (then \a clauses/\a action are None), \a notes records a column the
    engine itself never reads for this row (an inert column is dropped faithfully, and said).
    """
    clauses = ["knows(%d)" % spell, "self_level >= %d" % min_level, "ready(%d)" % spell]
    notes = []

    if cond is None:
        # No row: the engine's derived default, in `DefaultGatesPass`'s own order.  The action
        # carries no target: the engine derives it from the spell itself (positive -> the bot,
        # else the victim), and the folded default gates are what says so.
        clauses.append("in_combat")
        clauses += ["not %s(%d)" % (gate, spell) for gate in DEFAULT_GATES]
        return clauses, "cast %d" % spell, None, notes

    target_type = cond["target_type"]
    token = TARGET_TYPE_TOKENS.get(target_type)
    if token is None:
        return None, None, ("target_type = %d is not a BotRotationTarget the emitter knows"
                            % target_type), notes
    if token not in dslcheck.TARGETS:
        return None, None, ("target_type = %d (%s) needs the DSL target token %r, which "
                           "dslcheck.TARGETS does not carry" % (target_type,
                                                                TARGET_TYPE_NAMES[target_type], token)), notes
    if target_type == 1:
        # `BotRotationTarget::Enemy` requires a live victim (the walker's `if (!victim || !victim->IsAlive()) continue`).
        clauses.append("victim")

    combat = cond["in_combat"]
    if combat == 1:
        clauses.append("in_combat")
    elif combat == 2:
        clauses.append("not in_combat")
    elif combat != 0:
        return None, None, "in_combat = %d is not a BotRotationCombat value" % combat, notes

    # The out-of-melee gate: measured to the step's own target, so a step with no target
    # never has it evaluated at all (`BotRotationMgr.cpp`: `&& stepTarget && ...`).
    if cond["min_range"]:
        minimum = cond["min_range"]
        if target_type in (0, 2):
            notes.append("`min_range` = %g is inert: the engine skips the range gate for a step "
                         "with no target" % minimum)
        elif minimum != int(minimum):
            return None, None, ("min_range = %g has a fractional yard threshold, and the DSL's "
                                "numbers are integers" % minimum), notes
        else:
            clauses.append("target_distance >= %d" % int(minimum))

    # self auras: the walker reads presence, then the remaining window, then the stacks, all
    # three inside `if (cond.SelfAura)`.
    if cond["self_aura"]:
        aura = cond["self_aura"]
        clauses.append("has_aura(%d)" % aura)
        if cond["self_aura_remaining_max_ms"]:
            clauses.append("self_aura_remaining(%d) <= %d" % (aura, cond["self_aura_remaining_max_ms"]))
        if cond["self_aura_stacks"]:
            clauses.append("aura_stacks(%d) >= %d" % (aura, cond["self_aura_stacks"]))
    elif cond["self_aura_remaining_max_ms"] or cond["self_aura_stacks"]:
        notes.append("`self_aura_remaining_max_ms`/`self_aura_stacks` are inert without `self_aura`")
    if cond["self_aura_missing"]:
        clauses.append("not has_aura(%d)" % cond["self_aura_missing"])

    # the bot's own health window, with the pile-on alternative
    hp_max, pile, pile_hp = cond["self_hp_max"], cond["pile_targets"], cond["self_hp_max_pile"]
    if hp_max < 100 and pile and pile_hp:
        clauses.append("(self_hp_pct <= %d or (target_enemies_within(%d) >= %d and self_hp_pct <= %d))"
                       % (hp_max, AOE_COUNT_RANGE, pile, pile_hp))
    elif hp_max < 100:
        clauses.append("self_hp_pct <= %d" % hp_max)
    elif pile and pile_hp:
        notes.append("`pile_targets`/`self_hp_max_pile` are inert: `self_hp_max` = 100 leaves the "
                     "reactive clause always open, which short-circuits the pile clause")
    elif pile or pile_hp:
        notes.append("`pile_targets`/`self_hp_max_pile` are inert: the pile clause needs both columns")
    if cond["self_hp_min"]:
        clauses.append("self_hp_pct >= %d" % cond["self_hp_min"])
    if cond["min_power"]:
        clauses.append("self_power >= %d" % cond["min_power"])
    if cond["max_power"]:
        clauses.append("self_power <= %d" % cond["max_power"])

    # the target-count window, counted around the step's target (else the bot's victim)
    if cond["min_targets"] or cond["max_targets"] < 255:
        if target_type in (0, 2):
            return None, None, ("a target-count gate on a `target_type` = %d step: the engine skips "
                               "it while the bot has no victim and counts around the victim when it "
                               "has one, which no gate expresses" % target_type), notes
        if cond["min_targets"]:
            clauses.append("target_enemies_within(%d) >= %d" % (AOE_COUNT_RANGE, cond["min_targets"]))
        if cond["max_targets"] < 255:
            clauses.append("target_enemies_within(%d) <= %d" % (AOE_COUNT_RANGE, cond["max_targets"]))

    # the target-side gates, read against the step's own target
    target_side = (cond["target_aura"] or cond["target_aura_stacks"] or cond["target_aura_remaining_max_ms"]
                   or cond["target_aura_missing"] or cond["target_casting"]
                   or cond["target_hp_max"] < 100 or cond["target_hp_min"])
    if target_side and target_type in (0, 2):
        return None, None, ("a target-side gate on a `target_type` = %d step: the engine reads these "
                           "columns against the bot's victim, not against the step's target" % target_type), notes

    if cond["target_aura"]:
        aura = cond["target_aura"]
        clauses.append("target_aura(%d)" % aura)
        if cond["target_aura_remaining_max_ms"]:
            clauses.append("target_aura_remaining(%d) <= %d" % (aura, cond["target_aura_remaining_max_ms"]))
        if cond["target_aura_stacks"]:
            clauses.append("target_aura_stacks(%d) >= %d" % (aura, cond["target_aura_stacks"]))
    elif cond["target_aura_remaining_max_ms"] or cond["target_aura_stacks"]:
        notes.append("`target_aura_remaining_max_ms`/`target_aura_stacks` are inert without `target_aura`")
    if cond["target_aura_missing"]:
        clauses.append("not target_aura(%d)" % cond["target_aura_missing"])
    if cond["target_casting"]:
        # `IsCastingInterruptible(gateTarget, bot)`; for a `victim`-targeted row the step's target
        # *is* the bot's current target, which is what the family's gate snapshots.
        clauses.append("interruptible_caster")
    if cond["target_hp_max"] < 100:
        clauses.append("target_hp_pct <= %d" % cond["target_hp_max"])
    if cond["target_hp_min"]:
        clauses.append("target_hp_pct >= %d" % cond["target_hp_min"])

    return clauses, "cast %d %s" % (spell, token), None, notes


def build_ladder_body(spec_id, steps, conditions, spell_names, spec_names):
    """The rule lines for one spec (one rule per step, first match wins) without a header.

    The header differs by destination: the SQL ladder keeps its one-line label, the committed
    `.dsl` file carries the row's directives instead, and both share exactly these lines.
    """
    del spec_id, spec_names
    lines, refusals, notes = [], [], []
    for index, spell, min_level in steps:
        name = spell_names.get(spell)
        clauses, action, refusal, step_notes = emit_step(spell, min_level, conditions.get(spell))
        if refusal:
            refusals.append((index, spell, refusal))
            lines.append("# REFUSED step %d: spell %d%s - %s"
                         % (index, spell, " (%s)" % name if name else "", refusal))
            continue
        notes += ["step %d (spell %d): %s" % (index, spell, note) for note in step_notes]
        lines.append("# step %d: %d%s" % (index, spell, " %s" % name if name else ""))
        lines.append("when %s -> %s" % (" and ".join(clauses), action))
    return lines, refusals, notes


def build_ladder(spec_id, steps, conditions, spell_names, spec_names):
    """The ladder text for one spec, as the SQL row carries it (a label, then the rules)."""
    label = spec_names.get(spec_id, "spec %d" % spec_id)
    lines, refusals, notes = build_ladder_body(spec_id, steps, conditions, spell_names, spec_names)
    return ("# native - %s: %d step(s)\n" % (label, len(steps)) + "\n".join(lines) + "\n",
            refusals, notes)


# ---------------------------------------------------------------------------------------------
# the committed source files: `bot_rotations_dsl/<strategy>/<spec>_<slug>.dsl`
#
# Since 2026-09-30 the DSL is the *source* (bot_rotations_dsl/README.md): one file per row, the
# row's policy columns as header directives, then the ladder. The importer writes the files once
# and validates them afterwards; a human then tunes the file and `tools/rotation-dsl` compiles it
# back into SQL. So a file is never overwritten silently - a differing file gets a `.reimport`
# sibling and is named.
# ---------------------------------------------------------------------------------------------

def _slugify(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def dsl_slug(spec_id, spec_names, class_names):
    """The filename's slug, after the spec id: the spec's name, or `<class>_baseline`.

    `62_arcane`, `1468_preservation`, `100001_warrior_baseline`, `100012_demon_hunter_baseline`
    (the empty one). The leading number is the `spec` directive, so the two specs that share a
    name in this data set (`66_protection` / `73_protection`) cannot collide.
    """
    if spec_id == ANY_SPEC:
        return "any"
    if spec_id >= cr.BASELINE_SPEC_BASE:
        char_class = spec_id - cr.BASELINE_SPEC_BASE
        return "%s_baseline" % (_slugify(class_names.get(char_class, "class_%d" % char_class)) or "class")
    return _slugify(spec_names.get(spec_id, "")) or "spec"


# A directive whose absent form is NULL (inherit the `Bot.Assist.*` key)... and the ones whose
# absent form is a concrete default, so a hand-written file may leave them out.
ABSENT_IS_NULL = ("threat_ceiling", "threat_ceiling_aoe", "wait_for_attack_ms")
ABSENT_DEFAULTS = {"comment": "", "hold_tank_swing": 0, "peel_taunt": 0, "out_of_melee_ladder": 0}


def expected_directives(spec_id, strategy):
    """The directives a committed file must carry, from the live row itself.

    A NULL column (the ceilings, `wait_for_attack_ms`) has no directive - an absent directive is
    how the file says "inherit the `Bot.Assist.*` key", which is what the row says too. The other
    directives have a concrete default when absent (`0` for the flags, empty for `comment`), so a
    hand-written file may spell them out or not.
    """
    expected = {"strategy": STRATEGY, "spec": spec_id, "comment": strategy["comment"],
                "hold_tank_swing": strategy["hold_tank_swing"], "peel_taunt": strategy["peel_taunt"],
                "out_of_melee_ladder": strategy["out_of_melee_ladder"]}
    for optional in ABSENT_IS_NULL:
        expected[optional] = strategy[optional]      # None = the directive must be absent
    return expected


def _directive_lines(spec_id, strategy):
    """The header directive lines for one row: the live row's own columns, verbatim."""
    lines = []
    for name, value in expected_directives(spec_id, strategy).items():
        if value is None:
            continue
        lines.append("%s %s" % (name, "%g" % value if isinstance(value, float) else value))
    return lines


def dsl_document(spec_id, body, steps, conditions, strategy, import_date):
    """The committed file for one ladder: the row's directives, provenance, then the rules."""
    lines = _directive_lines(spec_id, strategy) + [
        "",
        "# Imported %s from the live `characters.bot_rotation` / `bot_rotation_condition` rows" % import_date,
        "# (strategy '%s': %d step(s), %d condition row(s)) by" % (STRATEGY, len(steps), len(conditions)),
        "# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.",
        "# From here this FILE is the source: tune the rules below, then run",
        "# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never",
        "# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.",
        "",
    ]
    return "\n".join(lines + list(body)).rstrip("\n") + "\n"


def dsl_any_document(strategy, import_date):
    """The strategy's `(name, 0)` row: its policy, and deliberately no ladder.

    Resolution walks exact `(strategy, spec)` -> `(strategy, 0)` -> refuse (item 264's answer 2),
    so this file is the policy carrier for every spec the strategy does not name: a row with zero
    rules contributes the policy but never an empty ladder, so a spec this strategy does not cover
    keeps resolving the way it does today instead of becoming a bot that casts nothing.
    """
    lines = _directive_lines(ANY_SPEC, strategy) + [
        "",
        "# The strategy's \"any\" row: its policy, and no ladder. Resolution walks `(%s, <spec>)` ->" % STRATEGY,
        "# `(%s, 0)` -> refuse, and a row with zero rules contributes the policy but never an empty" % STRATEGY,
        "# ladder, so a spec this strategy does not cover is unaffected by it. Values are the live",
        "# `bot_strategy` row verbatim; imported %s by `emit_native_dsl.py --write-dsl`." % import_date,
    ]
    return "\n".join(lines).rstrip("\n") + "\n"


def dsl_paths(dsl_dir, spec_ids, spec_names, class_names):
    return {spec_id: os.path.join(dsl_dir, "%d_%s.dsl" % (spec_id, dsl_slug(spec_id, spec_names, class_names)))
            for spec_id in spec_ids}


def document_key(text):
    """(directives, rules) of a document: the comparison that ignores comments."""
    directives, rules, _errors = dslcheck.split_document(text)
    return tuple(sorted(directives.items())), tuple(line for _lineno, line in rules)


def document_rules_text(text):
    """The document's rules and comments, with the directive header removed."""
    keep = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and stripped.split(None, 1)[0] in dslcheck.DIRECTIVES:
            continue
        keep.append(line)
    return "\n".join(keep) + "\n"


def write_dsl_files(documents):
    """Write the committed source files; never overwrite one that differs.

    A missing (or empty) file is written. A file whose directives and rules equal a fresh import
    is left alone - a comment-only difference is reported, not rewritten. Anything else is a
    human-tuned file: the fresh content goes to `<file>.reimport` and the file is named, because a
    re-import must be an explicit act.
    """
    written, unchanged, differing, comment_only = [], [], [], []
    for spec_id in sorted(documents):
        path, text = documents[spec_id]
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        if not os.path.exists(path) or not _read(path).strip():
            _write(path, text)
            written.append(path)
            continue
        old = _read(path)
        if document_key(old) == document_key(text):
            (comment_only if old != text else unchanged).append(path)
            continue
        _write(path + ".reimport", text)
        differing.append(path)
    return written, unchanged, differing, comment_only


def _naming_problems(name, directives, errors, dsl_dir, strategy_name, strategy_policy, expected_spec_id):
    """Everything a committed file is wrong about when compared with its own name and row."""
    problems = ["line %d: %s (%s)" % (lineno, error, line[:80]) for lineno, line, error in errors]
    if directives.get("strategy") != strategy_name:
        problems.append("strategy directive %r, but the strategy is %r"
                        % (directives.get("strategy"), strategy_name))
    if os.path.basename(os.path.abspath(dsl_dir)) != strategy_name:
        problems.append("the directory is named %r, not the strategy %r"
                        % (os.path.basename(os.path.abspath(dsl_dir)), strategy_name))
    if directives.get("spec") != expected_spec_id:
        problems.append("spec directive %r, but the filename says %d" % (directives.get("spec"), expected_spec_id))
    lead = name.split("_", 1)[0]
    if not lead.isdigit() or int(lead) != expected_spec_id:
        problems.append("the filename's leading number does not match spec %d" % expected_spec_id)
    for key, value in expected_directives(expected_spec_id, strategy_policy).items():
        if key in ABSENT_IS_NULL:
            # An absent NULL-able directive is how the file says "inherit" - so a set one disagrees.
            if value is None:
                if key in directives:
                    problems.append("directive %s is set (%r), the live `bot_strategy` row has NULL"
                                    % (key, directives[key]))
            elif directives.get(key) != value:
                problems.append("directive %s is %r, the live `bot_strategy` row says %r"
                                % (key, directives.get(key), value))
    for key, absent in ABSENT_DEFAULTS.items():
        if directives.get(key, absent) != expected_directives(expected_spec_id, strategy_policy)[key]:
            problems.append("directive %s is %r, the live `bot_strategy` row says %r"
                            % (key, directives.get(key, absent),
                               expected_directives(expected_spec_id, strategy_policy)[key]))
    return problems


def check_dsl_dir(dsl_dir, documents, steps, conditions, strategy):
    """Per spec: the committed file against its own name, its directives and the live rows.

    Files the importer does not emit (a hand-written file for a spec or a strategy this importer
    does not cover) are checked for their own naming and directives - they are source, not orphans -
    but their rules are theirs, so they are not compared with the live rows.
    """
    verdicts, missing, differing, notes, extra = {}, [], [], [], []
    for spec_id in sorted(documents):
        path, _text = documents[spec_id]
        name = os.path.basename(path)
        if not os.path.exists(path):
            missing.append(name)
            verdicts[spec_id] = {"spec": spec_id, "path": path, "rules": 0,
                                 "steps": len(steps.get(spec_id, [])), "refusals": [],
                                 "new_gates": set(), "gates": set(),
                                 "mismatches": ["committed source file missing: %s (run --write-dsl)" % path]}
            continue
        text = _read(path)
        directives, errors = dslcheck.parse_document(text)
        verdict = check_spec(spec_id, document_rules_text(text), steps.get(spec_id, []),
                             conditions.get(spec_id, {}))
        verdict["path"] = path
        verdict["mismatches"] = _naming_problems(name, directives, errors, dsl_dir, STRATEGY,
                                                strategy, spec_id) + verdict["mismatches"]
        if document_key(text) != document_key(_text):
            differing.append(name)
            notes.append("%s: differs from a fresh import of the live rows (tuned, or the rows "
                         "moved on); a re-import writes a `.reimport` sibling" % name)
        verdicts[spec_id] = verdict

    known = {os.path.abspath(path) for path, _text in documents.values()}
    for entry in sorted(os.listdir(dsl_dir)) if os.path.isdir(dsl_dir) else []:
        path = os.path.join(dsl_dir, entry)
        if os.path.abspath(path) in known:
            continue
        if entry.endswith(".dsl"):
            directives, errors = dslcheck.parse_document(_read(path))
            lead = entry.split("_", 1)[0]
            problems = _naming_problems(entry, directives, errors, dsl_dir, STRATEGY, strategy,
                                        int(lead) if lead.isdigit() else -1)
            if problems:
                extra.append((entry, problems))
            else:
                notes.append("%s: a source file the importer does not emit; its own naming and "
                             "directives are fine (its rules are not compared with the live rows)" % entry)
        elif entry.endswith(".dsl.reimport"):
            notes.append("%s: a pending re-import (apply or delete it deliberately)" % entry)
    return {"verdicts": verdicts, "missing": missing, "differing": differing, "notes": notes,
            "extra": extra}




def _split_top(text, separator):
    """Split on \a separator at paren depth 0."""
    parts, depth, start, i = [], 0, 0, 0
    while i < len(text):
        char = text[i]
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif depth == 0 and text.startswith(separator, i):
            parts.append(text[start:i])
            i += len(separator)
            start = i
            continue
        i += 1
    parts.append(text[start:])
    return [part.strip() for part in parts]


def _strip_parens(text):
    text = text.strip()
    while text.startswith("(") and text.endswith(")"):
        depth, i = 0, 0
        for i, char in enumerate(text):
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0:
                    break
        if i != len(text) - 1:
            break
        text = text[1:-1].strip()
    return text


_ATOM_RE = re.compile(r"^(?P<neg>not\s+)?(?P<name>[A-Za-z_][A-Za-z0-9_]*)"
                      r"(?:\((?P<args>[^()]*)\))?"
                      r"(?:\s*(?P<op><=|>=|==|!=|<|>)\s*(?P<value>\d+))?$")


def parse_atom(text):
    """`not has_aura(112965)`, `self_hp_pct <= 35`, `in_combat`, ... -> a canonical tuple."""
    text = text.strip()
    match = _ATOM_RE.match(text)
    if not match:
        raise ValueError("not an atom: %r" % text)
    args = tuple(int(a) for a in match.group("args").split(",")) if match.group("args") else ()
    value = int(match.group("value")) if match.group("value") else None
    if match.group("op") and value is None:
        raise ValueError("comparison without a number: %r" % text)
    return ("atom", match.group("name"), args, match.group("op"), value, bool(match.group("neg")))


def parse_clauses(expr):
    """The clause list of an emitted `when` expression, as canonical tuples."""
    clauses = []
    for clause in _split_top(expr, " and "):
        clause = _strip_parens(clause)
        parts = _split_top(clause, " or ")
        if len(parts) == 1:
            clauses.append(parse_atom(clause))
        elif len(parts) == 2:
            clauses.append(("or", parse_atom(parts[0]),
                            tuple(parse_atom(atom) for atom in _split_top(_strip_parens(parts[1]), " and "))))
        else:
            raise ValueError("an or-clause with %d arms: %r" % (len(parts), clause))
    return clauses


def parse_rule(text):
    """One emitted rule -> (clauses, action). Raises ValueError on anything unexpected."""
    if "->" not in text:
        raise ValueError("no action arrow")
    expr, action = text.split("->", 1)
    expr, action = expr.strip(), action.strip()
    if not expr.startswith("when "):
        raise ValueError("no `when`")
    fields = action.split()
    if len(fields) not in (2, 3) or fields[0] != "cast":
        raise ValueError("action is not `cast <id> [target]`: %r" % action)
    return parse_clauses(expr[len("when "):]), ("cast", int(fields[1]), fields[2] if len(fields) == 3 else None)


def parse_ladder(text):
    """(rules, refusals, errors) read back out of a ladder text."""
    rules, refusals, errors = [], [], []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        comment = raw.split("#", 1)[1].strip() if "#" in raw else ""
        if comment.startswith("REFUSED step "):
            match = re.match(r"REFUSED step (\d+): spell (\d+).* - (.*)$", comment)
            refusals.append((int(match.group(1)), int(match.group(2)), match.group(3)) if match
                            else (None, None, comment))
            continue
        if not line:
            continue
        try:
            rules.append((lineno, parse_rule(line)))
        except ValueError as exc:
            errors.append((lineno, raw, str(exc)))
    return rules, refusals, errors


def expect_step(spell, min_level, cond):
    """The engine's own per-step test for a live row, as the same canonical tuples the
    emitted text parses to.  This is the independent side of the check: it is built from the
    row's columns, never from the emitter."""
    def atom(name, args=(), op=None, value=None, negated=False):
        return ("atom", name, tuple(args), op, value, negated)

    clauses = [atom("knows", (spell,)), atom("self_level", op=">=", value=min_level),
               atom("ready", (spell,))]
    if cond is None:
        clauses.append(atom("in_combat"))
        clauses += [atom(gate, (spell,), negated=True) for gate in DEFAULT_GATES]
        return clauses, ("cast", spell, None)

    clauses.append(atom("victim")) if cond["target_type"] == 1 else None
    if cond["in_combat"] == 1:
        clauses.append(atom("in_combat"))
    elif cond["in_combat"] == 2:
        clauses.append(atom("in_combat", negated=True))
    if cond["min_range"] and cond["target_type"] not in (0, 2):
        clauses.append(atom("target_distance", op=">=", value=int(cond["min_range"])))
    if cond["self_aura"]:
        clauses.append(atom("has_aura", (cond["self_aura"],)))
        if cond["self_aura_remaining_max_ms"]:
            clauses.append(atom("self_aura_remaining", (cond["self_aura"],), op="<=",
                                value=cond["self_aura_remaining_max_ms"]))
        if cond["self_aura_stacks"]:
            clauses.append(atom("aura_stacks", (cond["self_aura"],), op=">=", value=cond["self_aura_stacks"]))
    if cond["self_aura_missing"]:
        clauses.append(atom("has_aura", (cond["self_aura_missing"],), negated=True))
    hp_max, pile, pile_hp = cond["self_hp_max"], cond["pile_targets"], cond["self_hp_max_pile"]
    if hp_max < 100 and pile and pile_hp:
        clauses.append(("or", atom("self_hp_pct", op="<=", value=hp_max),
                        (atom("target_enemies_within", (AOE_COUNT_RANGE,), op=">=", value=pile),
                         atom("self_hp_pct", op="<=", value=pile_hp))))
    elif hp_max < 100:
        clauses.append(atom("self_hp_pct", op="<=", value=hp_max))
    if cond["self_hp_min"]:
        clauses.append(atom("self_hp_pct", op=">=", value=cond["self_hp_min"]))
    if cond["min_power"]:
        clauses.append(atom("self_power", op=">=", value=cond["min_power"]))
    if cond["max_power"]:
        clauses.append(atom("self_power", op="<=", value=cond["max_power"]))
    if cond["min_targets"]:
        clauses.append(atom("target_enemies_within", (AOE_COUNT_RANGE,), op=">=", value=cond["min_targets"]))
    if cond["max_targets"] < 255:
        clauses.append(atom("target_enemies_within", (AOE_COUNT_RANGE,), op="<=", value=cond["max_targets"]))
    if cond["target_aura"]:
        clauses.append(atom("target_aura", (cond["target_aura"],)))
        if cond["target_aura_remaining_max_ms"]:
            clauses.append(atom("target_aura_remaining", (cond["target_aura"],), op="<=",
                                value=cond["target_aura_remaining_max_ms"]))
        if cond["target_aura_stacks"]:
            clauses.append(atom("target_aura_stacks", (cond["target_aura"],), op=">=",
                                value=cond["target_aura_stacks"]))
    if cond["target_aura_missing"]:
        clauses.append(atom("target_aura", (cond["target_aura_missing"],), negated=True))
    if cond["target_casting"]:
        clauses.append(atom("interruptible_caster"))
    if cond["target_hp_max"] < 100:
        clauses.append(atom("target_hp_pct", op="<=", value=cond["target_hp_max"]))
    if cond["target_hp_min"]:
        clauses.append(atom("target_hp_pct", op=">=", value=cond["target_hp_min"]))
    return clauses, ("cast", spell, TARGET_TYPE_TOKENS.get(cond["target_type"],
                                                          "?target_type=%d" % cond["target_type"]))


def render_atom(atom):
    if atom[0] == "or":
        return "(%s or (%s))" % (render_atom(atom[1]), " and ".join(render_atom(a) for a in atom[2]))
    _, name, args, op, value, negated = atom
    text = name + ("(%s)" % ", ".join(str(a) for a in args) if args else "")
    if op:
        text += " %s %d" % (op, value)
    return "not " + text if negated else text


def render_action(action):
    return " ".join(str(part) for part in action if part is not None)


def check_spec(spec_id, ladder_text, steps, conditions):
    """One spec's verdict: rules emitted, sequence/gates/levels, refusals, mismatches."""
    verdict = {"spec": spec_id, "steps": len(steps), "rules": 0, "refusals": [], "mismatches": [],
               "new_gates": set(), "gates": set()}

    rules, refusals, errors = parse_ladder(ladder_text)
    verdict["rules"] = len(rules)
    for lineno, raw, error in errors:
        verdict["mismatches"].append("line %d: does not parse (%s): %s" % (lineno, error, raw))
    for lineno, raw, error in dslcheck.parse(ladder_text):
        verdict["mismatches"].append("line %d: not grammar-valid (%s): %s" % (lineno, error, raw))
    for index, spell, reason in refusals:
        verdict["refusals"].append((index, spell, reason))

    for _lineno, (clauses, action) in rules:
        for name in _gate_names(clauses):
            verdict["gates"].add(name)
            if name in NEW_GATES:
                verdict["new_gates"].add(name)

    expected = []
    for index, spell, min_level in steps:
        cond = conditions.get(spell)
        clauses, action = expect_step(spell, min_level, cond)
        refused = _refusal_for(index, spell, clauses, cond)
        expected.append((index, spell, min_level, clauses, action, refused))

    if len(rules) + len(refusals) != len(steps):
        verdict["mismatches"].append("rule count: %d rule(s) + %d refusal(s) for %d step(s)"
                                     % (len(rules), len(refusals), len(steps)))

    refused_indices = {index for index, _spell, _reason in refusals}
    for index, spell, reason in refusals:
        match = [entry for entry in expected if entry[0] == index]
        if not match:
            verdict["mismatches"].append("refused step %s is not a live step" % index)
        elif match[0][1] != spell:
            verdict["mismatches"].append("refused step %d: ladder says spell %d, the rows say %d"
                                         % (index, spell, match[0][1]))
        elif match[0][5] is None:
            verdict["mismatches"].append("step %d (spell %d) is refused but is expressible: %s"
                                         % (index, spell, reason))

    emitted = list(rules)
    for index, spell, min_level, clauses, action, refused in expected:
        if index in refused_indices:
            continue
        if not emitted:
            verdict["mismatches"].append("step %d (spell %d): no rule left in the ladder" % (index, spell))
            break
        _lineno, (got_clauses, got_action) = emitted.pop(0)
        if got_action != action:
            verdict["mismatches"].append("step %d (spell %d): action %r, expected %r"
                                         % (index, spell, render_action(got_action), render_action(action)))
        if got_clauses != clauses:
            verdict["mismatches"].append("step %d (spell %d): gates\n      emitted:  %s\n      expected: %s"
                                         % (index, spell, " and ".join(map(render_atom, got_clauses)),
                                            " and ".join(map(render_atom, clauses))))
    for _lineno, (clauses, action) in emitted:
        verdict["mismatches"].append("extra rule in the ladder: %s -> %s"
                                     % (" and ".join(map(render_atom, clauses)), render_action(action)))
    return verdict


def _gate_names(clauses):
    names = set()
    for clause in clauses:
        if clause[0] == "or":
            parts = [clause[1], *clause[2]]
        else:
            parts = [clause]
        for atom in parts:
            names.add(atom[1])
    return names


def _refusal_for(index, spell, clauses, cond):
    """Would `emit_step` refuse this step?  Recomputed from the row so the check can tell a
    legitimate refusal from a dropped rule."""
    del clauses
    if cond is None:
        return None
    if cond["target_type"] not in TARGET_TYPE_TOKENS or TARGET_TYPE_TOKENS[cond["target_type"]] not in dslcheck.TARGETS:
        return "target token"
    if cond["min_range"] and cond["target_type"] not in (0, 2) and cond["min_range"] != int(cond["min_range"]):
        return "fractional min_range"
    if (cond["min_targets"] or cond["max_targets"] < 255) and cond["target_type"] in (0, 2):
        return "target count on a targetless step"
    target_side = (cond["target_aura"] or cond["target_aura_stacks"] or cond["target_aura_remaining_max_ms"]
                   or cond["target_aura_missing"] or cond["target_casting"]
                   or cond["target_hp_max"] < 100 or cond["target_hp_min"])
    if target_side and cond["target_type"] in (0, 2):
        return "target-side gate on a targetless step"
    return None


# ---------------------------------------------------------------------------------------------
# the compiler cross-check (informational: the live rows are the authority)
# ---------------------------------------------------------------------------------------------

def compiled_base(dbc_dir):
    """The DB2 compiler's own step lists, keyed by spec id (`BASELINE_SPEC_BASE + class`
    included), as {spec: [(spell, min_level)]}."""
    rotations = cr.build_rotations(dbc_dir)
    min_levels = cr.compute_min_levels(dbc_dir, rotations)
    baseline = cr.build_baseline_rotations(rotations, min_levels, dbc_dir)
    baseline_levels = cr.compute_baseline_levels(baseline, dbc_dir)
    cr.inject_heal_steps(rotations)
    cr.apply_utility(rotations, cr._spec_classes(dbc_dir))
    min_levels = cr.compute_min_levels(dbc_dir, rotations)

    compiled = {spec: [(spell, min_levels.get((spec, spell), 1)) for spell in spells]
                for spec, spells in rotations.items()}
    for class_id, spells in baseline.items():
        compiled[cr.BASELINE_SPEC_BASE + class_id] = [(spell, baseline_levels.get((class_id, spell), 1))
                                                      for spell in spells]
    return compiled


def _compiler_origin(spec_id, spell_id):
    """Which compiler table put \a spell_id into \a spec_id's list (for the drift line)."""
    if spell_id in cr.PRIORITY_OVERRIDES.get(spec_id, []):
        return "PRIORITY_OVERRIDES[%d]" % spec_id
    if spell_id in [spell for spell, _anchor in cr.CLASSDEX_EXTRA_STEPS.get(spec_id, [])]:
        return "CLASSDEX_EXTRA_STEPS[%d]" % spec_id
    if spell_id in cr.HEALER_STEPS.get(spec_id, []):
        return "HEALER_STEPS[%d]" % spec_id
    for class_id, util in cr.CLASS_UTILITY.items():
        if spell_id in (util["interrupt"], util["defensive"]):
            return "CLASS_UTILITY[%d]" % class_id
    return None


def drift_report(steps, compiled):
    """Per-spec differences between the live rows and a fresh DB2 compile."""
    lines, differing = [], []
    for spec_id in sorted(set(steps) | set(compiled)):
        live = [spell for _index, spell, _level in steps.get(spec_id, [])]
        base = [spell for spell, _level in compiled.get(spec_id, [])]
        if live == base:
            continue
        differing.append(spec_id)
        lines.append("  spec %d: live %d step(s), compiled %d step(s)" % (spec_id, len(live), len(base)))
        for spell in live:
            if spell not in base:
                lines.append("    live only:     %d (a branch migration re-authored this ladder: "
                             "the compiler never compiles it)" % spell)
        for spell in base:
            if spell not in live:
                origin = _compiler_origin(spec_id, spell)
                lines.append("    compiled only: %d (%s)"
                             % (spell, origin if origin else "not a compiler-injected step - investigate"))
        if live != base and set(live) == set(base):
            lines.append("    same steps, different order")
    return differing, lines


# ---------------------------------------------------------------------------------------------
# the SQL
# ---------------------------------------------------------------------------------------------

def sql_literal(text):
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n") + "'"


def sql_unliteral(text):
    out, i = [], 0
    while i < len(text):
        if text[i] == "\\" and i + 1 < len(text):
            out.append({"n": "\n", "t": "\t", "r": "\r", "0": "\0"}.get(text[i + 1], text[i + 1]))
            i += 2
            continue
        out.append(text[i])
        i += 1
    return "".join(out)


_COLUMNS = ("name", "spec_id", "comment", "threat_ceiling", "threat_ceiling_aoe", "hold_tank_swing",
            "wait_for_attack_ms", "peel_taunt", "out_of_melee_ladder", "ladder")


def _sql_value(value):
    if value is None:
        return "NULL"
    if isinstance(value, float):
        return "%g" % value
    if isinstance(value, str):
        return sql_literal(value)
    return str(value)


def emit_sql(strategy, ladders, spec_names):
    """The INSERT text for `bot_rotation_strategies`, one row per ladder."""
    lines = [
        "-- Generated by tools/rotation-compiler/emit_native_dsl.py.",
        "-- The `native` ladder as DSL text (roadmap item 266, follow-on 2); derived from the",
        "-- client's DB2 data and the live `bot_rotation`/`bot_rotation_condition` rows.",
        "-- Local data: do not commit (same rule as `rotations.sql`).",
        "SET NAMES utf8mb4;",
        "DELETE FROM `bot_rotation_strategies` WHERE `name` = '%s' AND `spec_id` IN (%s);"
        % (STRATEGY, ", ".join(str(spec) for spec in sorted(ladders))),
        "INSERT INTO `bot_rotation_strategies`",
        "  (" + ", ".join("`%s`" % column for column in _COLUMNS) + ") VALUES",
    ]
    rows = []
    for spec_id in sorted(ladders):
        rows.append("-- %s" % (spec_names.get(spec_id) or "spec %d" % spec_id))
        values = [STRATEGY, spec_id, strategy["comment"], strategy["threat_ceiling"],
                  strategy["threat_ceiling_aoe"], strategy["hold_tank_swing"],
                  strategy["wait_for_attack_ms"], strategy["peel_taunt"],
                  strategy["out_of_melee_ladder"], ladders[spec_id]]
        rows.append("(" + ", ".join(_sql_value(value) for value in values) + ")")
    lines.append(",\n".join(rows) + ";")
    return "\n".join(lines) + "\n"


_ROW_RE = re.compile(r"^\((?P<name>'[^']*'), (?P<spec>\d+), '(?P<comment>(?:[^'\\]|\\.)*)', "
                     r"(?P<tc>NULL|[-\d.]+), (?P<tca>NULL|[-\d.]+), (?P<hold>\d+), "
                     r"(?P<wait>NULL|-?\d+), (?P<peel>\d+), (?P<oom>\d+), "
                     r"'(?P<ladder>(?:[^'\\]|\\.)*)'\)[,;]?$")


def parse_sql(text):
    """Read the ladders back out of the emitted SQL: {spec_id: ladder text}."""
    ladders, errors = {}, []
    for lineno, line in enumerate(text.splitlines(), 1):
        if not line.startswith("("):
            continue
        match = _ROW_RE.match(line.rstrip())
        if not match:
            errors.append("line %d: not a row this tool emits: %s" % (lineno, line[:120]))
            continue
        ladders[int(match.group("spec"))] = sql_unliteral(match.group("ladder"))
    return ladders, errors


# ---------------------------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------------------------

def main():
    repo = _REPO
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=os.path.join(repo, "build", "rotation", "native_dsl.sql"),
                        help="the SQL file to write (default: build/rotation/native_dsl.sql)")
    parser.add_argument("--check", action="store_true",
                        help="verify the emitted ladders against the live rows; exit 1 on a mismatch")
    parser.add_argument("--dbc", default=os.path.join(repo, "data", "dbc", "enUS"),
                        help="client DB2 directory, for the names and the compiler cross-check")
    parser.add_argument("--live-rows", metavar="FILE",
                        help="read the row source from a --dump-live file instead of the database")
    parser.add_argument("--dump-live", metavar="FILE",
                        help="write the row source the tool read, for a reproducible re-run")
    parser.add_argument("--report", metavar="FILE",
                        help="the report (default: <--out directory>/native-report.md)")
    parser.add_argument("--write-dsl", action="store_true",
                        help="write the committed source files under --dsl-dir (a file that differs "
                             "from a fresh import is never overwritten: it gets a `.reimport` sibling)")
    parser.add_argument("--dsl-dir", default=os.path.join(repo, "bot_rotations_dsl", STRATEGY),
                        help="the committed source directory (default: bot_rotations_dsl/native)")
    parser.add_argument("--import-date", default=datetime.date.today().isoformat(),
                        help="the date in each file's provenance comment (default: today)")
    parser.add_argument("--container", default=DB_CONTAINER,
                        help="the running stack's database container (default: %s)" % DB_CONTAINER)
    args = parser.parse_args()

    problems = verify_gates()
    if problems:
        for problem in problems:
            print("error: %s" % problem, file=sys.stderr)
        return 2

    report_path = args.report or os.path.join(os.path.dirname(os.path.abspath(args.out)), "native-report.md")
    if args.live_rows:
        steps, conditions, strategy = read_row_source(args.live_rows)
        source = args.live_rows
    else:
        steps, conditions, strategy = load_rows(args.container)
        source = "docker exec %s mysql -uroot -ptrinitycore -N characters" % args.container
    if args.dump_live:
        dump_rows(steps, conditions, strategy, args.dump_live)
        print("wrote %s" % args.dump_live)

    # The 52 live specs plus the 13 class baseline ids (`BASELINE_SPEC_BASE + class`); a
    # baseline the compiler/rows leave empty (`100012`) still gets its row, with no rules.
    spec_ids = sorted(set(steps) | {cr.BASELINE_SPEC_BASE + char_class for char_class in range(1, 14)})
    spell_names, spec_names, class_names = load_names(args.dbc)

    bodies, ladders, refusals, notes = {}, {}, {}, {}
    for spec_id in spec_ids:
        body, spec_refusals, spec_notes = build_ladder_body(spec_id, steps.get(spec_id, []),
                                                            conditions.get(spec_id, {}),
                                                            spell_names, spec_names)
        bodies[spec_id] = body
        refusals[spec_id] = spec_refusals
        notes[spec_id] = spec_notes
        ladders[spec_id] = ("\n".join(
            ["# native - %s: %d step(s)" % (spec_names.get(spec_id, "spec %d" % spec_id),
                                            len(steps.get(spec_id, [])))] + body) + "\n")

    documents = {}
    for spec_id, path in dsl_paths(args.dsl_dir, [ANY_SPEC] + spec_ids, spec_names, class_names).items():
        text = (dsl_any_document(strategy, args.import_date) if spec_id == ANY_SPEC
                else dsl_document(spec_id, bodies[spec_id], steps.get(spec_id, []),
                                  conditions.get(spec_id, {}), strategy, args.import_date))
        documents[spec_id] = (path, text)
    dsl_written, dsl_unchanged, dsl_tuned, dsl_comment_only = [], [], [], []
    if args.write_dsl:
        os.makedirs(args.dsl_dir, exist_ok=True)
        dsl_written, dsl_unchanged, dsl_tuned, dsl_comment_only = write_dsl_files(documents)
        print("wrote %d committed source file(s) under %s; %d unchanged, %d tuned (named below), "
              "%d comment-only difference(s)"
              % (len(dsl_written), args.dsl_dir, len(dsl_unchanged), len(dsl_tuned), len(dsl_comment_only)))
        for path in dsl_tuned:
            print("  DIFFERS (kept: a hand-tuned file is never overwritten) - the fresh import is "
                  "%s.reimport" % path)
        for path in dsl_comment_only:
            print("  comment-only difference (kept): %s" % path)

    _write(args.out, emit_sql(strategy, ladders, spec_names))
    live_real = sum(1 for spec in steps if spec < cr.BASELINE_SPEC_BASE)
    live_base = len(steps) - live_real
    empty_base = sum(1 for spec in spec_ids if spec >= cr.BASELINE_SPEC_BASE and spec not in steps)
    print("wrote %s (%d row(s): %d live spec id(s), %d live baseline id(s), %d baseline id(s) with no live ladder)"
          % (args.out, len(ladders), live_real, live_base, empty_base))

    # The check reads the ladders *back out of the SQL text*: what it verifies is the artifact.
    from_file, sql_errors = parse_sql(_read(args.out))
    if sql_errors:
        for error in sql_errors:
            print("error: %s" % error, file=sys.stderr)
        return 2

    verdicts = []
    dsl = None
    if args.check:
        for spec_id in spec_ids:
            verdicts.append(check_spec(spec_id, from_file.get(spec_id, ""), steps.get(spec_id, []),
                                       conditions.get(spec_id, {})))
        dsl = check_dsl_dir(args.dsl_dir, documents, steps, conditions, strategy)

    differing, drift_lines = [], []
    compiled = None
    if os.path.isdir(args.dbc):
        compiled = compiled_base(args.dbc)
        differing, drift_lines = drift_report(steps, compiled)

    dsl_summary = {"dir": args.dsl_dir,
                   "files": {spec_id: documents[spec_id][0] for spec_id in documents},
                   "written": dsl_written, "unchanged": dsl_unchanged, "tuned": dsl_tuned,
                   "comment_only": dsl_comment_only, "check": dsl}
    report = _report(source, strategy, steps, ladders, refusals, notes, verdicts,
                     differing, drift_lines, spec_names, dsl_summary, args.import_date)
    _write(report_path, report)

    if args.check:
        added = {}
        ok = refused = mismatched = 0
        for verdict in verdicts:
            spec_id = verdict["spec"]
            if verdict["mismatches"]:
                mismatched += 1
                state = "MISMATCH"
            elif verdict["refusals"]:
                refused += 1
                state = "refused"
            else:
                ok += 1
                state = "ok"
            for name in sorted(verdict["new_gates"]):
                added.setdefault(name, []).append(spec_id)
            print("%-10s %-24s %2d/%2d rule(s)  %s"
                  % (("spec %d" % spec_id), spec_names.get(spec_id, ""), verdict["rules"],
                     verdict["steps"], state)
                  + ("  gates added: %s" % ", ".join(sorted(verdict["new_gates"])) if verdict["new_gates"] else ""))
            for mismatch in verdict["mismatches"]:
                print("    MISMATCH %s" % mismatch)
            for index, spell, reason in verdict["refusals"]:
                print("    REFUSED  step %s spell %s: %s" % (index, spell, reason))
        print()
        print("ladders: %d checked = %d live spec id(s) + %d live baseline id(s) + %d empty baseline id(s); "
              "%d green, %d refused, %d mismatched"
              % (len(verdicts), live_real, live_base, empty_base, ok, refused, mismatched))
        print("gates added to dsl_vocab.GATES (%d, name / arity / native source):" % len(NEW_GATES))
        for name in sorted(NEW_GATES):
            kind, arity, why = NEW_GATES[name]
            used = added.get(name, [])
            print("  %-24s %-5s %d  %s%s" % (name, kind, arity, why,
                                             ("  [used by %d spec(s)]" % len(used)) if used else
                                             "  [unused by the live data]"))
        print("compiler cross-check: %d spec(s) differ from a fresh DB2 compile%s"
              % (len(differing), (" (%s)" % ", ".join(str(s) for s in differing)) if differing else ""))
        for line in drift_lines:
            print(line)
        if dsl is not None:
            print()
            print("committed source files (%s): %d checked, %d ok, %d differing, %d missing"
                  % (os.path.relpath(args.dsl_dir, repo), len(dsl["verdicts"]),
                     sum(1 for verdict in dsl["verdicts"].values() if not verdict["mismatches"]),
                     len(dsl["differing"]), len(dsl["missing"])))
            for spec_id in sorted(dsl["verdicts"]):
                verdict = dsl["verdicts"][spec_id]
                if not verdict["mismatches"]:
                    continue
                print("  spec %d  %s" % (spec_id, os.path.relpath(verdict["path"], repo)))
                for mismatch in verdict["mismatches"]:
                    print("    MISMATCH %s" % mismatch)
                for index, spell, reason in verdict["refusals"]:
                    print("    REFUSED  step %s spell %s: %s" % (index, spell, reason))
            for note in dsl["notes"]:
                print("  note: %s" % note)
            for name, extra_problems in dsl["extra"]:
                print("  FILE %s (a source file the importer does not emit)" % name)
                for problem in extra_problems:
                    print("    MISMATCH %s" % problem)
        for path in (() if args.write_dsl else dsl_tuned):
            print("  DIFFERS (kept as written by hand): %s - the fresh import is %s.reimport"
                  % (os.path.relpath(path, repo), os.path.relpath(path, repo)))
        for path in (() if args.write_dsl else dsl_comment_only):
            print("  comment-only difference (kept): %s" % os.path.relpath(path, repo))
        print("report: %s" % report_path)
        dsl_failed = (sum(1 for verdict in dsl["verdicts"].values() if verdict["mismatches"]) + len(dsl["extra"])) if dsl else 0
        if mismatched or dsl_failed:
            print("FAILED: %d mismatched ladder(s) (SQL), %d mismatched committed source file(s)"
                  % (mismatched, dsl_failed))
            return 1
        print("OK")
    return 0


def _report(source, strategy, steps, ladders, refusals, notes, verdicts, differing,
            drift_lines, spec_names, dsl_summary, import_date):
    out = ["# `native` -> `bot_rotation_strategies.ladder` (emit_native_dsl.py)", ""]
    out.append("* row source: `%s`" % source)
    out.append("* rows: %d live spec id(s) (%d of them class baseline ids), %d live step(s); "
               "%d ladder(s) over %d baseline ids (%d with no live ladder), %d rule(s)"
               % (len(steps), sum(1 for spec in steps if spec >= cr.BASELINE_SPEC_BASE),
                  sum(len(steps[spec]) for spec in steps),
                  len(ladders), len([s for s in ladders if s >= cr.BASELINE_SPEC_BASE]),
                  sum(1 for spec in ladders if spec >= cr.BASELINE_SPEC_BASE and spec not in steps),
                  sum(len([line for line in ladder.splitlines() if line.startswith("when ")])
                      for ladder in ladders.values())))
    out.append("* `native` policy row: `%s`" % strategy["comment"])
    out.append("")

    refused_specs = {spec: refusals[spec] for spec in refusals if refusals[spec]}
    if refused_specs:
        out.append("## Refused (the rule and the reason)")
        out.append("")
        for spec_id in sorted(refused_specs):
            out.append("### spec %d%s" % (spec_id, " (%s)" % spec_names[spec_id] if spec_id in spec_names else ""))
            for index, spell, reason in refused_specs[spec_id]:
                out.append("* step %d, spell %d: %s" % (index, spell, reason))
            out.append("")
    else:
        out.append("## Refused")
        out.append("")
        out.append("None: every live step is expressible in the DSL.")
        out.append("")

    noted = {spec: notes[spec] for spec in notes if notes[spec]}
    if noted:
        out.append("## Inert columns (dropped faithfully: the engine never reads them)")
        out.append("")
        for spec_id in sorted(noted):
            for note in noted[spec_id]:
                out.append("* spec %d: %s" % (spec_id, note))
        out.append("")

    out.append("## Gates added to `dsl_vocab.GATES`")
    out.append("")
    out.append("| gate | type | arity | native source |")
    out.append("|---|---|---|---|")
    for name in sorted(NEW_GATES):
        kind, arity, why = NEW_GATES[name]
        out.append("| `%s` | %s | %d | %s |" % (name, kind, arity, why))
    out.append("")

    if verdicts:
        out.append("## `--check` verdicts")
        out.append("")
        for verdict in verdicts:
            state = ("MISMATCH" if verdict["mismatches"] else "refused" if verdict["refusals"] else "ok")
            out.append("* spec %d: %d/%d rule(s) - %s" % (verdict["spec"], verdict["rules"],
                                                          verdict["steps"], state))
            for mismatch in verdict["mismatches"]:
                out.append("  * MISMATCH %s" % mismatch)
            for index, spell, reason in verdict["refusals"]:
                out.append("  * REFUSED step %s spell %s: %s" % (index, spell, reason))
        out.append("")

    out.append("## The committed source files (`bot_rotations_dsl/%s/`)" % STRATEGY)
    out.append("")
    out.append("Since 2026-09-30 the DSL is the **source** (`bot_rotations_dsl/README.md`): one file")
    out.append("per row, the row's own policy columns as header directives and then the ladder. This")
    out.append("importer writes them once (`--write-dsl`) and validates them afterwards (`--check`).")
    out.append("A file that differs from a fresh import is **never overwritten** - the fresh content")
    out.append("goes to a `.reimport` sibling and the file is named, because a re-import must be an")
    out.append("explicit act. A comment-only difference is reported and left alone.")
    out.append("")
    out.append("* slug: `<spec_id>_<slug>.dsl`, the slug being the spec's name lower-cased "
               "(`62_arcane`),")
    out.append("  `<class>_baseline` for a class baseline id (`100001_warrior_baseline`, "
               "`100012_demon_hunter_baseline`), or `any`")
    out.append("  for the strategy's `(name, 0)` row (`0_any.dsl` - the policy carrier, no rules)")
    out.append("* provenance date written into each file: %s" % import_date)
    if dsl_summary["written"]:
        out.append("* written by this run: %d file(s)" % len(dsl_summary["written"]))
    if dsl_summary["unchanged"]:
        out.append("* unchanged (identical to a fresh import): %d file(s)" % len(dsl_summary["unchanged"]))
    if dsl_summary["tuned"]:
        out.append("* **kept, differing from a fresh import** (the fresh content is in the `.reimport` "
                   "sibling):")
        for path in dsl_summary["tuned"]:
            out.append("  * `%s`" % path)
    if dsl_summary["comment_only"]:
        out.append("* comment-only differences (kept): %s" % ", ".join(dsl_summary["comment_only"]))
    check = dsl_summary["check"]
    if check is not None:
        out.append("* `--check`: %d file(s) checked, %d ok, %d differing, %d missing"
                   % (len(check["verdicts"]),
                      sum(1 for verdict in check["verdicts"].values() if not verdict["mismatches"]),
                      len(check["differing"]), len(check["missing"])))
        for spec_id in sorted(check["verdicts"]):
            verdict = check["verdicts"][spec_id]
            if not verdict["mismatches"]:
                continue
            out.append("  * spec %d (`%s`) **fails**:" % (spec_id, verdict["path"]))
            for mismatch in verdict["mismatches"]:
                out.append("      * %s" % mismatch)
        for note in check["notes"]:
            out.append("  * note: %s" % note)
        for name, extra_problems in check["extra"]:
            out.append("  * `%s` (a source file the importer does not emit) **fails**:" % name)
            for problem in extra_problems:
                out.append("      * %s" % problem)
    out.append("")
    out.append("| spec | file | rules |")
    out.append("|---|---|---|")
    for spec_id in sorted(dsl_summary["files"]):
        rules = len([line for line in ladders.get(spec_id, "").splitlines() if line.startswith("when ")])
        out.append("| %d | `%s` | %d |" % (spec_id, os.path.basename(dsl_summary["files"][spec_id]), rules))
    out.append("")

    out.append("## Compiler cross-check (informational: the live rows are the authority)")
    out.append("")
    if differing:
        out.append("A fresh `compile_rotations.py` run differs on %d spec(s): %s."
                   % (len(differing), ", ".join(str(spec) for spec in differing)))
        out.append("The ladder follows the live rows; these are the specs the tool is expected to")
        out.append("regenerate if the compiler is ever re-imported over them.")
        out.append("")
        out.append("```")
        out.extend(drift_lines)
        out.append("```")
    else:
        out.append("A fresh `compile_rotations.py` run reproduces the live rows for every spec.")
    out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    sys.exit(main())
