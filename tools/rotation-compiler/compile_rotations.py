#!/usr/bin/env python3
"""Compile Blizzard's Single Button Assistant data into bot rotation SQL.

The client ships three DB2 files describing the per-specialization priority
list behind the Single Button Assistant:

  AssistedCombat.db2       specialization id -> root rotation node id
  AssistedCombatStep.db2   root node id -> (spell id, position)
  AssistedCombatRule.db2   condition trees attached to a step (not consumed
                           here; the hand-authored condition layer in
                           `bot_rotation_condition` replaces it)

This tool reads the first two and emits an ordered, de-duplicated spell list per
specialization into `bot_rotation`:

  (spec_id, step_index, spell_id)

The output is *local* data derived from the game client and must not be
committed (see local_sql_fixes/characters/2026_09_25_00_characters_bot_rotation.sql).
Only the compiler itself is part of the repository.

Usage:
    compile_rotations.py [--dbc DIR] [--out DIR] [--sql] [--json]

Defaults: --dbc <repo>/data/dbc/enUS, --out <repo>/build/rotation
"""

import argparse
import json
import os
import sys

# The client-data reader lives in dev-tools/wowdb2 (roadmap item 51): one
# implementation, whose layouts are generated from TrinityCore's own
# DB2Metadata.h/DB2LoadInfo.h and validated against every file it opens.
_REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(_REPO, "dev-tools", "wowdb2"))

from wowdb2 import open_table  # noqa: E402

# --- SBA -> rotation steps ---------------------------------------------------

# A specialization cannot be chosen before level 10, so any spell that is not a
# baseline class ability is floored at this level. (Talent-tree abilities are
# additionally gated by talent points, which the compiler cannot model; see the
# README.)
SPEC_UNLOCK_LEVEL = 10

# `bot_rotation.spec_id` base for the pre-specialization class baseline. Real
# ChrSpecialization ids are in the low thousands, so this cannot collide.
BASELINE_SPEC_BASE = 100000

# Curated pre-spec (level < 10) damage rotations, per class id, in cast
# priority order. These cover the auto-learned abilities the Single Button
# Assistant lists do not include (e.g. warrior Charge). Everything else the
# class/SBA data provides below SPEC_UNLOCK_LEVEL is appended automatically by
# `build_baseline_rotations`, so only the missing/odd abilities need to be
# listed here. Utility (taunts, interrupts, defensives, heals) is deliberately
# left out: the baseline should kill things, not spam cooldowns.
BASELINE_ROTATIONS = {
    # Victory Rush first: its gate (the Victorious aura from a killing blow) is
    # closed almost all of the time, so an early slot costs nothing and the step
    # is actually reached when the window opens - the same placement rule as the
    # utility layer (the engine casts the first passing step).
    1:  [34428, 100],           # warrior: Victory Rush, Charge (SBA adds Shield Slam, Slam)
    2:  [],                     # paladin: Crusader Strike, Shield of the Righteous (SBA)
    3:  [75],                   # hunter: Auto Shot (no auto-learned low-level shot)
    4:  [],                     # rogue: builder + Ambush (SBA)
    5:  [],                     # priest: Smite (SBA)
    6:  [49576],                # death knight: Death Grip (SBA adds D&D, strike, Coil)
    7:  [73899],                # shaman: Primal Strike (SBA adds Lightning Bolt, Shield)
    8:  [319836],               # mage: Fire Blast (SBA adds Frostbolt, Arcane Explosion)
    9:  [],                     # warlock: Shadow Bolt (SBA)
    10: [],                     # monk: Tiger Palm, Blackout Kick (SBA)
    11: [],                     # druid: cat builders/finisher (SBA)
    12: [],                     # demon hunter: no low-level auto damage ability
    13: [],                     # evoker: initial specialization list is used
}

# Spells that must never enter a baseline rotation even if the data lists them
# (pet summons, passive drivers, buffs handled by the condition layer, ...).
BASELINE_EXCLUDE = {688}

