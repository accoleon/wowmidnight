"""Offline tests of the gathers by place (gathers.py), of casts ordered by another than the caster and of the names of a stored run."""
import json
import sqlite3

import pytest

from test_mplus_compare import CODE, FIGHT, T0, env, ev_query, events, load, make_cache, make_db, mc, ms, page, LOG0, START  # noqa: F401

PLACES = [{"name": "start"}, {"name": "first gather", "pulls": {}}, {"name": "second gather", "pulls": {}}, {"name": "boss", "boss": 1},
          {"name": "walk", "after": 1}, {"name": "valley", "pulls": {}}]
BOUNDS = [("start", 0, 10), ("first gather", 10, 100), ("second gather", 100, 200), ("boss", 200, 300), ("walk", 300, 320), ("valley", 320, None)]


def names(found):
    return [(g["place"], [c[1] for c in g["creatures"]]) for g in found]


def test_a_pause_does_not_end_a_gather(mc):  # noqa: F811
    # b is struck 25 s after a, which still lives: one gather; c is struck after both are dead: another one of the same place
    creatures = {"a": (500, 12, 80), "b": (500, 37, 70), "c": (501, 90, None)}
    assert names(mc.gathers.place_gathers(creatures, BOUNDS, PLACES)) == [("first gather", ["a", "b"]), ("first gather", ["c"])]


def test_places_fold_and_bosses_hold_no_gather(mc):  # noqa: F811
    creatures = {"early": (500, 3, None), "edge": (500, 99.5, None), "boss": (900, 210, 290), "add": (901, 220, 230), "walked": (500, 310, None),
                 "far": (500, 330, None)}
    assert names(mc.gathers.place_gathers(creatures, BOUNDS, PLACES, {900})) == [
        ("first gather", ["early"]), ("second gather", ["edge"]), ("valley", ["walked", "far"])]
    assert mc.gathers.unplaced([("start", 0, None), ("first gather", None, None)], PLACES[:2]) == ["first gather"]


def group(place, *creatures):
    return {"place": place, "creatures": [(first, key, entry, None) for key, entry, first in creatures]}


def test_pairing_by_creatures_names_what_is_split_and_merged(mc):  # noqa: F811
    log = [group("first gather", ("1", 500, 10), ("2", 501, 11), ("3", 501, 12)), group("second gather", ("4", 502, 100), ("5", 502, 101))]
    # two chains of ours make the log's first gather; one chain holds the first and the second
    ours = [group("first gather", ("a", 500, 10), ("b", 501, 11), ("c", 501, 12), ("d", 777, 13)), group("second gather", ("e", 502, 100), ("f", 502, 101))]
    got = mc.gathers.pair(log, ours, {"a": 1, "b": 2, "c": 2, "d": 2, "e": 2, "f": 2})
    assert [(chain, len(held), shared) for chain, held, shared in got[1]] == [(2, 3, 2), (1, 1, 1)]
    assert [(chain, len(held), shared) for chain, held, shared in got[2]] == [(2, 2, 2)]
    assert [p[0] for p in mc.gathers.makers(got[1])] == [2]        # one creature of another chain strays into the gather
    # a gather of ours that holds none of the log's creatures is not paired
    assert mc.gathers.pair(log, [group("first gather", ("x", 999, 10))], {}) == {}


def test_one_chain_over_two_gathers_of_a_place_makes_both(mc):  # noqa: F811
    log = [group("first gather", ("1", 500, 10), ("2", 500, 11)), group("first gather", ("3", 501, 60), ("4", 501, 61))]
    # ours never lets the first die, so its one gather holds both of the log's
    ours = [group("first gather", ("a", 500, 10), ("b", 500, 11), ("c", 501, 40), ("d", 501, 41))]
    got = mc.gathers.pair(log, ours, dict.fromkeys("abcd", 7))
    assert {k: [(chain, len(held), shared) for chain, held, shared in v] for k, v in got.items()} == {1: [(7, 2, 2)], 2: [(7, 2, 2)]}


def layout_env(env, monkeypatch):  # noqa: F811
    """A data file whose reference holds the stored run 123: one gather place."""
    folder = env / "dungeons"
    folder.mkdir()
    (folder / "test.toml").write_text('name = "Test"\nmap = 1\nchallenge_mode = 1\nreference = "test-dungeon"\n\n[[place]]\nname = "hall"\n')
    monkeypatch.setenv("MPLUS_RUN_DUNGEONS", str(folder))


