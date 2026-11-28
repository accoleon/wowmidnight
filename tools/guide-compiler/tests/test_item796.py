#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pytest>=8,<10"]
# ///
"""Item 796 offline tests: hunt points ("find more around") parsed, located, deduped, spawn-clustered, emitted.

Run: `uv run --script tools/guide-compiler/tests/test_item796.py`. No DB, no model call (spawns are stubbed).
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


def P(lines):
    return [(h["zone"], h["floor"], h["x"], h["y"]) for h in cg.parse_hunt_points(lines)]


def test_form_brackets():
    assert P(["You can find more around [44.60,49.50]"]) == [(None, None, 44.6, 49.5)]


def test_form_notinsticky():
    assert P(["You can find more around [29.95,20.62] |notinsticky"]) == [(None, None, 29.95, 20.62)]


def test_form_bare():
    assert P(["You can find more around 42.06,70.82"]) == [(None, None, 42.06, 70.82)]


def test_form_trailing_dot():
    assert P(["You can find more around [49.6,34.9]."]) == [(None, None, 49.6, 34.9)]


def test_form_zone_floor():
    assert P(["You can find more around [K'aresh/0 72.90,30.25]"]) == [("K'aresh", 0, 72.9, 30.25)]
    assert P(["You can find more around [Dread Wastes/0 71.72,27.95]"]) == [("Dread Wastes", 0, 71.72, 27.95)]
    assert P(["You can find more around [Zul Aman M/0 46.81,66.50]"]) == [("Zul Aman M", 0, 46.81, 66.5)]


def test_form_zone_no_floor():
    assert P(["You can find more around [Gorgrond 45.03,60.84]"]) == [("Gorgrond", None, 45.03, 60.84)]


def test_prose_is_not_a_point():
    assert P(["Click here to find more around this area |goto Frostfire Ridge/0 54.70,39.40",
              "|tip You can find more around the perimeter of the big tower."]) == []


@pytest.mark.parametrize("header", ["You can find more around:", "You can find more around: |notinsticky",
                                    "You can find more around"])
def test_multiline_ends_at_non_coordinate(header):
    lines = ["kill Foo##1 |q 5/1 |goto Elwynn Forest/0 10,10", header, "[1.5,2.5]", "[3.5,4.5]",
             "|only if haveq(5)", "[9,9]"]
    assert P(lines) == [(None, None, 1.5, 2.5), (None, None, 3.5, 4.5)]


def test_multiline_zone_in_line():
    assert P(["You can find more around:", "[Gorgrond/0 1,2]", "step"]) == [("Gorgrond", 0, 1.0, 2.0)]


# --- locate + dedupe: a flat fake UiMap 1 on map 0, 1 percent = 10 yd in each axis -------------------

INDEX = {"by_id": {1: (0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0, 1000.0, 1000.0)},
         "by_uid_map": {(1, 0): (0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0, 1000.0, 1000.0)}}
LIBROVER = {"Zone": {0: 1, "default": 0}}


def world(xpct, ypct):
    return cg.uimap_world(INDEX, 1, xpct, ypct)[1:]


def row(**kw):
    r = {"guide": "G", "source": "zygor", "order": 0, "action": "kill", "bound": True, "npc_id": 7,
         "map_id": 0, "world_x": world(50, 50)[0], "world_y": world(50, 50)[1], "hunt_raw": []}
    r.update(kw)
    return r


def pt(zone, x, y):
    return {"zone": zone, "floor": None, "x": x, "y": y}


def test_locate_and_30yd_dedupe():
    r = row(hunt_raw=[pt("Zone", 50.5, 50), pt("Zone", 60, 50), pt("Zone", 60.2, 50), pt("Nowhere", 1, 1)])
    c = cg.apply_hunt_points([r], INDEX, LIBROVER, [])
    # 50.5% = 5 yd from the row (dropped); 60 kept; 60.2% = 2 yd from the earlier point (dropped); unresolved counted.
    assert [(p["idx"], p["source"], p["z"]) for p in r["hunt_points"]] == [(0, "zygor", None)]
    assert (c["zygor"], c["unresolved"], c["deduped"], c["rows"], c["spawns"]) == (1, 1, 2, 1, 0)


def test_fallback_clusters_on_stubbed_spawns():
    ox, oy = world(50, 50)
    # own cluster (skipped); two spawns 20 yd apart (one cluster, centroid at +80); one far cluster at +120;
    # one beyond 150 yd; one on another map; one 10 yd from the row's point (own cluster).
    spawns = {7: [(0, ox + 10, oy, 1.0), (0, ox + 70, oy, 10.0), (0, ox + 90, oy, 20.0), (0, ox, oy + 120, 5.0),
                  (0, ox + 400, oy, 0.0), (1, ox + 60, oy, 0.0)]}
    r = row()
    c = cg.apply_hunt_points([r], INDEX, LIBROVER, [], db_cmd="db", spawn_loader=lambda db, es: spawns)
    got = [(p["source"], p["x"], p["y"], p["z"]) for p in r["hunt_points"]]
    assert got == [("spawns", round(ox + 80, 3), round(oy, 3), 15.0), ("spawns", round(ox, 3), round(oy + 120, 3), 5.0)]
    assert c["spawns"] == 2 and c["zygor"] == 0


def test_fallback_capped_at_six_and_skipped_without_db():
    ox, oy = world(50, 50)
    import math
    spawns = {7: [(0, ox + 100 * math.cos(i * math.pi / 4), oy + 100 * math.sin(i * math.pi / 4), 0.0) for i in range(8)]}
    r = row()
    cg.apply_hunt_points([r], INDEX, LIBROVER, [], db_cmd="db", spawn_loader=lambda db, es: spawns)
    assert len(r["hunt_points"]) == 6
    r2 = row()
    c = cg.apply_hunt_points([r2], INDEX, LIBROVER, [], db_cmd=None)
    assert not r2["hunt_points"] and c["nodb"] == 1


def test_zygor_point_suppresses_fallback():
    r = row(hunt_raw=[pt("Zone", 70, 50)])
    called = []
    cg.apply_hunt_points([r], INDEX, LIBROVER, [], db_cmd="db", spawn_loader=lambda db, es: called.append(es) or {})
    assert [p["source"] for p in r["hunt_points"]] == ["zygor"] and not called


def test_parse_attaches_to_every_bound_row():
    body = "\n".join(["step", "kill Prowler##118", "kill Wolf##299", "Slay #8# Beasts |q 52/1 |goto Zone/0 10,10",
                      "You can find more around [20,20]", "step", "kill Other##1", "Slay #1# X |q 9/1 |goto Zone/0 1,1"])
    recs = cg.parse_zygor_steps({"source": "zygor", "guide": "G"}, body)
    bound = [r for r in recs if r.get("bound")]
    assert [r["npc_id"] for r in bound] == [118, 299, 1]
    assert [bool(r.get("hunt_raw")) for r in bound] == [True, True, False]
    assert bound[0]["hunt_raw"] == [{"zone": "Zone", "floor": 0, "x": 20.0, "y": 20.0}]   # the block's |goto zone


def test_separate_file_emit():
    recs = [{"x": 1}, row(hunt_points=[{"idx": 0, "map_id": 0, "x": 1.5, "y": 2.5, "z": None, "source": "zygor"},
                                       {"idx": 1, "map_id": 0, "x": 3.0, "y": 4.0, "z": 9.25, "source": "spawns"}])]
    lines = list(cg.points_sql_lines(recs))
    assert lines[1] == "DELETE FROM bot_guide_step_point WHERE step_id < 1000000000;\n"
    assert lines[2] == ("INSERT INTO bot_guide_step_point (step_id,idx,map_id,x,y,z,source) "
                        "VALUES (1,0,0,1.5,2.5,NULL,'zygor');\n")
    assert lines[3].endswith("VALUES (1,1,0,3.0,4.0,9.25,'spawns');\n")
    sql = "".join(cg.routes_sql_lines([], {}, [], []))
    assert "bot_guide_step_point" not in sql


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", *sys.argv[1:]]))
