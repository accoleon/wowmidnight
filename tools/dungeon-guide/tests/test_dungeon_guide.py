#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1231 offline tests of tools/dungeon-guide/compile_dungeon_guide.py: the Den of Nalorakk file compiles to the
expected rows; every grammar and compile-check refusal names its line; the output is idempotent.

Run: `uv run --script tools/dungeon-guide/tests/test_dungeon_guide.py`. Synthetic data, a fake `--db` command and a
fake nav-links runner: no DB, no mmaps, no client, no model call.
"""

import importlib.util
import json
import os
import re
import sqlite3
import sys
import types

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
spec = importlib.util.spec_from_file_location("compile_dungeon_guide",
                                              os.path.join(HERE, "..", "compile_dungeon_guide.py"))
cdg = importlib.util.module_from_spec(spec)
sys.modules["compile_dungeon_guide"] = cdg
spec.loader.exec_module(cdg)

DEN = os.path.join(REPO, "dungeon_guides", "den-of-nalorakk.guide")

SMALL = """\
dungeon Test Den
map 900
floor 1 101
floor 2 102
tip - Intro.
use gameobject 50 gossip 7 0 from 1 2 3 to 4 5 6 radius 6 | the pyre
gate 10 77 3
with creature 20 | a bush
kill 10 100.5 200.5 101 | Boss One
tip EVERYONE Stay out of the fire.
walk 10 20 30 102 | a
walk 11 21 31 102 | b
kill 11 300 400 102 | Boss Two
tip TANK Hold it.
"""


def parse(text, path="x.guide"):
    problems = cdg.Problems()
    guide = cdg.parse_text(text, path, problems)
    return guide, problems.items


def refusal(text):
    guide, problems = parse(text)
    assert guide is None
    return problems


def offline_sql(directory):
    args = types.SimpleNamespace(offline=True)
    problems = cdg.Problems()
    compiled = cdg.compile_guides_dir(str(directory), args, problems)
    assert not problems, problems.items
    return cdg.render(compiled, True)


# -- the Den file, offline ------------------------------------------------------------------------------------


def test_den_file_parses_to_the_1244_round():
    guide, problems = parse(open(DEN, encoding="utf-8").read(), DEN)
    assert not problems
    assert guide.name == "Den of Nalorakk" and guide.map_id == 2825
    assert guide.floors == {1: 2514, 2: 2513}
    assert [k.entry for k in guide.kills] == [241812, 244100, 246404]
    assert [len(k.walks) for k in guide.kills] == [0, 9, 9]
    assert [(u.entry, u.menu, u.option) for u in guide.uses] == [(616377, 40087, 0), (616428, 40088, 0)]
    gate = guide.gates[0]
    assert (gate.boss, gate.ws_id, gate.ws_value) == (241812, 921911, 1)
    assert [u.entry for u in gate.uses] == [244941, 245750, 245638, 245698, 245716, 245821]
    assert guide.kills[1].walks[0].z == 109.27 and guide.kills[2].walks[-1].z == -23.33
    assert {role for k in guide.kills for _l, role, _t in k.tips} == {"EVERYONE", "TANK", "HEALER", "DAMAGE"}
    assert guide.intro[0][1] is None


def test_den_sql_rows():
    sql = offline_sql(os.path.join(REPO, "dungeon_guides"))
    lines = [l for l in sql.splitlines() if "2825" in l]     # the Den's rows; the directory holds other maps
    assert any(l.startswith("-- Den of Nalorakk (instance map 2825): dungeon_guides/den-of-nalorakk.guide sha256 ")
               for l in lines)
    assert [l for l in lines if l.startswith("DELETE")] == [
        "DELETE FROM bot_guide_step_path WHERE step_id >= 1002825000 AND step_id < 1002826000;",
        "DELETE FROM bot_guide_step WHERE id >= 1002825000 AND id < 1002826000;",
        "DELETE FROM bot_dungeon_guide WHERE instance_map = 2825;",
        "DELETE FROM bot_instance_route WHERE instance_map = 2825;",
        "DELETE FROM bot_nav_link WHERE map_id = 2825 AND kind = 'use';",
        "DELETE FROM bot_dungeon_gate WHERE map_id = 2825;",
        "DELETE FROM bot_dungeon_boon WHERE map_id = 2825;",
        "DELETE FROM bot_dungeon_kill_first WHERE map_id = 2825;",
        "DELETE FROM bot_dungeon_focus WHERE map_id = 2825;",
        "DELETE FROM bot_dungeon_reflect WHERE map_id = 2825;",
        "DELETE FROM bot_dungeon_lust WHERE map_id = 2825;",
        "DELETE FROM bot_dungeon_carry_kill WHERE map_id = 2825;",
        "DELETE FROM bot_dungeon_chain_stand WHERE map_id = 2825;"]
    steps = [l for l in lines if l.startswith("INSERT INTO bot_guide_step (")]
    assert len(steps) == 22
    ids = [int(re.search(r"VALUES \((\d+),'native'", l).group(1)) for l in steps]
    assert ids == list(range(1002825000, 1002825022))
    kills = [l for l in steps if ",'kill'," in l]
    assert len(kills) == 3
    assert ("VALUES (1002825001,'native','Den of Nalorakk','Both',NULL,NULL,1,'kill',NULL,NULL,NULL,NULL,241812,"
            "'The Hoardmonger',NULL,NULL,NULL,NULL,0,0,0,2825,1,4258.0,-5250.0,NULL,NULL,NULL,NULL,"
            "'kill The Hoardmonger',2825,'zone',2514,NULL);") in kills[0]
    assert ",241812," in kills[0] and ",244100," in kills[1] and ",246404," in kills[2]
    assert "2825,2,4998.93,-4852.36" in kills[2] and "'zone',2513,NULL);" in kills[2]
    assert kills[1].startswith("INSERT INTO bot_guide_step (") and "VALUES (1002825009," in kills[1]
    top = steps[0]
    assert "VALUES (1002825000,'native','Den of Nalorakk','Both',NULL,NULL,0,'tip'" in top
    assert ",2825,NULL,NULL,NULL,NULL,NULL," in top        # no floor, no point, no role on the intro tip
    paths = [l for l in lines if l.startswith("INSERT INTO bot_guide_step_path")]
    assert len(paths) == 18
    assert paths[0].endswith("VALUES (1002825009,0,2825,4242.4,-5250.7,2514);")
    assert paths[-1].endswith("VALUES (1002825016,8,2825,5016.0,-4846.0,2513);")
    guide_row = [l for l in lines if l.startswith("INSERT INTO bot_dungeon_guide")]
    assert guide_row == ["INSERT INTO bot_dungeon_guide (instance_map,source,guide,map_name,ui_maps,floors,faction,"
                         "level_min,level_max,boss_count) VALUES (2825,'native','Den of Nalorakk','Den of Nalorakk',"
                         "'2513,2514',2,'Both',NULL,NULL,3);"]
    links = [l for l in lines if l.startswith("INSERT INTO bot_nav_link")]
    assert len(links) == 2 and all("'use','gameobject'" in l and l.endswith("'native:den-of-nalorakk');") for l in links)
    assert "(2825,4480.7,-4912,13.4,4349.8,-4951.1,104.9,6,0,'use','gameobject',616377,40087,0," in links[0]
    gates = [l for l in lines if l.startswith("INSERT INTO bot_dungeon_gate")]
    assert len(gates) == 6 and all("(2825,241812,'creature'," in l and ",921911,1," in l for l in gates)
    assert ",245821,NULL,NULL,921911,1," in gates[-1]
    assert not any(l.startswith("INSERT INTO bot_instance_route") for l in lines)      # offline: none


def test_output_is_idempotent_and_no_zygor_text():
    d = os.path.join(REPO, "dungeon_guides")
    assert offline_sql(d) == offline_sql(d)
    text = open(DEN, encoding="utf-8").read()
    for licensed in ("Spoiled Supplies creating", "Avoid standing in front of the boss", "reach level 88 on any"):
        assert licensed not in text


# -- grammar refusals, each naming its line -------------------------------------------------------------------


def test_small_guide_parses():
    guide, problems = parse(SMALL)
    assert not problems and len(guide.kills) == 2 and len(guide.kills[1].walks) == 2


@pytest.mark.parametrize("old, new, line, fragment", [
    ("walk 10 20 30 102 | a", "walk 10 20 30 999 | a", 11, "UiMap 999 is not one of the declared floors"),
    ("kill 11 300 400 102 | Boss Two", "kill 11 300 400 555 | Boss Two", 13, "UiMap 555"),
    ("walk 11 21 31 102 | b", "walk 11 21 x 102 | b", 12, "z must be a number"),
    ("gate 10 77 3", "gate 99 77 3", 7, "gate boss 99 is not the entry of a `kill` line"),
    ("tip TANK Hold it.", "tip HEAL Hold it.", 14, "tip role must be one of"),
    ("use gameobject 50 gossip 7 0", "use thing 50 gossip 7 0", 6, "use type must be gameobject or creature"),
    ("kill 10 100.5", "slay 10 100.5", 9, "unknown line 'slay'"),
    ("floor 2 102", "floor 1 102", 4, "floor 1 is already declared on line 3"),
])
def test_grammar_refusals(old, new, line, fragment):
    problems = refusal(SMALL.replace(old, new))
    assert any(p[1] == line and fragment in p[2] for p in problems), problems


def test_den_boon_rows():
    guide, problems = parse(open(DEN, encoding="utf-8").read())
    assert not problems
    assert [(b.boss, b.type, b.entry, b.aura, b.refresh_s, b.form) for b in guide.boons] == [
        (241812, "creature", 257419, 1271545, 0, 5487), (244100, "creature", 257419, 1271545, 600, 5487)]
    sql = offline_sql(os.path.join(REPO, "dungeon_guides"))
    assert "CREATE TABLE IF NOT EXISTS `bot_dungeon_boon`" in sql
    assert ("INSERT INTO bot_dungeon_boon (map_id,boss_entry,use_type,use_entry,aura,refresh_s,form_spell,comment) VALUES "
            "(2825,244100,'creature',257419,1271545,600,5487,") in sql


def test_den_kill_first_rows():
    guide, problems = parse(open(DEN, encoding="utf-8").read())
    assert not problems
    assert [e for _l, e, _c in guide.kill_first] == [245567, 272074, 248666, 246591, 244759]
    sql = offline_sql(os.path.join(REPO, "dungeon_guides"))
    assert "CREATE TABLE IF NOT EXISTS `bot_dungeon_kill_first`" in sql
    rows = [l for l in sql.splitlines() if l.startswith("INSERT INTO bot_dungeon_kill_first")]
    assert len(rows) == 5
    assert rows[0].startswith("INSERT INTO bot_dungeon_kill_first (map_id,idx,entry,comment) VALUES (2825,0,245567,'Starvation Effigy")
    assert rows[4].startswith("INSERT INTO bot_dungeon_kill_first (map_id,idx,entry,comment) VALUES (2825,4,244759,")


def test_reflect_lines_compile_into_rows():
    guide, problems = parse(SMALL.replace("gate 10 77 3\n", "reflect 7 8 | a\nreflect kicked 9 | b\ngate 10 77 3\n", 1))
    assert not problems
    assert [(spell, kicked) for _l, spell, kicked, _c in guide.reflects] == [(7, False), (8, False), (9, True)]
    for bad in ("reflect | a\n", "reflect kicked | a\n", "reflect 7 | a\nreflect 7 | b\n"):
        assert parse(SMALL.replace("gate 10 77 3\n", bad + "gate 10 77 3\n", 1))[1]


def test_kill_first_several_entries_on_one_line_keep_their_order():
    guide, problems = parse(SMALL.replace("gate 10 77 3\n", "kill_first 7 8 | a\nkill_first 9 | b\ngate 10 77 3\n", 1))
    assert not problems
    assert [(e, c) for _l, e, c in guide.kill_first] == [(7, "a"), (8, "a"), (9, "b")]


@pytest.mark.parametrize("new, fragment", [
    ("kill_first | x", "expected `kill_first ENTRY"),
    ("kill_first 7 x | y", "creature entry"),
    ("kill_first 7 | a\nkill_first 7 | b", "kill_first entry 7 is already given on line"),
])
def test_kill_first_refusals(new, fragment):
    problems = refusal(SMALL.replace("gate 10 77 3\n", new + "\ngate 10 77 3\n", 1))
    assert any(fragment in p[2] for p in problems), problems


def test_den_focus_rows():
    guide, problems = parse(open(DEN, encoding="utf-8").read(), DEN)
    assert not problems
    assert [e for _l, e, _c in guide.focus] == [241869, 245146]
    sql = offline_sql(os.path.join(REPO, "dungeon_guides"))
    assert "CREATE TABLE IF NOT EXISTS `bot_dungeon_focus`" in sql
    rows = [l for l in sql.splitlines() if l.startswith("INSERT INTO bot_dungeon_focus")]
    assert [l.split(" VALUES ")[1].split(",'")[0] for l in rows] == ["(2825,0,241869", "(2825,1,245146"]


def test_focus_several_entries_on_one_line_keep_their_order():
    guide, problems = parse(SMALL.replace("gate 10 77 3\n", "focus 7 8 | a\nfocus 9 | b\ngate 10 77 3\n", 1))
    assert not problems
    assert [(e, c) for _l, e, c in guide.focus] == [(7, "a"), (8, "a"), (9, "b")]


@pytest.mark.parametrize("new, fragment", [
    ("focus | x", "expected `focus ENTRY"),
    ("focus 7 x | y", "creature entry"),
    ("focus 7 | a\nfocus 7 | b", "focus entry 7 is already given on line"),
])
def test_focus_refusals(new, fragment):
    problems = refusal(SMALL.replace("gate 10 77 3\n", new + "\ngate 10 77 3\n", 1))
    assert any(fragment in p[2] for p in problems), problems


def test_den_lust_rows():
    guide, problems = parse(open(DEN, encoding="utf-8").read(), DEN)
    assert not problems
    assert [(r, n) for _l, n, _c, r in guide.lusts if r < 3] == [(0, 7), (1, 4), (2, 6), (0, 20), (1, 21), (2, 23), (2, 35)]
    sql = offline_sql(os.path.join(REPO, "dungeon_guides"))
    assert "CREATE TABLE IF NOT EXISTS `bot_dungeon_lust`" in sql
    rows = [l for l in sql.splitlines() if l.startswith("INSERT INTO bot_dungeon_lust")]
    assert [l.split(" VALUES ")[1].split(",'")[0] for l in rows if int(l.split("(2825,8,")[1].split(",")[0]) < 3] == [
        "(2825,8,0,7", "(2825,8,1,4", "(2825,8,2,6", "(2825,8,0,20", "(2825,8,1,21", "(2825,8,2,23", "(2825,8,2,35"]


LUSTS = SMALL.replace("kill 10 ", "route keystone 1 spawn 5001 | a\nroute mythic 2 spawn 5002 | b\nkill 10 ", 1)


def test_lust_line_names_a_keystone_route_pull():
    guide, problems = parse(LUSTS + "lust route 1 | the first\n")
    assert not problems
    assert [(n, c, r) for _l, n, c, r in guide.lusts] == [(1, "the first", 0)]


@pytest.mark.parametrize("new, fragment", [
    ("lust 1 | x", "expected `lust route [NAME/]PULL"),
    ("lust route x | x", "route pull number"),
    ("lust route 1 | a\nlust route 1 | b", "lust route 1 is already given on line"),
    ("lust route 2 | x", "lust route 2 is not a `route keystone 2` line"),
    ("lust route 9 | x", "lust route 9 is not a `route keystone 9` line"),
])
def test_lust_refusals(new, fragment):
    problems = refusal(LUSTS + new + "\n")
    assert any(fragment in p[2] for p in problems), problems


@pytest.mark.parametrize("new, fragment", [
    ("boon 99 creature 5 aura 6 | x", "boon boss 99 is not the entry of a `kill` line"),
    ("boon 10 thing 5 aura 6 | x", "expected `boon BOSS_ENTRY"),
    ("boon 10 creature 5 aura 6 form 1 form 2 | x", "`form` given twice"),
])
def test_boon_refusals(new, fragment):
    problems = refusal(SMALL.replace("gate 10 77 3\n", new + "\ngate 10 77 3\n", 1))
    assert any(fragment in p[2] for p in problems), problems


def test_walk_before_a_use_and_trailing_walk_and_misplaced_tip():
    text = SMALL.replace("use gameobject 50", "walk 1 1 1 101\nuse gameobject 50", 1)
    assert any("comes before this use" in p[2] and p[1] == 7 for p in refusal(text))
    assert any("no kill after it" in p[2] for p in refusal(SMALL + "walk 1 2 3 101\n"))
    text = SMALL.replace("walk 10 20 30 102 | a\n", "walk 10 20 30 102 | a\ntip TANK late\n", 1)
    assert any("follows its kill line directly" in p[2] and p[1] == 12 for p in refusal(text))
    assert any("`with` belongs to the `gate`" in p[2] for p in refusal(SMALL.replace("gate 10 77 3\n", "")))


def test_missing_header_lines():
    problems = refusal("kill 10 1 2 101\n")
    messages = " / ".join(p[2] for p in problems)
    for want in ("no `dungeon NAME`", "no `map ID`", "no `floor N UIMAP`"):
        assert want in messages


# -- the Scarlet Halls file, offline ------------------------------------------------------------------------------


def test_scarlet_halls_file():
    path = os.path.join(REPO, "dungeon_guides", "scarlet-halls.guide")
    guide, problems = parse(open(path, encoding="utf-8").read(), path)
    assert not problems
    assert guide.name == "Scarlet Halls" and guide.map_id == 1001 and guide.floors == {1: 431, 2: 432}
    # Commander Lindon, Houndmaster Braun, Armsmaster Harlan, Flameweaver Koegler
    assert [k.entry for k in guide.kills] == [59191, 59303, 58632, 59150]
    # no walk before Lindon: the tunnel past gate 212160 is Braun's walk (the gate opens on Lindon's death)
    assert [len(k.walks) for k in guide.kills] == [0, 1, 4, 4]
    # Zygor's Pandaria "procede to the Athenaeum" point (1281.7 474.2) is off the navmesh and is not walked
    points = [(w.x, w.y) for k in guide.kills for w in k.walks] + [(k.x, k.y) for k in guide.kills]
    assert all(abs(x - 1281.67) > 1 for x, _y in points)


def test_two_files_claiming_one_map(tmp_path):
    (tmp_path / "a.guide").write_text(SMALL)
    (tmp_path / "b.guide").write_text(SMALL)
    problems = cdg.Problems()
    cdg.load_guides(str(tmp_path), problems)
    assert len(problems) == 1 and "already claimed by" in problems.items[0][2]


# -- the compile checks, against a fake world DB and a fake nav-links ---------------------------------------


FAKE_DB = '''\
import json, os, re, sys
cfg = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "world.json")))
sql = sys.argv[-1]
def ids(s):
    return [int(x) for x in re.search(r"IN \\(([\\d,]+)\\)", s).group(1).split(",")]
if "FROM creature_template" in sql:
    for e in ids(sql):
        if str(e) in cfg["names"]:
            print(f"{e}\\t{cfg['names'][str(e)]}")
elif "guid IN" in sql:
    for g in ids(sql):
        if str(g) in cfg.get("pulls", {}):
            print(f"{g}\\t{cfg['pulls'][str(g)]}")
elif "FROM creature WHERE" in sql:
    for e in ids(sql):
        for x, y, z in cfg["spawns"].get(str(e), []):
            print(f"{e}\\t{x}\\t{y}\\t{z}")
elif "FROM gameobject_template" in sql:
    for e in ids(sql):
        if e in cfg["objects"]:
            print(e)
elif "FROM gossip_menu_option" in sql:
    for m, o in cfg["gossip"]:
        print(f"{m}\\t{o}")
elif "world_safe_locs" in sql:
    print("\\t".join(str(v) for v in cfg["safe"]))
else:
    sys.exit("unexpected sql: " + sql)
'''

WORLD = {
    "names": {"10": "Boss One", "11": "Boss Two", "20": "A Bush"},
    "spawns": {"10": [[100.0, 200.0, 5.0], [900.0, 900.0, 9.0]], "11": [[301.0, 402.0, 7.0]]},
    "objects": [50],
    "gossip": [[7, 0]],
    "safe": [900, 1.0, 2.0, 3.0],
}


def followable_runner(refuse=()):
    """A nav-links stand-in: reads the --routes file and answers a verdict per leg (labels in `refuse` fail)."""
    calls = []

    def run(cmd, **_kw):
        routes = cmd[cmd.index("--routes") + 1]
        rows = []
        for line in open(routes, encoding="utf-8"):
            rec = json.loads(line)
            calls.append(rec)
            bad = rec["route"] in refuse
            rows.append({"label": rec["route"], "rollup": "BLOCKED" if bad else "FOLLOWABLE",
                         "verdict": "NOPATH" if bad else "NORMAL",
                         "reason": "both mouths on the mesh, disjoint components" if bad else "corridor"})
        return types.SimpleNamespace(returncode=0, stdout=json.dumps({"pairs": rows}), stderr="")
    run.calls = calls
    return run


def online(tmp_path, world=None, uimaps=None, refuse=(), text=SMALL):
    gdir = tmp_path / "guides"
    gdir.mkdir(exist_ok=True)
    (gdir / "t.guide").write_text(text)
    script = tmp_path / "fake_db.py"
    script.write_text(FAKE_DB)
    (tmp_path / "world.json").write_text(json.dumps(world or WORLD))
    args = types.SimpleNamespace(offline=False, db=f"{sys.executable} {script}", dbc="-", mmaps="-")
    problems = cdg.Problems()
    runner = followable_runner(refuse)
    compiled = cdg.compile_guides_dir(str(gdir), args, problems, lambda _dbc: uimaps or {"by_map": {900: [101, 102]}},
                                      runner)
    return compiled, problems, runner


def test_online_compile_emits_instance_route_and_checks_every_leg(tmp_path):
    compiled, problems, runner = online(tmp_path)
    assert not problems, problems.items
    legs = [(r["route"], r["points"]) for r in runner.calls]
    assert [name for name, _p in legs] == ["leg 11-12", "leg 12-13"]
    # the leg from the last walk to the kill takes the nearest spawn's z; consecutive walks keep their own
    assert legs[0][1][1]["z"] == 31.0 and legs[1][1][1]["z"] == 7.0 and legs[1][1][1]["x"] == 300.0
    sql = cdg.render(compiled, False)
    route = [l for l in sql.splitlines() if l.startswith("INSERT INTO bot_instance_route")]
    assert [re.search(r"VALUES \((.*)\);", l).group(1) for l in route] == [
        "900,0,1,2,3,6,'','entrance'",
        "900,1,100,200,5,6,'Boss One','boss'",         # the spawn nearest the kill's point, not the far one
        "900,2,301,402,7,6,'Boss Two','boss'"]


def test_refuses_a_leg_that_is_not_followable_naming_its_line(tmp_path):
    compiled, problems, _r = online(tmp_path, refuse=("leg 11-12",))
    assert compiled is None
    assert problems.items == [(str(tmp_path / "guides" / "t.guide"), 12,
                               "leg from line 11 is BLOCKED (NOPATH: both mouths on the mesh, disjoint components)")]


def test_refuses_a_kill_missing_from_creature_template_or_unspawned_on_the_map(tmp_path):
    world = json.loads(json.dumps(WORLD))
    del world["names"]["10"]
    world["spawns"]["11"] = []
    _c, problems, _r = online(tmp_path, world=world)
    got = {(p[1], p[2]) for p in problems.items}
    assert (9, "kill entry 10 is not in world.creature_template") in got
    assert (13, "kill entry 11 (Boss Two) has no spawn on map 900") in got


def test_refuses_a_spawn_only_on_another_map(tmp_path):
    # the fake answers by entry; an empty spawn list is the world having none of the entry on this map
    world = json.loads(json.dumps(WORLD))
    world["spawns"] = {"10": [[1.0, 1.0, 1.0]]}
    _c, problems, _r = online(tmp_path, world=world)
    assert [(p[1], p[2]) for p in problems.items] == [(13, "kill entry 11 (Boss Two) has no spawn on map 900")]


def test_refuses_a_uimap_that_is_not_a_floor_of_the_map(tmp_path):
    _c, problems, _r = online(tmp_path, uimaps={"by_map": {900: [101]}})
    assert [(p[1], p[2]) for p in problems.items] == [(4, "UiMap 102 is not a floor of map 900 (its UiMaps: [101])")]


def test_refuses_a_use_entry_or_gossip_missing_from_the_world(tmp_path):
    world = json.loads(json.dumps(WORLD))
    world["objects"] = []
    world["gossip"] = []
    del world["names"]["20"]
    _c, problems, _r = online(tmp_path, world=world)
    got = {(p[1], p[2]) for p in problems.items}
    assert (6, "gameobject entry 50 is not in world.gameobject_template") in got
    assert (6, "gossip menu 7 option 0 is not in world.gossip_menu_option") in got
    assert (8, "creature entry 20 is not in world.creature_template") in got


def test_refusal_exit_code_and_nothing_written(tmp_path, capsys):
    gdir = tmp_path / "g"
    gdir.mkdir()
    (gdir / "bad.guide").write_text(SMALL.replace("walk 10 20 30 102 | a", "walk 10 20 30 999 | a"))
    out = tmp_path / "out.sql"
    rc = cdg.main(["--dir", str(gdir), "--out", str(out), "--offline"])
    printed = capsys.readouterr().out
    assert rc == 1 and not out.exists()
    assert re.search(r"bad\.guide:11: UiMap 999 is not one of the declared floors", printed)
    assert "1 refusal(s) - nothing written" in printed


def test_offline_never_writes_and_write_and_check_conflict(tmp_path):
    with pytest.raises(SystemExit, match="never written"):
        cdg.main(["--dir", os.path.join(REPO, "dungeon_guides"), "--out", str(tmp_path / "o.sql"), "--offline",
                  "--write"])
    with pytest.raises(SystemExit, match="--check never writes"):
        cdg.main(["--dir", os.path.join(REPO, "dungeon_guides"), "--write", "--check"])


def test_check_flags_a_stale_file(tmp_path, capsys):
    out = tmp_path / "o.sql"
    out.write_text("-- stale\n")
    rc = cdg.main(["--dir", os.path.join(REPO, "dungeon_guides"), "--out", str(out), "--offline", "--check",
                   "--quiet"])
    assert rc == 1 and "STALE" in capsys.readouterr().out

# -- encounter blocks ------------------------------------------------------------------------------------------

VA = os.path.join(REPO, "dungeon_guides", "the-venomous-abyss.guide")

RAID = """\
raid Test Raid
map 901
encounter 50 | Boss
  boss 10 | the boss
  priority 11 | an add
  spread 12 | a walker
  no_go 8
  stand boss 10 bearing 180deg ranged 28 healer 23 ranged_arc 1.22rad healer_arc 0.87rad
  tactic slow walking_add roles damage gap 8000
