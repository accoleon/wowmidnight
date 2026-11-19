#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 861 offline tests: Zygor `|next` jumps (bot_guide_step_jump) and `|or` accept groups.

The oracle is the Zygor source itself, read from the client (the guides are licensed and never committed):
the step index of each `label "L"` is counted from the source's `step` lines, the era of each Chromie Time
dispatch line and the quest ids of each `|or` accept group are read from the source lines with their own
regexes, and the compiler's rows are checked against them. A synthetic guide covers the shapes without the
client. Skipped when the client tree is absent.

Run: `uv run --script tools/guide-compiler/tests/test_item861.py`. No DB, no model call.
"""

import importlib.util
import os
import re
import sys
from collections import Counter

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("compile_guides", os.path.join(HERE, "..", "compile_guides.py"))
cg = importlib.util.module_from_spec(spec)
sys.modules["compile_guides"] = cg
spec.loader.exec_module(cg)

LEVELING = os.environ.get("ZYGOR_LEVELING_DIR") or os.path.join(
    HERE, "..", "..", "..", "client", "_retail_", "Interface", "AddOns", "ZygorGuidesViewer", "Guides-Retail", "Leveling")
need_client = pytest.mark.skipif(not os.path.isdir(LEVELING), reason="no Zygor client tree at " + LEVELING)

CHROMIE = "Leveling Guides\\Starter Guides\\Chromie Time"
FULL_ZONE = "Leveling Guides\\Dragonflight (10-70)\\Full Zones (Story + Side Quests)\\Intro & The Waking Shores (Full Zone)"
# Zygor's Parser.lua chromietime() literals -> UnitChromieTimeID (the UIChromieTimeExpansionInfo ids).
ERA_IDS = {"TBC": 6, "WOTLK": 7, "CATA": 5, "MOP": 8, "WOD": 9, "LEG": 10, "BFA": 15, "SHA": 14, "DF": 16}


# --- the oracle: the source text, read without the compiler ------------------------------------------------

def source_guide(file_name, key):
    """(the guide's faction-file record, its body text) for `key` registered in `file_name`."""
    path = os.path.join(LEVELING, file_name)
    for guide, body in cg.parse_zygor_file(path):
        if guide["guide"] == key:
            return guide, body
    raise AssertionError("%s not registered in %s" % (key, file_name))


def source_labels(body):
    """label -> the 0-based index of the `step` it is in, counted from the source's own `step` lines."""
    order, out = -1, {}
    for raw in body.splitlines():
        s = raw.strip()
        if s == "step":
            order += 1
        m = re.match(r'^label\s+"?([^"]+?)"?\s*$', s)
        if m and order >= 0:
            out.setdefault(m.group(1), order)
    return out


def source_step_of(body, needle):
    """The 0-based step index of the first line containing `needle`."""
    order = -1
    for raw in body.splitlines():
        s = raw.strip()
        if s == "step":
            order += 1
        elif needle in s:
            return order
    raise AssertionError("no line contains %r" % needle)


def source_era_dispatch(body):
    """[(era id, label)] of the `'|complete chromietime() == ERA |or |next "Label"` lines, in source order."""
    out = []
    for raw in body.splitlines():
        m = re.match(r"""^'\|complete\s+chromietime\(\)\s*==\s*(\w+)\s+\|or\s+\|next\s+"([^"]+)"\s*$""", raw.strip())
        if m:
            out.append((ERA_IDS[m.group(1)], m.group(2)))
    return out


def source_or_accepts(body, label):
    """The quest ids of the `|or` accept lines of the step labelled `label`, in source order."""
    lines, inside = [], False
    for raw in body.splitlines():
        s = raw.strip()
        if s == "step":
            if inside:
                break
            lines = []
            continue
        if s == 'label "%s"' % label:
            inside = True
        lines.append(s)
    return [int(m.group(1)) for l in lines
            for m in [re.match(r"^(?:'?\|)?accept\s+[^#|]*##(\d+).*\|or\b", l)] if m]


# --- the compiler's answer --------------------------------------------------------------------------------

def compile_guide(file_name, key):
    guide, body = source_guide(file_name, key)
    stats = Counter()
    cg.JUMP_UNRESOLVED.clear()
    return body, cg.parse_zygor_steps(guide, body, stats=stats), stats


def jumps_by_order(recs):
    out = {}
    for r in recs:
        if r.get("jumps"):
            out.setdefault(r["order"], r["jumps"])
    return out


# --- (a) + (b): the "Choose an Expansion" step, both faction copies ---------------------------------------

@need_client
@pytest.mark.parametrize("file_name", ["StartersAlliance.lua", "StartersHorde.lua"])
def test_choose_expansion_has_one_jump_per_era(file_name):
    body, recs, _stats = compile_guide(file_name, CHROMIE)
    labels = source_labels(body)
    dispatch = source_era_dispatch(body)
    assert len(dispatch) == 9 and {e for e, _l in dispatch} == set(ERA_IDS.values())
    choose = source_step_of(body, "Choose an Expansion")
    jumps = jumps_by_order(recs)[choose]
    entry = [j for j in jumps if not j["on_complete"]]
    assert len(entry) == 9
    for (era, label), j in zip(dispatch, entry):
        assert j["cond_rows"] == [{"alt": 0, "kind": "chromie_time", "arg1": era, "arg2": None, "arg3": None,
                                   "op": None, "negate": 0, "raw": None}]
        assert j["label"] == label
        by_rows = {r["order"] for r in recs}
        if labels[label] in by_rows:
            assert j["target_order"] == labels[label] and j["target_guide"] is None
        else:
            # the labelled section compiled no row: the jump follows that section's own single choice
            assert j["target_order"] is None and j["target_guide"]


@need_client
@pytest.mark.parametrize("file_name", ["StartersAlliance.lua", "StartersHorde.lua"])
def test_dragonflight_jump_reaches_full_zone(file_name):
    body, recs, _stats = compile_guide(file_name, CHROMIE)
    labels = source_labels(body)
    choose = source_step_of(body, "Choose an Expansion")
    by_order = jumps_by_order(recs)
    df = [j for j in by_order[choose] if j["label"] == "Dragonflight"]
    assert len(df) == 1
    # The source's Full Zone choice line names the guide the section leads to.
    assert re.search(r'Full Zone \(Story \+ Side Quests\) Guides\s+\|confirm\s+\|next\s+"%s"' % re.escape(FULL_ZONE.replace("\\", "\\\\")), body)
    j = df[0]
    if j["target_guide"] is not None:
        assert j["target_guide"] == FULL_ZONE                      # Alliance: the section has no row
    else:
        assert j["target_order"] == labels["Dragonflight"]          # Horde: the section's accept, then the choice
        section = by_order[labels["Dragonflight"]]
        assert [(s["on_complete"], s["target_guide"]) for s in section] == [(1, FULL_ZONE)]


@need_client
@pytest.mark.parametrize("file_name", ["StartersAlliance.lua", "StartersHorde.lua"])
def test_other_confirm_choices_stay_out(file_name):
    """The Story Only choice is not compiled; the Cataclysm "Return to Chromie" ends the guide."""
    body, recs, _stats = compile_guide(file_name, CHROMIE)
    targets = [j["target_guide"] for js in jumps_by_order(recs).values() for j in js]
    assert not any(t and "Story Only" in t for t in targets)
    cata_end = source_step_of(body, "Click Here to Return to Chromie") - 1     # its row-less step folds back here
    assert [j["target_order"] for j in jumps_by_order(recs)[cata_end]] == [cg.JUMP_END_ORDER]


# --- (c): the Burning Crusade `|or` accept group ------------------------------------------------------------

@need_client
@pytest.mark.parametrize("file_name,expected", [("StartersAlliance.lua", [60120, 60959]),
                                                ("StartersHorde.lua", [60123, 60959])])
def test_burning_crusade_accept_or_group(file_name, expected):
    body, recs, _stats = compile_guide(file_name, CHROMIE)
    assert source_or_accepts(body, "Burning_Crusade") == expected
    step = source_labels(body)["Burning_Crusade"]
    group = [r["quest_id"] for r in recs if r["order"] == step and r["action"] == "accept"]
    assert group == expected
    assert all(r.get("accept_or") for r in recs if r["order"] == step and r["action"] == "accept")


# --- (d): a second guide: label jumps outside Chromie Time ------------------------------------------------

@need_client
def test_bfa_guide_label_jumps():
    path = os.path.join(LEVELING, "ZygorLevelingAllianceBFA.lua")
    key = next(g["guide"] for g, body in cg.parse_zygor_file(path) if '|next "Congratulations_Step"' in body)
    body, recs, stats = compile_guide("ZygorLevelingAllianceBFA.lua", key)
    labels = source_labels(body)
    by_order = jumps_by_order(recs)
    rowed = {r["order"] for r in recs}
    checked = 0
    order = -1
    for raw in body.splitlines():
        s = raw.strip()
        if s == "step":
            order += 1
            continue
        m = re.match(r'^\|complete\s+(.+?)\s+\|next\s+"([A-Za-z_]+)"\s+\|or$', s)
        if not m or order not in rowed or m.group(2) not in labels or labels[m.group(2)] not in rowed:
            continue
        hit = [j for j in by_order.get(order, ()) if not j["on_complete"] and j["label"] == m.group(2)]
        assert hit and hit[0]["target_order"] == labels[m.group(2)], (order, s)
        assert hit[0]["cond_rows"], (order, s)
        checked += 1
    assert checked >= 1
    assert stats["jump_unresolved"] == 0


# --- synthetic shapes (no client) --------------------------------------------------------------------------

SYNTH = """step
talk Chromie##167032
Choose |complete false |goto Stormwind City/0 56.26,17.32 |or
'|complete chromietime() == TBC |or |next "Burning_Crusade"
'|complete chromietime() == DF |or |next "Dragonflight"
step
label "Burning_Crusade"
accept Burning Crusade: To Outland!##60120 |or
'|accept Onward to Adventure: Outland##60959 |or
step
turnin Burning Crusade: To Outland!##60120 |goto Stormwind City/0 50,50
|next "Leveling Guides\\\\The Burning Crusade (10-70)\\\\Hellfire Peninsula (10-70)"
step
label "Dragonflight"
Full Zone (Story + Side Quests) Guides |confirm |next "Leveling Guides\\\\Dragonflight (10-70)\\\\Full Zones (Story + Side Quests)\\\\Intro & The Waking Shores (Full Zone)"
step
accept Something##100 |goto Stormwind City/0 40,40 |next "Nowhere_Label"
"""


def synth():
    stats = Counter()
    cg.JUMP_UNRESOLVED.clear()
    recs = cg.parse_zygor_steps({"source": "zygor", "guide": CHROMIE, "faction": "Alliance"}, SYNTH, stats=stats)
    return recs, stats


def test_synthetic_entry_and_completion_jumps():
    recs, stats = synth()
    by_order = jumps_by_order(recs)
    entry = by_order[0]
    assert [(j["on_complete"], j["target_order"], j["target_guide"]) for j in entry] == [
        (0, 1, None), (0, None, FULL_ZONE)]
    # step 2's own `|next`, then the row-less step 3's choice, which the bot falls through into from step 2
    assert [(j["on_complete"], j["cond_rows"], j["target_order"], j["target_guide"]) for j in by_order[2]] == [
        (1, None, None, "Leveling Guides\\The Burning Crusade (10-70)\\Hellfire Peninsula (10-70)"),
        (1, None, None, FULL_ZONE)]
    assert [r["quest_id"] for r in recs if r.get("accept_or")] == [60120, 60959]
    assert stats["jump_unresolved"] == 1 and cg.JUMP_UNRESOLVED == [(CHROMIE, "Alliance", "Nowhere_Label")]


def test_jump_sql_rows_and_conditions():
    recs, _stats = synth()
    taken, emitted = {}, set()
    cond_sql = cg.jump_conditions(recs, taken, emitted)
    assert len(cond_sql) == 2 and all("'chromie_time'" in s for s in cond_sql)
    lines = list(cg.jumps_sql_lines(recs))
    inserts = [l for l in lines if l.startswith("INSERT INTO bot_guide_step_jump")]
    assert len(inserts) == 4
    # one host per step: the step's first row (index in records = bot_guide_step.id)
    first_of_0 = next(i for i, r in enumerate(recs) if r["order"] == 0)
    assert all(l.split("VALUES (")[1].startswith("%d," % first_of_0) for l in inserts[:2])
    accept_ids = [i for i, r in enumerate(recs) if r.get("accept_or")]
    assert "UPDATE bot_guide_step SET accept_or = 1 WHERE id IN (%s);\n" % ",".join(map(str, accept_ids)) in lines


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
