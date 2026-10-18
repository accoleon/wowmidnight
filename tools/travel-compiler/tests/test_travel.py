#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10", "click>=8.1,<9"]
# ///
"""travel-compiler offline tests (item 521): parser, cond -> JSON gate, InPhase hybrid, grammar, dedupe, matcher.

Run: `uv run --script tools/travel-compiler/tests/test_travel.py`. No DB, no model call; the one end-to-end
test (injected undeclared predicate -> exit 1) runs only when the client data is on this host.
"""

import json
import os
import subprocess
import sys
import textwrap

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "..")
sys.path.insert(0, TOOL)
import travel_cond as C      # noqa: E402
import travel_data as D      # noqa: E402
import travel_db as DB       # noqa: E402
import travel_vocab as V     # noqa: E402
import compile_travel as T   # noqa: E402

# UiMapXMapArt rows (PhaseID, UiMapArtID) the real DB2 has for UiMap 62 (Darkshore) and 17 (Blasted Lands)
MAPART = {62: [(0, 67), (12608, 1176)], 81: [(0, 86), (9491, 962)], 17: [(0, 18), (2801, 628), (3146, 628), (4193, 628)]}


def tr():
    return C.Translator(mapart=lambda u: MAPART.get(u))


# --- grammar ------------------------------------------------------------------------------------------

def valid(node):
    """docs/librover-travel.md 6.2 validator."""
    assert isinstance(node, dict)
    keys = set(node)
    if keys == {"and"} or keys == {"or"}:
        kids = node.get("and") or node.get("or")
        assert isinstance(kids, list) and len(kids) >= 1
        return all(valid(k) for k in kids)
    if keys == {"not"}:
        return valid(node["not"])
    if keys == {"const", "why"}:
        return isinstance(node["const"], bool) and isinstance(node["why"], str)
    if keys == {"p", "a"} or keys == {"cmp", "p", "a", "v"}:
        kind, nargs = V.PREDICATES[node["p"]]
        assert len(node["a"]) == nargs and all(type(x) is int for x in node["a"])
        if "cmp" in node:
            assert kind == "num" and node["cmp"] in ("==", "!=", "<", "<=", ">", ">=") and type(node["v"]) is int
        else:
            assert kind == "bool"
        return True
    raise AssertionError(f"not a 6.2 node: {node}")


REAL_CONDS = [
    "PlayerCompletedQuest(40645) and select(2,UnitClass('player'))=='WARRIOR'",
    "(PlayerCompletedQuest(1) or PlayerIsOnQuest(2)) and not PlayerCompletedQuest(3)",
    "ZGV.InPhase('BFA') or PlayerLevel() >= 50",
    "ZGV.Parser.ConditionEnv.isevent('Love is in the Air')",
    "ZGV:IsPOIActive(5369)",
    "not (not PlayerCompletedQuest(5) and UnitChromieTimeID('player')==9)",
    "PlayerCompletedQuest(1) or ZGV.Parser.ConditionEnv.achieved(41806)",
    "ZGV:RaceClassMatch('NIGHTBORNE') and PlayerLevel() >= 45",
    "QuestActiveOrComplete(7) and IsSpellKnown(223413) and hasbuff(12)",
    "ZGV.InPhase('OldVale')", "ZGV.InPhase('Old Silithus')", "not ZGV.InPhase('Old Undercity')",
]


def test_json_grammar_valid_for_real_conds():
    t = tr()
    for c in REAL_CONDS:
        gate, _ = t.translate(c)
        assert gate is not True and gate is not False, c
        assert valid(gate), c
        json.dumps(gate)


# --- cond translation ---------------------------------------------------------------------------------

def test_class_and_quest():
    gate, used = tr().translate("PlayerCompletedQuest(40645) and select(2,UnitClass('player'))=='WARRIOR'")
    assert gate == {"and": [{"p": "quest_done", "a": [40645]}, {"cmp": "==", "p": "class", "a": [], "v": 1}]}
    assert used == set()


def test_level_compare_and_flip():
    assert tr().translate("PlayerLevel() >= 10")[0] == {"cmp": ">=", "p": "level", "a": [], "v": 10}
    assert tr().translate("10 <= PlayerLevel()")[0] == {"cmp": ">=", "p": "level", "a": [], "v": 10}


def test_constants_fold():
    gate, used = tr().translate("PlayerHasToy(129929) and PlayerLevel()>=40")
    assert gate is False and used == {"PlayerHasToy"}
    gate, used = tr().translate("PlayerCompletedQuest(5) or covenant('Kyrian')")
    assert gate == {"p": "quest_done", "a": [5]} and used == {"covenant"}
    gate, used = tr().translate("not ZGV.IsLegionBoatLock()")
    assert gate is True and used == {"IsLegionBoatLock"}
    gate, used = tr().translate("covenantnetwork() >= 2 and covenant('NightFae') and PlayerCompletedQuest(1)")
    assert gate is False and used == {"covenantnetwork", "covenant"}