end
"""

ENGINE = """\
char const* TacticName(Tactic verb)
{
    switch (verb)
    {
        case Tactic::Slow:      return "slow";
        case Tactic::Root:      return "root";
        case Tactic::Stun:      return "stun";
        case Tactic::Knockback: return "knockback";
        case Tactic::Grip:      return "grip";
        default:                return "unknown";
    }
}
char const* TacticTargetName(TacticTarget target)
{
    switch (target)
    {
        case TacticTarget::WalkingAdd:     return "walking_add";
        case TacticTarget::WalkingAddGrip: return "walking_add_grip";
        default:                           return "unknown";
    }
}
    { { "tank", TACTIC_ROLE_TANK }, { "healer", TACTIC_ROLE_HEALER }, { "melee", TACTIC_ROLE_MELEE },
      { "ranged", TACTIC_ROLE_RANGED }, { "damage", TACTIC_ROLE_DAMAGE } }
    { { "not_slowed", TACTIC_IF_NOT_SLOWED } }
"""


def encounter_sql(directory, engine=None):
    args = types.SimpleNamespace(offline=True, engine=engine, db=None)
    problems = cdg.Problems()
    _guides, sql = cdg.compile_encounters(str(directory), args, problems)
    return sql, problems.items


def test_va_file_parses_to_the_eight_policies():
    guide, problems = parse(open(VA, encoding="utf-8").read(), VA)
    assert not problems
    assert guide.kind == "raid" and guide.map_id == 3004 and not guide.kills
    assert [e.id for e in guide.encounters] == [3470, 3445, 3497, 3455, 3420, 3421, 3429, 3492]
    by_id = {e.id: e for e in guide.encounters}
    assert by_id[3497].arena[1:4] == (698.6, 470.4, 46.0)
    assert [w[1:4] for w in by_id[3420].walk_outs] == [(257347, 1285425, 16.0), (257347, 1285453, 16.0),
                                                       (257347, 1305963, 20.0)]
    assert [u[1] for u in by_id[3455].units["priority"]] == [261679, 260905, 259408]
    nek = guide.encounters[0]
    assert [u[1] for u in nek.units["priority"]] == [263050, 261509]
    assert nek.tank_swap[1:4] == (1284109, 10, [1284103])
    assert nek.stand[1]["bearing"] == pytest.approx(3.141592653589793)
    assert nek.stand[1]["ranged_arc"] == 1.22
    assert [(t[1], t[2], t[3], t[4], t[5]) for t in nek.tactics] == [
        ("grip", "walking_add_grip", ["tank", "damage"], [], 0),
        ("knockback", "walking_add", ["damage"], [], 8000), ("stun", "walking_add", ["damage"], [], 0),
        ("slow", "walking_add", ["damage"], [], 8000), ("root", "walking_add", ["damage"], ["not_slowed"], 12000)]
    assert by_id[3492].soaks[0][1:6] == (267679, 1299010, 10.0, 11, True)


def test_va_wing_3316_guide_rows():
    guide, problems = parse(open(VA, encoding="utf-8").read(), VA)
    assert not problems
    assert [(w.lfg_dungeon, w.name) for w in guide.wings] == [(3316, "The Venomous Abyss: The Soulcoilers")]
    assert [k.entry for k in guide.wings[0].kills] == [259927, 261492, 257361]
    sql = offline_sql(os.path.join(REPO, "dungeon_guides"))
    assert "ADD COLUMN `lfg_dungeon_id`" in sql
    assert "DELETE FROM bot_guide_step WHERE instance_map = 3004 AND source <> 'native';" in sql
    assert ("INSERT INTO bot_dungeon_guide (instance_map,lfg_dungeon_id,source,guide,map_name,ui_maps,floors,faction,"
            "level_min,level_max,boss_count) VALUES (3004,3316,'native','The Venomous Abyss: The Soulcoilers',"
            "'The Venomous Abyss','2606,2607',2,'Both',NULL,NULL,3);") in sql


WINGS = """\
raid Test Raid
map 901
encounter 50 | Boss
  boss 10 | the boss
