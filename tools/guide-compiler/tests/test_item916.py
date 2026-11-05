#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 916 offline tests: a step's interaction cues survive (12848) and a multi-id target line keeps every id.

Run: `uv run --script tools/guide-compiler/tests/test_item916.py`. Fixtures only: no DB, no client, no model call.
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

ALLIANCE = """step
accept The Endless Hunger##12848 |goto Plaguelands: The Scarlet Enclave/0 48,28.5
step
click Acherus Soul Prison##8115
|tip They look like horned skulls on the wall.
Watch the dialogue
kill Unworthy Initiate##29565, Unworthy Initiate##29567
Dominate an Unworthy Initiate |q 12848/1 |goto Plaguelands: The Scarlet Enclave/0 48.50,28.98
step
label "Fill_The_Dead_Ringer"
kill Abyssal Prophet##137212, Abyssal Zealot##137215, Charged Gale##137189, Fallen Hullwarden##137202, Twisted Current##137188
Fill the Dead Ringer |q 51278/1 |goto Stormsong Valley/0 72.93,31.11
step
click Some Crate##777, Other Crate##778 |q 5/1 |goto Elwynn Forest/0 10,10
"""

HORDE = ALLIANCE.replace("kill Unworthy Initiate##29565, Unworthy Initiate##29567", "kill Unworthy Initiate##29565")


def parse(text):
    return cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, text)


def rows(text, action):
    return [r for r in parse(text) if r["action"] == action]


def test_line_target_ids_in_line_order_with_names():
    assert cg.line_target_ids("kill A b##1, C d##2 |q 5/1") == [("A b", 1), ("C d", 2)]
    assert cg.line_target_ids("kill A##1, A##1") == [("A", 1)]
    assert cg.line_target_ids("kill Foo |q 5/1") == []


def test_alliance_kill_row_keeps_both_ids():
    (k,) = [r for r in rows(ALLIANCE, "kill") if r["quest_id"] == 12848]
    assert k["npc_id"] == 29565 and k["npc_ids"] == [29565, 29567]


def test_horde_single_id_line_has_no_npc_ids():
    (k,) = [r for r in rows(HORDE, "kill") if r["quest_id"] == 12848]
    assert k["npc_id"] == 29565 and "npc_ids" not in k


def test_stormsong_line_keeps_five_ids():
    (k,) = [r for r in rows(ALLIANCE, "kill") if r["quest_id"] == 51278]
    assert k["npc_id"] == 137212
    assert k["npc_ids"] == [137212, 137215, 137189, 137202, 137188]


def test_click_line_keeps_every_object_id_without_a_world_db():
    (c,) = [r for r in rows(ALLIANCE, "click") if r["quest_id"] == 5]
    assert c["gameobject_id"] == 777 and c["gameobject_ids"] == [777, 778]


def test_override_repoints_the_first_slot_only():
    (k,) = [r for r in rows(ALLIANCE, "kill") if r["quest_id"] == 12848]
    done, stale = cg.apply_kill_overrides([k], [("G*", 12848, 1, 29565, 29520, "x")])
    assert done == 1 and k["npc_id"] == 29520 and k["npc_ids"] == [29520, 29567]


def test_sql_column_only_behind_the_flag():
    (k,) = [r for r in rows(ALLIANCE, "kill") if r["quest_id"] == 51278]
    k["instance_map"] = None
    off, on = cg.step_insert_sql(1, k), cg.step_insert_sql(1, k, True)
    assert "npc_ids" not in off
    assert on.endswith(",'137212,137215,137189,137202,137188');\n") and ",npc_ids)" in on
    k29 = [r for r in rows(HORDE, "kill") if r["quest_id"] == 12848][0]
    k29["instance_map"] = None
    assert cg.step_insert_sql(1, k29, True).endswith(",NULL);\n")


# -- the event candidacy ----------------------------------------------------------------------------------

class Data:
    def __init__(self, objectives, creatures):
        self._o, self._c = objectives, creatures

    def objectives(self, quests):
        return {q: v for q, v in self._o.items() if q in quests}

    def creatures(self, ids):
        return {i: self._c[i] for i in ids if i in self._c}


def _records(text):
    recs = parse(text)
    for r in recs:
        r["source"] = "zygor"
        r["guide"] = "G\\One"
    return recs


IMMUNE = {"flags": 0x100, "kc": {29519}, "name": "Unworthy Initiate", "spawned": True}
ATTACKABLE = {"flags": 0, "kc": {29519}, "name": "Unworthy Initiate", "spawned": True}


