#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10", "hypothesis>=6,<7"]
# ///
"""Item 508 offline tests: the condition parser, its attachment and SQL, the location fallback.

Run: `uv run --script tools/guide-compiler/tests/test_item508.py`. No DB, no client, no model call.
"""

import importlib.util
import os
import sys

import pytest
from hypothesis import given, strategies as st

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)


def rows(text):
    return [(r["alt"], r["kind"], r["arg1"], r["arg2"], r["op"], r["negate"], r["raw"])
            for r in cg.parse_condition(text)]


@pytest.mark.parametrize("text,want", [
    ("completedq(10)", [(0, "quest_completed", 10, None, None, 0, None)]),
    ("haveq(10)", [(0, "quest_active", 10, None, None, 0, None)]),
    ("readyq(10)", [(0, "quest_ready", 10, None, None, 0, None)]),
    ("not completedq(10)", [(0, "quest_completed", 10, None, None, 1, None)]),
    ("haveq(1) or completedq(2)", [(0, "quest_active", 1, None, None, 0, None),
                                   (1, "quest_completed", 2, None, None, 0, None)]),
    ("haveq(1,2)", [(0, "quest_active", 1, None, None, 0, None), (1, "quest_active", 2, None, None, 0, None)]),
    ("itemcount(5) >= 3", [(0, "item", 5, 3, ">=", 0, None)]),
    ("itemcount(5) > 0", [(0, "item", 5, 0, ">", 0, None)]),
    ("curcount(1166)>=50", [(0, "currency", 1166, 50, ">=", 0, None)]),
    ("Alliance", [(0, "faction", 0, None, None, 0, None)]),
    ("Horde", [(0, "faction", 1, None, None, 0, None)]),
    ("KulTiran", [(0, "race", 32, None, None, 0, None)]),
    ("Rogue", [(0, "class", 4, None, None, 0, None)]),
    ("DemonHunter", [(0, "class", 12, None, None, 0, None)]),
    ("walking", [(0, "walking", None, None, None, 0, None)]),
    ("ditto", [(0, "unparsed", None, None, None, 0, "ditto")]),
    ("default", [(0, "unparsed", None, None, None, 0, "default")]),
    ("hasmount(7)", [(0, "unparsed", None, None, None, 0, "hasmount(7)")]),
    ("haspet(7)", [(0, "never", None, None, None, 0, "haspet(7)")]),        # a bot owns no battle pet
    ("achieved(1,2)", [(0, "achievement", 1, 2, None, 0, None)]),
    ("not achieved(9)", [(0, "achievement", 9, None, None, 1, None)]),
    ("questpossible", [(0, "unparsed", None, None, None, 0, "questpossible")]),
    ("factionrenown(2503) >= 5", [(0, "renown", 2503, 5, ">=", 0, None)]),
    ("scenariostage(2)", [(0, "unparsed", None, None, None, 0, "scenariostage(2)")]),
    ("itemcount(1,2) >= 3", [(0, "unparsed", None, None, None, 0, "itemcount(1,2) >= 3")]),
    ("haveq(5/2)", [(0, "unparsed", None, None, None, 0, "haveq(5/2)")]),
])
def test_census_shapes(text, want):
    assert rows(text) == want


def test_not_pushdown_de_morgan():
    # not (a or b)  ->  one alt, both negated
    assert rows("not (haveq(1) or completedq(2))") == [
        (0, "quest_active", 1, None, None, 1, None), (0, "quest_completed", 2, None, None, 1, None)]
    # not (a and b) -> two alts
    assert rows("not (haveq(1) and Horde)") == [
        (0, "quest_active", 1, None, None, 1, None), (1, "faction", 1, None, None, 1, None)]
    assert rows("not not haveq(1)") == [(0, "quest_active", 1, None, None, 0, None)]
    # a faction-split race negates to an AND of both ids
    assert rows("not Dracthyr") == [(0, "race", 52, None, None, 1, None), (0, "race", 70, None, None, 1, None)]


def test_and_distributes_over_or():
    got = rows("Horde and (haveq(1) or completedq(1))")
    assert got == [(0, "faction", 1, None, None, 0, None), (0, "quest_active", 1, None, None, 0, None),
                   (1, "faction", 1, None, None, 0, None), (1, "quest_completed", 1, None, None, 0, None)]


def test_dnf_cap_makes_one_unparsed_row():
    pairs = " and ".join(f"(haveq({i}) or completedq({i}))" for i in range(5))   # 32 alts
    got = cg.parse_condition(pairs)
    assert len(got) == 1 and got[0]["kind"] == "unparsed" and got[0]["raw"] == pairs
    ok = " and ".join(f"(haveq({i}) or completedq({i}))" for i in range(4))     # 16 alts
    assert {r["kind"] for r in cg.parse_condition(ok)} == {"quest_active", "quest_completed"}


@pytest.mark.parametrize("text", ["haveq(1", "haveq(1) $ 2", "((", "and", "a b", "f(g(1))", "x >=", "not"])
def test_malformed_is_one_unparsed_row(text):
    got = cg.parse_condition(text)
    assert [(r["kind"], r["raw"], r["alt"]) for r in got] == [("unparsed", text, 0)]