end
wing 7001 | First
floor 1 101
walk 1 2 3 101 | a
kill 10 5 6 101 | Boss
wing 7002 | Second
floor 1 101
kill 11 8 9 101 | Boss Two
"""


def test_wing_guides_share_the_map_id_range(tmp_path):
    (tmp_path / "r.guide").write_text(WINGS)
    sql = offline_sql(tmp_path)
    assert sql.count("INSERT INTO bot_dungeon_guide") == 2
    assert "VALUES (901,7001,'native','Test Raid: First'" in sql and "VALUES (901,7002,'native','Test Raid: Second'" in sql
    assert "VALUES (1000901000,0,901,1.0,2.0,101);" in sql
    assert re.search(r"VALUES \(1000901001,'native','Test Raid: Second'", sql)
    assert offline_sql(tmp_path) == sql


@pytest.mark.parametrize("edit, line, message", [
    (("wing 7002 | Second", "wing 7001 | Second"), 10, "wing 7001 is already given on line 6"),
    (("kill 11 8 9 101 | Boss Two\n", "kill 11 8 9 101 | Boss Two\nwalk 1 2 3 101\n"), 13, "walk has no kill after it"),
    (("wing 7002 | Second\n", "wing 7002 | Second\nmap 5\n"), 11, "is not a line of a raid finder wing guide"),
    (("floor 1 101\nkill 11", "kill 11"), 10, "wing 7002: no `floor N UIMAP` line"),
    (("wing 7001 | First", "wing x | First"), 6, "LFGDungeons id must be a whole number"),
])
def test_wing_refusals_name_their_line(edit, line, message):
    problems = refusal(WINGS.replace(*edit))
    assert any(l == line and message in m for _p, l, m in problems), problems


def test_encounter_sql_rows(tmp_path):
    (tmp_path / "r.guide").write_text(RAID)
    engine = tmp_path / "BotEncounter.cpp"
    engine.write_text(ENGINE)
    sql, problems = encounter_sql(tmp_path, str(engine))
    assert not problems
    assert "CREATE TABLE IF NOT EXISTS `bot_encounter_tactic`" in sql
    assert "DELETE FROM `bot_encounter`;" in sql
    assert ("VALUES (50,901,0,'Boss','dungeon_guides/r.guide',0,8,10,3.141592653589793,28,23,1.22,0.87,0,0,0,0,0,0,0,"
            "0,0);") in sql
    assert "VALUES (50,'spread',0,12,'a walker');" in sql
    assert "VALUES (50,0,'slow','walking_add','damage','',8000,'');" in sql
    assert encounter_sql(tmp_path, str(engine)) == (sql, [])


def test_encounter_arena_row(tmp_path):
    (tmp_path / "r.guide").write_text(RAID.replace("  no_go 8\n", "  no_go 8\n  arena 698.6 470.4 radius 46 | the floor\n"))
    engine = tmp_path / "BotEncounter.cpp"
    engine.write_text(ENGINE)
    sql, problems = encounter_sql(tmp_path, str(engine))
    assert not problems
    assert "CREATE TABLE IF NOT EXISTS `bot_encounter_arena`" in sql
    assert "DELETE FROM `bot_encounter_arena`;" in sql
    assert "VALUES (50,698.6,470.4,46,'the floor');" in sql


def test_engine_disagreement_refuses(tmp_path):
    (tmp_path / "r.guide").write_text(RAID)
    engine = tmp_path / "BotEncounter.cpp"
    engine.write_text(ENGINE.replace('return "grip";', 'return "pull";'))
    _sql, problems = encounter_sql(tmp_path, str(engine))
    messages = [m for _p, _l, m in problems]
    assert "the verb 'grip' of the guide vocabulary is not in the engine" in messages
    assert any("the engine's verb 'pull'" in m for m in messages)


@pytest.mark.parametrize("edit, line, message", [
    (("  no_go 8\n", "  no_go 8 9\n"), 7, "expected `no_go RADIUS"),
    (("  no_go 8\n", "  no_go 8\n  arena 1 2 46\n"), 8, "expected `arena X Y radius YD"),
    (("  no_go 8\n", "  no_go 8\n  arena 1 2 radius 0\n"), 8, "arena radius must be positive"),
    (("  boss 10 | the boss\n", ""), 3, "encounter 50 has no `boss` line"),
    (("  no_go 8\n", ""), 7, "the encounter needs `no_go`"),
    (("  spread 12 | a walker\n", ""), 8, "it needs a `spread` line"),
    (("tactic slow", "tactic freeze"), 9, "unknown tactic verb 'freeze'"),
    (("walking_add roles", "nearest_add roles"), 9, "unknown tactic target selector 'nearest_add'"),
    (("roles damage", "roles dps"), 9, "unknown role 'dps'"),
    (("gap 8000", "gap 8000 if slowed"), 9, "unknown tactic condition 'slowed'"),
    (("bearing 180deg", "bearing 180"), 8, "bearing needs its unit"),
    (("healer 23", "healers 23"), 8, "unknown field 'healers'"),
    (("  priority 11 | an add\n", "  priority 11 | an add\n  shield 5\n  shield 6\n"), 7, "`shield` is already given"),
    (("end\n", ""), 3, "encounter 50 has no `end` line"),
    (("map 901\n", "map 901\nkill 10 1 2 3\n"), 3, "a raid file holds encounter blocks only"),
    (("  boss 10 | the boss\n", "  boss 10 | the boss\n  wipe 3\n"), 5, "unknown encounter line 'wipe'"),
])
def test_encounter_refusals_name_their_line(edit, line, message):
    problems = refusal(RAID.replace(*edit))
    assert any(l == line and message in m for _p, l, m in problems), problems


def test_encounter_id_given_twice_refuses(tmp_path):
    (tmp_path / "a.guide").write_text(RAID)
    (tmp_path / "b.guide").write_text(RAID.replace("map 901", "map 902"))
    engine = tmp_path / "BotEncounter.cpp"
    engine.write_text(ENGINE)
    sql, problems = encounter_sql(tmp_path, str(engine))
    assert sql is None and any("encounter 50 is already given" in m for _p, _l, m in problems)


TWINS = """\
raid Test Raid
map 901
encounter 60 | Twins
  boss 20 | the first twin
  boss 21 | the second twin
  tanks each_boss | one tank on each twin
  tank_swap 900 stacks 3 per_boss close 4 | the slam's stacks
  tank_soak 21 901 share 0.5 gap 2500 | the slam
  still_home 20 | the first twin leaves home
  stand between 20 21 gap 10 | both twins in reach
  hazard 902 cast_line 903 | a line
  hazard 904 aura 905 area_yd 8 drop_edge | an area round the bearer
  swim 1 2 3 to 4 5 6 radius 30 | out of the pool
