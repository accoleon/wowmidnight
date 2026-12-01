#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10", "click>=8.1,<9"]
# ///
"""travel-compiler offline tests (item 521): parser, cond -> condition rows (item 745), InPhase, dedupe, matcher.

Run: `uv run --script tools/travel-compiler/tests/test_travel.py`. No DB, no model call; the one end-to-end
test (an injected unknown predicate is listed unparsed) runs only when the client data is on this host.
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
import travel_data as D      # noqa: E402
import travel_db as DB       # noqa: E402
import compile_travel as T   # noqa: E402
import travel_meta as M      # noqa: E402

# Item 745: LibRover's `cond` goes through the guide compiler's one condition parser (compile_condition).
cg = T.load_guide_compiler()

# UiMapXMapArt rows (PhaseID, UiMapArtID) the real DB2 has for UiMap 62 (Darkshore), 81 (Silithus), 17 (Blasted Lands)
MAPART = {62: [(0, 67), (12608, 1176)], 81: [(0, 86), (9491, 962)], 17: [(0, 18), (2801, 628), (3146, 628), (4193, 628)]}


@pytest.fixture(autouse=True)
def resolver():
    cg.set_cond_resolver(cg.CondResolver(mapart=MAPART, pois={5369: (52969, 6703), 6573: (77279, 0), 6574: (77280, 0), 8794: (151610, 0)}))
    yield
    cg.set_cond_resolver(None)


def tr():
    return T.CondCompiler(cg)


def gate(text):
    """compile_condition -> True | False | sorted (alt, kind, arg1, arg2, op, negate) tuples."""
    g = cg.compile_condition(text)
    if isinstance(g, bool):
        return g
    return sorted((r["alt"], r["kind"], r["arg1"], r["arg2"], r["op"], r["negate"]) for r in g)


# Real LibRover conds (data_transit / data.lua / data_items / LibTaxi): every one compiles to typed rows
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
    "not C_UnitAuras.GetPlayerAuraBySpellID(1214374)", "C_QuestLog.GetLogIndexForQuestID(56719)",
    "local m=ZGV.CurrentMapID return m==1543 or m==1823",
    "return not ZGV.Parser.ConditionEnv.indoors() and IsQuestFlaggedCompleted(53601) ",
]


def test_real_conds_compile_to_typed_rows():
    for c in REAL_CONDS:
        g = cg.compile_condition(c)
        assert isinstance(g, list) and g, c
        assert not [r for r in g if r["kind"] == "unparsed"], c


def test_class_and_quest():
    assert gate("PlayerCompletedQuest(40645) and select(2,UnitClass('player'))=='WARRIOR'") == [
        (0, "class", 1, None, None, 0), (0, "quest_completed", 40645, None, None, 0)]


def test_level_compare_and_flip():
    assert gate("PlayerLevel() >= 10") == [(0, "level", None, 10, ">=", 0)]
    assert gate("10 <= UnitLevel('player')") == [(0, "level", None, 10, ">=", 0)]


def test_constants_fold_before_runtime():
    assert gate("not ZGV.IsLegionBoatLock()") is True
    assert gate("covenant('Kyrian') and covenantnetwork() == 3") is False
    assert gate("covenantnetwork() >= 2 and PlayerCompletedQuest(1)") is False
    assert gate("PlayerHasToy(1) or PlayerCompletedQuest(9)") == [(0, "quest_completed", 9, None, None, 0)]
    assert gate("local c=ZGV.Parser.ConditionEnv return c.Necrolord or not (c.Kyrian or c.NightFae or c.Venthyr) or c.level < 60") is True


def test_ui_map_indoors_and_achievement_criterion():
    assert gate("ZGV.CurrentMapID==942") == [(0, "ui_map", 942, None, None, 0)]
    assert gate("ZGV.CurrentMapID~=942") == [(0, "ui_map", 942, None, None, 1)]
    assert gate("local m=ZGV.CurrentMapID return m==942 or m==1543") == [
        (0, "ui_map", 942, None, None, 0), (1, "ui_map", 1543, None, None, 0)]
    assert gate("not ZGV.Parser.ConditionEnv.indoors() and IsQuestFlaggedCompleted(53601)") == [
        (0, "indoors", None, None, None, 1), (0, "quest_completed", 53601, None, None, 0)]
    assert gate("ZGV.Parser.ConditionEnv.achieved(41806,3)") == [(0, "achievement", 41806, 3, None, 0)]


def test_events_poi_spell_aura():
    assert gate("ZGV.Parser.ConditionEnv.isevent('Love is in the Air')") == [(0, "game_event", 8, None, None, 0)]
    assert gate("ZGV:FindEvent('DARKMOON FAIRE')") == [(0, "game_event", 3, None, None, 0)]
    assert gate("ZGV:IsPOIActive(5369)") == [(0, "player_condition", 52969, None, None, 0),
                                             (0, "world_state_expression", 6703, None, None, 0)]
    assert gate("IsSpellKnown(223413)") == [(0, "spell_known", 223413, None, None, 0)]
    assert gate("not C_UnitAuras.GetPlayerAuraBySpellID(1214374)") == [(0, "aura", 1214374, None, None, 1)]


def test_faction_group():
    assert gate("UnitFactionGroup('player')=='Horde'") == [(0, "faction", 1, None, None, 0)]
    assert gate("UnitFactionGroup('player')~='Alliance'") == [(0, "faction", 0, None, None, 1)]


def test_unknown_atoms_stay_unparsed_rows():
    g = cg.compile_condition("PlayerCompletedQuest(1) and ZGV.Parser.ConditionEnv.specialtalent(1907)")
    assert [(r["kind"], r["raw"]) for r in g] == [("quest_completed", None), ("unparsed", "ZGV.Parser.ConditionEnv.specialtalent(1907)")]
    assert cg.compile_condition("ZGV.InPhase('Some New Phase')")[0]["kind"] == "unparsed"


def test_map_art_phases_resolve_to_phase_ids():
    # Darkshore's phase-less art 67 is the default: shown while the other art's phase 12608 is not
    assert gate("ZGV.InPhase('Old Darnassus')") == [(0, "phase", 12608, None, None, 1)]
    assert gate("not ZGV.InPhase('Old Darnassus')") == [(0, "phase", 12608, None, None, 0)]
    assert gate("ZGV.InPhase('NewBlastedLands')") == [(0, "phase", 2801, None, None, 0), (1, "phase", 3146, None, None, 0),
                                                      (2, "phase", 4193, None, None, 0)]
    cg.set_cond_resolver(None)
    assert cg.compile_condition("ZGV.InPhase('Old Darnassus')")[0]["kind"] == "unparsed"


def test_named_phases():
    assert {r[2] for r in gate("ZGV.InPhase('UndercityOoze')")} == {51443, 60361, 46727, 58983, 65655, 65656, 52758}
    assert gate("ZGV.InPhase('Warfront Darkshore Control')") is False
    bfa = gate("ZGV.InPhase('BFA')")
    assert {(r[1], r[2]) for r in bfa if r[1] == "faction"} == {("faction", 0), ("faction", 1)}


def test_partitioned_phases_contradiction_is_constant_false():
    # the three Undercity phases partition the quest states: "in none of them" is never true (data_transit.lua:1387)
    assert gate("not ZGV.InPhase('Old Undercity') and not ZGV.InPhase('UndercityCharred') "
                "and not ZGV.InPhase('UndercityOoze')") is False


# --- gates: AND / dedupe / ids ---------------------------------------------------------------------------

def test_gate_and_with_the_implicit_spell():
    g = cg.compile_condition("PlayerCompletedQuest(1) or PlayerCompletedQuest(2)")
    both = T.gate_and([[T.cond_row("spell_known", 5)], g])
    assert sorted((r["alt"], r["kind"], r["arg1"]) for r in both) == [
        (0, "quest_completed", 1), (0, "spell_known", 5), (1, "quest_completed", 2), (1, "spell_known", 5)]
    assert T.gate_and([True, True]) is True and T.gate_and([g, False]) is False


def test_gate_dedupe_and_stable_ids():
    a = cg.compile_condition("PlayerCompletedQuest(1) and PlayerLevel() >= 10")
    b = cg.compile_condition("PlayerCompletedQuest(1) and PlayerLevel() >= 10 ")
    assert T.gate_key(a) == T.gate_key(b) and cg.condition_key(a) == cg.condition_key(b)
    taken = {}
    ia = cg.condition_id(cg.condition_key(a), taken)
    assert cg.condition_id(cg.condition_key(b), taken) == ia
    assert ia == cg.condition_id(cg.condition_key(a), {})            # stable across runs
    assert cg.condition_id(cg.condition_key(cg.compile_condition("PlayerCompletedQuest(2)")), taken) != ia


def test_and_dedupes_repeated_tests():
    assert gate("PlayerCompletedQuest(1) and (PlayerCompletedQuest(1) and PlayerLevel() >= 3)") == [
        (0, "level", None, 3, ">=", 0), (0, "quest_completed", 1, None, None, 0)]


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

class FakeDb:
    """tc-probe's Db shape: query(sql) -> rows of strings, answered by the first matching SQL fragment."""

    def __init__(self, answers):
        self.answers, self.sql = answers, []

    def query(self, sql):
        self.sql.append(sql)
        for frag, rows in self.answers.items():
            if frag in sql:
                return [tuple(str(c) for c in r) for r in rows]
        return []


