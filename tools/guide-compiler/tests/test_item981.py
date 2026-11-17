#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 981 offline tests: a plain `objective` step whose credit comes from a server-spawned areatrigger.

Run: `uv run --script tools/guide-compiler/tests/test_item981.py`. Fixtures only: no DB, no client, no
trinitycore tree, no model call.
"""

import importlib.util
import math
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)

# zone_stormwind_city.cpp, trimmed: the AreaTriggerAI creates the conversation through an enum constant; the
# conversation's ConversationAI credits the objective at the end of line 19486.
CPP = """
enum StormwindData
{
    CONVERSATION_START_COUNCIL_TIDES_OF_WAR = 4857,
    NPC_ANDUIN_TIDES_OF_WAR                 = 120756,
};

// 55 - Stormwind Keep - Tides of War
struct at_stormwind_keep_tides_of_war : AreaTriggerAI
{
    at_stormwind_keep_tides_of_war(AreaTrigger* areatrigger) : AreaTriggerAI(areatrigger) { }

    void OnUnitEnter(Unit* unit) override
    {
        Player* player = unit->ToPlayer();
        if (!player)
            return;

        // Conversation::CreateConversation(999, unit) in a comment is ignored
        Conversation::CreateConversation(CONVERSATION_START_COUNCIL_TIDES_OF_WAR, unit, unit->GetPosition(), unit->GetGUID(), nullptr, false);
    }
};

// 4857 - Conversation
class conversation_start_council_tides_of_war : public ConversationAI
{
public:
    enum Events { EVENT_JAINA_WALK = 1, EVENT_KILL_CREDIT };
    enum ConversatonData
    {
        CONVO_LINE_JAINA_WALK       = 19485,
        CONVO_LINE_JAINA_CREDIT     = 19486,
    };

    void OnStart() override
    {
        if (Milliseconds const* t = conversation->GetLineStartTime(loc, CONVO_LINE_JAINA_WALK))
            _events.ScheduleEvent(EVENT_JAINA_WALK, *t);

        _events.ScheduleEvent(EVENT_KILL_CREDIT, conversation->GetLineEndTime(loc, CONVO_LINE_JAINA_CREDIT));
    }