end
"""


def test_twins_lines_parse_and_emit_rows(tmp_path):
    guide, problems = parse(TWINS, "t.guide")
    assert not problems
    enc = guide.encounters[0]
    assert enc.tanks[1] == "each_boss"
    assert enc.tank_swap[1:3] == (900, 3) and enc.tank_swap[5:7] == (True, 4.0)
    assert enc.tank_soaks[0][1:5] == (21, 901, 0.5, 2500)
    assert [r[1] for r in enc.still_homes] == [20]
    assert enc.stand_pair[1:4] == (20, 21, 10.0)
    assert [(h[1], h[2], h[3], h[4]) for h in enc.hazards] == [(902, "cast_line", 903, 0.0), (904, "aura", 905, 8.0)]
    assert [h[7] for h in enc.hazards] == [False, True]
    assert enc.swims[0][1:4] == ((1.0, 2.0, 3.0), (4.0, 5.0, 6.0), 30.0)
    (tmp_path / "t.guide").write_text(TWINS)
    engine = tmp_path / "BotEncounter.cpp"
    engine.write_text(ENGINE)
    sql, problems = encounter_sql(tmp_path, str(engine))
    assert not problems
    assert "VALUES (60,'each_boss',1,4,'one tank on each twin');" in sql
    assert "VALUES (60,0,21,901,0.5,2500,'the slam');" in sql
    assert "VALUES (60,0,20,'the first twin leaves home');" in sql
    assert "VALUES (60,20,21,10,'both twins in reach');" in sql
    assert "ADD COLUMN `drop_edge` TINYINT" in sql
    assert "OR `trigger_spell_id` IN (902,904);" in sql
    assert "VALUES (904,'aura',905,0,8,1,'dungeon_guides/t.guide: an area round the bearer');" in sql
    assert "(901,1,2,3,4,5,6,30,0,'swim','out of the pool',1,'dungeon_guides/t.guide')" in sql
    assert "DELETE FROM `bot_nav_link` WHERE `kind` = 'swim' AND `created_by` LIKE 'dungeon\\_guides/%';" in sql
    assert encounter_sql(tmp_path, str(engine)) == (sql, [])


def test_va_twin_fangs_block():
    guide, problems = parse(open(VA, encoding="utf-8").read(), VA)
    assert not problems
    twins = {e.id: e for e in guide.encounters}[3421]
    assert twins.tanks[1] == "each_boss" and twins.tank_swap[5:7] == (True, 4.0)
    assert twins.tank_soaks[0][1:3] == (257368, 1288538)
    assert [r[1] for r in twins.still_homes] == [257361] and twins.stand_pair[1:3] == (257361, 257368)
    assert sorted(h[1] for h in twins.hazards) == [1290814, 1291478, 1294293]
    assert len(twins.swims) == 70
    assert [r[1:6] + r[7:9] for r in twins.soaks] == [(257361, 1289993, 2.5, 1, False, True, 1290336)]


SOAKS = """\
raid Test Raid
map 901
encounter 61 | Soaks
  boss 20 | the boss
  soak 30 910 radius 10 soakers 15 | a circle on its target
  soak 30 911 radius 10 soakers 11 at_caster | a circle round its caster
  soak 20 912 radius 2.5 soakers 1 prefer_low 913 areatrigger | a globule
end
"""


def test_soak_areatrigger_and_prefer_low_parse_and_emit_rows(tmp_path):
    guide, problems = parse(SOAKS, "s.guide")
    assert not problems
    enc = guide.encounters[0]
    assert [r[1:6] + r[7:9] for r in enc.soaks] == [(30, 910, 10.0, 15, False, False, 0), (30, 911, 10.0, 11, True, False, 0),
                                                    (20, 912, 2.5, 1, False, True, 913)]
    (tmp_path / "s.guide").write_text(SOAKS)
    engine = tmp_path / "BotEncounter.cpp"
    engine.write_text(ENGINE)
    sql, problems = encounter_sql(tmp_path, str(engine))
    assert not problems
    assert "soakers,at_caster,areatrigger,prefer_low_aura,comment) VALUES (61,0,30,910,10,15,0,0,0,'a circle on its target');" in sql
    assert "VALUES (61,1,30,911,10,11,1,0,0,'a circle round its caster');" in sql
    assert "VALUES (61,2,20,912,2.5,1,0,1,913,'a globule');" in sql
    assert "`prefer_low_aura` INT UNSIGNED NOT NULL DEFAULT 0" in sql
    # An older table gains the columns once; the migration re-runs.
    assert ("AND TABLE_NAME = 'bot_encounter_soak' AND COLUMN_NAME = 'areatrigger');\n"
            "SET @s := IF(@c = 0, 'ALTER TABLE `bot_encounter_soak` ADD COLUMN `areatrigger` TINYINT") in sql
    assert "ADD COLUMN `prefer_low_aura` INT UNSIGNED NOT NULL DEFAULT 0" in sql
    assert sql.index("ADD COLUMN `prefer_low_aura`") < sql.index("INSERT INTO `bot_encounter_soak`")


@pytest.mark.parametrize("edit, message", [
    (("prefer_low 913 areatrigger", "prefer_low 913 areatrigger at_caster"), "not both"),
    (("prefer_low 913 areatrigger", "prefer_low 913 areatrigger areatrigger"), "is given twice"),
    (("prefer_low 913", "prefer_low 0"), "prefer_low needs an aura spell id"),
    (("prefer_low 913", "prefer_low"), "expected `soak CASTER_ENTRY SPELL"),
    (("prefer_low 913", "prefer_high 913"), "unknown field 'prefer_high'"),
])
def test_soak_option_refusals_name_their_line(edit, message):
    problems = refusal(SOAKS.replace(*edit))
    assert any(l == 7 and message in m for _p, l, m in problems), problems


@pytest.mark.parametrize("edit, line, message", [
    (("  tanks each_boss | one tank on each twin\n", ""), 7, "the encounter needs `tanks`"),
    (("tanks each_boss", "tanks nearest"), 6, "unknown tank assignment 'nearest'"),
    (("tank_soak 21", "tank_soak 22"), 8, "tank_soak caster 22 is not a `boss`"),
    (("share 0.5", "share 2"), 8, "share is the part of the impact's radius"),
    (("still_home 20", "still_home 22"), 9, "still_home 22 is not a `boss`"),
    (("stand between 20 21", "stand between 20 20"), 10, "names two different bosses"),
    (("stand between 20 21 gap 10", "stand between 20 21 10"), 10, "expected `stand between"),
    (("stand between 20 21", "stand between 20 22"), 10, "stand between 22: not a `boss`"),
    (("hazard 902 cast_line", "hazard 902 beam"), 11, "unknown hazard kind 'beam'"),
    (("hazard 902 cast_line 903", "hazard 902 cast_line 903 drop_edge"), 11, "`drop_edge` is for an `aura` hazard"),
    (("hazard 904 aura", "hazard 902 aura"), 12, "hazard 902 is listed twice"),
    (("swim 1 2 3 to 4 5 6", "swim 1 2 3 to 1 2 3"), 13, "the same point"),
    (("swim 1 2 3 to 4 5 6 radius 30", "swim 1 2 3 4 5 6"), 13, "expected `swim X Y Z to X Y Z radius R"),
    (("  swim", "  walk_out 20 906 yards 8\n  swim"), 6, "`tanks` and `walk_out` do not go together"),
])
def test_twins_refusals_name_their_line(edit, line, message):
    problems = refusal(TWINS.replace(*edit))
    assert any(l == line and message in m for _p, l, m in problems), problems


TANK_AT = """\
raid Test Raid
map 901
encounter 62 | Wall
  boss 20 | the boss
  tanks each_boss | one tank
  tank_at 20 5 6.5 from 100 to 0 before 920 lead 9000 | the wall for the cast
  tank_at 20 7 8 from 100 to 40 | the middle
  tank_at 20 9 -8 from 40 to 0 | the far side
end
"""


def test_tank_at_parses_and_emits_rows(tmp_path):
    guide, problems = parse(TANK_AT, "w.guide")
    assert not problems
    assert [r[1:8] for r in guide.encounters[0].tank_ats] == [(20, 5.0, 6.5, 100.0, 0.0, 920, 9000), (20, 7.0, 8.0, 100.0, 40.0, 0, 0),
                                                              (20, 9.0, -8.0, 40.0, 0.0, 0, 0)]
    (tmp_path / "w.guide").write_text(TANK_AT)
    engine = tmp_path / "BotEncounter.cpp"
    engine.write_text(ENGINE)
    sql, problems = encounter_sql(tmp_path, str(engine))
    assert not problems
    assert "cast_spell,lead_ms,comment) VALUES (62,0,20,5,6.5,100,0,920,9000,'the wall for the cast');" in sql
    assert "VALUES (62,2,20,9,-8,40,0,0,0,'the far side');" in sql


def test_tank_at_takes_a_second_spot_for_one_cast():
    second = "  tank_at 20 3 -4 from 100 to 0 before 920 lead 9000 | the second spot\n"
    guide, problems = parse(TANK_AT.replace("  tank_at 20 7 8", second + "  tank_at 20 7 8"), "w.guide")
    assert not problems
    assert [r[2:4] for r in guide.encounters[0].tank_ats[:2]] == [(5.0, 6.5), (3.0, -4.0)]


def test_tank_at_takes_a_shorter_lead_as_the_next_leg():
    leg = "  tank_at 20 3 -4 from 100 to 0 before 920 lead 3500 | on along the wall\n"
    guide, problems = parse(TANK_AT.replace("  tank_at 20 7 8", leg + "  tank_at 20 7 8"), "w.guide")
    assert not problems
    assert [r[6:8] for r in guide.encounters[0].tank_ats[:2]] == [(920, 9000), (920, 3500)]


def test_tank_at_cast_spell_is_one_of_the_block_spells():
    guide, problems = parse(TANK_AT, "w.guide")
    assert not problems
    assert [(line, spell) for line, spell, what in cdg.encounter_spells(guide.encounters[0]) if what == "tank_at cast"] == [
        (6, 920)]


@pytest.mark.parametrize("edit, line, message", [
    (("  tanks each_boss | one tank\n", ""), 5, "the encounter needs `tanks`"),
    (("tank_at 20 5 6.5", "tank_at 22 5 6.5"), 6, "tank_at 22 is not a `boss`"),
    (("before 920 lead 9000", "before 920"), 6, "expected `tank_at"),
    (("from 100 to 40", "from 40 to 100"), 7, "the health band is"),
    (("from 40 to 0", "from 50 to 0"), 8, "overlaps the band of line 7"),
    (("tank_at 20 9 -8 from 40 to 0 |", "tank_at 20 5 6.5 from 40 to 0 before 920 lead 1 |"), 8, "is listed twice"),
    (("from 40 to 0 |", "from 40 to 0 before 0 lead 1 |"), 8, "`before` needs a cast spell id"),
    (("from 40 to 0 |", "from 50 to 0 before 921 lead 1 |"), 8, "already holds the band"),
])
def test_tank_at_refusals_name_their_line(edit, line, message):
    problems = refusal(TANK_AT.replace(*edit))
    assert any(l == line and message in m for _p, l, m in problems), problems


COVER = """\
raid Test Raid
map 901
encounter 70 | Barrier
  boss 30 | the boss
  cover 31 from 30 during 950 stand 7 tank 2 arc 35deg | stand behind the barrier