@pytest.mark.parametrize("text", [ALLIANCE, HORDE])
def test_12848_is_an_immune_target_event(text):
    creat = {29565: IMMUNE, 29567: IMMUNE}
    out = [c for c in cg.event_candidates(_records(text), Data({12848: [(0, 29519)]}, creat)) if c["quest"] == 12848]
    assert [(c["why"], c["n"]) for c in out] == [("immune_target", 1)]


def test_12848_resolves_to_the_click_event_ending_when_targets_attackable():
    class D(Data):
        def credit_spells(self, q, o):
            return set()

        def smart(self, e, st):
            return []

        def go_script(self, go):
            return ""

        def areatriggers(self, m):
            return []

        def scripted_ats(self):
            return set()

    recs = _records(ALLIANCE)
    data = D({12848: [(0, 29519)]}, {29565: IMMUNE, 29567: IMMUNE})
    (cand,) = [c for c in cg.event_candidates(recs, data) if c["quest"] == 12848]
    ev = cg.resolve_event(data, cand, data.creatures([29565, 29567]))
    click = [r for r in cand["step"] if r["action"] == "click"][0]
    assert ev["event_trigger"] == "click:%d" % click["gameobject_id"]
    assert ev["event_end"] == "targets_attackable"
    assert cg.event_in_scope(ev)


def test_attackable_kill_credit_target_is_still_no_candidate():
    creat = {29565: ATTACKABLE, 29567: ATTACKABLE}
    out = [c for c in cg.event_candidates(_records(ALLIANCE), Data({12848: [(0, 29519)]}, creat))
           if c["quest"] == 12848]
    assert out == []


def test_immune_target_without_an_interaction_row_is_no_candidate():
    text = "step\nkill Unworthy Initiate##29565 |q 12848/1 |goto Elwynn Forest/0 10,10\n"
    out = cg.event_candidates(_records(text), Data({12848: [(0, 29519)]}, {29565: IMMUNE}))
    assert out == []


def _rebind(recs, action, quest):
    """Give the `action` row its own quest, as a row of another quest in the same step has."""
    for r in recs:
        if r["action"] == action:
            r["quest_id"] = quest
    return recs


def test_turnin_talk_of_another_quest_never_triggers():
    text = "step\ntalk Yrel##75804\nkill Initiate##29565 |q 33722/1 |goto Talador/0 10,10\n"
    recs = _rebind(_records(text), "talk", 99)
    out = cg.event_candidates(recs, Data({33722: [(0, 29519)], 99: []}, {29565: IMMUNE}))
    assert [c for c in out if c["quest"] == 33722] == []


def test_questless_talk_beside_a_turnin_is_no_trigger():
    text = ("step\ntalk Yrel##75804\nturnin Some Quest##34095\n"
            "kill Initiate##29565 |q 33722/1 |goto Talador/0 10,10\n")
    recs = _records(text)
    next(r for r in recs if r["action"] == "talk")["quest_id"] = None
    out = cg.event_candidates(recs, Data({33722: [(0, 29519)], 34095: []}, {29565: IMMUNE}))
    assert [c for c in out if c["quest"] == 33722] == []


def test_other_quests_talk_row_is_no_trigger():
    text = "step\ntalk Grinslicer##81055\nkill Initiate##29565 |q 34012/1 |goto Gorgrond/0 10,10\n"
    recs = _rebind(_records(text), "talk", 36574)
    out = cg.event_candidates(recs, Data({34012: [(0, 29519)], 36574: [(0, 1)]}, {29565: IMMUNE}))
    assert [c for c in out if c["quest"] == 34012] == []


def test_trigger_is_the_row_bound_to_the_quest():
    text = ("step\nclick Grove Seedling##184631\nclick Thunderspike##184729\n"
            "kill Initiate##29565 |q 10526/1 |goto Blade's Edge Mountains/0 10,10\n")
    recs = _records(text)
    next(r for r in recs if r.get("gameobject_id") == 184631)["quest_id"] = 10457
    data = Data({10526: [(0, 29519)], 10457: [(2, 5)]}, {29565: IMMUNE})
    (cand,) = [c for c in cg.event_candidates(recs, data) if c["quest"] == 10526]
    assert cand["why"] == "immune_target" and cand["trigger"]["gameobject_id"] == 184729

    class D(Data):
        def credit_spells(self, q, o):
            return set()

        def smart(self, e, st):
            return []

        def go_script(self, go):
            return ""

    ev = cg.resolve_event(D(data._o, data._c), cand, data.creatures([29565]))
    assert ev["event_trigger"] == "click:184729"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
