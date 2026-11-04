#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 799 offline tests: the scripted-event detector (C++ ScheduleEvent chain, AreaTrigger box, timed lists).

Run: `uv run --script tools/guide-compiler/tests/test_item799.py`. Small fixtures only: no DB, no client, no
trinitycore tree, no model call.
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

# The Westfall shape (zone_westfall.cpp): an areatrigger script pokes a trigger NPC's SetGUID, which schedules
# a chain of say events; the last one frees the thugs (SetImmuneToAll(false) + AttackStart).
CPP = """
// 5988 - Areatrigger
class at_demo : public AreaTriggerScript
{
public:
    at_demo() : AreaTriggerScript("at_demo") {}
    bool OnTrigger(Player* player, AreaTriggerEntry const* /*at*/) override
    {
        if (Creature* t = player->FindNearestCreature(Creatures::DemoTrigger, 50.0f, true))
            t->AI()->SetGUID(player->GetGUID(), 0);
        return true;
    }
};

enum Creatures { DemoTrigger = 42562 };

struct npc_other : public ScriptedAI
{
    void SetGUID(ObjectGuid const& guid, int32) override { _events.ScheduleEvent(Events::Wrong, 1s); }
};

struct npc_demo_trigger : public ScriptedAI
{
    void SetGUID(ObjectGuid const& guid, int32 /*id*/) override
    {
        if (!_inv.IsEmpty())
            return;
        _events.ScheduleEvent(Events::Say0, 0s);
    }
    void UpdateAI(uint32 diff) override
    {
        _events.Update(diff);
        while (uint32 eventId = _events.ExecuteEvent())
        {
            switch (eventId)
            {
                case Events::Say0:
                {
                    // ScheduleEvent(Events::Bogus, 99s) in a comment is ignored
                    _events.ScheduleEvent(Events::Say1, 5s);
                    break;
                }
                case Events::Say1:
                    _events.ScheduleEvent(Events::Say2, 8s + 500ms);
                    break;
                case Events::Say2:
                    _events.ScheduleEvent(Events::Say3, Seconds(2) + Milliseconds(250));
                    break;
                case Events::Say3:
                {
                    for (ObjectGuid const& guid : _guids)
                    {
                        thug->SetImmuneToAll(false);
                        thug->AI()->AttackStart(invoker);
                    }
                    break;
                }
                case Events::After:
                    _events.ScheduleEvent(Events::Say0, 5s);
                    break;
            }
        }
    }
};
"""


def write_tree(tmp_path, text):
    scripts = tmp_path / "server" / "scripts" / "EasternKingdoms"
    scripts.mkdir(parents=True)
    (scripts / "zone_demo.cpp").write_text(text)
    return str(tmp_path)


@pytest.mark.parametrize("expr,ms", [
    ("5s", 5000), ("8s + 500ms", 8500), ("0s", 0), ("Seconds(2) + Milliseconds(250)", 2250),
    ("std::chrono::seconds(3)", 3000), ("1min", 60000), ("1500", 1500), ("urand(1, 2) * IN_MILLISECONDS", None),
    ("delay", None), ("", None),
])
def test_duration(expr, ms):
    assert cg.cpp_duration_ms(expr) == ms


def test_chain_follows_at_hook_to_the_creature_struct(tmp_path):
    root = write_tree(tmp_path, CPP)
    index = cg.CppIndex(root)
    ms, ref, why = cg.cpp_hold_for_at(index, "at_demo", lambda entry: "npc_demo_trigger" if entry == 42562 else None)
    # 0 + 5 + 8.5 + 2.25 = 15.75 s; the other struct's SetGUID is not followed
    assert (ms, why) == (15750, "")
    assert ref.startswith("EasternKingdoms/zone_demo.cpp:")
    first, last = (int(n) for n in ref.split(":")[1].split("-"))
    assert 0 < first < last


