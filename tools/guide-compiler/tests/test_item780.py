#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 780 offline tests: id-less Zygor talk lines bind to the block's `talk ...##<id>`, else by name.

Run: `uv run --script tools/guide-compiler/tests/test_item780.py`. No DB, no client, no model call
(the world-data lookups are stubbed).
"""

import importlib.util
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)

GUIDE = """step
talk Baros Alexston##79243
Speak with Baros to Build your Garrison |q 34586/1 |goto Lunarfall/0 32.71,34.04
talk Rokhan##78487 |goto Frostwall/0 51.26,51.35 |only if garrisonlvl(1)
step
Speak to Kelestra |q 80069/1 |goto Amirdrassil/0 72.43,72.21
talk Kelestra##210000
step
talk Elder Tsulan##63542
talk Elder Shiao##63535
Speak with Elder Shiao |q 30513/2 |goto Kun-Lai Summit/0 61.20,82.22
step
talk Exarch Yrel##93632
talk Farseer Drek'Thar##93633
Speak With Your Allies and Break the Barrier |q 39394/1 |goto Tanaan Jungle/0 62.70,31.10
step
talk Niya
turnin Recovering the Animacones##60647
"""


def _talks():
    recs = cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, GUIDE)
    return [(r["order"], r["npc_id"], r["npc_name"], r.get("talk_bound"))
            for r in recs if r["action"] == "talk" and "##" not in r["raw"]]


def test_idless_talk_binds_to_the_block():
    assert _talks() == [
        (0, 79243, "Baros Alexston", "block_name"),     # the other id is a different NPC; name decides
        (1, 210000, "Kelestra", "block"),                # the id line may follow the prose
        (2, 63535, "Elder Shiao", "block_name"),         # whole name beats one shared word
        # step 3's `Speak With Your Allies ...` names neither talk NPC: target-less text covered by the
        # two bound talk rows, it emits no row (item 921)
        (4, None, "Niya", None),                         # no id in the block: left to the name pass
    ]


def test_name_candidates():
    assert cg.talk_name_candidates("talk Baine Bloodhoof") == ["Baine Bloodhoof"]
    assert cg.talk_name_candidates("Speak with the Agitated Stoneborn |q 64090/2") == [
        "Agitated Stoneborn", "Agitated"]
    assert cg.talk_name_candidates("Speak with Moz on the Second Floor |q 84376/2")[-2:] == ["Moz on", "Moz"]


def _row(raw, order, quest=None, action="talk", point=None):
    r = {"source": "zygor", "guide": "G", "faction": None, "order": order, "action": action,
         "raw": raw, "quest_id": quest, "npc_id": None, "npc_name": None}
    if point:
        r.update(map_id=point[0], world_x=point[1], world_y=point[2])
    return r


def test_name_pass(monkeypatch):
    names = {"niya": {1, 2, 3}, "kinduru": {50}, "brena": {7, 8}, "thrall": {10, 11}, "taelia": {20, 21}}
    spawns = {7: [(2444, 0.0, 0.0)], 8: [(2444, 5000.0, 0.0)], 20: [(1643, 900.0, 0.0)], 21: [(0, 0.0, 0.0)]}
    monkeypatch.setattr(cg, "load_creature_names", lambda db, ns: {n: names[n] for n in ns if n in names})
    monkeypatch.setattr(cg, "world_points", lambda db, kind, es: spawns)
    monkeypatch.setattr(cg, "creature_givers", lambda db, qs: {60647: {"S": set(), "E": {2}}})
    recs = [
        _row("talk Niya", 0), _row("turnin Recovering the Animacones##60647", 0, 60647, "turnin"),
        _row("talk Kinduru", 1),
        _row("Speak to Brena |q 65850/1", 2, 65850, point=(2444, 10.0, 0.0)),
        _row("talk Taelia", 3), _row("Kill things", 3, action="objective", point=(1643, 0.0, 0.0)),
        _row("talk Thrall", 4),
        _row("Talk to NPCs around this area", 5),
    ]
    counts = cg.resolve_talk_npc_names(recs, "stub")
    talks = [(r["order"], r["npc_id"], r["talk_bound"]) for r in recs if r["action"] == "talk"]
    assert talks == [(0, 2, "name_quest"), (1, 50, "name"), (2, 7, "name_spawn"), (3, 20, "name_map"),
                     (4, None, "name_ambiguous"), (5, None, "name_unknown")]
    assert recs[3]["npc_name"] == "Brena"
    assert counts["name_quest"] == 1 and counts["name_unknown"] == 1


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
