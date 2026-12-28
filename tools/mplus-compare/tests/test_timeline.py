"""Offline tests of `mplus-compare timeline`: plain sides for the counting, and a generated Warcraft Logs cache, data file and bots-events database."""
import importlib.machinery
import importlib.util
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from guides import write_guide  # noqa: E402
from test_byplace import CLI, CODE, BRUTE, CRITTER, START, T0, page  # noqa: E402

TANK, DPS = "Monk-Brewmaster", "Warrior-Arms"


@pytest.fixture
def mc(tmp_path, monkeypatch):
    monkeypatch.setenv("RUNTIME_ROOT", str(tmp_path / "rt"))
    monkeypatch.setenv("WOWDB2_DATA_DIR", str(tmp_path / "no-db2"))
    monkeypatch.setenv("MPLUS_COMPARE_STORE", str(tmp_path / "store"))
    monkeypatch.setenv("MPLUS_RUN_DUNGEONS", str(tmp_path / "dungeons"))
    monkeypatch.delitem(sys.modules, "mplus_run_for_timeline", raising=False)
    loader = importlib.machinery.SourceFileLoader("mplus_compare_timeline", str(CLI))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("mplus_compare_timeline", loader))
    loader.exec_module(mod)
    return mod


def a_side(log=False, end=100, **more):
    """A tank 1 and a dps 3; `presses` by member, everything else empty."""
    side = dict(label="log" if log else "qa", log=log, route="r", level=10, end=end, tank=1, members={1: dict(spec=TANK, role="tank"), 3: dict(spec=DPS, role="dps")},
                presses={}, raw={}, track={}, dead={}, phases=[dict(place="hall", part="stand", a=0, b=end, running=False)], events=[], hits=[], enemy=[], stops=[], applied=[],
                clicks=[], asked=[], auras={}, notes=[], names={}, clock=None)
    return side | more


def facts_of(mc, *sides, names):
    spells = mc.Spells(extra=names, db2=False)
    return mc.timeline.Facts(spells, sides)


# ---------------------------------------------------------------- the counting

def test_a_dead_member_is_not_idle(mc):
    T = mc.timeline
    presses = {3: [(t, "Slam", None) for t in range(0, 40, 2)]}
    alive = T.measure(a_side(presses=presses), 3, 0, 100, {"Slam"})
    dead = T.measure(a_side(presses=presses, dead={3: [(40.5, 100)]}), 3, 0, 100, {"Slam"})
    assert alive["idle"] == pytest.approx(59.5) and alive["living"] == 100
    assert dead["idle"] == 0 and dead["living"] == 40.5
    assert T.measure(a_side(presses=presses, dead={3: [(2, 100)]}), 3, 0, 100, {"Slam"}) is None


def test_only_shared_spells_end_an_idle_stretch(mc):
    T = mc.timeline
    log = a_side(True, presses={3: [(0, "Slam", None)] + [(t, "Proc", None) for t in range(100)]})
    key = a_side(presses={3: [(0, "Slam", None), (5, "Taunt", None)]})
    both, log_only, ours_only = T.shared_spells([log], [key])[DPS]
    assert (both, dict(log_only), dict(ours_only)) == ({"Slam"}, {"Proc": 100}, {"Taunt": 1})
    assert T.measure(log, 3, 0, 100, both)["idle"] == 97.5
    row, = T.never_cast([(key, log)], T.shared_spells([log], [key]), {DPS: {"Proc": 0}, TANK: {}})
    assert (row["spell"], row["casts"], row["played"]) == ("Proc", 100, 100) and row["together"] == pytest.approx(.01)


def test_one_press_of_two_features_is_one_and_two_charges_are_two(mc):
    rows = [(10, "Roll", None, "walk"), (11, "Roll", None, "walk"), (11.6, "Roll", None, "rotation"), (20, "Slam", None, "rotation"), (20.2, "Slam", None, "rotation")]
    assert [t for t, _, _ in mc.timeline.one_press(rows)] == [10, 11, 20]


