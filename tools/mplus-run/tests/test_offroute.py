"""Offline tests of offroute.py: made-up ways, samples and hits; and the section of a generated archive's report."""
import json
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from test_mplus_run import T0, TRASH, arc, build, creature, mr, run, typed_copy, world  # noqa: E402, F401
import offroute  # noqa: E402

GUIDE = """
corridor keystone 1 to 1 100 0 5 4
corridor keystone 1 to 0 0 0 5 4
corridor keystone 1 stand 0 100 10 5 8
corridor keystone/other 1 to 0 0 500 5 4
"""
CORRIDOR = offroute.Corridor(offroute.corridor_of(GUIDE, "default"))
HIT = arc.Damage


def woken(t=50.0, spawn=901, x=100.0, y=0.0, n=9):
    return offroute.Woken(t, spawn, 7, "Wolf", creature(n, 7), x, y)


def hit(t, target, guid=11, spell=5):
    d = dict.fromkeys(HIT._fields, 0) | dict(t=t, guid=guid, spell=spell, target=target)
    return HIT(**d)


def test_corridor_of_a_guide_route():
    assert offroute.corridor_of(GUIDE, "default") == [(1, [(100.0, 10.0, 8.0)]), (1, [(0.0, 0.0, 4.0), (100.0, 0.0, 4.0)])]
    assert offroute.corridor_of(GUIDE, "other") == [(1, [(0.0, 500.0, 4.0)])]
    assert CORRIDOR.inside(50, 3.9) and not CORRIDOR.inside(50, 4.1) and CORRIDOR.inside(100, 17)
    assert CORRIDOR.nearest(50, 20) == (20.0, 1)


def test_walk_outside_the_corridor():
    line = [(float(t), 5.0 * t, 0.0 if t < 10 or t > 14 else 12.0) for t in range(20)]
    got = offroute.walk_rows(line, CORRIDOR, [])
    s, = got["stretches"]
    assert (s["from"], s["to"], s["pull"], s["yd"]) == (9.0, 14.0, 1, 12.0)
    assert 0 < got["share"] == got["outside_share"] < 1 and abs(got["outside"] - s["walked"]) < 1e-9     # without a log the corridor decides
    assert offroute.walk_rows(line, CORRIDOR, [(9, 15)])["stretches"] == []     # a boss fight or a death says nothing
    assert offroute.walk_rows([(0.0, 0.0, 90.0), (1.0, 0.0, 85.0)], CORRIDOR, [])["share"] is None     # never on the route
    still = [(float(t), 50.0, 30.0) for t in range(9)]
    assert offroute.walk_rows([(-1.0, 0.0, 0.0), *still], CORRIDOR, [])["walked"] == 0


def test_what_woke_a_pack():
    at = lambda **where: lambda t: {11: where.get("tank", (300.0, 0.0)), 12: where.get("healer", (300.0, 0.0))}
    row = lambda near, damage=(), area=(), patrols=(): offroute.wake_rows([woken()], near, list(damage), list(area), set(patrols))[0]
    near = row(at(tank=(100.0, 15.0)))
    assert (near["why"], near["member"], near["yards"][11]) == ("near", 11, 15.0)
    assert row(at(tank=(100.0, 15.0)), patrols=[901])["why"] == "patrol"
    assert row(at())["why"] == "unknown"
    dragged = creature(1, 1)
    struck = row(at(tank=(100.0, 15.0)), [hit(45, dragged), hit(49.9, dragged, 12, 77), hit(49.9, creature(9, 7), 12, 77)])
    assert (struck["why"], struck["member"], struck["spell"], struck["beside"]) == ("hit", 12, 77, 1)
    assert row(at(), area=[(50.1, 12, 88, 901)])["spell"] == 88
    assert row(at(), area=[(50.1, 12, 88, 555)])["why"] == "unknown"
    pulled = lambda t, spawn: offroute.wake_rows([woken()], at(tank=(100.0, 15.0)), [hit(49.9, dragged, 12, 77)], [], set(), [(t, spawn)])[0]["why"]
    assert (pulled(45, 901), pulled(45, 555), pulled(55, 901), pulled(-20, 901)) == ("pulled", "near", "near", "near")
    assert row(at(), [hit(55, creature(9, 7))])["why"] == "unknown"


def test_creatures_woken_together_are_one_pack():
    rows = offroute.wake_rows([woken(), woken(50.5, 902, 105, 0, 10), woken(50.6, 903, 200, 0, 11), woken(80, 904, n=12)], lambda t: {}, [], [], set())
    assert [r["spawns"] for r in rows] == [[901, 902], [903], [904]]


