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
import struct
import sys

# --- Minimal WDC5 (DB2) reader ------------------------------------------------
# Mirrors TrinityCore's src/common/DataStores/DB2FileLoader.cpp.

NONE, IMMEDIATE, COMMONDATA, PALLET, PALLETARRAY, SIGNED_IMMEDIATE = range(6)

HEADER = struct.Struct("<II128s" + "I" * 9 + "Hh" + "I" * 7)
SECTION = struct.Struct("<QIIIIIIII")
FIELD = struct.Struct("<hH")
COLMETA = struct.Struct("<HHII")  # + 12-byte union


class Column:
    __slots__ = ("bit_offset", "bit_size", "additional_size", "compression",
                 "immediate", "common", "pallet")

    def __init__(self, bit_offset, bit_size, additional_size, compression, union):
        self.bit_offset = bit_offset
        self.bit_size = bit_size
        self.additional_size = additional_size
        self.compression = compression
        a, b, c = struct.unpack("<III", union)
        self.immediate = (a, b, c)
        self.common = a
        self.pallet = (a, b, c)


def _read_column_meta(f):
    bit_offset, bit_size, additional_size, compression = COLMETA.unpack(f.read(12))
    return Column(bit_offset, bit_size, additional_size, compression, f.read(12))


class DB2:
    def __init__(self, path):
        self.path = path
        self.f = open(path, "rb")
        f = self.f
        h = HEADER.unpack(f.read(HEADER.size))
        (self.signature, self.version, self.schema, self.record_count, self.field_count,
         self.record_size, self.string_table_size, self.table_hash, self.layout_hash,
         self.min_id, self.max_id, self.locale, self.flags, self.index_field,
         self.total_field_count, self.packed_data_offset, self.parent_lookup_count,
         self.column_meta_size, self.common_data_size, self.pallet_data_size,
         self.section_count) = h

        if self.signature != 0x35434457:
            raise ValueError("%s: not a WDC5 file" % path)
        if self.version != 5:
            raise ValueError("%s: unsupported DB2 version %d" % (path, self.version))

        self.sections = [SECTION.unpack(f.read(SECTION.size)) for _ in range(self.section_count)]
        self.fields = [FIELD.unpack(f.read(4)) for _ in range(self.field_count)]

        self.columns = None
        self.pallets = {}
        self.pallet_arrays = {}
        self.common = {}
        if self.column_meta_size:
            self.columns = [_read_column_meta(f) for _ in range(self.total_field_count)]
            for i in range(self.total_field_count):
                if self.columns[i].compression == PALLET:
                    n = self.columns[i].additional_size // 4
                    self.pallets[i] = list(struct.unpack("<%dI" % n, f.read(n * 4)))
            for i in range(self.total_field_count):
                if self.columns[i].compression == PALLETARRAY:
                    n = self.columns[i].additional_size // 4
                    self.pallet_arrays[i] = list(struct.unpack("<%dI" % n, f.read(n * 4)))
            for i in range(self.total_field_count):
                if self.columns[i].compression == COMMONDATA and self.columns[i].additional_size:
                    n = self.columns[i].additional_size // 8
                    vals = struct.unpack("<%dI" % (n * 2), f.read(n * 8))
                    self.common[i] = {vals[2 * k]: vals[2 * k + 1] for k in range(n)}

        self.id_table = []
        self.parents = {}  # record index -> parent id
        flat = []
        index = 0
        for si, section in enumerate(self.sections):
            (_tact, file_offset, record_count, string_table_size, _catalog_offset,
             id_table_size, _parent_lookup_size, _catalog_count, copy_table_count) = section
            f.seek(file_offset)
            records = f.read(self.record_size * record_count)
            f.read(string_table_size)
            if id_table_size:
                n = id_table_size // 4
                self.id_table.extend(struct.unpack("<%dI" % n, f.read(n * 4)))
            if copy_table_count:
                f.read(copy_table_count * 8)
            for _ in range(self.parent_lookup_count):
                num_entries, _min_id, _max_id = struct.unpack("<III", f.read(12))
                if num_entries:
                    entries = struct.unpack("<%dI" % (num_entries * 2), f.read(num_entries * 8))
                    for k in range(num_entries):
                        self.parents[index + entries[2 * k + 1]] = entries[2 * k]
            for r in range(record_count):
                flat.append(records[r * self.record_size:(r + 1) * self.record_size])
            index += record_count
        self.records = flat

    def _packed(self, record, bit_offset, bit_width):
        byte_offset = bit_offset // 8
        chunk = struct.unpack("<Q", record[byte_offset:byte_offset + 8].ljust(8, b"\0"))[0]
        bits_to_read = bit_offset & 7
        return ((chunk << (64 - bits_to_read - bit_width)) & 0xFFFFFFFFFFFFFFFF) >> (64 - bit_width)

    def field(self, record, field, array_index=0):
        col = self.columns[field] if self.columns else None
        if col is None or col.compression == NONE:
            offset = col.bit_offset // 8 if col else self.fields[field][1]
            return struct.unpack("<I", record[offset:offset + 4])[0]
        ct = col.compression
        if ct in (IMMEDIATE, SIGNED_IMMEDIATE):
            value = self._packed(record, col.immediate[0] + self.packed_data_offset * 8, col.immediate[1])
            if ct == SIGNED_IMMEDIATE:
                mask = 1 << (col.immediate[1] - 1)
                value = (value ^ mask) - mask
            return value
        if ct == COMMONDATA:
            return self.common[field].get(self.record_id(record), col.common)
        if ct == PALLET:
            idx = self._packed(record, col.pallet[0] + self.packed_data_offset * 8, col.pallet[1])
            return self.pallets[field][idx]
        if ct == PALLETARRAY:
            idx = self._packed(record, col.pallet[0] + self.packed_data_offset * 8, col.pallet[1])
            return self.pallet_arrays[field][idx * col.pallet[2] + array_index]
        raise ValueError("unsupported compression %d in %s" % (ct, self.path))

    def record_id(self, record):
        if self.index_field is None or self.index_field < 0:
            return None
        return self.field(record, self.index_field)

    def field_offset(self, field, array_index=0):
        col = self.columns[field] if self.columns else None
        offset = col.bit_offset // 8 if col else self.fields[field][1]
        return offset + 4 * array_index

    def string(self, record, field, array_index=0):
        """Read a string field: the record holds a uint32 offset, relative to the
        field itself, of a NUL-terminated string inside the record data
        (mirrors DB2FileLoaderRegularImpl::RecordGetString)."""
        offset = self.field_offset(field, array_index)
        distance = struct.unpack("<I", record[offset:offset + 4])[0]
        if not distance:
            return None

        start = offset + distance
        end = record.find(b"\0", start)
        if end < 0:
            end = len(record)
        return record[start:end].decode("utf-8", "replace")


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
    """spell_id -> max(BaseLevel, SpellLevel) from SpellLevels.db2."""
    levels = {}
    db2 = DB2(os.path.join(dbc_dir, "SpellLevels.db2"))
    for index in range(len(db2.records)):
        spell = db2.parents.get(index)
        if spell is None:
            continue
        record = db2.records[index]
        levels[spell] = max(db2.field(record, 3), db2.field(record, 4))
    return levels