def test_deep_nesting_does_not_raise():
    text = "(" * 5000 + "walking" + ")" * 5000
    assert cg.parse_condition(text)[0]["kind"] == "unparsed"


@given(st.text(max_size=80))
def test_tokenizer_and_parser_never_raise(text):
    cg.tokenize_condition(text)
    got = cg.parse_condition(text)
    assert isinstance(got, list)
    if text.strip():     # item 745: a condition that folds to true has no rows
        assert (got or cg.compile_condition(text) is True) and all(r["kind"] for r in got)


@given(st.lists(st.sampled_from(["haveq(1)", "walking", "Horde", "not", "and", "or", "(", ")", "itemcount(2)>=1"]), max_size=12))
def test_token_soup_never_raises(parts):
    cg.parse_condition(" ".join(parts))


def test_attachment_inline_and_standalone():
    c = cg.line_conditions("collect 3 Dark Rune##20520 |q 76248 |future")
    assert [(r["role"], r["kind"]) for r in c] == [("future", "future")]
    c = cg.line_conditions("talk Bob##1 |only if Horde |complete haveq(3)")
    assert [(r["role"], r["kind"]) for r in c] == [("only", "faction"), ("complete", "quest_active")]
    # a block-level only-if is ANDed with the line's own
    c = cg.line_conditions("talk Bob##1 |only if Horde", ["haveq(1) or haveq(2)"])
    assert [(r["role"], r["alt"], r["kind"]) for r in c] == [
        ("only", 0, "quest_active"), ("only", 0, "faction"), ("only", 1, "quest_active"), ("only", 1, "faction")]


GUIDE = """step
only if haveq(9)
accept Bob##100 |q 55 |goto Elwynn Forest 40,40
talk Al##5 |only if walking |future
step
kill Wolf##7 |q 56/1 |complete itemcount(8) >= 2
"""


def test_standalone_only_attaches_to_every_record_of_its_step():
    recs = cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, GUIDE)
    by_order = {}
    for r in recs:
        by_order.setdefault(r["order"], []).append(r)
    assert len(by_order[0]) == 2
    for r in by_order[0]:
        assert any(c["role"] == "only" and c["kind"] == "quest_active" and c["arg1"] == 9 for c in r["conditions"])
    assert not any(c["kind"] == "future" for c in by_order[0][0]["conditions"])
    assert any(c["kind"] == "future" for c in by_order[0][1]["conditions"])
    assert [(c["role"], c["kind"], c["arg1"], c["arg2"], c["op"]) for c in by_order[1][0]["conditions"]] == [
        ("complete", "item", 8, 2, ">=")]


def test_sql_conditions_by_id_for_one_step():
    # item 745: the step names its conditions by content-hashed id; the rows are in bot_condition (owner 'guide')
    recs = cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, GUIDE)
    lines = list(cg.routes_sql_lines(recs, {}, [], []))
    assert "DELETE FROM bot_condition WHERE owner = 'guide';\n" in lines
    steps = [i for i, l in enumerate(lines) if l.startswith("INSERT INTO bot_guide_step ")]
    conds = [i for i, l in enumerate(lines) if l.startswith("INSERT INTO bot_condition")]
    assert conds and min(conds) > max(steps)
    q9 = cg.condition_id(cg.condition_key([dict(alt=0, kind="quest_active", arg1=9, arg2=None, arg3=None, op=None,
                                                 negate=0, raw=None)]), {})
    assert recs[0]["only_cond"] == q9
    assert ("INSERT INTO bot_condition (owner,cond_id,alt,kind,arg1,arg2,arg3,op,negate,raw) "
            "VALUES ('guide',%d,0,'quest_active',9,NULL,NULL,NULL,0,NULL);\n" % q9) in lines
    assert sum(1 for l in lines if ("'guide',%d," % q9) in l) == 1          # one copy however many steps share it


def test_dungeon_rows_get_no_condition_inserts():
    d = {"source": "zygor", "guide": "D", "order": 0, "action": "kill", "instance_map": 90,
         "conditions": [{"role": "only", "alt": 0, "kind": "future", "arg1": None, "arg2": None,
                         "op": None, "negate": 0, "raw": None}]}
    assert not [l for l in cg.routes_sql_lines([d], {}, [], []) if "step_condition (" in l]


# --- location fallback -------------------------------------------------------------------------

def lrec(order, **kw):
    base = {"source": "zygor", "guide": "G", "faction": "Both", "order": order, "action": "objective",
            "instance_map": None, "coords": None, "quest_id": None, "npc_id": None, "objective_index": None,
            "loc_source": None}
    base.update(kw)
    return base


def placed(order, m, x, y):
    return lrec(order, map_id=m, world_x=x, world_y=y, floor=0, loc_source="zone")