# Utility abilities the Single Button Assistant deliberately omits (it is a damage
# priority list): one interrupt and one defensive per class, with the health
# percent below which the defensive is worth using (`defensive_hp`).
#
# Placement matters: the engine casts the *first* step whose gates pass, so the
# interrupt goes at the top (its `target_casting` gate is closed unless the victim
# is casting something interruptible, so it costs nothing the rest of the time)
# and the defensive right behind it -- a defensive parked at the bottom of the
# list would never be reached while any filler above was castable. Both are
# injected into every specialization of the class; the pre-spec baseline is left
# alone (a level-1..9 bot would then use an ability that unlocks far later).
# Spec/talent restrictions (a Fury ability on an Arms warrior) are deliberately
# not modelled, the same limitation the SBA data itself has.
#
# Ids verified against this build with `lookup spell id <id>` on the worldserver
# console (name) and cross-checked against SkillLineAbility.db2 (class) and
# SpellLevels.db2 (unlock level). Warlock has no bot interrupt: Spell Lock
# (19647) and Axe Toss (89766) belong to the pet, and bots do not manage pets.
CLASS_UTILITY = {
    1:  {"interrupt": 6552,   "defensive": 184364, "defensive_hp": 35},  # warrior: Pummel / Enraged Regeneration
    2:  {"interrupt": 96231,  "defensive": 498,    "defensive_hp": 35},  # paladin: Rebuke / Divine Protection
    3:  {"interrupt": 147362, "defensive": 109304, "defensive_hp": 45},  # hunter: Counter Shot / Exhilaration
    4:  {"interrupt": 1766,   "defensive": 5277,   "defensive_hp": 35},  # rogue: Kick / Evasion
    5:  {"interrupt": 15487,  "defensive": 19236,  "defensive_hp": 35},  # priest: Silence / Desperate Prayer
    6:  {"interrupt": 47528,  "defensive": 48792,  "defensive_hp": 35},  # death knight: Mind Freeze / Icebound Fortitude
    7:  {"interrupt": 57994,  "defensive": 108271, "defensive_hp": 35},  # shaman: Wind Shear / Astral Shift
    8:  {"interrupt": 2139,   "defensive": 45438,  "defensive_hp": 25},  # mage: Counterspell / Ice Block
    9:  {"interrupt": None,   "defensive": 104773, "defensive_hp": 35},  # warlock: (pet interrupt) / Unending Resolve
    10: {"interrupt": 116705, "defensive": 115203, "defensive_hp": 35},  # monk: Spear Hand Strike / Fortifying Brew
    11: {"interrupt": 106839, "defensive": 22812,  "defensive_hp": 35},  # druid: Skull Bash / Barkskin
    12: {"interrupt": 183752, "defensive": 198589, "defensive_hp": 35},  # demon hunter: Disrupt / Blur
    13: {"interrupt": 351338, "defensive": 363916, "defensive_hp": 35},  # evoker: Quell / Obsidian Scales
}


def _spell_levels(dbc_dir):
    """spell_id -> max(BaseLevel, SpellLevel) from SpellLevels.db2.

    Each SpellLevels row's parent lookup supplies the spell id (the file does
    not store it); see `wowdb2 fields SpellLevels`.
    """
    levels = {}
    db2 = open_table("SpellLevels", directory=dbc_dir)
    for record in db2.records:
        spell = record.parent_id
        if spell is None:
            continue
        levels[spell] = max(record.get("BaseLevel"), record.get("SpellLevel"))
    return levels


def _auto_class_spells(dbc_dir):
    """class mask -> set of spells the class learns automatically (SkillLineAbility
    AcquireMethod AutomaticSkillRank / AutomaticCharLevel / LearnedOrAutomatic)."""
    auto = {}
    db2 = open_table("SkillLineAbility", directory=dbc_dir)
    for record in db2.records:
        class_mask = record.get("ClassMask")
        acquire = record.get("AcquireMethod")
        if not class_mask or acquire not in (1, 2, 4):
            continue
        auto.setdefault(class_mask, set()).add(record.get("Spell"))
    return auto


def _spec_classes(dbc_dir):
    """spec id -> class id from ChrSpecialization.db2."""
    classes = {}
    db2 = open_table("ChrSpecialization", directory=dbc_dir)
    for record in db2.records:
        classes[record.id] = record.get("ClassID")
    return classes