def test_load_tables_through_tc_probe_db():
    db = FakeDb({"FROM creature_template WHERE npcflag & 16777217": [(143567, 16777216)],
                 "FROM npc_spellclick_spells": [(143567, 288150)],
                 "FROM creature WHERE id IN": [(143567, 2081, 1683.99, 483.58)],
                 "FROM gameobject_template": [(1, 22, 10059, "Portal to Stormwind"), (2, 5, 0, "G_Pumpkin_01")],
                 "FROM gameobject WHERE id IN": [(1, 0, -9000, 900)],
                 "FROM game_event": [(8, "Love is in the Air")]})
    t = DB.load_tables(db)
    assert t["creature"] == [(143567, 2081, 1683.99, 483.58)]
    assert [r[0] for r in t["gameobject_template"]] == [1]          # a named generic portal only by its name
    assert t["gameobject"] == [(1, 0, -9000, 900)] and t["game_event"] == [(8, "Love is in the Air")]
    assert t["taxi_creature"] == [] and not any("IN ()" in q for q in db.sql)


def test_load_diag_grid_through_tc_probe_db():
    db = FakeDb({"FROM gameobject g": [(1, 0, 10.0, 10.0, 22, "Portal")],
                 "FROM creature c": [(5, 0, 12.0, 10.0, "Guard", 1)]})
    near = DB.load_diag(db).near(0, 10.0, 10.0, 5.0)
    assert [p for _d, p in near] == [("go", 1, "Portal", "type 22"), ("cr", 5, "Guard", "npcflag 1")]


def test_event_only_portal_edge_gets_the_game_event_gate(tmp_path):
    w = T.tcworld.World({"gameobject": [(1, 411616, 0, 1.0, 2.0, 3.0, 0, 0), (2, 414929, 1, 1.0, 2.0, 3.0, 0, 0),
                                        (3, 555, 0, 0.0, 0.0, 0.0, 4321, 0)]},
                        {"gameobject": [(8, 1), (8, 2)]}, [], [], [])
    lvl = cg.compile_condition("level >= 10")
    rows = [T.Row(kind=1, src=(0, 1.0, 2.0), dst=(1, 0.0, 0.0), gate=True, ref_type=2, ref_id=411616, src_line="a:1"),
            T.Row(kind=1, src=(1, 1.0, 2.0), dst=(0, 0.0, 0.0), gate=lvl, ref_type=2, ref_id=414929, src_line="a:2"),
            T.Row(kind=1, src=(0, 0.0, 0.0), dst=(1, 0.0, 0.0), gate=True, ref_type=2, ref_id=555, src_line="a:3"),
            T.Row(kind=12, src=(0, 0.0, 0.0), dst=(0, 9.0, 0.0), gate=True, ref_type=0, ref_id=0, src_line="w:1")]
    found, gated = T.probe_edges(rows, w)
    assert gated == 2
    assert rows[0].gate == [dict(T.cond_row("game_event", 8), alt=0)]
    assert sorted(r["kind"] for r in rows[1].gate) == ["game_event", "level"] and {r["alt"] for r in rows[1].gate} == {0}
    assert rows[2].gate is True and rows[3].gate is True
    assert [(d.kind, d.ref_id, d.entry, d.src_line) for d in found] == [("phase_unreached", 3, 555, "a:3")]
    for n, r in enumerate(rows):
        r.gate_id = cg.condition_id(cg.condition_key(r.gate), {}) if r.gate is not True else None
        r.cost, r.title, r.content_key, r.key_text, r.two_way, r.faction = 0, "", f"k{n}", "", False, 0
    gate_rows = {cg.condition_key(r.gate): (r.gate_id, r.gate) for r in rows if r.gate is not True}
    T.emit_sql(rows, gate_rows, tmp_path / "e.sql")
    assert "'game_event',8" in (tmp_path / "e.sql").read_text()


def test_portal_templates_by_type_or_name():
    # TDB names generic (5) / door (0) objects 'Portal to X' / 'Instance Portal'; a bare 'Gate' door is not one
    assert DB.is_portal_template(22, "anything") and DB.is_portal_template(10, "x")
    assert DB.is_portal_template(5, "Instance Portal") and DB.is_portal_template(5, "Portal to Inner Maraudon")
    assert DB.is_portal_template(0, "Alliance Teleporter") and DB.is_portal_template(43, "Legion Gateway")
    assert not DB.is_portal_template(0, "Gate") and not DB.is_portal_template(5, "G_Pumpkin_01")
    assert not DB.is_portal_template(7, "Portal chair")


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
    f.creatures.add(2081, 1683.9, 483.5, (143567, frozenset({"spellclick"}), (288150,)))
    f.spell_targets[288150] = [(0, -8190.0, 780.0)]
    f.go_names = {176296: "Portal to Orgrimmar", 555: "Portal to Outland"}
    f.npc_names = {143567: "Mole Machine"}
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


def test_no_teleport_no_route():
    # item 748: an object with no spell, or a click / object spell with no target, is no route
    f = facts()
    f.gameobjects.add(0, 3000.0, 3000.0, (244516, None))
    f.go_names[244516] = "Portal Back"
    m = T.Matcher(f, T.Radii(), FakeCG)
    assert m.portal("portal", "Click the Portal Back", (0, 3000.0, 3000.0), (1, 0.0, 0.0)) == (
        "object/click near source has no teleport (no spell, or a spell with no target)")
    f.creatures.add(0, 3000.0, 3002.0, (32823, frozenset({"spellclick"}), (134931,)))   # a mount spell: no target
    f.npc_names[32823] = "Darkmoon Strider"
    assert isinstance(m.portal("portal", "Click the Portal Back", (0, 3000.0, 3000.0), (1, 0.0, 0.0)), str)


def test_cpp_scripted_teleport_needs_the_title_to_name_it():
    # item 748: a spell with a C++ SpellScript and no target counts only when the action title names the object
    f = facts()
    f.gameobjects.add(530, 10034.0, -7000.0, (184502, 35376))
    f.go_names[184502] = "Orb of Translocation"
    f.spell_scripts = {35376}
    m = T.Matcher(f, T.Radii(), FakeCG)
    assert m.portal("portal", "Click the Orb of Translocation", (530, 10034.0, -7000.0), (0, 1805.0, 346.0)).ref_id == 184502
    assert isinstance(m.portal("portal", "", (530, 10034.0, -7000.0), (0, 1805.0, 346.0)), str)
    assert isinstance(m.portal("portal", "Click the Portal", (530, 10034.0, -7000.0), (0, 1805.0, 346.0)), str)


def test_title_must_name_the_object():
    # item 748: an action title names its object; a title that is no action relies on the teleport check
    m = T.Matcher(facts(), T.Radii(), FakeCG)
    assert m.portal("portal", "Click the Torch", (0, -8990.0, 905.0), (1, 1590.0, -4410.0)) == (
        "no object/NPC near source whose name matches the title")
    assert m.portal("portal", "You must be at least 10 to enter Outland.", (0, -8990.0, 905.0),
                    (1, 1590.0, -4410.0)).ref_id == 176296
    assert m.portal("portal", "", (0, -8990.0, 905.0), (1, 1590.0, -4410.0)).ref_id == 176296


