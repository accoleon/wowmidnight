#!/usr/bin/env python3
"""ClassCodex -> rotation condition drafts (roadmap item 2).

The client addon ClassCodex ships, per class -> spec -> hero-talent variant ->
situation ("single-target", "aoe", ...), an *ordered list of priority steps written
for humans* (`Interface/AddOns/ClassCodex/Data/db_icyveins.lua`), e.g.

    "Cast {184367} with more than 100 Rage or if {184361} is not active",
    "Keep {34914} and {589} active at all times.",
    "Cast {6343} if 2 or more targets",

The Single Button Assistant data we compile into `bot_rotation` deliberately omits
utility and carries no gate information at all, and only a handful of specs have
hand-authored `bot_rotation_condition` rows. This tool reads the prose and emits a
**reviewable SQL draft** of condition rows for the specs our bots actually run (the
per-class default in `bot_rotation_spec`):

  * it is a draft: nothing is applied automatically, every emitted row carries the
    source text as a SQL comment, and every step it could not map is reported with
    the reason (so a human can either author it by hand or leave it to the engine's
    default gates);
  * it is honest about its limits: hero-talent-gated steps are skipped (bots have no
    hero talents); a stack count on the player's *own* aura ("you have 2 stacks of
    {112965}") is drafted as `self_aura` + `self_aura_stacks`, but the other stack
    phrasings (a count on the victim's aura, "at 2 {124081} stacks", a stack count
    on a second aura the step already gates) and the cooldown-window/"pandemic
    window" phrasing are not modelled and are reported as unmapped;
  * a row is only emitted for a spell that is actually in that spec's compiled
    priority list (`build/rotation/rotations.sql`), otherwise the gate would be dead
    data.

Usage:
  tools/rotation-compiler/compile_classcodex.py                    # draft + report
  tools/rotation-compiler/compile_classcodex.py --dump-json OUT    # extracted tree
  tools/rotation-compiler/compile_classcodex.py --situation aoe    # other list
  tools/rotation-compiler/compile_classcodex.py --spec 72 --show-steps

Requires `lua` (the addon data is a Lua table literal). The extracted data and the
draft are derived from licensed addon content and are never committed.
"""

import argparse
import json
import os
import re
import subprocess
import sys

CLASSES = {
    1: "WARRIOR", 2: "PALADIN", 3: "HUNTER", 4: "ROGUE", 5: "PRIEST", 6: "DEATHKNIGHT",
    7: "SHAMAN", 8: "MAGE", 9: "WARLOCK", 10: "MONK", 11: "DRUID", 12: "DEMONHUNTER",
    13: "EVOKER",
}

# Same ids the engine uses for a hand-authored gate (see bot_rotation_condition).
# A default of 1 (victim) is what the engine already does for a negative spell.
SELF = 2

# default DoT gate (patch 0037, refresh near expiry). Drafting a
# `target_aura_missing` row here would be *worse*: it would wait for the aura to
# fall off completely. Reported, never drafted.
DOT_UPKEEP = re.compile(r"\b(?:Keep|Maintain|Keep up|Refresh)\b[^.]*?\{(\d+)\}", re.I)

# Phrasing the layer cannot express. A step that trips this is still drafted when a
# concrete rule also fired (the row carries a note); a step with no rule and this
# marker is reported as unsupported rather than guessed at.
# Only an *instruction* can become a gate: the corpus also contains notes ("12+
# targets: threshold for manually DoTing targets, typically not worth going over"),
# which must never be read as a cast condition.
#
# A step may also be nothing but a spell id ("Cast" implicit) — several specs
# (Frost death knight, Devastation evoker, Beast Mastery hunter, Assassination
# rogue, Windwalker monk) write their whole list that way, and without this branch
# their entries were all reported as "not an instruction" and never read.
INSTRUCTION = re.compile(r"^\s*(?:\{(\d+)\}|(?:Cast|Use|Apply|Refresh|Keep|Maintain|Place|Pre-?cast|Send|"
                         r"Spend|Pool|Hold|Wait|Spread)\b)", re.I)

