"""Offline tests of the gathers' counting (gathers.py), of casts ordered by another than the caster and of the names of a stored run."""
import json
import sqlite3

import pytest

from test_mplus_compare import CODE, FIGHT, T0, env, make_cache, make_db, mc  # noqa: F401


def test_without_a_data_file_there_are_no_gathers(mc, env, monkeypatch):  # noqa: F811
    monkeypatch.setenv("MPLUS_RUN_DUNGEONS", str(env / "none"))
    ref = mc.resolve_ref("123", mc.WclCache(make_cache(env)))
    (env / "dungeons" / "test-dungeon.toml").unlink()
    win = mc.Windows("gather:1", 3, 29, None, None, None, 30.0)
    win.bind(ref, [])
    got = win.ref(ref)
    assert (got.stand, got.begin, got.lo) == (30.0, 27.0, 27.0)
    assert "no gathers by the route's phases" in win.lines()[0] and "data file" in win.lines()[0]
    bare = mc.Windows("gather:1", 3, 29, None, None, None, None)
    bare.bind(ref, [])
    with pytest.raises(mc.Fail, match="--ref-begin and --ref-stand"):
        bare.ref(ref)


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
    paired = {"chain": 1, "n": None}

    class Book:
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