def test_ui_map_indoors_dhs_criterion_are_predicates():
    assert tr().translate("ZGV.CurrentMapID==942")[0] == {"cmp": "==", "p": "ui_map", "a": [], "v": 942}
    assert tr().translate("ZGV.CurrentMapID~=942")[0] == {"cmp": "!=", "p": "ui_map", "a": [], "v": 942}
    g, used = tr().translate("local m=ZGV.CurrentMapID return m==942 or m==1543")
    assert g == {"or": [{"cmp": "==", "p": "ui_map", "a": [], "v": 942}, {"cmp": "==", "p": "ui_map", "a": [], "v": 1543}]}
    assert used == set() and valid(g)
    g, _ = tr().translate("not ZGV.Parser.ConditionEnv.indoors() and IsQuestFlaggedCompleted(53601)")
    assert g == {"and": [{"not": {"p": "indoors", "a": []}}, {"p": "quest_done", "a": [53601]}]} and valid(g)
    g, _ = tr().translate("LibRover:ValidDHSMap() and PlayerCompletedQuest(44184)")
    assert g["and"][0] == {"p": "valid_dhs_map", "a": []} and valid(g)
    g, used = tr().translate("ZGV.Parser.ConditionEnv.achieved(41806,3)")
    assert g == {"p": "achievement_criterion", "a": [41806, 3]} and used == set() and valid(g)


def test_item_cond_function_body():
    gate, used = tr().translate("local c = ZGV.Parser.ConditionEnv return c.skill('Northrend Engineering')>=40 and c.level>=24")
    assert gate is False and used == {"skill"}


def test_garrison_string_glue():
    g, used = tr().translate('C_Garrison.GetGarrisonInfo("..(Enum.GarrisonType.Type_6_0 or 2)..") == 3')
    assert g is False and used == {"C_Garrison.GetGarrisonInfo"}


def test_events_and_poi():
    assert tr().translate("ZGV.Parser.ConditionEnv.isevent('Love is in the Air')")[0] == {"p": "game_event", "a": [8]}
    assert tr().translate("ZGV:FindEvent('DARKMOON FAIRE')")[0] == {"p": "game_event", "a": [3]}
    assert tr().translate("ZGV:IsPOIActive(5369)")[0] == {"p": "area_poi", "a": [5369]}


def test_undeclared_predicate_fails_naming_it():
    with pytest.raises(C.Undeclared) as e:
        tr().translate("PlayerCompletedQuest(1) and SomethingNew(3)")
    assert any("SomethingNew" in i for i in e.value.items)
    with pytest.raises(C.Undeclared) as e:
        tr().translate("mysteryflag and PlayerLevel() > 3")
    assert any("mysteryflag" in i for i in e.value.items)
    with pytest.raises(C.Undeclared) as e:
        tr().translate("ZGV.InPhase('Some New Phase')")
    assert any("Some New Phase" in i for i in e.value.items)
    with pytest.raises(C.Undeclared) as e:
        tr().translate("RaceClassMatch('GOBLIN')")
    assert any("GOBLIN" in i for i in e.value.items)


# --- InPhase hybrid -----------------------------------------------------------------------------------

def test_old_darnassus_is_not_the_phased_art():
    assert tr().translate("ZGV.InPhase('Old Darnassus')")[0] == {"not": {"p": "in_phase", "a": [12608]}}
    assert tr().translate("not ZGV.InPhase('Old Darnassus')")[0] == {"p": "in_phase", "a": [12608]}


def test_new_art_is_the_phase_or():
    gate, _ = tr().translate("ZGV.InPhase('NewBlastedLands')")
    assert gate == {"or": [{"p": "in_phase", "a": [2801]}, {"p": "in_phase", "a": [3146]}, {"p": "in_phase", "a": [4193]}]}
    assert tr().translate("ZGV.InPhase('Old Blasted Lands')")[0] == {"not": gate}


def test_undercity_ooze_expands_to_quests():
    gate, _ = tr().translate("ZGV.InPhase('UndercityOoze')")
    flat = json.dumps(gate)
    for q in ("51443", "60361", "46727", "58983", "65655", "65656", "52758"):
        assert q in flat
    assert "in_phase" not in flat and valid(gate)


def test_bfa_phase_is_faction_split_and_warfront_is_constant():
    gate, _ = tr().translate("ZGV.InPhase('BFA')")
    assert {"cmp": "==", "p": "faction", "a": [], "v": 2} in gate["or"][0]["and"]
    assert tr().translate("ZGV.InPhase('Warfront Darkshore Control')") == (False, {"InPhase:warfrontdarkshorecontrol"})
    gate, used = tr().translate("PlayerLevel() < 80 or not ZGV.InPhase('OldSilvermoon')")
    assert valid(gate)


