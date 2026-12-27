"""`align`: the clock, the aims and the ability table, on two small sides."""
import importlib.util
import sys
from collections import namedtuple
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

CLI = Path(__file__).resolve().parents[1] / "mplus-compare"
SPIRIT, STRIKER = 245855, 241816
Ref = namedtuple("Ref", "label")
Spells = type("Spells", (), {"name": lambda self, s: {11: "Glacial Advance", 12: "Exterminate"}[s]})


@pytest.fixture(scope="module")
def mc():
    loader = SourceFileLoader("mplus_compare_align", str(CLI))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    sys.modules[loader.name] = mod
    loader.exec_module(mod)
    return mod


def side(label, member, start, hits, casts):
    """`hits` (s, spell, amount, entry, key) and `casts` (s, spell, entry), seconds from `start`."""
    return {"label": label, "members": {member: "DeathKnight-Frost"}, "names": {SPIRIT: "Spirit", STRIKER: "Striker"},
            "hits": [(start + t, member, s, a, e, k) for t, s, a, e, k in hits], "casts": [(start + t, member, s, e) for t, s, e in casts]}


@pytest.fixture
def sec(mc, monkeypatch):
    log = side("log", 7, 34, [(0, 11, 5000, SPIRIT, "a"), (10, 12, 3000, SPIRIT, "a"), (12, 11, 4000, STRIKER, "b")],
               [(0, 11, SPIRIT), (9, 12, SPIRIT), (11, 11, SPIRIT), (30, 11, STRIKER)])
    ours = side("aa", 9, 50, [(-2, 11, 700, STRIKER, "x"), (0, 11, 1000, SPIRIT, "y"), (40, 11, 9000, SPIRIT, "y")], [(1, 11, STRIKER), (3, 11, SPIRIT)])
    monkeypatch.setattr(mc.align, "ref_side", lambda *_: log)
    monkeypatch.setattr(mc.align, "our_side", lambda P, *_: ours)
    monkeypatch.setattr(mc.align, "swing_tables", lambda *_: None)
    return mc.align.section(Ref("log"), [object()], Spells(), SPIRIT, [SPIRIT, STRIKER], 5, 15, 5, (0, 150))


def rows(sec, title):
    return next(t["rows"] for t in sec.as_dict()["tables"] if title in t["title"])


def test_both_sides_start_at_their_first_hit(sec):
    spirits = [r for r in rows(sec, "life of") if r[0] == "Spirit"]
    assert [(r[2], r[3], r[4]) for r in spirits] == [(34, 0, 10), (50, 0, 40)]


def test_members_aims_and_damage(sec):
    log, ours = rows(sec, "members:")
    assert (log[2], log[3], log[4], log[5], log[6]) == (.008, .008, 2, 3, 1.0)       # until the logged Spirit's last hit, at second 10
    assert (ours[2], ours[4], ours[5], ours[6]) == (.001, 2, 2, .5)


def test_abilities_name_what_is_missing(sec):
    total, first, second = rows(sec, "abilities until")
    assert total[-1] == pytest.approx(.007)
    assert (first[0], first[1], first[2], first[-1]) == ("Glacial Advance", 1, 2, .004)
    assert (second[0], second[1], second[2], second[-1]) == ("Exterminate", 1, 0, .003)


def test_a_press_logged_under_two_ids_of_one_name_is_one_cast(mc):
    casts = [(1.0, 7, 21, None), (1.04, 7, 22, None), (2.0, 7, 21, None), (2.0, 8, 21, None)]
    assert mc.align.one_press(casts, {21: "Shuriken Storm", 22: "Shuriken Storm"}.get) == [casts[0], casts[2], casts[3]]
    assert mc.align.one_press(casts[:3], {21: "Shuriken Storm", 22: "Shuriken Storm"}.get, {22}) == [casts[1], casts[2]]


