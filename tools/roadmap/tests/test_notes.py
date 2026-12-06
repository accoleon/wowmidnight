"""The item notes are an append-only history (schema 19, item_notes): `record --note` appends, retiring keeps the text."""
import json
import sqlite3

import pytest

from conftest import items, rec, rm


def notes_json(cli, num):
    return json.loads(cli("show", num, "--json")[1])[0]["notes"]


def test_two_records_a_queue_failure_and_a_judge_note_all_stay_readable(master, root, cli):
    master([rec(5)])
    cli("record", 5, "--note", "decided: route A")
    cli("record", 5, "--note", "HAND-OFF: run 2 pending")
    cli("record", 5, "--lifecycle", "in-progress", "--note-by", "queue", "--note",
        "queue: promote failed; batch rolled back to abc123")
    cli("record", 5, "--note-by", "queue", "--note", "queue: judge deferred (quota)")
    cli("record", 5, "--note-by", "queue", "--note", "queue: judge deferred (quota)")   # a repeat: no new entry
    rc, out, _ = cli("show", 5)
    assert rc == 0
    for text in ("decided: route A", "HAND-OFF: run 2 pending", "queue: promote failed; batch rolled back to abc123",
                 "queue: judge deferred (quota)"):
        assert text in out
    assert out.index("decided: route A") < out.index("HAND-OFF") < out.index("promote failed") < out.index("judge deferred")
    assert out.count("judge deferred") == 1
    notes = notes_json(cli, 5)
    assert [n["author"] for n in notes] == ["session", "session", "queue", "queue"]
    assert [n["id"] for n in notes] == sorted(n["id"] for n in notes)
    assert all(n["superseded_by"] is None and n["session"] == "test-session" for n in notes)
    assert " queue test-ses: queue: promote failed" in out
    assert items(root)[5]["note"] == "queue: judge deferred (quota)"
    assert json.loads(cli("show", 5, "--json")[1])[0]["note"] == "queue: judge deferred (quota)"
    assert json.loads(cli("list", "--json", "--fields", "num,note,notes", "--status", "in-progress")[1])[0]["note"] \
        == "queue: judge deferred (quota)"
    log = json.loads(cli("log", 5, "--json")[1])
    assert sum(1 for r in log if r["field"] == "note") == 4


def test_the_author_defaults_to_human_without_a_session(master, root, cli, monkeypatch):
    master([rec(5)])
    monkeypatch.delenv("ROADMAP_SESSION")
    for name in ("CLAUDE_CODE_SESSION_ID", "CLAUDE_SESSION_ID", "PI_SESSION_ID"):
        monkeypatch.delenv(name, raising=False)
    cli("record", 5, "--note", "by hand")
    assert [(n["author"], n["session"]) for n in notes_json(cli, 5)] == [("human", "")]


def test_note_by_needs_note(master, cli):
    master([rec(5)])
    rc, _, err = cli("record", 5, "--note-by", "queue", "--what", "x")
    assert rc == 2 and "--note-by needs --note" in err


def test_supersede_and_clear_keep_the_text_marked(master, root, cli):
    master([rec(5)])
    cli("record", 5, "--note", "one")
    cli("record", 5, "--note", "two")
    cli("record", 5, "--note", "three")
    ids = [n["id"] for n in notes_json(cli, 5)]
    assert cli("record", 5, "--supersede-note", str(ids[0]))[0] == 0
    notes = notes_json(cli, 5)
    assert notes[0]["superseded_by"] == 0 and notes[1]["superseded_by"] is None
    rc, out, _ = cli("record", 5, "--supersede-note", str(ids[1]), "--note", "two, corrected")
    assert rc == 0
    notes = notes_json(cli, 5)
    new_id = notes[-1]["id"]
    assert notes[1]["superseded_by"] == new_id and notes[-1]["text"] == "two, corrected"
    out = cli("show", 5)[1]
    assert "one  (retired)" in out and f"two  (superseded by #{new_id})" in out
    assert items(root)[5]["note"] == "two, corrected"
    assert cli("record", 5, "--clear-note")[0] == 0
    notes = notes_json(cli, 5)
    assert [n["text"] for n in notes] == ["one", "two", "three", "two, corrected"]
    assert all(n["superseded_by"] is not None for n in notes)
    assert items(root)[5]["note"] == ""
    rc, out, _ = cli("record", 5, "--clear-note")
    assert rc == 0 and "unchanged" in out
    log = json.loads(cli("log", 5, "--json")[1])
    assert any(r["field"] == "note.retired" and r["before"] == "three" and r["after"] == "retired" for r in log)
    rc, _, err = cli("record", 5, "--supersede-note", "9999")
    assert rc == 2 and "no note #9999" in err


def test_note_empty_clears_and_add_and_done_append(master, root, cli):
    master([rec(5)])
    cli("add", "--num", 6, "--what", "w", "--note", "first")
    assert [n["text"] for n in notes_json(cli, 6)] == ["first"]
    cli("record", 6, "--note", "")
    assert items(root)[6]["note"] == "" and len(notes_json(cli, 6)) == 1
    cli("done", 5, "--evidence", "e", "--note", "shipped")
    assert items(root)[5]["note"] == "shipped"


def downgrade_to_18(root, notes):
    """The master as schema 18 stored it: one `items.note` column, no item_notes table."""
    with sqlite3.connect(rm.db_path(str(root))) as con:
        con.execute("DROP TABLE item_notes")
        for num, text in notes.items():
            con.execute("UPDATE items SET note = ? WHERE num = ?", (text, num))
        con.execute("PRAGMA user_version = 18")


