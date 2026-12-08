"""The master: one sqlite file, written through `save_master`/`open_rw`, upgraded on write, every change logged
to the append-only `item_events`; `dump`/`import` are its canonical JSONL."""
import sqlite3

import pytest

from conftest import items, rec, rm


def db(root):
    return sqlite3.connect(root / rm.MASTER_REL)


def version(root):
    with db(root) as con:
        return con.execute("PRAGMA user_version").fetchone()[0]


def tables(root):
    with db(root) as con:
        return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def test_the_master_resolves_to_the_fixture_root_when_one_is_given(root):
    assert rm.master_path(str(root)) == str(root / rm.MASTER_REL)


def test_without_a_root_the_master_is_the_runtime_one(root, monkeypatch, tmp_path):
    monkeypatch.setattr(rm, "_explicit_root", False)
    assert rm.master_path(str(root)) == str(tmp_path / "runtime" / rm.MASTER_REL)
    monkeypatch.setenv("ROADMAP_DB", str(tmp_path / "x.sqlite"))
    assert rm.master_path(str(root)) == str(tmp_path / "x.sqlite")


def test_create_and_load_round_trip(master, root):
    master([rec(1, priority=2), rec(2, depends_on=[1]), rec(3, "verified")])
    got = items(root)
    assert got[2]["depends_on"] == [1] and got[1]["_blocks"] == [2] and got[1]["priority"] == 2
    assert version(root) == rm.SCHEMA_VERSION
    assert {"items", "item_deps", "item_events", "item_queue", "item_dispatch", "item_runs", "item_acceptance"} <= tables(root)


def test_save_master_writes_only_the_given_records_and_logs_each_changed_field(master, root, monkeypatch):
    master([rec(1), rec(2)])
    monkeypatch.setattr(rm, "_verb", "record")
    one = items(root)[1]
    one["depends_on"] = [2]
    rm.save_master(str(root), [one], note_fn=lambda con: rm.apply_notes(con, 1, "in review", "session", "s", [], False))
    with db(root) as con:
        ev = con.execute("SELECT verb, session, item, field, before, after FROM item_events"
                         " WHERE verb = 'record' ORDER BY field").fetchall()
    assert ev == [("record", "test-session", 1, "depends_on", "", "2"), ("record", "test-session", 1, "note", None, "in review")]


def test_save_master_refuses_a_dependency_on_a_missing_item_and_writes_nothing(master, root):
    master([rec(1)])
    one = dict(items(root)[1], depends_on=[99])
    with pytest.raises(rm.UsageError, match="inconsistent master"):
        rm.save_master(str(root), [one])
    assert items(root)[1]["note"] == "" and items(root)[1]["depends_on"] == []


def test_import_keeps_the_event_log(master, root):
    master([rec(1)])
    rm.save_master(str(root), [items(root)[1]], note_fn=lambda con: rm.apply_notes(con, 1, "n", "human", "", [], False))
    master([rec(1), rec(2)])
    with db(root) as con:
        fields = {r[0] for r in con.execute("SELECT field FROM item_events WHERE item = 1")}
    assert "note" in fields


def test_event_diff_names_items_dispatch_brief_and_runs():
    before = {"items": {1: {"note": ""}}, "dispatch": {1: dict.fromkeys(rm.DISPATCH_FIELDS[1:])},
              "brief": {}, "vplan": {}, "runs": set()}
    after = {"items": {1: {"note": "x"}, 2: {"note": ""}}, "dispatch": {}, "brief": {1: (1, "main")}, "vplan": {},
             "runs": {(7, 1, "sonnet")}}
    before["dispatch"][1]["state"] = "ready"
    assert rm.event_diff(before, after) == [(1, "note", "", "x"), (1, "dispatch.state", "ready", None),
                                            (1, "brief", None, "rev 1 (main)"), (1, "run", None, "run 7 (sonnet)")]


# ---- schema upgrades

