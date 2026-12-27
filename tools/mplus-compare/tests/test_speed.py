"""Offline tests of what `mplus-compare` shares between its analyses: the typed tables, the cached DB2 columns, the cached events and the
processes of `all`."""
import json
import sqlite3

from test_mplus_compare import T0, env, make_cache, make_db, mc, run  # noqa: F401  (fixtures)


def typed(path):
    """The same archive with damage done in its typed table and `event` a view over both, as the server writes one."""
    con = sqlite3.connect(path)
    con.executescript("""
        alter table event rename to event_row;
        create table unit (id integer primary key, guid text, entry int);
        create table damage_done (id integer primary key, run_id int, t int, guid int, spell int, target int, source int, amount int,
          absorbed int, flags int);""")
    rows = con.execute("select id, run_id, t, guid, payload from event_row where feature='damage' and type='done' order by id").fetchall()
    units = {}
    for n, run_id, t, guid, payload in rows:
        d = json.loads(payload)
        key = d["target_guid"], d["target_entry"]
        if key not in units:
            units[key] = len(units) + 1
            con.execute("insert into unit values (?,?,?)", (units[key], *key))
        con.execute("insert into damage_done values (?,?,?,?,?,?,null,?,0,0)", (n, run_id, t, guid, d["spell"], units[key], d["amount"]))
    con.executescript("""
        delete from event_row where feature='damage' and type='done';
        create view event as select id, run_id, t, guid, subsystem, feature, type, by, map, x, y, z, level, payload, attempt_id, trip_id
        from event_row union all select d.id, d.run_id, d.t, d.guid, 'Combat', 'damage', 'done', 'bot', null, null, null, null, null,
        json_object('spell', d.spell, 'target_guid', u.guid, 'target_entry', u.entry, 'amount', d.amount), null, null
        from damage_done d left join unit u on u.id = d.target;""")
    con.commit()
    con.close()
    return path


def test_the_typed_tables_read_as_the_view(mc, env):
    path = make_db(env)

    def read():
        o = mc.Ours(str(path))
        (party,) = o.parties(level=10)
        return o, mc.our_damage(party, 3, T0, T0 + 100_000), o.rows([3], "rotation", "cast_verified", T0, T0 + 100_000, 1)

    plain, damage, casts = read()
    typed(path)
    o, typed_damage, typed_casts = read()
    assert plain.typed is None and o.typed == {("damage", "done")} and o.typed_damage
    assert typed_damage == damage and len(damage) == 50 and typed_casts == casts
    assert o.events_of("rotation", ("cast_verified",)) == "event_row" and o.events_of("damage", ("done", "taken")) == "event"


def test_a_window_of_the_cached_events_is_that_window_of_the_pages(mc, env):
    ref = mc.resolve_ref("123", mc.WclCache(make_cache(env)))
    whole = ref.events("DamageDone", "Friendlies")
    part = ref.events("DamageDone", "Friendlies", 22, 24)
    assert part == [e for e in whole if 22 <= ref.fs(e["timestamp"]) <= 24] and len(part) == 30
    part.clear()
    assert len(ref.events("DamageDone", "Friendlies", 22, 24)) == 30


def test_db2_columns_are_kept_until_the_file_changes(mc, env, monkeypatch):
    data = env / "db2"
    data.mkdir()
    (data / "SpellName.db2").write_bytes(b"one")
    reads = []

    class Fake:
        @staticmethod
        def open_table(name, directory):
            reads.append(name)
            return type("Table", (), {"records": [{"ID": 100, "Name": "Slam"}]})()

    monkeypatch.setitem(__import__("sys").modules, "wowdb2", Fake)
    assert mc.spell_names(str(data)) == {100: "Slam"}
    mc.db2_columns.cache_clear()
    assert mc.spell_names(str(data)) == {100: "Slam"} and reads == ["SpellName"]
    (data / "SpellName.db2").write_bytes(b"another")
    mc.db2_columns.cache_clear()
    assert mc.spell_names(str(data)) == {100: "Slam"} and len(reads) == 2


def test_all_prints_each_analysis_as_it_prints_alone(env):
    cache, db = make_cache(env), make_db(env)
    args = ["--ref", "123", "--ours", str(db), "--cache", str(cache), "--json"]
    got = run(env, "all", *args)
    sections = {s["name"]: s for s in json.loads(got.stdout)["sections"]}
    assert got.returncode == 1 and "mplus-compare: buffs:" in got.stderr, got.stderr
    for name in ("audit", "census", "idle", "tank-gather", "kicks"):
        alone = run(env, name, *args)
        if alone.returncode == 0:
            assert sections[name] == json.loads(alone.stdout)["sections"][0], name
        else:
            assert sections[name]["title"] == f"{name}: not run", name
    assert list(sections) == [n for n in ("audit", "survival", "gather", "healer", "mana", "tank-gather", "tank-position", "kicks", "census", "buffs",
                                          "healing", "cooldowns", "targets", "idle", "leaves", "follow", "abilities", "uptime", "presses") if n in sections]
