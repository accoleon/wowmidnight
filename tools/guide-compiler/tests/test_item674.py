#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 674 offline tests: the leftover `|complete` atoms typed - `always`, `money`, `wmo_area`, quoted quest ranges and
long quest lists, multi-id `itemcount`, the folded constants (battle pets, commendation bonus, unfilled quest calls).

Run: `uv run --script tools/guide-compiler/tests/test_item674.py`. No DB, no client, no model call.
"""

import importlib.util
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)


@pytest.fixture(autouse=True)
def resolver():
    r = cg.CondResolver(subzones={"molten core": [2717]},
                        wmo_areas={"stormstout brewhall": [56034, 55238], "the molten core": [26770]},
                        overrides=[("subzone", "Zskera Vault: Az", [], "no row")])
    cg.set_cond_resolver(r)
    yield r
    cg.set_cond_resolver(None)


def rows(text):
    return [(r["alt"], r["kind"], r["arg1"], r["arg2"], r["op"], r["negate"]) for r in cg.parse_condition(text)]


def test_money_is_copper_in_arg2():
    assert rows("_G.GetMoney() >= 100000") == [(0, "money", None, 100000, ">=", 0)]
    assert rows("GetMoney() < 5") == [(0, "money", None, 5, "<", 0)]


def test_money_outside_the_int_column_stays_unparsed():
    assert rows("GetMoney() >= 3000000000")[0][1] == "unparsed"


@pytest.mark.parametrize("text", ['ZGV:GetReputation("The Tillers").hasBonus', "ZGV:GetReputation('Shado-Pan').hasBonus",
                                  "ZGV:GetReputation(1272).hasBonus"])
def test_commendation_bonus_is_never(text):
    assert rows(text) == [(0, "never", None, None, None, 0)]
    assert cg.parse_condition(text)[0]["raw"] == text


def test_friendrep_rewrite_still_typed():
    assert rows("ZGV:GetReputation(2640).friendRep >= 100") == [(0, "reputation_value", 2640, 100, ">=", 0)]


@pytest.mark.parametrize("text", ["false or completedq(,,,)", "completedq(,)", "haveq()", "readyq(,,)"])
def test_unfilled_quest_call_is_never(text):
    assert rows(text) == [(0, "never", None, None, None, 0)]


def test_battle_pet_gate_skips_the_step():
    # the Snail Racing gate folds false: the step's `only` is one never row
    assert rows("petlevel(3235) >= 25 and not completedq(74952)") == [(0, "never", None, None, None, 0)]
    assert rows("activepet(1776)") == [(0, "never", None, None, None, 0)]
    assert rows("not haspet(2136)") == []           # true: no condition


def test_subzone_falls_back_to_wmo_area(resolver):
    assert rows('subzone("Molten Core")') == [(0, "area_sub", 2717, None, None, 0)]
    assert rows('subzone("The Molten Core")') == [(0, "wmo_area", 26770, None, None, 0)]
    assert rows('subzone("Stormstout Brewhall")') == [(0, "wmo_area", 55238, None, None, 0)]   # the lowest id
    assert not resolver.missing


def test_subzone_override_still_wins():
    assert rows('subzone("Zskera Vault: Az")')[0][1] == "unparsed"


def test_unknown_subzone_is_a_miss(resolver):
    assert rows('subzone("Nowhere At All")')[0][1] == "unparsed"
    assert resolver.missing[("subzone", "Nowhere At All")] == 1


def test_quoted_ranges_expand_in_completedq_and_haveq():
    assert rows("haveq('10-12',20)") == [(i, "quest_active", q, None, None, 0) for i, q in enumerate((10, 11, 12, 20))]
    assert rows("completedq(1,'3-4')") == [(i, "quest_completed", q, None, None, 0) for i, q in enumerate((1, 3, 4))]


def test_readyq_takes_no_range():
    # Parser.lua readyq looks each argument up as an id; a range string matches nothing there
    assert rows("readyq('1-3')")[0][1] == "unparsed"


def test_quoted_quest_objective_stays_unparsed():
    assert rows('completedq("123/2")')[0][1] == "unparsed"


def test_long_quest_list_is_typed():
    ids = list(range(84371, 84371 + 18))
    got = rows("haveq(%s)" % ",".join(map(str, ids)))
    assert got == [(i, "quest_active", q, None, None, 0) for i, q in enumerate(ids)]
    got = rows(" or ".join("haveq(%d)" % q for q in ids))
    assert len(got) == 18 and {r[1] for r in got} == {"quest_active"}


def test_or_over_the_or_cap_stays_unparsed():
    assert rows("haveq('1-%d')" % (cg.COND_MAX_OR_ALTS + 1))[0][1] == "unparsed"


def test_and_product_keeps_its_cap():
    text = "(%s) and (%s)" % (" or ".join("level == %d" % i for i in range(1, 6)),
                              " or ".join("haveq(%d)" % i for i in range(1, 5)))
    assert rows(text)[0][1] == "unparsed"       # 5 x 4 = 20 alternatives > COND_MAX_ALTS


def test_itemcount_several_ids():
    assert rows("itemcount(1,2,3) >= 1") == [(i, "item", q, 0, ">", 0) for i, q in enumerate((1, 2, 3))]
    assert rows("itemcount(1,2) > 0") == [(0, "item", 1, 0, ">", 0), (1, "item", 2, 0, ">", 0)]
    assert rows("itemcount(1,2) == 0") == [(0, "item", 1, 0, ">", 1), (0, "item", 2, 0, ">", 1)]
    assert rows("itemcount(1,2)") == [(0, "item", 1, 0, ">", 0), (1, "item", 2, 0, ">", 0)]
    assert rows("itemcount(1,2) >= 2")[0][1] == "unparsed"


def test_itemcount_one_id_unchanged():
    assert rows("itemcount(5) >= 2") == [(0, "item", 5, 2, ">=", 0)]
    assert rows("itemcount(5)") == [(0, "item", 5, 0, ">", 0)]


def test_complete_true_is_an_always_row():
    got = cg.line_conditions("Starting Dailies |complete true")
    assert [(r["role"], r["kind"], r["raw"]) for r in got] == [("complete", "always", "true")]
    got = cg.line_conditions("Foo |complete true or haveq(5) |only if level > 3")
    assert [(r["role"], r["kind"]) for r in got] == [("only", "level"), ("complete", "always")]


def test_only_true_is_still_no_row():
    assert cg.line_conditions("Foo |only if true") == []


def test_complete_true_on_a_bound_row_keeps_the_objectives():
    got = cg.line_conditions("Kill |complete true", extra_complete=["countremains(100,1) == 0"])
    assert [(r["role"], r["kind"]) for r in got] == [("complete", "objective_remaining")]


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
