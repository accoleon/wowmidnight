#!/usr/bin/env python3
"""Guard: `quest-audit targets` names what the world lacks, and does not call missing what a script or a phase brings.

The world, the tables, the scripts and the target lines are made up in this file: no dump, database or client data is read. Checked:
one case per class, the quest states a condition is read with, the order of the routes. Stdlib only. Exit 1 on any failure.
"""

import sys
import tempfile
from collections import defaultdict, namedtuple
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT / "tools" / "quest-audit"), str(ROOT / "tools" / "tc-probe")]
import targets as qt  # noqa: E402
import world as tcworld  # noqa: E402

FAILED = []


def check(name, got, want):
    if got != want:
        FAILED.append(name)
        print(f"FAIL {name}\n  got  {got!r}\n  want {want!r}")


# --- the tables: file -> rows as dicts; a column a row leaves out is 0, or "" for text ---
TABLES = {
    "creature_spawn_marks": [{"guid": 40, "spawnDifficulties": ""}],
    "spawn_group_marks": [{"spawnType": 0, "spawnId": 41, "groupId": 7, "groupFlags": 4}],
    "visibility_conditions": [
        # Phase 500 while quest 90 is rewarded and quest 100 is not; phase 501 by a condition nobody can read; phase 502 for the Horde.
        {"SourceTypeOrReferenceId": 26, "SourceGroup": 500, "ConditionTypeOrReference": 8, "ConditionValue1": 90},
        {"SourceTypeOrReferenceId": 26, "SourceGroup": 500, "ConditionTypeOrReference": 8, "ConditionValue1": 100, "NegativeCondition": 1},
        {"SourceTypeOrReferenceId": 26, "SourceGroup": 501, "ConditionTypeOrReference": 48, "ConditionValue1": 1},
        {"SourceTypeOrReferenceId": 26, "SourceGroup": 502, "ConditionTypeOrReference": 6, "ConditionValue1": 67},
        # Phase 503 after quest 100.
        {"SourceTypeOrReferenceId": 26, "SourceGroup": 503, "ConditionTypeOrReference": 8, "ConditionValue1": 100}],
    "probe_phase_areas": [{"AreaId": 1, "PhaseId": p} for p in (500, 501, 502, 503)],
    "creature_rank": [{"entry": 14, "Classification": 1}, {"entry": 15, "Classification": 1}],
    "creature_level": [{"Entry": e, "ContentTuningID": 1, "HealthModifier": "5" if e == 14 else "1"} for e in (10, 14, 15)]
    + [{"Entry": 17, "ContentTuningID": 2, "HealthModifier": "1"}],
    "area_table": [{"ID": 1, "ContinentID": 0}], "map": [{"ID": 0}, {"ID": 33, "InstanceType": 1}],
    "item_sparse": [{"ID": i, "Display": "Thing"} for i in (70, 71, 72, 73)], "hotfix_items": [{"ID": 74}],
    "quest_offers": [{"quest": 104, "how": "playerchoice_response"}],
    "bot_guide_step": [],
}


class Tables:
    def rows(self, name, ints, texts=""):
        return [tuple(int(r.get(c, 0)) for c in ints.split()) + tuple(r.get(c, "") for c in texts.split()) for r in TABLES.get(name, ())]


Creature = namedtuple("Creature", "name")
Quest = namedtuple("Quest", "tuning start_item drops")
Objective = namedtuple("Objective", "type object amount")
LOOT = {70: [10], 71: [11]}


