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



# -- live-data review fixes -------------------------------------------------------------------------

class Rows:
    def __init__(self, records):
        self.records = records
        self.by_id = {r["ID"]: r for r in records}


def conv_data(durations, lines):
    """A real EventData whose world query and DB2 tables are fixtures: conversation 1 starts at line 10."""
    d = cg.EventData.__new__(cg.EventData)
    d._tmpl, d.failed = {}, False
    d.q = lambda sql, width: [["10"]]
    tables = {"BroadcastTextDuration": Rows([{"ID": i, "BroadcastTextID": b, "Locale": loc, "Duration": ms}
                                              for i, (b, loc, ms) in enumerate(durations)]),
              "ConversationLine": Rows(lines)}
    d.table = tables.__getitem__
    return d


def line(i, text, nxt, extra=1000):
    return {"ID": i, "BroadcastTextID": text, "AdditionalDuration": extra, "NextConversationLineID": nxt}


def test_conversation_durations_use_the_casc_enus_locale_bit():
    # BroadcastTextDuration.Locale is a CASC locale bit: enUS = 1 (4857's rows have no Locale 0 at all)
    d = conv_data([(100, 1, 3000), (100, 4, 9999), (101, 1, 4000), (101, 2, 7777)],
                  [line(10, 100, 11), line(11, 101, 0)])
    assert d.conversation_ms(1) == 3000 + 1000 + 4000 + 1000
    assert d.conv_missing == 0
    assert d.conversation_ms(1, until_line=10) == 4000
    assert d.conversation_ms(1, until_line=99) is None


def test_line_without_a_duration_row_counts_additional_duration_only():
    d = conv_data([(100, 1, 3000)], [line(10, 100, 11), line(11, 555, 0, extra=2000)])
    assert d.conversation_ms(1) == 4000 + 2000          # Conversation::Create adds no text duration for it
    assert d.conv_missing == 1
    assert "1 line(s) without a duration row" in cg._missing_note(d, 6000)


CPP_TEMPLATE = """
enum Data
{
    QUEST_TO = 1, CONVO_SANCTUM = 9001, CONVO_ANDILIEN = 9002,
    QUEST_BEARINGS = 5, OBJ_FERRY = 6, SPELL_FERRY = 247669,
};

template<uint32 QuestId, uint32 ConversationId>
struct at_ghostlands_conversation_to_ghostlands : AreaTriggerAI
{
    at_ghostlands_conversation_to_ghostlands(AreaTrigger* areatrigger) : AreaTriggerAI(areatrigger) {}

    void OnUnitEnter(Unit* unit) override
    {
        Player* player = unit->ToPlayer();
        Conversation::CreateConversation(ConversationId, player, *player, player->GetGUID(), nullptr, true);
    }
};

template<uint32 QuestId, uint32 ObjectiveId, uint32 SpellId>
struct at_boralus_get_your_bearings : AreaTriggerAI
{
    at_boralus_get_your_bearings(AreaTrigger* areatrigger) : AreaTriggerAI(areatrigger) { }
    void OnUnitEnter(Unit* unit) override
    {
        player->CastSpell(nullptr, SpellId, false);
    }
};

void AddSC()
{
    new GenericAreaTriggerEntityScript<at_ghostlands_conversation_to_ghostlands<QUEST_TO, CONVO_SANCTUM>>("at_sanctum");
    new GenericAreaTriggerEntityScript<at_ghostlands_conversation_to_ghostlands<QUEST_TO, CONVO_ANDILIEN>>("at_andilien");
    new GenericAreaTriggerEntityScript<at_boralus_get_your_bearings<QUEST_BEARINGS, OBJ_FERRY, SPELL_FERRY>>("at_ferry");
}
"""


def test_template_registration_substitutes_the_arguments(tmp_path):
    index = cg.CppIndex(write_tree(tmp_path, CPP_TEMPLATE))
    assert index.find_at_registration("at_andilien") == (
        "at_ghostlands_conversation_to_ghostlands", ["QUEST_TO", "CONVO_ANDILIEN"])
    assert cg.cpp_hold_for_at_ai(index, "at_sanctum", lambda e: None)["conversation"] == 9001
    assert cg.cpp_hold_for_at_ai(index, "at_andilien", lambda e: None)["conversation"] == 9002
    res = cg.cpp_hold_for_at_ai(index, "at_ferry", lambda e: None)
    assert res["spell"] == 247669 and res["ref"].endswith(":26")