def paused_cache(env):  # noqa: F811
    """make_cache with half of the creatures first struck 12 s after the others."""
    cache = make_cache(env)
    dd = [{"timestamp": ms((20 if i < 5 else 32) + s), "type": "damage", "sourceID": 3, "targetID": 10, "targetInstance": i,
           "abilityGameID": 100, "amount": 1000, "hitType": 1} for s in range(20) for i in range(10)]
    page(cache, 3, ev_query("DamageDone", "Friendlies", LOG0, START + 100_000), events(dd))
    return cache


def test_a_chain_with_a_pause_is_one_gather_on_both_sides(mc, env, monkeypatch):  # noqa: F811
    layout_env(env, monkeypatch)
    ref = mc.resolve_ref("123", mc.WclCache(paused_cache(env)))
    assert [g["creatures"] for g in mc.ref_gathers(ref, 8)] == []                      # split at the pause, neither half is a gather
    (P,) = mc.Ours(str(make_db(env))).parties(level=10)
    ours = [{"place": "hall", "creatures": [(20 + i % 2 * 8, f"C{i}", 500, None) for i in range(10)]}]
    monkeypatch.setattr(mc.gathers, "read_key", lambda *a: (ours, T0))
    mc.gathers._KEYS.clear()
    win = mc.Windows("gather:1", 3, 29, None, None, None, None, 8)
    win.bind(ref, [P])
    log = win.ref(ref, [P])
    assert (log.begin, log.stand) == (20, 32)           # no positions cached: the stand is the last first blow
    assert "hall (10 creatures: 10x Brute)" in log.label
    w = win.ours(P)
    assert (w.chain, w.begin, w.stand) == (12, T0 + 20_000, T0 + 30_000)
    said = "\n".join(win.lines())
    assert "log AbCdEf#1 gather 1 at hall (10 creatures" in said and "1 of 1 parties 1 to 1 (10 creatures, 10 of the log's entries)" in said


def test_without_a_data_file_the_gathers_are_marked_approximate(mc, env):  # noqa: F811
    ref = mc.resolve_ref("123", mc.WclCache(make_cache(env)))
    win = mc.Windows("gather:1", 3, 29, None, None, None, 30.0, 8)
    win.bind(ref, [])
    assert win.ref(ref).stand == 30.0
    assert "approximate" in win.lines()[0] and "data file" in win.lines()[0]


def test_every_name_of_a_stored_run(mc, env):  # noqa: F811
    wc = mc.WclCache(make_cache(env))
    path = env / "store" / "test-dungeon" / "123.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | {"route_key": "AbKey"}))
    for name in ("123", "log-123", "run:123", "AbKey", f"{CODE}#{FIGHT}"):
        assert mc.resolve_ref(name, wc).record["run_id"] == 123
    assert mc.resolve_ref("log-123", wc).selector == "123"
    with pytest.raises(mc.Fail, match=r"123 \+10 \(log-123, AbKey, AbCdEf#1\)"):
        mc.resolve_ref("log-9", wc)
    with pytest.raises(mc.Fail, match=r"(?s)route key or CODE#FIGHT.*123 \+10"):
        mc.resolve_ref("nothing", wc)


def ordered_db(env):  # noqa: F811
    """make_db with the records of ordered casts on the tank (guid 1), times in seconds of the key."""
    p = make_db(env)
    con = sqlite3.connect(p)
    con.execute("create table member_aura (id integer primary key, run_id int, t int, guid int, spell int, what int, caster int)")

    def ev(t, feature, event, **d):
        con.execute("insert into event (run_id, t, guid, subsystem, feature, type, payload) values (1,?,1,'Combat',?,?,?)",
                    (T0 + int(t * 1000), feature, event, json.dumps(d)))

    def aura(t, spell, caster=None):
        con.execute("insert into member_aura (run_id, t, guid, spell, what, caster) values (1,?,1,?,0,?)", (T0 + int(t * 1000), spell, caster))
    order = lambda t, spell, kind="guard", state="fired", **d: ev(t, "controller", "order", spell=spell, kind=kind, state=state, cover="self", **d)  # noqa: E731
    # Vampiric Blood: ordered without a row; ordered with one (the row lies 0.3 s off); by the plan's row and its two orders; aura alone
    order(10, 55233), aura(10, 55233)
    order(50, 55233), ev(50.3, "rotation", "cast_verified", spell=55233), aura(50, 55233)
    ev(90, "rotation", "defensive_order", spell=55233, cast=55233), order(90, 55233, "defensive"), order(90, 55233, "defensive", "landed"), aura(90, 55233)
    aura(130, 55233)
    # refused and held back: no cast; another's aura on the tank: not its cast
    order(150, 55233, state="refused"), ev(151, "rotation", "defensive_order", spell=55233, what="held", result=0)
    aura(160, 55233, caster=2)
    # a kick's order names the enemy's cast
    order(170, 1241214, "kick")
    # an order names the base spell, the row the override that was cast
    ev(180, "rotation", "cast", what="override", spell=227847, cast_id=446035), ev(180, "rotation", "cast_verified", spell=446035), order(180, 227847, "burst")
    # an ordered cast that a row says did not land
    ev(190, "rotation", "cast_unverified", spell=47541, why="target_gone"), order(190, 47541, "burst")
    con.commit()
    con.close()
    return p