def test_a_logged_charge_of_two_spells_is_one_press(mc):
    side = a_side(True, raw={3: [(10, 100, None, "log"), (10.6, 101, None, "log"), (12, 200, None, "log"), (13, 200, None, "log")]})
    mc.timeline.name_presses(side, {100: "Charge", 101: "Charge", 200: "Slam"}.get)
    assert [n for _, n, _ in side["presses"][3]] == ["Charge", "Slam", "Slam"]


def test_yards_do_not_grow_with_the_number_of_casts(mc):
    zigzag = lambda step: [[t / 10, t / 10, .5 * (t // step % 2), None] for t in range(0, 401, step)]
    few, many = mc.timeline.yards(zigzag(20), 0, 40), mc.timeline.yards(zigzag(2), 0, 40)
    assert many <= few * 1.1 and few == pytest.approx(38, abs=4)


def test_a_missing_health_value_is_not_zero_health(mc):
    T = mc.timeline
    pct = mc.timeline.health_pct
    assert pct(None, None) is None and pct(None, 100) is None and pct(0, 100) == 0
    track = {3: [[1, 0, 0, None], [2, 0, 0, 80.0], [3, 0, 0, None]], 1: [[1, 3, 4, None], [2, 3, 4, None], [3, 3, 4, None]]}
    got = T.measure(a_side(track=track), 3, 0, 20, set())
    assert got["health"] == 80 and got["distance"] == 5
    assert T.measure(a_side(track={3: track[3][:2], 1: track[1]}), 3, 0, 20, set())["distance"] is None      # two casts are no distance


def test_a_phase_cut_by_a_death_is_compared_with_as_much_of_the_log(mc):
    T = mc.timeline
    slams = lambda until: {1: [], 3: [(t, "Slam", None) for t in range(0, until)]}
    log, key = a_side(True, presses=slams(50)), a_side(presses=slams(100), dead={1: [(40, 60)]})
    rows = [r for r in T.compare_key(key, log, {DPS: ({"Slam"},), TANK: (set(),)}) if r["spec"] == DPS]
    before, after = rows
    assert (before["after_death"], before["ours_s"], before["log_s"], before["log"]["idle"]) == (False, 40, 40, 0)
    assert (after["after_death"], after["ours_s"], after["log_s"]) == (True, 60, 100)
    middle = T.medians(rows)
    assert {m["after_death"] for m in middle} == {True, False}
    assert not any(r["who"] == DPS for r in T.ranked([m for m in middle if m["after_death"]], [], [], [], [], 1))


def phase(name, begin, end, kind="gather", stand=None, died=True):
    """One phase of `phases.read`."""
    return dict(kind=kind, name=name, begin=begin, end=end, stand=stand, died=died, why=None if stand is not None or kind != "gather" else "the tank never stops with the pack on it")


def test_a_gather_without_a_stand_has_neither_draw_nor_stand(mc):
    T = mc.timeline
    read = [phase("one", 10, 60, stand=30), phase("way to two", 60, 70, kind="way"), phase("two", 70, 90), phase("boss", 95, 140, kind="boss"), phase("never", None, None)]
    phases, events = T.cut_phases(read, 150)
    assert [(p["place"], p["part"], p["a"], p["b"]) for p in phases] == [
        ("one", "draw", 10, 30), ("one", "stand", 30, 60), ("way to two", "walk", 60, 70), ("two", "walk", 90, 95), ("boss", "boss", 95, 140), ("boss", "walk", 140, 150)]
    assert events == [("one", 10, 30, 60), ("two", 70, None, 90)]


# ---------------------------------------------------------------- what follows an ability

NAMES = {900: "Tomb", 901: "Tomb", 446035: "Bladestorm", 227847: "Bladestorm", 7: "Slam", 8: "Freedom"}


def tomb_sides(mc, ours_spell=None):
    """Four Tombs at 20, 40, 60, 80, which first hurt a second later; the logged dps casts Bladestorm (446035) after each, and Slam all along."""
    lands = [20, 40, 60, 80]
    enemy, hits = [(t, False, 900, "c", None) for t in lands], [(t + 1 + i, 1, 901) for t in lands for i in range(3)]
    slams = [(t, 7, None, "r") for t in range(0, 100, 2)]
    log = a_side(True, enemy=enemy, hits=hits, raw={3: slams + [(t + 2, 446035, None, "log") for t in lands]})
    key = a_side(enemy=enemy, hits=hits, raw={3: slams + ([(t + 3, ours_spell, None, "cooldown") for t in lands] if ours_spell else [])})
    facts = facts_of(mc, log, key, names=NAMES)
    for s in (log, key):
        mc.timeline.name_presses(s, facts.name)
    return log, key, facts


def test_an_answer_is_found_without_a_list_and_with_its_windows(mc):
    T = mc.timeline
    log, key, facts = tomb_sides(mc)
    row, = T.unanswered(T.responses([log], [key], facts))
    assert (row["ability"], row["spec"], row["spell"]) == ("Tomb", DPS, "Bladestorm")
    assert (row["log_casts"], row["log_windows"], row["ours_casts"], row["ours_windows"]) == (4, 4, 0, 4)
    assert row["log_at"] == 2 and row["by_chance"] == pytest.approx(.96) and row["lift"] == pytest.approx(4 / .96)


def test_an_override_id_is_the_same_spell(mc):
    T = mc.timeline
    log, key, facts = tomb_sides(mc, ours_spell=227847)
    found = T.responses([log], [key], facts)
    assert [(x["spell"], x["ours_casts"], x["ours_at"]) for x in found] == [("Bladestorm", 4, 3)] and T.unanswered(found) == []
    assert not T.shared_spells([log], [key])[DPS][1]


def test_a_high_ratio_from_few_windows_is_no_row_and_the_report_prints_the_counts(mc):
    T = mc.timeline
    log, key, facts = tomb_sides(mc)
    key["hits"], key["enemy"] = key["hits"][:3], key["enemy"][:1]                       # ours met it once
    found = T.responses([log], [key], facts)
    assert found[0]["ours_windows"] == 1 and T.unanswered(found) == []
    log["presses"][3] = [p for p in log["presses"][3] if p[1] == "Slam" or p[0] < 50]    # two casts are too few
    assert T.responses([log], [key], facts) == []
    log, key, _ = tomb_sides(mc)
    doc = T.analyse([(key, log)], spells=mc.Spells(extra=NAMES, db2=False), dispel_types={})
    text = mc.render_markdown(T.sections(doc), dict(ref="x", ours=[], command="", clock=[]))
    line = next(x for x in text.splitlines() if x.startswith("| Tomb") and "Bladestorm" in x)
    assert "4 / 4" in line and "0 / 4" in line and "chance or the size of the pack" in text
    json.dumps(doc, allow_nan=False)


def test_windows_of_a_dead_member_do_not_count(mc):
    T = mc.timeline
    log, key, facts = tomb_sides(mc)
    key["dead"] = {3: [(30, 70)]}
    n, _ = T.casts_after([key], "Tomb", facts)
    assert n[DPS] == 2 and n[TANK] == 4
    row = T.responses([log], [key], facts)[0]
    assert (row["ours_windows"], row["after_windows"]) == (1, 1)                         # before the party's first death, and after it


def test_an_interrupted_cast_and_a_completed_one(mc):
    side = a_side(True, enemy=[(10, True, 900, "c", None), (20, True, 900, "c", None), (22, False, 900, "c", 1)], stops=[(11.5, "c", 900, 3, 7)])
    got = mc.timeline.casts_answered(side, "Tomb", facts_of(mc, side, names=NAMES))
    assert got == [(10, (1.5, "Slam", DPS), False), (20, None, True)]


# ---------------------------------------------------------------- a cache and an archive

def make_log(root):
    """A tank 1 and a dps 3 from second 10 on ten Critters, dead at 40; the dps charges at 12, casts a proc every second and is without a health value."""
    cache = root / "wcl"
    ms = lambda t: START + int(t * 1000)
    actors = [{"id": 1, "gameID": 1, "name": "T", "type": "Player", "subType": "Monk"}, {"id": 3, "gameID": 3, "name": "D", "type": "Player", "subType": "Warrior"},
              {"id": 10, "gameID": CRITTER, "name": "Critter", "type": "NPC"}, {"id": 11, "gameID": BRUTE, "name": "Brute", "type": "NPC"}]
    names = {7: "Slam", 100: "Charge", 50: "Proc", 60: "Keg Smash", 1239490: "Placing Offering"}
    head = f'{{ reportData {{ report(code: "{CODE}") {{'
    page(cache, 1, f'{head} masterData {{ actors {{ id }} }} }} }} }}',
         {"reportData": {"report": {"masterData": {"actors": actors, "abilities": [{"gameID": k, "name": v} for k, v in names.items()]}}}})
    page(cache, 2, f'{head} playerDetails(fightIDs: [1]) }} }} }}', {"reportData": {"report": {"playerDetails": {"data": {"playerDetails": {
        "tanks": [{"id": 1, "type": "Monk", "specs": [{"spec": "Brewmaster"}]}], "dps": [{"id": 3, "type": "Warrior", "specs": [{"spec": "Arms"}]}]}}}}}})
    cast = lambda t, who, spell, x, **more: {"timestamp": ms(t), "type": "cast", "sourceID": who, "abilityGameID": spell, "x": x * 100, "y": 0, "resourceActor": 1, **more}
    casts = [cast(t, 3, 7, 10) for t in range(10, 40, 2)] + [cast(t + .5, 3, 50, 10) for t in range(10, 40)] + [cast(12, 3, 100, 10), cast(45, 3, 1239490, 10)]
    casts += [cast(t, 1, 60, 0, hitPoints=50, maxHitPoints=100) for t in range(10, 60, 1)]
    hits = [{"timestamp": ms(t), "type": "damage", "sourceID": 3, "targetID": 10, "targetInstance": i, "abilityGameID": 7, "amount": 100, **({"overkill": 1} if t == 40 else {}), "x": 0, "y": 800, "resourceActor": 2}
            for t in range(10, 41) for i in range(10)]
    hits += [{"timestamp": ms(t), "type": "damage", "sourceID": 3, "targetID": 11, "abilityGameID": 7, "amount": 100, "x": 500, "y": 3000, "resourceActor": 2} for t in range(60, 90)]
    pages = {("DamageDone", "Friendlies"): hits, ("Casts", "Friendlies"): sorted(casts, key=lambda e: e["timestamp"]), ("DamageTaken", "Friendlies"): [], ("Casts", "Enemies"): [],
             ("Interrupts", "Friendlies"): [], ("Deaths", "Friendlies"): [{"timestamp": ms(50), "type": "death", "targetID": 3}]}
    for n, ((kind, side), events) in enumerate(pages.items(), 3):
        page(cache, n, f'{head} events(dataType: {kind}, hostilityType: {side}, fightIDs: [1], startTime: {START - 8000}, endTime: {START + 200_000}) {{ data }} }} }} }}',
             {"reportData": {"report": {"events": {"data": events, "nextPageTimestamp": None}}}})
    store = root / "store" / "test-halls"
    store.mkdir(parents=True)
    (store / "7.json").write_text(json.dumps({"run_id": 7, "mythic_level": 10, "clear_time_ms": 200_000, "roster": [{"class": "Monk", "spec": "Brewmaster"}, {"class": "Warrior", "spec": "Arms"}],
                                              "wcl": {"report": CODE, "fight": 1, "report_start_ms": 0, "fight_start_ms": START - 8000, "fight_end_ms": START + 200_000}}))
    (root / "dungeons").mkdir()
    halls = write_guide(root / "dungeons", "test-halls", [(1, "hall", {s: (CRITTER, 30, 0) for s in range(1, 11)}, (3, 0)),
                                                          (2, "den", {11: (BRUTE, 30, -5)}, (3, 0))], logs=(7,))
    (root / "dungeons" / "test-halls.toml").write_text(
        f'name = "Test Halls"\nmap = 77\nchallenge_mode = 9\nlimit_s = 1000\nguide = "{halls}"\n[[place]]\nname = "start"\n[[place]]\nname = "hall"\ncreatures = [{CRITTER}]\n'
        f'[[place]]\nname = "den"\ncreatures = [{BRUTE}]\n')
    return cache


def make_db(root):
    """The same fight 5 s later. The dps's Charge is a move_ability row and no rotation row; its offering a gate row; its places are sampled every
    half second, 90 yd off between its casts."""
    p = root / "ours.sqlite"
    con = sqlite3.connect(p)
    con.executescript("""
        create table run (run_id integer primary key, started_ms integer, build text, label text);
        create table bot (guid integer primary key, name text, race integer, class integer);
        create table event (id integer primary key, run_id integer, t integer, guid integer, subsystem text, feature text, type text,
                            by text, map integer, x real, y real, z real, level integer, payload text);
        create index event_guid_t on event (guid, t);
        create table encounter (id integer primary key, run_id integer, map integer, instance_id integer, difficulty integer,
                                encounter_id integer, name text, opened_ms integer, ended_ms integer, result text);
        create table encounter_player (encounter integer, guid integer, spec integer);
        create table member_sample (run_id integer, t integer, guid integer, x integer, y integer, hp integer, max_hp integer);
        create table unit (id integer primary key, guid text, low integer, entry integer, name text);
        create table creature_sample (run_id integer, t integer, instance_id integer, unit integer, x integer, y integer, hp integer, max_hp integer);
        insert into run values (1, 1, 'abc', '');
        insert into bot values (1, 'Tankqa', 1, 10), (3, 'Dpsqa', 1, 1);
    """)

    def ev(t, guid, name, d):
        con.execute("insert into event (run_id, t, guid, subsystem, feature, type, payload) values (1,?,?,?,?,?,?)", (T0 + int(t * 1000), guid, *name.split("."), json.dumps(d)))
    who = {"group": "Party-1", "instance_id": 7}
    for g, spec in ((1, 268), (3, 71)):
        ev(-10, g, "Combat.spec.spec_set", {"to": spec})
        ev(-5, g, "Group.run.enter", who)
    ev(5, None, "Group.run.keystone", who | {"result": "running", "level": 10, "challenge_mode": 9, "elapsed_ms": 5000})
    for i in range(10):
        ev(14, 3, "Group.pull.engaged", {"guid": f"C{i}", "spawn_id": 1 + i, "entry": CRITTER})
        con.execute("insert into unit values (?,?,?,?,'Critter')", (i + 1, f"C{i}", i, CRITTER))
        con.executemany("insert into creature_sample values (1,?,7,?,800,0,50,100)", [(T0 + t * 1000, i + 1) for t in range(15, 46)])
    ev(64, 3, "Group.pull.engaged", {"guid": "B", "spawn_id": 11, "entry": BRUTE})
    for t in range(15, 46):
        for i in range(10):
            ev(t, 3, "Combat.damage.done", {"spell": 7, "amount": 100, "target_entry": CRITTER, "target_guid": f"C{i}", "killed": t == 45})
        ev(t, 1, "Combat.rotation.cast_verified", {"spell": 60})
    for t in range(16, 46, 2):
        ev(t, 3, "Combat.rotation.cast_verified", {"spell": 7})
    ev(17, 3, "Combat.encounter.move_ability", {"spell": 100, "name": "Charge", "result": "ok"})
    ev(19, 3, "Combat.encounter.move_ability", {"spell": 100, "name": "Charge", "result": "refused"})
    ev(48, 3, "Group.gate.use", who | {"result": "used", "use_entry": 5, "summary": "spellclicked creature 5 'Food Offering' (spawn 1)"})
    ev(49, 3, "Group.gate.use", who | {"result": "used", "use_entry": 5, "summary": "spellclicked in combat"})
    ev(49, 3, "Combat.controller.order", {"kind": "gate", "step": "use", "state": "cancelled", "reason": "window_closed"})
    for t in range(65, 90):
        ev(t, 3, "Combat.damage.done", {"spell": 7, "amount": 100, "target_entry": BRUTE, "target_guid": "B"})
    for half in range(0, 200):
        t = half / 2
        con.execute("insert into member_sample values (1,?,1,0,0,50,100)", (T0 + int(t * 1000),))
        con.execute("insert into member_sample values (1,?,3,?,0,90,100)", (T0 + int(t * 1000), 1000 if t % 2 == 0 or t == 17 else 9000))
    con.execute("update event set x=0, y=0 where guid=1 and type='cast_verified'")   # the tank's places at its casts
    con.commit()
    con.close()
    return p


def result(mc, root, **kw):
    cache, db = make_log(root), make_db(root)
    return mc.timeline.analyse(*mc.timeline.collect([str(db)], cache=cache, **kw), spells=None)


def test_a_key_beside_its_log(mc, tmp_path):
    doc = result(mc, tmp_path)
    assert [(p["key"], p["log"]) for p in doc["pairs"]] == [("qa", "7")]
    assert {(e["place"], e["event"]): (e["log"], e["ours"]["qa"]) for e in doc["events"] if e["event"] in ("draw", "kill") and e["place"] == "hall"} == {
        ("hall", "draw"): (10, 15), ("hall", "kill"): (40, 45)}
    row = next(r for r in doc["medians"] if r["place"] == "hall" and r["part"] == "stand" and r["spec"] == DPS)
    # our samples between two casts are 90 yd away: read at casts, as the log is, the distance is 10
    assert row["log"]["distance"] == row["ours"]["distance"] == 10
    # the proc of the log fills no second and is listed apart
    assert row["log"]["casts"] == pytest.approx(row["ours"]["casts"], abs=4)
    assert [(x["spec"], x["spell"]) for x in doc["never_cast"]] == [(DPS, "Proc")]
    # an event without a health value is none, not zero
    assert row["log"]["health"] is None and row["ours"]["health"] == 90


def test_movement_and_offerings_are_found_in_their_own_rows(mc, tmp_path):
    doc = result(mc, tmp_path)
    draws = [r for r in doc["medians"] if r["place"] == "hall" and r["spec"] == DPS]
    assert sum(r["ours_moves"].get("Charge", 0) for r in draws) == sum(r["log_moves"].get("Charge", 0) for r in draws) == 1       # the refused one is none
    assert not any(x["spell"] in ("Charge", "Placing Offering") for x in doc["never_cast"])
    clicks, = doc["clicks"].values()
    assert [(c["side"], round(c["t"]), c["what"], c["kind"], c["phase"]) for c in clicks] == [
        ("log", 45, "Placing Offering", "offering", "hall: walk"), ("ours", 48, "Food Offering", "offering", "hall: walk"), ("ours", 49, "Food Offering", "offering", "hall: walk")]
    assert "Monk-Brewmaster" in clicks[0]["others"]
    assert doc["orders_not_done"] == [dict(route="default", order="gate use", reason="window_closed", n=1)]


def test_command_line_writes_both_files_and_touches_no_input(mc, tmp_path):
    cache, db = make_log(tmp_path), make_db(tmp_path)
    before = {p: p.read_bytes() for p in [db, *cache.iterdir()]}
    run = lambda *more: subprocess.run([sys.executable, str(CLI), "timeline", "--ours", str(db), "--cache", str(cache), *more], capture_output=True, text=True, env=os.environ)
    r = run("--out", str(tmp_path / "out"))
    assert r.returncode == 0, r.stderr
    assert "The largest differences" in r.stdout and "Members by phase" in (tmp_path / "out" / "report.md").read_text()
    assert json.loads((tmp_path / "out" / "report.json").read_text())["pairs"][0]["log"] == "7"
    assert {p: p.read_bytes() for p in [db, *cache.iterdir()]} == before
    r = run("--party", "none")
    assert r.returncode == 2 and "no keystone" in r.stderr