def test_chain_without_the_creature_hint_takes_the_first_class_that_schedules(tmp_path):
    root = write_tree(tmp_path, CPP.replace("FindNearestCreature(Creatures::DemoTrigger", "FindNearestCreature(Nothing"))
    ms, ref, why = cg.cpp_hold_for_at(cg.CppIndex(root), "at_demo", lambda entry: None)
    # npc_other's SetGUID comes first and its chain is unresolved (no case); the next class resolves
    assert (ms, why) == (15750, "")


def test_at_script_that_acts_at_once_has_no_scene(tmp_path):
    direct = """
class at_direct : public AreaTriggerScript
{
public:
    at_direct() : AreaTriggerScript("at_direct") {}
    bool OnTrigger(Player* player, AreaTriggerEntry const*) override
    {
        player->CastSpell(player, 79184, true);
        return true;
    }
};
"""
    ms, ref, why = cg.cpp_hold_for_at(cg.CppIndex(write_tree(tmp_path, direct)), "at_direct", lambda e: None)
    assert (ms, why) == (0, "") and ref.endswith(":7")


def test_two_matching_classes_without_a_creature_hint_are_unresolved(tmp_path):
    copy = CPP[CPP.index("struct npc_demo_trigger"):].replace("npc_demo_trigger", "npc_demo_twin")
    twin = CPP.replace("FindNearestCreature(Creatures::DemoTrigger", "FindNearestCreature(Nothing") + copy
    ms, ref, why = cg.cpp_hold_for_at(cg.CppIndex(write_tree(tmp_path, twin)), "at_demo", lambda entry: None)
    assert ms is None and "not named by entry" in why


def _hold(text, **kw):
    cls = (0, len(text))
    entry = cg.cpp_method_body(text, cls, "Start")
    return cg.cpp_scene_hold(text, cls, entry, **kw)


def test_branch_loop_and_random_are_unresolved():
    base = """
    void Start() override { _events.ScheduleEvent(Events::A, 1s); }
    void Update() { switch (id) {
      case Events::A: %s break;
      case Events::B: _events.ScheduleEvent(Events::A, 1s); break;
      case Events::C: AttackStart(x); break;
    } }"""
    ok = _hold(base % "_events.ScheduleEvent(Events::C, 2s);")
    assert ok["ms"] == 3000
    assert "branch" in _hold(base % "_events.ScheduleEvent(Events::C, 2s); _events.ScheduleEvent(Events::B, 1s);")["why"]
    assert "branch" in _hold(base % "if (x) _events.ScheduleEvent(Events::C, 2s);")["why"]
    assert "branch" in _hold(base % "if (x) { _events.ScheduleEvent(Events::C, 2s); }")["why"]
    assert "loop" in _hold(base % "_events.ScheduleEvent(Events::B, 2s);")["why"]
    assert "random" in _hold(base % "_events.ScheduleEvent(Events::C, 2s, 4s);")["why"]
    assert "literal" in _hold(base % "_events.ScheduleEvent(Events::C, Seconds(delay));")["why"]


def test_credit_cast_ends_the_scene():
    text = """
    void Start() override { _events.ScheduleEvent(Events::A, 1s); }
    void Update() { switch (id) {
      case Events::A: _events.ScheduleEvent(Events::B, 4s); break;
      case Events::B: invoker->CastSpell(invoker, SPELL_CREDIT, true); _events.ScheduleEvent(Events::C, 9s); break;
      case Events::C: break;
    } }
    enum { SPELL_CREDIT = 79184 };"""
    assert _hold(text)["ms"] == 14000     # no marker: the last block (1 + 4 + 9 s)
    names = cg.cpp_credit_names(text, [79184])
    assert "SPELL_CREDIT" in names
    assert _hold(text, credit_names=names)["ms"] == 5000


# AreaTrigger 5988 from AreaTrigger.db2 (Westfall, the thugs behind the barn).
AT_5988 = {"ShapeType": 1, "PosX": -9857.6396, "PosY": 1335.99, "PosZ": 41.9025, "Radius": 0.0,
           "BoxLength": 14.8, "BoxWidth": 21.36, "BoxHeight": 12.53, "BoxYaw": 3.969}