end
"""


def test_cover_line_parses_and_emits_its_row(tmp_path):
    guide, problems = parse(COVER, "c.guide")
    assert not problems
    line, cover, caster, spell, stand, tank, arc, comment = guide.encounters[0].covers[0]
    assert (line, cover, caster, spell, stand, tank, comment) == (5, 31, 30, 950, 7.0, 2.0, "stand behind the barrier")
    assert abs(arc - 0.6108652381980153) < 1e-12
    (tmp_path / "c.guide").write_text(COVER)
    engine = tmp_path / "BotEncounter.cpp"
    engine.write_text(ENGINE)
    sql, problems = encounter_sql(tmp_path, str(engine))
    assert not problems
    assert "CREATE TABLE IF NOT EXISTS `bot_encounter_cover`" in sql
    assert "DELETE FROM `bot_encounter_cover`;" in sql
    assert "VALUES (70,0,31,30,950,7,2,0.6108652381980153,'stand behind the barrier');" in sql


def test_cover_stand_before_the_cover():
    guide, problems = parse(COVER.replace("stand 7 tank 2", "stand -1.5"), "c.guide")
    assert not problems and guide.encounters[0].covers[0][4:6] == (-1.5, -1.5)


def test_cover_tank_defaults_to_stand():
    guide, problems = parse(COVER.replace(" tank 2", ""), "c.guide")
    assert not problems and guide.encounters[0].covers[0][5] == 7.0


@pytest.mark.parametrize("edit, message", [
    (("from 30", "from 32"), "cover caster 32 is not a `boss`"),
    (("from 30", "by 30"), "expected `cover COVER_ENTRY from CASTER_ENTRY during SPELL"),
    ((" arc 35deg", ""), "a cover names the members' stand and arc"),
    (("arc 35deg", "arc 35"), "arc needs its unit"),
    (("arc 35deg", "arc 95deg"), "below 90deg"),
    (("stand 7", "stand 0"), "stand and tank are yards behind the cover, or before it when negative"),
    (("tank 2", "reach 2"), "unknown field 'reach'"),
])
def test_cover_refusals_name_their_line(edit, message):
    problems = refusal(COVER.replace(*edit))
    assert any(l == 5 and message in m for _p, l, m in problems), problems


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))


# -- the `pull` line ----------------------------------------------------------------------------------------


PULLS = SMALL + "pull 11 spawn 5001,5002 | first pack\npull 12 spawn 5003 | second\n"


def test_pull_line_parses_in_order():
    guide, problems = parse(PULLS)
    assert not problems
    assert [(p.line, p.chain, p.spawns, p.label) for p in guide.pulls] == [
        (15, 11, [5001, 5002], "first pack"), (16, 12, [5003], "second")]


@pytest.mark.parametrize("line,fragment", [
    ("pull 11 5001", "expected `pull CHAIN [of NAME] spawn"),
    ("pull x spawn 5001", "chain id"),
    ("pull 11 spawn 5001,5001", "listed twice"),
    ("pull 11 spawn 5009", "chain 11 is already given on line 15"),
    ("pull 13 spawn 5002", "spawn 5002 already belongs to chain 11"),
])
def test_pull_refusals_name_their_line(line, fragment):
    problems = refusal(SMALL + "pull 11 spawn 5001,5002 | a\n" + line + "\n")
    assert problems[0][1] == 16 and fragment in problems[0][2]


def test_pull_rows_are_emitted_with_the_world_entries(tmp_path):
    world = json.loads(json.dumps(WORLD))
    world["pulls"] = {"5001": 700, "5002": 701, "5003": 702}
    compiled, problems, _r = online(tmp_path, world=world, text=PULLS)
    assert not problems, problems.items
    sql = cdg.render(compiled, False)
    assert "CREATE TABLE IF NOT EXISTS `bot_dungeon_pull_chain`" in sql
    assert ("DELETE FROM `bot_dungeon_pull_chain` WHERE `map_id` = 900;\n"
            "INSERT INTO `bot_dungeon_pull_chain` (`map_id`, `route`, `chain`, `ordinal`, `spawn_id`, `entry`) VALUES\n"
            "(900, 0, 11, 0, 5001, 700),\n(900, 0, 11, 1, 5002, 701),\n(900, 0, 12, 0, 5003, 702);\n") in sql
    assert cdg.render(compiled, False) == sql


def test_refuses_a_pull_spawn_missing_on_the_map(tmp_path):
    world = json.loads(json.dumps(WORLD))
    world["pulls"] = {"5001": 700, "5003": 702}
    _c, problems, _r = online(tmp_path, world=world, text=PULLS)
    assert [(p[1], p[2]) for p in problems.items] == [(15, "pull spawn 5002 is not a creature spawn on map 900")]


def test_offline_emits_no_pull_rows(tmp_path):
    (tmp_path / "t.guide").write_text(PULLS)
    assert "bot_dungeon_pull_chain" not in offline_sql(tmp_path)


def test_den_pull_lines():
    guide, problems = parse(open(DEN, encoding="utf-8").read(), DEN)
    assert not problems
    own = [p for p in guide.pulls if p.route == 0]
    assert len(own) == 16 and sum(len(p.spawns) for p in own) == 136
    named = [p for p in guide.pulls if p.route == 1]
    assert len(named) == 7 and sum(len(p.spawns) for p in named) == 83


ROUTES = (SMALL.replace("kill 10 ", "route keystone 1 spawn 5001,5002 | first\nroute 8 2 spawn 5003 | second\nkill 10 ")
          + "route mythic 1 spawn 5004 | after the last kill\n")


def test_route_lines_parse_in_order():
    guide, problems = parse(ROUTES)
    assert not problems
    assert [(r.line, r.difficulty, r.number, r.spawns, r.label) for r in guide.routes] == [
        (9, 8, 1, [5001, 5002], "first"), (10, 8, 2, [5003], "second"), (17, 23, 1, [5004], "after the last kill")]


@pytest.mark.parametrize("line,fragment", [
    ("route keystone 2 5003", "expected `route DIFFICULTY PULL spawn"),
    ("route fast 2 spawn 5003", "difficulty"),
    ("route keystone 0 spawn 5003", "starts at 1"),
    ("route keystone 2 spawn 5003,5003", "listed twice"),
    ("route keystone 1 spawn 5003", "does not follow route pull 1"),
    ("route keystone 2 spawn 5002", "spawn 5002 is already on route pull 1"),
])
def test_route_refusals_name_their_line(line, fragment):
    problems = refusal(SMALL + "route keystone 1 spawn 5001,5002 | a\n" + line + "\n")
    assert problems[0][1] == 16 and fragment in problems[0][2]


def route_online(tmp_path, world, text=ROUTES):
    gdir = tmp_path / "guides"
    gdir.mkdir(exist_ok=True)
    (gdir / "t.guide").write_text(text)
    script = tmp_path / "fake_db.py"
    script.write_text(FAKE_DB)
    (tmp_path / "world.json").write_text(json.dumps(world))
    engine = tmp_path / "BotEncounter.cpp"
    engine.write_text(ENGINE)
    args = types.SimpleNamespace(offline=False, db=f"{sys.executable} {script}", engine=str(engine))
    problems = cdg.Problems()
    _guides, sql = cdg.compile_encounters(str(gdir), args, problems, db2_loader=lambda: ({}, set()))
    return sql, problems.items


def test_route_rows_bind_each_pull_to_the_next_kill(tmp_path):
    world = json.loads(json.dumps(WORLD))
    world["pulls"] = {"5001": 700, "5002": 701, "5003": 702, "5004": 703}
    sql, problems = route_online(tmp_path, world)
    assert not problems, problems
    assert "-- Test Den (map 900): dungeon_guides/t.guide sha256 " in sql
    assert "CREATE TABLE IF NOT EXISTS `bot_dungeon_route_pull`" in sql
    assert ("DELETE FROM `bot_dungeon_route`;\nDELETE FROM `bot_dungeon_route_pull`;\n"
            "INSERT INTO `bot_dungeon_route_pull` (`map_id`, `difficulty_id`, `pull`, `ordinal`, `spawn_id`, `entry`, "
            "`boss_entry`, `into_boss`, `key_min`, `key_max`, `route`) VALUES\n"
            "(900, 8, 1, 0, 5001, 700, 10, 0, 0, 0, 0),\n(900, 8, 1, 1, 5002, 701, 10, 0, 0, 0, 0),\n"
            "(900, 8, 2, 0, 5003, 702, 10, 0, 0, 0, 0),\n(900, 23, 1, 0, 5004, 703, 0, 0, 0, 0, 0);\n") in sql
    assert route_online(tmp_path, world) == (sql, [])


def test_refuses_a_route_spawn_missing_on_the_map(tmp_path):
    world = json.loads(json.dumps(WORLD))
    world["pulls"] = {"5001": 700, "5002": 701, "5004": 703}
    _sql, problems = route_online(tmp_path, world)
    assert [(p[1], p[2]) for p in problems] == [(10, "route spawn 5003 is not a creature spawn on map 900")]


def test_the_guide_steps_compile_emits_no_route_rows(tmp_path):
    world = json.loads(json.dumps(WORLD))
    world["pulls"] = {"5001": 700, "5002": 701, "5003": 702, "5004": 703}
    compiled, problems, _r = online(tmp_path, world=world, text=ROUTES)
    assert not problems, problems.items
    assert "bot_dungeon_route_pull" not in cdg.render(compiled, False)
    (tmp_path / "t.guide").write_text(ROUTES)
    assert "bot_dungeon_route_pull" not in offline_sql(tmp_path)


def test_den_route_lines():
    guide, problems = parse(open(DEN, encoding="utf-8").read(), DEN)
    assert not problems
    own = [r for r in guide.routes if r.route == 0]
    assert len(own) == 27 and sum(len(r.spawns) for r in own) == 105
    named = [r for r in guide.routes if r.route == 1]
    assert len(named) == 32 and sum(len(r.spawns) for r in named) == 104
    assert [(r.id, r.name, r.tank_spec) for r in guide.named_routes if r.tank_spec] == [(1, "blood", 250), (2, "wide", 250)]
    wide = [r for r in guide.routes if r.route == 2]
    assert len(wide) == 36 and sum(len(r.spawns) for r in wide) == 101
    assert {r.difficulty for r in guide.routes} == {8}


CARRY = (SMALL.replace("kill 10 ", "route keystone 1 spawn 5001,5002 | first\n"
                                   "route keystone 2 spawn 5003 into 10 keys 4 | carried from +4\n"
                                   "route keystone 3 spawn 5005 into 10 keys 4-9 | carried at +4..+9\n"
                                   "route mythic 1 spawn 5006 into 10 | carried on Mythic\nkill 10 "))


def test_route_into_parses_the_boss_and_the_keys():
    guide, problems = parse(CARRY)
    assert not problems, problems
    assert [(r.number, r.difficulty, r.spawns, r.into, r.key_min, r.key_max, r.label) for r in guide.routes] == [
        (1, 8, [5001, 5002], 0, 0, 0, "first"), (2, 8, [5003], 10, 4, 0, "carried from +4"),
        (3, 8, [5005], 10, 4, 9, "carried at +4..+9"), (1, 23, [5006], 10, 0, 0, "carried on Mythic")]


@pytest.mark.parametrize("line,fragment", [
    ("route keystone 2 spawn 5003 into", "expected `into BOSS [keys MIN[-MAX]]`"),
    ("route keystone 2 spawn 5003 into 10 keys", "expected `into BOSS [keys MIN[-MAX]]`"),
    ("route keystone 2 spawn 5003 into 10 levels 4", "expected `into BOSS [keys MIN[-MAX]]`"),
    ("route keystone 2 spawn 5003 into 10 keys 4+", "expected `keys MIN` or `keys MIN-MAX`"),
    ("route keystone 2 spawn 5003 into 10 keys 0", "starts at 1"),
    ("route keystone 2 spawn 5003 into 10 keys 9-4", "does not end below its start"),
    ("route mythic 2 spawn 5003 into 10 keys 4", "`keys` is for a keystone route"),
])
def test_route_into_refusals_name_their_line(line, fragment):
    problems = refusal(SMALL + "route keystone 1 spawn 5001,5002 | a\n" + line + "\n")
    assert problems[0][1] == 16 and fragment in problems[0][2]


def test_route_into_names_the_next_kill():
    text = SMALL.replace("kill 10 ", "route keystone 1 spawn 5001 into 11 | not the next kill\nkill 10 ")
    problems = refusal(text)
    assert [(p[1], p[2]) for p in problems] == [(9, "route pull 1 goes into 11, not the next `kill` (10)")]
    text = SMALL + "route keystone 1 spawn 5001 into 10 | after the last kill\n"
    problems = refusal(text)
    assert [(p[1], p[2]) for p in problems] == [(15, "route pull 1 goes into 10, not the next `kill` (none after it)")]


def test_route_into_rows_carry_the_boss_and_keys(tmp_path):
    world = json.loads(json.dumps(WORLD))
    world["pulls"] = {"5001": 700, "5002": 701, "5003": 702, "5005": 704, "5006": 705}
    sql, problems = route_online(tmp_path, world, CARRY)
    assert not problems, problems
    for column in ("into_boss", "key_min", "key_max"):
        assert (f"AND TABLE_NAME = 'bot_dungeon_route_pull' AND COLUMN_NAME = '{column}');\n"
                f"SET @s := IF(@c = 0, 'ALTER TABLE `bot_dungeon_route_pull` ADD COLUMN `{column}` INT UNSIGNED") in sql
    assert ("(900, 8, 1, 0, 5001, 700, 10, 0, 0, 0, 0),\n(900, 8, 1, 1, 5002, 701, 10, 0, 0, 0, 0),\n"
            "(900, 8, 2, 0, 5003, 702, 10, 10, 4, 0, 0),\n(900, 8, 3, 0, 5005, 704, 10, 10, 4, 9, 0),\n"
            "(900, 23, 1, 0, 5006, 705, 10, 10, 0, 0, 0);\n") in sql
    # The column adds come before the DELETE and the INSERT that name them.
    assert sql.index("COLUMN_NAME = 'key_max'") < sql.index("DELETE FROM `bot_dungeon_route_pull`")


def test_den_carries_route_13_and_14_into_the_hoardmonger():
    guide, problems = parse(open(DEN, encoding="utf-8").read(), DEN)
    assert not problems
    carried = [(r.number, r.into, r.key_min, r.key_max) for r in guide.routes if r.into and r.route == 0]
    assert carried == [(13, 241812, 20, 0), (14, 241812, 4, 0)]


def test_carry_kill_keeps_the_order_per_boss():
    text = CARRY + "carry_kill 10 702 | first\ncarry_kill 10 704 700 | then\n"
    guide, problems = parse(text)
    assert not problems, problems
    assert [(b, e, c) for _l, b, e, c in guide.carry_kills] == [(10, 702, "first"), (10, 704, "then"), (10, 700, "then")]


@pytest.mark.parametrize("line,fragment", [
    ("carry_kill 10 | x", "expected `carry_kill BOSS ENTRY"),
    ("carry_kill 10 7x | x", "creature entry"),
    ("carry_kill 10 702 | a\ncarry_kill 10 702 | b", "carry_kill entry 702 of boss 10 is already given on line"),
])
def test_carry_kill_refusals(line, fragment):
    problems = refusal(CARRY + line + "\n")
    assert fragment in problems[0][2]


def test_carry_kill_names_a_carry_boss():
    problems = refusal(SMALL + "carry_kill 10 702 | no route goes into 10\n")
    assert [p[2] for p in problems] == ["carry_kill boss 10 has no `route ... into 10` line"]


def test_den_carry_kill_rows():
    guide, problems = parse(open(DEN, encoding="utf-8").read(), DEN)
    assert not problems
    assert [(b, e) for _l, b, e, _c in guide.carry_kills] == [(241812, 241809), (241812, 241814)]
    sql = offline_sql(os.path.join(REPO, "dungeon_guides"))
    assert "CREATE TABLE IF NOT EXISTS `bot_dungeon_carry_kill`" in sql
    rows = [l for l in sql.splitlines() if l.startswith("INSERT INTO bot_dungeon_carry_kill")]
    assert [r.split("VALUES ")[1][:22] for r in rows] == ["(2825,241812,0,241809,", "(2825,241812,1,241814,"]


# -- named routes ------------------------------------------------------------------------------------------------


NAMED = SMALL.replace("kill 10 ", "named_route 1 blood tank 250 | the Blood route\n"
                                  "pull 11 spawn 5001,5002 | own chain\n"
                                  "pull 1010 of blood spawn 5002,5001 | blood chain\n"
                                  "route keystone 1 spawn 5001 | own first\n"
                                  "route keystone/blood 1 spawn 5002,5001 | blood first\n"
                                  "lust route 1 | own lust\n"
                                  "lust route blood/1 | blood lust\n"
                                  "kill 10 ", 1)


def test_named_route_lines_parse():
    guide, problems = parse(NAMED)
    assert not problems, problems
    assert [(r.id, r.name, r.tank_spec, r.comment) for r in guide.named_routes] == [(1, "blood", 250, "the Blood route")]
    assert [(p.route, p.chain) for p in guide.pulls] == [(0, 11), (1, 1010)]
    assert [(r.route, r.number, r.spawns, r.boss) for r in guide.routes] == [(0, 1, [5001], 10), (1, 1, [5002, 5001], 10)]
    assert [(n, r) for _l, n, _c, r in guide.lusts] == [(1, 0), (1, 1)]


def test_named_route_rows_carry_the_route_id(tmp_path):
    world = json.loads(json.dumps(WORLD))
    world["pulls"] = {"5001": 700, "5002": 701}
    sql, problems = route_online(tmp_path, world, NAMED)
    assert not problems, problems
    assert ("INSERT INTO `bot_dungeon_route` (`map_id`, `difficulty_id`, `route`, `name`, `tank_spec`, `seconds`, `comment`) VALUES\n"
            "(900, 8, 1, 'blood', 250, 0, 'the Blood route');\n") in sql
    assert ("(900, 8, 1, 0, 5001, 700, 10, 0, 0, 0, 0),\n(900, 8, 1, 0, 5002, 701, 10, 0, 0, 0, 1),\n"
            "(900, 8, 1, 1, 5001, 700, 10, 0, 0, 0, 1);\n") in sql
    # The route column is added before the DELETE and the INSERT that name it.
    assert sql.index("AND TABLE_NAME = 'bot_dungeon_route_pull' AND COLUMN_NAME = 'route'") < sql.index(
        "DELETE FROM `bot_dungeon_route_pull`")

    compiled, problems, _r = online(tmp_path, world=world, text=NAMED)
    assert not problems, problems.items
    steps = cdg.render(compiled, False)
    assert "(900, 0, 11, 0, 5001, 700),\n(900, 0, 11, 1, 5002, 701),\n(900, 1, 1010, 0, 5002, 701)," in steps
    assert "INSERT INTO bot_dungeon_lust (map_id,difficulty_id,route,pull,comment) VALUES (900,8,1,1,'blood lust');" in steps
    for table in ("bot_dungeon_lust", "bot_dungeon_pull_chain"):
        assert f"ALTER TABLE `{table}` ADD COLUMN `route`" in steps


@pytest.mark.parametrize("old, new, fragment", [
    ("blood tank 250", "blood tank 999", "999 is not a tank specialization id"),
    ("blood tank 250", "blood tank 251", "251 is not a tank specialization id"),
    ("named_route 1 blood", "named_route 0 blood", "expected `named_route"),
    ("named_route 1 blood", "named_route 1 auto", "expected `named_route"),
    ("named_route 1 blood", "named_route 1 " + "b" * 33, "a route name is at most 32 characters"),
    ("pull 11 spawn", "named_route 2 blood tank 73\npull 11 spawn", "is already given on line"),
    ("pull 11 spawn", "named_route 1 other tank 73\npull 11 spawn", "is already given on line"),
    ("pull 11 spawn", "named_route 2 other tank 250\npull 11 spawn", "is already given on line"),
    ("pull 11 spawn", "named_route 2 other tank 73\npull 11 spawn", "has no `route keystone/other` line"),
    ("of blood", "of frost", "no `named_route ID frost ...` line above"),
    ("route keystone/blood 1", "route keystone/ 1", "no `named_route ID  ...` line above"),
    ("route keystone/blood 1", "route mythic/blood 1", "a named route is a keystone route"),
    ("lust route blood/1", "lust route /1", "no `named_route ID  ...` line above"),
    ("lust route blood/1", "lust route blood/2", "is not a `route keystone/blood 2` line"),
])
def test_named_route_refusals(old, new, fragment):
    problems = refusal(NAMED.replace(old, new, 1))
    assert any(fragment in p[2] for p in problems), problems


# -- the `passage` line ------------------------------------------------------------------------------------------


# The hand-written migrations of the Den's passages, in the order the updater applies them.
HAND_WRITTEN = os.path.join(HERE, "fixtures", "passage")
PASSAGE_COLUMNS = {
    "bot_dungeon_passage": "before_pull, comment, calm_s DEFAULT 0",
    "bot_dungeon_passage_point": "ordinal, x, y, z, jump",
    "bot_dungeon_passage_spawn": "spawn_id",
    "bot_dungeon_passage_means": "ordinal, means, spell_id, hold_spawn, turn_spell DEFAULT 0, turn_x DEFAULT 0, "
                                 "turn_y DEFAULT 0, turn_z DEFAULT 0",
}


def passage_rows(*scripts):
    """table -> the sorted Den rows after the scripts' INSERT, UPDATE and DELETE statements on the passage tables."""
    db = sqlite3.connect(":memory:")
    for table, columns in PASSAGE_COLUMNS.items():
        db.execute(f"CREATE TABLE {table} (map_id, difficulty_id, route, passage, {columns})")
    for script in scripts:
        statement = ""
        for line in script.splitlines(keepends=True):
            if not statement and (not line.strip() or line.startswith("--")):
                continue
            statement += line
            if sqlite3.complete_statement(statement):
                if re.match(r"(INSERT INTO|UPDATE|DELETE FROM) `bot_dungeon_passage", statement):
                    db.execute(statement)
                statement = ""
    return {t: sorted(db.execute(f"SELECT * FROM {t} WHERE map_id = 2825")) for t in PASSAGE_COLUMNS}


