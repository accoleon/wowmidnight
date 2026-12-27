# ruff: noqa: F811
"""Offline tests of `mplus-compare kills`: hand-made sides for the counting, and a generated Warcraft Logs cache, data file and bots-events database
for the reading and the command line."""
import json
import os
import subprocess
import sys

from test_byplace import BRUTE, CLI, CODE, CRITTER, START, make_db, make_log, mc, page  # noqa: F401  (mc is a fixture)

EFFIGY, SPIRIT, CALL, HUNGER = 600, 601, 70, 71
NAMES = {CALL: "Call Effigy", HUNGER: "Hunger", 72: "Call Effigy", 5: "Slam"}
TANK, DPS = "Warrior-Protection", "Warrior-Arms"


def unit(entry, first, died, by=None, at=None, own=None):
    return dict(entry=entry, ever=first, first=first, died=died, by=by or {3: 100}, at=at or {3: first}, own=own or {3: 200})


def side(units, log=True, label="a", **more):
    out = dict(label=label, log=log, level=10, members={3: dict(spec=DPS, role="dps"), 1: dict(spec=TANK, role="tank")}, units=units, begun=[], casts=[], summons={}, combat={},
               aims={}, dealt={}, places=[], notes=[], spells=NAMES if log else {}, names={EFFIGY: "Effigy"} if log else {}, twin=([label], 0))
    return out | more


def test_an_appearance_is_the_summon_else_the_summoners_cast(mc):
    known = {EFFIGY: {CALL}}
    log = side({"a": unit(EFFIGY, 12, 20), "b": unit(EFFIGY, 32, 40)}, summons={"a": (10, CALL)}, casts=[(10.0, SPIRIT, 72), (30, SPIRIT, 72), (33, SPIRIT, 72)])
    key = side({"c": unit(EFFIGY, 15, 21)}, log=False, casts=[(11, SPIRIT, CALL)])
    assert mc.kills.settle([log, key], known, NAMES.get) == {EFFIGY: [0]}      # the cast of another id with the spell's name
    assert [(u["appear"], u["how"]) for s in (log, key) for u in s["units"].values()] == [(10, "summon"), (30, "cast"), (11, "cast")]


def test_one_unknown_appearance_puts_the_entry_on_the_first_blow_on_both_sides(mc):
    log = side({"a": unit(EFFIGY, 12, 20)}, summons={"a": (10, CALL)})
    key = side({"c": unit(EFFIGY, 15, 21)}, log=False)
    mc.kills.settle([log, key], {EFFIGY: {CALL}}, NAMES.get)
    assert [(s["units"][k]["appear"], s["units"][k]["how"]) for s, k in ((log, "a"), (key, "c"))] == [(12, "summon"), (15, "~")]


def test_damage_counts_and_casts_that_name_it_do_not(mc):
    units = {"a": unit(EFFIGY, 10, 20, by={3: 900, 1: 100}, at={3: 11, 1: 13}, own={3: 1800, 1: 100}), "b": unit(EFFIGY, 30, None)}
    s = side(units, begun=[(12, EFFIGY, HUNGER), (32, EFFIGY, HUNGER)], casts=[(18, EFFIGY, HUNGER)])
    mc.kills.settle([s], {}, NAMES.get)
    x = mc.kills.creatures([s], [s], NAMES.get)[EFFIGY]["log"]
    assert (x["n"], x["killed"], x["life"], x["dps"], x["aims"]) == (2, 1, [10], [100], 0)
    assert x["begun"] == {"Hunger": 1} and x["finished"] == {"Hunger": .5}
    assert x["firsts"]["tank"] == [3] and x["firsts"]["dps"] == x["firsts"]["all"] == [1] and x["dealers"] == 1
    assert x["specs"] == {DPS: (1, 90, .9, .5), TANK: (1, 10, .1, 1)}


def test_the_weight_is_the_extra_seconds_and_the_extra_casts(mc):
    lives = lambda length, by: {i: unit(EFFIGY, 100 * i, 100 * i + length, by={3: by}) for i in range(1, 5)}  # noqa: E731
    log = side(lives(10, 1000), dealt={EFFIGY: {1: 400, HUNGER: 400}}, begun=[(1, EFFIGY, HUNGER)], casts=[(1, EFFIGY, HUNGER)] * 2)
    key = side(lives(15, 600), log=False, casts=[(1, EFFIGY, HUNGER)] * 6)
    mc.kills.settle([log, key], {}, NAMES.get)
    found = mc.kills.creatures([log], [key], NAMES.get)
    # 800 damage over 40 s of life is 20 a second, a finished cast 200; a life has 5 s and one cast more, four lives a key
    assert mc.kills.ranked(found) == [(4 * (5 * 20 + 1 * 200), EFFIGY, 5)]
    (spec, logged, ours), = mc.kills.behind(found[EFFIGY])
    assert (spec, logged[1], ours[1]) == (DPS, 100, 40)
    assert mc.kills.ranked(mc.kills.creatures([key], [log], NAMES.get)) == []      # ours live shorter


