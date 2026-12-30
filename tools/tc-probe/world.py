"""World facts: TrinityCore's static world tables, loaded once into plain dicts.

`Db` is the SELECT-only connection (a mysql command prefix; the snapshot's is `snapshot.MYSQL_CMD`).
`World.load(db)` reads the few tables the probes need in one pass each; every probe after that is a dict or
set lookup returning a plain dataclass. Kinds are `creature` and `gameobject` (the spawn tables' names).
"""

from __future__ import annotations

import shlex
import subprocess
from collections import defaultdict
from dataclasses import dataclass, field

KINDS = ("creature", "gameobject")
ROLES = ("starter", "ender")
# The id sets a coverage report checks a compile against: {name: the SELECT of its distinct ids}.
# (`quest_template` ids come from QUEST_SQL.)
ID_SETS = {"quest_objectives": "SELECT DISTINCT QuestID FROM quest_objectives",
           "creature_template": "SELECT entry FROM creature_template"}

# Quest flags and types that let a quest be taken or turned in without a quest giver (trinitycore/src):
QUEST_FLAGS_TRACKING_EVENT = 0x400      # game/Quests/QuestDef.h:224; rewarded on completion (Player.cpp:15385)
QUEST_FLAGS_AUTO_COMPLETE = 0x10000     # game/Quests/QuestDef.h:230; turned in from the quest log
QUEST_FLAGS_AUTO_ACCEPT = 0x80000       # game/Quests/QuestDef.h:233; SpecialFlags 4 sets it (QuestDef.cpp:264)
QUEST_SPECIAL_FLAGS_AUTO_ACCEPT = 0x4   # game/Quests/QuestDef.h:322 (quest_template_addon.SpecialFlags)
QUEST_TYPE_TASK = 3                     # game/Miscellaneous/SharedDefines.h:5545; task / world / bonus objective
QUEST_SQL = ("SELECT q.ID, q.Flags, q.QuestType, COALESCE(a.SpecialFlags, 0) FROM quest_template q "
             "LEFT JOIN quest_template_addon a ON a.ID = q.ID")

# World tables that spawn an entry at runtime: (kind, entry, source). SmartAI action ids are
# game/AI/SmartScripts/SmartScriptMgr.h:470 (SUMMON_CREATURE 12) and :508 (SUMMON_GO 50); the garrison plot
# finalizer object is spawned by Garrison::Plot::CreateGameObject (game/Garrison/Garrison.cpp:721-733).
RUNTIME_SQL = " UNION ALL ".join((
    "SELECT 'creature', entry, 'creature_template.ScriptName' FROM creature_template WHERE ScriptName <> ''",
    "SELECT 'gameobject', entry, 'gameobject_template.ScriptName' FROM gameobject_template WHERE ScriptName <> ''",
    "SELECT DISTINCT 'creature', entry, 'creature_summon_groups' FROM creature_summon_groups",
    "SELECT DISTINCT 'creature', action_param1, 'smart_scripts SUMMON_CREATURE' FROM smart_scripts "
    "WHERE action_type = 12",
    "SELECT DISTINCT 'gameobject', action_param1, 'smart_scripts SUMMON_GO' FROM smart_scripts WHERE action_type = 50",
    "SELECT 'gameobject', hordeGameObjectId, 'garrison_plot_finalize_info' FROM garrison_plot_finalize_info",
    "SELECT 'gameobject', allianceGameObjectId, 'garrison_plot_finalize_info' FROM garrison_plot_finalize_info"))

# Every query `World.load` sends, by name: a tool that keeps a copy of the tables saves these results.
LOAD_SQL = {
    **{f"{kind}_spawns": f"SELECT guid, id, map, position_x, position_y, position_z, PhaseId, PhaseGroup, spawntimesecs "
                         f"FROM {kind}" for kind in KINDS},
    **{f"{kind}_events": f"SELECT eventEntry, guid FROM game_event_{kind}" for kind in KINDS},
    "relations": " UNION ALL ".join(f"SELECT '{role}', '{kind}', quest, id FROM {kind}_quest{role}"
                                    for kind in KINDS for role in ROLES),
    "phase_areas": "SELECT AreaId, PhaseId FROM phase_area",
    "areatriggers": "SELECT id, quest FROM areatrigger_involvedrelation",
    "quests": QUEST_SQL,
    "runtime": RUNTIME_SQL,
    **ID_SETS}