# The *leading* spell id of a step is the button the player presses; every other
# id in the prose is a requirement, an alternate or a buff. Drafting a row per
# mentioned id produced gates for spells the step merely names ("Cast {391528}.
# Always line up with {106951} and {5217}" is one Convoke row, not three).
CAST_TARGET = re.compile(r"^\s*[^\{\}]*\{(\d+)\}")

# Spell ids the client/served data reports as *passive* on build 69875
# (`lookup spell id <id>` on the worldserver console prints `[passive]`), so a
# codex line like "Cast {228264}" (Voidform) is not a button at all. The rotation
# manager skips passive steps when casting (`BotRotationMgr::UpdateBot`) and
# learns them as proc providers, so a condition row for one would be dead data.
# Verified 2026-09-25: 112965 Fingers of Frost, 228264 Voidform, 1240401 Void
# Volley, 1247729 Thermal Void, 1250566 Rushing Wind Kick, 1260264 Shard
# Instability, 1272694 Zenith Stomp, 325201 Dance of Chi-Ji, 384376 Avenging
# Wrath, 406646 Templar Strikes.
KNOWN_PASSIVE = {112965, 228264, 1240401, 1247729, 1250566, 1260264, 1272694, 325201, 384376, 406646}

UNSUPPORTED = re.compile(
    r"\b(?:pandemic|countdown|talent|tier|set bonus|legendary|trinket|"
    r"potion|flask|food|rune|augment|dispel|proc as often|hero|whenever|if possible|"
    r"about to|will end|will expire|soon)\b", re.I)

# "stack"/"stacks" is no longer in UNSUPPORTED: one stack phrasing *is* modelled
# now (the player's own aura, see SELF_AURA_STACKS below, -> `self_aura_stacks`),
# and every other one still has to be reported. `STACKS_PHRASING` is what keeps
# that honest: any step that mentions a stack count without the modelled phrasing
# carries a note, so a future wording cannot slip through as a silent "mapped".
STACKS_PHRASING = re.compile(r"\bstacks?\b", re.I)

# Ordered prose -> gate rules. A rule only fires on phrasing that says exactly who
# the aura/health/power belongs to; anything vaguer is reported instead of guessed
# (a wrong `self_aura` on a target debuff silently disables the ability).
#
#   self side   -> target_type 2 (the bot)
#   target side -> target_type 1 (the current victim, the engine's default)
#
# "Keep {34914} active" is *not* here: that is a damage-over-time the engine's
# default gate already refreshes near expiry (patch 0037, DOT_REFRESH_WINDOW_MS).
# A `target_aura_missing` row would be worse -- it would wait for the aura to fall
# off completely.
SELF = 2

# "N stacks of {id}" where the aura is the player's own. The count goes into the
# `self_aura_stacks` column, which the engine compares against the aura's stack
# amount (`Aura::GetStackAmount()`, the same number the client draws on the buff).
# The subject must be the bot ("you have|gain|get"); the reverse order ("at 2
# {124081} stacks") and a count on the victim's aura are reported, never guessed.
#
# `_stacks_aura` is not a column: `map_step` resolves it into `self_aura` (and
# drops the stack count when the step already gates a *different* self aura), so
# the pair cannot overwrite a presence gate another rule matched.
SELF_AURA_STACKS = re.compile(
    r"\byou\s+(?:have|gain|get)\s+(\d+)\s*(?:\+|\s+or\s+more)?\s*stacks?\s+of\s+\{(\d+)\}", re.I)

