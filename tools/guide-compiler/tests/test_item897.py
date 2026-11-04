#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 897 offline tests: kill-id-overrides.tsv repoints a kill row whose Zygor npc this world never spawns.

Run: `uv run --script tools/guide-compiler/tests/test_item897.py`. No DB, no client, no model call.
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

GNOME = "Starter Guides\\Gnome Starter"
TSV = ("# comment\n"
       f"{GNOME}\t27670\t1\t46391\t46363\tKillCredit sibling spawns\n"
       "Other\\*\t999\t1\t1\t2\tmatches nothing\n")


def row(guide, quest, obj, npc, action="kill"):
    return {"guide": guide, "action": action, "quest_id": quest, "objective_index": obj, "npc_id": npc}


@pytest.fixture
def overrides(tmp_path):
    f = tmp_path / "kill-id-overrides.tsv"
    f.write_text(TSV)
    return cg.load_kill_overrides(str(f))[0]


def test_the_27670_row_is_repointed_and_keeps_the_zygor_id(overrides):
    recs = [row(GNOME, 27670, 1, 46391)]
    done, _stale = cg.apply_kill_overrides(recs, overrides)
    assert done == 1
    assert (recs[0]["npc_id"], recs[0]["npc_id_zygor"]) == (46363, 46391)


def test_an_unused_line_is_reported_stale(overrides):
    done, stale = cg.apply_kill_overrides([row(GNOME, 27670, 1, 46391)], overrides)
    assert [s[:5] for s in stale] == [("Other\\*", 999, 1, 1, 2)]


def test_a_row_with_no_override_is_left_alone(overrides):
    recs = [row(GNOME, 27670, 2, 46391), row("Starter Guides\\Human Starter", 27670, 1, 46391),
            row(GNOME, 27670, 1, 46391, action="talk")]
    done, _stale = cg.apply_kill_overrides(recs, overrides)
    assert done == 0
    assert all("npc_id_zygor" not in r and r["npc_id"] == 46391 for r in recs)


def test_one_line_rewrites_one_row(overrides):
    recs = [row(GNOME, 27670, 1, 46391), row(GNOME, 27670, 1, 46391)]
    done, _stale = cg.apply_kill_overrides(recs, overrides)
    assert (done, [r["npc_id"] for r in recs]) == (1, [46363, 46391])


def test_the_shipped_file_parses_and_unchecked_lines_are_no_override():
    rows, unchecked = cg.load_kill_overrides()
    assert all(len(r) == 6 for r in rows) and all(u[0] for u in unchecked)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
