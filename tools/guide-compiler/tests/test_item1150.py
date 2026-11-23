#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 1150 offline tests: Zygor `|confirm` goals and id-less same-named clicks.

A questing `|confirm` line with no `|next` completes `always` (or the expression `confirm-overrides.tsv` names), a
dungeon `|confirm` line compiles no row, `|confirm |next` is unchanged, and an id-less `click <name>` resolves by its
unique name, or, when the name is ambiguous, by the spawn nearest the row's point within CLICK_NAME_SPAWN_RADIUS.

Run: `uv run --script tools/guide-compiler/tests/test_item1150.py`. Fixtures only: no DB, no client, no model call.
"""

import importlib.util
import os
import sys
from collections import Counter, defaultdict

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)

MAP = 900
FLOOR1 = (MAP, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0, 1000.0, 1000.0)
UIMAP = {"by_name": {"Test Keep": [101]}, "by_map": {MAP: [101]}, "by_id": {101: FLOOR1},
         "by_uid_map": {(101, MAP): FLOOR1}, "lfg_by_id": {}, "lfg_by_name": {}}

GUIDE = {"source": "zygor", "guide": "Leveling Guides\\G\\One"}
DUNGEON = {"source": "zygor", "guide": "Dungeon Guides\\Test Keep", "display_name": "Test Keep", "ui_map": 101,
           "lfg_id": None, "faction": "Both", "level_min": 10, "level_max": 20}

GAMEOBJECTS = {540373: "Translocation Portal", 540376: "Translocation Portal", 180602: "Translocation Portal",
               700001: "Lone Lever", 700002: "Unspawned Lever"}


def go_index(spawned=(540373, 540376, 700001)):
    names = defaultdict(set)
    for entry, name in GAMEOBJECTS.items():
        names[name].add(entry)
    return set(GAMEOBJECTS), names, dict(GAMEOBJECTS), {}, set(spawned)


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    monkeypatch.setattr(cg, "_CONFIRM_OVERRIDES", [])
    for c in (cg.CONFIRM_CLASS_COUNT, cg.CONFIRM_OVERRIDES_USED, cg.CLICK_NEAREST, cg.CONFIRM_ALWAYS_ROWS,
              cg.CLICK_NAME_AMBIGUOUS):
        c.clear()
    cg.CONFIRM_CLASS_SAMPLES.clear()


def parse(body, guide=GUIDE, index=None):
    return cg.parse_zygor_steps(guide, body, index if index is not None else go_index(), Counter())


def complete(rec):
    return [(c["kind"], c["raw"]) for c in rec["conditions"] if c["role"] == "complete"]


PORTAL = """step
click Translocation Portal
|tip Upstairs inside the building.
Click Here to Continue |confirm |goto Isle of Quel Danas (Intro)/0 44.76,23.83 |q 86848
"""


def test_questing_confirm_row_is_always():
    recs = parse(PORTAL)
    row = next(r for r in recs if r["quest_id"] == 86848)
    assert row["action"] == "objective"
    assert complete(row) == [("always", "true")]
    assert cg.CONFIRM_CLASS_COUNT == Counter({"after_action": 1})      # the step's `click` line is the action
    assert cg.CONFIRM_ALWAYS_ROWS == [(GUIDE["guide"], 0, 86848)]


def test_confirm_after_an_action_line_is_tagged_after_action():
    recs = parse("""step