def test_a_spell_the_ability_casts_later_is_no_press(mc):
    press = [(t, 7, 31, None) for t in (1.0, 9.0, 20.0)]
    clones = [(t + .6, 7, 32, None) for t in (1.0, 9.0, 20.0)]
    names = {31: "Secret Technique", 32: "Secret Technique"}.get
    assert mc.align.one_press(sorted(press + clones), names) == press
    apart = sorted([*press, (5.0, 7, 32, None), (12.0, 7, 32, None)])
    assert mc.align.one_press(apart, names) == apart


def test_each_damaging_id_of_a_name_has_its_row(mc):
    sides = [{"hits": [(0, 7, 41, 100, SPIRIT, "a"), (0, 7, 42, 30, SPIRIT, "a")]}, {"hits": [(0, 9, 43, 100, SPIRIT, "a")]}]
    label = mc.align.by_id(sides, {41: "Shuriken Storm", 42: "Shuriken Storm", 43: "Backstab"}.get)
    assert [label(s) for s in (41, 42, 43)] == ["Shuriken Storm (41)", "Shuriken Storm (42)", "Backstab"]


def test_the_timeline_puts_the_sides_beside_each_other(sec):
    got = rows(sec, "every 5 s")
    assert [r[:2] for r in got[:4]] == [["-5", "log"], ["-5", "ours"], ["0", "log"], ["0", "ours"]]
    assert got[3][2:4] == ["1 Striker, 1 Spirit", "Glacial Advance x2"]


def test_a_log_without_the_creature_is_refused(mc, monkeypatch):
    monkeypatch.setattr(mc.align, "ref_side", lambda *_: side("log", 7, 0, [], []))
    with pytest.raises(mc.Fail, match="hits no creature"):
        mc.align.section(Ref("log"), [], Spells(), SPIRIT, [SPIRIT], 5, 15, 5, (0, 150))


@pytest.fixture
def pull(mc, monkeypatch):
    """The tank is member 1 (log) and 2 (ours); the dealer is member 7 and 9."""
    def made(label, tank, dealer, start, hits, of, died):
        return {"label": label, "members": {tank: "DeathKnight-Blood", dealer: "DeathKnight-Frost"}, "tank": tank,
                "names": {SPIRIT: "Spirit", STRIKER: "Striker"}, "hits": [(start + t, m, 11, a, e, k) for t, m, a, e, k in hits], "casts": [],
                "of": [(start + t, 1238725, k) for t, k in of], "died": {k: start + t for k, t in died.items()}}

    log = made("log", 1, 7, 20, [(-3, 1, 100, STRIKER, "s"), (-1, 7, 200, STRIKER, "s"), (0, 7, 1000, SPIRIT, "a"),
                                 (34, 1, 3000, SPIRIT, "a"), (36, 7, 9000, SPIRIT, "a")],
               [(11, "a"), (12, "a"), (37, "a"), (40, "other")], {"a": 36})
    ours = made("aa", 2, 9, 40, [(-2, 9, 500, STRIKER, "x"), (-1, 2, 10, STRIKER, "y"), (0, 2, 4000, SPIRIT, "z"),
                                 (5, 9, 2000, STRIKER, "x"), (10, 9, 6000, SPIRIT, "z")],
                [(10.5, "z"), (11.5, "z")], {})
    monkeypatch.setattr(mc.align, "ref_side", lambda *_: log)
    monkeypatch.setattr(mc.align, "our_side", lambda P, *_: ours)
    spells = type("S", (), {"name": lambda self, s: {1238725: "Feast of Misery"}.get(s, "Strike")})()
    monkeypatch.setattr(mc.align, "swing_tables", lambda *_: None)
    return mc.align.section(Ref("log"), [object()], spells, SPIRIT, [SPIRIT], 5, 45, 5, (0, 150), 35, (1238725,))


def test_first_damage_after_the_pull(pull):
    got = rows(pull, "first damage after the pull")
    frost = [r for r in got if r[0] == "DeathKnight-Frost"]
    assert [r[1:] for r in frost] == [["log", "19.0", "2.0", "Striker", "yes"], ["aa", "38.0", "0.0", "Striker", "no"]]
    assert [r[-1] for r in got if r[0] == "DeathKnight-Blood"] == ["-", "-"]