def compute_min_levels(dbc_dir, rotations):
    """(spec_id, spell_id) -> character level at which the spell unlocks."""
    levels = _spell_levels(dbc_dir)
    auto = _auto_class_spells(dbc_dir)
    spec_class = _spec_classes(dbc_dir)

    result = {}
    for spec, spells in rotations.items():
        class_id = spec_class.get(spec, 0)
        class_bit = (1 << (class_id - 1)) if class_id else 0
        for spell in spells:
            base = levels.get(spell, 0)
            if class_bit and spell in auto.get(class_bit, set()):
                minimum = base
            else:
                minimum = max(base, SPEC_UNLOCK_LEVEL)
            result[(spec, spell)] = max(1, minimum)
    return result


# Per-spec priority overrides, applied to the SBA order.
#
# The SBA list is a *damage* priority list, and the runtime casts the FIRST step
# whose gates pass - so a step the hand-authored condition layer gates tightly (an
# execute window, a proc) is nearly unreachable when the SBA list buries it behind
# fillers that are ready almost every tick. ClassCodex's own lists put those steps
# first for exactly the same reason. Verified live: shadow's Shadow Word: Death
# (32379, gated at target_hp_max = 20 by the hand-authored layer) never fired while
# it sat at index 13, and fired as soon as it was moved to index 0.
PRIORITY_OVERRIDES = {
    258: [32379],  # shadow priest: Shadow Word: Death (execute below 20%)
    64: [30455],   # frost mage: Ice Lance (the Fingers-of-Frost stack consumer -
    262: [470057, 470411],  # elemental: the Voltaic Blaze pair (roadmap item 2, stage A). The
                              # elemental list ships the Flame Shock button (470411) at index 7,
                              # behind the imbues, and Voltaic Blaze not at all - the SBA data's
                              # root 61 omits 470057 (see CLASSDEX_EXTRA_STEPS). Measured before
                              # this entry: 13 casts of the Flametongue imbue (318038) and *zero*
                              # of 470411 in one engagement, i.e. the pair was dead data.
    263: [470057, 470411],  # enhancement: Voltaic Blaze (the Flame Shock remaining-time window)
                              # and the Flame Shock button it refreshes. Neither is reachable where
                              # Blizzard's list puts them (15 and 11, behind fillers/imbues), and a
                              # timer gate is only *evaluated* while the steps above it fail.
                   # a proc consumer that sits behind the fillers in Blizzard's list
                   # is never reached; its stack gate is what makes it safe early)
}