def _auto_class_spells(dbc_dir):
    """class mask -> set of spells the class learns automatically (SkillLineAbility
    AcquireMethod AutomaticSkillRank / AutomaticCharLevel / LearnedOrAutomatic)."""
    auto = {}
    db2 = DB2(os.path.join(dbc_dir, "SkillLineAbility.db2"))
    for record in db2.records:
        class_mask = db2.field(record, 6)
        acquire = db2.field(record, 8)
        if not class_mask or acquire not in (1, 2, 4):
            continue
        auto.setdefault(class_mask, set()).add(db2.field(record, 4))
    return auto


def _spec_classes(dbc_dir):
    """spec id -> class id from ChrSpecialization.db2."""
    classes = {}
    db2 = DB2(os.path.join(dbc_dir, "ChrSpecialization.db2"))
    for record in db2.records:
        classes[db2.record_id(record)] = db2.field(record, 4)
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
# Reviewed and *not* carried (stated here so the next reviewer does not redo it):
#   * frost mage Glacial Spike (199786) / Frostfire Bolt (431044), windwalker
#     Slicing Winds (433082), elemental Voltaic Blaze (470057), affliction Drain
#     Soul (198590): the codex names them, but its own gate for each is a stack
#     count ("5 Icicles", "12 or more stacks"), a timer ("Flame Shock has 6 s
#     left") or nothing at all. Appending one makes it dead data behind an
#     always-ready filler, and putting it first replaces a working filler with a
#     talent the bot does not have.
#   * "Cast {232670}" (affliction): 232670 is the modern id of the Shadow Bolt the
#     list already carries as 686 (`lookup spell id` names both "Shadow Bolt").
CLASSDEX_EXTRA_STEPS = {
    577: [(210152, 188499),   # Death Sweep  -> in front of Blade Dance
          (201427, 162794)],  # Annihilation -> in front of Chaos Strike
}