def test_damage_in_the_first_seconds_on_the_creature(pull):
    got = rows(pull, "damage in the first 35 s")
    assert got[:2] == [["party", "log", 4, 4], ["party", "aa", 12, 10]]
    assert ["DeathKnight-Frost", "aa", 8, 6] in got


def test_the_creatures_death_and_casts(pull):
    assert rows(pull, "its death and casts") == [["log", "20.0", "36.0", "11, 37"], ["aa", "40.0", "-", "10"]]


def test_a_reason_without_the_names_of_its_occasion(mc):
    got = mc.swings.short_reason("it is hitting the tank but slipping (another member holds 80% of the tank's threat); 'Gatherer' (entry 1) is in reach")
    assert got == "it is hitting the tank but slipping"
    assert mc.swings.short_reason("it is in melee reach at the gather's end 'Spirit'") == "it is in melee reach at the gather's end X"


def test_changes_of_target_by_the_auto_attack(mc):
    swings = [(0, "a"), (0.05, "b"), (2, "a"), (4, "b"), (6, "a"), (16, "c")]   # .05: the strike of a proc; 16: after a pause
    got = mc.swings.measure(swings, [(3, "b"), (5, "b"), (7, "z"), (30, "a")])
    assert (got["changes"], got["back"], got["minutes"]) == (3, 1, pytest.approx((1.95 + .05 + 2 + 2 + 4) / 60 - 0, abs=1e-3))
    assert (got["kicks"], got["off"], got["turned"]) == (3, 2, 1)     # at 5 s it was swinging at b already; no swing near 30 s
    assert mc.swings.measure([], [(1, "a")]) is None
    assert mc.swings.rates(None) == ["-"] * 5


def test_the_reason_of_a_change_is_its_drop_row(mc):
    rows_ = [(1.9, "drop", "it cannot be struck now (ring); 'X' is in reach"), (1.9, "attack", "ring"), (5.0, "attack", "held_spot")]
    got = mc.swings.reasons([(2.0, 4.0), (4.5, 6.0), (8, 9)], rows_)
    assert got == {"drop: it cannot be struck now": 1, "attack: held_spot": 1, "no target row": 1}
    got = mc.swings.reasons([(2.0, 4.0)], [(3, "drop", "it switches to 'Striker'"), (3, "attack", "held_spot")])
    assert got == {"drop: it switches to X (attack: held_spot)": 1}


def test_the_first_wipe_is_when_none_is_left_alive(mc):
    w = mc.swings.first_wipe
    assert w([(10, 1), (20, 2)], [(15, 1)], {1, 2}, 100) is None
    assert w([(10, 1), (20, 2), (30, 1)], [(15, 1)], {1, 2}, 100) == (10, 30)     # raised and dead again: one run of deaths
    assert w([(10, 1), (50, 2), (60, 1)], [(15, 1)], {1, 2}, 100) == (50, 60)
    assert mc.swings.span_end(420, 95, 300) == 95 and mc.swings.span_end(420, None, 300) == 420 and mc.swings.span_end(None, None, 300) == 300


def test_the_swing_tables_leave_out_members_without_a_swing(mc, monkeypatch):
    import sqlite3
    con = sqlite3.connect(":memory:")
    con.executescript("create table damage_white(run_id, t, guid, target); create table unit(id, low);"
                      "create table event(run_id, t, guid, subsystem, feature, type, payload); insert into unit values (1, 61), (2, 62);")
    for t, target in ((1000, 1), (3000, 2), (5000, 1)):
        con.execute("insert into damage_white values (1, ?, 9, ?)", (t, target))
    con.execute("insert into event values (1, 2000, 9, 'Combat', 'rotation', 'interrupt', '{\"what\":\"kick\",\"victim_guid\":62}')")

    class Db:
        q = staticmethod(lambda sql, *a: con.execute(sql, a).fetchall())
        rows = staticmethod(lambda *a: [])

    class Party:
        label, start, run, db, deaths = "aa", 0, 1, Db(), {}
        members = {9: {"spec": "Rogue-Outlaw", "role": "dps"}, 8: {"spec": "Shaman-Elemental", "role": "dps"},
                   7: {"spec": "Paladin-Retribution", "role": "dps"}}

    log = {3: {"spec": "Rogue-Outlaw"}, 4: {"spec": "Shaman-Elemental"}, 5: {"spec": "Paladin-Retribution"}}
    fight = type("F", (), {"players": lambda self: log})()
    monkeypatch.setattr(mc.swings, "log_side", lambda ref, member, *_: ([(1, "x"), (31, "x")], []) if member == 3 else ([], []))
    sec = mc.Section("align", "t")
    mc.align.swing_tables(sec, fight, [Party()], 0, 60, None)
    got = rows(sec, "target changes by the auto attack")
    assert [r[0] for r in got] == ["Rogue-Outlaw"] * 2
    assert got[1][3:] == ["30.0", "15.0", 1, 1, 1]
    assert "Paladin-Retribution (no swing in the log)" in sec.notes[0] and "Shaman-Elemental" in sec.notes[0]


