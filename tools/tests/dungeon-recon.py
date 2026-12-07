#!/usr/bin/env python3
"""Offline test for tools/dungeon-recon (item 1223): the Lua reader, the loaders, g_mapperData parsing and the
cache, the UiMapAssignment conversion, the floor fit, clustering, validate, placement and the drafts.

No network, addon, DB, DB2 or mmaps: the tool imports click, plumbum, wowdb2 and the navmesh reader lazily, so the
standard library + numpy load it.
"""

import gzip
import importlib.util
import json
import math
import random
import sys
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "dungeon-recon" / "dungeon-recon"


def load_tool():
    loader = SourceFileLoader("dungeon_recon_under_test", str(TOOL))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules[loader.name] = module
    loader.exec_module(module)
    return module


dr = load_tool()

LUA = r'''
local _, MDT = ...
local addonName = MDT.AddonName
local L = MDT.L
local dungeonIndex = 999
--[[ a block
comment ]]
MDT.dungeonList[dungeonIndex] = L["TestDungeon"]
MDT.mapInfo[dungeonIndex] = {
  teleportId = 1,
  englishName = "Test Dungeon",
  mapID = 1,
};
MDT:RegisterDungeonLocation(dungeonIndex, { zoneIds = { 1, 2 } })
MDT.dungeonMaps[dungeonIndex] = {
  [0] = "",
  [1] = { customTextures = 'Interface\\AddOns\\'..addonName..'\\Midnight\\Textures\\Test' },
}
MDT.dungeonSubLevels[dungeonIndex] = {
  [1] = L["Test Sublevel"],
}
MDT.dungeonTotalCount[dungeonIndex] = { normal = 100 }
MDT.mapPOIs[dungeonIndex] = { [1] = { [1] = { ["type"] = "dungeonEntrance", ["x"] = 1.5, ["y"] = -2.5 } } }
MDT.dungeonEnemies[dungeonIndex] = {
  [1] = {
    ["name"] = "Boss \"Quoted\"",
    ["id"] = 1001,
    ["isBoss"] = true,
    ["spells"] = { [123] = { ["interruptible"] = true }, },
    ["clones"] = {
      [1] = { ["x"] = 10.5, ["y"] = -20.25, ["sublevel"] = 1 },
    },
  },
  [2] = {
    ["name"] = [[Long
name]],
    ["id"] = 0x3E9 + 1,  -- 1002
    ["clones"] = {
      [1] = { ["x"] = 1e2, ["y"] = -3, ["g"] = 4, ["sublevel"] = 1 },
      [3] = { ["x"] = .5, ["y"] = -(2), ["g"] = 4, ["sublevel"] = 1 },
    },
  },
};
'''


class LuaTest(unittest.TestCase):
    def test_fields(self):
        f = dr.parse_lua(LUA)
        self.assertEqual(f["mapInfo"][999]["englishName"], "Test Dungeon")
        self.assertEqual(f["dungeonSubLevels"][999][1], "Test Sublevel")
        self.assertEqual(f["dungeonMaps"][999][1]["customTextures"],
                         "Interface\\AddOns\\MythicDungeonTools\\Midnight\\Textures\\Test")
        e = f["dungeonEnemies"][999]
        self.assertEqual(e[1]["name"], 'Boss "Quoted"')
        self.assertIs(e[1]["isBoss"], True)
        self.assertEqual(e[2]["name"], "Long\nname")
        self.assertEqual(e[2]["id"], 1002)
        self.assertEqual(e[2]["clones"][3]["x"], 0.5)
        self.assertEqual(e[2]["clones"][3]["y"], -2)
        self.assertEqual(f["mapPOIs"][999][1][1]["type"], "dungeonEntrance")

    def test_syntax_error_is_reported(self):
        with self.assertRaises(dr.LuaError):
            dr.parse_lua("MDT.x[1] = { @ }")

    def test_dungeon(self):
        d = dr.dungeon_from_fields(dr.parse_lua(LUA), "TestDungeon")
        self.assertEqual((d.index, d.name), (999, "Test Dungeon"))
        self.assertEqual([(c.enemy, c.clone, c.id, c.g, c.is_boss) for c in d.clones],
                         [(1, 1, 1001, None, True), (2, 1, 1002, 4, False), (2, 3, 1002, 4, False)])

    def test_find_dungeon(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "Midnight").mkdir()
            (Path(tmp) / "Midnight" / "TestDungeon.lua").write_text(LUA)
            (Path(tmp) / "MythicDungeonTools.toc").write_text("## Version: 9.9.9\n")
            self.assertEqual(dr.find_dungeon(tmp, "test dungeon").index, 999)
            self.assertEqual(dr.find_dungeon(tmp, "TestDungeon").stem, "TestDungeon")
            self.assertEqual(dr.find_dungeon(tmp, "999").name, "Test Dungeon")
            self.assertEqual(dr.addon_version(tmp), "9.9.9")
            with self.assertRaises(dr.ReconError):
                dr.find_dungeon(tmp, "Nope")