def build_rotations(dbc_dir):
    """Return {spec_id: [spell_id, ...]} in SBA priority order (deduplicated)."""
    assisted = DB2(os.path.join(dbc_dir, "AssistedCombat.db2"))
    steps = DB2(os.path.join(dbc_dir, "AssistedCombatStep.db2"))

    # root node id -> spec id
    root_to_spec = {}
    for record in assisted.records:
        root_to_spec[assisted.record_id(record)] = assisted.field(record, 1)

    # root node id -> [(order, spell_id)]
    root_steps = {}
    for record in steps.records:
        root = steps.field(record, 2)
        root_steps.setdefault(root, []).append((steps.field(record, 3), steps.field(record, 1)))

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
        "TRUNCATE TABLE `bot_rotation`;",
    ]
    values = []
    for spec in sorted(rotations):
        for index, spell in enumerate(rotations[spec]):
            minimum = min_levels.get((spec, spell), 1)
            values.append("(%d, %d, %d, %d)" % (spec, index, spell, minimum))
    if baseline:
        for class_id in sorted(baseline):
            spec = BASELINE_SPEC_BASE + class_id
            for index, spell in enumerate(baseline[class_id]):
                minimum = baseline_levels.get((class_id, spell), 1)
                values.append("(%d, %d, %d, %d)" % (spec, index, spell, minimum))
    if values:
        lines.append("INSERT INTO `bot_rotation` (`spec_id`, `step_index`, `spell_id`, `min_level`) VALUES")
        lines.append(",\n".join(values) + ";")
    with open(out_path, "w") as f:
        f.write("\n".join(lines) + "\n")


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
        lines.append("DELETE FROM `bot_rotation_condition` WHERE `spell_id` IN (%s);"
                     % ", ".join(str(s) for s in owned))
    values = []
    for spec in sorted(utility):
        util = utility[spec]
        if util["interrupt"]:
            # Victim must be casting something an interrupt can stop.
            values.append("  -- interrupt")
            values.append("  (%d, %d, 1, 0, 255, 0, 0, 0, 0, 100, 0, 100, 0, 0, 0, 1, 1)" % (spec, util["interrupt"]))
        if util["defensive"]:
            values.append("  -- defensive below %d %% health" % util["defensive_hp"])
            values.append("  (%d, %d, 2, 0, 255, 0, 0, 0, 0, 100, 0, %d, 0, 0, 0, 0, 1)"
                          % (spec, util["defensive"], util["defensive_hp"]))
    if values:
        lines.append("INSERT INTO `bot_rotation_condition`")
        lines.append("  (`spec_id`, `spell_id`, `target_type`, `min_targets`, `max_targets`, `self_aura`, `self_aura_missing`,")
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

    # Utility (interrupt + defensive) is added to the specialization rotations
    # only, and after the baseline has been derived from the SBA data, so the
    # level-1..9 baseline cannot inherit an ability that unlocks much later.
    utility = apply_utility(rotations, _spec_classes(args.dbc))
    min_levels = compute_min_levels(args.dbc, rotations)

    os.makedirs(args.out, exist_ok=True)

    total = sum(len(v) for v in rotations.values())
    print("compiled %d specialization(s), %d unique spell step(s)" % (len(rotations), total))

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

    # Always write the SQL so import-rotations.sh can rely on it.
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