    void OnUpdate(uint32 diff) override
    {
        switch (_events.ExecuteEvent())
        {
            case EVENT_JAINA_WALK:
                break;
            case EVENT_KILL_CREDIT:
                player->KilledMonsterCredit(NPC_ANDUIN_TIDES_OF_WAR);
                break;
        }
    }
};
"""

# the same hook with a non-literal conversation id
CPP_VARIABLE = CPP.replace("CreateConversation(CONVERSATION_START_COUNCIL_TIDES_OF_WAR,", "CreateConversation(convId,")

SPAWN_55 = {"spawn": 55, "x": -8390.38, "y": 319.124, "z": 147.014, "o": 0.0, "shape": 1,
            "sd0": 20.0, "sd1": 20.0, "sd2": 12.0, "script": "at_stormwind_keep_tides_of_war",
            "at_id": 44, "smart_type": 12, "smart": False}
POINT = (0, -8379.59, 328.225)


def write_tree(tmp_path, text):
    scripts = tmp_path / "server" / "scripts" / "EasternKingdoms"
    scripts.mkdir(parents=True)
    (scripts / "zone_stormwind_city.cpp").write_text(text)
    return str(tmp_path)


class Data:
    """The EventData surface resolve_event and event_candidates read, from fixtures."""

    def __init__(self, cpp_root, spawns, smart=None, objectives=None, db2_ats=()):
        self.cpp = cg.CppIndex(cpp_root)
        self._spawns, self._smart = spawns, smart or {}
        self._objectives = objectives if objectives is not None else {46727: [(0, 120756)]}
        self._db2 = list(db2_ats)

    def objectives(self, quests):
        return {q: v for q, v in self._objectives.items() if q in quests}

    def creatures(self, ids):
        return {}

    def creature_script(self, entry):
        return None

    def credit_spells(self, quest, objective):
        return set()

    def spell_table(self):
        return {}

    def areatriggers(self, map_id):
        return self._db2

    def scripted_ats(self):
        return {a["ID"] for a in self._db2}

    def at_script_name(self, at_id):
        return ""

    def spawned_ats(self, map_id):
        return [s for s in self._spawns if s["script"] or s["smart"]]

    def smart(self, entry, st):
        return self._smart.get((entry, st), [])

    def conversation_script(self, cid):
        return "conversation_start_council_tides_of_war" if cid == 4857 else ""

    def conversation_ms(self, cid, until_line=None):
        # 19485 (the walk line) 20 s, 19486 (the credit line) 34 s, 19487 (a trailing line) 6 s
        chain = [(19485, 20000), (19486, 34000), (19487, 6000)]
        if cid != 4857:
            return None
        total = 0
        for line, dur in chain:
            total += dur
            if until_line == line:
                return total
        return total if until_line is None else None


def rec(order, action, quest, n, **kw):
    r = {"source": "zygor", "guide": "Tiragarde", "order": order, "action": action, "quest_id": quest,
         "objective_index": n, "npc_id": None, "gameobject_id": None, "item_id": None,
         "map_id": POINT[0], "world_x": POINT[1], "world_y": POINT[2]}
    r.update(kw)
    return r


def resolve(data, recs):
    (cand,) = cg.event_candidates(recs, data)
    return cg.resolve_event(data, cand, {})


def test_spawned_box_holds_the_step_point():
    assert cg.at_spawn_contains(SPAWN_55, POINT[1], POINT[2])
    # half extents: 20 yd either side of the centre, not 10
    assert cg.at_spawn_contains(SPAWN_55, SPAWN_55["x"] + 19, SPAWN_55["y"] - 19)
    assert not cg.at_spawn_contains(SPAWN_55, SPAWN_55["x"] + 21, SPAWN_55["y"])
    # a box turned a quarter turn swaps its X and Y extents
    thin = dict(SPAWN_55, sd0=2.0, sd1=15.0, o=math.pi / 2)
    assert cg.at_spawn_contains(thin, thin["x"] + 10, thin["y"])
    assert not cg.at_spawn_contains(thin, thin["x"], thin["y"] + 10)
    sphere = dict(SPAWN_55, shape=0, sd0=5.0)
    assert cg.at_spawn_contains(sphere, sphere["x"] + 3, sphere["y"] + 3)
    assert not cg.at_spawn_contains(sphere, sphere["x"] + 4, sphere["y"] + 4)
    assert not cg.at_spawn_contains(dict(SPAWN_55, shape=3), SPAWN_55["x"], SPAWN_55["y"])


def test_cpp_areatrigger_ai_resolves_the_enum_constant(tmp_path):
    index = cg.CppIndex(write_tree(tmp_path, CPP))
    res = cg.cpp_hold_for_at_ai(index, "at_stormwind_keep_tides_of_war", lambda e: None)
    assert res["conversation"] == 4857
    assert res["ref"] == "EasternKingdoms/zone_stormwind_city.cpp:20"     # the CreateConversation line, comment ignored
    assert cg.cpp_conversation_credit_line(index, "conversation_start_council_tides_of_war", ()) == 19486


def test_non_literal_conversation_id_is_unresolved(tmp_path):
    index = cg.CppIndex(write_tree(tmp_path, CPP_VARIABLE))
    ms, ref, why = cg.cpp_hold_for_at_ai(index, "at_stormwind_keep_tides_of_war", lambda e: None)["hold"]
    assert ms is None and "convId" in why and ref.endswith(":20")


def test_46727_objective_step_resolves_an_at_spawn_hold(tmp_path):
    data = Data(write_tree(tmp_path, CPP), [SPAWN_55])
    recs = [rec(1, "objective", 46727, 1)]
    (cand,) = cg.event_candidates(recs, data)          # a plain objective row inside the spawn is a candidate
    ev = cg.resolve_event(data, cand, {})
    assert ev["event_trigger"] == "at_spawn:55"
    assert ev["event_hold_src"] == "conversation"
    assert ev["event_hold_ms"] == 54000                # 20 s + 34 s: up to the end of the credit line 19486
    assert ev["event_end"] == "credit"
    assert "zone_stormwind_city.cpp:20" in ev["event_ref"] and "conversation:4857" in ev["event_ref"]
    assert "credit line 19486" in ev["event_ref"]
    assert cg.event_in_scope(ev)
    r = dict(recs[0], **ev)
    assert cg.event_sql_fields(r)[:5] == ("at_spawn", 55, 54000, "conversation", "credit")


def test_without_a_credit_line_the_whole_chain_is_the_hold(tmp_path):
    no_credit = CPP.replace("player->KilledMonsterCredit(NPC_ANDUIN_TIDES_OF_WAR);", "")
    ev = resolve(Data(write_tree(tmp_path, no_credit), [SPAWN_55]), [rec(1, "objective", 46727, 1)])
    assert (ev["event_trigger"], ev["event_hold_ms"], ev["event_hold_src"]) == ("at_spawn:55", 60000, "conversation")


def test_plain_objective_outside_any_spawn_is_not_a_candidate(tmp_path):
    data = Data(write_tree(tmp_path, CPP), [SPAWN_55])
    far = rec(1, "objective", 46727, 1, world_x=-8300.0, world_y=500.0)
    assert cg.event_candidates([far], data) == []
    # an unscripted spawn does not make a candidate either
    bare = dict(SPAWN_55, script="", smart=False)
    assert cg.event_candidates([rec(1, "objective", 46727, 1)], Data(write_tree(tmp_path / "b", CPP), [bare])) == []


def test_quest_without_objectives_outside_a_spawn_stays_unknown(tmp_path):
    data = Data(write_tree(tmp_path, CPP), [SPAWN_55], objectives={})
    far = rec(1, "objective", 46727, 1, world_x=-8300.0, world_y=500.0)
    ev = resolve(data, [far])
    assert ev["event_trigger"] == "unknown" and ev["event_hold_src"] == "unresolved"
    assert not cg.event_in_scope(ev)


def test_smartai_areatrigger_entity_rows_give_the_hold(tmp_path):
    spawn = dict(SPAWN_55, script="", smart=True, at_id=77, smart_type=11)
    # source_type 11 rows of template 77: ONTRIGGER (46) -> CREATE_CONVERSATION 4857
    smart = {(77, 11): [(0, 46, 0, 143, 4857, 0)]}
    data = Data(write_tree(tmp_path, CPP), [spawn], smart=smart)
    ev = resolve(data, [rec(1, "objective", 46727, 1)])
    assert ev["event_trigger"] == "at_spawn:55"
    assert (ev["event_hold_src"], ev["event_hold_ms"], ev["event_ref"]) == ("conversation", 60000, "conversation:4857")
    # rows of the other source type (a custom template) are not read
    spawn_custom = dict(spawn, smart_type=12)
    ev = resolve(Data(write_tree(tmp_path / "c", CPP), [spawn_custom], smart=smart), [rec(1, "objective", 46727, 1)])
    assert ev["event_hold_src"] == "none"


def test_db2_areatrigger_wins_when_it_has_a_hold(tmp_path):
    # a DB2 AreaTrigger 9001 around the point with a smart (source_type 2) timed list: it is the existing path
    db2 = {"ID": 9001, "ShapeType": 1, "PosX": POINT[1], "PosY": POINT[2], "PosZ": 0.0, "Radius": 0.0,
           "BoxLength": 10.0, "BoxWidth": 10.0, "BoxHeight": 10.0, "BoxYaw": 0.0, "ContinentID": 0}
    smart = {(9001, 2): [(0, 46, 0, 143, 4857, 0)]}
    data = Data(write_tree(tmp_path, CPP), [SPAWN_55], smart=smart, db2_ats=[db2])
    ev = resolve(data, [rec(1, "objective", 46727, 1)])
    assert ev["event_trigger"] == "areatrigger:9001" and ev["event_hold_src"] == "conversation"
    # when the DB2 trigger holds no scene, the spawned trigger's scene is used
    data = Data(write_tree(tmp_path / "d", CPP), [SPAWN_55], db2_ats=[db2])
    assert resolve(data, [rec(1, "objective", 46727, 1)])["event_trigger"] == "at_spawn:55"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