class DbError(RuntimeError):
    pass


class Db:
    """SELECT-only through a mysql command prefix that takes the SQL as its last argument (`... -N -e`)."""

    def __init__(self, cmd):
        self.cmd = cmd

    def query(self, sql):
        """Rows of the result as tuples of strings (`-N` tab-separated output); raises DbError on failure."""
        proc = subprocess.run(shlex.split(self.cmd) + [sql], capture_output=True, text=True)
        if proc.returncode != 0:
            raise DbError(f"world DB query failed: {proc.stderr.strip()[:300]}")
        return [tuple(line.split("\t")) for line in proc.stdout.splitlines() if line]


@dataclass(frozen=True)
class Spawn:
    guid: int
    map: int
    x: float
    y: float
    z: float
    phase_id: int
    phase_group: int
    events: tuple[int, ...]       # game_event ids; a negative id = despawned during that event
    respawn: int = 0              # spawntimesecs; negative on a gameobject that does not stand there by default


@dataclass(frozen=True)
class Giver:
    kind: str                     # creature | gameobject
    entry: int
    spawns: int


@dataclass(frozen=True)
class QuestGivers:
    quest: int
    starters: tuple[Giver, ...]
    enders: tuple[Giver, ...]


@dataclass(frozen=True)
class PhaseReach:
    kind: str
    entry: int
    phase_ids: tuple[int, ...]
    phase_groups: tuple[int, ...]
    areas: tuple[tuple[int, int], ...]    # (AreaId, PhaseId) phase_area rows naming the phases; empty = nothing reaches


@dataclass(frozen=True)
class Db2Facts:
    """What the probes read from the client DB2 files (`load_db2`); empty without a DB2 dir."""
    group_phases: dict = field(default_factory=dict)    # PhaseXPhaseGroup: {PhaseGroupID: {PhaseID}}
    item_started: frozenset = frozenset()               # ItemSparse.StartQuestID: quests an item starts
    summoned: tuple = ()                                # (kind, entry, source): SpellEffect summons, garrison NPCs


def _int(v):
    return int(float(v))