def world():
    creatures = {e: Creature("Creature %d" % e) for e in (*range(10, 32), 60)}
    creatures[21] = Creature("[DNT] Kill Credit: Done")
    creatures[32] = Creature("Kill Credit: Used")
    creatures[23] = Creature("Creature 22")
    return SimpleNamespace(
        creatures=creatures, objects={}, quests={q: Quest(1, 0, ()) for q in (90, 100, 101, 102, 103, 104)},
        addon={100: (0, 90, 0, "")}, objectives={100: [Objective(0, 10, 8)]},
        killers={}, vendors={}, other_loot={}, reward_quest={73: 90}, start_items=set(), creature_questitem={}, go_questitem={},
        summons={("creature", 18): [(("creature", 10), "smart_scripts of 10")]}, summon_spells={}, credits={20: [(None, "event_scripts 5")], 32: [(("gameobject", 50), "use of gameobject 50")]},
        credit_spells={}, gives={}, item_spells={}, go_loot={}, loot_id_creatures={e: [e] for e in range(10, 32)},
        loot_ids=lambda store, item: LOOT.get(item, []) if store == "creature" else [],
        sources=lambda direct, spells: ([s for s in direct if s[0] != ("gameobject", 50)], [s for s in direct if s[0] == ("gameobject", 50)], set()), script=lambda kind, entry: "",
        name=lambda kind, entry: "%s %d" % (kind, entry))


def spawn(guid, entry, x=5.0, respawn=60, map_id=0, phase=0):
    return (guid, entry, map_id, x, 0.0, 0.0, phase, 0, respawn)


PROBE = tcworld.World(
    {"creature": [*(spawn(100 + i, 10, respawn=60) for i in range(8)), spawn(2, 11, 900), spawn(3, 12, map_id=1), spawn(4, 13, respawn=7200),
                  spawn(5, 14), spawn(6, 15), spawn(7, 16), spawn(40, 24), spawn(41, 25), spawn(8, 26, phase=500), spawn(9, 27, phase=501),
                  spawn(10, 28, phase=502), spawn(11, 29, phase=503), spawn(12, 30, phase=504), spawn(13, 17), spawn(14, 23),
                  spawn(15, 13, respawn=7200, map_id=33)], "gameobject": []},
    {"creature": [(9, 7)]}, [("starter", "creature", 100, 10), ("ender", "creature", 100, 60)], [], [],
    tcworld.Db2Facts({}, frozenset(), {}))
Scripts = namedtuple("Scripts", "find")

with tempfile.TemporaryDirectory() as tmp:
    (Path(tmp) / "ids.h").write_text("enum Ids { NPC_HELPER = 19000, NPC_PHASED = 19001, QUEST_BOARD = 103 };\n")
    (Path(tmp) / "boss.cpp").write_text('#include "ids.h"\nvoid Reset() { me->SummonCreature(NPC_HELPER, Position()); }\n'
                                        "bool Is(uint32 entry) { return entry == NPC_PHASED; }\n")
    SUMMONS = qt.ScriptSummons(Path(tmp))
check("C++ summons", SUMMONS.where, {19000: "boss.cpp:2"})
check("C++ quests", SUMMONS.quests, {103: "ids.h:1"})


def line(entry, role="target", kind="creature", actions=("kill",), quest=100, objective=1, typ=0, oid=None, order=5, **more):
    return {"role": role, "kind": kind, "entry": entry, "name": None, "map": 0, "quest": quest, "objective": objective, "objective_type": typ,
            "objective_id": entry if oid is None else oid, "actions": list(actions), "any_of": [], "point": [0.0, 0.0], "area": 1,
            "needs": [{"source": "rxp", "guide": "G", "faction": "Both", "orders": [order], "points": [[0.0, 0.0]]}], **more}


GIVERS = [line(10, "starter", quest=100, order=2), line(60, "ender", quest=100, order=9), line(10, "starter", quest=90, order=0),
          line(60, "ender", quest=90, order=1)]
CHECK = qt.TargetCheck(world(), Scripts(lambda n: "a.cpp:1" if n == 22 else ""), PROBE, Tables(), {1: (10, 20), 2: (30, 40)}, SUMMONS, GIVERS)


def found(entry, level=0, **more):
    return CHECK.classify(line(entry, **more), level)[:2]