def test_migration_turns_each_old_note_into_one_first_entry(master, root, cli):
    master([rec(1), rec(2), rec(3)])
    with sqlite3.connect(rm.db_path(str(root))) as con:   # an event stamps item 2's last note write
        con.execute("INSERT INTO item_events (at, session, verb, item, field, before, after)"
                    " VALUES ('2026-03-04T05:06:07Z', 's', 'record', 2, 'note', '', 'older')")
    downgrade_to_18(root, {1: "decided: x; held: y", 2: "older"})
    assert items(root)[1]["note"] == "decided: x; held: y"   # a read of the old master shows the note
    rc, out, _ = cli("migrate")
    assert rc == 0 and "upgraded from 18" in out
    with sqlite3.connect(rm.db_path(str(root))) as con:
        assert con.execute("PRAGMA user_version").fetchone()[0] == rm.SCHEMA_VERSION == 19
        rows = con.execute("SELECT num, at, session, author, text, superseded_by FROM item_notes ORDER BY id").fetchall()
        assert con.execute("SELECT COUNT(*) FROM items WHERE note <> ''").fetchone()[0] == 0
    assert [(r[0], r[2], r[3], r[4], r[5]) for r in rows] == [(1, "", "human", "decided: x; held: y", None),
                                                              (2, "", "human", "older", None)]
    assert rows[1][1] == "2026-03-04T05:06:07Z" and rows[0][1] > "2026-03-04"
    assert items(root)[1]["note"] == "decided: x; held: y" and items(root)[3]["note"] == ""
    assert cli("check")[0] == 0
    cli("record", 1, "--note", "later")
    assert [n["text"] for n in notes_json(cli, 1)] == ["decided: x; held: y", "later"]


def test_a_write_to_an_old_master_migrates_it_first(master, root, cli):
    master([rec(1)])
    downgrade_to_18(root, {1: "old note"})
    cli("record", 1, "--note", "new note")
    assert [n["text"] for n in notes_json(cli, 1)] == ["old note", "new note"]


def test_dump_import_round_trip_is_lossless(master, root, cli, capsys, tmp_path):
    master([rec(1), rec(2)])
    cli("record", 1, "--note", "a")
    cli("record", 1, "--note-by", "queue", "--note", "queue: failed")
    cli("record", 1, "--note", "b")
    cli("record", 1, "--supersede-note", "1")
    cli("record", 2, "--note", "other")
    cli("record", 2, "--clear-note")
    dump = cli("dump")[1]
    kinds = [json.loads(line).get("kind") for line in dump.splitlines()]
    assert kinds[:2] == [None, None] and kinds[2:6] == ["note"] * 4 and "note" not in kinds[6:]
    assert "note" not in json.loads(dump.splitlines()[0])
    src = tmp_path / "dump.jsonl"
    src.write_text(dump)
    assert cli("import", src)[0] == 0
    assert cli("dump")[1] == dump
    assert notes_json(cli, 1)[0]["superseded_by"] == 0
    assert cli("check")[0] == 0


def test_import_accepts_an_old_dump_whose_item_line_carries_a_note(root, cli, tmp_path):
    src = tmp_path / "old.jsonl"
    src.write_text(json.dumps({**rec(1), "note": "legacy"}) + "\n" + json.dumps(rec(2)) + "\n")
    assert cli("import", src)[0] == 0
    notes = notes_json(cli, 1)
    assert [(n["author"], n["text"], n["superseded_by"]) for n in notes] == [("human", "legacy", None)]
    assert notes_json(cli, 2) == []


def test_check_flags_a_note_pointing_nowhere(master, root, cli):
    master([rec(1), rec(2)])
    cli("record", 1, "--note", "a")
    cli("record", 2, "--note", "b")
    with sqlite3.connect(rm.db_path(str(root))) as con:
        con.execute("UPDATE item_notes SET superseded_by = 77 WHERE num = 1")
        con.execute("UPDATE item_notes SET superseded_by = 1 WHERE num = 2")
    rc, out, _ = cli("check")
    assert rc == 1 and "superseded_by #77 points nowhere" in out and "belongs to item #1" in out
    with sqlite3.connect(rm.db_path(str(root))) as con:
        con.execute("PRAGMA foreign_keys = OFF")
        con.execute("DELETE FROM items WHERE num = 2")
    rc, out, _ = cli("check")
    assert rc == 1 and "no such item #2" in out


def test_import_refuses_a_note_for_a_missing_item(root, cli, tmp_path):
    src = tmp_path / "bad.jsonl"
    src.write_text(json.dumps(rec(1)) + "\n" + json.dumps({"kind": "note", "id": 1, "num": 9, "at": "t", "session": "",
                                                           "author": "human", "text": "x", "superseded_by": None}) + "\n")
    rc, _, err = cli("import", src)
    assert rc == 2 and "no such item #9" in err


@pytest.mark.parametrize("line", [
    {"kind": "note", "id": 1, "num": 1},
    {"kind": "note", "id": 1, "num": 1, "at": "t", "session": "", "author": "robot", "text": "x", "superseded_by": None},
])
def test_import_refuses_a_malformed_note_line(root, cli, tmp_path, line):
    src = tmp_path / "bad.jsonl"
    src.write_text(json.dumps(rec(1)) + "\n" + json.dumps(line) + "\n")
    assert cli("import", src)[0] == 2