class World:
    """The loaded tables. Build with `World.load(db)`; tests build it from row lists with `World(...)`."""

    def __init__(self, spawn_rows, event_rows, relation_rows, phase_area_rows, areatrigger_rows,
                 db2=None, id_rows=None, quest_rows=None, runtime_rows=()):
        """`spawn_rows` {kind: [(guid, id, map, x, y, z, PhaseId, PhaseGroup[, spawntimesecs])]}, `event_rows` {kind: [(eventEntry,
        guid)]}, `relation_rows` [(role, kind, quest, entry)], `phase_area_rows` [(AreaId, PhaseId)],
        `areatrigger_rows` [(trigger, quest)], `db2` a Db2Facts, `id_rows` {ID_SETS name: [(id,)]},
        `quest_rows` QUEST_SQL rows [(ID, Flags, QuestType, SpecialFlags)] (None = unknown: no quest is missing),
        `runtime_rows` RUNTIME_SQL rows [(kind, entry, source)]."""
        self._spawns = {kind: defaultdict(list) for kind in KINDS}
        for kind in KINDS:
            events = defaultdict(list)
            for entry, guid in event_rows.get(kind, ()):
                events[_int(guid)].append(_int(entry))
            for guid, entry, mp, x, y, z, phase, group, *respawn in spawn_rows.get(kind, ()):
                g = _int(guid)
                self._spawns[kind][_int(entry)].append(Spawn(g, _int(mp), float(x), float(y), float(z), _int(phase),
                                                             _int(group), tuple(sorted(events.get(g, ()))),
                                                             _int(respawn[0]) if respawn else 0))
        self._relations = defaultdict(lambda: {role: [] for role in ROLES})
        for role, kind, quest, entry in relation_rows:
            self._relations[_int(quest)][role].append((kind, _int(entry)))
        self._phase_areas = defaultdict(set)
        for area, phase in phase_area_rows:
            self._phase_areas[_int(phase)].add(_int(area))
        self._triggers = defaultdict(set)
        for trigger, quest in areatrigger_rows:
            self._triggers[_int(quest)].add(_int(trigger))
        db2 = db2 or Db2Facts()
        self._group_phases = db2.group_phases
        self._item_started = db2.item_started
        self._ids = {name: frozenset(_int(r[0]) for r in rows) for name, rows in (id_rows or {}).items()}
        self._quests = None if quest_rows is None else {
            _int(q): (_int(flags) | (QUEST_FLAGS_AUTO_ACCEPT if _int(special) & QUEST_SPECIAL_FLAGS_AUTO_ACCEPT else 0),
                      _int(qtype)) for q, flags, qtype, special in quest_rows}
        if self._quests is not None:
            self._ids["quest_template"] = frozenset(self._quests)
        self._runtime = {}
        for kind, entry, source in (*runtime_rows, *db2.summoned):
            self._runtime.setdefault((kind, _int(entry)), source)

    @classmethod
    def load(cls, db, db2=None):
        """Reads `creature`, `gameobject`, `game_event_creature`, `game_event_gameobject`, the four quest relation
        tables (`creature_queststarter/ender`, `gameobject_queststarter/ender`), `phase_area`,
        `areatrigger_involvedrelation`, `quest_template` (+ `quest_template_addon`), the RUNTIME_SQL tables once
        each, and the ID_SETS ids. `db2` is the Db2Facts from `load_db2` (None: no DB2 facts)."""
        rows = {name: db.query(sql) for name, sql in LOAD_SQL.items()}
        return cls({kind: rows[f"{kind}_spawns"] for kind in KINDS}, {kind: rows[f"{kind}_events"] for kind in KINDS},
                   rows["relations"], rows["phase_areas"], rows["areatriggers"], db2, {name: rows[name] for name in ID_SETS},
                   rows["quests"], rows["runtime"])

    # --- probes -------------------------------------------------------------------------------------------

    def spawns(self, kind, entry):
        """`creature` / `gameobject` rows of `entry` with their `game_event_<kind>` ids -> [Spawn]."""
        return list(self._spawns[kind].get(entry, ()))

    def spawn_points(self, kind, entries):
        """`entry -> [(map, x, y)]` for the entries of `entries` that have a spawn (the compilers' point form)."""
        return {e: [(s.map, s.x, s.y) for s in self._spawns[kind][e]] for e in entries if self._spawns[kind].get(e)}

    def spawn_points_z(self, kind, entries):
        """`entry -> [(map, x, y, z)]`: `spawn_points` with the spawn's floor."""
        return {e: [(s.map, s.x, s.y, s.z) for s in self._spawns[kind][e]]
                for e in entries if self._spawns[kind].get(e)}

    def event_only(self, kind, entry):
        """The positive `game_event_<kind>` ids of `entry` when EVERY spawn of it belongs to some positive event
        (it exists only while one runs), else None (unspawned, or a spawn outside every event)."""
        spawns = self._spawns[kind].get(entry)
        if not spawns:
            return None
        found = set()
        for s in spawns:
            positive = {e for e in s.events if e > 0}
            if not positive:
                return None
            found |= positive
        return frozenset(found)

    def quest_givers(self, quest):
        """Starters and enders of `quest` from `creature_queststarter/ender` and `gameobject_queststarter/ender`,
        each with its spawn count in `creature` / `gameobject` -> QuestGivers."""
        rel = self._relations.get(quest) or {role: [] for role in ROLES}

        def givers(role):
            return tuple(Giver(k, e, len(self._spawns[k].get(e, ()))) for k, e in sorted(set(rel[role])))
        return QuestGivers(quest, givers("starter"), givers("ender"))

    def phase_reach(self, kind, entry):
        """For an entry whose spawns are ALL phased (`PhaseId` or `PhaseGroup` set): its phases and the
        `phase_area` rows naming them (a group expands through DB2 PhaseXPhaseGroup) -> PhaseReach; None when the
        entry is unspawned or has an unphased spawn. Empty `areas` = no area puts a player in the phase."""
        spawns = self._spawns[kind].get(entry)
        if not spawns or any(not s.phase_id and not s.phase_group for s in spawns):
            return None
        ids = {s.phase_id for s in spawns if s.phase_id}
        groups = {s.phase_group for s in spawns if s.phase_group}
        named = ids | {p for g in groups for p in self._group_phases.get(g, ())}
        areas = sorted((a, p) for p in named for a in self._phase_areas.get(p, ()))
        return PhaseReach(kind, entry, tuple(sorted(ids)), tuple(sorted(groups)), tuple(areas))

    def phases(self, spawn):
        """The phase ids of a Spawn, its PhaseGroup expanded through DB2 PhaseXPhaseGroup; empty = unphased."""
        return {spawn.phase_id} if spawn.phase_id else set(self._group_phases.get(spawn.phase_group, ())) \
            if spawn.phase_group else set()

    def ids(self, name):
        """The ID_SETS id set `name` (quest_template IDs, quests with objectives, creature_template entries)."""
        return self._ids.get(name, frozenset())

    def quests_with(self, role):
        """The quests with at least one `role` ('starter' / 'ender') relation row of either kind."""
        return frozenset(q for q, rel in self._relations.items() if rel[role])

    def areatriggers(self, quest):
        """`areatrigger_involvedrelation` trigger ids of `quest` (its exploration objectives) -> sorted list."""
        return sorted(self._triggers.get(quest, ()))


    def quest_flags(self, quest):
        """`quest_template.Flags` of `quest` (plus 0x80000 when `quest_template_addon.SpecialFlags` has 0x4), or None
        when the quest table was not loaded or the quest is not in it."""
        got = (self._quests or {}).get(quest)
        return None if got is None else got[0]

    def giver_defect(self, quest, role):
        """The giver finding of a step that needs `quest`'s `role` ('starter' for accept, 'ender' for turn-in) ->
        (kind, reason) or None. Reads the relation tables, spawn counts, `quest_template` Flags/QuestType (+
        `quest_template_addon.SpecialFlags`), the RUNTIME_SQL tables and the Db2Facts. Dead kinds (provable from
        static data): `quest_missing`, `no_<role>`, `<role>_unspawned`. Report-only: `no_<role>_exempt` (a quest
        taken / turned in without a giver), `starter_unspawned_exempt` (every starter is unspawned but the quest
        needs no giver to be taken) and `unspawned_runtime` (a giver something spawns at runtime)."""
        if self._quests is not None and quest not in self._quests:
            return "quest_missing", "not in quest_template"
        flags, qtype = (self._quests or {}).get(quest, (0, None))
        givers = self.quest_givers(quest)
        rows = givers.starters if role == "starter" else givers.enders
        if not rows:
            exempt = _starter_exemption(flags, qtype, quest in self._item_started) if role == "starter" \
                else _ender_exemption(flags, qtype)
            return (f"no_{role}_exempt", exempt) if exempt else (f"no_{role}", f"no {role} relation row")
        if any(g.spawns for g in rows):
            return None
        for g in rows:
            if (g.kind, g.entry) in self._runtime:
                return "unspawned_runtime", f"{g.kind} {g.entry}: {self._runtime[(g.kind, g.entry)]}"
        unspawned = ", ".join(f"{g.kind} {g.entry}" for g in rows)
        if role == "starter":
            exempt = _starter_exemption(flags, qtype, quest in self._item_started)
            if exempt:
                return "starter_unspawned_exempt", f"{exempt}; unspawned starter: {unspawned}"
        return f"{role}_unspawned", "no static spawn or runtime spawn path: " + unspawned