talk Bob##5
Click Here After Talking |confirm |goto Elwynn Forest/0 40,41 |q 77
""")
    assert complete(recs[-1]) == [("always", "true")]
    assert cg.CONFIRM_CLASS_COUNT["after_action"] == 1
    assert cg.CONFIRM_CLASS_SAMPLES["after_action"][0].endswith("|q 77")


def test_override_replaces_always(monkeypatch):
    monkeypatch.setattr(cg, "_CONFIRM_OVERRIDES", [("Leveling Guides\\G\\*", "Click Here to Continue", "completedq(86999)")])
    row = next(r for r in parse(PORTAL) if r["quest_id"] == 86848)
    assert [c["kind"] for c in row["conditions"] if c["role"] == "complete"] != ["always"]
    assert complete(row)
    assert cg.CONFIRM_CLASS_COUNT == Counter({"override": 1})
    assert cg.CONFIRM_OVERRIDES_USED == {0}


def test_override_file_parses(tmp_path):
    f = tmp_path / "o.tsv"
    f.write_text("# header\n\nG*\tClick Here\tcompletedq(5)\n")
    assert cg.load_confirm_overrides(str(f)) == [("G*", "Click Here", "completedq(5)")]
    assert cg.load_confirm_overrides(str(tmp_path / "missing")) == []
    f.write_text("G*\tonly two\n")
    with pytest.raises(SystemExit):
        cg.load_confirm_overrides(str(f))
    assert cg.load_confirm_overrides() == []            # the shipped file: a header and no rows


def test_header_and_choice_classes():
    recs = parse("""step
Click Here to Skip |confirm always |goto Elwynn Forest/0 40,41 |q 5
step
Click Here to Load the Guide |confirm |loadguide "Leveling Guides\\X" |goto Elwynn Forest/0 40,41 |q 6
""")
    assert cg.CONFIRM_CLASS_COUNT == Counter({"header": 1, "choice": 1})
    header, loadguide = recs
    assert complete(header) == [("always", "true")]
    assert complete(loadguide) == []            # `|loadguide` keeps what it always did: a plain row


def test_confirm_next_is_unchanged():
    body = """step
Click Here to Skip |confirm |next "Lbl" |goto Elwynn Forest/0 40,41 |q 5
"""
    recs = parse(body)
    assert [complete(r) for r in recs] == [[]]
    assert cg.CONFIRM_ALWAYS_ROWS == []


def test_confirm_with_its_own_complete_or_a_real_action_keeps_its_condition():
    recs = parse("""step
Click Here After Making the Choices |confirm |goto Elwynn Forest/0 40,41 |complete completedq(28202)
step
accept Assault Quest |confirm |goto Elwynn Forest/0 40,41 |or
""")
    assert [c["kind"] for c in recs[0]["conditions"] if c["role"] == "complete"] == ["quest_completed"]
    assert complete(recs[1]) == []
    assert cg.CONFIRM_CLASS_COUNT["wait_event"] == 1 and not cg.CONFIRM_ALWAYS_ROWS


def test_dungeon_confirm_gives_no_row():
    body = """step
kill 1 Boss##123 |goto Test Keep/1 50.00,50.00
Click Here After Defeating the Boss |confirm |goto Test Keep/1 50.00,50.00
"""
    stats = Counter()
    recs, _row = cg.parse_zygor_dungeon_steps(DUNGEON, body, UIMAP, None, stats)
    assert [r["action"] for r in recs] == ["kill"]
    assert not [r for r in recs if "|confirm" in r["raw"]]
    assert stats["confirm_instance_dropped"] == 1


def test_confirm_inside_an_instance_gives_no_row(monkeypatch):
    monkeypatch.setitem(cg.MAP_GOTO_INSTANCES, cg._norm_lfg_name("The Deadmines"), 36)
    body = """step
Enter the Deadmines |goto The Deadmines |noway |c |q 26320
step
Click Here After the Fight |confirm |q 91
"""
    stats = Counter()
    recs = cg.parse_zygor_steps(GUIDE, body, None, stats)
    assert not [r for r in recs if "|confirm" in r["raw"]]
    assert stats["confirm_instance_dropped"] == 1


def test_idless_click_resolves_by_unique_name():
    recs = parse("""step
click Lone Lever
|tip Behind the door.
Pull it |goto Elwynn Forest/0 40,41
""")
    click = recs[0]
    assert (click["action"], click["gameobject_id"], click["quest_id"]) == ("click", 700001, None)
    assert click["coords"] is not None          # the block's point


def test_idless_click_on_an_unspawned_unique_name_stays_unresolved():
    recs = parse("""step