def test_both_sides_read_deaths_and_casts_of_the_creature(mc):
    """ref_side on a fake fight and our_side on a fake party, no patching of either."""
    actors = {1: {"gameID": 0, "name": "Tank"}, 50: {"gameID": SPIRIT, "name": "Spirit"}}
    events = {("Deaths", "Enemies"): [{"type": "death", "timestamp": 34000, "targetID": 50}],
              ("DamageTaken", "Friendlies"): [{"type": "damage", "timestamp": 11000, "sourceID": 50, "abilityGameID": 1238725},
                                             {"type": "damage", "timestamp": 12000, "sourceID": 50, "abilityGameID": 7}],
              ("Healing", "Enemies"): [{"type": "heal", "timestamp": 11100, "sourceID": 50, "abilityGameID": 1238725}]}

    class Fight:
        label = "log"
        master = lambda self: (actors, {})
        players = lambda self: {1: {"spec": "DeathKnight-Blood", "role": "tank"}}
        fs = lambda self, t: t / 1000

        def events(self, data_type, hostility, lo, hi):
            if data_type == "Casts":
                raise mc.Fail("not cached: Casts")
            return events.get((data_type, hostility), [])

    mp = pytest.MonkeyPatch()
    mp.setattr(mc, "ref_player_damage", lambda *_: {})
    mp.setattr(mc, "ref_player_casts", lambda *a, **k: {})
    mp.setattr(mc, "our_damage", lambda *_: [])
    mp.setattr(mc, "our_casts", lambda *_: [])
    try:
        got = mc.align.ref_side(Fight(), 0, 100, SPIRIT, (1238725,))
        assert got["died"] == {"50.0": 34.0} and [x[2] for x in got["of"]] == ["50.0", "50.0"] and got["tank"] == 1
        assert got["notes"] == ["not cached: Casts"]

        rows_ = {("damage", "done"): [(1000 + 34000, 5, {"killed": True, "target_entry": SPIRIT, "target_guid": "C-1"})],
                 ("damage", "taken"): [(1000 + 10000, 5, {"spell": 1238725, "source_entry": SPIRIT, "source_guid": "C-1"})],
                 }

        class Db:
            def rows(self, guids, feature, types, lo, hi, run):
                return rows_.get((feature, types), [])

            def q(self, sql, *a):
                return [(1,)] if "sqlite_master" in sql else [("C-1", SPIRIT, 61)]

            def kind_rows(self, subsystem, feature, types, lo, hi, run):
                return [(1000 + 10100, 0, "enemy_heal", {"spell": 1238725, "caster_entry": SPIRIT, "caster_guid": 61, "instance_id": 3})]

        class Party:
            label, start, run, instance, db = "aa", 1000, 1, 3, Db()
            members = {5: {"spec": "DeathKnight-Blood"}}
            tank = lambda self: 5

        got = mc.align.our_side(Party(), 0, 100, SPIRIT, (1238725,))
        assert got["died"] == {"C-1": 34.0} and got["of"] == [(10.0, 1238725, "C-1"), (10.1, 1238725, "C-1")]
    finally:
        mp.undo()