def test_transit_sections_and_no_spawn_grouping(tmp_path):
    p = tmp_path / "data_transit.lua"
    p.write_text("----   PORTALS   ----\n\t-- ALLIANCE --\nx\n\t-----     MIDNIGHT     -----\n\t\t---   VAL   ---\n"
                 "y\n\t-- KALIMDOR --\nz\n-- BOATS AND ZEPPELINS --\n\t-- KALIMDOR --\nw\n")
    secs = T.transit_sections(p)
    assert secs == [(1, "PORTALS"), (4, "MIDNIGHT"), (7, "KALIMDOR"), (9, "BOATS AND ZEPPELINS")]
    drops = [(T.NO_SPAWN, "portal", "", "data_transit.lua:6", "", None, ""),
             (T.NO_SPAWN, "portal", "", "data_transit.lua:11", "", None, ""),
             ("other", "portal", "", "data_transit.lua:8", "", None, "")]
    assert T.no_spawn_by_section(drops, secs) == [("MIDNIGHT", 1), ("BOATS AND ZEPPELINS", 1)]


def test_matcher_trigger_chain_through_an_intermediate_map():
    # item 703: Ironforge trigger 2175 -> tram map 369; 369's trigger 2171 -> Stormwind (LibRover's dst)
    f = DB.Facts()
    for mp, x, y, payload in ((0, -4840.3, -1330.5, (2175, 10.0, 369, 69.2, 10.4)),
                              (369, 80.2, 2490.9, (2171, 10.0, 0, -8359.3, 517.6)),
                              (369, 76.0, 10.5, (2166, 10.6, 0, -4839.5, -1317.7))):
        f.triggers.add(mp, x, y, payload)
        f.trigger_exits[mp].append((payload[0], x, y) + payload[2:])
    f.crossable_maps = {369}
    m = T.Matcher(f, T.Radii(), FakeCG)
    got = m.portal("portal", "Enter Ironforge Deeprun Tram portal", (0, -4839.6, -1321.8), (0, -8356.2, 513.3))
    assert (got.kind, got.ref_type, got.ref_id, got.basis) == (3, 4, 2175, "areatrigger chain")
    # a chain whose exit lands back at the source is no edge (an instance's own exit trigger)
    msg = m.portal("portal", "Enter", (0, -4839.6, -1321.8), (0, -4600.0, -1300.0))   # 2166 is 240 yd from it
    assert isinstance(msg, str) and "elsewhere" in msg
    # the compiler's own dst for `Deeprun Tram/1`: on the tram map, at the far exit trigger 2171
    got = m.portal("portal", "Enter Ironforge Deeprun Tram portal", (0, -4839.6, -1321.8), (369, 69.6, 2480.7))
    assert (got.ref_id, got.basis) == (2175, "areatrigger chain")
    # ...but not a dst on the tram map back at the landing's own exit (2166): that is the direct match's job
    assert isinstance(m.portal("portal", "Enter", (0, -4839.6, -1321.8), (369, 470.0, 10.5)), str)   # 401 yd from landing, 394 from 2166
    # the reverse crosses Eastern Kingdoms (a continent), so it is no chain: the two-way edge is demoted
    assert isinstance(m.portal("portal", "Enter", (369, 69.6, 2480.7), (0, -4839.6, -1321.8)), str)
    f.crossable_maps = set()
    assert isinstance(m.portal("portal", "Enter", (0, -4839.6, -1321.8), (369, 69.6, 2480.7)), str)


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


# --- end to end: an injected unknown predicate is listed, its gate kept closed (item 745) ----------------

def _runtime():
    root = T.runtime_root()
    lib = root / "client" / "_retail_" / T.LIBROVER_SUB
    dbc = root / "data" / "dbc" / "enUS"
    return lib, dbc


# --- item 1308: a taxi node's UiMap is the one of the taxipoints zone it is listed under (LibTaxi InitializeTaxis) ---

TAXI_UI_LUA = """data.taxipoints = {}
data.taxipoints[0]={
	['Dun Morogh']={
		{name="Gol'Bolar Quarry",faction="A",npc="Dominic Galebeard",npcid=43702,x=75.87,y=54.44},
	},
}
data.taxipoints[870]={
	['Kun-Lai Summit']={
		{name="Binan Village",faction="B",npc="Jo the Wind Watcher",npcid=61474,x=72.55,y=94.17},
	},
}
data.taxipoints[2222]={
	['Oribos']={
		{name="Oribos",faction="B",npc="Pathscribe",npcid=162666,x=60.83,y=68.60,f=1},
	},
}
data.flightcost = {}
data.flightcost[0]={
	{
		nodeID = 620,
		name = "Gol'Bolar Quarry, Dun Morogh",
		neighbors = {
			[2395] = 10, -- Oribos
			[1017] = 10, -- Binan
		},
	},
	{
		nodeID = 2395,
		name = "Oribos",
		neighbors = {
			[620] = 10,
		},
	},
	{
		nodeID = 1017,
		name = "Binan Village, Kun-Lai Summit",
		neighbors = {
			[620] = 10,
		},
	},
}
"""


@pytest.mark.skipif(not (_runtime()[0] / "data_transit.lua").exists() or not (_runtime()[1] / "UiMapAssignment.db2").exists(),
                    reason="client data / DB2 not on this host")
def test_taxi_node_ui_is_the_taxipoints_zone_ui(tmp_path):
    lib, dbc = _runtime()
    res = T.Resolver(cg, str(T.runtime_root() / "client" / "_retail_"), str(dbc))
    f = tmp_path / "data.lua"
    f.write_text(TAXI_UI_LUA)
    points, flights = D.parse_taxipoints(str(f)), D.parse_flightcost(str(f))
    nodes = {620: (0, -5714.14, -1578.64, 383.2, "Gol'Bolar Quarry, Dun Morogh"),
             2395: (2222, -1902.44, 1214.76, 5450.87, "Oribos"),
             1017: (870, 1690.11, 303.958, 479.0, "Binan Village, Kun-Lai Summit")}
    facts = DB.Facts()
    facts.taxi_spawns[43702].append((0, -5714.0, -1578.6))
    facts.taxi_spawns[162666].append((2222, -1902.4, 1214.8))
    facts.taxi_spawns[61474].append((870, 1690.1, 303.9))
    rows, drops, stats = T.compile_taxi(points, flights, nodes, res, facts, T.Radii(), False, T.CondCompiler(cg))
    got = {(r.taxi_src, r.taxi_dst): r for r in rows}
    assert got, drops
    quarry = got[(620, 2395)]
    assert quarry.src_ui == 27 and quarry.src_floor == res.floor_of(27)       # not UiMap 31, the WMO-bound mine
    assert quarry.dst_ui == res.zone_ui("Oribos")                              # LibTaxi ignores the row's f=
    assert got[(620, 1017)].dst_ui == res.zone_ui("Kun-Lai Summit")
    assert got[(1017, 620)].src_ui == res.zone_ui("Kun-Lai Summit") not in (None, 1579, 434)


@pytest.mark.skipif(not (_runtime()[0] / "data_transit.lua").exists() or not (_runtime()[1] / "UiMap.db2").exists(),
                    reason="client data / DB2 not on this host")