# Steps ClassCodex's priority lists name that the Single Button Assistant list
# does not ship, reviewed one by one and inserted where the codex puts them:
# `(spell, anchor)` inserts the spell immediately *before* `anchor` in that spec's
# compiled list (an anchor the spec does not have appends it instead).
#
# Kept deliberately tiny, because the failure mode of a wrong entry is worse than
# a missing one. A step that depends on a talent or a proc the bot cannot have
# either *silences* an ability (a `self_aura` gate the bot never satisfies) or
# wastes every GCD (a talent spell pressed without its talent). What survives that
# review is the pair below, and only because the engine itself refuses them
# outside the state they belong to *and* the codex lists them as the same button
# the spec already has:
#
#   havoc demon hunter: "Cast {210152} / {188499}"      (Death Sweep / Blade Dance)
#                       "Cast {201427} / {344862}"      (Annihilation / Chaos Strike)
# The client swaps the button while the demon is in Metamorphosis, so the base
# forms stay in the list behind them. Their condition rows (a gate on the
# Metamorphosis aura) live in
# local_sql_fixes/characters/2026_09_25_04_characters_bot_rotation_codex.sql.
#
#   * elemental shaman "Cast {470057} when {188389} Flame Shock has 6 seconds or
#     less remaining" (roadmap item 2, stage A): the codex's elemental
#     single-target list is where the timer prose lives, but Blizzard's elemental
#     SBA list (root 61) does not ship 470057 at all, while it *does* ship the
#     Flame Shock button (470411) - so `(470057, 470411)` inserts Voltaic Blaze
#     directly in front of the button it upgrades, and `PRIORITY_OVERRIDES[262]`
#     lifts both to the front (the pair's own timer row is only *evaluated* while
#     everything above it fails, and the Flametongue imbue at index 2 never does).
#     Its two condition rows are the branch migration
#     sql/updates/characters/master/2026_09_29_92_characters_bot_rotation_elemental_voltaic_blaze.sql.
#
#   * frost mage "Cast {199786} Glacial Spike" (roadmap item 2, stage C): the
#     codex's frost list names it, its gate is "5 Icicles", and the client's
#     frost SBA list (root 85) does not ship it at all - so `(199786, 116)`
#     inserts it directly in front of the Frostbolt button it upgrades, which is
#     where a spend of the five the chain holds belongs (the icicles *are* the
#     Frostbolt button: 1222865 swaps it while they are up). Its condition row
#     (on 1222865, the transform) is the branch migration
#     sql/updates/characters/master/2026_09_29_94_characters_bot_rotation_glacial_spike.sql,
#     and the icicle chain the gate observes is server-side again
#     (`spell_mage.cpp`'s Icicles / Glacial Spike / Shatter scripts, bound by
#     sql/updates/world/master/2026_09_30_00_world_frost_spell_script_bindings.sql):
#     with no script at all there is nothing to stack 205473, so the gate would
#     never open.
#
# Reviewed and *not* carried (stated here so the next reviewer does not redo it):
#   * frost mage Frostfire Bolt (431044), windwalker Slicing Winds (433082),
#     affliction Drain Soul (198590): the codex names them, but its own gate for
#     each is a stack count ("12 or more stacks") or nothing at all. Appending
#     one makes it dead data behind an always-ready filler, and putting it first
#     replaces a working filler with a talent the bot does not have.
#   * "Cast {232670}" (affliction): 232670 is the modern id of the Shadow Bolt the
#     list already carries as 686 (`lookup spell id` names both "Shadow Bolt").
CLASSDEX_EXTRA_STEPS = {
    577: [(210152, 188499),   # Death Sweep  -> in front of Blade Dance
          (201427, 162794)],  # Annihilation -> in front of Chaos Strike
    262: [(470057, 470411)],  # Voltaic Blaze -> in front of the Flame Shock button it upgrades
    64:  [(199786, 116)],     # Glacial Spike -> in front of Frostbolt, the button the five Icicles upgrade
}

