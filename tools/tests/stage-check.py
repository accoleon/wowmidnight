#!/usr/bin/env python3
"""Offline test for `stage-library check`: a fixture stage file per finding kind (main stat, weapons, role against
seat, loadout quality, unknown ids), the `# intended:` annotation, a clean file, `--strict`, and the DB2 primary stat
of every spec against the documented rule.

No network, no model, no database. Items are read from the client DB2 files (data/dbc/enUS of the main checkout);
the tests are skipped when they are absent.
"""

import importlib.util
import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "stage-library" / "stage-library"
LIBRARY = ROOT / "stage-library"


def load_tool():
    loader = SourceFileLoader("stage_check_under_test", str(TOOL))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules[loader.name] = module
    loader.exec_module(module)
    return module


sl = load_tool()
HAVE_DB2 = (sl.DB2_DIR / "ItemSparse.db2").exists()
needs_db2 = unittest.skipUnless(HAVE_DB2, "client DB2 files (data/dbc/enUS) not found")

# Real items: a Windwalker's staff and holdable (intellect), a Restoration shaman's agility one-hander and dagger,
# a strength sword and trinket for a Holy paladin, plate for a Mage, a death knight's tier head.
STAFF, HOLDABLE = 245770, 193766
AGI_SWORD, AGI_DAGGER = 237850, 272269
STR_SWORD, STR_TRINKET = 237846, 265657
PLATE_HEAD = 271474
CLEAN_INCLUDE = "include library/the-venomous-abyss/heroic/deathknight-blood.p50.stage"

_data = {}


def data_and_resolver():
    if not _data:
        _data["db"] = sl.DataBase()
        _data["res"] = sl.Resolver(_data["db"])
    return _data["db"], _data["res"]


class CheckCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="stage-check-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def check(self, text, name="t.stage"):
        path = self.tmp / name
        path.write_text(text)
        out = io.StringIO()
        findings, unacknowledged = sl.run_check([path], LIBRARY, sl.DB2_DIR, out, data_and_resolver()[0])
        return findings, unacknowledged, out.getvalue()

    def kinds(self, findings):
        return sorted(f.kind for f in findings)


