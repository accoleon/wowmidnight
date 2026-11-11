#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 761 offline tests: Zygor's `|gossip <GossipOptionID>` is carried on the step's rows as `gossip_option_id`.

Run: `uv run --script tools/guide-compiler/tests/test_item761.py`. Fixtures only: no DB, no client, no model call.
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

# ZygorLevelingCommonTWW.lua:13838-13866 (The War Within Campaign, the Vault of Memory sub-chain).
VAULT = """step
talk Moira Thaurissan##214917
accept There's Always Another Secret##83271 |goto Dornogal/0 31.78,59.35
step
talk Dagran Thaurissan II##217859
|tip Inside the building.
Select _"I'm ready."_ |gossip 122851
Talk to Dagran Thaurissan II |q 83271/1 |goto Dornogal/0 29.76,59.97
step
click Deactivated Waygate
|tip Inside the building.
Select _"<Gently tap the center of the waypoint.>"_ |gossip 122852
Activate the Waygate |q 83271/2 |goto Dornogal/0 29.77,59.67
step
click Deactivated Waygate
|tip Inside the building.
Use the Waygate |q 83271/3 |goto Dornogal/0 29.77,59.67
step
talk High Speaker Brinthe##226040
turnin There's Always Another Secret##83271 |goto Vault of Memory/0 49.89,60.73
accept What's Hidden Beneath Dornogal##83286 |goto Vault of Memory/0 49.89,60.73
step
click Central Archives Console
Select _"<Attempt restarting the console.>"_ |gossip 122926
Solve the Puzzles
Restart the Central Console |q 83286/1 |goto Vault of Memory/0 49.85,63.66
"""

# A line that carries its own tag beside the step's: the line's wins on its own row.
OWN = """step
talk Some NPC##1000 |gossip 111
Select _"Other."_ |gossip 222
Talk to Some NPC |q 5000/1
"""


def parse(body, stats=None):
    return cg.parse_zygor_steps(G, body, None, stats)


def by_order(recs):
    out = {}
    for r in recs:
        out.setdefault(r["order"], []).append(r)
    return out


def test_vault_steps_carry_their_gossip_option_ids():
    st = Counter()
    steps = by_order(parse(VAULT, st))
    assert {r["gossip_option_id"] for r in steps[1]} == {122851}
    assert {r["gossip_option_id"] for r in steps[2]} == {122852}
    assert {r["gossip_option_id"] for r in steps[5]} == {122926}
    for order in (0, 3, 4):
        assert {r["gossip_option_id"] for r in steps[order]} == {None}
    assert st["gossip_tags"] == 3 and st["gossip_multi_steps"] == 0


def test_the_tagged_select_line_emits_no_row_of_its_own():
    steps = by_order(parse(VAULT))
    assert all("Select" not in r["raw"] for rows in steps.values() for r in rows)
    # Dagran's step keeps its talk rows bound to 83271/1, the waygate's its objective row 83271/2.
    assert {(r["action"], r["quest_id"], r["objective_index"]) for r in steps[1]} == {("talk", 83271, 1)}
    assert [(r["action"], r["quest_id"], r["objective_index"]) for r in steps[2]] == [("objective", 83271, 2)]


def test_a_line_tag_wins_over_the_step_tag():
    st = Counter()
    rows = parse(OWN, st)
    own = [r for r in rows if r["raw"].startswith("talk Some NPC")]
    other = [r for r in rows if r["raw"].startswith("Talk to")]
    assert [r["gossip_option_id"] for r in own] == [111]
    assert [r["gossip_option_id"] for r in other] == [111]     # the step's first tag
    assert st["gossip_tags"] == 2 and st["gossip_multi_steps"] == 1


@pytest.mark.parametrize("flag", [False, True])
def test_sql_writes_the_column_only_when_asked(flag):
    rec = [r for r in parse(VAULT) if r["order"] == 1][0]
    sql = cg.step_insert_sql(1, rec, gossip_option_column=flag)
    assert ("gossip_option_id" in sql) == flag
    if flag:
        assert sql.rstrip().endswith(",122851);")


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