def test_injected_unknown_predicate_is_listed_unparsed(tmp_path):
    lib, _ = _runtime()
    inj = tmp_path / "lib"
    inj.mkdir()
    for f in lib.glob("*.lua"):
        (inj / f.name).write_text(f.read_text(encoding="utf-8", errors="replace"), encoding="utf-8")
    text = (inj / "data_transit.lua").read_text(encoding="utf-8")
    needle = "{cond:PlayerLevel() >= 10}"
    assert needle in text
    (inj / "data_transit.lua").write_text(text.replace(needle, "{cond:ZGV:BrandNewPredicate(77) and PlayerLevel() >= 10}", 1),
                                          encoding="utf-8")
    proc = subprocess.run([sys.executable, "-c",
                           "import sys; sys.path.insert(0, %r); import compile_travel as T; T.main()" % TOOL,
                           "--no-db", "--no-pin", "--librover-dir", str(inj), "--out", str(tmp_path / "out")],
                          capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    report = (tmp_path / "out" / "report.md").read_text(encoding="utf-8")
    assert "## Unparsed gate atoms" in report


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
    for n in ("data_transit.lua", "data_dungeons.lua", "data_items.lua", "data_borders.lua", "data_floorcrossings.lua",
              "data_indoors.lua", "data_inns.lua", "data_advanced.lua"):
        (addon / "Libs-Retail/LibRover-1.0" / n).write_text("-- " + n)
    (addon / "Libs-Retail/LibTaxi-1.0/data.lua").write_text(TAXI_LUA)
    (addon / "MapCoords.lua").write_text("-- MapCoords.lua")
    return addon


def test_pin_roundtrip_and_mismatch(tmp_path):
    addon = _pin_tree(tmp_path)
    pin = tmp_path / "pin.json"
    got = M.write_pin(pin, addon)
    assert got["toc_version"] == "9.6" and got["nodes_version"] == 728 and len(got["files"]) == 12
    assert M.check_pin(pin, addon) == []
    (addon / "Libs-Retail/LibTaxi-1.0/data.lua").write_text(TAXI_LUA + "-- changed\n")
    bad = M.check_pin(pin, addon)
    assert len(bad) == 1 and "Libs-Retail/LibTaxi-1.0/data.lua" in bad[0]
    (addon / "ZygorGuidesViewer.toc").write_text("## Version: 9.7\n")
    assert any("ZygorGuidesViewer.toc" in b and "9.7" in b for b in M.check_pin(pin, addon))
    assert all(len(h) == 64 for h in json.loads(pin.read_text())["files"].values())


def _row(**kw):
    base = {"id": "o1", "target": "data_transit.lua:10", "op": "drop", "row": None, "reason": "r",
            "expect": "0" * 64}
    base.update(kw)
    return base


def _write_overlay(tmp_path, rows):
    p = tmp_path / "overlay.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return p


def test_overlay_validation(tmp_path):
    ok, err = M.load_overlay(_write_overlay(tmp_path, [_row()]))
    assert not err and len(ok) == 1
    _, err = M.load_overlay(_write_overlay(tmp_path, [_row(reason="")]))
    assert any("missing reason" in e for e in err)
    _, err = M.load_overlay(_write_overlay(tmp_path, [_row(), _row()]))
    assert any("duplicate id" in e for e in err)
    _, err = M.load_overlay(_write_overlay(tmp_path, [_row(op="replace", row=None)]))
    assert any("needs a row" in e for e in err)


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


def test_overlay_add_carries_src_z_and_dst_z(tmp_path):
    """Item 1150: a same-map two-floor portal pins its floors' heights; a non-number or a drop row is refused."""
    edges, _ = _edges()
    new_row = "Stormwind City/0 49.74,10.67 -to- Stormwind City/0 49.80,10.70 {mode:PORTAL}"
    ov = _row(op="add", row=new_row, target="data_transit.lua:99", expect=None, src_z=29.3, dst_z=48.3)
    ok, err = M.load_overlay(_write_overlay(tmp_path, [ov]))
    assert not err
    applied, errs = [], []
    out = CT.apply_overlay(list(edges), {}, ok, applied, errs)
    assert not errs and (out[-1].src_z, out[-1].dst_z) == (29.3, 48.3) and out[0].src_z is None
    _, err = M.load_overlay(_write_overlay(tmp_path, [dict(ov, dst_z="high")]))
    assert any("dst_z must be a number" in e for e in err)
    _, err = M.load_overlay(_write_overlay(tmp_path, [_row(src_z=1.0)]))
    assert any("src_z must be a number" in e for e in err)


def test_gap_classes():
    assert M.gap_class("Use your Mole Machine and select X", "", "", None) == "mole-machine"
    assert M.gap_class("", "Stormwind", "", 265225) == "mole-machine"
    assert M.gap_class("", "Mechagon Island", "", None) == "mechagon"
    assert M.gap_class("Dalaran", "Dalaran", "", None) == "unclassified"
    # item 704 spawned the Vale shrines' capital portals, so their edges compile and are no longer a gap class
    assert M.gap_class("", "Shrine of Seven Stars", '"Shrine of Seven Stars/2 1,2 -to- @sw_tp_dst {mode:PORTAL}"',
                       None) == "unclassified"
    assert M.gap_class("", "Vale of Eternal Blossoms New", '"... -to- Vale Vision/0"', None) == "unclassified"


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
                                         T.CondCompiler(cg))
    # -11 -> -12 (custom operator, spawn present, questKnown gate); 28 -> 26/167 (node 28 has the A flight master)
    kinds = {(r.taxi_src, r.taxi_dst): r for r in rows}
    assert set(kinds) == {(-11, -12), (28, 26), (28, 167)}
    r = kinds[(-11, -12)]
    assert r.kind == 11 and r.ref_type == 1 and r.ref_id == 33454 and r.cost == 49.0 and r.faction == 1
    assert r.gate == [T.cond_row("quest_completed", 13646)]
    assert r.key_text.startswith("flightcost -11 -> -12|{name=")
    assert kinds[(28, 26)].ref_id == 4267 and kinds[(28, 26)].gate == [T.cond_row("quest_completed", 52062)]
    # drop: no world-DB spawn for the flight master
    facts.taxi_spawns.pop(33454)
    rows, drops, stats = CT.compile_taxi(points, flights, nodes, Res(), facts, CT.Radii(), False,
                                         T.CondCompiler(cg))
    assert (-11, -12) not in {(r.taxi_src, r.taxi_dst) for r in rows}
    assert any("no spawn in the world DB" in d[0] and d[1] == "taxi" for d in drops)


def test_taxi_no_spawn_substitute_and_gap_classes(tmp_path):
    """Item 699: a LibTaxi npc with no spawn is served by another flight master within 10 yd of the node;
    otherwise its drop is classed zone-unspawned / template-not-flightmaster / spawn-missing."""
    f = tmp_path / "data.lua"
    f.write_text(TAXI_LUA)
    points, flights = D.parse_taxipoints(str(f)), D.parse_flightcost(str(f))

    class Res:
        def resolve(self, node):
            return (1, node.x * 10.0, node.y * 10.0)

    nodes = {28: (1, 344.0, 480.0, 0.0, "Astranaar, Ashenvale"), 26: (1, 0.0, 0.0, 0.0, "Lor'danel"),
             167: (1, 900.0, 900.0, 0.0, "Forest Song")}

    def run(facts):
        rows, drops, stats = CT.compile_taxi(points, flights, nodes, Res(), facts, CT.Radii(), False,
                                             T.CondCompiler(cg))
        return {(r.taxi_src, r.taxi_dst): r for r in rows}, [d for d in drops if "no spawn" in d[0]], stats

    facts = DB.Facts()
    facts.taxi_spawns[4267].append((1, 344.1, 479.9))
    # node -11 (Sentinel Luara 33454, at 347.5,485.3) has no spawn; flight master 99001 stands 4 yd away
    facts.flightmasters.add(1, 351.5, 485.3, 99001)
    rows, drops, stats = run(facts)
    r = rows[(-11, -12)]
    assert r.ref_id == 99001 and r.taxi_sub == (33454, 4.0) and stats["taxi_substitute"] == 1 and not drops
    # 11 yd away is not the node's flight master
    facts.flightmasters = DB.Grid()
    facts.flightmasters.add(1, 358.5, 485.3, 99001)
    rows, drops, _ = run(facts)
    assert (-11, -12) not in rows and [d[6] for d in drops] == ["zone-unspawned"]       # map 1 has no spawns
    facts.map_creatures = {1: CT.MIN_MAP_SPAWNS}
    rows, drops, _ = run(facts)
    assert [d[6] for d in drops] == ["template-not-flightmaster"]                         # no template row
    facts.taxi_npcflag = {33454: 1}
    assert [d[6] for d in run(facts)[1]] == ["template-not-flightmaster"]                 # gossip only
    facts.taxi_npcflag = {33454: 8193}
    assert [d[6] for d in run(facts)[1]] == ["spawn-missing"]