# The healer's heal priority lists (roadmap item 96, the item's rank-1
# recommendation: "a healer that heals the party, tank-first, its list authored
# in SQL").
#
# They have to be injected here and not taken from the SBA data, because that
# data **ships no heal button at all**: `AssistedCombat*` is Blizzard's *damage*
# rotation, so a healer specialization's compiled list is its damage list (holy
# priest 257 = Silence, Desperate Prayer, Fortitude, Shadow Word: Pain, Holy Nova,
# Holy Word: Chastise, Smite) and no bot of any spec could heal a party member
# before this. Every id below was reviewed against the client's own data
# (`dev-tools/wowdb2`: the spell's name from SpellName and a SPELL_EFFECT_HEAL /
# SPELL_AURA_PERIODIC_HEAL effect from SpellEffect) - the same bar the utility
# steps above were held to.
#
# The order is the *priority*: instant and cheap first (Renew, Riptide, the HoTs),
# the slow expensive button behind them. The band that makes each step mean
# something is not here - it is the condition row in
# local_sql_fixes/characters/2026_09_27_00_characters_bot_rotation_healer.sql
# (`target_type = 3` + `target_hp_max` + `target_aura_missing`), which the world
# server loads. The step and its row are one unit: a step without a row would be
# cast on the bot itself (`target_type` defaults to self for a positive spell),
# and a row without a step is dead data.
#
# They sit at the front of the list, ahead of the damage fillers: the runtime
# casts the first step whose gates pass, so a heal parked behind an always-ready
# damage button would never be evaluated while the bot had something to hit -
# a healer that DPSes through a dying tank. They are inserted *before*
# `apply_utility`, so the class interrupt and the self-defensive still outrank a
# heal (the reference's own ordering: emergency > heal > damage).
HEALER_STEPS = {
    257: [139, 33076, 2061],           # holy priest: Renew, Prayer of Mending, Flash Heal
    256: [17, 139, 2061],              # discipline priest: Power Word: Shield, Renew, Flash Heal
    65:  [633, 20473, 85673, 19750, 82326],  # holy paladin: Lay on Hands, Holy Shock, Word of Glory, Flash of Light, Holy Light
    264: [61295, 8004],                # restoration shaman: Riptide, Healing Surge
    105: [774, 33763, 8936, 18562],    # restoration druid: Rejuvenation, Lifebloom, Regrowth, Swiftmend
    270: [116849, 115151, 124682, 116670],  # mistweaver monk: Life Cocoon, Renewing Mist, Enveloping Mist, Vivify
    1468: [366155, 360995],            # preservation evoker: Reversion, Verdant Embrace
}
# The paladin list follows the spec's own guidance (Icy Veins, *Holy Paladin
# Healing Easy Mode*, 12.1): Holy Shock is the spec's signature instant spot heal
# ("on cooldown", which a bot reads as "the next member below the band whose Holy
# Shock is ready"), Word of Glory is the Holy Power spender, Flash of Light and
# Holy Light are the cast-time fillers (fast/expensive first, slow/efficient
# behind), Beacon of Light is the tank maintenance buff, and Lay on Hands is the
# 10-minute emergency. Ids verified against this build (`dev-tools/wowdb2`
# SpellName + SpellEffect): 633 Lay on Hands (HEAL_MECHANICAL/HEAL_MAX_HEALTH),
# 20473 Holy Shock (HEAL_PCT), 85673 Word of Glory, 19750 Flash of Light, 82326
# Holy Light (all SPELL_EFFECT_HEAL). Beacon of Light (53563) is deliberately not
# carried: it applies only an aura and its correct target is the *tank*, which the
# picker can only prefer, not require (a `target_aura_missing` row would move it
# onto the next hurt DPS between pulls and churn GCDs).
#
# The monk list follows the spec's own guidance (Icy Veins, *Mistweaver Monk
# Healing Easy Mode*, 12.1, "Single Target Healing" + "Cooldowns"): Renewing Mist
# as close to on cooldown as possible (it is the HoT that lets Vivify hit extra
# targets), Enveloping Mist on whoever will take heavy damage over the next 6-7 s,
# Vivify as the bread-and-butter direct heal, and Life Cocoon on the tank for a
# big incoming hit - ordered emergency-first, like the class defensive. The HoTs
# are gated by their own aura in SQL, so "on cooldown" becomes "on the next member
# who does not have it yet" instead of a refresh loop.
# Every spec the role->spec map can seat as a *Healer* must appear above, or the
# seat is a bot that cannot heal (roadmap item 194: the live run of 2026-09-29
# seated Nolen, a mistweaver, who then had no heal step at all - the condition
# layer named 116670/124682/366155 but the compiler never injected them, so the
# healer's ladder did not exist for either class). `Bot role -> spec map` lists
# the healer specs: 65, 256/257, 264, 270, 105, 1468.


def build_rotations(dbc_dir):
    """Return {spec_id: [spell_id, ...]} in SBA priority order (deduplicated)."""
    assisted = open_table("AssistedCombat", directory=dbc_dir)
    steps = open_table("AssistedCombatStep", directory=dbc_dir)

    # root node id -> spec id (this fork's DB2LoadInfo.h names neither column of
    # these two tables - the core does not load them - so the access is positional)
    root_to_spec = {}
    for record in assisted.records:
        root_to_spec[record.id] = record.field(1)

    # root node id -> [(order, spell_id)]
    root_steps = {}
    for record in steps.records:
        root = record.field(2)
        root_steps.setdefault(root, []).append((record.field(3), record.field(1)))

    rotations = {}
    for root, spec in root_to_spec.items():
        entries = sorted(root_steps.get(root, []))
        ordered = []
        seen = set()
        for _order, spell in entries:
            if spell in seen:
                continue
            seen.add(spell)
            ordered.append(spell)
        if ordered:
            rotations[spec] = ordered

    # Move the overridden steps to the front, keeping everything else in SBA
    # order: the engine casts the first step whose gates pass, so this is the only
    # way a tightly-gated step can ever be reached.
    for spec, front in PRIORITY_OVERRIDES.items():
        ordered = rotations.get(spec)
        if not ordered:
            continue

        promoted = [spell for spell in front if spell in ordered]
        if promoted:
            rotations[spec] = promoted + [spell for spell in ordered if spell not in promoted]

    # Codex steps the SBA list does not ship, placed in front of the button they
    # are an upgrade of (see CLASSDEX_EXTRA_STEPS).
    for spec, extras in CLASSDEX_EXTRA_STEPS.items():
        ordered = rotations.get(spec)
        if not ordered:
            continue

        for spell, anchor in extras:
            if spell in ordered:
                continue
            if anchor in ordered:
                ordered.insert(ordered.index(anchor), spell)
            else:
                ordered.append(spell)

    return rotations


