#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 908 offline tests: a `|next "L"` to a label carried by more than one step resolves the way Zygor does.

Zygor (Step.lua GetJumpDestination) takes, of the label's steps, the nearest earlier and the nearest later one
(a step carrying the label itself is neither): `+L`/`-L` force the later/earlier one, a bare L takes the closer,
a tie going forward. The oracle is the Zygor source read from the client (the guides are licensed and never
committed): the step index of each `label` and `|next` line is counted from the source's own `step` lines, and
the rule above is transliterated here from Step.lua, apart from the compiler's copy. A synthetic table covers
the rule without the client. Client tests are skipped when the client tree is absent.

Run: `uv run --script tools/guide-compiler/tests/test_item908.py`. No DB, no model call.
"""

import glob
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

ZULDAZAR = "Leveling Guides\\Battle for Azeroth (10-70)\\Zandalar\\Zuldazar (10-70)"
LOA = "Both_Loa_Continue"


# --- the oracle ---------------------------------------------------------------------------------------------

def zygor_jump(labs, num, jump):
    """Step.lua GetJumpDestination's label branch, line for line: `labs` ascending, `num` the jumping step."""
    sign = jump[:1]
    if sign in ("+", "-"):
        jump = jump[1:]
    closest_back = closest_fore = None
    for n in labs.get(jump, ()):
        if n < num:
            closest_back = n
        if n > num:
            closest_fore = n
            break
    if sign == "+":
        return closest_fore
    if sign == "-":
        return closest_back
    if closest_fore is None or (closest_back is not None and num - closest_back < closest_fore - num):
        return closest_back
    return closest_fore


def source_steps(body):
    """(label -> [step index, ...], [(step index, |next target)]) counted from the source's own lines."""
    order, labs, nexts = -1, {}, []
    for raw in body.splitlines():
        s = raw.strip()
        if s == "step":
            order += 1
            continue
        m = re.match(r'^label\s+"?([^"]+?)"?\s*$', s)
        if m and order >= 0:
            labs.setdefault(m.group(1), []).append(order)
        for nm in re.finditer(r'\|\s*next\s+"([^"]+)"', s):
            nexts.append((order, nm.group(1)))
    return labs, nexts


def source_guide(file_name, key):
    for guide, body in cg.parse_zygor_file(os.path.join(LEVELING, file_name)):
        if guide["guide"] == key:
            return guide, body
    raise AssertionError("%s not registered in %s" % (key, file_name))


def compile_body(guide, body):
    cg.JUMP_UNRESOLVED.clear()
    cg.JUMP_DUP_LABEL.clear()
    return cg.parse_zygor_steps(guide, body, stats=Counter())


# --- the rule, without the client ---------------------------------------------------------------------------

LABS = {"L": [2, 10, 20], "One": [5]}


@pytest.mark.parametrize("frm,target,want", [
    (12, "L", (10, "back")),     # 2 back vs 8 fore
    (18, "L", (20, "fore")),
    (15, "L", (20, "fore")),     # a tie goes forward
    (10, "L", (2, "back")),      # the step carrying L is neither: 8 back vs 10 fore
    (25, "L", (20, "back")),     # nothing later
    (0, "L", (2, "fore")),       # nothing earlier
    (12, "+L", (20, "+")),
    (12, "-L", (10, "-")),
    (1, "-L", None),             # nothing earlier: Zygor's nil
    (0, "One", (5, "only")),
    (9, "One", (5, "only")),
    (5, "One", None),            # a label only on the jumping step
    (3, "Missing", None),
])
def test_label_destination_rule(frm, target, want):
    assert cg.label_destination(LABS, target, frm) == want
    if want is not None:
        assert want[0] == zygor_jump(LABS, frm, target)


# --- the mainline case and the whole compile ----------------------------------------------------------------

@need_client
def test_zuldazar_horde_loa_jumps_go_forward():
    guide, body = source_guide("ZygorLevelingHordeBFA.lua", ZULDAZAR)
    labs, nexts = source_steps(body)
    first = labs[LOA][0]
    froms = [o for o, t in nexts if t == LOA]
    assert len(labs[LOA]) > 1 and froms
    # Independent of any rule: each jump's target is the next `label "Both_Loa_Continue"` below it in the text.
    want = {o: min(n for n in labs[LOA] if n > o) for o in froms}
    recs = compile_body(guide, body)
    got = {}
    for r in recs:
        for j in r.get("jumps") or ():
            if j["label"] == LOA:
                got[r["order"]] = j["target_order"]
    assert got == want
    assert first not in got.values()


@need_client
def test_every_repeated_label_jump_follows_zygor():
    checked = Counter()
    for path in sorted(glob.glob(os.path.join(LEVELING, "*.lua"))):
        for guide, body in cg.parse_zygor_file(path):
            labs, _nexts = source_steps(body)
            if not any(len(v) > 1 for v in labs.values()):
                continue
            compile_body(guide, body)
            for _g, _f, frm, label, target, pick in cg.JUMP_DUP_LABEL:
                assert target == zygor_jump(labs, frm, label), (guide["guide"], frm, label, target)
                checked[pick] += 1
    print("jumps to a label on more than one step:", sum(checked.values()), dict(checked))
    assert sum(checked.values()) > 0


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-s"]))
