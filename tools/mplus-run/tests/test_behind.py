"""Offline tests of behind.py: damage over the clock, pulls no log makes, presses."""
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / "mplus-ref"))
from test_mplus_run import TRASH, arc, build, fake_log, mr, world  # noqa: E402,F401
import behind  # noqa: E402
import corridor as cor  # noqa: E402


def test_a_triggered_cast_is_no_press():
    casts = [(0.0, 1, False), (0.3, 2, False), (1.5, 3, False), (3.0, 4, True),          # the same cooldown; a cast marked fake
             (10.0, 446035, False), (10.8, 12294, False), (11.6, 12294, False), (13.9, 281000, False), (15.0, 12294, False)]
    assert behind.pressed("Warrior-Arms", casts) == [0.0, 1.5, 10.0, 13.9, 15.0]
    assert behind.pressed("Druid-Feral", casts) == [0.0, 1.5, 10.0, 10.8, 11.6, 13.9, 15.0]
    assert behind.pressed("Paladin-Retribution", [(1.0, 408385, False), (2.0, 5, False)]) == [2.0]


def test_idle_seconds_stay_within_the_fight_and_out_of_the_dead_time():
    casts = [101.0, 102.5, 104.0, 112.0]
    [row] = behind.press_rows([(7, "Druid-Feral", casts)], [(5.0, 6.0), (100.0, 130.0)], [(7, 114.0, 130.0)])
    # The first fight of 20 s is the gather's: 100-114 without the dead seconds.
    assert row["first"][:2] == (4, 14.0) and row["first"][2] == (8.0 - 1.5) + (2.0 - 2.0)
    assert row["all"][:2] == (4, 15.0) and row["all"][2] == row["first"][2]
    [cut] = behind.press_rows([(7, "Druid-Feral", casts)], [(100.0, 130.0)], end=103.0)
    assert cut["all"][:2] == (2, 3.0)


def key_of(damage, end=90):
    bins = behind.our_bins(damage, [(0.0, 0.0, 0.0), (1.0, 5.0, 0.0), (31.0, 6.0, 0.0)], {"a": 501}, end)
    return dict(key="x1", end=end, bins=bins, places=[dict(start=0, place="start")], holdups=[(30.0, 45.0, "healers", ""), (40.0, 40.0, "way_pull", "")],
                off_route=dict(walk=None))


def test_the_curve_and_its_stretches():
    hit = lambda t, n, target="a": arc.Damage(t, 1, 1, n, False, target, TRASH, False)
    key = key_of([hit(1, 100e6), hit(31, 10e6), hit(61, 100e6, "b")])
    log = dict(timeline={str(s): [2, {str(TRASH): 100e6}] for s in (2, 32, 33, 62)}, names={str(TRASH): "Guard"})
    bins = behind.curve(key, log, log["names"])
    assert [(b["ours"], b["log"]) for b in bins] == [(100e6, 100e6), (10e6, 200e6), (100e6, 100e6)]
    # At 90 s ours has 210 M, which the log had at 33 s; at 30 s 100 M, at 2 s.
    assert [b["behind"] for b in bins] == [28, 28, 57]
    assert behind.stretches(bins) == [(1, 1, 190e6)]
    row = behind.stretch_row(key, bins, 1, 1, 190e6, log["names"], behind.places_of(key))
    assert row[:3] == ["30-60", "190", "10 / 200"] and row[4] == "Guard 501 10" and row[5] == "Guard 200"
    assert row[7] == "healers 15 s; way_pull"


def test_holdups_from_the_party_rows():
    rows = arc.KeyRows(None)
    rows.reasons = [(1.0, None, "pull.stand_reason", "", "healers"), (9.0, None, "pull.stand_reason", "", "moves"),
                    (10.0, None, "pull.healer_hold", "held", "Heala 14% mana 100% health"), (20.0, None, "pull.healer_hold", "ready", ""),
                    (21.0, None, "pull.chain", "way_pull", "")]
    assert behind.holdups(rows, [(21.0, "blocked", "Spirit", 518), (22.0, "way_pull", "Spirit", 518)], 30.0) == [
        (1.0, 9.0, "healers", ""), (10.0, 20.0, "healer hold", "Heala 14% mana"), (21.0, 21.0, "approach blocked", "Spirit 518"), (21.0, 21.0, "way_pull", "")]


def test_a_spawn_no_log_has_a_creature_near_is_unlogged():
    fought = lambda spawn, x: dict(spawn=spawn, entry=TRASH, x=x, y=0.0)
    keys = [dict(fought=[fought(501, 0.0), fought(502, 100.0), fought(503, 200.0)]), dict(fought=[fought(502, 150.0)])]
    contacts = [[(TRASH, 1.0, 3.0, 0.0)], [(TRASH, 1.0, 160.0, 0.0), (1, 1.0, 200.0, 0.0)]]
    assert behind.unlogged(keys, contacts, cor.match_spawns) == {503}


def one_guard(ref):
    return [(TRASH, 1.0, 0.0, 0.0)]     # one of the two Guards


def test_the_report_names_the_pull_no_log_makes(world, monkeypatch):  # noqa: F811
    fake_log(monkeypatch)
    hits = [dict(timestamp=t * 1000, type="damage", sourceID=1, targetID=7, amount=1000) for t in range(17, 38, 4)]
    monkeypatch.setattr(mr.mpc, "ref_damage_events", lambda *_: hits)
    con = sqlite3.connect(world / "set.sqlite")
    con.execute("update event set payload=json_set(payload, '$.x', 100.0 * (json_extract(payload, '$.spawn_id') - 501), '$.y', 0.0) where type='engaged'")
    con.commit()
    con.close()
    monkeypatch.setattr(mr.Dungeon, "own_log", lambda self, route: "5")
    monkeypatch.setattr(mr.Dungeon, "records", lambda self: ["5"])
    monkeypatch.setattr(mr.mpc, "runtime_root", lambda: world)
    monkeypatch.setattr(mr, "log_contacts", one_guard)
    (world / "cache/warcraftlogs").mkdir(parents=True)
    doc = build(world)
    assert doc["unlogged"] == [502]
    assert [f["spawn"] for f in doc["sets"]["set"]["keys"][0]["fought"]] == [501, 502]
    text = mr.render(doc, mr.dungeon("test-halls"))
    assert text.index("## Keys of") < text.index("## Damage over the clock, +10") < text.index("## Pulls no log makes") < text.index("## Front page")
    assert f"| Guard | {doc['unlogged'][0]} |" in text and "joined, no pull row" in text