def test_den_passage_rows_equal_the_hand_written_rows():
    hand = passage_rows(*(open(os.path.join(HAND_WRITTEN, n), encoding="utf-8").read()
                          for n in sorted(os.listdir(HAND_WRITTEN))))
    args = types.SimpleNamespace(offline=True, engine=None)
    problems = cdg.Problems()
    _guides, sql = cdg.compile_encounters(os.path.join(REPO, "dungeon_guides"), args, problems)
    assert not problems, problems.items
    compiled = passage_rows(sql)
    assert [len(hand[t]) for t in PASSAGE_COLUMNS] == [2, 12, 8, 3]
    # The guide ends the causeway passage farther from the pack that sleeps there than the hand-written row does.
    hand["bot_dungeon_passage_point"] = sorted(
        tuple({4835: 4833.5, -4861.5: -4857.5}.get(v, v) for v in row) for row in hand["bot_dungeon_passage_point"])
    assert {t: [row for row in rows if row[2] == 1] for t, rows in compiled.items()} == hand
    # Route wide opens the same two ways, each before its own pull.
    assert [len([row for row in compiled[t] if row[2] == 2]) for t in PASSAGE_COLUMNS] == [2, 12, 8, 3]
    assert sql.index("COLUMN_NAME = 'turn_spell'") < sql.index("DELETE FROM `bot_dungeon_passage_means`")


PASSAGES = SMALL.replace("kill 10 ", "route keystone 1 spawn 5001 | a\nkill 10 ", 1)
PASSAGE = "passage keystone 1 before 1 spawn 5002,5003 way 1 2 3 jump 4 5 6 by walk by hold 5003 by conceal 7 turn 8 at 1 2 3 | c\n"


def test_passage_line_parses_every_field():
    guide, problems = parse(PASSAGES + PASSAGE)
    assert not problems, problems
    p = guide.passages[0]
    assert (p.difficulty, p.route, p.id, p.before_pull, p.spawns, p.comment) == (8, 0, 1, 1, [5002, 5003], "c")
    assert p.way == [(1, 2, 3, 0), (4, 5, 6, 1)]
    assert p.means == [("walk", 0, 0, 0, (0, 0, 0)), ("hold", 0, 5003, 0, (0, 0, 0)), ("conceal", 7, 0, 8, (1, 2, 3))]


@pytest.mark.parametrize("old, new, fragment", [
    ("before 1 spawn", "after 1 spawn", "expected `passage"),
    ("keystone 1 before", "keystone 0 before", "a passage id starts at 1"),
    ("before 1 spawn", "before 0 spawn", "its number starts at 1"),
    ("before 1 spawn", "before 2 spawn", "not a `route keystone 2` line"),
    ("keystone 1 before", "keystone/frost 1 before", "no `named_route ID frost"),
    ("spawn 5002,5003 ", "spawn ", "names the spawns"),
    ("5002,5003", "5003,5003", "listed twice"),
    (" jump 4 5 6", "", "at least two points"),
    ("jump 4 5 6 by walk by hold 5003 by conceal 7 turn 8 at 1 2 3", "jump 4 5", "`jump` needs X Y Z"),
    ("jump 4 5 6", "jump 4 x 6", "y must be a number"),
    ("by walk", "by fly", "unknown means 'fly'"),
    ("by walk", "walk", "expected `passage"),
    ("by conceal 7 turn 8 at 1 2 3", "by conceal", "`by conceal` needs the spell"),
    ("conceal 7", "conceal 0", "`by conceal` needs the spell"),
    ("by hold 5003", "by hold 0", "`by hold` needs the spawn"),
    ("by hold 5003", "by hold 9", "not a spawn of the passage"),
    ("turn 8 at", "turn 0 at", "`turn` needs a spell"),
    ("turn 8 at 1 2 3", "turn 8 1 2 3", "expected `turn SPELL at X Y Z`"),
])
def test_passage_refusals_name_their_line(old, new, fragment):
    assert old in PASSAGE
    problems = refusal(PASSAGES + PASSAGE.replace(old, new, 1))
    assert any(p[1] == 16 and fragment in p[2] for p in problems), problems


