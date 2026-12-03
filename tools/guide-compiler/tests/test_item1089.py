#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1089 offline tests: the Midnight intro compiles into steps a bot can run.

`|outvehicle` marks its row (`out_vehicle`), an id-less `click <name>` resolves its gameobject by the quest's
gameobject objectives or by a unique name that is spawned (an ambiguous or unspawned name stays unresolved), and a
`clicknpc` on a vehicle creature (world data only) sets `in_vehicle`.

Run: `uv run --script tools/guide-compiler/tests/test_item1089.py`. Fixtures only: no DB, no client, no model call.
"""

import importlib.util
import os
import sys
from collections import Counter, defaultdict

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)

GUIDE = {"source": "zygor", "guide": "G\\Intro"}

GAMEOBJECTS = {507947: "Sun-Blessed Ballista", 519447: "Sun-Blessed Ballista", 519448: "Sun-Blessed Ballista",
               553848: "Staff of Disintegration", 180602: "Translocation Portal", 180603: "Translocation Portal"}


def go_index(spawned=(553848,)):
    names = defaultdict(set)
    for entry, name in GAMEOBJECTS.items():
        names[name].add(entry)
    return set(GAMEOBJECTS), names, dict(GAMEOBJECTS), {}, set(spawned)


# quest -> [(Type, ObjectID)]: 86780's objectives 7-10 are gameobjects (519449 is not in this world), 86848's are items.
COLLECT_FIX = ({86780: [(0, 238756), (2, 507947), (2, 519447), (2, 519448), (2, 519449)],
                86848: [(0, 240919), (1, 238807)]}, {}, set())

BODY = """step
clicknpc Parhelion Lightguard##238756+
click Sun-Blessed Ballista+
|tip Wooden artillery machines.
Hinder the Attacking Void Forces |q 86780/1 |goto Isle of Quel Danas (Intro)/1 30.56,77.08
step
click Staff of Disintegration
|tip Inside the building.
Collect the Weapon |q 86848/1 |goto Isle of Quel Danas (Intro)/0 44.80,24.20 |count 1 hidden
step
click Translocation Portal
|tip Upstairs inside the building.
Collect the Weapon |q 86848/1 |goto Isle of Quel Danas (Intro)/0 44.76,23.83 |count 2 hidden
step
clicknpc Empowered Dragonhawk##237221
Mount an Empowered Dragonhawk |q 86806/1 |goto Isle of Quel Danas (Intro)/0 41.03,58.17
step
Watch the dialogue
Return to Lor'themar Theron |outvehicle |goto Isle of Quel Danas (Intro)/0 41.05,57.25 |q 86806 |notravel
step
clicknpc Empowered Dragonhawk##237388
Escape on the Dragonhawk |q 86850/1 |goto Isle of Quel Danas (Intro)/0 39.69,16.43
step
clicknpc Barkeep Bob##555
Chat with the barkeep |q 5/1 |goto Elwynn Forest/0 10,10
step
clicknpc Weapon Rack##556
Begin the ride |invehicle |q 6/1 |goto Elwynn Forest/0 11,11
"""


def rows(body=BODY, index=None, vehicles=None, stats=None):
    cg.CLICK_NAME_AMBIGUOUS.clear()
    return cg.parse_zygor_steps(GUIDE, body, index if index is not None else go_index(), stats, None, None, COLLECT_FIX, vehicles)


def test_outvehicle_row_is_marked_and_keeps_its_walk():
    out = rows()
    (r,) = [r for r in out if "outvehicle" in r["raw"]]
    assert r["out_vehicle"] == 1
    assert r["in_vehicle"] == 0 and r["action"] == "objective"
    assert r["quest_id"] == 86806 and r["coords"]["x"] == 41.05
    assert not any("out_vehicle" in x for x in out if "outvehicle" not in x["raw"])


def test_idless_click_resolves_by_the_quests_gameobject_objectives():
    (r,) = [r for r in rows() if r["raw"].startswith("click Sun-Blessed")]
    assert r["action"] == "click" and r["gameobject_id"] == 507947
    assert r["gameobject_ids"] == [507947, 519447, 519448]
    assert r["gameobject_name"] == "Sun-Blessed Ballista"
    assert (r["quest_id"], r["objective_index"]) == (86780, 1)
    assert r["coords"]["x"] == 30.56


def test_spawned_objective_object_stands_for_its_name():
    (r,) = [r for r in rows(index=go_index(spawned={519447})) if r["raw"].startswith("click Sun-Blessed")]
    assert r["gameobject_id"] == 519447 and r["gameobject_ids"][0] == 519447


def test_idless_click_resolves_by_its_unique_spawned_name():
    (r,) = [r for r in rows() if r["raw"] == "click Staff of Disintegration"]
    assert r["action"] == "click" and r["gameobject_id"] == 553848
    assert (r["quest_id"], r["objective_index"]) == (86848, 1)


def test_unspawned_unique_name_no_objective_names_stays_unresolved():
    stats = Counter()
    out = rows(index=go_index(spawned=()), stats=stats)
    (pending,) = [r for r in out if r["raw"] == "click Staff of Disintegration"]
    assert pending["_click_name"]["drops"]          # kept only if a spellclick creature of the name takes it
    assert stats["click_name_unspawned"] == 1
    cg.resolve_click_spellclick_creatures(out, {}, {}, [], None)
    assert not [r for r in out if r["raw"] == "click Staff of Disintegration"]
    assert not cg.CLICK_NAME_AMBIGUOUS or all(n != "Staff of Disintegration" for _g, _o, n, _c in cg.CLICK_NAME_AMBIGUOUS)


def test_unspawned_unique_name_the_quest_names_resolves():
    idx = go_index(spawned=())
    assert cg.resolve_click_by_name(idx, "Staff of Disintegration", [(2, 553848)])[:2] == (553848, "name")
    assert cg.resolve_click_by_name(idx, "Staff of Disintegration", [(1, 553848)])[:2] == (None, "unspawned")


def test_ambiguous_name_is_not_guessed_and_is_reported():
    stats = Counter()
    out = rows(stats=stats)
    # Item 1150: the row waits for the world points (`_click_pending`, resolve_click_name_spawns) as an objective.
    assert not [r for r in out if r["raw"] == "click Translocation Portal" and r["action"] == "click"]
    assert not [r for r in out if r["action"] == "click" and r["gameobject_id"] in (180602, 180603)]
    assert stats["click_name_ambiguous"] == 1
    assert cg.CLICK_NAME_AMBIGUOUS == [("G\\Intro", 2, "Translocation Portal", 2)]


def test_idless_click_with_no_quest_or_no_world_stays_prose():
    # Item 1150: a no-pair `click <name>` resolves by its unique spawned name too; an unspawned one stays prose.
    assert [r["gameobject_id"] for r in rows(body="step\nclick Staff of Disintegration\nstep\n")] == [553848]
    assert not rows(index=go_index(spawned=()), body="step\nclick Staff of Disintegration\nstep\n")
    assert cg.resolve_click_by_name(None, "Staff of Disintegration", None)[0] is None


def test_name_resolution_ignores_plus_case_and_plural():
    idx = go_index()
    assert cg.resolve_click_by_name(idx, "Staff of Disintegration+", None)[:2] == (553848, "name")
    assert cg.resolve_click_by_name(idx, "staff of disintegrations", None)[:2] == (553848, "name")
    assert cg.resolve_click_by_name(idx, "Translocation Portal", [(2, 180603)])[:3] == (180603, "objective", [])
    assert cg.resolve_click_by_name(idx, "Translocation Portal", [(1, 180603)])[1] == "ambiguous"


def test_clicknpc_block_text_alone_does_not_board():
    out = rows()
    for npc in (237221, 237388, 556):        # `Mount an ...`, `Escape on the ...`, an `|invehicle` line
        (r,) = [r for r in out if r["npc_id"] == npc]
        assert r["in_vehicle"] == 0 and r["action"] == "talk"


def test_clicknpc_boards_a_vehicle_creature_from_world_data():
    body = "step\nclicknpc Gryphon##777\nSpeak |q 7/1 |goto Elwynn Forest/0 1,1\n"
    assert rows(body=body)[0]["in_vehicle"] == 0
    assert rows(body=body, vehicles={777})[0]["in_vehicle"] == 1


def test_plain_clicknpc_stays_a_talk():
    (r,) = [r for r in rows() if r["raw"].startswith("clicknpc Barkeep")]
    assert r["action"] == "talk" and r["in_vehicle"] == 0


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
