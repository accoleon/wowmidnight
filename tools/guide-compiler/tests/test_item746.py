#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 746 offline tests: `|notravel` (per goal), `|travelcfg`/`|nohearth` (per step) and `loc_uimap` reach the row.

Run: `uv run --script tools/guide-compiler/tests/test_item746.py`. No DB, no client, no model call.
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

GUIDE = """step
Travel Down the Razorjaw River |outvehicle |goto Nazmir/0 61.08,37.72 |q 51088 |notravel
accept Bob##100 |q 55 |goto Nazmir/0 40,40
step
Ride the Boat |goto Zuldazar/0 50,50 |q 49884/1 |travelcfg use_taxi,false |nohearth
kill Raptor##200 |q 49884/2 |goto Zuldazar/0 51,51
step
accept Carl##300 |q 77 |goto Zuldazar/0 52,52 |travelcfg use_hearth,true
"""


def parse():
    stats = Counter()
    return cg.parse_zygor_steps({"source": "zygor", "guide": "G\\One"}, GUIDE, stats=stats), stats


def test_notravel_is_the_goals_own():
    recs, stats = parse()
    assert [r["notravel"] for r in recs] == [1, 0, 0, 0, 0]
    assert stats["notravel_lines"] == stats["notravel_kept"] == 1


def test_travelcfg_marks_every_row_of_its_step():
    recs, _ = parse()
    assert [r["travelcfg"] for r in recs] == [None, None, "use_hearth=0,use_taxi=0", "use_hearth=0,use_taxi=0",
                                              "use_hearth=1"]


def test_step_insert_carries_the_new_columns():
    recs, _ = parse()
    r = dict(recs[2], map_id=1642, area_id=None, loc_source="zone", loc_uimap=862, world_x=1.0, world_y=2.0, floor=0)
    sql = cg.step_insert_sql(1, r)
    assert ",loc_uimap,notravel,travelcfg,only_cond,complete_cond,future,ding_level,respawn_s,bound,sticky_orders,event_trigger,event_trigger_id,event_hold_ms,event_hold_src,event_end,event_ref,spell_id)" in sql
    assert sql.rstrip().endswith(",862,0,'use_hearth=0,use_taxi=0',NULL,NULL,0,NULL,NULL,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL);")


def test_inherited_row_takes_the_donors_uimap():
    a = {"source": "zygor", "guide": "G", "faction": None, "order": 0, "loc_source": "zone", "map_id": 1,
         "area_id": None, "world_x": 1.0, "world_y": 2.0, "floor": 0, "loc_uimap": 862}
    b = {"source": "zygor", "guide": "G", "faction": None, "order": 0}
    cg.inherit_locations([a, b])
    assert b["loc_source"] == "inherited" and b["loc_uimap"] == 862


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