def build_baseline_rotations(rotations, min_levels, dbc_dir):
    """Return {class_id: [spell_id, ...]} for the pre-spec baseline rotation.

    The class baseline is the curated list above plus every spell the class's
    specialization lists provide below SPEC_UNLOCK_LEVEL, in SBA priority order.
    """
    spec_class = _spec_classes(dbc_dir)

    # class id -> ordered sub-10 spells across all of the class's specs
    sba = {}
    for spec, spells in rotations.items():
        class_id = spec_class.get(spec, 0)
        if not class_id:
            continue
        for spell in spells:
            if min_levels.get((spec, spell), SPEC_UNLOCK_LEVEL) >= SPEC_UNLOCK_LEVEL:
                continue
            if spell not in sba.setdefault(class_id, []):
                sba[class_id].append(spell)

    result = {}
    for class_id in range(1, 14):
        ordered = []
        for spell in BASELINE_ROTATIONS.get(class_id, []):
            if spell not in BASELINE_EXCLUDE and spell not in ordered:
                ordered.append(spell)
        for spell in sba.get(class_id, []):
            if spell not in BASELINE_EXCLUDE and spell not in ordered:
                ordered.append(spell)
        result[class_id] = ordered
    return result


def compute_baseline_levels(baseline, dbc_dir):
    """(class_id, spell_id) -> character unlock level for baseline spells."""
    levels = _spell_levels(dbc_dir)
    result = {}
    for class_id, spells in baseline.items():
        for spell in spells:
            base = levels.get(spell, 0) or 1
            result[(class_id, spell)] = max(1, min(base, SPEC_UNLOCK_LEVEL - 1))
    return result


def emit_sql(rotations, min_levels, baseline, baseline_levels, out_path):
    lines = [
        "-- Generated by tools/rotation-compiler/compile_rotations.py.",
        "-- Derived from Blizzard's Single Button Assistant DB2 data; do not commit.",
        "SET NAMES utf8mb4;",
        # The compiled list *is* the `native` strategy's ladder (roadmap item
        # 221): a re-import replaces that strategy's rows and leaves the
        # hand-authored ones (`VoidSparkStrategy` and anything after it) alone.
        # It was a TRUNCATE, which would delete every other strategy's ladder.
        "DELETE FROM `bot_rotation` WHERE `strategy` = 'native';",
    ]
    values = []
    for spec in sorted(rotations):
        for index, spell in enumerate(rotations[spec]):
            minimum = min_levels.get((spec, spell), 1)
            values.append("('native', %d, %d, %d, %d)" % (spec, index, spell, minimum))
    if baseline:
        for class_id in sorted(baseline):
            spec = BASELINE_SPEC_BASE + class_id
            for index, spell in enumerate(baseline[class_id]):
                minimum = baseline_levels.get((class_id, spell), 1)
                values.append("('native', %d, %d, %d, %d)" % (spec, index, spell, minimum))
    if values:
        lines.append("INSERT INTO `bot_rotation` (`strategy`, `spec_id`, `step_index`, `spell_id`, `min_level`) VALUES")
        lines.append(",\n".join(values) + ";")
    with open(out_path, "w") as f:
        f.write("\n".join(lines) + "\n")