def test_kill_order_ranks_what_most_runs_hold(mc):
    def run(label, log, **died):
        ids = dict(a=CRITTER, b=BRUTE, c=EFFIGY)
        units = {k: unit(ids[k], 0, t + 50) | {"appear": 0} for k, t in died.items()}
        return side(units, log=log, label=label, places=[dict(place="hall", killed=[(ids[k], t, k) for k, t in died.items()])])
    logs = [run("1", True, a=5, b=20), run("2", True, a=7, b=22), run("3", True, a=6, b=21, c=1)]
    rows, runs = mc.kills.kill_order(logs, [run("4", False, a=30, b=19)], "hall")
    assert runs == [3, 1] and [(r["entry"], r["log_rank"], r["ours_rank"], r["apart"]) for r in rows] == [(CRITTER, 1, 2, 24), (BRUTE, 2, 1, -2), (EFFIGY, None, None, None)]
    assert rows[0]["log_life"] == [55, 57, 56]


def test_a_key_uploaded_twice_counts_once(mc):
    logs = [side({}, label=n, twin=t) for n, t in (("1", (["A", "B"], 100_000)), ("2", (["A", "B"], 101_000)), ("3", (["A", "B"], 200_000)))]
    kept, notes = mc.kills.one_log_a_fight(logs)
    assert [s["label"] for s in kept] == ["1", "3"] and notes == ["log 2 is the key of log 1 and is left out"]


def test_cells(mc):
    assert mc.kills.spread([1, 2, 3, 4, 5]) == "3.0 (2.0-4.0)" and mc.kills.spread([7]) == "7.0" and mc.kills.spread([]) == "-"


def test_reading_both_sides_and_the_command_line(mc, tmp_path):
    cache, db = make_log(tmp_path), make_db(tmp_path)
    ms = lambda t: START + int(t * 1000)  # noqa: E731
    events = lambda kind, side, v, more="": page(cache, len(list(cache.iterdir())) + 1, f'{{ reportData {{ report(code: "{CODE}") {{ events(dataType: {kind}, hostilityType: {side}, '  # noqa: E731
                                                 f'fightIDs: [1], startTime: {START - 8000}, endTime: {START + 200_000}{more}) {{ data }} }} }} }}',
                                                 {"reportData": {"report": {"events": {"data": v, "nextPageTimestamp": None}}}})
    events("Casts", "Enemies", [{"timestamp": ms(38), "type": "cast", "sourceID": 10, "abilityGameID": 102}])
    events("Deaths", "Enemies", [{"timestamp": ms(39.5), "type": "death", "targetID": 10}, {"timestamp": ms(59.5), "type": "death", "targetID": 11}])
    events("All", "Enemies", [{"timestamp": ms(37), "type": "summon", "sourceID": 10, "targetID": 11, "abilityGameID": 102}], ', filterExpression: "x"')
    logs, keys, known, notes = mc.kills.collect([str(db)], cache=cache)
    assert known == {BRUTE: {102}} and not notes
    log = {u["entry"]: u for u in logs[0]["units"].values()}
    assert (log[CRITTER]["first"], log[CRITTER]["died"], log[CRITTER]["by"], log[BRUTE]["died"]) == (10, 39.5, {3: 30_000}, 59.5)
    ours = {u["entry"]: u for u in keys[0]["units"].values()}
    assert ours[CRITTER]["by"] == {3: 29 * 500} and ours[CRITTER]["died"] is None      # the reflected blow is left out
    assert [p["place"] for p in logs[0]["places"]] == ["hall", "den"] and logs[0]["places"][0]["dps"] == 1000
    before = {p: p.read_bytes() for p in [db, *cache.iterdir()]}
    run = lambda *more: subprocess.run([sys.executable, str(CLI), "kills", "--ours", str(db), "--cache", str(cache), *more], capture_output=True, text=True, env=os.environ)  # noqa: E731
    r = run("--out", str(tmp_path / "out"))
    assert r.returncode == 0, r.stderr
    assert "-- Ranked" in r.stdout and "Every creature" not in r.stdout and "Every creature" in (tmp_path / "out" / "report.md").read_text()
    lives = next(t for s in json.loads((tmp_path / "out" / "report.json").read_text())["sections"] for t in s["tables"] if t["title"].startswith("Life"))
    assert next(x for x in lives["rows"] if x[0] == f"Critter {CRITTER}")[1:7] == ["1.0", "1.0", "1/1", "0/1", "~", "~"]
    assert {p: p.read_bytes() for p in [db, *cache.iterdir()]} == before
    r = run("--level", "3")
    assert r.returncode == 2 and "no keystone" in r.stderr
    r = run("--more-refs", "8")
    assert r.returncode == 2 and "no stored mplus-ref run" in r.stderr