def test_taxi_no_npcid_takes_the_spawned_flight_master(tmp_path):
    """Item 700: a taxipoints row with no npcid takes the flight master spawned within 10 yd of the node; otherwise
    its drop is classed zone-unspawned (the map has no content) or npc-unknown. With no world DB it stays a drop."""
    f = tmp_path / "data.lua"
    f.write_text(TAXI_LUA.replace('npc="Daelyshia",npcid=4267,', ''))
    points, flights = D.parse_taxipoints(str(f)), D.parse_flightcost(str(f))

    class Res:
        def resolve(self, node):
            return (1, node.x * 10.0, node.y * 10.0)

    nodes = {28: (1, 344.0, 480.0, 0.0, "Astranaar, Ashenvale"), 26: (1, 0.0, 0.0, 0.0, "Lor'danel"),
             167: (1, 900.0, 900.0, 0.0, "Forest Song")}

    def run(facts, permissive=False):
        rows, drops, _ = CT.compile_taxi(points, flights, nodes, Res(), facts, CT.Radii(), permissive,
                                         T.CondCompiler(cg))
        return {(r.taxi_src, r.taxi_dst): r for r in rows}, [d for d in drops if "no npcid" in d[0]]

    facts = DB.Facts()
    facts.flightmasters.add(1, 347.0, 484.0, 99002)                       # 5 yd from node 28
    rows, drops = run(facts)
    assert {k: (r.ref_id, r.taxi_sub) for k, r in rows.items() if k[0] == 28} == {
        (28, 26): (99002, (None, 5.0)), (28, 167): (99002, (None, 5.0))} and not drops
    facts.flightmasters = DB.Grid()
    rows, drops = run(facts)
    assert not any(k[0] == 28 for k in rows) and [d[6] for d in drops] == ["zone-unspawned"] * 2
    facts.map_creatures = {1: CT.MIN_MAP_SPAWNS}
    assert [d[6] for d in run(facts)[1]] == ["npc-unknown"] * 2
    assert len(run(DB.Facts(), permissive=True)[1]) == 2


def test_cli_pin_mismatch_and_bad_overlay_exit_1(tmp_path):
    """The real CLI: a pin mismatch names the file (exit 1); an overlay row with no reason exits 1."""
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
    ov = _write_overlay(tmp_path, [_row(reason="")])
    proc = subprocess.run(cmd[:-4] + ["--no-pin", "--overlay", str(ov), "--out", str(tmp_path / "out")],
                          capture_output=True, text=True)
    assert proc.returncode == 1 and "missing reason" in proc.stderr


# --- item 701: the walk graph ------------------------------------------------------------------------------

WALK_LUA = textwrap.dedent("""\
    data.basenodes.borders = {
        "Ashenvale 20.7,15.8 <radius:5> -x- Darkshore 38.8,96.4 <radius:7> {title_atob:Go on} {title_btoa:Come back} {fac:A}",
        --"Commented 1,1 -x- Commented 2,2",
        --[[
        "Blocked 1,1 -x- Blocked 2,2",
        --]]
        "Dalaran/1 10,10 @dal -x- Dalaran/2 20,20 {cond:ZGV.IsLegionOn()}",
        "@dal -x- Dalaran/2 30,30 <radius:9> {title:Both ways} {mode:FLY}",
        "Elwynn Forest 5,5", "@+ -x- Westfall 6,6",
    }
    """)


def _walk(tmp_path, text=WALK_LUA, name="data_borders.lua"):
    f = tmp_path / name
    f.write_text(text)
    errs = []
    pairs, seen = D.parse_walk_file(str(f), {}, errs)
    assert errs == []
    return pairs, seen


def test_walk_pairs_parse_borders(tmp_path):
    pairs, seen = _walk(tmp_path)
    assert seen == 4 and len(pairs) == 4 and all(p.kind == 12 and p.two_way for p in pairs)   # comment + block skipped
    a = pairs[0]
    assert (a.src.zone, a.dst.zone) == ("Ashenvale", "Darkshore") and a.faction == 1
    assert (a.src.opts.get("radius"), a.dst.opts.get("radius")) == ("5", "7")        # <radius> stays per endpoint
    assert a.title == "Go on" and a.title_btoa == "Come back" and a.cond is None
    b, c, d = pairs[1], pairs[2], pairs[3]
    assert b.cond == "ZGV.IsLegionOn()" and b.src.floor == 1 and b.dst.floor == 2
    assert c.src.zone == "Dalaran" and c.mode == "FLY" and c.title == "Both ways" and c.title_btoa is None
    assert d.src.zone == "Elwynn Forest" and d.dst.zone == "Westfall"                  # `@+` chains the previous node


def test_walk_pairs_floorcrossing_zone_index_and_continuation(tmp_path):
    lua = textwrap.dedent("""\
        data.basenodes.FloorCrossings = {
            ["The Coiled Isle"] = {
                "The Coiled Isle/0 45.48,75.78 <radius:10> -x- Crypt of the Denied/0 69.16,18.00 <radius:7>"..
                    "{title_atob:Enter the crypt} {title_btoa:Leave the crypt}",
            },
        }
        """)
    pairs, seen = _walk(tmp_path, lua, "data_floorcrossings.lua")
    assert seen == 1 and pairs[0].kind == 13 and pairs[0].title_btoa == "Leave the crypt"
    assert pairs[0].dst.opts["radius"] == "7"
    empty, n = _walk(tmp_path, "data.basenodes.indoorzones = {\n}\n", "data_indoors.lua")
    assert (empty, n) == ([], 0)                                                       # parsed as kind 13, none today


REGION_LUA = textwrap.dedent("""\
    data.basenodes.advanced = {
        {"REGION",name="a",center="Orgrimmar/2 50,51.34",radius=80},
        --{"REGION",name="commented",center="X 1,1",radius=1},
        --[[
        {"REGION",name="blocked",center="X 1,1",radius=1},
        --]]
        {"REGION",name="b",mapzone=125,zonematch="*/*/*/The Underbelly",nofly=1,greenborders={{"Dalaran",2}}, weird=7, polygon={{1,2},{3,4}}},
    }
    """)


def test_region_rows_parse_with_unknown_keys_kept(tmp_path):
    f = tmp_path / "data_advanced.lua"
    f.write_text(REGION_LUA)
    errs = []
    rows = D.parse_regions(str(f), errs)
    assert errs == [] and [r.fields["name"] for r in rows] == ["a", "b"]
    b = rows[1].fields
    assert b["weird"] == 7 and b["mapzone"] == 125 and b["nofly"] == 1
    assert D.lua_json(b["polygon"]) == [[1, 2], [3, 4]] and D.lua_json(b["greenborders"]) == [["Dalaran", 2]]


def test_greenborder_rows_pairs_oneway_and_cond(tmp_path):
    f = tmp_path / "data.lua"
    f.write_text(textwrap.dedent("""\
        data.greenborders = {
            {"A/0","B/0"},
            {"A/0","B/1","C/0"}, -- group
            {"Tazavesh/0","K'aresh/0", cond=function() return not C_UnitAuras.GetPlayerAuraBySpellID(1214374) end},
            {"X/0","Y/0","oneway"},
        }
        data.walls = {
        }
        """))
    errs = []
    rows = D.parse_greenborders(str(f), errs)
    assert errs == [] and [r.names for r in rows] == [["A/0", "B/0"], ["A/0", "B/1", "C/0"], ["Tazavesh/0", "K'aresh/0"],
                                                       ["X/0", "Y/0"]]
    assert rows[2].cond == "not C_UnitAuras.GetPlayerAuraBySpellID(1214374)" and rows[3].oneway and not rows[0].oneway


def test_wall_rows_karesh_aura_cond_compiles_to_a_gate(tmp_path):
    f = tmp_path / "data.lua"
    f.write_text(textwrap.dedent("""\
        data.walls = {
            ["Tirisfal Glades"] = {
                { 48.8,50.9, 50.8,50.7, 51.0,56.1, "loop" },
            },
            ["K'aresh"] = {
                { 00.00,12.00, 51.27,33.02, cond=function() return C_UnitAuras.GetPlayerAuraBySpellID(1214374) end }, -- x
            },
        }
        """))
    errs = []
    walls = D.parse_walls(str(f), errs)
    assert errs == [] and [(w.zone, len(w.points), w.loop) for w in walls] == [("Tirisfal Glades", 3, True),
                                                                                ("K'aresh", 2, False)]
    assert gate(walls[1].cond) == [(0, "aura", 1214374, None, None, 0)]
    assert gate("not " + walls[1].cond) == [(0, "aura", 1214374, None, None, 1)]
    assert gate("C_UnitAuras.GetPlayerAuraByWhatever(1)")[0][1] == "unparsed"     # listed, the gate stays closed