def inject_heal_steps(rotations):
    """Put each healer specialization's heal list at the front of its rotation.

    Mutates `rotations` in place and returns {spec_id: (present, missing)}: which
    of the authored heals the SBA list already carried and which this compiler had
    to add. The *baseline* rotations are built from the SBA data before this runs,
    so a level-1..9 bot cannot inherit a heal whose condition row is a band it has
    no business holding.

    A heal the SBA list does not carry is still put at the front (never appended):
    the step is the only thing its condition row can gate, and behind an
    always-ready damage filler it would never be evaluated.
    """
    injected = {}
    for spec, heals in HEALER_STEPS.items():
        ordered = rotations.get(spec)
        if ordered is None:
            continue

        present = [spell for spell in heals if spell in ordered]
        missing = [spell for spell in heals if spell not in ordered]
        rotations[spec] = list(heals) + [spell for spell in ordered if spell not in heals]
        injected[spec] = (present, missing)
    return injected


def apply_utility(rotations, spec_class):
    """Prepend the class interrupt and insert its defensive into every rotation.

    Mutates `rotations` in place (the *baseline* rotations are built from the SBA
    data before this runs, so they stay free of utility) and returns
    {spec_id: utility} for the SQL emitter.
    """
    utility = {}
    for spec, spells in rotations.items():
        util = CLASS_UTILITY.get(spec_class.get(spec, 0))
        if not util:
            continue

        steps = list(spells)
        interrupt = util["interrupt"]
        defensive = util["defensive"]
        if defensive and defensive not in steps:
            steps.insert(0, defensive)
        if interrupt and interrupt not in steps:
            steps.insert(0, interrupt)

        rotations[spec] = steps
        utility[spec] = util
    return utility


def emit_utility_sql(utility, out_path):
    """Write the condition rows for the injected utility steps.

    Generated rather than hand-authored because the steps exist once per
    specialization of the class; the interrupt needs `target_casting`, the
    defensive a `self_hp_max` window.
    """
    interrupts = {u["interrupt"] for u in utility.values() if u["interrupt"]}
    defensives = {u["defensive"] for u in utility.values() if u["defensive"]}
    owned = sorted(interrupts | defensives)

    lines = [
        "-- Generated by tools/rotation-compiler/compile_rotations.py.",
        "-- Condition rows for the injected interrupt / defensive steps.",
        "SET NAMES utf8mb4;",
    ]
    if owned:
        # Scoped to the `native` strategy (roadmap item 221): the same spell may
        # be a hand-authored row of another strategy's ladder (a tank's own
        # `Pummel`), and the generated rows own only the compiled strategy's.
        lines.append("DELETE FROM `bot_rotation_condition` WHERE `strategy` = 'native' AND `spell_id` IN (%s);"
                     % ", ".join(str(s) for s in owned))
    values = []
    for spec in sorted(utility):
        util = utility[spec]
        if util["interrupt"]:
            # Victim must be casting something an interrupt can stop.
            values.append("  -- interrupt")
            values.append("  ('native', %d, %d, 1, 0, 255, 0, 0, 0, 0, 100, 0, 100, 0, 0, 0, 1, 1)" % (spec, util["interrupt"]))
        if util["defensive"]:
            values.append("  -- defensive below %d %% health" % util["defensive_hp"])
            values.append("  ('native', %d, %d, 2, 0, 255, 0, 0, 0, 0, 100, 0, %d, 0, 0, 0, 0, 1)"
                          % (spec, util["defensive"], util["defensive_hp"]))
    if values:
        lines.append("INSERT INTO `bot_rotation_condition`")
        lines.append("  (`strategy`, `spec_id`, `spell_id`, `target_type`, `min_targets`, `max_targets`, `self_aura`, `self_aura_missing`,")
        lines.append("   `target_aura`, `target_aura_missing`, `target_hp_max`, `target_hp_min`, `self_hp_max`, `self_hp_min`,")
        lines.append("   `min_power`, `max_power`, `target_casting`, `in_combat`) VALUES")
        lines.append(",\n".join(values) + ";")
    with open(out_path, "w") as f:
        f.write("\n".join(lines) + "\n")


def emit_json(rotations, out_path):
    with open(out_path, "w") as f:
        json.dump({str(k): v for k, v in sorted(rotations.items())}, f, indent=2)
        f.write("\n")


