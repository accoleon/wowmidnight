#!/usr/bin/env python3
"""Offline test for tools/dungeon-recon (item 1223): the Lua reader, the loaders, the fit, wing finding,
placement, validate and the drafts on synthetic data.

No addon, no DB, no mmaps: the tool imports click, plumbum and the navmesh reader lazily, so the standard
library + numpy load it.
"""

import importlib.util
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

    def test_anchor(self):
        a = dr.parse_anchor("246404:5016.0,-4846.0,-23.4")
        self.assertEqual((a.id, a.x, a.y, a.z), (246404, 5016.0, -4846.0, -23.4))
        self.assertIsNone(dr.parse_anchor("244100:4587.8,-5210.6").z)
        with self.assertRaises(dr.ReconError):
            dr.parse_anchor("244100:4587.8")


class FitTest(unittest.TestCase):
    def test_affine_and_loo(self):
        src = [(0, 0), (10, 0), (0, 10), (10, 10), (5, 3)]
        m = [[0.0, 1.5, 100.0], [-1.5, 0.0, 200.0]]
        dst = [(m[0][0] * x + m[0][1] * y + m[0][2], m[1][0] * x + m[1][1] * y + m[1][2]) for x, y in src]
        fit = dr.fit_affine(src, dst)
        self.assertTrue(max(abs(fit[i][j] - m[i][j]) for i in range(2) for j in range(3)) < 1e-9)
        self.assertTrue(max(dr.loo_errors(src, dst)) < 1e-6)
        # one moved anchor: its own leave-one-out error is the largest
        dst[4] = (dst[4][0] + 6, dst[4][1])
        loo = list(dr.loo_errors(src, dst))
        self.assertEqual(loo.index(max(loo)), 4)

    def test_similarity_mirror(self):
        m = dr.similarity_from_pairs((0, 0), (10, 0), (5, 5), (5, 25), reflect=True)
        p = dr.apply_affine(m, [(0, 10)])[0]
        self.assertAlmostEqual(p[0], 25.0)
        self.assertAlmostEqual(p[1], 5.0)

    def test_degenerate(self):
        line = [(0, 0), (10, 0.1), (20, 0), (30, 0.2)]
        self.assertIn("collinear", dr.degenerate(line, dr.fit_affine(line, line)))


def synthetic(seed=7):
    """Two wings drawn apart on the image; the second is mirrored and moved in the world."""
    rnd = random.Random(seed)
    clones, spawns = [], []
    wings = [((150, -380), lambda x, y: (4000 + 1.3 * y, 5000 - 1.3 * x)),
             ((620, -170), lambda x, y: (3000 - 1.1 * y, 4000 - 1.1 * x))]
    guid = 1
    enemy_ids = {}
    for w, (centre, world) in enumerate(wings):
        for pack in range(7):
            px = centre[0] + 35 * (pack % 3) - 35
            py = centre[1] + 35 * (pack // 3) - 35
            for k in range(3):
                cid = 500 + w * 10 + (pack + k) % 5  # five ids per wing, 4-5 clones each
                x, y = px + rnd.uniform(-6, 6), py + rnd.uniform(-6, 6)
                e = enemy_ids.setdefault(cid, len(enemy_ids) + 1)
                clone = dr.Clone(enemy=e, clone=len([c for c in clones if c.id == cid]) + 1, id=cid,
                                 name="Mob %d" % cid, x=x, y=y, g=w * 10 + pack, sublevel=1, is_boss=False)
                clones.append(clone)
                wx, wy = world(x, y)
                spawns.append(dr.Spawn(guid, cid, wx + rnd.uniform(-0.5, 0.5), wy + rnd.uniform(-0.5, 0.5),
                                       10.0 * w, clone.name))
                guid += 1
    # an id with no world spawn inside wing 1, and a lone clone far from both wings
    clones.append(dr.Clone(enemy=90, clone=1, id=999, name="Missing", x=150, y=-380, g=3, sublevel=1, is_boss=False))
    clones.append(dr.Clone(enemy=91, clone=1, id=998, name="Far", x=400, y=-520, g=None, sublevel=1,
                           is_boss=False))
    d = dr.Dungeon(index=1, stem="Synthetic", name="Synthetic", sublevels={1: "S"}, enemies=[], clones=clones)
    return d, spawns, wings


class CalibrateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d, cls.spawns, cls.wings = synthetic()
        cls.cal = dr.calibrate(cls.d, 9999, cls.spawns, max_error=5.0)

    def test_two_wings_fit(self):
        self.assertEqual(len(self.cal.roots), 2)
        for r in self.cal.regions:
            self.assertTrue(r.ok, r.reason)
            self.assertLess(r.median(), 1.5)

    def test_place_missing_and_far(self):
        places = {p.clone.id: p for p in dr.place(self.cal, None, {999, 998})}
        miss = places[999]
        wx, wy = self.wings[0][1](150, -380)
        self.assertLess(math.hypot(miss.x - wx, miss.y - wy), 3.0)
        self.assertEqual(miss.status, "no_mesh")  # no navmesh reader given
        self.assertEqual(places[998].status, "no_region")

    def test_validate(self):
        checks = dr.validate(self.d, 9999, self.spawns)
        self.assertEqual(len(checks), 10)
        errors = [e for k in checks for e in k.errors]
        self.assertGreater(len(errors), 30)
        self.assertLess(sorted(errors)[len(errors) // 2], 3.0)
        self.assertIn("median", dr.validate_report(self.d, 9999, checks, 5.0))

    def test_report(self):
        text = dr.calibration_report(self.cal)
        self.assertIn("R1", text)
        self.assertIn("no region: 1 clones", text)

    def test_drafts(self):
        places = dr.place(self.cal, None, {999, 998})
        for p in places:
            if p.x is not None:
                p.z, p.status = 12.5, "ok"
        creature, skipped = dr.render_drafts(self.cal, places, "1.0")
        self.assertIn("SET @CGUID := 0;", creature)
        rows = [line for line in creature.splitlines() if line.startswith("(@CGUID+")]
        self.assertEqual(len(rows), 1)
        self.assertIn(",999,9999,", rows[0])
        self.assertIn("Missing: addon enemy 90 clone 1 pack 3, region R", rows[0])
        self.assertTrue(rows[0].split(" -- ")[0].endswith(";"))
        self.assertTrue(all(line.startswith("--") for line in skipped.splitlines()))
        self.assertIn("Far: addon enemy 91 clone 1 pack -: no_region", skipped)


if __name__ == "__main__":
    unittest.main()