def _starter_exemption(flags, qtype, item_started):
    if flags & QUEST_FLAGS_AUTO_ACCEPT:
        return "auto-accept (Flags 0x80000)"
    if qtype == QUEST_TYPE_TASK:
        return "QuestType 3 (task)"
    if item_started:
        return "item-started (ItemSparse.StartQuestID)"
    return None


def _ender_exemption(flags, qtype):
    if flags & QUEST_FLAGS_AUTO_COMPLETE:
        return "auto-complete (Flags 0x10000)"
    if flags & QUEST_FLAGS_TRACKING_EVENT:
        return "tracking event (Flags 0x400)"
    if qtype == QUEST_TYPE_TASK:
        return "QuestType 3 (task)"
    return None


# DB2 SpellEffect.Effect values that summon EffectMiscValue[0] (game/Miscellaneous/SharedDefines.h:1374, :1396,
# :1422, :1450, :1517).
SUMMON_EFFECTS = {28: "creature", 50: "gameobject", 76: "gameobject", 104: "gameobject", 171: "gameobject"}


def _open_table(name, dbc_dir):
    import os
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "dev-tools", "wowdb2"))
    import wowdb2
    return wowdb2.open_table(name, str(dbc_dir))


def _db2_table(name, dbc_dir, open_table=None):
    """A wowdb2 table, or None when the module or the file cannot be read."""
    try:
        return (open_table or _open_table)(name, dbc_dir)
    except (ImportError, OSError, ValueError, KeyError):
        return None