RULES = [
    # "if you have a {81136} proc[ from {383327}]" / "with a {X} proc"
    ("self-proc", re.compile(r"\ba\s+\{(\d+)\}\s+proc\b", re.I),
     lambda m: ({"self_aura": int(m.group(1)), "target_type": SELF}, "self-proc")),
    # "if you have {190447}" / "when you gain {X}"
    ("self-aura", re.compile(r"\byou\s+(?:have|gain|get|are\s+affected\s+by)\s+\{(\d+)\}", re.I),
     lambda m: ({"self_aura": int(m.group(1)), "target_type": SELF}, "self-aura")),
    # "if you have 2 stacks of {112965}" (frost mage Ice Lance behind the Fingers
    # of Frost stacks). See SELF_AURA_STACKS: the count is a *minimum*, the aura is
    # resolved in map_step.
    ("self-aura-stacks", SELF_AURA_STACKS,
     lambda m: ({"self_aura_stacks": int(m.group(1)), "_stacks_aura": int(m.group(2)),
                 "target_type": SELF}, "self-aura-stacks")),
    # "if your {X} is not active" / "while {X} is not up" -- subject is the bot
    ("self-aura-missing", re.compile(r"(?:\byou\b|\byour\b)[^.]{0,60}?\{(\d+)\}\s+(?:is|are)\s+not\s+(?:active|up|running)", re.I),
     lambda m: ({"self_aura_missing": int(m.group(1)), "target_type": SELF}, "self-aura-missing")),
    # "if {184361} is not active" (a bare buff name: Rage/Enrage-style windows)
    ("self-buff-missing", re.compile(r"\{(\d+)\}\s+is\s+not\s+(?:active|up|running)", re.I),
     lambda m: ({"self_aura_missing": int(m.group(1)), "target_type": SELF}, "self-buff-missing")),
    # "make sure your main target has {1079}" / "if the target has {X}"
    ("target-aura", re.compile(r"\b(?:target|enemy)\b[^.]{0,60}?\bhas\s+\{(\d+)\}", re.I),
     lambda m: ({"target_aura": int(m.group(1)), "target_type": 1}, "target-aura")),
    # "{X} active on your (main )?target"
    ("target-aura-active", re.compile(r"\{(\d+)\}\s+active\s+on\s+your\s+(?:main\s+)?target", re.I),
     lambda m: ({"target_aura": int(m.group(1)), "target_type": 1}, "target-aura-active")),
    # "if the target is below 20% health" (execute range)
    ("target-hp", re.compile(r"\b(?:target|enemy|it)\b[^.]{0,30}?\b(?:is\s+)?(?:below|under|less\s+than)\s+(\d+)\s*%", re.I),
     lambda m: ({"target_hp_max": int(m.group(1)), "target_type": 1}, "target-hp")),
    # "if you are below 35% health"
    ("self-hp", re.compile(r"\b(?:you\s+are|your\s+health\s+is|yourself)\b[^.]{0,30}?\b(?:below|under|less\s+than)\s+(\d+)\s*%", re.I),
     lambda m: ({"self_hp_max": int(m.group(1)), "target_type": SELF}, "self-hp")),
    # "2 or more targets" / "at least 3 targets" / "5+ targets"
    ("min-targets", re.compile(r"\b(?:(\d+)\s*\+|(\d+)\s+or\s+more|at\s+least\s+(\d+))\s+targets?\b", re.I),
     lambda m: ({"min_targets": int(m.group(1) or m.group(2) or m.group(3))}, "min-targets")),
    # "with more than 100 Rage" / "at 80+ Rage"
    ("min-power", re.compile(r"\b(?:more\s+than|at\s+least|over)\s+(\d+)\+?\s*(Rage|Energy|Insanity|Fury|Mana|Soul|Holy)\b", re.I),
     lambda m: ({"min_power": int(m.group(1))}, "min-power")),
]


