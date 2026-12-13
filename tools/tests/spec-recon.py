#!/usr/bin/env python3
"""Offline test for tools/spec-recon: the Icy Veins, Wowhead and Method guide readers on fixtures
trimmed from the saved pages (tools/tests/spec-recon-fixtures/), the display-options expression, the build and
tree choice, the URL path against a fake Loader, and the CLI's error exit.

No network, browser, DB2 or model: the tool imports click lazily and the spell names come from a stub table.
"""

import importlib.util
import json
import shutil
import subprocess
import sys
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "spec-recon" / "spec-recon"
FIX = HERE / "spec-recon-fixtures"


def load_tool():
    loader = SourceFileLoader("spec_recon_under_test", str(TOOL))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules[loader.name] = module
    loader.exec_module(module)
    return module


sr = load_tool()
NAMES = {470057: "Voltaic Blaze", 444995: "Surging Totem", 197214: "Sundering", 60103: "Lava Lash",
         201900: "Hot Hand", 453405: "Whirling Fire", 384352: "Doom Winds", 1218047: "Primordial Storm",
         187880: "Maelstrom Weapon", 187874: "Crash Lightning", 17364: "Stormstrike", 188196: "Lightning Bolt"}
sr.spell_name = lambda i: NAMES.get(int(i), "spell %s" % i)


def guide(name, tree, build="", tabs=sr.TABS):
    g = sr.parse_guide((FIX / name).read_text(), name)
    return sr.select(g, tree, build, list(tabs))


def texts(g, tab):
    return [ln.text for ln in g.tabs[tab].lines]


class IcyVeins(unittest.TestCase):
    def test_trees_and_builds(self):
        g = sr.parse_guide((FIX / "icyveins.html").read_text(), "x")
        self.assertEqual(g.choice.trees, {"Stormbringer": ["Raid / Single Target", "Mythic+ / AoE"],
                                          "Totemic": ["Raid / Single Target", "Mythic+ / AoE"]})

    def test_totemic_single_target(self):
        g = guide("icyveins.html", "Totemic", "Raid", ["single"])
        t = texts(g, "single")
        self.assertEqual(len(t), 13)
        self.assertEqual(t[0], "Voltaic Blaze if Flame Shock isn't active")
        self.assertEqual(t[1], "Surging Totem")
        self.assertEqual(t[-1], "Lightning Bolt with 5+ Maelstrom Weapon stacks")
        self.assertEqual(g.tabs["single"].lines[2].notes, ["Aim to sync up every other cast with Surging Totem."])
        self.assertTrue(t[9].startswith("Lightning Bolt with 10 Maelstrom Weapon stacks"))
        self.assertIn("Elemental Tempo will reset Lava Lash cooldown", g.tabs["single"].lines[9].notes[0])
        self.assertEqual(t[10:12], ["Lava Lash", "Stormstrike"])
        self.assertIn("Sundering", g.talents_on)
        self.assertNotIn("Ascendance", g.talents_on)
        self.assertEqual(g.build, "Raid / Single Target")

    def test_class_filter_drops_lines_of_the_other_tree(self):
        st = texts(guide("icyveins.html", "Stormbringer", "", ["single"]), "single")
        self.assertNotIn("Surging Totem", st)
        self.assertNotIn("Doom Winds", st)   # talent-0 (Ascendance) is on: the Doom Winds line holds only when it is off
        self.assertIn("Ascendance", " ".join(st))

    def test_build_changes_the_aoe_list(self):
        raid = guide("icyveins.html", "Totemic", "Raid", ["aoe"])
        mplus = guide("icyveins.html", "Totemic", "Mythic+", ["aoe"])
        self.assertTrue(any("Chain Lightning" in x for x in texts(mplus, "aoe")))
        self.assertIn("Fire Nova", mplus.talents_on)
        self.assertNotIn("Fire Nova", raid.talents_on)

    def test_openers_and_tab_notes(self):
        g = guide("icyveins.html", "Totemic", "")
        self.assertEqual(texts(g, "opener-single")[0], "Pre-cast Crash Lightning")
        self.assertEqual(texts(g, "opener-single")[-1], "Continue with normal ability priority.")
        self.assertEqual(g.tabs["opener-single"].lines[0].notes, ["Avoid hitting anything early!"])
        self.assertTrue(any("Totemic" in n for _, n in g.tabs["opener-single"].notes))
        self.assertEqual(len(texts(g, "opener-aoe")), 9)

    def test_spell_ids_of_a_line(self):
        g = guide("icyveins.html", "Totemic", "", ["single"])
        self.assertEqual(g.tabs["single"].lines[1].spells, [444995])