class InputTest(unittest.TestCase):
    def test_spawns(self):
        text = ("guid\tid\tmap\tposition_x\tposition_y\tposition_z\tname\n"
                "1\t10\t2825\t1.5\t-2\t3\tA\n2\t11\t658\t0\t0\t0\tB\n")
        s = dr.parse_spawns(text, 2825)
        self.assertEqual([(x.guid, x.id, x.x, x.y, x.z, x.name) for x in s], [(1, 10, 1.5, -2.0, 3.0, "A")])
        with self.assertRaises(dr.ReconError):
            dr.parse_spawns("guid\tid\n1\t2\n", 1)


# A saved Den of Nalorakk page fragment (npc=241805, Avatar of Starvation) and the list form object pages carry.
PAGE_DICT = ('<script>var x=1;g_mapperData = {"16368":{"1":{"count":6,"coords":[[44.9,68.9],[44.9,69.9],[45.1,70.9],'
             '[45.2,68],[45.6,67.3],[45.6,71.5]]}}};\nvar y;</script>')
PAGE_LIST = ('g_mapperData = {"16368":[{"count":2,"coords":[[10,20],[30,40.5]],"uiMapId":2514,'
             '"uiMapName":"Den of Nalorakk"}]};')
UI2514 = dr.Assignment(2514, (0.0, 0.0), (1.0, 1.0), (4014.58, -5856.25), (4764.58, -4731.25))


class WowheadTest(unittest.TestCase):
    def test_parse_dict_form(self):
        floors = dr.parse_mapper(PAGE_DICT)
        self.assertEqual([(f.key, f.uimap, len(f.coords)) for f in floors], [("16368/1", None, 6)])
        self.assertEqual(floors[0].coords[3], (45.2, 68.0))

    def test_parse_list_form_and_none(self):
        floors = dr.parse_mapper(PAGE_LIST)
        self.assertEqual([(f.key, f.uimap, f.coords) for f in floors], [("16368/ui2514", 2514, [(10, 20), (30, 40.5)])])
        self.assertEqual(dr.parse_mapper("<html>no mapper</html>"), [])
        self.assertEqual(dr.parse_mapper('g_mapperData = [];'), [])

    def test_conversion(self):
        # world_x = R2X - y%/100*(R2X-R1X), world_y = R2Y - x%/100*(R2Y-R1Y)
        x, y = dr.to_world([UI2514], 44.9, 68.9)
        self.assertAlmostEqual(x, 4764.58 - 0.689 * 750.0, places=6)
        self.assertAlmostEqual(y, -4731.25 - 0.449 * 1125.0, places=6)
        # a row covering half the UiMap: the rectangle is rescaled
        half = dr.Assignment(7, (0.5, 0.0), (1.0, 1.0), (0.0, 0.0), (100.0, 200.0))
        self.assertIsNone(dr.to_world([half], 25.0, 50.0))
        self.assertAlmostEqual(dr.to_world([half], 75.0, 50.0)[1], 100.0)

    def test_cache_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(dr.read_cached(tmp, 241805))
            p = dr.cache_file(tmp, 241805)
            p.parent.mkdir(parents=True)
            p.write_bytes(gzip.compress(PAGE_DICT.encode()))
            dr.cache_file(tmp, 1).write_bytes(gzip.compress(b""))  # a cached 404
            got = dr.load_floors([241805, 1, 2], tmp)
            self.assertEqual(sorted(got), [1, 241805])
            self.assertEqual(got[1], [])

    def test_fetch_through_the_loader(self):
        pl = dr.pageload

        class Fake:
            def __init__(self, answers):
                self.answers, self.calls = answers, []

            def load(self, url, tabs=False):
                self.calls.append(url)
                got = self.answers[url]
                if isinstance(got, Exception):
                    raise got
                return got

        url = "https://www.wowhead.com/npc=%d"
        fake = Fake({url % 241805: pl.Page(url % 241805 + "/nalorakk", 200, "Nalorakk", "<html>%s</html>" % PAGE_DICT),
                     url % 2: pl.Page(url % 2, 404, "Not found", ""),
                     url % 3: pl.PageError("refused", url % 3, "refused the headless browser (HTTP 403, CloudFront)")})
        with tempfile.TemporaryDirectory() as tmp:
            dr.fetch_page(tmp, 241805, loader=fake)
            dr.fetch_page(tmp, 2, loader=fake)                  # a 404 is cached as ""
            with self.assertRaises(dr.ReconError) as cm:
                dr.fetch_page(tmp, 3, loader=fake)
            self.assertIn("--headed", str(cm.exception))
            self.assertIsNone(dr.read_cached(tmp, 3))            # a refusal is never cached
            self.assertEqual(dr.read_cached(tmp, 2), "")
            got = dr.load_floors([241805, 2], tmp)
            self.assertEqual([(f.key, len(f.coords)) for f in got[241805]], [("16368/1", 6)])
            self.assertEqual(got[2], [])
        self.assertEqual(fake.calls, [url % 241805, url % 2, url % 3])
        # fetch's summary: a page with no g_mapperData is "no Wowhead points", an id never fetched is "not fetched"
        self.assertEqual(dr.points_split([241805, 2, 3, 2], got), ([2], [3]))