def test_passage_id_given_twice_refuses():
    problems = refusal(PASSAGES + PASSAGE + PASSAGE)
    assert any(p[1] == 17 and "already given on line 16" in p[2] for p in problems), problems


def test_passage_world_checks(tmp_path):
    world = json.loads(json.dumps(WORLD))
    world["pulls"] = {"5001": 700, "5002": 701}
    _sql, problems = route_online(tmp_path, world, PASSAGES + PASSAGE)
    messages = [p[2] for p in problems if p[1] == 16]
    assert "passage spawn 5003 is not a creature spawn on map 900" in messages


def test_two_routes_of_one_specialization_carry_their_seconds():
    text = NAMED.replace("named_route 1 blood tank 250 |", "named_route 1 blood tank 250 seconds 2019 |").replace(
        "pull 11 spawn", "named_route 2 wide tank 250 seconds 1934 | another\nroute keystone/wide 1 spawn 100\npull 11 spawn", 1)
    guide, problems = parse(text)
    assert not problems, problems
    assert [(r.name, r.tank_spec, r.seconds) for r in guide.named_routes] == [("blood", 250, 2019), ("wide", 250, 1934)]


def test_a_second_route_of_a_specialization_needs_seconds():
    _, problems = parse(NAMED.replace("pull 11 spawn", "named_route 2 wide tank 250 | another\npull 11 spawn", 1))
    assert any("needs `seconds N`" in str(p) for p in problems)


# -- corridor and avoid lines ---------------------------------------------------------------------------------

CORRIDORS = NAMED.replace("route keystone/blood 1 spawn 5002,5001 | blood first\n",
                          "route keystone/blood 1 spawn 5002,5001 | blood first\nroute keystone/blood 2 spawn 5003 | blood second\n") + """\
corridor keystone/blood 1 to 0 0 0 5 4
corridor keystone/blood 1 to 1 20 0 5 4.5
corridor keystone/blood 1 drag 0 20 0 5 3
corridor keystone/blood 1 stand 0 20 15 5 6
corridor keystone/blood 2 to 0 20 15 5 3
corridor keystone/blood 2 stand 0 45 15 5 5
avoid keystone/blood 21.5 spawn 5010,5011 | 3 logs leave it alone
"""
SPOTS = {5001: (700, 10, 0, 5), 5002: (701, 20, 0, 5), 5003: (702, 60, 15, 5), 5010: (703, 0, 60, 5), 5011: (703, 3, 60, 5)}
CORRIDOR_DB = '''\
import re, sys
want = re.search(r"guid IN \\(([\\d,]+)\\)", sys.argv[-1])[1].split(",")
for line in open(__file__ + ".tsv"):
    if line.split("\\t")[0] in want:
        print(line, end="")
'''


def corridor_run(tmp_path, *more, text=CORRIDORS, spots=SPOTS):
    """The command itself on one guide: (exit code, the file written or None)."""
    (tmp_path / "guides").mkdir(exist_ok=True)
    (tmp_path / "guides" / "t.guide").write_text(text)
    script, out = tmp_path / "db.py", tmp_path / "corridor.sql"
    script.write_text(CORRIDOR_DB)
    (tmp_path / "db.py.tsv").write_text("".join("\t".join(map(str, (g, *s))) + "\n" for g, s in spots.items()))
    code = cdg.main(["--corridor", "--dir", str(tmp_path / "guides"), "--db", f"{sys.executable} {script}", "--out", str(out), *more])
    return code, out.read_text() if out.exists() else None


def test_corridor_rows_of_the_two_tables(tmp_path):
    code, sql = corridor_run(tmp_path, "--write")
    assert code == 0
    assert "DELETE FROM `bot_dungeon_corridor` WHERE `map_id` = 900;\nDELETE FROM `bot_dungeon_avoid` WHERE `map_id` = 900;\n" in sql
    db = sqlite3.connect(":memory:")
    db.executescript("create table bot_dungeon_corridor (map_id, route_id, pull, kind, idx, x, y, z, half_width, primary key (map_id, route_id, pull, kind, idx));"
                     "create table bot_dungeon_avoid (map_id, route_id, spawn_id, keep_yd, primary key (map_id, route_id, spawn_id));"
                     "insert into bot_dungeon_avoid values (900, 1, 1, 1), (901, 1, 1, 1);")
    for _ in range(2):      # safe to run again
        db.executescript(sql)
    assert db.execute("select * from bot_dungeon_corridor order by rowid").fetchall() == [
        (900, 1, 1, "to", 0, 0, 0, 5, 4), (900, 1, 1, "to", 1, 20, 0, 5, 4.5), (900, 1, 1, "drag", 0, 20, 0, 5, 3), (900, 1, 1, "stand", 0, 20, 15, 5, 6),
        (900, 1, 2, "to", 0, 20, 15, 5, 3), (900, 1, 2, "stand", 0, 45, 15, 5, 5)]
    assert db.execute("select * from bot_dungeon_avoid order by map_id, spawn_id").fetchall() == [
        (900, 1, 5010, 21.5), (900, 1, 5011, 21.5), (901, 1, 1, 1)]
    assert corridor_run(tmp_path, "--check")[0] == 0


@pytest.mark.parametrize("old, new, line, fragment", [
    ("corridor keystone/blood 1 to 0 0 0 5 4\n", "corridor keystone/blood 9 to 0 0 0 5 4\n", "corridor keystone/blood 9", "is not a `route keystone/blood 9` line"),
    ("1 to 1 20 0 5 4.5", "1 to 1 31 0 5 4.5", "corridor keystone/blood 1 to 1", "31 yd from the one before it"),
    ("1 to 1 20 0", "1 to 2 20 0", "corridor keystone/blood 1 to 2", "has no point 1"),
    ("1 to 1 20 0", "1 to 0 20 0", "corridor keystone/blood 1 to 0 20", "already given on line"),
    ("1 to 1 20 0", "1 round 1 20 0", "corridor keystone/blood 1 round", "one of to, drag, stand"),
    ("keystone/blood 1 to 1 20", "keystone/none 1 to 1 20", "corridor keystone/none", "none"),
    ("corridor keystone/blood 2 stand 0 45 15 5 5\n", "", "corridor keystone/blood 2 to 0", "has no stand"),
    ("21.5 spawn 5010", "0 spawn 5010", "avoid", "over 0"),
    ("spawn 5010,5011", "spawn 5010,5003", "avoid", "is on route pull 2"),
])
def test_corridor_refusals_name_their_line(old, new, line, fragment):
    assert old in CORRIDORS
    text = CORRIDORS.replace(old, new, 1)
    at = next(n for n, x in enumerate(text.splitlines(), 1) if x.startswith(line))
    problems = refusal(text)
    assert any(p[1] == at and fragment in p[2] for p in problems), problems


def test_corridor_past_a_later_pack_refuses(tmp_path, capsys):
    code, sql = corridor_run(tmp_path, "--write", spots=SPOTS | {5003: (702, 33, 0, 5)})
    assert code == 1 and sql is None
    at = CORRIDORS.splitlines().index("corridor keystone/blood 1 to 1 20 0 5 4.5") + 1
    said = "".join(capsys.readouterr())
    assert f":{at}: " in said and "passes 13 yd from spawn 5003 of the later route pull 2" in said


def test_corridor_of_one_gather_may_pass_its_own_packs(tmp_path):
    text = CORRIDORS.replace("2 stand 0 45 15", "2 stand 0 20 15")
    assert corridor_run(tmp_path, "--write", text=text, spots=SPOTS | {5003: (702, 33, 0, 5)})[0] == 0


def test_avoided_spawn_off_the_map_refuses(tmp_path, capsys):
    assert corridor_run(tmp_path, "--write", spots={g: s for g, s in SPOTS.items() if g != 5011})[0] == 1
    assert "avoided spawn 5011 is not a creature spawn on map 900" in "".join(capsys.readouterr())


def test_the_den_file_has_a_corridor_for_every_pull_of_its_blood_route():
    guide, problems = parse(open(DEN, encoding="utf-8").read(), DEN)
    assert not problems
    route = next(r.id for r in guide.named_routes if r.name == "blood")
    assert {c.pull for c in guide.corridor if c.kind == "stand" and c.route == route} == {r.number for r in guide.routes if r.route == route and r.difficulty == 8}
    assert guide.avoids


# -- burst lines ------------------------------------------------------------------------------------------------

BURSTS = SMALL.replace("kill 10 ", "named_route 1 blood tank 250 | r\nroute keystone/blood 4 spawn 5001 | a\nkill 10 ", 1) + (
    "burst route blood/4 +3 spec 250 | potion@0.0, 49028@0.4, trinket@0.4  # log 40.0 s; 49028 Dancing Rune Weapon\n"
    "burst route blood/4 +3 spec 262 | haste@1.5\n"
    "burst boss blood/11 +0 spec 250 | 49028@2.1  # log 100.0 s; 49028 Dancing Rune Weapon\n")


def burst_compile(tmp_path, text=BURSTS, cooldown=60, charges=1, known=True, offline=False):
    (tmp_path / "t.guide").write_text(text)
    problems = cdg.Problems()
    spell = cdg.burst_spells.Spell("Dancing Rune Weapon", cooldown, charges, set(), set(), False, False)
    guides, sql, warnings = cdg.compile_bursts(str(tmp_path), types.SimpleNamespace(offline=offline, dbc="x"), problems,
                                               lambda _dbc, ids: {i: spell for i in ids} if known else {})
    return sql, warnings, problems.items


def test_burst_rows_number_windows_in_file_order_and_delete_the_map_first(tmp_path):
    sql, warnings, problems = burst_compile(tmp_path)
    assert not problems and not warnings
    lines = sql.splitlines()
    assert lines[2] == "DELETE FROM `bot_dungeon_burst` WHERE `map_id` = 900;"
    assert lines[3] == ("INSERT INTO `bot_dungeon_burst` (`map_id`, `route`, `window`, `anchor`, `anchor_id`, `anchor_s`, `spec`, "
                        "`step`, `action`, `spell`, `offset_ms`) VALUES")
    assert [l.rstrip(",;") for l in lines[4:]] == [
        "(900, 1, 1, 0, 4, 3, 250, 1, 1, 0, 0)", "(900, 1, 1, 0, 4, 3, 250, 2, 0, 49028, 400)",
        "(900, 1, 1, 0, 4, 3, 250, 3, 2, 0, 400)", "(900, 1, 1, 0, 4, 3, 262, 1, 3, 0, 1500)",
        "(900, 1, 2, 1, 11, 0, 250, 1, 0, 49028, 2100)"]


def test_a_guide_without_burst_lines_still_deletes_its_rows(tmp_path):
    sql, _, problems = burst_compile(tmp_path, SMALL)
    assert not problems and "DELETE FROM `bot_dungeon_burst` WHERE `map_id` = 900;" in sql and "INSERT" not in sql


def test_burst_warns_of_a_spell_again_before_its_cooldown(tmp_path):
    _, warnings, problems = burst_compile(tmp_path, cooldown=60)
    assert not problems and not warnings
    _, warnings, _ = burst_compile(tmp_path, cooldown=120)
    assert len(warnings) == 1 and "62 s after 40 s" in warnings[0][2]
    assert not burst_compile(tmp_path, cooldown=120, charges=2)[1]


def test_burst_refuses_a_spell_the_client_data_does_not_have(tmp_path):
    sql, _, problems = burst_compile(tmp_path, known=False)
    assert sql is None and "spell 49028 is not in the client data" in problems[0][2]


@pytest.mark.parametrize("line, fragment", [
    ("burst route blood/9 +0 spec 250 | haste@0", "burst route pull 9 is not a `route keystone/blood 9` line"),
    ("burst route 4 +0 spec 250 | haste@0", "burst route pull 4 is not a `route keystone 4` line"),
    ("burst boss blood/99 +0 spec 250 | haste@0", "burst boss 99 is not the entry of a `kill` line"),
    ("burst route blood/4 +0 spec 999 | haste@0", "unknown specialization id 999"),
    ("burst route blood/4 +0 spec 250 | drums@0", "an action is potion@S"),
    ("burst route blood/4 +0 spec 250 | haste@2, potion@1", "in the order of the casts"),
    ("burst route blood/4 0 spec 250 | haste@0", "expected `burst route"),
    ("burst route blood/4 +3 spec 262 | haste@0", "already has a line for this window"),
])
def test_burst_refusals(line, fragment):
    problems = refusal(BURSTS + line + "\n")
    assert any(fragment in p[2] for p in problems), problems