def main():
    repo = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dbc", default=os.path.join(repo, "data", "dbc", "enUS"),
                        help="directory containing AssistedCombat*.db2 (default: data/dbc/enUS)")
    parser.add_argument("--out", default=os.path.join(repo, "build", "rotation"),
                        help="output directory (default: build/rotation)")
    parser.add_argument("--sql", action="store_true", help="write rotations.sql")
    parser.add_argument("--json", action="store_true", help="write rotations.json")
    args = parser.parse_args()

    if not os.path.isdir(args.dbc):
        print("error: DB2 directory not found: %s" % args.dbc, file=sys.stderr)
        return 1

    rotations = build_rotations(args.dbc)
    min_levels = compute_min_levels(args.dbc, rotations)
    baseline = build_baseline_rotations(rotations, min_levels, args.dbc)
    baseline_levels = compute_baseline_levels(baseline, args.dbc)

    # The healer's heal lists (roadmap item 96) go in before the utility, so the
    # class interrupt and self-defensive still outrank a heal, and after the
    # baseline, which must stay a *damage* list a level-1..9 bot can use.
    heals = inject_heal_steps(rotations)

    # Utility (interrupt + defensive) is added to the specialization rotations
    # only, and after the baseline has been derived from the SBA data, so the
    # level-1..9 baseline cannot inherit an ability that unlocks much later.
    utility = apply_utility(rotations, _spec_classes(args.dbc))
    min_levels = compute_min_levels(args.dbc, rotations)

    os.makedirs(args.out, exist_ok=True)

    total = sum(len(v) for v in rotations.values())
    print("compiled %d specialization(s), %d unique spell step(s)" % (len(rotations), total))

    heals_total = sum(len(v) for v in HEALER_STEPS.values())
    print("injected %d heal step(s) into %d healer specialization(s)" % (heals_total, len(heals)))
    for spec in sorted(heals):
        present, missing = heals[spec]
        print("  spec %5d: %s (SBA carried %s; added %s)"
              % (spec, HEALER_STEPS[spec],
                 present or "-", missing or "-"))

    utility_total = sum((1 if u["interrupt"] else 0) + (1 if u["defensive"] else 0) for u in utility.values())
    print("added %d utility step(s) to %d specialization(s)" % (utility_total, len(utility)))
    for spec in sorted(utility):
        util = utility[spec]
        print("  spec %5d: interrupt %s, defensive %s below %d%%"
              % (spec, util["interrupt"] or "-", util["defensive"] or "-", util["defensive_hp"]))

    baseline_total = sum(len(v) for v in baseline.values())
    baseline_classes = sum(1 for v in baseline.values() if v)
    print("compiled %d class baseline rotation(s), %d step(s):" % (baseline_classes, baseline_total))
    for class_id in sorted(baseline):
        if not baseline[class_id]:
            continue
        pretty = ", ".join("%d@%d" % (spell, baseline_levels.get((class_id, spell), 1))
                           for spell in baseline[class_id])
        print("  class %2d (spec %d): %s" % (class_id, BASELINE_SPEC_BASE + class_id, pretty))

    warrior = rotations.get(72, [])
    if warrior:
        print("fury (72) unlock levels:")
        for spell in warrior:
            print("  %6d @ level %d" % (spell, min_levels.get((72, spell), 1)))

    # Always write the SQL: it is the local artifact `emit_native_dsl.py --check` cross-checks the
    # committed DSL against (item 266's drift report), not something that gets imported any more -
    # the engine plays `bot_rotation_strategies`, compiled from `bot_rotations_dsl/`.
    sql_path = os.path.join(args.out, "rotations.sql")
    emit_sql(rotations, min_levels, baseline, baseline_levels, sql_path)
    print("wrote %s" % sql_path)

    utility_path = os.path.join(args.out, "rotations_utility.sql")
    emit_utility_sql(utility, utility_path)
    print("wrote %s" % utility_path)

    if args.json:
        json_path = os.path.join(args.out, "rotations.json")
        emit_json(rotations, json_path)
        print("wrote %s" % json_path)

    return 0


if __name__ == "__main__":
    sys.exit(main())