class Wowhead(unittest.TestCase):
    def test_trees_and_potion_builds(self):
        g = sr.parse_guide((FIX / "wowhead.html").read_text(), "x")
        self.assertEqual(list(g.choice.trees), ["Stormbringer", "Totemic"])
        self.assertEqual(g.choice.trees["Totemic"], ["Liquid Luster", "Recklessness", "Light's Potential"])
        self.assertEqual(g.choice.default_build["Totemic"], "Recklessness")

    def test_totemic_single_target(self):
        g = guide("wowhead.html", "Totemic", "", ["single"])
        t = texts(g, "single")
        self.assertEqual(t, ["Voltaic Blaze", "Surging Totem", "Lava Lash with Hot Hand or Whirling Fire active",
                             "Sundering", "Doom Winds", "Primordial Storm with 10 Maelstrom Weapon", "Crash Lightning",
                             "Stormstrike during Doom Winds", "Lightning Bolt with 10 Maelstrom Weapon", "Lava Lash",
                             "Stormstrike", "Lightning Bolt with 5+ Maelstrom Weapon"])
        lines = g.tabs["single"].lines
        self.assertIn("5 Maelstrom Weapon stacks", lines[8].notes[0])   # tooltip SpendT-ST
        self.assertIn("off the GCD", lines[4].notes[0])                 # DoomT-ST
        self.assertEqual(lines[2].notes, [])
        self.assertEqual(g.tabs["single"].notes[0][0], "Totemic Notes")

    def test_stormbringer_lines_differ(self):
        t = texts(guide("wowhead.html", "Stormbringer", "", ["single"]), "single")
        self.assertEqual(len(t), 9)
        self.assertEqual(t[0], "Voltaic Blaze")
        self.assertNotIn("Surging Totem", t)

    def test_opener_potion_options(self):
        rk = texts(guide("wowhead.html", "Totemic", "Recklessness", ["opener-single"]), "opener-single")
        ll = texts(guide("wowhead.html", "Totemic", "Liquid", ["opener-single"]), "opener-single")
        self.assertTrue(any("Potion of Recklessness" in x or "spell 1236994" in x for x in rk))
        self.assertFalse(any("spell 1236994" in x for x in ll))
        self.assertTrue(any("spell 1295132" in x for x in ll))
        self.assertEqual(len(rk), 10)

    def test_aoe_opener_is_the_aoe_style(self):
        a = texts(guide("wowhead.html", "Totemic", "", ["opener-aoe"]), "opener-aoe")
        s = texts(guide("wowhead.html", "Totemic", "", ["opener-single"]), "opener-single")
        self.assertNotEqual(a, s)

    def test_display_option_expressions(self):
        ev = sr.wh_expr
        self.assertTrue(ev("SB-Master|T-Master", {"T-Master"}))
        self.assertFalse(ev("!(SB-Master)&!(T-Master)", {"T-Master"}))
        self.assertTrue(ev("!(A)&!(B)&!(C)", set()))
        self.assertTrue(ev("A&B|C", {"C"}))
        self.assertFalse(ev("A&(B|C)", {"C"}))