def test_zonemeta_inns_and_mapids_parse(tmp_path):
    f = tmp_path / "data.lua"
    f.write_text(textwrap.dedent("""\
        data.MapIDsByName = {
        ["Player House"] =	{[0]=8001,c=12, instance=2783  },
        ["Dalaran"] = {[1]=125, [2]=126, default=2},
        }
        data.ZoneMeta = {
            ["ALL_MICROS"] = {hostile=true},
            ["Dalaran/1"] = {flyable=false, ms={125,126}, runspeed=1.5, extra="x"},
            [647] = {hostile=false}, -- c
        } -- Gets numberized
        """))
    errs = []
    maps, lines = D.parse_mapids(str(f), errs)
    assert maps == {"Player House": {0: 8001}, "Dalaran": {1: 125, 2: 126, "default": 2}} and errs == []
    zm = D.parse_zonemeta(str(f), errs)
    assert [z.key for z in zm] == ["ALL_MICROS", "Dalaran/1", 647] and zm[0].fields == {"hostile": True}
    assert D.lua_json(zm[1].fields["ms"]) == [125, 126] and zm[1].fields["runspeed"] == 1.5
    g = tmp_path / "data_inns.lua"
    g.write_text(textwrap.dedent("""\
        data.basenodes.inns = {
            ["Zul\\'Drak"]={
                {name="The Argent Stand",faction="B",npc="Innkeeper Z",npcid=123,x=1.5,y=2.5},
                {name="No keeper",faction="A",x=3,y=4}, -- no innkeeper npc
            },
        }
        """))
    inns = D.parse_inns(str(g), errs)
    assert [(i.zone, i.fields["name"]) for i in inns] == [("Zul'Drak", "The Argent Stand"), ("Zul'Drak", "No keeper")]
    assert inns[0].fields["npcid"] == 123 and "npcid" not in inns[1].fields


class _FakeCg:
    @staticmethod
    def uimap_world(index, ui, x, y):
        return (1, x * 10.0, y * 10.0)


class _FakeResolver:
    """zone name -> uimap; world = (1, 10x, 10y); floors by uimap."""
    UI = {"Ashenvale": 100, "Darkshore": 101, "Dalaran": 125, "Orgrimmar": 86, "K'aresh": 2371, "Tazavesh": 2372,
          "Tirisfal Glades": 18, "Eversong": 90}
    FLOORS = {100: 0, 101: 0, 125: 1, 86: 0, 2371: 0, 2372: 0, 18: 0, 90: 0}
    cg = _FakeCg()
    index = {}
    librover = {nm: {0: ui} for nm, ui in UI.items()}
    map_lines = {nm: 10 + i for i, nm in enumerate(UI)}

    def zone_ui(self, zone, floor=None):
        return self.UI.get(zone)

    def resolve_ui(self, node, lua=False):
        ui = node.ui or self.UI.get(node.zone)
        if ui is None:
            return f"zone unresolved: {node.zone}/{node.floor if node.floor is not None else '-'}"
        return (1, node.x * 10.0, node.y * 10.0, ui)

    def resolve(self, node):
        got = self.resolve_ui(node)
        return got if isinstance(got, str) else got[:3]

    def floor_of(self, ui):
        return self.FLOORS.get(ui)


def test_compile_walk_rows_have_uimap_floor_and_no_db_ref(tmp_path):
    pairs, _ = _walk(tmp_path, textwrap.dedent("""\
        data.basenodes.borders = {
            "Ashenvale 20,15 <radius:5> -x- Darkshore 38,96 <radius:7> {title_atob:Go} {title_btoa:Back} {fac:H}",
            "Ashenvale 1,1 -x- Nowhere 2,2",
            "Ashenvale 3,3 -x- Darkshore 4,4 {cond:ZGV.IsLegionOn()}",
        }
        """))
    gates, used, unparsed = T.translate_all(pairs, tr())
    assert unparsed == []
    rows, drops, stats = T.compile_walk(pairs, gates, used, 0, _FakeResolver(), T.defaultdict(lambda: T.Counter()))
    assert len(rows) == 1 and stats["walk_emitted:border"] == 1 and stats["walk_dropped:border"] == 2
    r = rows[0]
    assert (r.kind, r.ref_type, r.ref_id, r.two_way, r.faction) == (12, 0, 0, True, 2)
    assert (r.src_ui, r.src_floor, r.dst_ui, r.dst_floor) == (100, 0, 101, 0)
    assert (r.src_radius, r.dst_radius, r.title, r.title_btoa) == (5.0, 7.0, "Go", "Back")
    reasons = sorted(d[0] for d in drops)
    assert reasons[0].startswith("gate is constant false") and reasons[1].startswith("zone unresolved: Nowhere")
    assert {d[6] for d in drops} == {"walk-gate", "walk-zone"}                 # counted with a gap_class


def _side(tmp_path, lua_data, extra_inn="", spawns=None, advanced=REGION_LUA):
    lib = tmp_path / "lib"
    lib.mkdir(exist_ok=True)
    (lib / "data.lua").write_text(lua_data)
    (lib / "data_advanced.lua").write_text(advanced)
    (lib / "data_dungeons.lua").write_text("")
    (lib / "data_inns.lua").write_text(textwrap.dedent("""\
        data.basenodes.inns = {
            ["Eversong"]={
                {name="Inn",faction="H",npc="Keeper",npcid=77,x=5,y=6},
                %s
            },
        }
        """) % extra_inn)
    facts = DB.Facts()
    for npc, pts in (spawns or {}).items():
        facts.taxi_spawns[npc] += pts
    errs = []
    greens = D.parse_greenborders(str(lib / "data.lua"), errs)
    walls = D.parse_walls(str(lib / "data.lua"), errs)
    gates = {}
    for it in [T.CondItem(f"data.lua:{g.line}", g.cond) for g in greens] + \
              [T.CondItem(f"data.lua:{w.line}", w.cond) for w in walls]:
        gates[it.src_line] = tr().translate(it.cond)[0] if it.cond else True
    res = T.compile_side_tables(lib, lib, _FakeResolver(), greens, walls, lambda line: gates[line], T.Radii(),
                                facts, False, errs)
    return res, errs


SIDE_DATA = textwrap.dedent("""\
    data.greenborders = {
        {"Ashenvale/0","Darkshore/0"},
        {"Ashenvale/0","Darkshore/0"},
        {"Dalaran/0","Eversong/0","oneway"},
        {"Tazavesh/0","K'aresh/0", cond=function() return not C_UnitAuras.GetPlayerAuraBySpellID(1214374) end},
    }
    data.walls = {
        ["K'aresh"] = {
            { 10,12, 51,33, cond=function() return C_UnitAuras.GetPlayerAuraBySpellID(1214374) end },
        },
    }
    data.ZoneMeta = {
        ["ALL_MICROS"] = {hostile=true},
        ["Ashenvale/0"] = {flyable=false, vashjir=true},
        [647] = {hostile=false},
    }
    """)


def test_side_tables_regions_greenborders_walls_meta_inns(tmp_path):
    (T_, drops, stats, zm_errors), errs = _side(tmp_path, SIDE_DATA, spawns={77: [(1, 50.0, 60.0)]})
    assert zm_errors == [] and errs == []
    reg = {r["name"]: r for r in T_["bot_travel_region"]}
    assert reg["a"]["center_uimap"] == 86 and reg["a"]["radius"] == 80.0 and reg["a"]["center_map"] == 1
    assert reg["b"]["nofly"] == 1 and reg["b"]["mapzone_uimap"] == 125 and json.loads(reg["b"]["greenborders"]) == [125]
    assert json.loads(reg["b"]["extra"])["weird"] == 7 and json.loads(reg["b"]["polygon"]) == [[1, 2], [3, 4]]
    gb = T_["bot_travel_greenborder"]
    assert stats["side_dup:greenborder"] == 1 and len(gb) == 3                 # the repeated pair is merged
    assert [(g["uimap_a"], g["uimap_b"], g["two_way"]) for g in gb[:2]] == [(100, 101, 1), (125, 90, 0)]  # one-way row
    assert [(c["kind"], c["arg1"], c["negate"]) for c in gb[2]["gate"]] == [("aura", 1214374, 1)]
    wall = T_["bot_travel_wall"][0]
    assert wall["uimap"] == 2371 and [(c["kind"], c["arg1"], c["negate"]) for c in wall["gate"]] == [("aura", 1214374, 0)] and wall["is_loop"] == 0
    assert json.loads(wall["points"])[0] == [10, 12, 100.0, 120.0]               # zone % and world x,y
    zm = {(z["scope"], z["uimap"]): z for z in T_["bot_travel_zone_meta"]}
    assert zm[("all_micros", 0)]["hostile"] == 1 and zm[("zone", 100)]["flyable"] == 0
    assert json.loads(zm[("zone", 100)]["raw"]) == {"vashjir": True} and zm[("zone", 647)]["hostile"] == 0
    inn = T_["bot_travel_inn"][0]
    assert (inn["uimap"], inn["npcid"], inn["faction"], inn["spawn_found"]) == (90, 77, 2, 1)
    assert len(T_["bot_travel_floor"]) == len(_FakeResolver.UI)