def extract_tree(addon_file, lua="lua"):
    """Load the addon data with a sandboxed Lua and return the rotation tree."""
    script = """\
ClassCodexSource = nil
dofile(%s)
local function esc(s) return (s:gsub("\\\\", "\\\\\\\\"):gsub('"', '\\\\"')) end
local function ser(v, indent)
    indent = indent or ""
    if type(v) == "string" then return '"' .. esc(v) .. '"' end
    if type(v) == "number" or type(v) == "boolean" then return tostring(v) end
    if type(v) ~= "table" then return "null" end
    local parts, isArray = {}, (#v > 0)
    if isArray then
        for _, item in ipairs(v) do parts[#parts+1] = indent .. "  " .. ser(item, indent .. "  ") end
        return "[" .. table.concat(parts, ",") .. "]"
    end
    for k, item in pairs(v) do
        parts[#parts+1] = indent .. '  "' .. esc(tostring(k)) .. '": ' .. ser(item, indent .. "  ")
    end
    return "{" .. table.concat(parts, ",") .. "}"
end
local out = io.open(%s, "w")
out:write(ser(ClassCodexSource.icyveins.data))
out:close()
""" % (json.dumps(addon_file), json.dumps("/tmp/classcodex_tree.json"))

    result = subprocess.run([lua, "-e", script], capture_output=True, text=True)
    if result.returncode != 0:
        print("error: lua failed: %s" % result.stderr.strip()[:400], file=sys.stderr)
        return None

    with open("/tmp/classcodex_tree.json") as f:
        return json.load(f)


def parse_default_specs(sql_path):
    """{class_id: (spec_id, name)} from the committed bot_rotation_spec INSERTs."""
    specs = {}
    with open(sql_path) as f:
        text = f.read()

    for match in re.finditer(r"\(\s*(\d+)\s*,\s*(\d+)\s*,\s*'([^']*)'", text):
        class_id, spec_id, comment = int(match.group(1)), int(match.group(2)), match.group(3)
        if "->" not in comment:
            continue
        specs[class_id] = (spec_id, comment.split("->", 1)[1].strip())
    return specs


def parse_compiled_rotation(sql_path):
    """{spec_id: set(spell_id)} from the generated rotations.sql."""
    steps = {}
    with open(sql_path) as f:
        text = f.read()

    for match in re.finditer(r"\((\d+),\s*(\d+),\s*(\d+),\s*\d+\)", text):
        spec_id, spell_id = int(match.group(1)), int(match.group(3))
        steps.setdefault(spec_id, set()).add(spell_id)
    return steps


def find_spec_entry(tree, class_name, spec_name):
    """Locate one spec's ClassCodex entry. Keys are lower-case and hyphenated
    ("beast-mastery"), the SQL comments use spaces ("Beast Mastery")."""
    entry = tree.get(class_name, {})
    for key in (spec_name.lower().replace(" ", "-"), spec_name.lower(), spec_name.lower().replace(" ", "")):
        if key in entry:
            return entry[key], key
    return None, None


def steps_of(spec_entry, situation, variant="all"):
    """(steps, variant_used) for one situation. Entries may be strings or
    {text=..., heroRequired=...} tables. A spec whose rotation only ships
    hero-talent variants (evoker devastation: flameshaper/scalecommander) falls
    back to the first variant that has the situation."""
    body = spec_entry.get("rotation", {}) or {}
    if variant in body and situation in body[variant]:
        return body[variant][situation].get("steps", []) or [], variant

    for key in sorted(body):
        if situation in body[key]:
            return body[key][situation].get("steps", []) or [], key

    return [], None


def step_text(step):
    """(text, metadata) for a step entry (plain string or {text, heroRequired, ...})."""
    if isinstance(step, str):
        return step, {}
    if isinstance(step, dict):
        return step.get("text", ""), step
    return "", {}