def add_pack(world, name="set.sqlite"):
    """The party walks up to a pack on no pull at 40 s in the first key."""
    con = sqlite3.connect(world / name)
    con.execute("insert into event (run_id, t, guid, subsystem, feature, type, by, payload) values (1,?,11,'Group','pull','engaged','',?)",
                (T0 + 41000, json.dumps(dict(group="G1", instance_id=1, guid=creature(8, TRASH), spawn_id=888, entry=TRASH, name="Sleeper", x=200.0, y=12.0))))
    con.commit()
    con.close()
    with open(world / "test.guide", "a") as f:
        f.write(GUIDE)


def test_report_section(world):  # noqa: F811
    add_pack(world)
    typed_copy(world / "set.sqlite", world / "typed.sqlite")
    con = sqlite3.connect(world / "typed.sqlite")
    con.executescript("alter table creature_combat add column unit integer; alter table creature_combat add column begin_x real;"
                      "alter table creature_combat add column begin_y real;")
    con.execute("insert into unit values (999,?,0,?,'Sleeper')", (creature(8, TRASH), TRASH))
    con.execute("insert into creature_combat (run_id, instance_id, begin_ms, unit, begin_x, begin_y) values (1,1,?,999,200,14)", (T0 + 40000,))
    con.executemany("insert into member_sample values (1,?,11,?,0)", [(T0 + s * 500, min(s * 250, 20000)) for s in range(140)])
    con.commit()
    con.close()
    doc = build(world, name="typed.sqlite")
    off = next(k for k in doc["sets"]["typed"]["keys"] if k["level"] == 10)["off_route"]
    assert [(w["t"], w["spawns"], w["why"], list(w["yards"].values())) for w in off["wakes"]] == [(40.0, [888], "near", [14.0])]
    assert abs(off["walk"]["share"] - .48) < .03     # the corridor ends at (100, 0) of a way of 200 yd
    r = run("report", world / "typed.sqlite", "--dungeon", "test-halls", "--no-compare", "--out", world / "out")
    assert r.exit_code == 0, r.output
    text = (world / "out/report.md").read_text()
    assert "## Off the route, +10" in text and "| Sleeper | 888 | DeathKnight-Blood 14 | the DeathKnight-Blood within its aggro radius |" in text


def test_an_archive_without_samples_still_reports(world):  # noqa: F811
    add_pack(world)
    off = build(world)["sets"]["set"]["keys"][0]["off_route"]
    assert off["walk"]["walked"] > 0 and off["wakes"][0]["why"] == "unknown" and off["wakes"][0]["yards"] == {}


def test_a_guide_without_a_corridor(world):  # noqa: F811
    assert build(world)["sets"]["set"]["keys"][0]["off_route"]["walk"] is None


def straight(y, x0=0, x1=100, step=5):
    return [(float(x), float(y)) for x in range(x0, x1 + 1, step)]


def walk(y, x0=0, x1=100):
    return [(float(i), float(x), float(y)) for i, x in enumerate(range(x0, x1 + 1, 5))]


def test_a_step_near_another_logs_way_is_not_off_the_route():
    ways = offroute.Ways({"a": [straight(0)], "b": [straight(30)]}, CORRIDOR)
    start = [(-2.0, 0.0, 0.0), (-1.0, 5.0, 0.0)]
    near = offroute.walk_rows(start + walk(38), CORRIDOR, [], ways)
    assert near["off"] == 0 and near["share"] == 0 and near["outside_share"] > .9 and near["stretches"] == []
    far = offroute.walk_rows(start + walk(42), CORRIDOR, [], ways)
    assert far["off"] == far["outside"] > 90 and len(far["stretches"]) == 1


def test_the_corridors_own_log_is_off_by_the_other_logs_alone():
    others = offroute.Ways({"b": [straight(30)]})
    line = [(-3.0, 0.0, 30.0), (-2.0, 5.0, 30.0), *walk(0)]
    got = offroute.walk_rows(line, CORRIDOR, [], others, own=True)
    assert got["share"] > .9 and got["outside_share"] < .05     # its first step alone
    assert offroute.walk_rows(line, CORRIDOR, [], others)["share"] == 0


def test_a_line_no_log_recorded_is_left_out_of_both_shares():
    hole = [[(0.0, 0.0), (5.0, 0.0), (95.0, 0.0), (100.0, 0.0)]]
    line = walk(3)
    alone = offroute.walk_rows(line, CORRIDOR, [], offroute.Ways({"a": hole}, CORRIDOR))
    assert alone["unknown"] > 60 and abs(alone["unknown"] + alone["walked"] - 100) < 1e-9
    assert offroute.walk_rows(walk(20), CORRIDOR, [], offroute.Ways({"a": hole}, CORRIDOR))["unknown"] > 60     # beside it too
    known = offroute.Ways({"a": hole, "b": [straight(6)]}, CORRIDOR)     # another log walks along the line
    assert not known.blind and offroute.walk_rows(line, CORRIDOR, [], known)["unknown"] == 0