def test_inn_without_a_spawn_is_emitted_with_spawn_found_0(tmp_path):
    (T_, _d, _s, _e), _ = _side(tmp_path, SIDE_DATA, extra_inn='{name="Far",faction="A",npc="K",npcid=88,x=7,y=8},',
                                spawns={88: [(1, 9999.0, 9999.0)]})
    assert [(i["name"], i["spawn_found"]) for i in T_["bot_travel_inn"]] == [("Inn", 0), ("Far", 0)]


def test_zonemeta_bad_name_is_reported_for_exit_1(tmp_path):
    bad = SIDE_DATA.replace('["Ashenvale/0"]', '["No Such Place/3"]')
    (_T, _drops, _stats, zm_errors), _ = _side(tmp_path, bad)
    assert len(zm_errors) == 1 and "No Such Place/3" in zm_errors[0] and "data.lua:" in zm_errors[0]


def test_content_key_for_walk_and_side_rows_distinguish_kinds():
    k12 = M.content_key("walk12 A -x- B", 0, 0)
    k13 = M.content_key("walk13 A -x- B", 0, 0)
    assert k12 != k13 and len(k12) == 16


def test_check_routes_reports_unresolved_endpoints(tmp_path):
    rows = [T.Row(kind=12, src=(870, 100.0, 100.0), dst=(870, 300.0, 100.0))]
    side = {"bot_travel_inn": [{"map": 870, "x": 500.0, "y": 100.0}]}
    route = {"case_id": "c1", "hops": [
        {"kind": "walk", "src": {"map": 870, "x": 0, "y": 0}, "dst": {"map": 870, "x": 110.0, "y": 100.0}},   # near row src
        {"kind": "portal", "src": {"map": 870, "x": 9, "y": 9}, "dst": {"map": 870, "x": 9, "y": 9}},          # not walk/fly
        {"kind": "fly", "src": {"map": 870, "x": 495.0, "y": 100.0}, "dst": {"map": 870, "x": 900.0, "y": 100.0}},
        {"kind": "walk", "src": {"map": 870, "x": 1, "y": 1}, "dst": {"map": 870, "x": 777.0, "y": 100.0}}]}   # last dst = end
    (tmp_path / "c1.json").write_text(json.dumps(route))
    ok, known, total, lines = T.check_routes(str(tmp_path), rows, side)
    assert (ok, known, total) == (2, 0, 4)          # hop0 dst, hop2 src (inn) ok; hop2 dst + hop3 src unresolved
    assert lines == ["UNRESOLVED c1 hop2 dst 870 900.0 100.0 nearest=400yd", "UNRESOLVED c1 hop3 src 870 1.0 1.0 nearest=140yd"]
    # a miss at a classified drop's source is a known gap; an unclassified drop there changes nothing (item 703)
    drops = [("no gameobject/creature/areatrigger near source", "portal", "Z", "data_transit.lua:9", "",
              (870, 905.0, 100.0), "mechagon"),
             ("no gameobject/creature/areatrigger near source", "portal", "Z", "data_transit.lua:8", "",
              (870, 1.0, 1.0), "unclassified")]
    ok, known, total, lines = T.check_routes(str(tmp_path), rows, side, drops)
    assert (ok, known, total) == (2, 1, 4)
    assert lines == ["KNOWN-GAP c1 hop2 dst 870 900.0 100.0 mechagon data_transit.lua:9",
                     "UNRESOLVED c1 hop3 src 870 1.0 1.0 nearest=140yd"]


def test_taxi_rows_carry_src_z_from_db2_and_null_for_operator_nodes(tmp_path):
    f = tmp_path / "data.lua"
    f.write_text(TAXI_LUA)
    points, flights = D.parse_taxipoints(str(f)), D.parse_flightcost(str(f))

    class Res:
        def resolve(self, node):
            return (1, node.x * 10.0, node.y * 10.0)

    facts = DB.Facts()
    facts.taxi_spawns[33454].append((1, 347.5, 485.3))
    facts.taxi_spawns[4267].append((1, 344.1, 479.9))
    nodes = {28: (1, 344.0, 480.0, 12.5, "Astranaar, Ashenvale"), 26: (1, 0.0, 0.0, 7.25, "Lor'danel"),
             167: (1, 900.0, 900.0, 3.0, "Forest Song")}
    rows, _d, _s = T.compile_taxi(points, flights, nodes, Res(), facts, T.Radii(), False, T.CondCompiler(cg))
    by = {(r.taxi_src, r.taxi_dst): r for r in rows}
    assert (by[(28, 26)].src_z, by[(28, 26)].dst_z) == (12.5, 7.25)
    assert (by[(-11, -12)].src_z, by[(-11, -12)].dst_z) == (None, None)


def test_cli_bad_zonemeta_name_exits_1_listing_it(tmp_path):
    """End to end on the real client data: a ZoneMeta `Name/floor` key LibRover cannot place exits 1 naming it."""
    root = T.runtime_root()
    lib = root / "client" / "_retail_" / T.LIBROVER_SUB
    if not (lib / "data.lua").exists():
        pytest.skip("client data not on this host")
    import shutil
    d = tmp_path / "lib"
    d.mkdir()
    for f in lib.glob("*.lua"):
        shutil.copy(f, d / f.name)
    text = (d / "data.lua").read_text(encoding="utf-8", errors="replace")
    assert '["ALL_MICROS"] = {hostile=true},' in text
    (d / "data.lua").write_text(text.replace('["ALL_MICROS"] = {hostile=true},',
                                             '["ALL_MICROS"] = {hostile=true},\n\t["No Such Place/9"] = {dark=1},', 1),
                                encoding="utf-8")
    cmd = [sys.executable, "-c", "import sys; sys.path.insert(0, %r); import compile_travel as T; T.main()" % TOOL,
           "--no-db", "--no-pin", "--librover-dir", str(d), "--out", str(tmp_path / "out")]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    assert proc.returncode == 1 and "No Such Place/9" in proc.stderr and "ZoneMeta" in proc.stderr


MAPCOORDS_LUA = """
local force_maptype={
\t[2368]=Enum_Micro,
\t[125]=Enum_Zone,[126]=Enum_Micro, -- Dalaran is a micro, not a dungeon
}

local force_parent={
\t[2526] = 2405, -- voidlands abundance/0 is on voidstorm
\t[2395] = 13,
\t--[2509] = 13, -- and vault
}

local phasedmappairs = {
\t--[390]  = {othermap=1530,cond=function() return ZGV.InPhase("oldvale") end},
}
"""


def test_item746_mapcoords_corrections_parse(tmp_path):
    p = tmp_path / "MapCoords.lua"
    p.write_text(MAPCOORDS_LUA)
    errors = []
    types, parents = D.parse_mapcoords(str(p), errors)
    assert errors == []
    assert {k: v[0] for k, v in types.items()} == {2368: 5, 125: 3, 126: 5}
    assert {k: v[0] for k, v in parents.items()} == {2526: 2405, 2395: 13}     # the commented 2509 is not a row
    p.write_text(MAPCOORDS_LUA.replace("\t--[390]", "\t[390]"))
    D.parse_mapcoords(str(p), errors)
    assert len(errors) == 1 and "phasedmappairs" in errors[0]


def test_item746_continent_walk():
    # UiMap.db2 shape: {uimap: (Type, ParentUiMapID)}; 947 Azeroth (World), 13 EK, 2537 Quel'Thalas (a Continent
    # under 13), 2395 Eversong (Zone under 2537), 2405 Voidstorm (Zone under 2537), 2526 a Micro under 2405.
    uimaps = {947: (1, 946), 13: (2, 947), 2537: (2, 13), 2395: (3, 2537), 2405: (3, 2537), 2526: (5, 2405),
              37: (3, 13), 300: (3, 0)}
    got = D.uimap_continents(uimaps, {500: (13, 9)}, {}, {2395: (13, 120)})
    assert got[2395][0] == 13 and got[2395][3] == ["parent"]     # force_parent moves Eversong onto EK
    assert got[2405][0] == 2537 and got[2526][0] == 2537        # Voidstorm stays on Quel'Thalas
    assert got[37][0] == 13 and got[13][0] == 13
    assert got[300][0] == 300                                    # no continent above: the map itself
    assert got[500][0] == 500 and got[500][1] == 4 and got[500][2] == 13   # InstanceMapsRev: a dungeon, parent c