# A synthetic dungeon: UiMap 100 is the true floor, UiMap 200 a wrong candidate of the same map.
UI = {100: [dr.Assignment(100, (0, 0), (1, 1), (1000.0, -2000.0), (1100.0, -1900.0))],
      200: [dr.Assignment(200, (0, 0), (1, 1), (900.0, -2100.0), (1200.0, -1800.0))]}


def pct(wx, wy, a=UI[100][0]):
    """The inverse of to_world on the full rectangle, rounded like Wowhead (0.1 %)."""
    u = (a.r2[1] - wy) / (a.r2[1] - a.r1[1])
    v = (a.r2[0] - wx) / (a.r2[0] - a.r1[0])
    return [round(u * 100, 1), round(v * 100, 1)]


def page(coords):
    return 'g_mapperData = %s;' % json.dumps({"500": {"1": {"count": len(coords), "coords": coords}}})


def synthetic():
    rnd = random.Random(3)
    spots = {1: [(1020, -1980), (1022, -1975), (1060, -1940), (1063, -1944)], 2: [(1021, -1983), (1061, -1938)],
             3: [(1080, -1920), (1083, -1918), (1030, -1930)], 4: [(1040, -1960), (1075, -1975)]}
    packs = {1: [1, 1, 2, 2], 2: [1, 2], 3: [3, 3, 4], 4: [5, 6]}
    clones = []
    for cid, pts in spots.items():
        for k, _ in enumerate(pts):
            clones.append(dr.Clone(enemy=cid, clone=k + 1, id=cid, name="Mob %d" % cid, x=0.0, y=0.0,
                                   g=packs[cid][k], sublevel=1, is_boss=False))
    d = dr.Dungeon(index=1, stem="Synthetic", name="Synthetic", sublevels={1: "S"}, enemies=[], clones=clones)
    spawns = [dr.Spawn(10 * cid + k, cid, x, y, 5.0, "Mob %d" % cid) for cid in (1, 2, 4)
              for k, (x, y) in enumerate(spots[cid])]
    floors = {cid: dr.parse_mapper(page([pct(x, y) for x, y in spots[cid]])) for cid in (1, 2, 3)}
    # 4 wanders: 40 sightings within 3 yd of each spawn
    wander = [pct(x + rnd.uniform(-3, 3), y + rnd.uniform(-3, 3)) for x, y in spots[4] for _ in range(40)]
    floors[4] = dr.parse_mapper(page(wander))
    return d, spawns, floors, spots


class ReconTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d, cls.spawns, cls.floors, cls.spots = synthetic()
        cls.recon = dr.analyse(cls.d, 9999, cls.spawns, cls.floors, UI, max_error=3.0)

    def test_floor_fit_picks_the_true_uimap(self):
        fit = self.recon.fits["500/1"]
        self.assertEqual(fit.uimap, 100)
        self.assertEqual([u for u, _, _ in fit.candidates], [100, 200])
        self.assertTrue(fit.refs)

    def test_validate(self):
        checks = {k.id: k for k in self.recon.checks}
        self.assertEqual(sorted(checks), [1, 2, 4])
        for cid in (1, 2):
            self.assertTrue(all(d < 0.2 for _, _, d in checks[cid].pairs))
        self.assertTrue(all(p.sampled for p, _, _ in checks[4].pairs))
        self.assertTrue(all(d < 2.0 for _, _, d in checks[4].pairs))
        self.assertTrue(self.recon.floor_ok["500/1"])
        text = dr.validate_report(self.recon)
        self.assertIn("points  ids: 6 paired spawns", text)

    def test_place_missing(self):
        placed = dr.place_all(self.recon, self.spawns, UI)
        miss = [p for p in placed if p.id == 3]
        self.assertEqual(len(miss), 3)
        for p in miss:
            self.assertLess(min(math.hypot(p.x - x, p.y - y) for x, y in self.spots[3]), 0.2)
            self.assertEqual((p.spread, p.status, p.zsrc), (0.0, "no_mesh", "no_mesh"))
        self.assertEqual(sorted(p.pack for p in miss), ["g3 (2 of 2)", "g3 (2 of 2)", "g4 (1 of 1)"])

    def test_nearest_equidistant_spawns(self):
        a, b = dr.Spawn(1, 7, 10.0, 0.0, 5.0, "A"), dr.Spawn(2, 7, 10.0, 0.0, 5.0, "A")
        self.assertEqual(dr._nearest(0.0, 0.0, [a, b]), (10.0, a))
        self.assertEqual(dr._nearest(0.0, 0.0, []), (math.inf, None))
        fits = dr.fit_floors({7: dr.parse_mapper(page([pct(1020, -1980)]))},
                             [dr.Spawn(1, 7, 1020, -1980, 5.0, "A"), dr.Spawn(2, 7, 1020, -1980, 5.0, "A")], UI)
        self.assertEqual(fits["500/1"].uimap, 100)

    def test_kmeans_and_split(self):
        pts = [(0, 0), (1, 0), (0, 1), (50, 50), (51, 50)]
        got = sorted((round(x), round(y), len(m)) for x, y, m in dr.kmeans(pts, 2))
        self.assertEqual(got, [(0, 0, 3), (50, 50, 2)])
        self.assertEqual(dr.split_k(5, {"a": 10, "b": 2}), {"a": 4, "b": 1})
        self.assertEqual(dr.split_k(9, {"a": 3, "b": 2}), {"a": 3, "b": 2})

    def test_drafts(self):
        placed = [p for p in dr.place_all(self.recon, self.spawns, UI) if p.id == 3]
        placed[0].z, placed[0].status = 7.5, "ok"
        creature, skipped = dr.render_drafts(self.recon, placed, [(5, "Ghost", 2, "no Wowhead points")], "1.0",
                                             "2026-01-01")
        self.assertIn("SET @CGUID := 0;", creature)
        rows = [line for line in creature.splitlines() if line.startswith("(@CGUID+")]
        self.assertEqual(len(rows), 1)
        self.assertIn(",3,9999,", rows[0])
        self.assertIn("Mob 3: 1 Wowhead point(s) on floor 500/1 (UiMap 100), spread 0.0 yd, pack g", rows[0])
        self.assertTrue(rows[0].split(" -- ")[0].endswith(";"))
        self.assertTrue(all(line.startswith("--") for line in skipped.splitlines()))
        self.assertIn("-- 5 Ghost: 2 addon clone(s), no Wowhead points", skipped)


if __name__ == "__main__":
    unittest.main()