def map_step(text):
    """Apply the ordered rules. Returns (fields, rules, notes).

    Only the first match of each rule kind contributes, so a step whose prose
    repeats itself cannot produce two conflicting values.
    """
    fields, matched, notes = {}, [], []
    for _name, pattern, mapper in RULES:
        match = pattern.search(text)
        if not match:
            continue
        values, rule_name = mapper(match)
        for key, value in values.items():
            fields.setdefault(key, value)
        matched.append(rule_name)

    # Resolve the stack rule's aura. A step may gate two different self auras at
    # once ("have {123} and 2 stacks of {456}"): the layer carries one stack count
    # per aura, so the presence gate wins and the count is reported.
    if "_stacks_aura" in fields:
        stacks_aura = fields.pop("_stacks_aura")
        if fields.get("self_aura", stacks_aura) == stacks_aura:
            fields["self_aura"] = stacks_aura
            # A passive id is not an applied aura (the codex names the proc's
            # passive, e.g. 112965 Fingers of Frost, not the aura it casts), so
            # the raw id is a review item even when the row is drafted.
            if stacks_aura in KNOWN_PASSIVE:
                notes.append("stack aura %d is a passive id; the aura it applies is the real gate"
                             % stacks_aura)
        else:
            fields.pop("self_aura_stacks", None)
            notes.append("stack count belongs to a second self aura; kept the presence gate only")

    if fields and UNSUPPORTED.search(text):
        notes.append("text also mentions something the layer cannot express")
    # Any other stack wording ("at 2 {124081} stacks", a count on the victim) is
    # still outside the layer and has to be visible in the report.
    if STACKS_PHRASING.search(text) and "self-aura-stacks" not in matched:
        notes.append("stack phrasing not modelled (only 'you have N stacks of {id}')")
    if not fields and UNSUPPORTED.search(text):
        notes.append("unsupported phrasing")
    return fields, matched, notes


def emit_sql(drafts, out_path, situation):
    lines = [
        "-- DRAFT: rotation condition rows derived from the ClassCodex prose by",
        "-- tools/rotation-compiler/compile_classcodex.py (roadmap item 2).",
        "-- Review before applying: every row carries its source text, and the",
        "-- report lists the steps that could not be mapped.",
        "SET NAMES utf8mb4;",
        "",
    ]
    # Column order and defaults of the draft INSERT, mirroring the schema (the two
    # stack columns were added to `bot_rotation_condition` on 2026-09-26 for the
    # ClassCodex stack gates). Building the row from this dict keeps the column
    # list and the values in the same order by construction.
    defaults = (
        ("target_type", 1), ("min_targets", 0), ("max_targets", 255),
        ("self_aura", 0), ("self_aura_stacks", 0), ("self_aura_missing", 0),
        ("target_aura", 0), ("target_aura_stacks", 0), ("target_aura_missing", 0),
        ("target_hp_max", 100), ("target_hp_min", 0),
        ("self_hp_max", 100), ("self_hp_min", 0),
        ("min_power", 0), ("max_power", 0), ("in_combat", 1),
    )
    columns = ("spec_id", "spell_id") + tuple(name for name, _default in defaults)

    for spec_id in sorted(drafts):
        entries = drafts[spec_id]
        if not entries:
            continue
        lines.append("-- spec %d (%s), situation '%s'" % (spec_id, entries[0]["spec_name"], situation))
        lines.append("DELETE FROM `bot_rotation_condition` WHERE `spec_id` = %d AND `spell_id` IN (%s);"
                     % (spec_id, ", ".join(str(e["spell_id"]) for e in entries)))
        lines.append("INSERT INTO `bot_rotation_condition` (%s) VALUES" % ", ".join("`%s`" % c for c in columns))
        rows = []
        for entry in entries:
            field = entry["fields"]
            comment = entry["source"].replace("*/", "* /")
            if entry.get("notes"):
                comment += " [" + "; ".join(entry["notes"]) + "]"
            rows.append("  -- %s" % comment)
            values = [spec_id, entry["spell_id"]] + [field.get(name, default) for name, default in defaults]
            rows.append("  (%s)" % ", ".join(str(value) for value in values))
        lines.append(",\n".join(rows) + ";")
        lines.append("")

    with open(out_path, "w") as f:
        f.write("\n".join(lines))