def schema2(root, rows, deps=()):
    """A schema-2 master as it was stored: `verified` column, `partial`/`blocked` lifecycles, no runs tables."""
    path = root / rm.MASTER_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as con:
        con.executescript(
            "CREATE TABLE items (num INTEGER PRIMARY KEY, qualifier TEXT NOT NULL DEFAULT '', aliases TEXT NOT NULL"
            " DEFAULT '', lifecycle TEXT NOT NULL, priority INTEGER NOT NULL DEFAULT 3, verified TEXT NOT NULL DEFAULT"
            " 'no', note TEXT NOT NULL DEFAULT '', what TEXT NOT NULL DEFAULT '', delivered TEXT NOT NULL DEFAULT '',"
            " artifact TEXT NOT NULL DEFAULT '', pointer TEXT NOT NULL DEFAULT '', date TEXT);"
            "CREATE TABLE item_deps (num INTEGER NOT NULL, depends_on INTEGER NOT NULL, PRIMARY KEY (num, depends_on));"
            "PRAGMA user_version = 2;")
        con.executemany("INSERT INTO items (num, lifecycle, verified, what, delivered, date) VALUES (?,?,?,?,?,?)", rows)
        con.executemany("INSERT INTO item_deps VALUES (?,?)", deps)


def test_a_schema_2_master_upgrades_to_current_on_the_first_write(root):
    schema2(root, [(1, "partial", "no", "a", "", None), (2, "delivered", "yes", "", "shipped", "2026-01-01"),
                   (3, "delivered", "no", "", "shipped", "2026-01-01"), (4, "blocked", "no", "d", "", None)],
            deps=[(4, 1)])
    con = rm.open_rw(str(root))
    con.close()
    assert version(root) == rm.SCHEMA_VERSION
    got = items(root)
    assert {n: r["lifecycle"] for n, r in got.items()} == {1: "open", 2: "verified", 3: "delivered", 4: "open"}
    assert got[4]["depends_on"] == [1]
    with db(root) as con:
        assert "verified" not in {r[1] for r in con.execute("PRAGMA table_info(items)")}
    assert rm.ensure_schema(rm.connect_db(str(root / rm.MASTER_REL))) is None   # idempotent


def test_reading_an_old_master_does_not_upgrade_it(root):
    schema2(root, [(1, "open", "no", "a", "", None)])
    assert items(root)[1]["lifecycle"] == "open"
    assert rm.read_cost_tables(str(root)) == ([], [])
    assert version(root) == 2


def test_schema_12_gains_the_queue(master, root):
    master([rec(1)])
    with db(root) as con:
        con.executescript("DROP TABLE item_queue; PRAGMA user_version = 12;")
    rm.open_rw(str(root)).close()
    assert "item_queue" in tables(root) and version(root) == rm.SCHEMA_VERSION


def test_an_unknown_schema_version_is_refused(master, root):
    master([rec(1)])
    with db(root) as con:
        con.execute("PRAGMA user_version = 99")
    with pytest.raises(SystemExit):
        rm.load_master(str(root))


def test_a_schema_1_blob_dumps_as_its_own_legacy_jsonl(tmp_path):
    path = tmp_path / "v1.sqlite"
    with sqlite3.connect(path) as con:
        con.executescript(
            "PRAGMA user_version = 1;"
            "CREATE TABLE items (key TEXT PRIMARY KEY, id TEXT, qualifier TEXT, lifecycle TEXT, verified TEXT, note TEXT,"
            " what TEXT, delivered TEXT, artifact TEXT, pointer TEXT, date TEXT);"
            "CREATE TABLE numbers (key TEXT PRIMARY KEY, num INTEGER);"
            "CREATE TABLE ordering (key TEXT PRIMARY KEY, region TEXT, rank INTEGER);"
            "INSERT INTO items VALUES ('old-thing','7','','open','no','','old','','','—',NULL);"
            "INSERT INTO numbers VALUES ('old-thing',7); INSERT INTO ordering VALUES ('old-thing','open',10);")
    assert '"key": "old-thing"' in rm.dump_legacy(str(path))


