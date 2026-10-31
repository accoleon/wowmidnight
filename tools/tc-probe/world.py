"""World facts: TrinityCore's static world tables, loaded once into plain dicts.

`Db` is the SELECT-only connection (a mysql command prefix; the snapshot's is `snapshot.MYSQL_CMD`).
`World.load(db)` reads the few tables the probes need in one pass each; every probe after that is a dict or
set lookup returning a plain dataclass. Kinds are `creature` and `gameobject` (the spawn tables' names).
"""

from __future__ import annotations

import shlex
import subprocess
from collections import defaultdict
from dataclasses import dataclass

KINDS = ("creature", "gameobject")
ROLES = ("starter", "ender")
# The id sets a coverage report checks a compile against: {name: the SELECT of its distinct ids}.
ID_SETS = {"quest_template": "SELECT ID FROM quest_template",
           "quest_objectives": "SELECT DISTINCT QuestID FROM quest_objectives",
           "creature_template": "SELECT entry FROM creature_template"}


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


def _int(v):
    return int(float(v))


class World:
    """The loaded tables. Build with `World.load(db)`; tests build it from row lists with `World(...)`."""

    def __init__(self, spawn_rows, event_rows, relation_rows, phase_area_rows, areatrigger_rows,
                 group_phases=None, id_rows=None):
        """`spawn_rows` {kind: [(guid, id, map, x, y, z, PhaseId, PhaseGroup)]}, `event_rows` {kind: [(eventEntry,
        guid)]}, `relation_rows` [(role, kind, quest, entry)], `phase_area_rows` [(AreaId, PhaseId)],
        `areatrigger_rows` [(trigger, quest)], `group_phases` {PhaseGroup: {PhaseId}} (DB2 PhaseXPhaseGroup),
        `id_rows` {ID_SETS name: [(id,)]}."""
        self._spawns = {kind: defaultdict(list) for kind in KINDS}
        for kind in KINDS:
            events = defaultdict(list)
            for entry, guid in event_rows.get(kind, ()):
                events[_int(guid)].append(_int(entry))
            for guid, entry, mp, x, y, z, phase, group in spawn_rows.get(kind, ()):
                g = _int(guid)
                self._spawns[kind][_int(entry)].append(Spawn(g, _int(mp), float(x), float(y), float(z), _int(phase),
                                                             _int(group), tuple(sorted(events.get(g, ())))))
        self._relations = defaultdict(lambda: {role: [] for role in ROLES})
        for role, kind, quest, entry in relation_rows:
            self._relations[_int(quest)][role].append((kind, _int(entry)))
        self._phase_areas = defaultdict(set)
        for area, phase in phase_area_rows:
            self._phase_areas[_int(phase)].add(_int(area))
        self._triggers = defaultdict(set)
        for trigger, quest in areatrigger_rows:
            self._triggers[_int(quest)].add(_int(trigger))
        self._group_phases = group_phases or {}
        self._ids = {name: frozenset(_int(r[0]) for r in rows) for name, rows in (id_rows or {}).items()}

    @classmethod
    def load(cls, db, group_phases=None):
        """Reads `creature`, `gameobject`, `game_event_creature`, `game_event_gameobject`, the four quest relation
        tables (`creature_queststarter/ender`, `gameobject_queststarter/ender`), `phase_area` and
        `areatrigger_involvedrelation` once each, and the ID_SETS ids."""
        spawns, events = {}, {}
        for kind in KINDS:
            spawns[kind] = db.query(f"SELECT guid, id, map, position_x, position_y, position_z, PhaseId, PhaseGroup "
                                    f"FROM {kind}")
            events[kind] = db.query(f"SELECT eventEntry, guid FROM game_event_{kind}")
        relations = db.query(" UNION ALL ".join(
            f"SELECT '{role}', '{kind}', quest, id FROM {kind}_quest{role}" for kind in KINDS for role in ROLES))
        return cls(spawns, events, relations, db.query("SELECT AreaId, PhaseId FROM phase_area"),
                   db.query("SELECT id, quest FROM areatrigger_involvedrelation"), group_phases,
                   {name: db.query(sql) for name, sql in ID_SETS.items()})

    # --- probes -------------------------------------------------------------------------------------------

    def spawns(self, kind, entry):
        """`creature` / `gameobject` rows of `entry` with their `game_event_<kind>` ids -> [Spawn]."""
        return list(self._spawns[kind].get(entry, ()))

    def spawn_points(self, kind, entries):
        """`entry -> [(map, x, y)]` for the entries of `entries` that have a spawn (the compilers' point form)."""
        return {e: [(s.map, s.x, s.y) for s in self._spawns[kind][e]] for e in entries if self._spawns[kind].get(e)}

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

    def ids(self, name):
        """The ID_SETS id set `name` (quest_template IDs, quests with objectives, creature_template entries)."""
        return self._ids.get(name, frozenset())

    def quests_with(self, role):
        """The quests with at least one `role` ('starter' / 'ender') relation row of either kind."""
        return frozenset(q for q, rel in self._relations.items() if rel[role])

    def areatriggers(self, quest):
        """`areatrigger_involvedrelation` trigger ids of `quest` (its exploration objectives) -> sorted list."""
        return sorted(self._triggers.get(quest, ()))


def giver_defect(givers, role):
    """The dead-target defect of a step that needs `givers`' `role` ('starter' for accept, 'ender' for turn-in):
    `no_<role>` with no relation row, `<role>_unspawned` when no related entry has a spawn, else None."""
    rows = givers.starters if role == "starter" else givers.enders
    if not rows:
        return f"no_{role}"
    if not any(g.spawns for g in rows):
        return f"{role}_unspawned"
    return None


def load_group_phases(dbc_dir):
    """DB2 PhaseXPhaseGroup -> {PhaseGroupID: {PhaseID}}, read through dev-tools/wowdb2; {} when unreadable."""
    import os
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "dev-tools", "wowdb2"))
    try:
        import wowdb2
        table = wowdb2.open_table("PhaseXPhaseGroup", str(dbc_dir))
    except (ImportError, OSError, ValueError, KeyError):
        return {}
    out = defaultdict(set)
    for r in table.records:
        out[int(r["PhaseGroupID"])].add(int(r["PhaseID"]))
    return dict(out)