GUARDS = BURSTS + (
    "guard route blood/4 +-6 spec 250 | 55233@0.0, healthpot@3.0  # log 31.0 s; 55233 Vampiric Blood\n"
    "guard route blood/4 +-6 spec 65 | 6940@1.4>250, healthstone@2.0\n"
    "guard boss blood/11 +0 spec 65 | 498@2.1  # log 100.0 s; 498 Divine Protection\n")


def test_guard_rows_have_signed_anchors_and_the_member_a_spell_is_cast_on(tmp_path):
    (tmp_path / "t.guide").write_text(GUARDS)
    problems = cdg.Problems()
    spell = cdg.burst_spells.Spell("n", 60, 1, set(), set(), False, False)
    _, sql, warnings = cdg.compile_bursts(str(tmp_path), types.SimpleNamespace(offline=False, dbc="x"), problems,
                                          lambda _dbc, ids: {i: spell for i in ids}, "guard")
    assert not problems and not warnings
    lines = sql.splitlines()
    assert "--guard" in lines[0] and "bot_dungeon_burst" not in sql
    assert lines[2] == "DELETE FROM `bot_dungeon_guard` WHERE `map_id` = 900;"
    assert lines[3] == ("INSERT INTO `bot_dungeon_guard` (`map_id`, `route`, `window`, `anchor`, `anchor_id`, `anchor_ms`, `spec`, "
                        "`step`, `action`, `spell`, `target_spec`, `offset_ms`) VALUES")
    assert [l.rstrip(",;") for l in lines[4:]] == [
        "(900, 1, 1, 0, 4, -6000, 250, 1, 0, 55233, 0, 0)", "(900, 1, 1, 0, 4, -6000, 250, 2, 1, 0, 0, 3000)",
        "(900, 1, 1, 0, 4, -6000, 65, 1, 0, 6940, 250, 1400)", "(900, 1, 1, 0, 4, -6000, 65, 2, 2, 0, 0, 2000)",
        "(900, 1, 2, 1, 11, 0, 65, 1, 0, 498, 0, 2100)"]


@pytest.mark.parametrize("line, fragment", [
    ("guard route blood/9 +0 spec 250 | 1@0", "guard route pull 9 is not a `route keystone/blood 9` line"),
    ("guard boss blood/99 +0 spec 250 | 1@0", "guard boss 99 is not the entry of a `kill` line"),
    ("guard route blood/4 +-601 spec 250 | 1@0", "the seconds after the anchor are -600..3600"),
    ("guard route blood/4 +0 spec 250 | potion@0", "an action is healthpot@S, healthstone@S or SPELL@S"),
    ("guard route blood/4 +0 spec 250 | 1@0>999", "cast on a member's specialization id"),
    ("guard route blood/4 +0 spec 250 | healthpot@0>65", "cast on a member's specialization id"),
    ("guard route blood/4 +-6 spec 65 | 1@0", "already has a line for this window"),
    ("burst route blood/4 +-6 spec 250 | haste@0", "the seconds after the anchor are 0..3600"),
    ("burst route blood/4 +0 spec 250 | 1@0>65", "offset must be a number"),
])
def test_guard_refusals(line, fragment):
    problems = refusal(GUARDS + line + "\n")
    assert any(fragment in p[2] for p in problems), problems


def test_guard_and_burst_write_different_files():
    with pytest.raises(SystemExit, match="run them apart"):
        cdg.main(["--guard", "--burst"])


STRIKES = BURSTS + (
    "strike route blood/4-4 spec 71 | 241814 28.5 dead, 241808 24.5  # log 44.5 s; Earthwhisper Tender 16 of 16\n"
    "strike route blood/4-4 spec 262 | 241813 57.2\n")


def test_strike_rows_are_the_steps_of_each_member(tmp_path):
    (tmp_path / "t.guide").write_text(STRIKES)
    out = tmp_path / "out.sql"
    assert cdg.main(["--strike", "--offline", "--write", "--quiet", "--dir", str(tmp_path), "--out", str(out)]) == 0
    lines = out.read_text().splitlines()
    assert "--strike" in lines[0]
    assert lines[2] == "DELETE FROM `bot_dungeon_strike` WHERE `map_id` = 900;"
    assert [x.rstrip(",;") for x in lines[4:]] == [
        "(900, 1, 4, 4, 71, 1, 241814, 28500, 1)", "(900, 1, 4, 4, 71, 2, 241808, 24500, 0)", "(900, 1, 4, 4, 262, 1, 241813, 57200, 0)"]


@pytest.mark.parametrize("line, fragment", [
    ("strike route blood/9-9 spec 71 | 1 5", "strike route pull 9 is not a `route keystone/blood 9` line"),
    ("strike route blood/4-3 spec 250 | 1 5", "last pull 3 comes before its first 4"),
    ("strike route blood/4 spec 250 | 1 5", "expected `strike route"),
    ("strike route blood/4-4 spec 999 | 1 5", "unknown specialization id 999"),
    ("strike route blood/4-4 spec 250 | 1@5", "a step is ENTRY SECONDS"),
    ("strike route blood/4-4 spec 250 | 1 5 alive", "a step is ENTRY SECONDS"),
    ("strike route blood/4-4 spec 250 | 1 0", "a creature entry and 0..600 s"),
    ("strike route blood/4-4 spec 250 | 1 5, 1 6", "two steps in a row on 1 are one"),
    ("strike route blood/4-4 spec 71 | 1 5", "already has a strike line for a pull of 4-4"),
])
def test_strike_refusals(line, fragment):
    problems = refusal(STRIKES + line + "\n")
    assert any(fragment in p[2] for p in problems), problems


def test_the_den_file_has_a_given_route_and_its_corridor_for_every_logged_party():
    guide, problems = parse(open(DEN, encoding="utf-8").read(), DEN)
    assert not problems
    given = [r for r in guide.named_routes if not r.tank_spec]
    assert given
    for route in given:
        pulls = [r for r in guide.routes if r.route == route.id]
        numbers = [r.number for r in pulls]
        assert pulls and numbers == sorted(set(numbers))
        assert {c.pull for c in guide.corridor if c.kind == "stand" and c.route == route.id} == {r.number for r in pulls}
        assert len({sp for r in pulls for sp in r.spawns}) == sum(len(r.spawns) for r in pulls)


GIVEN = (SMALL.replace("kill 10 ", "named_route 3 log-a given | a logged party\nnamed_route 4 log-b given | another\n"
                                   "route keystone/log-a 1 spawn 5001 | first\nroute keystone/log-b 1 spawn 5002 | first\nkill 10 ", 1))


def test_a_given_route_names_no_tank_specialization():
    guide, problems = parse(GIVEN)
    assert not problems
    assert [(r.id, r.name, r.tank_spec, r.seconds) for r in guide.named_routes] == [(3, "log-a", 0, 0), (4, "log-b", 0, 0)]


@pytest.mark.parametrize("line", ["named_route 3 log-a given seconds 5 | x", "named_route 3 log-a tank 0 | x", "named_route 3 log-a | x"])
def test_a_named_route_is_given_or_has_a_tank_specialization(line):
    _guide, problems = parse(GIVEN.replace("named_route 3 log-a given | a logged party", line))
    assert problems


def test_the_pulls_carried_into_one_boss_do_not_sleep_beside_each_other():
    text = SMALL.replace("kill 10 ", "route keystone 1 spawn 5001 into 10 | a\nroute keystone 2 spawn 5002 into 10 | b\nroute keystone 3 spawn 5003 | c\nkill 10 ", 1)
    guide, problems = parse(text)
    assert not problems
    assert cdg.sleeping_later(guide, 0, 1) == {5003: 3}


# -- the `stand chain` line --------------------------------------------------------------------------------------


def test_a_stand_of_the_tank_may_have_a_place(tmp_path):
    text = PULLS + "stand chain 11 tank 10.5 -20 30.25 | the log's place\nstand chain 12 party 1 2 3 tag 5003 | the party waits\n"
    guide, problems = parse(text)
    assert not problems, problems
    assert [(s.chain, s.kind, s.point, s.tags) for s in guide.chain_stands] == [(11, "tank", (10.5, -20.0, 30.25), []), (12, "party", (1.0, 2.0, 3.0), [5003])]
    guide, problems = parse(PULLS + "stand chain 11 tank | its last pack\n")
    assert not problems and guide.chain_stands[0].point == (0.0, 0.0, 0.0)


@pytest.mark.parametrize("head", ["tank 10.5 -20", "party", "party 1 2", "tank 1 2 3 tag 5001"])
def test_a_stand_with_a_part_of_a_place_is_refused(head):
    assert any("expected `stand chain" in m for _p, _l, m in refusal(PULLS + f"stand chain 11 {head} | x\n"))


# -- the phases of a route ------------------------------------------------------------------------------------

PHASED = SMALL + """route keystone 1 spawn 1,2
route keystone 2 spawn 3
pull 5 spawn 1,2 | a
stand chain 5 tank
phase keystone gather 5 "first" tank 1 2 3
phase keystone gather pulls 2 "second" tank 4 5 6
phase keystone boss 10 "one"
phase keystone boss 10 "shield" on health 40
phase keystone way "onwards"
"""


def test_phases_of_a_route_compile_nothing(tmp_path):
    guide, problems = parse(PHASED)
    assert not problems
    assert [(p.kind, p.name, p.chain, p.pulls, p.entry, p.on, p.value) for p in guide.phases] == [
        ("gather", "first", 5, (), 0, None, 0), ("gather", "second", 0, (2,), 0, None, 0), ("boss", "one", 0, (), 10, None, 0),
        ("boss_phase", "shield", 0, (), 10, "health", 40), ("way", "onwards", 0, (), 0, None, 0)]
    assert cdg.gather_point(guide, guide.phases[0]) == (1.0, 2.0, 3.0)
    sql = []
    for name, text in (("with", PHASED), ("without", "".join(x for x in PHASED.splitlines(True) if not x.startswith("phase")))):
        (tmp_path / name).mkdir()
        (tmp_path / name / "a.guide").write_text(text)
        sql.append([x for x in offline_sql(tmp_path / name).splitlines() if not x.startswith("--")])
    assert sql[0] == sql[1]


def test_the_radius_of_a_phase_is_in_its_row_and_0_without_one():
    guide, problems = parse(PHASED.replace("tank 4 5 6", "tank 4 5 6 radius 12.5 | wide").replace('"first" tank 1 2 3', '"first" tank 1 2 3 radius 6'))
    assert not problems
    assert [(p.name, p.point, p.radius) for p in guide.phases if p.kind == "gather"] == [("first", (1.0, 2.0, 3.0), 6.0), ("second", (4.0, 5.0, 6.0), 12.5)]
    for g, first, second in ((guide, "6", "12.5"), (parse(PHASED)[0], "0", "0")):
        sql = cdg.phase_sql([g])
        assert "`z`, `radius`, `begins_on`" in sql
        assert f"'first', 5, '', 0, 1, 2, 3, {first}, 0, 0)" in sql
        assert f"'second', 0, '2', 0, 4, 5, 6, {second}, 0, 0)" in sql


@pytest.mark.parametrize("old, new, what", [
    ("tank 4 5 6", "tank 4 5 6 radius 0", "above 0"),
    ("tank 4 5 6", "tank 4 5 6 radius nan", "above 0"),
    ("tank 4 5 6", "tank 4 5 6 radius", "expected `phase"),
    ('phase keystone gather 5 "first" tank 1 2 3\n', "", "pull 5 of keystone is named by no `phase` line"),
    (' "first" tank 1 2 3', ' "first"', "gather 'first' has no stand point"),
    ('gather 5 "first"', 'gather 6 "first"', "names no pull"),
    ("pulls 2", "pulls 9", "has no route pull 9"),
    ('boss 10 "one"', 'boss 12 "one"', "has no `kill` line"),
    ('phase keystone boss 10 "one"\n', "", "stands before the boss's own `phase` line"),
    ('"second"', '"first"', "already named"),
    ("on health 40", "on health 100", "1 to 99"),
    ("on health 40", "on death 40", "expected `phase"),
])
def test_phase_refusals(old, new, what):
    assert PHASED.count(old) == 1
    assert any(what in p[2] for p in refusal(PHASED.replace(old, new)))