# --- item 748: the gossip option a kind-4 edge selects -----------------------------------------------------

def gossip_facts(options, actions=(), script=False, menus=(7000,), entry=9001):
    f = DB.Facts()
    f.creatures.add(0, 100.0, 100.0, (entry, frozenset({"gossip"}), ()))
    f.npc_names[entry] = "Bob Narasi Aerylia, Mage"          # answers to every test title
    f.gossip_menus[entry] = list(menus)
    for menu, opts in options.items():
        f.gossip_options[menu] = list(opts)
    for key in actions:
        f.gossip_actions[(entry,) + key[:2]].add(key[2])
    if script:
        f.script_names[entry] = "npc_x"
    return f


def gossip_edge(f, title):
    return T.Matcher(f, T.Radii(), FakeCG).portal("portal", title, (0, 100.0, 100.0), (1, 0.0, 0.0))


def test_gossip_quoted_phrase_match_picks_the_option_and_checks_the_effect():
    f = gossip_facts({7000: [(0, "Browse your goods.", 0), (1, "Take me to Dalaran.", 0)]}, [(7000, 1, 62)])
    got = gossip_edge(f, 'Talk to Narasi and choose "Take me to Dalaran"')
    assert (got.kind, got.ref_id, got.gossip) == (4, 9001, (7000, 1))
    # the quote may contain the option text or be contained by it; single quotes work too
    got = gossip_edge(f, "Talk to Narasi, tell her 'Please take me to Dalaran. Now'")
    assert got.gossip == (7000, 1)


def test_gossip_color_codes_and_quest_prefix_are_stripped():
    f = gossip_facts({7000: [(0, "|cFF0008E8(Quest)|r |cFFFFFFFFSend me to the Isle|r", 0), (1, "Other", 0)]},
                     [(7000, 0, 85)])
    assert gossip_edge(f, 'Talk to Bob: "send me to the isle!"').gossip == (7000, 0)
    assert T.gossip_norm("|cFF0008E8(Quest)|r The  Foo-Bar") == "foo bar"


def test_gossip_single_option_without_a_quote():
    f = gossip_facts({7000: [(3, "Let's go.", 0)]}, [(7000, 3, 11)])
    assert gossip_edge(f, "Talk to the Mage to teleport").gossip == (7000, 3)
    # with a quote the single option must still match it
    assert gossip_edge(f, 'Talk to the Mage and tell him "Fly to the moon"') == "no matching gossip option"


def test_gossip_without_quote_best_word_overlap_and_ambiguity():
    f = gossip_facts({7000: [(0, "Teleport to Stormwind", 0), (1, "Teleport to Ironforge", 0), (2, "Bank", 0)]},
                     [(7000, 0, 62), (7000, 1, 62)])
    assert gossip_edge(f, "Talk to Mage to Stormwind").gossip == (7000, 0)
    assert gossip_edge(f, "Talk to Mage to Teleport") == "ambiguous gossip option"
    # two options with the same text and the same effect: ambiguous; with one effect only, that one
    g = gossip_facts({7000: [(0, "Go", 0), (1, "Go", 0)]}, [(7000, 0, 62), (7000, 1, 62)])
    assert gossip_edge(g, 'Talk to Bob and say "Go"') == "ambiguous gossip option"
    g = gossip_facts({7000: [(0, "Go", 0), (1, "Go", 0)]}, [(7000, 1, 62)])
    assert gossip_edge(g, 'Talk to Bob and say "Go"').gossip == (7000, 1)


def test_gossip_option_without_a_teleport_or_cast_action_is_rejected():
    opts = {7000: [(0, "Take me there", 0)]}
    for action in (None, 33):                                   # no event-62 row / an action that is not a cast
        f = gossip_facts(opts, [] if action is None else [(7000, 0, action)])
        assert gossip_edge(f, 'Talk to Bob "Take me there"') == "gossip option has no teleport/cast action"
    # a C++ script cannot be verified: accepted
    assert gossip_edge(gossip_facts(opts, script=True), 'Talk to Bob "Take me there"').gossip == (7000, 0)
    # the rejected candidate falls through to the next kind (a spellclick creature at the same spot)
    f = gossip_facts(opts)
    f.creatures.add(0, 100.0, 101.0, (9002, frozenset({"spellclick"}), (5555,)))
    f.spell_targets[5555] = [(1, 0.0, 0.0)]
    f.npc_names[9002] = "Bob's Gryphon Bob"
    got = gossip_edge(f, 'Talk to Bob "Take me there"')
    assert (got.kind, got.ref_id, got.gossip) == (2, 9002, None)


def test_gossip_option_only_in_a_sub_menu_is_rejected():
    f = gossip_facts({7000: [(0, "Travel", 7001)], 7001: [(0, "Take me to Dalaran", 0)]}, [(7001, 0, 62)])
    assert gossip_edge(f, 'Talk to Bob and choose "Take me to Dalaran"') == "gossip option in sub-menu"
    # two levels down too; a root-level hit that carries an ActionMenuID is still a root option
    f = gossip_facts({7000: [(0, "Travel", 7001)], 7001: [(0, "More", 7002)], 7002: [(0, "Dalaran", 0)]})
    assert gossip_edge(f, 'Talk to Bob "Dalaran"') == "gossip option in sub-menu"
    f = gossip_facts({7000: [(0, "Take me to Dalaran", 7001)]}, [(7000, 0, 62)])
    assert gossip_edge(f, 'Talk to Bob "Take me to Dalaran"').gossip == (7000, 0)
    # no menu row at all
    f = gossip_facts({}, menus=())
    assert gossip_edge(f, 'Talk to Bob "Hi"') == "creature has no gossip menu"


def test_gossip_tables_reach_facts():
    tables = {"creature_template": [(9001, 1)], "npc_spellclick_spells": [], "gameobject_template": [], "gameobject": [],
              "creature": [(9001, 0, 1.0, 1.0)], "areatrigger_teleport": [], "world_safe_locs": [],
              "spell_target_position": [], "game_event": [], "transports": [],
              "creature_template_gossip": [(9001, 7000)],
              "gossip_menu_option": [(7000, 2, "Go", 0), (7000, 3, None, 0)],
              "smart_gossip_select": [(9001, 7000, 2, 62)], "creature_script": [(9001, "npc_y")]}

    class Db2:
        def area_triggers(self): return []
        def crossable_maps(self): return set()
        def item_spells(self): return {}
    f = DB.build_facts(tables, Db2())
    assert f.gossip_menus[9001] == [7000] and f.gossip_options[7000][0] == (2, "Go", 0)
    assert f.gossip_actions[(9001, 7000, 2)] == {62} and f.script_names == {9001: "npc_y"}


def test_gossip_rejection_falls_through_only_to_verified_objects():
    # item 748: a choice title whose gossip is rejected is no route unless a teleporting object serves it
    opts = {7000: [(0, "Browse", 0)]}
    f = gossip_facts(opts)
    f.gameobjects.add(0, 100.0, 102.0, (244516, None))
    assert gossip_edge(f, "Talk to Aerylia and Choose Dalaran") == "gossip option has no teleport/cast action"
    f.gameobjects.add(0, 100.0, 104.0, (555, 777))
    f.spell_targets[777] = [(1, 0.0, 0.0)]
    f.go_names[555] = "Portal of Aerylia"
    assert gossip_edge(f, "Talk to Aerylia and Choose Dalaran").ref_id == 555


def test_trigger_spell_carries_the_teleport_target():
    class Db2:
        def area_triggers(self):
            return ()

        def crossable_maps(self):
            return set()

        def spell_triggers(self):
            return {17334: [121857], 1: [2], 2: [1]}

        def item_spells(self):
            return {}

    tables = {k: [] for k in ("creature_template", "npc_spellclick_spells", "creature", "gameobject_template",
                              "gameobject", "world_safe_locs", "areatrigger_teleport", "game_event", "transports")}
    tables["spell_target_position"] = [(121857, 0, -9041.0, 917.0)]
    f = DB.build_facts(tables, Db2())
    assert f.spell_targets[17334] == [(0, -9041.0, 917.0)] and 1 not in f.spell_targets


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"] + sys.argv[1:]))