def test_at_box_containment():
    assert cg.at_contains(AT_5988, -9857.327, 1329.669)            # the step's goto point
    assert cg.at_contains(AT_5988, -9857.327, 1329.669, 41.9)
    assert not cg.at_contains(AT_5988, -9857.327, 1329.669, 60.0)  # above the box
    assert not cg.at_contains(AT_5988, -9857.6, 1336.0 + 25)       # beyond its width
    assert not cg.at_contains(AT_5988, -9857.6 + 30, 1336.0)
    # the box is rotated: a point 9 yd out along local X is inside only on the long (width) axis
    yaw = AT_5988["BoxYaw"]
    import math
    ux, uy = math.cos(yaw), math.sin(yaw)
    along_length = (AT_5988["PosX"] + 9 * ux, AT_5988["PosY"] + 9 * uy)    # 9 > BoxLength/2 = 7.4
    along_width = (AT_5988["PosX"] - 9 * uy, AT_5988["PosY"] + 9 * ux)     # 9 < BoxWidth/2 = 10.68
    assert cg.at_contains(AT_5988, *along_length) != cg.at_contains(AT_5988, *along_width)


def test_at_sphere():
    sph = {"ShapeType": 0, "PosX": 0.0, "PosY": 0.0, "PosZ": 0.0, "Radius": 5.0}
    assert cg.at_contains(sph, 3, 3)
    assert not cg.at_contains(sph, 4, 4)
    assert not cg.at_contains({"ShapeType": 3}, 0, 0)


class FakeData:
    """The world DB's smart rows (id, event, param1, action, a1, a2) for the timed-list sum."""

    def __init__(self, rows):
        self.rows = rows

    def smart(self, entry, st):
        return self.rows.get((entry, st), [])

    def conversation_ms(self, cid):
        return {7: 12000}.get(cid)


def test_timed_list_sum_matches_the_livin_the_life_list():
    delays = [9300, 6500, 8000, 4000, 16000, 4100, 6400, 11400]
    rows = {(4250000, 9): [(i, 0, d, 85, 1, 0) for i, d in enumerate(delays)],
            (42500, 0): [(0, 54, 0, 80, 4250000, 0), (1, 28, 0, 11, 79274, 0)]}
    data = FakeData(rows)
    assert cg.smart_list_ms(data, 4250000) == (65700, "")
    assert cg.smart_hold(data, 42500, 0, cg.EVENT_START_EVENTS) == (65700, "smartai", "smartlist:4250000", "")
    # a nested list adds; a random list is unresolved; a conversation is its own source
    rows[(5, 9)] = [(0, 0, 1000, 80, 4250000, 0)]
    assert cg.smart_list_ms(data, 5) == (66700, "")
    rows[(6, 9)] = [(0, 0, 1000, 87, 1, 2)]
    assert cg.smart_list_ms(data, 6)[0] is None
    rows[(9, 0)] = [(0, 62, 0, 143, 7, 0)]
    assert cg.smart_hold(data, 9, 0, cg.EVENT_GOSSIP_EVENTS) == (12000, "conversation", "conversation:7", "")


def rec(order, action, quest, n, **kw):
    r = {"source": "zygor", "guide": "G", "order": order, "action": action, "quest_id": quest, "objective_index": n,
         "npc_id": None, "gameobject_id": None, "item_id": None}
    r.update(kw)
    return r


class ProxyData(FakeData):
    def __init__(self, objectives, creatures):
        super().__init__({})
        self._o, self._c = objectives, creatures

    def objectives(self, quests):
        return {q: v for q, v in self._o.items() if q in quests}

    def creatures(self, ids):
        return {i: self._c[i] for i in ids if i in self._c}