def test_ordered_casts_count_once(mc, env):  # noqa: F811
    (P,) = mc.Ours(str(ordered_db(env))).parties(level=10)
    got = mc.our_casts(P, 1, T0, T0 + 200_000)
    second = lambda rows, spell: [round((t - T0) / 1000) for t, s, _, _ in rows if s == spell]  # noqa: E731
    assert second(got, 55233) == [10, 50, 90, 130]
    assert [so for _, s, so, _ in got if s == 55233] == ["order", "rotation", "order", "aura"]
    assert second(got, 446035) == [180] and not second(got, 227847)
    assert not second(got, 1241214) and not second(got, 47541)
    # a window that begins at the order, past its row, does not count the cast again
    assert second(mc.our_casts(P, 1, T0 + 50_100, T0 + 60_000), 55233) == [50]


def test_rank_and_share_p(mc):  # noqa: F811
    assert mc.gathers.rank_p([1], [2, 3, 4]) == pytest.approx(0.5)
    assert mc.gathers.rank_p([1, 2, 3], [4, 5, 6]) == pytest.approx(0.1)
    assert mc.gathers.rank_p([], [1]) is None
    assert mc.gathers.rank_p(range(30), range(100, 130)) < 1e-6
    assert mc.gathers.fisher_p(5, 5, 0, 5) == pytest.approx(2 / 252)
    assert mc.gathers.fisher_p(1, 1, 7, 14) == 1.0


def test_the_unit_of_a_p_is_the_log_and_the_key(mc, monkeypatch):  # noqa: F811
    """Two gathers: the log's one unit and two keys of ours, one of which holds ten creatures to the other's one."""
    gather = {"place": "hall", "creatures": [(0, "a", 500, None)]}
    tank = type("Party", (), {"members": {1: {"spec": "Monk-Brewmaster"}}, "tank": lambda self: 1, "last": 1})
    ours = [tank(), tank()]
    paired = {"made": [1], "split": [], "n": None}

    class Book:
        gather_min = 8
        log = staticmethod(lambda: [gather, gather])
        ours = staticmethod(lambda P: {1: dict(paired, n=ours.index(P)), 2: dict(paired, n=ours.index(P))})
        relation = staticmethod(lambda k, got: "1 to 1")
        names = staticmethod(lambda: {500: "Brute"})

    ref = type("Ref", (), {"label": "log", "players": lambda self: {1: {"spec": "Monk-Brewmaster"}}, "by_role": lambda self, role: [1]})()
    book = Book()
    ctx = type("Ctx", (), {"ref": ref, "more_refs": [], "parties": ours, "win": type("W", (), {"exact": lambda self: book})(),
                           "spells": type("S", (), {"name": staticmethod(str)})()})()
    side = lambda strikes, up: {"creatures": [(500, s, None) for s in strikes], "length": 1.0, "low": 50.0, "casts": [], "up": up}  # noqa: E731
    major = sorted(mc.own_defensives(268).values())[0]
    monkeypatch.setattr(mc.pergather, "log_gather", lambda *a: side([1.0], {major}))
    monkeypatch.setattr(mc.pergather, "our_gather", lambda P, got, names, auras: side([2.0] * 10 if got["n"] == 0 else [8.0], set() if got["n"] else {major}))
    monkeypatch.setattr(mc, "aura_casters", lambda db: False)
    for P in ours:
        P.db = None
    sec = mc.Section("tank-gather", "t")
    mc.pergather.tables(sec, ctx)
    tables = {t["title"].split(":")[0]: t for t in sec.tables}
    creature = next(r for r in tables["By creature"]["rows"] if r[:2] == [1, "Brute"])
    # one value a unit: the key with ten creatures weighs what the key with one does
    assert creature[2:6] == [1, 2, 1.0, 5.0]
    landed = next(r for k, t in tables.items() if k.startswith("Defensives that stand") for r in t["rows"] if r[0] == major)
    assert landed[1:5] == ["2/2", "2/4", "100 %", "50 %"] and landed[5] == mc.gathers.rank_p([1.0], [1.0, 0.0])
    assert all("key" in t["source"] for k, t in tables.items() if not k.startswith("The tank's casts"))