@needs_db2
class Findings(CheckCase):
    def test_clean_file(self):
        findings, open_, out = self.check(CLEAN_INCLUDE + "\nbot TankA human male deathknight blood 90 from deathknight_blood_p50\n")
        self.assertEqual(findings, [])
        self.assertEqual(open_, 0)
        self.assertIn("0 finding(s)", out)

    def test_main_stat(self):
        findings, _, out = self.check(
            "bot Anders human male monk windwalker\n  gear\n    main_hand=,id=%d\n    trinket1=,id=%d\n" % (STAFF, STR_TRINKET))
        main = [f for f in findings if f.kind == "main-stat"]
        self.assertEqual(len(main), 1)   # the staff (intellect); the strength/agility trinket fits agility
        self.assertEqual(main[0].line, 3)
        self.assertIn("wants agility", main[0].detail)
        self.assertIn("t.stage:3: Anders: main-stat:", out)

    def test_hybrid_stat_counts_for_each_stat(self):
        findings, _, _ = self.check("bot Fan human male paladin holy\n  gear\n    trinket2=,id=%d\n    main_hand=,id=%d\n" % (
            STR_TRINKET, STR_SWORD))
        self.assertEqual([f.line for f in findings if f.kind == "main-stat"], [3, 4])
        findings, _, _ = self.check("bot Rick human male paladin retribution\n  gear\n    trinket2=,id=%d\n" % STR_TRINKET)
        self.assertEqual([f for f in findings if f.kind == "main-stat"], [])

    def test_two_hander_with_an_off_hand(self):
        findings, _, _ = self.check(
            "bot Jay human male monk mistweaver\n  gear\n    main_hand=,id=%d\n    off_hand=,id=%d\n" % (STAFF, HOLDABLE))
        weapon = [f for f in findings if f.kind == "weapon"]
        self.assertEqual([f.line for f in weapon], [4])
        self.assertIn("behind the two-hander", weapon[0].detail)

    def test_second_one_hander_for_a_spec_that_cannot_dual_wield(self):
        findings, _, _ = self.check(
            "bot Agd dwarf male shaman restoration\n  gear\n    main_hand=,id=%d\n    off_hand=,id=%d\n" % (AGI_SWORD, AGI_DAGGER))
        self.assertIn("cannot dual wield", [f for f in findings if f.kind == "weapon"][0].detail)

    def test_item_the_class_cannot_use(self):
        findings, _, _ = self.check("bot Mia human female mage arcane\n  gear\n    head=,id=%d\n" % PLATE_HEAD)
        weapon = [f.detail for f in findings if f.kind == "weapon"]
        self.assertTrue(any("needs skill" in d for d in weapon), weapon)
        self.assertTrue(any("allowable classes" in d for d in weapon), weapon)

    def test_gear_forms_resolve_alike(self):
        """`.bots give ... <slot>` lines and a simc block give the same findings as a gear block."""
        give = self.check("bot Anders human male monk windwalker\n  .bots give Anders %d 1 0 6652 15\n" % STAFF)[0]
        simc = self.check("bot Anders human male monk\n  simc\n    spec=windwalker\n    main_hand=,id=%d\n" % STAFF)[0]
        gear = self.check("bot Anders human male monk windwalker\n  gear\n    main_hand=,id=%d\n" % STAFF)[0]
        for found in (give, simc, gear):
            self.assertEqual(self.kinds(found), ["main-stat"])

    def test_defaults_and_templates_layer_like_the_runner(self):
        text = ("defaults\n  level 90\n\ntemplate Wind\n  spec windwalker\n  gear\n    main_hand=,id=%d\n\n"
                "bot Anders human male monk from Wind\n" % STAFF)
        findings, _, _ = self.check(text)
        self.assertEqual([(f.bot, f.line, f.kind) for f in findings if f.bot == "Anders"], [("Anders", 7, "main-stat")])

    def test_role_against_seat(self):
        text = ("bot Hal human male priest holy\n  goal questing\n  gear provision dps\n"
                "bot Tom human male warrior protection\n  goal raiding\n"
                "raid Hal,Tom\n")
        findings, _, _ = self.check(text)
        role = [f.detail for f in findings if f.kind == "role"]
        self.assertTrue(any("gear provision dps" in d for d in role), role)
        self.assertTrue(any("goal questing on a seat of the raid block" in d for d in role), role)

    def test_ungrouped_raiding_goal_is_one_finding(self):
        findings, _, _ = self.check("defaults\n  goal raiding\n\nbot A human male warrior arms\nbot B human male mage fire\n")
        role = [f for f in findings if f.kind == "role"]
        self.assertEqual(len(role), 1)
        self.assertIn("2 bot(s) have goal raiding", role[0].detail)

    def test_party_role_mix(self):
        names = "A B C D E".split()
        specs = ["warrior arms", "mage fire", "priest holy", "rogue outlaw", "hunter marksmanship"]
        text = "".join("bot %s human male %s\n" % (n, s) for n, s in zip(names, specs)) + "party A,B,C,D,E\n"
        role = [f.detail for f in self.check(text)[0] if f.kind == "role"]
        self.assertTrue(any("one tank" in d for d in role), role)

    def test_loadout_of_a_raid_stage(self):
        text = ("defaults\n  goal raiding\n\nbot Maddox human male rogue outlaw\n  gear\n    head=,id=%d\n" % PLATE_HEAD)
        loadout = [f.detail for f in self.check(text)[0] if f.kind == "loadout"]
        self.assertTrue(any("slot neck is empty" in d for d in loadout), loadout)
        self.assertTrue(any("tier pieces" in d for d in loadout), loadout)

    def test_library_tier_template_gets_the_loadout_check(self):
        text = "template rogue_outlaw_p50\n  spec outlaw\n  gear\n    head=,id=%d\n" % PLATE_HEAD
        self.assertTrue([f for f in self.check(text)[0] if f.kind == "loadout"])
        text = "template rogue_outlaw_p25\n  spec outlaw\n  gear\n    head=,id=%d\n" % PLATE_HEAD
        self.assertEqual([f for f in self.check(text)[0] if f.kind == "loadout"], [])

    def test_unknown_ids(self):
        text = ("bot Kay human male rogue outlaw\n  spells 4294000\n  gear\n    head=,id=99999999\n"
                "    neck=,id=%d,bonus_id=999999,enchant_id=999999,gem_id=%d\n" % (PLATE_HEAD, PLATE_HEAD))
        unknown = [f.detail for f in self.check(text)[0] if f.kind == "unknown-id"]
        self.assertEqual(len(unknown), 5, unknown)
        for what in ("item 99999999", "bonus list 999999", "enchant 999999", "gem %d" % PLATE_HEAD, "spell 4294000"):
            self.assertTrue(any(what in d for d in unknown), (what, unknown))

    def test_missing_include_is_a_parse_finding(self):
        findings, _, _ = self.check("include library/nowhere.stage\n")
        self.assertEqual(self.kinds(findings), ["parse"])