def test_fallback_order_npc_then_poi_then_stand():
    recs = [placed(0, 0, 100.0, 100.0),
            lrec(1, action="kill", npc_id=7, quest_id=5),                   # npc spawn beats the poi
            lrec(2, action="accept", quest_id=6),                           # giver spawn
            lrec(3, action="kill", quest_id=8, objective_index=2),          # poi blob objective 1 (0-based)
            lrec(4, action="kill", quest_id=9),                             # quest-wide poi (-1)
            lrec(5, action="talk")]                                         # nothing -> stand
    givers = {6: {"S": {60}, "E": set()}}
    spawns = {7: [(0, 500.0, 500.0), (0, 110.0, 100.0), (1, 100.0, 100.0)], 60: [(0, 1.0, 2.0)]}
    pois = {5: {-1: [(0, 0, 9.0, 9.0)]}, 8: {1: [(0, 0, 40.0, 50.0)], -1: [(1, 0, 0.0, 0.0)]},
            9: {-1: [(3, 1, 7.0, 7.0), (4, 0, 8.0, 8.0)]}}
    counts = cg.fallback_locations(recs, givers, spawns, pois)
    got = [(r["loc_source"], r.get("map_id"), r.get("world_x"), r.get("world_y")) for r in recs[1:]]
    assert got == [("npc", 0, 110.0, 100.0), ("npc", 0, 1.0, 2.0), ("poi", 0, 40.0, 50.0),
                   ("poi", 0, 8.0, 8.0), ("stand", None, None, None)]
    assert counts == {"npc": 2, "poi": 2, "stand": 1}


def test_fallback_npc_without_neighbour_needs_a_single_map():
    one = lrec(0, action="kill", npc_id=1)
    many = lrec(1, action="kill", npc_id=2)
    cg.fallback_locations([one, many], {}, {1: [(0, 5.0, 5.0), (0, 1.0, 1.0)], 2: [(0, 1.0, 1.0), (1, 1.0, 1.0)]}, {})
    assert (one["loc_source"], one["world_x"]) == ("npc", 1.0)
    assert many["loc_source"] == "stand"


def test_fallback_leaves_located_and_dungeon_rows_alone():
    z, d, u = placed(0, 0, 1.0, 1.0), lrec(1, instance_map=90), lrec(2, loc_source="unresolved", npc_id=3)
    cg.fallback_locations([z, d, u], {}, {3: [(0, 9.0, 9.0)]}, {})
    assert z["loc_source"] == "zone" and d["loc_source"] is None and u["loc_source"] == "npc"


def test_fallback_auto_complete_turnin_stands():
    # A turn-in of a quest with QUEST_FLAGS_AUTO_COMPLETE completes from the quest log: no ender spawn,
    # no POI. Its accept, and a turn-in of a quest without the flag, still go to the giver/ender.
    recs = [placed(0, 0, 100.0, 100.0),
            lrec(1, action="accept", quest_id=27829),
            lrec(2, action="turnin", quest_id=27829),
            lrec(3, action="turnin", quest_id=27830, npc_id=70),
            lrec(4, action="turnin", quest_id=6)]
    givers = {27829: {"S": {60}, "E": {60}}, 27830: {"S": set(), "E": {70}}, 6: {"S": set(), "E": {60}}}
    spawns = {60: [(0, 1.0, 2.0)], 70: [(0, 3.0, 4.0)]}
    pois = {27829: {-1: [(0, 0, 9.0, 9.0)]}}
    counts = cg.fallback_locations(recs, givers, spawns, pois, frozenset({27829, 27830}))
    got = [(r["loc_source"], r.get("map_id"), r.get("world_x")) for r in recs[1:]]
    assert got == [("npc", 0, 1.0), ("stand", None, None), ("stand", None, None), ("npc", 0, 1.0)]
    assert counts == {"npc": 2, "stand": 2, "stand_auto_complete": 2}


def test_fallback_auto_complete_leaves_a_located_turnin_alone():
    z = lrec(0, action="turnin", quest_id=5, map_id=0, world_x=1.0, world_y=1.0, floor=0, loc_source="zone")
    cg.fallback_locations([z], {}, {}, {}, frozenset({5}))
    assert (z["loc_source"], z["world_x"]) == ("zone", 1.0)


def test_auto_complete_quests_reads_the_flag(monkeypatch):
    class W:
        def quest_flags(self, q):
            return {1: 0x10000 | 0x8, 2: 0x8, 3: None}.get(q)
    monkeypatch.setattr(cg, "tc_world", lambda db: W())
    assert cg.auto_complete_quests("db", {1, 2, 3, 4}) == {1}
    assert cg.auto_complete_quests("db", set()) == frozenset()
    monkeypatch.setattr(cg, "tc_world", lambda db: None)
    assert cg.auto_complete_quests("db", {1}) is None


def test_db_loaders_with_fake_subprocess(monkeypatch):
    calls = []

    def fake(db_cmd, sql, width):
        calls.append(sql)
        if "quest_poi" in sql:
            return [["8", "1", "3", "0", "40.5", "50.5"]]
        return []
    monkeypatch.setattr(cg, "_db_rows", fake)
    assert cg.load_quest_pois("db", {8}) == {8: {1: [(3, 0, 40.5, 50.5)]}}
    assert "quest_poi_points" in calls[0]


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
