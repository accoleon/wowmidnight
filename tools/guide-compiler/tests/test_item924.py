#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 924 offline tests: a leveling kill row whose npc this world never spawns takes a spawned creature
(the line's own other ids, else the creatures crediting its objective within 300 yd), and a prose kill line
takes its ids from its `|kill` segment.

Run: `uv run --script tools/guide-compiler/tests/test_item924.py`. No DB, no client, no model call.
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

MON, BAR = cg.QUEST_OBJECTIVE_MONSTER, cg.QUEST_OBJECTIVE_PROGRESS_BAR
HIDDEN, PART = cg.QUEST_OBJECTIVE_FLAG_HIDDEN, cg.QUEST_OBJECTIVE_FLAG_PART_OF_PROGRESS_BAR


def row(npc, quest=30075, obj=1, ids=None, at=(870, 0.0, 0.0), action="kill"):
    r = {"guide": "G", "action": action, "quest_id": quest, "objective_index": obj, "npc_id": npc, "npc_name": "n"}
    if ids:
        r["npc_ids"] = list(ids)
    if at:
        r["map_id"], r["world_x"], r["world_y"] = at
    return r


def test_the_30075_line_takes_its_spawned_second_id():
    # kill Ale-Addled Hozen##57672, Mischievous Virmen##57671 |q 30075/1: 57672 has no spawn here.
    r = row(57672, ids=[57672, 57671])
    c = cg.resolve_unspawned_kill_ids([r], {}, {}, {57671: [(870, 45.0, 0.0)]})
    assert c["line_id"] == 1
    assert (r["npc_id"], r["npc_ids"], r["npc_id_zygor"], r["kill_id_how"]) == (57671, [57671, 57672], 57672, "line_id")


def test_the_line_id_spawning_nearest_the_row_wins():
    r = row(1, ids=[1, 2, 3])
    cg.resolve_unspawned_kill_ids([r], {}, {}, {2: [(870, 500.0, 0.0)], 3: [(870, 20.0, 0.0)]})
    assert r["npc_ids"] == [3, 1, 2]


def test_a_spawned_npc_and_a_dungeon_row_are_left_alone():
    spawned = row(5, ids=[5, 6])
    dungeon = dict(row(1, ids=[1, 2]), instance_map=36)
    c = cg.resolve_unspawned_kill_ids([spawned, dungeon], {}, {}, {5: [(870, 0, 0)], 2: [(870, 0, 0)]})
    assert sum(c.values()) == 0 and spawned["npc_id"] == 5 and dungeon["npc_id"] == 1


def test_the_objective_creditors_within_300_yd_nearest_first():
    # 36085/2 Adherent Skystriker 84111 (0 spawns); 84158 Adherent Stormblade credits 84111 by KillCredit.
    objectives = {36085: [(MON, 84000, 0), (MON, 84111, 0)]}
    crediting = {84111: {84158, 84106}}
    spawns = {84158: [(1116, 4.0, 0.0)], 84106: [(1116, 250.0, 0.0)]}
    r = row(84111, quest=36085, obj=2, at=(1116, 0.0, 0.0))
    c = cg.resolve_unspawned_kill_ids([r], objectives, crediting, spawns)
    assert c["objective_credit"] == 1
    assert (r["npc_id"], r["npc_ids"], r["npc_id_zygor"]) == (84158, [84158, 84106], 84111)


def test_a_creditor_past_300_yd_or_on_another_map_does_not_count():
    objectives = {58756: [(MON, 162585, 0)]}
    crediting = {162585: {163379}}
    far = row(153255, quest=58756, at=(870, 0.0, 0.0))
    cg.resolve_unspawned_kill_ids([far], objectives, crediting, {163379: [(870, 3297.0, 0.0)]})
    assert far["npc_id"] == 153255 and far["kill_credit_unresolved"] == "nearest_creditor_3297_yd"
    off = row(153255, quest=58756, at=(870, 0.0, 0.0))
    cg.resolve_unspawned_kill_ids([off], objectives, crediting, {163379: [(1, 0.0, 0.0)]})
    assert off["kill_credit_unresolved"] == "creditor_off_map"


def test_the_objective_entry_itself_counts_only_under_the_row_npc_name():
    # 27831 'kill Nyxondra##46658': the objective creature 46861 is also named Nyxondra and spawns.
    nyx = row(46658, quest=27831)
    cg.resolve_unspawned_kill_ids([nyx], {27831: [(MON, 46861, 0)]}, {}, {46861: [(870, 10.0, 0.0)]},
                                  {46658: "Nyxondra", 46861: "Nyxondra"})
    assert nyx["npc_id"] == 46861 and nyx["kill_id_how"] == "objective_credit"
    # 31394 'kill Spirit of Hatred##64744': the objective entry that spawns is Xuen, a friendly NPC.
    xuen = row(64744, quest=31394)
    cg.resolve_unspawned_kill_ids([xuen], {31394: [(MON, 64528, 0)]}, {}, {64528: [(870, 10.0, 0.0)]},
                                  {64744: "Spirit of Hatred", 64528: "Xuen"})
    assert xuen["npc_id"] == 64744 and xuen["kill_credit_unresolved"] == "no_spawned_creditor"


def test_the_objective_index_skips_hidden_objectives():
    # Zygor's /2 is the second objective the client shows; a HIDDEN one does not count.
    objectives = [(MON, 10, 0), (MON, 99, HIDDEN), (MON, 20, 0)]
    assert cg.objective_credit_entries(objectives, 2) == {20}
    assert cg.objective_credit_entries(objectives, 3) is None


def test_a_progress_bar_is_credited_by_its_part_objectives():
    # 39424 'Feltotem vanquished': the bar adds up the hidden PART_OF_PROGRESS_BAR objectives.
    objectives = [(BAR, 0, 0), (MON, 95290, HIDDEN | PART), (2, 243539, HIDDEN | PART), (MON, 96621, 3)]
    assert cg.objective_credit_entries(objectives, 1) == {95290}


def test_a_step_with_an_interaction_row_on_the_quest_is_left_to_the_event_pass():
    # 44815: 'Use the Telemancy Orbs on groups of Loyalist Sycophants |use ...' + 'kill 20 Loyalist Sycophant##113705'.
    use = {"source": "zygor", "guide": "G", "order": 7, "action": "use", "quest_id": 44815, "item_id": 142401}
    kill = dict(row(113705, quest=44815), source="zygor", order=7)
    cg.resolve_unspawned_kill_ids([use, kill], {44815: [(MON, 113705, 0)]}, {113705: {111489}},
                                  {111489: [(870, 5.0, 0.0)]})
    assert kill["npc_id"] == 113705 and kill["kill_credit_unresolved"] == "event_step"


def test_unresolved_reasons():
    rows = [row(1, quest=1), row(2, quest=2), row(3, quest=3), row(4, quest=4, at=None),
            row(5, quest=None, obj=None)]
    objectives = {1: [(MON, 1, 0)], 2: [(1, 7, 0)], 4: [(MON, 4, 0)]}
    crediting = {4: {40}}
    cg.resolve_unspawned_kill_ids(rows, objectives, crediting, {40: [(870, 0, 0)]})
    assert [r["kill_credit_unresolved"] for r in rows] == [
        "no_spawned_creditor", "not_a_kill_objective", "not_a_kill_objective", "no_point", "no_objective"]


def test_a_prose_kill_line_takes_its_ids_from_the_kill_segment():
    line = "Kill Deeps enemies around this area |kill Deeps Larva##215733,Deeps Spitter##215735"
    assert cg.line_target_ids(line, "kill") == [("Deeps Larva", 215733), ("Deeps Spitter", 215735)]
    assert cg.line_target_ids(line) == []
    own = "kill Ale-Addled Hozen##57672, Mischievous Virmen##57671 |q 30075/1"
    assert [i for _n, i in cg.line_target_ids(own, "kill")] == [57672, 57671]


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