def test_proxy_classification():
    recs = [
        rec(1, "kill", 100, 1, npc_id=42387),                     # objective 42417 is not the named thug -> proxy
        rec(2, "kill", 101, 1, npc_id=500),                       # objective names the target -> not a candidate
        rec(3, "use", 102, 1, item_id=57761),                     # quest with no objectives -> candidate
        rec(4, "kill", 103, 1, npc_id=600),                       # KillCredit on the named creature -> not a candidate
        rec(5, "collect", 104, 1, item_id=9),                     # item objective, item named -> not a candidate
        rec(6, "talk", 105, None, npc_id=7),                      # no |q N: ignored
        rec(7, "turnin", 100, None),
        rec(8, "kill", 106, 1, npc_id=700),                       # a same-named variant of the objective's creature
        rec(9, "objective", 107, 1),                              # names nothing: nothing to compare
    ]
    data = ProxyData({100: [(0, 42417)], 101: [(0, 500)], 103: [(0, 601)], 104: [(1, 9)], 105: [(0, 1)],
                      106: [(0, 701)], 107: [(0, 1)]},
                     {600: {"kc": {601}}, 500: {"kc": set()}, 42387: {"kc": set()},
                      700: {"kc": set(), "name": "Horror"}, 701: {"kc": set(), "name": "Horror"}})
    out = cg.event_candidates(recs, data)
    assert [(c["quest"], c["why"]) for c in out] == [(100, "proxy"), (102, "no_objectives")]
    assert out[0]["npc"] == {42387}


# -- phase 2: the routes.sql columns carry only the in-scope events -------------------------------

def _ev(trigger, hold, src, end, ref=""):
    return {"event_trigger": trigger, "event_hold_ms": hold, "event_hold_src": src, "event_end": end, "event_ref": ref}


def test_event_sql_keeps_data_holds_and_attackable_waits():
    assert cg.event_sql_fields(_ev("use:57761", 65700, "smartai", "vehicle_exit", "smartlist:4250000")) == (
        "use", 57761, 65700, "smartai", "vehicle_exit", "smartlist:4250000")
    assert cg.event_sql_fields(_ev("areatrigger:5988", 37000, "cpp", "targets_attackable", "x.cpp:742-864")) == (
        "areatrigger", 5988, 37000, "cpp", "targets_attackable", "x.cpp:742-864")
    # a targets_attackable wait with no hold: the trigger is known, the hold column stays NULL
    assert cg.event_sql_fields(_ev("talk:42371", None, "none", "targets_attackable")) == (
        "talk", 42371, None, "none", "targets_attackable", None)


@pytest.mark.parametrize("ev", [
    _ev("unknown", None, "unresolved", "targets_attackable"),       # no trigger
    _ev("use:1", None, "unresolved", "credit"),                      # unresolved hold
    _ev("talk:2", None, "none", "credit"),                           # hold-none credit
    _ev("click:3", 0, "smartai", "credit"),                          # a zero hold is no hold
    _ev("areatrigger:4", None, "unresolved", "vehicle_exit"),        # unresolved, not attackable
])
def test_event_sql_nulls_out_of_scope(ev):
    assert cg.event_sql_fields(ev) == cg.EVENT_SQL_NULL


def test_event_columns_close_the_insert():
    r = {"source": "zygor", "guide": "G", "faction": "Alliance", "order": 21, "action": "kill", "raw": "kill Thug##42387+",
         "quest_id": 26232, "objective_index": 1, "npc_id": 42387, "coords": None, "bound": True}
    r.update(_ev("areatrigger:5988", 37000, "cpp", "targets_attackable", "EasternKingdoms/zone_westfall.cpp:742-864"))
    sql = cg.step_insert_sql(1, r)
    assert ",sticky_orders,event_trigger,event_trigger_id,event_hold_ms,event_hold_src,event_end,event_ref,spell_id)" in sql
    assert sql.rstrip().endswith(
        ",1,NULL,'areatrigger',5988,37000,'cpp','targets_attackable','EasternKingdoms/zone_westfall.cpp:742-864',NULL);")


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
