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
    assert not problems.items, problems.items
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
        "DELETE FROM bot_guide_step WHERE source = 'native' AND instance_map = 2825;",
        "DELETE FROM bot_dungeon_guide WHERE instance_map = 2825;",
        "DELETE FROM bot_instance_route WHERE instance_map = 2825;",
        "DELETE FROM bot_nav_link WHERE map_id = 2825 AND kind = 'use';",
        "DELETE FROM bot_dungeon_gate WHERE map_id = 2825;"]
    steps = [l for l in lines if l.startswith("INSERT INTO bot_guide_step (")]
    assert len(steps) == 20
    ids = [int(re.search(r"VALUES \((\d+),'native'", l).group(1)) for l in steps]
    assert ids == list(range(1002825000, 1002825020))
    kills = [l for l in steps if ",'kill'," in l]
    assert len(kills) == 3
    assert ("VALUES (1002825001,'native','Den of Nalorakk','Both',NULL,NULL,1,'kill',NULL,NULL,NULL,NULL,241812,"
            "'The Hoardmonger',NULL,NULL,NULL,NULL,0,0,0,2825,1,4251.58,-5241.55,NULL,NULL,NULL,NULL,"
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
    assert paths[-1].endswith("VALUES (1002825014,8,2825,5016.0,-4846.0,2513);")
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
    assert not problems.items, problems.items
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


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