click Unspawned Lever
Pull it |goto Elwynn Forest/0 40,41
""")
    assert all(r["action"] != "click" for r in recs)


def test_capitalised_click_prose_is_never_a_click():
    recs = parse("""step
Click Lone Lever |goto Elwynn Forest/0 40,41
""")
    assert all(r["action"] != "click" for r in recs)


# --- the ambiguous name: nearest spawn within the radius ---------------------------------------------------

def locate(records, uimap_index, librover, overrides):
    """A stand-in for `locate_records`: the point `Zone/floor x,y` is the world point (x, y) on map 2858."""
    for r in records:
        if r.get("coords"):
            r.update({"map_id": 2858, "world_x": r["coords"]["x"], "world_y": r["coords"]["y"], "loc_source": "zone"})
    return Counter(), Counter(), set()


def pending(records):
    return [r for r in records if "_click_pending" in r]


def passes(monkeypatch, records, spawns):
    monkeypatch.setattr(cg, "locate_records", locate)
    monkeypatch.setattr(cg, "world_points", lambda db, kind, entries: spawns)
    return cg.resolve_click_name_spawns(records, {}, {}, [], "fake-db")


def portal_records():
    recs = parse(PORTAL)
    for r in recs:
        if r.get("coords"):
            r["coords"] = dict(r["coords"], x=11458.3, y=-4365.65)      # the step point, as world coordinates
    for r in pending(recs):
        r["_click_pending"]["point"] = dict(r["_click_pending"]["point"], x=11458.3, y=-4365.65)
    return recs


def test_ambiguous_name_takes_the_nearest_spawn(monkeypatch):
    recs = portal_records()
    assert len(pending(recs)) == 1
    spawns = {540373: [(2858, 11458.6, -4367.69)], 540376: [(2858, 11464.3, -4368.51)]}
    counts = passes(monkeypatch, recs, spawns)
    assert counts == Counter({"resolved": 1})
    click, confirm = recs
    assert (click["action"], click["gameobject_id"], click["quest_id"]) == ("click", 540373, None)
    assert confirm["quest_id"] == 86848 and complete(confirm) == [("always", "true")]
    assert not pending(recs)
    (guide, order, raw, entry, dist, n), = cg.CLICK_NEAREST
    assert (entry, n) == (540373, 3) and dist == pytest.approx(2.1, abs=0.1)


def test_ambiguous_name_beyond_the_radius_stays_unresolved_and_is_dropped(monkeypatch):
    recs = portal_records()
    far = 11458.3 + cg.CLICK_NAME_SPAWN_RADIUS + 5
    counts = passes(monkeypatch, recs, {540373: [(2858, far, -4365.65)], 540376: [(2859, 11458.3, -4365.65)]})
    assert counts == Counter({"unresolved": 1})
    assert [r["raw"] for r in recs] == [r["raw"] for r in recs if "|confirm" in r["raw"]]      # the click row is gone
    assert not cg.CLICK_NEAREST


def test_unresolved_pending_row_that_carried_a_quest_is_kept(monkeypatch):
    recs = parse("""step
click Translocation Portal
Pull it |q 5/1 |goto Isle of Quel Danas (Intro)/0 44.76,23.83
""")
    keep = pending(recs)
    assert keep
    counts = passes(monkeypatch, recs, {})
    assert counts["unresolved"] == len(keep)
    assert not pending(recs)


def test_no_db_leaves_pending_rows_unresolved(monkeypatch):
    recs = portal_records()
    monkeypatch.setattr(cg, "locate_records", locate)
    assert cg.resolve_click_name_spawns(recs, {}, {}, [], None) == Counter({"unresolved": 1})
    assert not pending(recs) and len(recs) == 1


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"] + sys.argv[1:]))
