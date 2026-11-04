#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 884 offline tests: a line that casts a spell compiles as a `cast` step carrying `spell_id`.

Zygor writes the spell a step casts as a `cast <spell>##<id>` verb or as a `|cast` tag on a prose line
(`Use the Runeforging ability near the Runeforge |cast Runeforging##53428`). The prose form used to compile
as a `use` step whose `item_id` was the spell id. The oracle is the Zygor source, read with its own regex:
every leveling line with a `|cast` tag or a `cast` verb yields one `cast` row with that spell id, and no
`use` row's item id is a `|cast` tag's id. Skipped when the client tree is absent.

Run: `uv run --script tools/guide-compiler/tests/test_item884.py`. No DB, no model call.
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

# The oracle's own reading of a cast line, independent of the compiler's regexes.
SRC_TAG = re.compile(r"\|cast\s+[^|]*?(\d+)\s*(?:\||$)")
SRC_VERB = re.compile(r"^cast\s+[^|]*?##\s*(\d+)", re.I)

SYNTH = """
step
accept Runeforging: Preparation For Battle##12842 |goto Plaguelands: The Scarlet Enclave/0 48,28.5
step
Use the Runeforging ability near the Runeforge |cast Runeforging##53428
Emblazon Your Weapon |q 12842/1 |goto Plaguelands: The Scarlet Enclave/0 47.39,31.24
step
cast Death Gate##50977
step
Cast _"Soulshape"_ |cast 310143
step
use Milly's Fire Extinguisher##58362
"""


def steps(body):
    guide = {"source": "zygor", "guide": "T\\Synthetic", "faction": None, "file": "synthetic.lua"}
    return cg.parse_zygor_steps(dict(guide), body, stats=Counter())


def test_synthetic_shapes():
    rows = steps(SYNTH)
    by_raw = {r["raw"]: r for r in rows}
    rune = by_raw["Use the Runeforging ability near the Runeforge |cast Runeforging##53428"]
    assert (rune["action"], rune["spell_id"], rune["item_id"]) == ("cast", 53428, None)
    gate = by_raw["cast Death Gate##50977"]
    assert (gate["action"], gate["spell_id"], gate["item_id"]) == ("cast", 50977, None)
    soul = by_raw['Cast _"Soulshape"_ |cast 310143']
    assert (soul["action"], soul["spell_id"]) == ("cast", 310143)
    milly = by_raw["use Milly's Fire Extinguisher##58362"]
    assert (milly["action"], milly["item_id"], milly["spell_id"]) == ("use", 58362, None)


def test_spell_id_reaches_the_insert():
    rune = next(r for r in steps(SYNTH) if r.get("spell_id") == 53428)
    sql = cg.step_insert_sql(1, rune)
    cols = sql.split("(", 1)[1].split(")", 1)[0].split(",")
    assert cols[-1] == "spell_id"
    assert sql.rstrip().endswith(",53428);")


@need_client
def test_every_cast_line_in_the_client_guides():
    expected, got, bad_use = Counter(), Counter(), []
    for path in sorted(glob.glob(os.path.join(LEVELING, "*.lua"))):
        for guide, body in cg.parse_zygor_file(path):
            for raw in body.splitlines():
                s = raw.strip()
                if s.startswith("//"):
                    continue
                m = SRC_TAG.search(s) or SRC_VERB.match(s)
                if m:
                    expected[int(m.group(1))] += 1
            rows = cg.parse_zygor_steps(dict(guide), body, stats=Counter())
            tag_ids = {int(m.group(1)) for r in rows for m in [SRC_TAG.search(r["raw"])] if m}
            for r in rows:
                if r["action"] == "cast" and r.get("spell_id"):
                    got[r["spell_id"]] += 1
                if r["action"] == "use" and r.get("item_id") in tag_ids and "|cast" in r["raw"]:
                    bad_use.append(r["raw"])
    assert expected[53428] >= 1 and got[53428] >= expected[53428]
    assert not bad_use, bad_use[:5]
    missing = {k: v for k, v in expected.items() if got[k] == 0}
    assert not missing, missing


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