def _db2_rows(name, dbc_dir, open_table=None):
    table = _db2_table(name, dbc_dir, open_table)
    return table.records if table is not None else ()


def load_group_phases(dbc_dir, open_table=None):
    """DB2 PhaseXPhaseGroup -> {PhaseGroupID: {PhaseID}}; {} when unreadable."""
    out = defaultdict(set)
    for r in _db2_rows("PhaseXPhaseGroup", dbc_dir, open_table):
        out[int(r["PhaseGroupID"])].add(int(r["PhaseID"]))
    return dict(out)


def load_db2(dbc_dir, open_table=None):
    """The Db2Facts from `dbc_dir` through dev-tools/wowdb2: PhaseXPhaseGroup, ItemSparse.StartQuestID,
    SpellEffect summons (SUMMON_EFFECTS), and the garrison tables that place an entry at runtime: GarrFollower
    Horde/AllianceCreatureID (the follower NPCs), GarrBuilding Horde/AllianceGameObjectID (game/Garrison/
    Garrison.cpp:706) and GarrPlot Horde/AllianceConstructObjID (Garrison.cpp:704). An unreadable table adds
    nothing. `open_table(name, dbc_dir)` opens a table (default: wowdb2); a caller that reads the same tables passes
    its own to share them."""
    item_started = frozenset(int(r["StartQuestID"]) for r in _db2_rows("ItemSparse", dbc_dir, open_table) if r["StartQuestID"])
    summoned = []
    for r in _db2_rows("SpellEffect", dbc_dir, open_table):
        kind = SUMMON_EFFECTS.get(int(r["Effect"]))
        if kind and r["EffectMiscValue1"]:
            summoned.append((kind, int(r["EffectMiscValue1"]), f"SpellEffect {int(r['Effect'])} summon"))
    for table, kind, cols in (("GarrFollower", "creature", ("HordeCreatureID", "AllianceCreatureID")),
                              ("GarrBuilding", "gameobject", ("HordeGameObjectID", "AllianceGameObjectID")),
                              ("GarrPlot", "gameobject", ("HordeConstructObjID", "AllianceConstructObjID"))):
        summoned += [(kind, int(r[c]), table) for r in _db2_rows(table, dbc_dir, open_table) for c in cols if r[c]]
    return Db2Facts(load_group_phases(dbc_dir, open_table), item_started, tuple(summoned))