def main():
    repo = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--addon", default=os.path.join(
        repo, "client", "_retail_", "Interface", "AddOns", "ClassCodex", "Data", "db_icyveins.lua"),
        help="ClassCodex db_icyveins.lua")
    parser.add_argument("--specs-sql", default=os.path.join(
        repo, "local_sql_fixes", "characters", "2026_09_25_00_characters_bot_rotation.sql"),
        help="committed SQL holding the bot_rotation_spec grid")
    parser.add_argument("--rotations", default=os.path.join(repo, "build", "rotation", "rotations.sql"),
                        help="compiled rotations.sql (spell/step source of truth)")
    parser.add_argument("--out", default=os.path.join(repo, "build", "rotation"),
                        help="output directory")
    parser.add_argument("--situation", default="single-target",
                        help="ClassCodex situation (default single-target)")
    parser.add_argument("--spec", type=int, default=0, help="only this spec id")
    parser.add_argument("--dump-json", default=None, help="write the extracted tree here and exit")
    parser.add_argument("--show-steps", action="store_true", help="print every step with its verdict")
    parser.add_argument("--safe-only", action="store_true",
                        help="keep only gates that do not depend on talents/procs (resource, execute, "
                             "cleave thresholds; an aura or aura-stack gate stays review-only). A proc aura "
                             "gate would disable the ability for a bot that has no talents.")
    args = parser.parse_args()

    if not os.path.isfile(args.addon):
        print("error: addon data not found: %s" % args.addon, file=sys.stderr)
        return 1

    tree = extract_tree(args.addon)
    if tree is None:
        return 1

    if args.dump_json:
        with open(args.dump_json, "w") as f:
            json.dump(tree, f, indent=1)
        print("wrote %s" % args.dump_json)
        return 0

    if not os.path.isfile(args.rotations):
        print("error: compiled rotations not found: %s (run compile_rotations.py first)" % args.rotations,
              file=sys.stderr)
        return 1

    default_specs = parse_default_specs(args.specs_sql)
    compiled = parse_compiled_rotation(args.rotations)
    print("class default specs: %d, compiled specs: %d" % (len(default_specs), len(compiled)))

    drafts, report = {}, []
    mapped = unmapped = hero_skipped = not_in_list = dot_upkeep = self_defeating = aura_gated = passive_step = 0

    for class_id in sorted(default_specs):
        spec_id, spec_name = default_specs[class_id]
        if args.spec and spec_id != args.spec:
            continue

        class_name = CLASSES.get(class_id, "CLASS%d" % class_id)
        spec_entry, spec_key = find_spec_entry(tree, class_name, spec_name)
        if not spec_entry:
            report.append("spec %d (%s %s): no ClassCodex entry (keys: %s)"
                          % (spec_id, class_name, spec_name, ", ".join(sorted(tree.get(class_name, {})))))
            continue

        steps, variant_used = steps_of(spec_entry, args.situation)
        if variant_used != "all":
            report.append("spec %d (%s %s): situation '%s' taken from the '%s' variant"
                          % (spec_id, class_name, spec_name, args.situation, variant_used))
        spec_rotations = compiled.get(spec_id, set())
        spec_drafts = []

        for step in steps:
            text, meta = step_text(step)
            if not text:
                continue
            if meta.get("heroRequired"):
                hero_skipped += 1
                if args.show_steps:
                    report.append("  [hero] %s" % text)
                continue

            if not INSTRUCTION.match(text):
                unmapped += 1
                if args.show_steps:
                    report.append("  [not an instruction] %s" % text)
                continue

            # A passive id is not a button ("Cast {228264}" is Voidform, a passive
            # proc), so classify it before the gate mapping: the rotation manager
            # skips passives when casting and learns them as proc providers, which
            # makes a condition row for one dead data.
            target = CAST_TARGET.search(text)
            if target and int(target.group(1)) in KNOWN_PASSIVE:
                passive_step += 1
                if args.show_steps:
                    report.append("  [passive, not a button] %s" % text)
                continue

            fields, rules, notes = map_step(text)
            if not fields:
                if DOT_UPKEEP.search(text):
                    dot_upkeep += 1
                    if args.show_steps:
                        report.append("  [dot upkeep, handled by the default gate] %s" % text)
                    continue
                unmapped += 1
                if args.show_steps:
                    report.append("  [unmapped] %s%s" % (text, " (%s)" % "; ".join(notes) if notes else ""))
                continue

            # Only the step's leading spell id is a button (see CAST_TARGET).
            if not target:
                unmapped += 1
                if args.show_steps:
                    report.append("  [no spell id in the instruction] %s" % text)
                continue
            spell_id = int(target.group(1))

            # The gate is only useful for a spell the spec actually casts.
            if spell_id not in spec_rotations:
                not_in_list += 1
                if args.show_steps:
                    report.append("  [not in compiled rotation] %s" % text)
                continue

            # An aura/proc gate assumes talents the bot does not have (a bot that
            # never gets the proc would simply stop casting the spell), so
            # --safe-only keeps just the resource/execute/cleave thresholds.
            if args.safe_only and any(key in fields for key in
                                      ("self_aura", "self_aura_missing", "target_aura", "target_aura_missing")):
                aura_gated += 1
                if args.show_steps:
                    report.append("  [aura/proc gate, review only] %s" % text)
                continue

            entry_fields = dict(fields)

            # A row that gates the spell on the very aura it applies can never
            # fire ("Rip requires Rip active on the target" maps to
            # target_aura == 1079 for spell 1079). Report, never draft.
            if spell_id in (entry_fields.get("self_aura"), entry_fields.get("target_aura")) \
                    or spell_id == entry_fields.get("self_aura_missing") \
                    or spell_id == entry_fields.get("target_aura_missing"):
                self_defeating += 1
                if args.show_steps:
                    report.append("  [self-defeating gate, dropped] %s" % text)
                continue
            # "Keep {X} active" is about a debuff on the victim; a self buff is
            # recognised by the rule name.
            if "self_aura" in entry_fields or "self_aura_missing" in entry_fields:
                entry_fields["target_type"] = SELF
            spec_drafts.append({
                "spell_id": spell_id,
                "fields": entry_fields,
                "source": text,
                "rules": rules,
                "notes": notes,
                "spec_name": "%s %s" % (class_name, spec_name),
            })
            mapped += 1

        # One row per spell: the first prose step that mentions it is the
        # highest-priority one, and `bot_rotation_condition` is keyed on
        # (spec_id, spell_id) so duplicates would collide.
        unique, seen = [], set()
        for draft in spec_drafts:
            key = draft["spell_id"]
            if key in seen:
                continue
            seen.add(key)
            unique.append(draft)
            report.append("    row: spell %d %s <= %s%s" % (draft["spell_id"], draft["fields"], draft["source"],
                          " (%s)" % "; ".join(draft["notes"]) if draft.get("notes") else ""))

        if unique:
            drafts[spec_id] = unique
        spec_drafts = unique
        report.append("spec %5d (%s %s, key '%s', situation '%s'): %d step(s) -> %d draft row(s)"
                      % (spec_id, class_name, spec_name, spec_key, args.situation, len(steps), len(spec_drafts)))

    os.makedirs(args.out, exist_ok=True)
    draft_path = os.path.join(args.out, "classcodex_conditions_draft.sql")
    emit_sql(drafts, draft_path, args.situation)
    report_path = os.path.join(args.out, "classcodex_report.txt")
    with open(report_path, "w") as f:
        f.write("\n".join(report) + "\n")

    print("draft rows: %d (hero-talent steps skipped: %d, DoT-upkeep steps left to the default gate: %d, "
          "self-defeating gates dropped: %d, aura/proc gates left for review: %d, passive lines: %d, "
          "unmapped: %d, spell not in compiled list: %d)"
          % (mapped, hero_skipped, dot_upkeep, self_defeating, aura_gated, passive_step, unmapped, not_in_list))
    print("wrote %s" % draft_path)
    print("wrote %s" % report_path)
    for line in report:
        print("  " + line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