def test_template_spawn_resolves_through_the_conversation_and_the_spell(tmp_path):
    root = write_tree(tmp_path, CPP_TEMPLATE)
    data = Data(root, [dict(SPAWN_55, script="at_sanctum")])
    data.conversation_ms = lambda cid, until_line=None: {9001: 7000, 5362: 12000}.get(cid)
    ev = resolve(data, [rec(1, "objective", 46727, 1)])
    assert (ev["event_trigger"], ev["event_hold_ms"], ev["event_hold_src"]) == ("at_spawn:55", 7000, "conversation")
    assert "conversation:9001" in ev["event_ref"]
    # a cast whose spell has a CREATE_PRIVATE_CONVERSATION (267) effect follows it
    data = Data(write_tree(tmp_path / "s", CPP_TEMPLATE), [dict(SPAWN_55, script="at_ferry")])
    data.conversation_ms = lambda cid, until_line=None: {5362: 12000}.get(cid)
    data.spell_table = lambda: {247669: [(267, 0, 5362, 0)]}
    ev = resolve(data, [rec(1, "objective", 46727, 1)])
    assert (ev["event_hold_ms"], ev["event_hold_src"]) == (12000, "conversation")
    assert "spell:247669" in ev["event_ref"] and "conversation:5362" in ev["event_ref"]
    # no such effect: unresolved with a reason, and no ": " prefix when the ref is empty
    data = Data(write_tree(tmp_path / "t", CPP_TEMPLATE), [dict(SPAWN_55, script="at_ferry")])
    ev = resolve(data, [rec(1, "objective", 46727, 1)])
    assert ev["event_hold_src"] == "unresolved" and "no conversation effect" in ev["event_ref"]


def test_smart_area_trigger_ai_is_smart_rows_not_a_struct(tmp_path):
    root = write_tree(tmp_path, CPP)
    spawn = dict(SPAWN_55, script="SmartAreaTriggerAI", at_id=106, smart_type=12, smart=True)
    # rows with no timed scene: none (hold 0), not unresolved
    ev = resolve(Data(root, [spawn], smart={(106, 12): [(0, 46, 0, 85, 1, 0)]}), [rec(1, "objective", 46727, 1)])
    assert (ev["event_trigger"], ev["event_hold_src"], ev["event_hold_ms"]) == ("at_spawn:55", "none", 0)
    # no rows at all: none as well
    ev = resolve(Data(root, [dict(spawn, smart=False)]), [rec(1, "objective", 46727, 1)])
    assert ev["event_hold_src"] == "none"
    # a timed list is the scene
    smart = {(106, 12): [(0, 46, 0, 80, 10600, 0)], (10600, 9): [(0, 0, 3000, 1, 0, 0), (1, 0, 2000, 1, 0, 0)]}
    ev = resolve(Data(root, [spawn], smart=smart), [rec(1, "objective", 46727, 1)])
    assert (ev["event_hold_src"], ev["event_hold_ms"]) == ("smartai", 5000)


def test_event_ref_has_no_empty_prefix(tmp_path):
    data = Data(write_tree(tmp_path, CPP), [dict(SPAWN_55, script="at_missing_struct")])
    ev = resolve(data, [rec(1, "objective", 46727, 1)])
    assert ev["event_hold_src"] == "unresolved"
    assert ev["event_ref"] == "no at_missing_struct struct in the scripts tree"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))


def test_conversation_follows_the_rebuilt_next_line_id_above_65535():
    # the file stores NextConversationLineID in 16 bits: 85403 -> 19868 means 85404 (item 1219)
    d = conv_data([(100, 1, 3000), (101, 1, 4000)], [line(85403, 100, 19868), line(85404, 101, 0)])
    d.q = lambda sql, width: [["85403"]]
    assert d.conversation_ms(1) == 3000 + 1000 + 4000 + 1000