# ---- dump / import / check through the CLI

def test_dump_import_round_trips_every_kind(master, root, cli, tmp_path):
    master([rec(1), rec(2, depends_on=[1])],
           runs=[{"num": 1, "phase": "run", "route": "sonnet", "started_at": "2026-01-01T00:00:00Z", "duration_s": 60,
                  "source": "manual"}],
           rates=[{"key": "pro_usd_per_month", "value": 100.0, "note": "max"}],
           briefs=[{"num": 1, "rev": 1, "created_at": "2026-01-01T00:00:00Z", "source": "main", "body": "b"}],
           vplans=[{"num": 1, "rev": 1, "verdict": "human", "created_at": "t", "source": "main", "body": "expected"}])
    rc, first, _ = cli("dump")
    assert rc == 0
    src = tmp_path / "d.jsonl"
    src.write_text(first)
    other = tmp_path / "other"
    rc, _, err = cli("--root", other, "import", src)
    assert rc == 0, err
    rc, second, _ = cli("--root", other, "dump")
    assert second == first
    assert '"kind": "rate"' in first and '"weeks_per_month"' not in first   # a default rate is not a dump line


@pytest.mark.parametrize("line,expect", [
    ('{"num": 1, "lifecycle": "open", "what": "x", "depends_on": [9]}', "depends on #9"),
    ('{"num": 1, "lifecycle": "open", "what": "x"}\n'
     '{"kind": "brief", "num": 2, "rev": 1, "created_at": "t", "source": "", "body": "b"}', "brief #2 rev 1: no such item"),
])
def test_import_refuses_a_stream_with_findings(cli, tmp_path, line, expect):
    src = tmp_path / "bad.jsonl"
    src.write_text(line + "\n")
    rc, _, err = cli("import", src)
    assert rc == 2 and expect in err


def test_check_flags_a_transit_lifecycle_nobody_holds(master, root, cli):
    master([rec(1, "promoting")])
    rc, out, _ = cli("check")
    assert rc == 1 and "promoting with no live process holding it" in out


def test_check_reads_the_pointer_archives_from_the_root(master, root, cli):
    master([rec(12, pointer="D2")])
    arch = root / rm.ARCHIVE_REL["D"]
    arch.parent.mkdir(parents=True)
    arch.write_text("prose\n| 99 | not twelve |\n")
    rc, out, _ = cli("check")
    assert rc == 1 and "does not name the item" in out


def test_where_and_vocab_need_no_master(cli, root):
    assert cli("where")[1].strip() == str(root / rm.MASTER_REL)
    rc, out, _ = cli("vocab", "--json")
    assert rc == 0 and '"region_map"' in out


def test_removed_subcommands_are_usage_errors(cli):
    assert cli("render")[0] == 2 and cli("import-legacy")[0] == 2


def test_root_is_honoured_before_and_after_the_subcommand(master, root, capsys):
    master([rec(1)])
    for argv in (["--root", str(root), "ids"], ["ids", "--root", str(root)]):
        assert rm.main(argv) == 0
        assert capsys.readouterr().out.startswith("1\topen\tP3")


def test_schema_19_queue_gains_the_conf_columns_and_keeps_its_rows(master, root):
    master([rec(1)])
    with db(root) as con:
        con.executescript("INSERT INTO item_queue (num,kind,branch,sha,approved_at,state,updated_at)"
                          " VALUES (1,'repo','work/i1','abc','t','landed','t');"
                          "ALTER TABLE item_queue DROP COLUMN conf_branch; ALTER TABLE item_queue DROP COLUMN conf_sha;"
                          "PRAGMA user_version = 19;")
    rm.open_rw(str(root)).close()
    assert version(root) == rm.SCHEMA_VERSION
    (row,) = rm._queue_rows(str(root))
    assert (row["sha"], row["conf_branch"], row["conf_sha"]) == ("abc", "", "")
