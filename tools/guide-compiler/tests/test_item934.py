#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 934 offline tests: `|havebuff <name>##<spell>` completes a row on the aura; `|petaction N` is carried.

Run: `uv run --script tools/guide-compiler/tests/test_item934.py`. Fixtures only: no DB, no client, no model call.
"""

import importlib.util
import os
import sys
from collections import Counter

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)

G = {"source": "zygor", "guide": "G\\One"}

# StartersHorde.lua, Death Knight Starter (quest 12641).
EYE = """step
click Eye of Acherus Control Mechanism##191609
Take Control of the Eye of Acherus |havebuff The Eye of Acherus##51852 |goto Plaguelands: The Scarlet Enclave/0 52.16,35.18 |q 12641
step
_Go Northeast:_
|tip If you stay floating high enough, the soldiers will not attack you.
Use the "Siphon of Acherus" ability |petaction 1
|tip Get near the floating red arrow.
Analyze the New Avalon Forge |q 12641/1
"""

COUNT = """step
Get 3 Stacks |havebuff 3 Defend##62552 |q 29871/1
"""

NAMED = """step
Use the Tag Troll ability |petaction Tag Troll
Tag Trolls |q 26293/1
"""


def parse(body, stats=None):
    return cg.parse_zygor_steps(G, body, None, stats)


def complete_rows(r):
    return [(c["kind"], c["arg1"], c["arg2"], c["op"]) for c in r["conditions"] if c["role"] == "complete"]


def test_havebuff_goal_completes_on_the_aura():
    st = Counter()
    recs = parse(EYE, st)
    (take,) = [r for r in recs if r["order"] == 0 and r["action"] == "objective"]
    assert take["quest_id"] == 12641 and take["objective_index"] is None
    assert complete_rows(take) == [("aura", 51852, None, None)]
    assert st["havebuff_rows"] == 1


def test_havebuff_count_is_kept():
    (r,) = parse(COUNT)
    assert complete_rows(r) == [("aura", 62552, 3, ">=")]


def test_petaction_slot_is_carried_on_the_bound_use_row():
    st = Counter()
    recs = parse(EYE, st)
    (use,) = [r for r in recs if r["order"] == 1 and r["action"] == "use"]
    assert use.get("bound") and (use["quest_id"], use["objective_index"]) == (12641, 1)
    assert use["pet_action"] == 1
    assert st["pet_action_rows"] == 1


def test_named_petaction_has_no_slot():
    recs = parse(NAMED)
    assert all("pet_action" not in r for r in recs)


def test_sql_writes_pet_action_only_behind_the_flag():
    recs = parse(EYE)
    (use,) = [r for r in recs if r["order"] == 1 and r["action"] == "use"]
    assert ",pet_action" not in cg.step_insert_sql(1, use)
    assert ",pet_action" in cg.step_insert_sql(1, use, None, True)
    assert cg.step_insert_sql(1, use, None, True).rstrip().endswith(",1);")


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