class Method(unittest.TestCase):
    def test_totemic_lists(self):
        g = guide("method.html", "Totemic")
        t = texts(g, "single")
        self.assertEqual(t[0], "Voltaic Blaze")
        self.assertEqual(t[1], "Lava Lash in Hot Hand")
        self.assertEqual(len(t), 9)
        self.assertEqual(texts(g, "opener-single")[:3], ["Voltaic Blaze", "Surging Totem", "Sundering"])
        self.assertTrue(g.tabs["single"].notes[0][1].startswith("At two targets"))
        self.assertTrue(any(n.startswith("Doom Winds takes the role") for _, n in g.tabs["single"].notes))
        self.assertTrue(g.tabs["aoe"].absent)

    def test_stormbringer(self):
        t = texts(guide("method.html", "Stormbringer", "", ["single"]), "single")
        self.assertEqual(len(t), 8)

    def test_build_is_refused(self):
        with self.assertRaises(sr.ReconError):
            guide("method.html", "Totemic", "Raid")


class Driver(unittest.TestCase):
    def test_listing_without_tree(self):
        out = sr.run_guide(str(FIX / "icyveins.html"), None, None, None, False)
        self.assertIn("Totemic", out)
        self.assertIn("build: Mythic+ / AoE", out)

    def test_text_output_numbers_lines_and_notes(self):
        out = sr.run_guide(str(FIX / "icyveins.html"), "totemic", None, "single", False)
        self.assertIn(" 1. Voltaic Blaze if Flame Shock isn't active", out)
        self.assertIn(" 3. Sundering (note: Aim to sync up every other cast with Surging Totem.)", out)
        self.assertIn("tree: Totemic", out)
        self.assertIn("talents on:", out)

    def test_json(self):
        d = json.loads(sr.run_guide(str(FIX / "wowhead.html"), "Totemic", None, "single", True))
        self.assertEqual(d["tree"], "Totemic")
        self.assertEqual(len(d["tabs"]["single"]["lines"]), 12)
        self.assertEqual(d["tabs"]["single"]["lines"][1]["spells"][0], {"id": 444995, "name": "Surging Totem"})

    def test_unknown_tree_names_the_choices(self):
        with self.assertRaises(sr.ReconError) as cm:
            sr.run_guide(str(FIX / "icyveins.html"), "Elemental", None, None, False)
        self.assertIn("Stormbringer, Totemic", str(cm.exception))

    def test_not_a_guide(self):
        p = FIX / "icyveins.html"
        with self.assertRaises(sr.ReconError):
            sr.parse_guide("<html><body>nothing</body></html>", str(p))

    def test_url_failure_prints_the_hint_and_the_save_instruction(self):
        class Boom:
            def load(self, url, tabs=False):
                raise sr.pageload.PageError("challenge", url, "a bot challenge")

        real = sr.pageload.Loader
        sr.pageload.Loader = Boom
        try:
            with self.assertRaises(sr.ReconError) as cm:
                sr.read_source("https://example.invalid/guide")
        finally:
            sr.pageload.Loader = real
        msg = str(cm.exception)
        self.assertIn("--headed", msg)
        self.assertIn("File > Save Page As", msg)
        self.assertIn("docs/reference/", msg)

    def test_url_loads_the_page_html(self):
        text = (FIX / "method.html").read_text()

        class Fake:
            def load(self, url, tabs=False):
                return sr.pageload.Page(url, 200, "t", text)

        real = sr.pageload.Loader
        sr.pageload.Loader = Fake
        try:
            got, label = sr.read_source("https://example.invalid/guide")
        finally:
            sr.pageload.Loader = real
        self.assertEqual(got, text)
        self.assertEqual(label, "https://example.invalid/guide")

    def test_cli_error_exit(self):
        if not shutil.which("uv"):
            self.skipTest("uv is not installed")
        r = subprocess.run([str(TOOL), "guide", str(FIX / "nope.html")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("spec-recon: ", r.stderr)
        self.assertEqual(r.stdout, "")


if __name__ == "__main__":
    unittest.main()