def test_map_art_without_db2_is_undeclared():
    with pytest.raises(C.Undeclared):
        C.Translator(mapart=None).translate("ZGV.InPhase('Old Darnassus')")


# --- gates: dedupe / ids ---------------------------------------------------------------------------------

def test_gate_dedupe_and_stable_ids():
    t = tr()
    a, _ = t.translate("PlayerCompletedQuest(1) and PlayerLevel() >= 10")
    b, _ = t.translate("PlayerCompletedQuest(1) and PlayerLevel() >= 10 ")
    assert C.canonical_json(a) == C.canonical_json(b)
    taken = {}
    ia = T.gate_id_for(C.canonical_json(a), taken)
    assert T.gate_id_for(C.canonical_json(b), taken) == ia
    assert ia == T.gate_id_for(C.canonical_json(a), {})            # stable across runs
    c, _ = t.translate("PlayerCompletedQuest(2)")
    assert T.gate_id_for(C.canonical_json(c), taken) != ia


def test_and_flatten_dedupes_children():
    gate, _ = tr().translate("PlayerCompletedQuest(1) and (PlayerCompletedQuest(1) and PlayerLevel() >= 3)")
    assert gate == {"and": [{"p": "quest_done", "a": [1]}, {"cmp": ">=", "p": "level", "a": [], "v": 3}]}


# --- data parser --------------------------------------------------------------------------------------