@needs_db2
class Annotation(CheckCase):
    LINES = "bot Anders human male monk windwalker%s\n  gear\n    main_hand=,id=%d%s\n"

    def test_line_annotation_acknowledges(self):
        findings, open_, out = self.check(self.LINES % ("", STAFF, "  # intended: counter-test of a wrong-stat staff"))
        self.assertEqual(self.kinds(findings), ["main-stat"])
        self.assertEqual(findings[0].ack, "counter-test of a wrong-stat staff")
        self.assertEqual(open_, 0)
        self.assertIn("acknowledged: counter-test of a wrong-stat staff (", out)
        self.assertIn("1 finding(s), 1 acknowledged", out)

    def test_header_annotation_acknowledges_the_bots_findings(self):
        findings, open_, _ = self.check(self.LINES % ("  # intended: wrong gear on purpose", STAFF, ""))
        self.assertEqual(open_, 0)
        self.assertTrue(all(f.ack == "wrong gear on purpose" for f in findings))

    def test_other_comments_do_not_acknowledge(self):
        _, open_, _ = self.check(self.LINES % ("", STAFF, "  # a staff"))
        self.assertEqual(open_, 1)

    def test_annotation_is_ignored_by_the_stage_parser(self):
        """The runner drops everything from `#` on (BotStageFile.cpp Lex), so the annotation never changes a line."""
        line = sl.SLine(Path("x"), 1, "    main_hand=,id=1  # intended: why")
        self.assertEqual(line.body, "main_hand=,id=1")
        self.assertEqual(line.intended, "why")


@needs_db2
class PrimaryStat(unittest.TestCase):
    def test_db2_primary_stat_matches_the_rule(self):
        db, _ = data_and_resolver()
        agi = {"Hunter", "Rogue", "Demon Hunter"}
        agi_specs = {"Windwalker", "Brewmaster", "Feral", "Guardian", "Enhancement"}
        strength = {"Warrior", "Death Knight", "Traveler"}  # DB2 carries the Traveler specs as strength
        strength_specs = {"Retribution", "Protection"}
        for sid, s in db.specs.spec.items():
            cls = db.specs.class_name[s["class_id"]]
            if cls == "Demon Hunter" and s["name"] == "Devourer":
                want = sl.INT   # DB2 carries it: the Devourer is an intellect spec
            elif cls in agi or s["name"] in agi_specs and cls in ("Monk", "Druid", "Shaman"):
                want = sl.AGI
            elif cls in strength or (cls == "Paladin" and s["name"] in strength_specs):
                want = sl.STR
            elif cls == "Warrior" or cls == "Death Knight":
                want = sl.STR
            else:
                want = sl.INT
            if cls == "Warrior" and s["name"] == "Protection":
                want = sl.STR
            self.assertEqual(db.spec_primary(sid), want, "%s %s" % (cls, s["name"]))


@needs_db2
class Cli(unittest.TestCase):
    @unittest.skipUnless(shutil.which("uv"), "uv not installed")
    def test_strict_exit_status(self):
        tmp = Path(tempfile.mkdtemp(prefix="stage-check-cli-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        bad = tmp / "bad.stage"
        bad.write_text("bot Anders human male monk windwalker\n  gear\n    main_hand=,id=%d\n" % STAFF)
        ok = tmp / "ok.stage"
        ok.write_text("bot Anders human male monk windwalker\n  gear\n    main_hand=,id=%d  # intended: counter-test\n" % STAFF)

        def run(*args):
            return subprocess.run([str(TOOL), "check", *args], capture_output=True, text=True, cwd=tmp)

        self.assertEqual(run(str(bad)).returncode, 0)
        self.assertEqual(run("--strict", str(bad)).returncode, 1)
        self.assertEqual(run("--strict", str(ok)).returncode, 0)
        self.assertIn("acknowledged: counter-test", run(str(ok)).stdout)


if __name__ == "__main__":
    unittest.main()