def test_a_hole_in_the_samples_is_no_gate():
    out = [(-1.0, 45.0, 0.0), (0.0, 50.0, 0.0), (1.0, 50.0, 7.0), (2.0, 50.0, 14.0)]
    assert offroute.walk_rows([*out, (12.0, 50.0, 80.0)], CORRIDOR, [])["outside"] == 14
    assert offroute.walk_rows([*out, (12.0, 50.0, 80.0)], CORRIDOR, [])["walked"] == 19
    assert offroute.walk_rows([*out, (2.5, 50.0, 80.0)], CORRIDOR, [])["outside"] == 0     # the way to a gate


class Log:
    """A Warcraft Logs fight of one tank walking at a y, 4 yd each half second, dead from 20 to 22 s, fighting the boss from 23 s on."""

    def __init__(self, y):
        self.record = dict(run_id=str(y))
        self.samples = [[t / 2, -float(y), min(2.0 * t, 100.0), 0, 0 if 40 <= t < 44 else 9, 9] for t in range(70)]

    def positions(self):
        return {"1.0": self.samples}

    players = staticmethod(lambda: {1: dict(role="tank")})
    by_role = staticmethod(lambda role: [1])
    owner = staticmethod(dict)
    master = staticmethod(lambda: ({8: dict(gameID=6001)}, {}))
    fs = staticmethod(lambda ts: ts / 1000)


def logged(world, monkeypatch):  # noqa: F811
    with open(world / "test.guide", "a") as f:
        f.write("# corridor of route keystone: mplus-ref corridor test-halls keystone 100 106 130 999 (the first is the reference)\n" + GUIDE)
    toml = world / "dungeons" / "test-halls.toml"
    toml.write_text('reference = "halls"\n' + toml.read_text())
    (world / "store" / "halls").mkdir(parents=True)
    for y in (0, 6, 30):
        (world / "store" / "halls" / f"{100 + y}.json").write_text("{}")
    read = []
    monkeypatch.setattr(mr.mpc, "runtime_root", lambda: world / "runtime")
    (world / "runtime/cache/warcraftlogs").mkdir(parents=True)
    monkeypatch.setattr(mr.mpc, "resolve_ref", lambda run, _: Log(int(run) - 100))
    monkeypatch.setattr(mr.mpc, "ref_damage_events", lambda *_: read.append(1) or [dict(type="damage", sourceID=1, targetID=8, timestamp=t) for t in (23000, 40000)])
    return read


def test_the_logs_are_measured_against_each_other_and_kept(world, monkeypatch):  # noqa: F811
    read = logged(world, monkeypatch)
    got = mr.route_logs(mr.dungeon("test-halls"), "default")
    assert got["reference"] == "100" and list(got["runs"]) == ["100", "106", "130"]
    a, b, c = got["runs"].values()
    assert (a["share"], a["outside_share"]) == (0, 0)      # 6 yd beside log 106
    assert b["share"] == 0 and b["outside_share"] > .9     # outside the half width of 4, near the reference
    assert c["walked"] == 0                                # never within reach of another way: no route was met
    assert 78 <= a["walked"] <= 84                         # of 100 yd, without 2 s of death and what is walked in the boss fight
    assert len(read) == 3 and mr.route_logs(mr.dungeon("test-halls"), "default") == got and len(read) == 3
    with open(world / "test.guide", "a") as f:
        f.write("# changed\n")
    mr.route_logs(mr.dungeon("test-halls"), "default")
    assert len(read) == 6


def test_the_report_shows_the_logs_beside_ours(world, monkeypatch):  # noqa: F811
    logged(world, monkeypatch)
    monkeypatch.setattr(mr.Dungeon, "own_log", lambda *_: None)
    doc = build(world)
    walk = next(k for k in doc["sets"]["set"]["keys"] if k["level"] == 10)["off_route"]["walk"]
    assert walk["share"] <= walk["outside_share"]
    assert "ways" not in doc["route_logs"]["default"] and any("999 of its corridor is not stored" in n for n in doc["notes"])
    r = run("report", world / "set.sqlite", "--dungeon", "test-halls", "--no-compare", "--out", world / "out")
    assert r.exit_code == 0, r.output
    text = (world / "out/report.md").read_text()
    assert "| log 100, the reference | 0 % | 0 % | 0 |" in text and "| 2 other logs |" not in text and "| 1 other logs |" not in text
    assert "| 1 other log | 0 % |" in text


def test_a_log_that_cannot_be_read_leaves_the_corridor_alone(world, monkeypatch):  # noqa: F811
    logged(world, monkeypatch)

    def fail(*_):
        raise mr.mpc.Fail("no cached page")
    monkeypatch.setattr(mr.mpc, "resolve_ref", fail)
    doc = build(world)
    assert doc["route_logs"] == {} and any("no cached page" in n for n in doc["notes"])