def write(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(textwrap.dedent(text), encoding="utf-8")
    return str(p)


TRANSIT = '''\
data.basenodes.transit = {
    -- Mole Machine
    "Shadowforge City/0 59.30,26.43 -to- Stormwind City/0 54.49,17.25 {fac:A} {mode:PORTAL} {title:Click the Mole Machine\\nto Stormwind City}",
    "Stormwind City/0 46.35,90.23 @sw_tp_dst <region:magetower>",
    "Twilight Highlands/0 50.17,81.66 -to- @sw_tp_dst {fac:A} {mode:PORTAL} {cond:PlayerLevel() >= 10} "..
        "{title:Click the Portal}",
    "Zuldazar##862 78.66,12.62 -x- Zuldazar##862 82.43,46.85 {mode:SHIP} {fac:H} {cost:50}",
    "@+ -x- Zuldazar##862 69.50,67.00 {mode:SHIP} {fac:H} {cost:45}",
    "The Exodar/0 47.62,59.82				<spell:32271>	<faction:A>",
    "Stormwind City/0 75.24,20.50 -to- Uldum New/0 54.90,34.25 {fac:A} {mode:PORTAL} {cond:not ZGV.InPhase('OldUldum')}}",
    "Foo/0 1.00,1.00 <radius:15> -x- Foo/0 2.00,2.00 <nofly:1>",
}
'''


def test_parser_real_line_shapes(tmp_path):
    p = write(tmp_path, "data_transit.lua", TRANSIT)
    aliases, errors = {}, []
    rows = D.parse_dsl_file(p, None, aliases, {}, errors)
    edges = D.build_edges(rows, "data_transit.lua", aliases)
    assert errors == []
    by_line = {e.line: e for e in edges}
    mole = by_line[3]
    assert (mole.kind_hint, mole.faction, mole.two_way) == ("portal", 1, False)
    assert (mole.src.zone, mole.src.floor, mole.src.x, mole.src.y) == ("Shadowforge City", 0, 59.30, 26.43)
    assert mole.title == "Click the Mole Machine to Stormwind City"
    assert aliases["sw_tp_dst"].zone == "Stormwind City"
    cont = by_line[5]                                  # "a".."b" continuation joined, alias destination resolved
    assert cont.cond == "PlayerLevel() >= 10" and cont.dst.x == 46.35 and cont.title == "Click the Portal"
    ship = by_line[7]
    assert ship.kind_hint == "ship" and ship.two_way and ship.src.ui == 862 and ship.cost == 50.0
    assert by_line[8].src.x == 82.43                    # "@+" is the previous row's last node
    spell = by_line[9]
    assert spell.kind_hint == "spell" and spell.spell == 32271 and spell.faction == 1 and spell.dst.zone == "The Exodar"
    assert by_line[10].cond == "not ZGV.InPhase('OldUldum')"        # the stray closing brace is tolerated
    assert 11 not in by_line                            # no {mode:}: a walk connector, not travel


def test_parser_dungeon_and_items(tmp_path):
    p = write(tmp_path, "data_dungeons.lua", '''\
        data.basenodes.DungeonEntrances = {
            "Northern Barrens/20 55.03,66.11 <radius:15> <dark:1>",
            "@+ -x- Wailing Caverns/1 0.00,0.00 {autotype:portal_dungeon}",
            "Eversong Woods M/0 63.08,72.35 -x- The Labyrinth of Kindo'jan/0 44.42,99.42 {autotype:portal_dungeon} {title_atob:Click Enter Delve}",
        }
        ''')
    aliases, errors = {}, []
    rows = D.parse_dsl_file(p, None, aliases, {}, errors)
    e = [x for x in D.build_edges(rows, "data_dungeons.lua", aliases)]
    assert [x.kind_hint for x in e] == ["dungeon", "dungeon"] and errors == []
    assert e[0].src.x == 55.03 and e[0].dst.zone == "Wailing Caverns" and e[0].two_way
    assert e[1].dst.zone == "The Labyrinth of Kindo'jan"

    q = write(tmp_path, "data_items.lua", '''\
        data.portkeys = {
            {item=6948,   destination="_HEARTH", cost=hearthcost, mode="hearth"}, -- Hearthstone
            {item=162973, destination="_HEARTH", cost=hearthcost, toy=true, mode="hearth"},
            {item=40585,  destination="@!dala_tp_dst", cost=otheritem, cooldown=1800}, -- Signet
            {item=128353,  destA="Shadowmoon Valley D/0 27.94,11.16", destH="Frostfire Ridge/0 42.68,69.58", cost=otheritem},
            {item=48933, toy=true, destination="Borean Tundra 51.78,45.03", cond=function() local c = ZGV.Parser.ConditionEnv return c.skill('Northrend Engineering')>=40 and c.level>=24 end},
            {spell=265225, destination="Mount Hyjal/0 57.18,77.11", cost=90, cond=function() return not ZGV.Parser.ConditionEnv.indoors() and IsQuestFlaggedCompleted(53601) end, title="Use your Mole Machine."},
        }
        ''')
    rows = D.parse_items(q, [])
    edges = D.item_edges(rows, "data_items.lua", {"dala_tp_dst": D.Node("Dalaran", 1, None, 55.92, 46.78)})
    skips = [x.skip for x in edges]
    assert skips[0].startswith("dynamic destination _HEARTH") and skips[1].startswith("toy")
    assert edges[2].skip is None and edges[2].dst.zone == "Dalaran" and edges[2].item == 40585
    assert [(x.faction, x.dst.zone) for x in edges[3:5]] == [(1, "Shadowmoon Valley D"), (2, "Frostfire Ridge")]
    assert edges[6 - 1].skip.startswith("toy")
    assert edges[-1].spell == 265225 and "indoors()" in edges[-1].cond


# --- DB sources ---------------------------------------------------------------------------------------

def test_dump_source_row_parser_and_keyed_scan(tmp_path):
    dump = tmp_path / "w.sql"
    dump.write_text(textwrap.dedent("""\
        CREATE TABLE `creature_template` (
          `entry` int unsigned NOT NULL,
          `name` varchar(100) DEFAULT NULL,
          `npcflag` bigint NOT NULL,
          PRIMARY KEY (`entry`)
        ) ENGINE=InnoDB;
        INSERT INTO `creature_template` VALUES (5,'O''Brien, (the) Mage',1),(6,'x\\'y',0),(143567,'Mole',16777216);
        CREATE TABLE `npc_spellclick_spells` (
          `npc_entry` int unsigned NOT NULL,
          `spell_id` int unsigned NOT NULL
        ) ENGINE=InnoDB;
        INSERT INTO `npc_spellclick_spells` VALUES (143567,288150);
        CREATE TABLE `creature` (
          `guid` bigint NOT NULL,
          `id` int unsigned NOT NULL,
          `map` smallint NOT NULL,
          `position_x` float NOT NULL,
          `position_y` float NOT NULL
        ) ENGINE=InnoDB;
        INSERT INTO `creature` VALUES (1,143567,2081,1683.99,483.58),(2,99999,1,0,0),(3,5,0,-8195.65,776.15);
        """))
    src = DB.DumpSource(str(dump))
    src.SMALL = {"creature_template": ["entry", "npcflag"], "npc_spellclick_spells": ["npc_entry", "spell_id"]}
    src.BIG = {"creature": ["id", "map", "position_x", "position_y"]}
    tables = src.load()
    assert tables["creature_template"] == [(5, 1), (143567, 16777216)]
    assert tables["creature"] == [(143567, 2081, 1683.99, 483.58), (5, 0, -8195.65, 776.15)]
    assert DB.parse_tuple("(1,'a''b',NULL,-2.5)", 0)[0] == [1, "a'b", None, -2.5]


def test_mysql_source_with_fake_client(tmp_path):
    fake = tmp_path / "fakemysql.py"
    fake.write_text(textwrap.dedent('''\
        import sys
        sql = sys.argv[-1]
        if "FROM creature_template" in sql:
            print("143567\\t16777216")
        elif "FROM npc_spellclick_spells" in sql:
            print("143567\\t288150")
        elif "FROM creature WHERE" in sql:
            print("143567\\t2081\\t1683.99\\t483.58")
        elif "FROM gameobject_template" in sql:
            print("1\\t22\\t10059\\tPortal to Stormwind")
        elif "FROM gameobject WHERE" in sql:
            print("1\\t0\\t-9000\\t900")
        elif "FROM game_event" in sql:
            print("8\\tLove is in the Air")
        elif "FROM transports" in sql:
            print("176231\\tMenethil Harbor, Wetlands and Theramore Isle, Dustwallow Marsh")
        elif sql.startswith("SELECT") and "SELECT 1" not in sql:
            pass
        '''))
    src = DB.MysqlSource(f"{sys.executable} {fake} -N -e")
    t = src.load()
    assert t["creature"] == [(143567, 2081, 1683.99, 483.58)]
    assert t["gameobject"] == [(1, 0, -9000, 900)] and t["game_event"] == [(8, "Love is in the Air")]


def test_portal_templates_by_type_or_name():
    # TDB names generic (5) / door (0) objects 'Portal to X' / 'Instance Portal'; a bare 'Gate' door is not one
    assert DB.is_portal_template(22, "anything") and DB.is_portal_template(10, "x")
    assert DB.is_portal_template(5, "Instance Portal") and DB.is_portal_template(5, "Portal to Inner Maraudon")
    assert DB.is_portal_template(0, "Alliance Teleporter") and DB.is_portal_template(43, "Legion Gateway")
    assert not DB.is_portal_template(0, "Gate") and not DB.is_portal_template(5, "G_Pumpkin_01")
    assert not DB.is_portal_template(7, "Portal chair")


def test_dump_keeps_named_generic_portals(tmp_path):
    dump = tmp_path / "w.sql"
    dump.write_text("CREATE TABLE `gameobject_template` (\n  `entry` int NOT NULL,\n  `type` tinyint NOT NULL,\n"
                    "  `Data0` int NOT NULL,\n  `name` varchar(100) DEFAULT NULL\n) ENGINE=InnoDB;\n"
                    "INSERT INTO `gameobject_template` VALUES (1,5,0,'Instance Portal'),(2,5,0,'G_Pumpkin_01'),(3,22,9,'x');\n")
    src = DB.DumpSource(str(dump))
    src.SMALL = {"gameobject_template": ["entry", "type", "Data0", "name"], "creature_template": ["entry", "npcflag"],
                 "npc_spellclick_spells": ["npc_entry", "spell_id"]}
    src.BIG = {}
    t = src.load()
    assert [r[0] for r in t["gameobject_template"]] == [1, 3]


# --- matcher ------------------------------------------------------------------------------------------

class FakeCG:
    @staticmethod
    def strip_lone_capital(zone):
        return None


def facts():
    f = DB.Facts()
    f.gameobjects.add(0, -9000.0, 900.0, (176296, 10059))                 # portal to map 1
    f.spell_targets[10059] = [(1, 1600.0, -4400.0)]
    f.gameobjects.add(0, -8000.0, 800.0, (555, 777))
    f.spell_targets[777] = [(530, 0.0, 0.0)]                                # a portal that goes elsewhere
    f.creatures.add(2081, 1683.9, 483.5, (143567, frozenset({"spellclick"}), ()))
    f.triggers.add(0, -8100.0, 700.0, (45, 5.0, 1, 1600.0, -4400.0))
    f.spell_targets[32271] = [(530, -3960.0, -11640.0)]
    f.transports = [(176231, "Menethil Harbor, Wetlands and Theramore Isle, Dustwallow Marsh")]
    f.item_spells = {6948: [8690], 40585: [54406]}
    f.spell_targets[54406] = [(571, 5800.0, 450.0)]
    return f


def test_matcher_portal_spellclick_trigger():
    m = T.Matcher(facts(), T.Radii(), FakeCG)
    got = m.portal("portal", "Click the Portal to Orgrimmar", (0, -8990.0, 905.0), (1, 1590.0, -4410.0))
    assert (got.kind, got.ref_type, got.ref_id, got.spell) == (1, 2, 176296, 10059)
    got = m.portal("portal", "Click the Mole Machine", (2081, 1684.0, 483.0), (0, -8195.0, 776.0))
    assert (got.kind, got.ref_type, got.ref_id) == (2, 1, 143567)
    got = m.portal("portal", "Walk onto the teleporter", (0, -8095.0, 702.0), (1, 1600.0, -4400.0))
    assert (got.kind, got.ref_type, got.ref_id) == (3, 4, 45)
    # a gameobject whose spell goes to another map is rejected, and says why
    msg = m.portal("portal", "Click", (0, -8000.0, 800.0), (1, 1600.0, -4400.0))
    assert isinstance(msg, str) and "elsewhere" in msg
    assert m.portal("portal", "Click", (0, 5000.0, 5000.0), (1, 0.0, 0.0)) == "no gameobject/creature/areatrigger near source"
    # a walk-in title never accepts a click creature
    assert isinstance(m.portal("portal", "Walk onto the Mole", (2081, 1684.0, 483.0), (0, -8195.0, 776.0)), str)


def test_matcher_dungeon_destination_from_trigger():
    m = T.Matcher(facts(), T.Radii(), FakeCG)
    got = m.portal("dungeon", "", (0, -8100.0, 700.0), (None, 0.0, 0.0), dst_unknown=True)
    assert got.dst == (1, 1600.0, -4400.0) and got.ref_id == 45


def test_matcher_spell_item_transport():
    m = T.Matcher(facts(), T.Radii(), FakeCG)
    assert m.spell(32271, (530, -3950.0, -11650.0)).ref_type == 3
    assert "far" in m.spell(32271, (0, 0.0, 0.0))
    assert "no spell_target_position" in m.spell(1, (0, 0.0, 0.0))
    got = m.item(40585, (571, 5810.0, 440.0))
    assert (got.ref_type, got.ref_id, got.spell) == (5, 40585, 54406)
    assert "far" in m.item(40585, (0, 0.0, 0.0))
    assert m.item(6948, (0, 0.0, 0.0)).spell == 8690              # no target row: accepted (dest is the bind point)
    assert "no use-spell" in m.item(1, (0, 0.0, 0.0))
    assert m.transport("ship", "Menethil Harbor", "Dustwallow Marsh").ref_id == 176231
    assert m.transport("zeppelin", "Foo", "Bar").ref_id == 0


# --- end to end: an injected undeclared predicate fails the compile ------------------------------------

def _runtime():
    root = T.runtime_root()
    lib = root / "client" / "_retail_" / T.LIBROVER_SUB
    dbc = root / "data" / "dbc" / "enUS"
    return lib, dbc


@pytest.mark.skipif(not (_runtime()[0] / "data_transit.lua").exists() or not (_runtime()[1] / "UiMap.db2").exists(),
                    reason="client data / DB2 not on this host")
def test_injected_undeclared_predicate_exits_nonzero(tmp_path):
    lib, _ = _runtime()
    inj = tmp_path / "lib"
    inj.mkdir()
    for name in ("data_transit.lua", "data_dungeons.lua", "data_items.lua"):
        (inj / name).write_text((lib / name).read_text(encoding="utf-8", errors="replace"), encoding="utf-8")
    text = (inj / "data_transit.lua").read_text(encoding="utf-8")
    needle = "{cond:PlayerLevel() >= 10}"
    assert needle in text
    (inj / "data_transit.lua").write_text(text.replace(needle, "{cond:ZGV:BrandNewPredicate(77) and PlayerLevel() >= 10}", 1),
                                          encoding="utf-8")
    proc = subprocess.run([sys.executable, "-c",
                           "import sys; sys.path.insert(0, %r); import compile_travel as T; T.main()" % TOOL,
                           "--no-db", "--no-pin", "--librover-dir", str(inj), "--out", str(tmp_path / "out")],
                          capture_output=True, text=True)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "BrandNewPredicate" in proc.stderr and "data_transit.lua:" in proc.stderr


# --- item 685: LibTaxi, content_key, pin, overlay, gap classes -------------------------------------------------

import compile_travel as CT   # noqa: E402
import travel_meta as M       # noqa: E402

TAXI_LUA = """local name,addon = ...
data.taxipoints = {}
data.taxipoints[12]={
	['Ashenvale']={
		{name="Astranaar",faction="A",npc="Daelyshia",npcid=4267,x=34.41,y=47.99,quest=52062},
		{name="Astranaar",faction="A",npc="Sentinel Luara",npcid=33454,x=34.75,y=48.53,taxioperator="nightsaber",taxinodeID=-11,questKnown=13646}, -- to maestra
		{name="Maestra's Post",faction="H",npc="Sentinel Avana",npcid=33445,x=26.80,y=35.99,taxioperator="nightsaber",taxinodeID=-12},
	},
}
data.flightcost = {}
data.flightcost[12]={
	{
		nodeID = -11,
		name = "Astranaar",
		neighbors = {
			[-12] = 49, -- Maestra
		},
	},
	{
		tag = "462:603",
		nodeID = 28,
		name = "Astranaar, Ashenvale",
		neighbors = {
			[26] = 205, -- Lor'danel
			[167] = 135,
		},
	},
}
"""


def test_flightcost_and_taxipoints_parse(tmp_path):
    f = tmp_path / "data.lua"
    f.write_text(TAXI_LUA)
    fc = D.parse_flightcost(str(f))
    assert [(e.src, e.dst, e.cost) for e in fc] == [(-11, -12, 49.0), (28, 26, 205.0), (28, 167, 135.0)]
    assert fc[0].line == 16 and fc[1].line == 24
    tp = D.parse_taxipoints(str(f))
    assert [t.num("npcid") for t in tp] == [4267, 33454, 33445]
    assert tp[0].node_id is None and tp[1].node_id == -11 and tp[2].faction == 2
    assert tp[0].num("quest") == 52062 and tp[1].num("questKnown") == 13646
    assert "--" not in tp[1].text


def test_content_key_normalization():
    a = M.content_key('  "A  -to-   B{title:Click the\nthing}"  ', 1, 7)
    b = M.content_key('"A -to- B"', 1, 7)
    assert a == b and len(a) == 16
    assert M.content_key('"A -to- B"', 1, 8) != b          # the db_ref is part of the key
    assert M.content_key('"A -to- C"', 1, 7) != b
    assert M.normalize(" x {title:t}  y ") == "x y"


def _pin_tree(tmp_path, ver="9.6", nodes=728):
    addon = tmp_path / "Interface/AddOns/ZygorGuidesViewer"
    (addon / "Libs-Retail/LibRover-1.0").mkdir(parents=True)
    (addon / "Libs-Retail/LibTaxi-1.0").mkdir(parents=True)
    (addon / "ZygorGuidesViewer.toc").write_text(f"## Title: Z\n## Version: {ver}\n")
    (addon / "Libs-Retail/LibRover-1.0/data.lua").write_text(f"data.version={{\n nodes_version = {nodes},\n}}\n")
    for n in ("data_transit.lua", "data_dungeons.lua", "data_items.lua"):
        (addon / "Libs-Retail/LibRover-1.0" / n).write_text("-- " + n)
    (addon / "Libs-Retail/LibTaxi-1.0/data.lua").write_text(TAXI_LUA)
    return addon


def test_pin_roundtrip_and_mismatch(tmp_path):
    addon = _pin_tree(tmp_path)
    pin = tmp_path / "pin.json"
    got = M.write_pin(pin, addon)
    assert got["toc_version"] == "9.6" and got["nodes_version"] == 728 and len(got["files"]) == 6
    assert M.check_pin(pin, addon) == []
    (addon / "Libs-Retail/LibTaxi-1.0/data.lua").write_text(TAXI_LUA + "-- changed\n")
    bad = M.check_pin(pin, addon)
    assert len(bad) == 1 and "Libs-Retail/LibTaxi-1.0/data.lua" in bad[0]
    (addon / "ZygorGuidesViewer.toc").write_text("## Version: 9.7\n")
    assert any("ZygorGuidesViewer.toc" in b and "9.7" in b for b in M.check_pin(pin, addon))
    assert all(len(h) == 64 for h in json.loads(pin.read_text())["files"].values())


def _row(**kw):
    base = {"id": "o1", "target": "data_transit.lua:10", "op": "drop", "row": None, "reason": "r",
            "ledger": "case1@lua~cpp", "expect": "0" * 64}
    base.update(kw)
    return base


def _write_overlay(tmp_path, rows):
    p = tmp_path / "overlay.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return p


def test_overlay_validation(tmp_path):
    ok, err = M.load_overlay(_write_overlay(tmp_path, [_row()]))
    assert not err and len(ok) == 1
    _, err = M.load_overlay(_write_overlay(tmp_path, [_row(ledger="")]))
    assert any("ledger" in e for e in err)
    _, err = M.load_overlay(_write_overlay(tmp_path, [_row(ledger="nocase")]))
    assert any("ledger" in e for e in err)
    _, err = M.load_overlay(_write_overlay(tmp_path, [_row(), _row()]))
    assert any("duplicate id" in e for e in err)
    _, err = M.load_overlay(_write_overlay(tmp_path, [_row(op="replace", row=None)]))
    assert any("needs a row" in e for e in err)
    led = tmp_path / "ledger.jsonl"
    led.write_text(json.dumps({"case_id": "other", "oracle_pair": "lua~cpp"}) + "\n")
    _, err = M.load_overlay(_write_overlay(tmp_path, [_row()]), led)
    assert any("names no row in ledger.jsonl" in e for e in err)
    led.write_text(json.dumps({"case_id": "case1", "oracle_pair": "lua~cpp"}) + "\n")
    _, err = M.load_overlay(_write_overlay(tmp_path, [_row()]), led)
    assert not err


ROW_A = '"Stormwind City/0 49.74,10.67 -to- Shadowforge City/0 61.44,24.35 {fac:A} {mode:PORTAL} {title:Click}"'


def _edges():
    nodes, op, opts = D.parse_row("Stormwind City/0 49.74,10.67 -to- Shadowforge City/0 61.44,24.35 {fac:A} {mode:PORTAL}")
    text = "Stormwind City/0 49.74,10.67 -to- Shadowforge City/0 61.44,24.35 {fac:A} {mode:PORTAL}"
    return D.build_edges([(10, text, nodes, op, opts)], "data_transit.lua", {}), text


def test_overlay_drop_replace_and_stale_target(tmp_path):
    edges, text = _edges()
    h = M.text_hash(text)
    new_row = "Stormwind City/0 49.74,10.67 -to- Ironforge/0 10.0,20.0 {fac:A} {mode:PORTAL}"
    applied, errs = [], []
    out = CT.apply_overlay(list(edges), {}, [_row(expect=h)], applied, errs)
    assert not errs and out == [] and applied[0][0] == "o1"
    applied, errs = [], []
    out = CT.apply_overlay(list(edges), {}, [_row(op="replace", row=new_row, expect=h)], applied, errs)
    assert not errs and len(out) == 1 and out[0].dst.zone == "Ironforge" and out[0].src_line == "data_transit.lua:10"
    applied, errs = [], []
    out = CT.apply_overlay(list(edges), {}, [_row(op="add", row=new_row, target="data_transit.lua:99", expect=None)],
                           applied, errs)
    assert not errs and len(out) == 2 and out[1].src_line == "overlay:1"
    # a stale target: the pinned text no longer equals what the row expects -> error (the compile exits 1)
    applied, errs = [], []
    CT.apply_overlay(list(edges), {}, [_row(expect="f" * 64)], applied, errs)
    assert errs and "stale overlay" in errs[0]
    errs = []
    CT.apply_overlay(list(edges), {}, [_row(target="data_transit.lua:11", expect=h)], [], errs)
    assert errs and "not a compiled row" in errs[0]


def test_gap_classes():
    assert M.gap_class("Use your Mole Machine and select X", "", "", None) == "mole-machine"
    assert M.gap_class("", "Stormwind", "", 265225) == "mole-machine"
    assert M.gap_class("", "Mechagon Island", "", None) == "mechagon"
    assert M.gap_class("Dalaran", "Dalaran", "", None) == "unclassified"


def test_compile_taxi_two_nodes(tmp_path):
    f = tmp_path / "data.lua"
    f.write_text(TAXI_LUA)
    points, flights = D.parse_taxipoints(str(f)), D.parse_flightcost(str(f))

    class Res:
        def resolve(self, node):
            return (1, node.x * 10.0, node.y * 10.0)

    facts = DB.Facts()
    facts.taxi_spawns[33454].append((1, 347.5, 485.3))
    facts.taxi_spawns[4267].append((1, 344.1, 479.9))
    nodes = {28: (1, 344.0, 480.0, 0.0, "Astranaar, Ashenvale"), 26: (1, 0.0, 0.0, 0.0, "Lor'danel"),
             167: (1, 900.0, 900.0, 0.0, "Forest Song")}
    rows, drops, stats = CT.compile_taxi(points, flights, nodes, Res(), facts, CT.Radii(), False,
                                         C.Translator(mapart=lambda u: None))
    # -11 -> -12 (custom operator, spawn present, questKnown gate); 28 -> 26/167 (node 28 has the A flight master)
    kinds = {(r.taxi_src, r.taxi_dst): r for r in rows}
    assert set(kinds) == {(-11, -12), (28, 26), (28, 167)}
    r = kinds[(-11, -12)]
    assert r.kind == 11 and r.ref_type == 1 and r.ref_id == 33454 and r.cost == 49.0 and r.faction == 1
    assert r.gate == {"p": "quest_done", "a": [13646]}
    assert r.key_text.startswith("flightcost -11 -> -12|{name=")
    assert kinds[(28, 26)].ref_id == 4267 and kinds[(28, 26)].gate == {"p": "quest_done", "a": [52062]}
    # drop: no world-DB spawn for the flight master
    facts.taxi_spawns.pop(33454)
    rows, drops, stats = CT.compile_taxi(points, flights, nodes, Res(), facts, CT.Radii(), False,
                                         C.Translator(mapart=lambda u: None))
    assert (-11, -12) not in {(r.taxi_src, r.taxi_dst) for r in rows}
    assert any("no spawn in the world DB" in d[0] and d[1] == "taxi" for d in drops)


def test_cli_pin_mismatch_and_bad_overlay_exit_1(tmp_path):
    """The real CLI: a pin mismatch names the file (exit 1); an overlay row with no ledger exits 1."""
    root = T.runtime_root()
    client = root / "client" / "_retail_"
    if not (client / T.LIBROVER_SUB / "data_transit.lua").exists():
        pytest.skip("client data not on this host")
    pin = tmp_path / "pin.json"
    pin.write_text(json.dumps({"toc_version": "0.0", "nodes_version": 1, "files": {}}))
    cmd = [sys.executable, "-c", "import sys; sys.path.insert(0, %r); import compile_travel as T; T.main()" % TOOL,
           "--no-db", "--pin", str(pin), "--out", str(tmp_path / "out")]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    assert proc.returncode == 1 and "Libs-Retail/LibTaxi-1.0/data.lua" in proc.stderr and "--repin" in proc.stderr
    ov = _write_overlay(tmp_path, [_row(ledger="")])
    proc = subprocess.run(cmd[:-4] + ["--no-pin", "--overlay", str(ov), "--out", str(tmp_path / "out")],
                          capture_output=True, text=True)
    assert proc.returncode == 1 and "ledger" in proc.stderr


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"] + sys.argv[1:]))
