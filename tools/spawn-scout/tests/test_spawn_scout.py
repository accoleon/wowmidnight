"""Offline tests for spawn-scout's pure helpers: no DB, no DB2, no network."""
import gzip
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

HERE = Path(__file__).resolve().parent
loader = SourceFileLoader("spawn_scout_under_test", str(HERE.parent / "spawn-scout"))
ss = module_from_spec(spec_from_loader(loader.name, loader))
loader.exec_module(ss)

# Hand-made UiMapAssignment fact: uimap 100 on map 7, whole-map box 0..1, region x 1000..0, y 0..-1000
# (world x runs north, so ui_y -> world x; ui_x -> world y), exactly the GetUiMapPosition inverse.
INDEX = {"by_id": {100: (7, 0.0, 0.0, 1.0, 1.0, 1000.0, 0.0, 0.0, -1000.0)},
         "by_uid_map": {(100, 7): (7, 0.0, 0.0, 1.0, 1.0, 1000.0, 0.0, 0.0, -1000.0)}}


def test_mapper_parse_two_cached_pages():
    a = (HERE / "fixtures" / "npc_a.html").read_text()
    b = (HERE / "fixtures" / "npc_b.html").read_text()
    ma = ss.parse_mapper_data(a)
    assert ma == [{"uiMapId": 100, "uiMapName": "Testland", "coords": [(25.0, 50.0), (80.0, 10.0)]}]
    assert ss.parse_mapper_data(b) == []


def test_zone_percent_to_world():
    m, x, y = ss.uimap_world(INDEX, 100, 25.0, 50.0)
    assert m == 7
    assert round(x, 6) == 500.0 and round(y, 6) == -750.0
    assert ss.uimap_world(INDEX, 999, 1, 1) is None


def test_nearest_wowhead_point_prefers_guide():
    pts = ss.wowhead_points(ss.parse_mapper_data((HERE / "fixtures" / "npc_a.html").read_text()), INDEX)
    near = ss.nearest_wowhead(pts, (7, 510.0, -750.0))
    assert round(near[1]) == 500
    assert ss.nearest_wowhead([], None) is None


def test_classifier_order():
    wh = (7, 500.0, -250.0)
    guide = (7, 510.0, -250.0)
    c = ss.classify
    assert c(True, ["scripts"], True, wh, guide, []) == "auto_complete"
    assert c(False, ["scripts"], False, None, guide, []) == "summoned_scripted"
    assert c(False, [], False, None, guide, []) == "uncached"
    assert c(False, [], True, None, guide, []) == "no_wowhead_spawn"
    assert c(False, [], True, wh, (7, 900.0, 0.0), [(10.0, 5, 0)]) == "phased"  # phased before disagree
    assert c(False, [], True, wh, (7, 900.0, 0.0), []) == "disagree"
    assert c(False, [], True, wh, (8, 500.0, -250.0), []) == "disagree"
    assert c(False, [], True, wh, guide, [(10.0, 5, 0), (20.0, 0, 0)]) == "missing"
    assert c(False, [], True, wh, guide, []) == "missing"


def test_cache_roundtrip_gzip(tmp_path):
    p = tmp_path / "npc"
    p.mkdir()
    (p / "5.html.gz").write_bytes(gzip.compress(b"hello"))
    assert ss.read_cached("creature", 5, tmp_path) == "hello"
    assert ss.read_cached("creature", 6, tmp_path) is None


def test_sql_placeholder_guid_and_column_filter():
    row = {"kind": "creature", "id": 41324, "quest": 25812, "set": "enders", "class": "missing",
           "wh": (7, 500.0, -250.0, 100), "z": 12.5, "zsrc": "creature guid 9 at 3 yd", "flags": ["far-z"],
           "phase_id": 0, "phase_group": 0}
    text = ss.render_sql([row], {"creature": {"guid", "id", "map", "position_x", "position_y", "position_z"},
                                 "gameobject": set()})
    assert "SET @GUID := ?;" in text and "@GUID+0" in text
    assert "orientation" not in text and "PhaseId" not in text
    assert "-- quest 25812 (enders) missing, z from creature guid 9 at 3 yd, far-z" in text
