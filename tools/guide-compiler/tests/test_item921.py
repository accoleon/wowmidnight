#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 921 offline tests: a capitalised text goal line covered by a bound action line emits no row.

Zygor looks a line's first word up in GOALTYPES case-sensitively and every goal type is lowercase, so
`Slay #8# Prowlers ... |q 52/1` is the step's progress text, not a kill.

Run: `uv run --script tools/guide-compiler/tests/test_item921.py`. Fixtures only: no DB, no client, no model call.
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

ELWYNN_52 = """step
label "Prowlers_Or_Forest_Wolves"
kill Prowler##118+
kill Gray Forest Wolf##1922+
Slay #8# Prowlers or Forest Wolves |q 52/1 |goto Elwynn Forest/0 80.9,61.5
You can find more around [87.8,64.7]
"""

MARDUM_39049 = """step
kill Inquisitor Baleful##93105
Slay Inquisitor Baleful & Take His Power |q 39049/1 |goto Mardum, the Shattered Abyss C/0 42.64,79.34
"""

# No action line binds 39049/1: the text line stays the step's only row.
UNCOVERED = """step
Slay Inquisitor Baleful & Take His Power |q 39049/1 |goto Mardum, the Shattered Abyss C/0 42.64,79.34
"""

# A lowercase goal with its own `|q` is an action, not text.
LOWERCASE = """step
kill Inquisitor Baleful##93105
slay Inquisitor Baleful##93105 |q 39049/1 |goto Mardum, the Shattered Abyss C/0 42.64,79.34
"""


# A text line item 780 binds to the block's `talk` NPC has a target: it stays.
SPEAK = """step
talk Baros Alexston##79243
Speak with Baros to Build your Garrison |q 34586/1 |goto Lunarfall/0 32.71,34.04
"""


def parse(body, stats=None):
    return cg.parse_zygor_steps(G, body, None, stats)


def quest_rows(recs, qid, obj):
    return [r for r in recs if (r["quest_id"], r["objective_index"]) == (qid, obj)]


def test_elwynn_52_keeps_only_the_two_creature_rows():
    st = Counter()
    rows = quest_rows(parse(ELWYNN_52, st), 52, 1)
    assert [(r["action"], r["npc_id"]) for r in rows] == [("kill", 118), ("kill", 1922)]
    assert all(r.get("bound") for r in rows)
    assert st["dropped_text_goal_rows"] == 1


def test_mardum_39049_keeps_only_the_baleful_row():
    st = Counter()
    rows = quest_rows(parse(MARDUM_39049, st), 39049, 1)
    assert [(r["action"], r["npc_id"]) for r in rows] == [("kill", 93105)]
    assert st["dropped_text_goal_rows"] == 1


def test_uncovered_text_line_stays_a_creature_less_row():
    st = Counter()
    (r,) = parse(UNCOVERED, st)
    assert (r["action"], r["npc_id"], r["quest_id"], r["objective_index"]) == ("kill", None, 39049, 1)
    assert "_droptext" not in r
    assert st["dropped_text_goal_rows"] == 0


def test_lowercase_goal_with_its_own_q_is_kept():
    st = Counter()
    rows = quest_rows(parse(LOWERCASE, st), 39049, 1)
    assert [(r["action"], r["npc_id"]) for r in rows] == [("kill", 93105), ("kill", 93105)]
    assert st["dropped_text_goal_rows"] == 0


def test_text_line_bound_to_the_block_talk_npc_stays():
    st = Counter()
    rows = quest_rows(parse(SPEAK, st), 34586, 1)
    assert [(r["action"], r["npc_id"]) for r in rows] == [("talk", 79243), ("talk", 79243)]
    assert st["dropped_text_goal_rows"] == 0


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