for name, got, want in (
        ("ok", found(10), ("ok", "certain")),
        ("far", found(11), ("far", "certain")),
        ("another map", found(12), ("far", "certain")),
        ("long respawn", found(13), ("long_respawn", "certain")),
        ("an instance resets", CHECK.classify({**line(13), "map": 33})[0], "ok"),
        ("elite", found(14), ("too_hard", "certain")),
        ("an elite with the health of a normal creature", found(15), ("ok", "certain")),
        ("talked to, not fought", found(14, actions=("talk",)), ("ok", "certain")),
        ("level far above", found(17), ("too_hard", "certain")),
        ("the route's level counts", found(17, level=30), ("ok", "certain")),
        ("game event", found(16), ("event", "certain")),
        ("summoned by SmartAI", found(18), ("scripted", "certain")),
        ("summoned in C++", found(19000), ("scripted", "certain")),
        ("credit by a script", found(20), ("scripted", "certain")),
        ("credit marker", found(21), ("no_credit", "certain")),
        ("named by a C++ script", found(22, typ=3, actions=("talk",))[0], "no_spawn"),
        ("no spawn", found(31), ("no_spawn", "certain")),
        ("no template", found(999), ("no_template", "certain")),
        ("spawnDifficulties empty", found(24), ("phased", "certain")),
        ("manual spawn group", found(25), ("scripted", "certain")),
        ("phase of a quest not yet done", found(26), ("ok", "certain")),
        ("condition nobody can read", found(27), ("phased", "possible")),
        ("the other faction's phase, a guide for both", found(28), ("ok", "certain")),
        ("phase after the quest", found(29), ("phased", "certain")),
        ("phase nothing gives", found(30), ("phased", "certain")),
        ("item of a near creature", found(70, kind="item", typ=1), ("ok", "certain")),
        ("item of a far creature", found(71, kind="item", typ=1), ("far", "certain")),
        ("item nothing gives", found(72, kind="item", typ=1, quest=101), ("no_source", "possible")),
        ("item of a quest", found(73, kind="item", typ=1), ("ok", "certain")),
        ("a hotfix item is an item", found(74, kind="item", typ=1)[0], "no_source"),
        ("no such item", found(75, kind="item", typ=1), ("no_template", "certain")),
        ("starter", found(10, role="starter"), ("ok", "certain")),
        ("ender without a spawn", found(60, role="ender"), ("no_spawn", "certain")),
        ("no giver", found(101, role="starter", kind="quest", quest=101), ("no_giver", "certain")),
        ("quest offered by a player choice", found(104, role="starter", kind="quest", quest=104), ("scripted", "certain")),
        ("quest a script names", found(103, role="starter", kind="quest", quest=103), ("no_giver", "possible")),
        ("quest missing", found(105, role="starter", kind="quest", quest=105), ("no_giver", "certain"))):
    check(name, got, want)
check("the object that gives the credit", "gameobject 50, which has no spawn, gives the credit" in CHECK.classify(line(32))[2], True)
check("the same name near", "creature 23 of the same name stands 5 yd" in CHECK.classify(line(22, typ=3))[2], True)
check("horde phase, alliance guide", CHECK.classify({**line(28), "needs": [{**line(28)["needs"][0], "faction": "Alliance"}]})[0], "phased")

# --- the order of the routes ---
Row = namedtuple("Row", "source guide lo hi")
ORDER = qt.RouteOrder([Row("rxp", r"RestedXP Speed Leveling\ab) Undead Starter 2", 1, 10), Row("rxp", r"RestedXP Speed Leveling\bb) The Waking Shores", 10, 80),
                       Row("zygor", r"Leveling Guides\Legion (10-70)\Highmountain", 10, 70), Row("rxp", r"RestedXP Speed Leveling\bv) War Within Recap (H) 2", 70, 80),
                       Row("zygor", r"Leveling Guides\Midnight (80-90)\Harandar", 80, 90), Row("zygor", r"Leveling Guides\Classic (1-70)\Westfall", 10, 70)])
check("tiers", [ORDER.tier(s, g) for s, g in (*ORDER._pos, ("rxp", "Other"))], [0, 1, 1, 2, 3, 4, 5])

if FAILED:
    sys.exit(1)
print("quest-audit targets: ok")
