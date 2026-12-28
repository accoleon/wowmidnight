#!/usr/bin/env python3
"""Offline test for tools/stage-library: the talent export string encoder against a Python port of the
worldserver's decoder (round trips), the Warcraft Logs slot -> SimulationCraft slot map, the bot name
generator, the percentile pick, the budget guard against a fake transport, and a golden `from-report` output
from a fixture cache.

No network, no model, no database. The class talent trees, races and specializations are read from the client
DB2 files (data/dbc/enUS of the main checkout); a test that needs them is skipped when they are absent.
"""

import gzip
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from concurrent.futures import ThreadPoolExecutor
from importlib.machinery import SourceFileLoader
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "stage-library"
FIXTURES = HERE / "fixtures"


def load_tool():
    loader = SourceFileLoader("stage_library_under_test", str(TOOL))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules[loader.name] = module
    loader.exec_module(module)
    return module


sl = load_tool()
HAVE_DB2 = (sl.DB2_DIR / "TraitNode.db2").exists()
needs_db2 = unittest.skipUnless(HAVE_DB2, "client DB2 files (data/dbc/enUS) not found")

_cache = {}


def data():
    if "specs" not in _cache:
        _cache["specs"] = sl.Specs()
        _cache["talents"] = sl.Talents()
    return _cache["specs"], _cache["talents"]


def fixture_fight():
    return json.loads((FIXTURES / "fight.json").read_text())


def put_cache(cache, query, data_):
    p = Path(cache) / ("%s.json.gz" % hashlib.sha256(query.encode()).hexdigest()[:40])
    p.write_bytes(gzip.compress(json.dumps({"query": query, "fetched": 0, "data": data_}).encode()))


def fixture_cache(cache):
    fx = fixture_fight()
    put_cache(cache, sl.q_fight(fx["code"], fx["fight"]), fx["fights"])
    put_cache(cache, sl.q_player_details(fx["code"], fx["fight"]), fx["player_details"])
    return fx


class SlotMap(unittest.TestCase):
    def test_every_slot_is_named_once(self):
        self.assertEqual(sorted(sl.WCL_SLOT), list(range(18)))
        self.assertEqual(len(set(sl.WCL_SLOT.values())), 18)
        self.assertEqual(sorted(sl.WCL_SLOT.values()), sorted(sl.SLOT_ORDER))

    def test_known_slots(self):
        m = sl.WCL_SLOT
        self.assertEqual([m[0], m[1], m[2], m[4], m[5], m[6], m[7], m[8], m[9]],
                         ["head", "neck", "shoulder", "chest", "waist", "legs", "feet", "wrist", "hands"])
        self.assertEqual([m[10], m[11], m[12], m[13], m[14], m[15], m[16], m[17]],
                         ["finger1", "finger2", "trinket1", "trinket2", "back", "main_hand", "off_hand", "tabard"])

    def test_lines(self):
        gear = [
            {"slot": 14, "id": 5, "bonusIDs": [1, 2, 3]},
            {"slot": 0, "id": 7, "bonusIDs": [], "permanentEnchant": 99, "gems": [{"id": 11}, {"id": 12}]},
            {"slot": 17, "id": 0},
            {"slot": 15, "id": 9, "gems": [13]},
            {"slot": 3, "id": 4},
        ]
        self.assertEqual(sl.gear_lines(gear), [
            "head=,id=7,enchant_id=99,gem_id=11/12",
            "back=,id=5,bonus_id=1/2/3",
            "shirt=,id=4",
            "main_hand=,id=9,gem_id=13",
        ])


class Names(unittest.TestCase):
    def test_letters_only_unique_deterministic(self):
        used = set()
        names = [sl.gen_name("CODE|7|%d" % i, used) for i in range(400)]
        self.assertEqual(len(set(names)), 400)
        for n in names:
            self.assertRegex(n, r"^[A-Z][a-z]+$")
            self.assertTrue(2 <= len(n) <= 12, n)
        again = set()
        self.assertEqual(names, [sl.gen_name("CODE|7|%d" % i, again) for i in range(400)])

    def test_collision_and_player_name_avoided(self):
        first = sl.gen_name("s", set())
        used = {first}
        second = sl.gen_name("s", used)
        self.assertNotEqual(first, second)
        third = sl.gen_name("s", set(), avoid=[first.upper()])
        self.assertNotEqual(third.lower(), first.lower())


class Percentiles(unittest.TestCase):
    def test_nearest_real_character(self):
        recs = [{"ilvl": v, "code": "c", "fight": i} for i, v in enumerate([280, 290, 300, 320, 330])]
        self.assertEqual(sl.choose_tier(recs, "p25", )["ilvl"], 290)   # percentile 25 = 290
        self.assertEqual(sl.choose_tier(recs, "p50")["ilvl"], 300)
        self.assertEqual(sl.choose_tier(recs, "p90")["ilvl"], 330)     # percentile 90 = 326
        self.assertEqual(sl.choose_tier(recs[:1], "p90")["ilvl"], 280)

    def test_tie_is_deterministic(self):
        recs = [{"ilvl": v, "code": "c", "fight": i} for i, v in enumerate([300, 310])]
        self.assertEqual(sl.choose_tier(recs, "p50"), sl.choose_tier(list(reversed(recs)), "p50"))

    def test_pct(self):
        self.assertEqual(sl.pct([1, 2, 3, 4], 50), 2.5)
        self.assertIsNone(sl.pct([], 50))


class BudgetGuard(unittest.TestCase):
    def fake(self, spent, calls):
        def transport(url, body, headers):
            if "oauth" in url:
                return {"access_token": "x"}
            q = json.loads(body)["query"]
            calls.append(q)
            if "rateLimitData" in q:
                return {"data": {"rateLimitData": {"limitPerHour": 1000, "pointsSpentThisHour": spent,
                                                   "pointsResetIn": 120}}}
            return {"data": {"ok": 1}}
        return transport

    def test_stops_when_points_are_spent(self):
        with tempfile.TemporaryDirectory() as d:
            env = Path(d) / "wcl.env"
            env.write_text("WCL_ID=a\nWCL_SECRET=b\n")
            calls = []
            w = sl.Wcl(d, env_file=env, transport=self.fake(990, calls), reserve=40)
            with self.assertRaises(sl.BudgetExhausted):
                w.query("{ a }")
            self.assertFalse([c for c in calls if "rateLimitData" not in c])

    def test_cached_query_costs_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            put_cache(d, "{ a }", {"ok": 1})
            w = sl.Wcl(d, offline=True)
            self.assertEqual(w.query("{ a }"), {"ok": 1})
            self.assertEqual(w.points_used(), 0)
            with self.assertRaises(sl.StageError):
                w.query("{ b }")


@needs_db2
class Races(unittest.TestCase):
    def test_table_races_are_playable_and_allowed(self):
        specs, _ = data()
        for faction, table in sl.CLASS_RACES.items():
            self.assertEqual(sorted(table), list(range(1, 14)))
            for class_id, races in table.items():
                for r in races:
                    self.assertTrue(specs.allowed(class_id, r), (faction, class_id, r))
                    self.assertEqual(specs.race_faction[r], 0 if faction == "alliance" else 1, (faction, r))

    def test_deterministic(self):
        specs, _ = data()
        a = [sl.race_for(specs, "horde", 5, "CODE", 3, i) for i in range(20)]
        self.assertEqual(a, [sl.race_for(specs, "horde", 5, "CODE", 3, i) for i in range(20)])


@needs_db2
class TalentExport(unittest.TestCase):
    def wcl_players(self):
        specs, _ = data()
        out = []
        for role, ps in fixture_fight()["player_details"]["reportData"]["report"]["playerDetails"]["data"][
                "playerDetails"].items():
            for p in ps:
                out.append((p["combatantInfo"]["specIDs"][0], p["combatantInfo"]["talentTree"]))
        return out

    def test_wcl_trees_round_trip(self):
        _, talents = data()
        players = self.wcl_players()
        self.assertGreaterEqual(len(players), 5)
        for spec_id, tree in players:
            text = talents.encode(spec_id, tree)
            dec = talents.decode(text, spec_id)
            bought, granted_only = talents.purchases(spec_id, tree)
            want = sorted((n, e, r) for n, v in bought.items() for e, r in v)
            got = {}
            for k in dec["ranks"]:
                got[k] = got.get(k, 0) + 1
            self.assertEqual(want, sorted((n, e, r) for (n, e), r in got.items()), spec_id)
            self.assertEqual(sorted(granted_only), sorted(dec["granted_nodes"]), spec_id)
            self.assertEqual(self.reencode(talents, spec_id, dec), text, spec_id)
            # the logged ranks are the paid ranks plus the ranks the core grants
            logged = {}
            for t in tree:
                logged[(t["nodeID"], t["id"])] = logged.get((t["nodeID"], t["id"]), 0) + t["rank"]
            grants = talents.granted_ranks(spec_id)
            for key, rank in logged.items():
                self.assertEqual(rank, got.get(key, 0) + min(rank, grants.get(key, 0)), (spec_id, key))
            self.assertEqual(dec["bits_left"] < 6, True)

    @staticmethod
    def reencode(talents, spec_id, dec):
        """The string rebuilt from a decoding: paid ranks plus the grants, and the granted-only nodes."""
        grants = talents.granted_ranks(spec_id)
        ranks = {}
        for k in dec["ranks"]:
            ranks[k] = ranks.get(k, 0) + 1
        tree = [{"nodeID": n, "id": e, "rank": r + grants.get((n, e), 0)} for (n, e), r in ranks.items()]
        for node in dec["granted_nodes"]:
            entry = next(e for (n, e) in grants if n == node)
            tree.append({"nodeID": node, "id": entry, "rank": grants[(node, entry)]})
        return talents.encode(spec_id, tree)

    def test_header(self):
        _, talents = data()
        spec_id, tree = self.wcl_players()[0]
        text = talents.encode(spec_id, tree)
        r = sl.BitReader(text)
        self.assertEqual((r.read(8), r.read(16)), (2, spec_id))
        self.assertEqual([r.read(8) for _ in range(16)], [0] * 16)

    def test_decoder_errors(self):
        _, talents = data()
        spec_id, tree = self.wcl_players()[0]
        text = talents.encode(spec_id, tree)
        with self.assertRaisesRegex(sl.TalentError, "spec_"):
            talents.decode(text, spec_id + 1)
        with self.assertRaisesRegex(sl.TalentError, "bad_character"):
            talents.decode("!!!", spec_id)
        with self.assertRaisesRegex(sl.TalentError, "truncated"):
            talents.decode(text[:40], spec_id)

    def test_bit_order(self):
        w = sl.BitWriter()
        w.write(0b101, 3)
        w.write(1, 1)
        w.write(0x3F, 6)
        self.assertEqual(w.text(), "9P")   # bits 1,0,1,1 | 1,1,1,1,1,1: 0b111101 = 61 -> 9, 0b001111 = 15 -> P

    def test_bot_talent_build_round_trip(self):
        """Every spec's compiled purchase list (the rows of characters.bot_talent_build, built from the local
        Zygor addon by tools/talent-compiler) survives encode -> decode, and decode -> encode gives the string."""
        addon = sl.MAIN / "client" / "_retail_" / "Interface" / "AddOns" / "ZygorGuidesViewer"
        if not addon.exists() or not subprocess.run(["which", "lua"], capture_output=True).returncode == 0:
            self.skipTest("the Zygor addon or lua is absent: no compiled bot_talent_build rows")
        _, talents = data()
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "talents.sql"
            r = subprocess.run([sys.executable, str(sl.ROOT / "tools" / "talent-compiler" / "compile_talents.py"),
                                "--addon", str(addon), "--dbc", str(sl.DB2_DIR), "--out", str(out)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            rows = {}
            for m in re.finditer(r"^\((\d+),(\d+),(\d+),(\d+)\)", out.read_text(), re.M):
                rows.setdefault(int(m.group(1)), []).append((int(m.group(3)), int(m.group(4))))
        self.assertGreaterEqual(len(rows), 30)
        for spec_id, steps in rows.items():
            text = talents.encode_ranks(spec_id, steps)
            dec = talents.decode(text, spec_id)
            self.assertEqual(sorted(dec["ranks"]), sorted(steps), spec_id)
            self.assertEqual(self.reencode(talents, spec_id, dec), text, spec_id)


@needs_db2
class FromReport(unittest.TestCase):
    def render(self):
        specs, talents = data()
        with tempfile.TemporaryDirectory() as d:
            fx = fixture_cache(d)
            w = sl.Wcl(d, offline=True)
            return sl.render_report(w, specs, talents, fx["code"], fx["fight"]), w

    def test_golden(self):
        text, w = self.render()
        golden = FIXTURES / "from-report.golden.stage"
        if os.environ.get("UPDATE_GOLDEN"):
            golden.write_text(text)
        self.assertEqual(text, golden.read_text())
        self.assertEqual(w.points_used(), 0)

    def test_shape(self):
        text, _ = self.render()
        lines = text.splitlines()
        bots = [l for l in lines if l.startswith("bot ")]
        self.assertEqual(len(bots), 6)
        self.assertEqual(len([l for l in lines if l.startswith(("raid ", "party "))]), 1)
        self.assertTrue(lines[-2].startswith("raid "))   # 6 bots
        self.assertEqual(lines[-1], "  finder 3316")
        names = [b.split()[1] for b in bots]
        self.assertEqual(lines[-2].split()[1].split(","), names)
        self.assertEqual(len(set(names)), 6)
        self.assertNotRegex(text, r"Player\d")
        for b in bots:
            self.assertRegex(b, r"^bot [A-Z][a-z]{1,11} [A-Za-z]+ (?:(?:Alliance|Horde) )?(Male|Female) [A-Za-z]+ [A-Za-z]+ 90$")
        # every gear slot of the log is a line, except the tabard
        fx = fixture_fight()
        gear = [g for ps in fx["player_details"]["reportData"]["report"]["playerDetails"]["data"][
            "playerDetails"].values() for p in ps for g in p["combatantInfo"]["gear"]]
        tabards = sum(1 for g in gear if g.get("id") and g.get("slot") == 17)
        self.assertGreater(tabards, 0)
        self.assertEqual(len(re.findall(r"^    [a-z_0-9]+=,id=", text, re.M)), sl.equipped_count(gear) - tabards)
        self.assertNotIn("tabard=", text)

    def test_party_for_five(self):
        specs, talents = data()
        with tempfile.TemporaryDirectory() as d:
            fx = fixture_cache(d)
            details = fx["player_details"]
            pd = details["reportData"]["report"]["playerDetails"]["data"]["playerDetails"]
            pd["dps"] = pd["dps"][:2]
            put_cache(d, sl.q_player_details(fx["code"], fx["fight"]), details)
            text = sl.render_report(sl.Wcl(d, offline=True), specs, talents, fx["code"], fx["fight"])
        self.assertTrue(text.splitlines()[-2].startswith("party "))


@needs_db2
class FinderLine(unittest.TestCase):
    """The `finder` line of a group block: the dungeon finder dungeon of the fight's encounter and difficulty."""

    @classmethod
    def setUpClass(cls):
        cls.finder = sl.Finder()

    def test_raid_finder_wing_holds_the_encounter(self):
        self.assertEqual(self.finder.lookup(1, 3470), (True, 3316, None))   # Nek'zali -> The Soulcoilers
        self.assertEqual(self.finder.lookup(1, 3470)[1], 3316)

    def test_venomous_abyss_wing_holds_the_encounter(self):
        # DB2 FinalEncounterID names the wrong boss for 3317-3319: the wing is the one that holds the encounter
        for wing, bosses in ((3316, (3470, 3421)), (3317, (3445, 3455)), (3318, (3497, 3420)), (3319, (3429, 3492))):
            for boss in bosses:
                self.assertEqual(self.finder.lookup(1, boss), (True, wing, None), boss)

    def test_unknown_encounter_is_a_bare_finder_with_the_reason(self):
        ok, dungeon, why = self.finder.lookup(1, 999999)
        self.assertEqual((ok, dungeon), (True, None))
        self.assertIn("not in DungeonEncounter", why)

    def test_other_raid_difficulties_have_no_finder_entry(self):
        for d in (3, 4, 5, 10):
            self.assertEqual(self.finder.lookup(d, 3470), (False, None, None))

    def test_dungeon_difficulties(self):
        ids = {r.get("Name"): r for r in self.finder.rows.values()}
        spire = [e for e, m in self.finder.encounter_map.items() if m == 2805]
        self.assertTrue(spire)
        ok, normal, _ = self.finder.lookup(1, spire[0])
        self.assertEqual((ok, ids["Windrunner Spire"].get("MapID")), (True, 2805))
        self.assertEqual(self.finder.rows[normal].get("DifficultyID"), 1)
        ok, heroic, why = self.finder.lookup(2, spire[0])   # two heroic rows: a season's and the base one
        self.assertEqual((ok, heroic), (True, None))
        self.assertIn("difficulty 2", why)
        self.assertEqual(self.finder.lookup(10, spire[0]), (False, None, None))   # mythic, mythic plus

    def test_journal_order_of_the_map(self):
        self.assertEqual(self.finder.journal_bosses(3004), [3470, 3445, 3497, 3455, 3420, 3421, 3429, 3492])

    def test_instance_word(self):
        self.assertEqual(self.finder.instance_word(4, 3470), "heroic")
        self.assertEqual(self.finder.instance_word(3, 3470), "normal")
        self.assertEqual(self.finder.instance_word(5, 3470), "mythic")
        self.assertIsNone(self.finder.instance_word(1, 3470))


def fights_of(*rows):
    """The cached `fights` answer of a report: (fight id, encounter, difficulty, kill) rows."""
    return {"reportData": {"report": {"fights": [
        {"id": i, "encounterID": e, "difficulty": d, "kill": k, "startTime": i * 1000, "endTime": i * 1000 + 500}
        for i, e, d, k in rows]}}}


@needs_db2
class GroupLines(unittest.TestCase):
    """The entry and `cleared` lines of a group block, from a cached report's fights."""

    def lines(self, difficulty, encounter, fight, fights):
        specs, _ = data()
        with tempfile.TemporaryDirectory() as d:
            put_cache(d, sl.q_fights("Rep"), fights_of(*fights))
            return sl.group_lines(sl.Wcl(d, offline=True), specs, "Rep", fight, difficulty, encounter)

    def test_raid_finder_wing_second_boss_clears_the_first(self):
        # Vashnik: wing 3317 holds it (DB2 names a different final encounter); the other wing's kill is not listed
        got = self.lines(1, 3455, 11, [(1, 3470, 1, True), (2, 3445, 1, True), (3, 3455, 1, False), (4, 3445, 1, False), (11, 3455, 1, True)])
        self.assertEqual(got, ["  finder 3317", "  cleared 3445"])

    def test_wing_clear_ignores_other_wings_and_difficulties(self):
        got = self.lines(1, 3421, 9, [(1, 3497, 1, True), (2, 3470, 1, True), (3, 3445, 4, True), (9, 3421, 1, True)])
        self.assertEqual(got, ["  finder 3316", "  cleared 3470"])

    def test_first_boss_of_a_wing_has_no_cleared_line_and_no_query(self):
        specs, _ = data()
        with tempfile.TemporaryDirectory() as d:   # nothing cached: a query would fail offline
            got = sl.group_lines(sl.Wcl(d, offline=True), specs, "Rep", 3, 1, 3470)
        self.assertEqual(got, ["  finder 3316"])
        with tempfile.TemporaryDirectory() as d:
            got = sl.group_lines(sl.Wcl(d, offline=True), specs, "Rep", 3, 4, 3470)
        self.assertEqual(got, ["  instance 3004 heroic"])

    def test_heroic_raid_clears_the_reports_earlier_kills_in_kill_order(self):
        got = self.lines(4, 3455, 14, [(1, 3470, 4, True), (2, 3497, 4, False), (3, 3497, 4, True), (4, 3445, 4, True), (5, 3455, 4, False),
                                       (6, 3470, 3, True), (14, 3455, 4, True)])
        self.assertEqual(got, ["  instance 3004 heroic", "  cleared 3470,3497,3445"])

    def test_an_earlier_run_in_the_report_is_not_cleared(self):
        got = self.lines(4, 3455, 20, [(1, 3470, 4, True), (2, 3445, 4, True), (3, 3455, 4, True),
                                       (10, 3470, 4, True), (11, 3445, 4, True), (20, 3455, 4, True)])
        self.assertEqual(got, ["  instance 3004 heroic", "  cleared 3470,3445"])

    def test_a_report_that_starts_at_the_fight_falls_back_to_journal_order(self):
        got = self.lines(4, 3455, 1, [(1, 3455, 4, True)])
        self.assertEqual(got[0], "  instance 3004 heroic")
        self.assertRegex(got[1], r"^  cleared 3470,3445,3497  # .*journal order")
        got = self.lines(1, 3455, 1, [(1, 3455, 1, True)])   # raid finder: the wing's bosses before it
        self.assertEqual(got[:2], ["  finder 3317", "  cleared 3445  # the report holds no earlier kill of wing 3317: journal order"])

    def test_mythic_dungeon_has_an_instance_line(self):
        specs, _ = data()
        fin = sl.Finder(specs.dbc)
        boss = fin.journal_bosses(2805)
        self.assertGreater(len(boss), 1)
        got = self.lines(10, boss[1], 6, [(5, boss[0], 10, True), (6, boss[1], 10, True)])
        self.assertEqual(got, ["  instance 2805 mythic", "  cleared %d" % boss[0]])


    def test_render_report_of_a_raid_normal_fight_has_no_finder_line(self):
        specs, talents = data()
        with tempfile.TemporaryDirectory() as d:
            fx = fixture_cache(d)
            fights = json.loads(json.dumps(fx["fights"]))
            fights["reportData"]["report"]["fights"][0]["difficulty"] = 3
            put_cache(d, sl.q_fight(fx["code"], fx["fight"]), fights)
            text = sl.render_report(sl.Wcl(d, offline=True), specs, talents, fx["code"], fx["fight"])
        self.assertEqual(text.split("\nraid ")[1].splitlines()[1:], ["  instance 3004 normal"])

    def test_compose_keeps_each_raid_with_its_finder(self):
        a = "bot Aaa Human Male Mage Frost 90\nbot Bbb Human Male Mage Frost 90\nraid Aaa,Bbb\n  finder 3316\n"
        b = "bot Aaa Human Male Mage Frost 90\nbot Ccc Human Male Mage Frost 90\nraid Aaa,Ccc\n  finder 3319\n"
        text, renamed = sl.compose([a, b])
        self.assertEqual(len(renamed), 1)
        self.assertEqual(re.findall(r"^  finder \d+$", text, re.M), ["  finder 3316", "  finder 3319"])


@needs_db2
class CheckFinder(unittest.TestCase):
    """`check`: a raid or party block with goal raiding or dungeoning members needs a finder line; the id is validated."""

    def findings(self, text):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "x.stage"
            f.write_text(text)
            p = subprocess.run([str(TOOL), "check", str(f)], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        return [l for l in p.stdout.splitlines() if ": finder: " in l]

    BOTS = ("bot Aaaa Human Male Warrior Protection 90\n  goal %(goal)s\nbot Bbbb Human Male Priest Holy 90\n  goal %(goal)s\n")

    def text(self, group, goal="raiding"):
        return self.BOTS % {"goal": goal} + group

    def test_no_finder_line_warns_and_intended_acknowledges(self):
        out = self.findings(self.text("raid Aaaa,Bbbb\n"))
        self.assertEqual(len(out), 1, out)
        self.assertIn("queues through its leader instead of entering at once", out[0])
        self.assertNotIn("acknowledged", out[0])
        out = self.findings(self.text("raid Aaaa,Bbbb   # intended: queued on purpose\n"))
        self.assertEqual(len(out), 1)
        self.assertIn("acknowledged: queued on purpose", out[0])
        self.assertEqual(len(self.findings(self.text("party Aaaa,Bbbb\n", "dungeoning"))), 1)

    def test_a_finder_line_or_other_goals_do_not_warn(self):
        self.assertEqual(self.findings(self.text("raid Aaaa,Bbbb\n  finder\n")), [])
        self.assertEqual(self.findings(self.text("raid Aaaa,Bbbb\n  finder 3316\n")), [])
        self.assertEqual(self.findings(self.text("raid Aaaa,Bbbb\n  instance 3004 heroic\n  cleared 3470,3445\n")), [])
        self.assertEqual(self.findings(self.text("raid Aaaa,Bbbb\n  finder 3317\n  cleared 3445\n")), [])
        self.assertEqual(self.findings(self.text("party Aaaa,Bbbb\n", "questing")), [])

    def test_instance_and_cleared_refusals(self):
        def refused(group):
            return " ".join(self.findings(self.text(group, "questing")))

        self.assertIn("mutually exclusive", refused("raid Aaaa,Bbbb\n  finder 3316\n  instance 3004 heroic\n"))
        self.assertIn("is not a difficulty of raid map 3004", refused("raid Aaaa,Bbbb\n  instance 3004 17\n"))
        self.assertIn("usage: instance", refused("raid Aaaa,Bbbb\n  instance 99999 heroic\n"))
        self.assertIn("is not a DungeonEncounter id", refused("raid Aaaa,Bbbb\n  instance 3004 heroic\n  cleared 1,x\n"))
        other = sl.Finder().journal_bosses(2805)[0]   # an encounter of another map
        self.assertIn("is not on map 3004", refused("raid Aaaa,Bbbb\n  instance 3004 heroic\n  cleared %d\n" % other))
        self.assertIn("is not on map 3004", refused("raid Aaaa,Bbbb\n  finder 3316\n  cleared %d\n" % other))
        self.assertIn("listed twice", refused("raid Aaaa,Bbbb\n  instance 3004 heroic\n  cleared 3470,3470\n"))
        self.assertIn("needs `finder` or `instance`", refused("raid Aaaa,Bbbb\n  cleared 3470\n"))
        self.assertIn("takes 5 members", refused("raid Aaaa,Bbbb,Cccc,Dddd,Eeee,Ffff\n  instance 2805 mythic\n"))

    TANKS = "".join("bot T%s Human Male Warrior Protection 90\n  goal raiding\n%s" % (c, extra)
                    for c, extra in (("aaa", ""), ("bbb", ""), ("ccc", "%(role)s")))

    def test_finder_role_counts_in_the_role_fit(self):
        group = "raid Taaa,Tbbb,Tccc\n  finder 3316\n"
        out = self.findings(self.TANKS % {"role": ""} + group)
        self.assertEqual(len(out), 1)
        self.assertIn("takes 2 tank player(s), the block has 3", out[0])
        self.assertEqual(self.findings(self.TANKS % {"role": "  finder_role dps\n"} + group), [])

    def test_finder_role_counts_in_the_raid_role_check(self):
        # a raid of 7 needs 1 tank and 2 healers
        rows = [("Taaa", "Warrior Protection"), ("Hhhh", "Druid Restoration")] + [("Waa%s" % c, "Warrior Arms") for c in "bcde"] + [
            ("Fera", "Druid Feral")]
        bots = "".join("bot %s Human Male %s 90\n%s" % (n, c, "%(role)s" if n == "Fera" else "") for n, c in rows)
        group = "raid %s\n  finder 3316\n" % ",".join(n for n, _ in rows)
        self.assertEqual(len(self.findings_of(bots % {"role": ""} + group, ": role: ")), 1)
        self.assertEqual(self.findings_of(bots % {"role": "  finder_role healer\n"} + group, ": role: "), [])

    def findings_of(self, text, marker):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "x.stage"
            f.write_text(text)
            p = subprocess.run([str(TOOL), "check", str(f)], capture_output=True, text=True)
        return [l for l in p.stdout.splitlines() if marker in l and "needs" in l]

    def test_finder_role_is_validated(self):
        group = "raid Taaa,Tbbb,Tccc\n  finder 3316\n"
        out = self.findings(self.TANKS % {"role": "  finder_role boss\n"} + group)
        self.assertTrue([l for l in out if "finder_role takes tank, healer or dps, not 'boss'" in l], out)
        out = self.findings(self.TANKS % {"role": "  finder_role healer\n"} + group)   # a warrior has no healer spec
        self.assertTrue([l for l in out if "Warrior cannot queue as healer" in l], out)

    def test_the_id_is_validated_like_the_server(self):
        out = self.findings(self.text("raid Aaaa,Bbbb\n  finder 99999\n"))
        self.assertEqual(len(out), 1)
        self.assertIn("not an LFGDungeons id", out[0])
        out = self.findings(self.text("party Aaaa,Bbbb\n  finder 2739\n", "dungeoning"))   # a dungeon: a party takes it
        self.assertEqual(out, [])
        out = self.findings(self.text("raid Aaaa,Bbbb\n  finder 2739\n"))   # a dungeon: a raid does not
        self.assertIn("not a raid finder wing", out[0])
        out = self.findings(self.text("party Aaaa,Bbbb\n  finder 3316\n", "dungeoning"))
        self.assertEqual(out, [])   # a party may enter a raid finder wing
        out = self.findings(self.text("party Aaaa,Bbbb\n  finder 2746\n", "dungeoning"))   # random dungeon
        self.assertIn("not a dungeon or raid finder wing", out[0])
        out = self.findings(self.text("raid Aaaa,Bbbb\n  finder abc\n"))
        self.assertIn("takes a dungeon id", out[0])

    def test_member_count_and_roles_must_fit(self):
        names = ",".join("P%d" % i for i in range(6))
        bots = "".join("bot P%d Human Male Mage Frost 90\n  goal dungeoning\n" % i for i in range(6))
        out = self.findings(bots + "raid %s\n  finder 2739\n" % names)
        self.assertEqual(len(out), 1)
        out = self.findings(bots + "party %s\n  finder 2739\n" % names)   # 6 mages in a 5-player dungeon
        self.assertIn("takes 5 players, the block has 6", out[0])
        out = self.findings(bots[:len(bots)] + "party P0,P1,P2,P3,P4\n  finder 2739\n")   # 5 damage, 3 allowed
        self.assertIn("takes 3 damage player(s), the block has 5", out[0])


def ev(actor, ability, kind, target=None, **kw):
    return dict(type=kind, sourceID=actor, targetID=actor if target is None else target, abilityGameID=ability, **kw)


class RuneBuild(unittest.TestCase):
    """rune_build: a player's `runes` ids from the rune events it is the source of."""

    def test_fire_lingering_stat_overload(self):
        events = ([ev(1, 1286970, "damage", 9, unmitigatedAmount=6044)] * 3 + [ev(1, 1287663, "damage", 9)] * 5
                  + [ev(1, 1287774, "applybuff"), ev(1, 1287774, "refreshbuff"), ev(1, 1287908, "heal")])
        ids, notes = sl.rune_build(events, 1)
        self.assertEqual(ids, [1279599, 1279603, 1287555, 1279610, 1279614])
        self.assertEqual(notes, [])

    def test_no_overload_on_a_small_hit_and_orbs_by_aura(self):
        events = [ev(2, 1286716, "damage", 9, unmitigatedAmount=3020), ev(2, 1287425, "applybuff")]
        self.assertEqual(sl.rune_build(events, 2)[0], [1279596])

    def test_heal_half_sizes_overload_with_a_note(self):
        events = [ev(3, 1263002, "heal", 9, amount=1000, overheal=17000), ev(3, 1287665, "heal", 9)] * 4
        ids, notes = sl.rune_build(events, 3)
        self.assertEqual(ids, [1279599, 1287555, 1279614])
        self.assertEqual(len(notes), 1)
        self.assertIn("heal half", notes[0])

    def test_a_tripled_plain_hit_is_not_overload_and_critical_mass_brings_empowerment(self):
        plain = [ev(7, 1286970, "damage", 9, unmitigatedAmount=9060)] * 3
        self.assertEqual(sl.rune_build(plain, 7)[0], [1279599])
        overloaded = [ev(7, 1286970, "damage", 9, unmitigatedAmount=18100)] * 3 + [ev(7, 1325140, "damage", 9)]
        self.assertEqual(sl.rune_build(overloaded, 7)[0], [1279599, 1279614, 1324888, 1324904])
        before = [ev(7, 1286970, "damage", 9, unmitigatedAmount=6040)] * 3 + [ev(7, 1325140, "damage", 9)]
        self.assertEqual(sl.rune_build(before, 7)[0], [1279599, 1279614, 1324888, 1324904])

    def test_received_auras_and_others_events_do_not_count(self):
        events = [ev(5, 1289063, "applybuff", 4), ev(5, 1287665, "heal", 4)] * 5
        # player 4 only received Lingering heals and Echoes from player 5
        self.assertEqual(sl.rune_build(events, 4), ([], []))
        self.assertEqual(sl.rune_build(events, 5)[0], [1287555, 1279616])

    def test_ambiguity_is_noted(self):
        events = [ev(6, 1286970, "damage", 9, unmitigatedAmount=6000)] * 2 + [ev(6, 1287771, "applybuff"), ev(6, 1287772, "applybuff")]
        ids, notes = sl.rune_build(events, 6)
        self.assertEqual(ids, [1279599, 1279612, 1279614])
        self.assertTrue(any("several stat rune buffs" in n for n in notes))


@needs_db2
class FromReportRunes(unittest.TestCase):
    def render(self, events):
        specs, talents = data()
        with tempfile.TemporaryDirectory() as d:
            fx = fixture_cache(d)
            first = sl.players_of(fx["player_details"])[0]["id"]
            put_cache(d, sl.q_rune_events(fx["code"], fx["fight"], None),
                      {"reportData": {"report": {"events": {"data": [dict(e, sourceID=first, targetID=9) if e.get("sourceID") == 1 else e
                                                                     for e in events], "nextPageTimestamp": None}}}})
            return sl.render_report(sl.Wcl(d, offline=True), specs, talents, fx["code"], fx["fight"], runes=True)

    def test_every_bot_gets_a_line_after_its_bot_line(self):
        text = self.render([ev(1, 1286970, "damage", 9, unmitigatedAmount=3000)])
        lines = text.splitlines()
        bots = [i for i, l in enumerate(lines) if l.startswith("bot ")]
        self.assertEqual([lines[i + 1] for i in bots], ["  runes 1279599"] + ["  runes none"] * 5)

    def test_no_rune_event_no_line(self):
        text = self.render([])
        self.assertNotIn("\n  runes ", text)
        self.assertIn("# runes: the fight logs no Omnium Folio rune event", text)

    def test_default_has_no_runes_line(self):
        text, _ = FromReport.render(FromReport())
        self.assertNotIn("runes", text)


@needs_db2
class FromReportFlasks(unittest.TestCase):
    BLOOD_KNIGHTS = 1235110

    def render(self, auras_of):
        specs, talents = data()
        with tempfile.TemporaryDirectory() as d:
            fx = fixture_cache(d)
            players = sl.players_of(fx["player_details"])
            events = [{"type": "combatantinfo", "sourceID": p["id"], "auras": auras_of(i)} for i, p in enumerate(players)]
            put_cache(d, sl.q_combatant_info(fx["code"], fx["fight"]),
                      {"reportData": {"report": {"events": {"data": events}}}})
            return sl.render_report(sl.Wcl(d, offline=True), specs, talents, fx["code"], fx["fight"], flasks=sl.Flasks())

    def test_flask_aura_gives_its_item_and_no_aura_gives_none(self):
        text = self.render(lambda i: [{"ability": 1459, "name": "Arcane Intellect"}] +
                           ([{"ability": self.BLOOD_KNIGHTS, "name": "Flask of the Blood Knights"}] if i == 0 else []))
        gives = re.findall(r"(?m)^  \.bots give (\w+) (\d+) 1$", text)
        self.assertEqual(len(gives), 1)
        self.assertEqual(gives[0][1], "241324")
        first = re.findall(r"(?m)^bot (\w+) ", text)[0]
        self.assertEqual(gives[0][0], first)
        self.assertLess(text.index("bot %s " % first), text.index("  .bots give"))

    def test_flask_with_crafted_qualities_maps_to_the_highest_item_level(self):
        self.assertEqual(sl.Flasks().item.get(1235057), 241320)

    def test_default_has_no_flask_line(self):
        text, _ = FromReport.render(FromReport())
        self.assertNotIn(".bots give", text)


@needs_db2
class FromReportPotions(unittest.TestCase):
    RECKLESSNESS, LIGHTS_POTENTIAL = 1236994, 1236616

    def test_potions_map_the_spell_to_its_item(self):
        p = sl.Potions()
        self.assertEqual(p.item.get(self.RECKLESSNESS), 241288)
        self.assertEqual(p.item.get(self.LIGHTS_POTENTIAL), 241308)
        self.assertEqual(p.of_casts({str(self.LIGHTS_POTENTIAL): {"n": 2}, "1459": {"n": 9}}), [(241308, 2)])

    def test_reference_player_potion_gives_its_item(self):
        specs, talents = data()
        with tempfile.TemporaryDirectory() as d:
            fx = fixture_cache(d)
            players = sl.players_of(fx["player_details"])
            labels = {str(p["id"]): "P%d" % i for i, p in enumerate(players)}
            ref = [{"name": "P0", "spec": "Mage-Arcane", "cast_counts": {str(self.RECKLESSNESS): {"name": "Potion of Recklessness", "n": 1}}},
                   {"name": "P1", "spec": "Mage-Arcane", "cast_counts": {"1459": {"name": "Arcane Intellect", "n": 1}}}]
            text = sl.render_report(sl.Wcl(d, offline=True), specs, talents, fx["code"], fx["fight"], labels=labels,
                                    ref_players=ref, potions=sl.Potions())
        gives = re.findall(r"(?m)^  \.bots give (\w+) (\d+) (\d+)$", text)
        self.assertEqual(len(gives), 1)
        self.assertEqual(gives[0][1:], ("241288", "1"))
        self.assertEqual(gives[0][0], re.findall(r"(?m)^bot (\w+) ", text)[0])


@needs_db2
class FromReportPullItems(unittest.TestCase):
    """from-report with the augment rune, food and weapon oil of the pull, and as a keystone party."""

    @classmethod
    def setUpClass(cls):
        cls.items = sl.PullItems()
        cls.aura, cls.rune = max(((a, i) for a, i in cls.items.runes.items() if i not in cls.items.single), key=lambda row: row[1])
        cls.enchant, cls.oil = max(cls.items.oils.items())

    def event(self, oiled=(15, 16)):
        gear = [{"id": 1, "temporaryEnchant": self.enchant} if n in oiled else {"id": 1} for n in range(18)]
        return {"auras": [{"ability": self.aura}, {"ability": 1285644}, {"ability": 1459}], "gear": gear}

    def test_items_of_a_pull(self):
        self.assertEqual(self.items.of_pull(self.event(), 5), [(self.rune, 5), (242747, 1), (self.oil, 2)])
        self.assertEqual(self.items.of_pull(self.event(oiled=(15,)), 1)[-1], (self.oil, 1))
        self.assertEqual(self.items.of_pull({}, 5), [])

    def test_a_food_aura_is_given_the_dish_of_its_stats(self):
        """Neither Well Fed aura persists through death and both raise the primary stat: Royal Roast, the lower id of the two dishes with all of the
        amount; the hearty aura gets the hearty one."""
        self.assertEqual({a: self.items.food[a] for a in (1294727, 1232585, 1285644)},
                         {1294727: (242275, {"primary"}), 1232585: (242275, {"primary"}), 1285644: (242747, {"primary"})})
        self.assertEqual(self.items.food[1232493], (242277, {"haste"}))
        items = sl.consumables()[0]
        self.assertEqual({items[i][0] for i, _ in self.items.food.values()}, {sl.ITEM_SUBCLASS_FOOD})
        self.assertFalse({242274, 255845, 255846} & {i for i, _ in self.items.food.values()})       # the highest secondary; two feasts
        self.assertEqual(self.items.of_pull({"auras": [{"ability": 1294727}]}, 5), [(242275, 1)])
        self.assertEqual(self.items.of_pull({"auras": [{"ability": 1459}]}, 5), [])

    def test_a_lasting_rune_is_given_once(self):
        aura = next(a for a, i in self.items.runes.items() if i == 243191)
        self.assertEqual(self.items.of_pull({"auras": [{"ability": aura}]}, 5), [(243191, 1)])

    def test_the_whetstone_of_a_logged_brewmaster(self):
        self.assertEqual(self.items.oils.get(7905), 237371)

    def test_runes_without_an_event_are_added_to_their_empty_tier_only(self):
        tiers = {word: sorted(runes.values()) for word, runes in sl.RUNE_TIERS}
        shown = [ids[0] for word, ids in tiers.items() if word not in ("tier 2", "capstone")]
        ids, notes = sl.with_eventless_runes((shown, []))
        self.assertLessEqual({1279605, 1279615}, set(ids))
        self.assertEqual(len(notes), 2)
        other = next(i for i in tiers["tier 2"] if i != 1279605)
        self.assertNotIn(1279605, sl.with_eventless_runes((shown + [other], []))[0])
        self.assertEqual(sl.with_eventless_runes(([], [])), ([], []))

    def test_an_encounter_that_is_no_keystone_run_is_refused(self):
        self.assertEqual(sl.keystone_of(sl.DB2_DIR, 12825)[0], 2825)
        with self.assertRaises(sl.StageError):
            sl.keystone_of(sl.DB2_DIR, 3207)

    def render(self, **kw):
        specs, talents = data()
        with tempfile.TemporaryDirectory() as d, unittest.mock.patch.object(sl, "keystone_of", lambda dbc, encounter: (2825, 559)):
            fx = fixture_cache(d)
            players = sl.players_of(fx["player_details"])
            put_cache(d, sl.q_combatant_info(fx["code"], fx["fight"]), {"reportData": {"report": {"events": {
                "data": [{"type": "combatantinfo", "sourceID": players[0]["id"], "auras": [{"ability": self.aura}]}]}}}})
            return sl.render_report(sl.Wcl(d, offline=True), specs, talents, fx["code"], fx["fight"], **kw)

    def test_a_keystone_party_holds_its_key_and_its_route(self):
        text = self.render(pull_items=self.items, keystone=24, route="log-1", rune_uses=3)
        self.assertEqual(re.findall(r"(?m)^  keystone (.*)$", text), ["559 24"])
        self.assertIn("\n  instance 2825 mythic\n  keystone_route log-1\n", text)
        self.assertEqual([m[1:] for m in re.findall(r"(?m)^  \.bots give (\w+) (\d+) (\d+)$", text)], [(str(self.rune), "3")])

    def test_without_a_keystone_no_key_line_is_written(self):
        self.assertNotRegex(self.render(), r"(?m)^  (keystone|keystone_route|skill|instance \d+ mythic)")


@needs_db2
class ReferenceLabels(unittest.TestCase):
    """from-report --reference/--labels: the header names the reference .json, each bot's line has the label of its player."""

    def test_header_and_labels(self):
        specs, talents = data()
        with tempfile.TemporaryDirectory() as d:
            fx = fixture_cache(d)
            pd = fx["player_details"]["reportData"]["report"]["playerDetails"]["data"]["playerDetails"]
            players = sl.players_of(fx["player_details"])
            labels = {str(p["id"]): "Spec-%d" % i for i, p in enumerate(players, 1)}
            text = sl.render_report(sl.Wcl(d, offline=True), specs, talents, fx["code"], fx["fight"],
                                    reference="3470-raid-finder-x.json", labels=labels)
            plain = sl.render_report(sl.Wcl(d, offline=True), specs, talents, fx["code"], fx["fight"])
        lines = text.splitlines()
        self.assertEqual(lines[1], "# reference: 3470-raid-finder-x.json")
        bots = [i for i, l in enumerate(lines) if l.startswith("bot ")]
        self.assertEqual(len(bots), 6)
        for i in bots:
            self.assertRegex(lines[i - 1], r"^# reference-player: Spec-\d+$")
        # no option, no extra line: the file is the golden one
        self.assertNotIn("# reference", plain)
        self.assertEqual([l for l in lines if not l.startswith("# reference")], plain.splitlines())


@needs_db2
class FinderRole(unittest.TestCase):
    """from-report with the reference's players: the player that queued off its spec's role gets a `finder_role` line."""

    def render(self, seats):
        specs, talents = data()
        with tempfile.TemporaryDirectory() as d:
            fx = fixture_cache(d)
            players = sl.players_of(fx["player_details"])
            labels = {str(p["id"]): "P-%d" % i for i, p in enumerate(players, 1)}
            ref = [{"name": "P-%d" % i, "spec": "Warrior-Protection" if i <= 2 else "Mage-Arcane",
                    "cast_counts": {"1": {"name": "Melee", "n": 10 * i}, **({"355": {"name": "Taunt", "n": 1}} if i == 1 else {})}}
                   for i in range(1, 7)]
            real = sl.Finder.seats_of
            sl.Finder.seats_of = lambda self, difficulty, encounter: seats
            try:
                return sl.render_report(sl.Wcl(d, offline=True), specs, talents, fx["code"], fx["fight"], labels=labels,
                                        ref_players=ref).splitlines()
            finally:
                sl.Finder.seats_of = real

    def test_the_tank_without_a_taunt_queues_as_the_seat_left(self):
        lines = self.render((1, 0, 5))
        at = [i for i, l in enumerate(lines) if l == "  finder_role dps"]
        self.assertEqual(len(at), 1)
        self.assertTrue(lines[at[0] - 1].startswith("bot "))
        self.assertEqual(lines[at[0] - 2], "# finder_role dps: tank spec past the wing's tank seats: no taunt cast, 20 casts, 0.00M damage taken")
        self.assertEqual(lines[at[0] - 3], "# reference-player: P-2")

    def test_no_fit_writes_a_comment_only(self):
        lines = self.render((1, 0, 4))
        self.assertFalse([l for l in lines if l.startswith("  finder_role")])
        self.assertTrue([l for l in lines if l.startswith("# finder_role: ") and "no assignment fits" in l])

    def test_a_fitting_reference_has_no_finder_role(self):
        lines = self.render((2, 0, 4))
        self.assertFalse([l for l in lines if "finder_role" in l])


@needs_db2
class LoggedRaces(unittest.TestCase):
    """from-report with a stored mplus-ref run of the fight: each bot has its player's race."""

    def players(self, specs):
        fx = fixture_fight()
        out = []
        for i, p in enumerate(sl.players_of(fx["player_details"])):
            out.append((i, p, sl.player_spec(p, specs)))
        return fx, out

    def entry(self, specs, spec_id, race):
        return {"class": specs.class_name[specs.spec[spec_id]["class_id"]], "spec": specs.spec[spec_id]["name"], "race": race}

    def render(self, base, roster, log=None, **kw):
        specs, talents = data()
        with tempfile.TemporaryDirectory() as d:
            fx = fixture_cache(d)
            run = Path(base) / "dungeon" / "77.json"
            run.parent.mkdir(exist_ok=True)
            log = log or {"status": "matched", "report": fx["code"], "fight": fx["fight"]}
            run.write_text(json.dumps({"run_id": 77, "wcl": log, "roster": roster}))
            return sl.render_report(sl.Wcl(d, offline=True), specs, talents, fx["code"], fx["fight"], mplus_dir=base, **kw)

    def usable(self, specs, spec_id, side, not_=()):
        class_id = specs.spec[spec_id]["class_id"]
        races = [specs.race_name[r] for r in sl.CLASS_RACES[side][class_id] if (r, class_id) in specs.race_class_pairs]
        return next((r for r in races if r not in not_), races[0])   # an Evoker is only Dracthyr

    def test_each_bot_has_the_logged_race(self):
        specs, _ = data()
        _, players = self.players(specs)
        roster = [self.entry(specs, s, self.usable(specs, s, "horde")) for _, _, s in players]
        other = {"status": "matched", "report": "Elsewhere", "fight": 1,
                 "other_logs": [{"report": fixture_fight()["code"], "fight": fixture_fight()["fight"]}]}
        with tempfile.TemporaryDirectory() as base:
            for log in (None, other):
                text = self.render(base, roster, log)
                got = sorted(l.split()[2] for l in text.splitlines() if l.startswith("bot "))
                self.assertEqual(got, sorted(sl.word(r["race"]) for r in roster))
                self.assertIn("# races logged (mplus-ref run 77): ", text)
                self.assertNotIn("# races picked", text)
            text = self.render(base, roster, {"status": "matched", "report": "Elsewhere", "fight": 1})
        self.assertNotIn("# races logged", text)
        self.assertIn("# races picked (not the player's): ", text)

    def test_a_logged_race_of_the_other_faction_is_staged_and_said(self):
        specs, _ = data()
        _, players = self.players(specs)
        roster = [self.entry(specs, s, self.usable(specs, s, "horde" if n else "alliance", ("Dracthyr",)))
                  for n, (_, _, s) in enumerate(players)]
        with tempfile.TemporaryDirectory() as base:
            text = self.render(base, roster)
        self.assertEqual(text.count("the server needs AllowTwoSide.Interaction.Group = 1"), 1)
        self.assertNotIn("# races picked", text)
        self.assertEqual(sorted(l.split()[2] for l in text.splitlines() if l.startswith("bot ")), sorted(sl.word(r["race"]) for r in roster))

    def test_a_race_the_class_cannot_have_is_refused(self):
        specs, _ = data()
        _, players = self.players(specs)
        roster = [self.entry(specs, s, "TBD NPC Race 1") for _, _, s in players]
        with tempfile.TemporaryDirectory() as base:
            with self.assertRaisesRegex(sl.StageError, "no such race"):
                self.render(base, roster)

    def test_two_of_a_spec(self):
        specs, _ = data()
        spec = next(i for i, s in specs.spec.items() if s["name"] == "Arms")
        players = [(0, spec), (1, spec)]

        def join(a, b, casts=(None, None), spirit=(None, None)):
            roster = [self.entry(specs, spec, a), self.entry(specs, spec, b)]
            return sl.join_races(specs, roster, players, lambda i: (casts[i], spirit[i]))

        def never(i):
            raise AssertionError("evidence asked for twins of one race")
        self.assertEqual(sl.join_races(specs, [self.entry(specs, spec, "Orc")] * 2, players, never), {0: "Orc", 1: "Orc"})
        self.assertEqual(join("Dwarf", "Gnome"), {})
        self.assertEqual(join("Dwarf", "Gnome", casts=(None, "Dwarf")), {1: "Dwarf", 0: "Gnome"})
        self.assertEqual(join("Human", "Gnome", spirit=(False, None)), {0: "Gnome", 1: "Human"})
        self.assertEqual(join("Orc", "Gnome", spirit=(False, False)), {})
        self.assertEqual(sl.join_races(specs, [self.entry(specs, spec, "Orc")], players, never), {})

    def test_racial_spells(self):
        specs, _ = data()
        self.assertEqual((specs.racial_spells[20594], specs.racial_spells[58984]), ("Dwarf", "NightElf"))

    def test_the_fit_follows_a_logged_race(self):
        gs = sl.GearStats()
        if not gs.have_tables:
            self.skipTest("game tables not found")
        fx = json.loads((FIXTURES / "crafted-player.json").read_text())
        ci = fx.get("combatantInfo", fx)
        plain, human = gs.crafted_pairs(ci, 1), gs.crafted_pairs(ci, 1, human=True)
        for k, v in plain["sheet"].items():
            self.assertEqual(plain["residual"][k] - human["residual"][k], sl.round_half_up(v - v / sl.HUMAN_SPIRIT))


class Faction(unittest.TestCase):
    def test_dual_faction_race_names_the_file_faction(self):
        specs, talents = data()
        self.assertTrue(sl.both_factions(specs, "Dracthyr"))
        self.assertFalse(sl.both_factions(specs, "Orc"))
        with tempfile.TemporaryDirectory() as d:
            fx = fixture_cache(d)
            pd = fx["player_details"]["reportData"]["report"]["playerDetails"]["data"]["playerDetails"]
            for p in pd["dps"][:1]:
                p["combatantInfo"]["specIDs"] = [1467]            # Devastation: an Evoker, Dracthyr in both factions
            put_cache(d, sl.q_player_details(fx["code"], fx["fight"]), fx["player_details"])
            text = sl.render_report(sl.Wcl(d, offline=True), specs, talents, fx["code"], fx["fight"])
        faction = sl.faction_for(fx["code"], fx["fight"]).capitalize()
        self.assertRegex(text, r"(?m)^bot \w+ Dracthyr %s (Male|Female) Evoker Devastation 90$" % faction)
        self.assertNotRegex(text, r"(?m)^bot \w+ (Orc|Human|Troll) (Alliance|Horde) ")


class Suffix(unittest.TestCase):
    TEXT = ("# c\nbot Aaa,Bbb Human Male Warrior Arms 90  # x\n  talents T\nbot Longnamelong Orc Male Mage Fire 90\n"
            "party Aaa, Longnamelong\nraid Aaa,Bbb,Longnamelong\n")

    def test_names_get_the_suffix_and_stay_twelve_long(self):
        got = sl.with_suffix(self.TEXT, "kb")
        self.assertIn("bot Aaakb,Bbbkb Human Male Warrior Arms 90  # x\n", got)
        self.assertIn("bot Longnamelokb Orc", got)
        self.assertIn("party Aaakb,Longnamelokb\n", got)
        self.assertIn("raid Aaakb,Bbbkb,Longnamelokb\n", got)
        self.assertIn("  talents T\n", got)

    def test_no_three_equal_letters_in_a_row(self):
        got = sl.with_suffix("bot Lishia Orc Male Shaman Restoration 90\nbot Naa Orc Male Mage Fire 90\n", "aa")
        self.assertIn("bot Lishiaa Orc", got)
        self.assertIn("bot Naa Orc", got)

    def test_bots_escape_line_follows_its_bot(self):
        got = sl.with_suffix("bot Longnamelong Orc Male Mage Fire 90\n  .bots give Longnamelong 241324 1\n"
                             "  .bots give Stranger 241324 1\n", "kb")
        self.assertIn("  .bots give Longnamelokb 241324 1\n", got)
        self.assertIn("  .bots give Stranger 241324 1\n", got)

    def test_camera_line_follows_its_bot(self):
        got = sl.with_suffix("bot Longnamelong Orc Male Mage Fire 90\nbot Bbb Orc Male Priest Holy 90\n"
                             "party Longnamelong,Bbb\n  finder 12\n  camera Longnamelong self  # the camera\n", "kb")
        self.assertIn("  camera Longnamelokb self  # the camera\n", got)

    def test_cooldown_line_follows_its_bot(self):
        got = sl.with_suffix("bot Longnamelong Orc Male Mage Fire 90\nbot Bbb Orc Male Priest Holy 90\nparty Longnamelong,Bbb\n"
                             "  pulls_done 11\n  cooldown Longnamelong 1236616 25  # Bloodlust of Bbb\n  cooldown Bbb 64843 57\n", "kb")
        self.assertIn("  cooldown Longnamelokb 1236616 25  # Bloodlust of Bbb\n  cooldown Bbbkb 64843 57\n", got)

    def test_errors(self):
        with self.assertRaises(sl.StageError):
            sl.with_suffix(self.TEXT, "k1")
        with self.assertRaises(sl.StageError):
            sl.with_suffix("bot Longnamelong1x\nbot Longnamelong2x\n".replace("1", "a").replace("2", "b"), "kb")


class Compose(unittest.TestCase):
    A = "# a\nbot Aaa,Bbb Human Male Warrior Arms 90\n  talents T\nbot Ccc Orc Male Mage Fire 90\nraid Aaa,Bbb,Ccc\n"
    B = "# b\nbot Zzz Human Male Warrior Arms 90\nbot Bbb Orc Male Mage Fire 90\nraid Zzz,Bbb\n"

    def test_distinct_rosters_join_as_two_raids(self):
        text, renamed = sl.compose([self.A, self.B.replace("Bbb", "Yyy")])
        self.assertEqual(renamed, [])
        self.assertIn("raid Aaa,Bbb,Ccc\n", text)
        self.assertIn("raid Zzz,Yyy\n", text)
        self.assertEqual(len(sl.bot_names(text)), 5)

    def test_a_shared_bot_name_is_respelled_in_the_later_file_only(self):
        text, renamed = sl.compose([self.A, self.B])
        (old, new), = renamed
        self.assertEqual(old, "Bbb")
        self.assertNotEqual(new.lower(), "bbb")
        self.assertIn("raid Aaa,Bbb,Ccc\n", text)                 # the first file keeps its name
        self.assertIn("raid Zzz,%s\n" % new, text)
        names = [n.lower() for n in sl.bot_names(text)]
        self.assertEqual(len(names), len(set(names)))

    def test_a_respelled_bot_keeps_its_bots_lines_and_case_variants(self):
        a = "bot Aaa Human Male Mage Frost 90\nbot Bbb Human Male Mage Frost 90\nraid Aaa,Bbb\n"
        b = ("bot Zzz Human Male Mage Frost 90\n  .bots give Zzz 1 1\nbot Bbb Orc Male Mage Fire 90\n  .bots give bbb 241324 1  # flask\n"
             "  .bots give Stranger 5 1\nraid Zzz,BBB\n")
        text, renamed = sl.compose([a, b])
        (old, new), = renamed
        self.assertEqual(old, "Bbb")
        self.assertIn("  .bots give %s 241324 1  # flask\n" % new, text)
        self.assertIn("  .bots give Zzz 1 1\n", text)
        self.assertIn("  .bots give Stranger 5 1\n", text)
        self.assertIn("raid Zzz,%s\n" % new, text)
        self.assertNotRegex(text, r"(?i)\.bots give bbb ")

    def test_respelled_names_never_collide_across_three_files(self):
        one = "bot Aaa Human Male Mage Frost 90\n  .bots give Aaa 1 1\n"
        text, renamed = sl.compose([one, one, one])
        names = [n.lower() for n in sl.bot_names(text)]
        self.assertEqual(len(names), 3)
        self.assertEqual(len(set(names)), 3)
        for n in names:
            self.assertIn("  .bots give %s 1 1\n" % [x for x in sl.bot_names(text) if x.lower() == n][0], text)

    def test_a_block_two_files_define_is_refused(self):
        with self.assertRaises(sl.StageError):
            sl.compose(["defaults\n  level 90\n" + self.A, "defaults\n  level 80\n" + self.B])


@needs_db2
class CheckFailOn(unittest.TestCase):
    def run_check(self, text, *args):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "x.stage"
            f.write_text(text)
            return subprocess.run([str(TOOL), "check", *args, str(f)], capture_output=True, text=True)

    BAD = "bot Aaaa Human Male Warrior Arms 90\n  gear\n    head=,id=99999999\n"

    def test_fail_on_kind(self):
        self.assertEqual(self.run_check(self.BAD).returncode, 0)
        p = self.run_check(self.BAD, "--fail-on", "unknown-id")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertEqual(self.run_check(self.BAD, "--fail-on", "weapon").returncode, 0)
        self.assertEqual(self.run_check(self.BAD, "--fail-on", "nonsense").returncode, 2)


@needs_db2
class CheckCamera(unittest.TestCase):
    """The `camera <Name> [self|manual]` line of a party or raid block: accepted for a member of its own block, refused
    (a `parse` finding, so `--fail-on parse` exits 1) for a name outside it, a second camera or an unknown mode."""

    BOTS = ("bot Aaaa Human Male Warrior Protection 90\nbot Bbbb Human Male Priest Holy 90\n"
            "bot Cccc Human Male Mage Frost 90\nbot Dddd Human Male Rogue Outlaw 90\n")

    def run_check(self, group):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "x.stage"
            f.write_text(self.BOTS + group)
            p = subprocess.run([str(TOOL), "check", "--fail-on", "parse", str(f)], capture_output=True, text=True)
        return p.returncode, [l for l in p.stdout.splitlines() if ": parse: " in l]

    def test_a_camera_in_a_party_and_in_a_raid_block_is_accepted(self):
        self.assertEqual(self.run_check("party Aaaa,Bbbb,Cccc\n  finder 12\n  camera Aaaa\n"), (0, []))
        self.assertEqual(self.run_check("raid Aaaa,Bbbb,Cccc,Dddd\n  finder 3316\n  camera bbbb self\n"), (0, []))
        self.assertEqual(self.run_check("party Aaaa,Bbbb\n  camera Bbbb manual\nparty Cccc,Dddd\n"), (0, []))

    def test_a_camera_outside_its_block_is_refused(self):
        code, out = self.run_check("party Aaaa,Bbbb\n  camera Cccc\nparty Cccc,Dddd\n")
        self.assertEqual(code, 1, out)
        self.assertEqual(len(out), 1, out)
        self.assertIn("camera Cccc is not a member of this party", out[0])

    def test_a_second_camera_and_a_bad_mode_are_refused(self):
        code, out = self.run_check("party Aaaa,Bbbb\n  camera Aaaa\nraid Cccc,Dddd\n  camera Dddd\n")
        self.assertEqual(code, 1, out)
        self.assertIn("a stage file has one camera: Aaaa is already the camera", out[0])
        code, out = self.run_check("party Aaaa,Bbbb\n  camera Aaaa sideways\n")
        self.assertEqual(code, 1, out)
        self.assertIn("usage: camera <Name> [self|manual]", out[0])


@needs_db2
class Library(unittest.TestCase):
    """The committed stage-library/ files: each one a single template whose talents decode and whose gear is
    complete, with a header that names no player."""

    def test_files(self):
        specs, talents = data()
        by_stem = {"%s-%s" % (specs.class_word(s).lower(), specs.spec_word(s).lower()): s for s in specs.spec}
        files = sorted(sl.LIBRARY.glob("*/*/*.stage"))
        if not files:
            self.skipTest("no stage-library files")
        for path in files:
            m = re.fullmatch(r"([a-z]+-[a-z]+)\.(p25|p50|p90|top)\.stage", path.name)
            self.assertTrue(m, path.name)
            text = path.read_text()
            lines = text.splitlines()
            self.assertEqual([l for l in lines if re.match(r"\S", l) and not l.startswith("#")],
                             ["template " + re.sub(r"[.\-]", "_", path.name[:-len(".stage")])], path)
            spec_id = by_stem[m.group(1)]
            talent = [l.split()[1] for l in lines if l.startswith("  talents ")]
            self.assertEqual(len(talent), 1, path)
            talents.decode(talent[0], spec_id)
            self.assertIn("  spec " + specs.spec[spec_id]["name"], lines, path)
            self.assertGreaterEqual(len([l for l in lines if re.match(r"    [a-z_0-9]+=,id=\d+", l)]), sl.MIN_GEAR_SLOTS)
            self.assertTrue(all(l.startswith("#") for l in lines[:4]), path)
            self.assertRegex(lines[2], r"^# chosen: item level [\d.]+, report [\w:]+ fight \d+$", path)

    def test_template_text(self):
        specs, _ = data()
        spec_id = next(s for s in specs.spec if specs.spec[s]["name"] == "Beast Mastery")
        rec = {"ilvl": 316, "code": "Abc12345", "fight": 4, "spec": spec_id, "talents": "CAAA",
               "gear": [{"slot": 0, "id": 1}]}
        stem, text = sl.template_text("The Venomous Abyss", "Raid Finder", specs, spec_id, "p50", rec,
                                      {"n": 12, "p25": 300, "p50": 312.5, "p90": 325})
        self.assertEqual(stem, "hunter-beastmastery.p50")
        self.assertIn("template hunter_beastmastery_p50\n  spec Beast Mastery\n  talents CAAA\n  gear\n    head=,id=1", text)
        self.assertIn("# sample: n 12 characters, item level p25 300 / p50 312.5 / p90 325", text)


@needs_db2
class CraftedStats(unittest.TestCase):
    """A player with unlogged crafted items (ItemSparse crafted stat slots, no type-25 ItemBonus row): the pair is the two
    largest secondaries of the logged sheet less the gear-only stats of the other items, enchants and gems."""

    @classmethod
    def setUpClass(cls):
        cls.gs = sl.GearStats()
        if not cls.gs.have_tables:
            raise unittest.SkipTest("game tables (data-*/gt) not found")
        cls.ci = json.loads((FIXTURES / "crafted-player.json").read_text())

    def test_unlogged_items_found(self):
        res = self.gs.crafted_pairs(self.ci, 1)
        self.assertEqual(sorted(g["id"] for g in res["items"]), [237830, 237831, 237833, 237835])

    def test_pair_and_residual(self):
        res = self.gs.crafted_pairs(self.ci, 1)
        # the gap measured on a server run of the same gear: crit +203, haste +92, mastery +20, versatility +211
        self.assertEqual(res["residual"], {"crit": 203, "haste": 92, "mastery": 20, "versatility": 211})
        self.assertEqual(res["pair"], [40, 32])
        self.assertIsNone(res["ambiguous"])

    def test_marks_and_lines(self):
        lines = sl.gear_lines(self.ci["gear"], sl.crafted_marks(self.gs.crafted_pairs(self.ci, 1)))
        shoulder = [l for l in lines if l.startswith("shoulder=")][0]
        self.assertIn(",crafted_stats=40/32 # crafted-stats-unlogged", shoulder)
        self.assertEqual(len([l for l in lines if "crafted-stats-unlogged" in l]), 4)
        self.assertFalse([l for l in lines if l.startswith("head=") and "#" in l])

    def test_ambiguous_residual_is_commented(self):
        ci = json.loads(json.dumps(self.ci))
        ci["stats"]["Haste"]["max"] -= 92 - 190  # haste residual 190 against crit 203, versatility 211
        res = self.gs.crafted_pairs(ci, 1)
        self.assertEqual(res["pair"], [40, 32])
        self.assertIn("ambiguous: crit 203 and haste 190", res["ambiguous"])
        line = sl.gear_lines(ci["gear"], sl.crafted_marks(res))[2]
        self.assertIn("ambiguous", line)

    def test_no_sheet_marks_without_a_pair(self):
        ci = dict(self.ci, stats={})
        res = self.gs.crafted_pairs(ci, 1)
        self.assertIsNone(res["pair"])
        lines = sl.gear_lines(ci["gear"], sl.crafted_marks(res))
        self.assertEqual(len([l for l in lines if "crafted-stats-unlogged # " in l or l.endswith("# crafted-stats-unlogged")]), 4)
        self.assertFalse([l for l in lines if "crafted_stats=" in l])

    def test_logged_item_is_not_unlogged(self):
        # a crafted item with a type-25 row among its bonus ids is staged from the bonus ids
        rows = [(b, r) for b, rs in self.gs.bonus.items() for r in rs if r[0] == sl.BONUS_CRAFTED_STAT]
        self.assertTrue(rows)
        self.assertFalse(self.gs.is_unlogged(237835, [rows[0][0]]))
        self.assertTrue(self.gs.is_unlogged(237835, []))
        self.assertFalse(self.gs.is_unlogged(271456, []))


@needs_db2
class ConvertedStats(unittest.TestCase):
    """The stat pairs of set pieces from a CombatantInfo sheet: a sheet built from known pairs gives them back, with a short
    buff at the pull named instead of spread over the pieces."""

    GEAR = [{"id": 271456, "itemLevel": 334, "quality": 4, "slot": 0}, {"id": 271454, "itemLevel": 334, "quality": 4, "slot": 2},
            {"id": 271459, "itemLevel": 344, "quality": 4, "slot": 4, "gems": [{"id": 240890}]},
            {"id": 281029, "itemLevel": 334, "quality": 4, "slot": 10}]

    @classmethod
    def setUpClass(cls):
        cls.gs = sl.GearStats()
        if not cls.gs.have_tables:
            raise unittest.SkipTest("game tables (data-*/gt) not found")

    def event(self, swap=(), add=None, auras=()):
        gear = [dict(g) for g in self.GEAR]
        total = dict.fromkeys(sl.SHEET_KEY, 0)
        total.update(self.gs.gear_only(gear, 1)[0])
        for i, to in swap:
            stats, _ = self.gs.item_stats(gear[i]["id"], gear[i]["itemLevel"], 4, [])
            for (k, v), n in zip(sorted(stats.items(), key=lambda kv: -kv[1]), to):
                total[k] -= v
                total[n] += v
        for k, v in (add or {}).items():
            total[k] += v
        return {"gear": gear, "auras": [{"ability": a} for a in auras], "critSpell": total["crit"], "hasteSpell": total["haste"],
                "mastery": total["mastery"], "versatilityDamageDone": total["versatility"]}

    def test_gem_rating_is_rounded(self):
        self.assertEqual(self.gs.enchant_stats(8117, 1, gem=True), {"haste": 16, "crit": 7})

    def test_unconverted_gear_writes_no_pair(self):
        fit = self.gs.converted_pairs(self.event(), 1)
        self.assertEqual((fit["pairs"], fit["buffs"], fit["error"]), ({}, [], 0))

    def test_converted_piece_is_found(self):
        fit = self.gs.converted_pairs(self.event(swap=[(2, ("versatility", "haste"))]), 1)
        self.assertEqual(fit["pairs"], {"chest": [40, 36]})

    def test_potion_and_flask_are_taken_off(self):
        event = self.event(swap=[(2, ("versatility", "haste"))], add={"versatility": 420, "haste": 165}, auras=[1235110])
        fit = self.gs.converted_pairs(event, 1)
        self.assertEqual(fit["buffs"], ["Liquid Luster (item level 295)"])
        self.assertEqual(fit["pairs"], {"chest": [40, 36]})

    def test_unknown_sum_writes_no_pair(self):
        fit = self.gs.converted_pairs(self.event(add={"crit": 1000}), 1)
        self.assertIsNone(fit["error"])
        self.assertEqual(sl.fitted_marks(fit, {"chest": (None, "x")}), {"chest": (None, "x")})


class DifficultyWords(unittest.TestCase):
    def test_every_word_and_the_numeric_alias(self):
        ids = [sl.raid_difficulty_id(w) for w in ("raid-finder", "raid-normal", "raid-heroic", "raid-mythic")]
        self.assertEqual(ids, [1, 3, 4, 5])
        for word in ("raid finder", "lfr", "1"):
            self.assertEqual(sl.raid_difficulty_id(word), 1, word)
        self.assertEqual([sl.raid_difficulty_id(w) for w in "3,4,5".split(",")], [3, 4, 5])
        with self.assertRaisesRegex(sl.StageError, "ambiguous difficulty 'heroic': say raid-heroic or dungeon-heroic"):
            sl.raid_difficulty_id("heroic")
        with self.assertRaisesRegex(sl.StageError, "dungeon difficulty"):
            sl.raid_difficulty_id("dungeon-mythic")
        with self.assertRaisesRegex(sl.StageError, "is unknown"):
            sl.raid_difficulty_id("2")
        # the directory of raid finder stays lfr
        self.assertEqual(sl.DIFFICULTIES[1], ("Raid Finder", "lfr"))


class RandPropPointsColumnTest(unittest.TestCase):
    def test_weapon_class_inventory_types_use_column_3(self):
        # SimulationCraft random_suffix_type: one-hand, main hand, off-hand weapon, holdable and shield are column 3
        for inv in (13, 14, 21, 22, 23):
            self.assertEqual(sl.RPP_COLUMN[inv], 3, inv)
        self.assertEqual(sl.RPP_COLUMN[16], 2)  # cloak stays on the jewelry column


def reference_stage(run):
    """(stored run, its reference .json path) of a stored raider.io run."""
    doc = json.loads(next((sl.ROOT / "docs/reference/mplus").glob("*/%d.json" % run)).read_text())
    return doc, sl.ROOT / "docs/reference/wcl" / (doc["wcl"]["stem"] + ".json")


STORED_PARTIES = (26968381, 26019547, 26582959, 26976463, 27177711, 27217303, 27263458)


@needs_db2
class Sources(unittest.TestCase):
    """from-report says where each value comes from, and stops on what contradicts the log or cannot be staged."""

    @classmethod
    def setUpClass(cls):
        cls.specs, cls.talents = data()
        cls.items = sl.PullItems()
        cls.fx = fixture_fight()
        cls.players = sl.players_of(cls.fx["player_details"])

    def render(self, change=lambda event, i: None, details=None, roster=None, linked=None, keystone=None, **kw):
        with tempfile.TemporaryDirectory() as d, unittest.mock.patch.object(sl, "keystone_of", lambda dbc, encounter: (2825, 559)):
            fx = fixture_cache(d)
            if details:
                details(fx["player_details"])
                put_cache(d, sl.q_player_details(fx["code"], fx["fight"]), fx["player_details"])
            events = [{"type": "combatantinfo", "sourceID": p["id"], "faction": 0, "auras": [], "stamina": 1000, "agility": 500} for p in self.players]
            for i, e in enumerate(events):
                change(e, i)
            put_cache(d, sl.q_combatant_info(fx["code"], fx["fight"]), {"reportData": {"report": {"events": {"data": [e for e in events if e]}}}})
            base = Path(d) / "mplus"
            (base / "x").mkdir(parents=True)
            if roster:
                (base / "x/77.json").write_text(json.dumps({"run_id": 77, "wcl": {"status": "matched", "report": fx["code"], "fight": fx["fight"]}, "roster": roster, "logged_run_id": linked}))
            record = {}
            text = sl.render_report(sl.Wcl(d, offline=True), self.specs, self.talents, fx["code"], fx["fight"], pull_items=self.items, mplus_dir=base,
                                    keystone=keystone, sources=record, **kw)
        return text, record

    def roster(self, **change):
        out = []
        for i, p in enumerate(self.players):
            lo = sl.loadout_of(p, self.specs, self.talents)
            spec = self.specs.spec[lo["spec"]]
            race = next(r for r in sl.CLASS_RACES["horde"][spec["class_id"]] if self.specs.allowed(spec["class_id"], r))
            out.append(dict({"class": self.specs.class_name[spec["class_id"]], "spec": spec["name"], "race": self.specs.race_name[race],
                             "talents": lo["talents"], "item_level": lo["ilvl"] + .5}, **(change if i == 0 else {})))
        return out

    def test_every_field_has_a_source(self):
        text, record = self.render()
        self.assertRegex(text, r"(?m)^# logged: faction, class, spec, talents, ")
        self.assertEqual(record["assumed"][:2], ["gender", "race"])
        for m in record["members"]:
            self.assertLessEqual({f["source"] for f in m["fields"].values()}, {"logged", "derived", "assumed"})
            self.assertEqual(m["fields"]["race"]["source"], "assumed")
        self.assertEqual(text.count("# sheet: item-level "), len(record["members"]))

    def test_a_picked_race_is_of_the_logged_side(self):
        for side, name in ((0, "alliance"), (1, "horde")):
            text, _ = self.render(lambda e, i: e.update(faction=1 - side))
            for line in re.findall(r"(?m)^bot (.*)$", text):
                self.assertIn(side, {self.specs.race_faction[r] for r in self.specs.race_ids(line.split()[1])}, (name, line))

    def test_a_raider_io_roster_that_fits_is_logged(self):
        text, record = self.render(roster=self.roster())
        self.assertEqual({m["fields"]["race"]["source"] for m in record["members"]}, {"logged"})
        self.assertNotIn("race", record["assumed"])

    def test_a_contradiction_is_an_error(self):
        lo = sl.loadout_of(self.players[0], self.specs, self.talents)
        nodes = self.players[0]["combatantInfo"]["talentTree"]
        fewer = next(t for k in range(len(nodes)) if (t := self.try_encode(lo["spec"], nodes[:k] + nodes[k + 1:])) and t != lo["talents"])
        for change, message in (({"item_level": lo["ilvl"] + 7}, "item level"), ({"talents": fewer}, "talent nodes"), ({"spec": "Nobody"}, "roster is not the log's")):
            with self.assertRaisesRegex(sl.StageError, message):
                self.render(roster=self.roster(**change))
        with self.assertRaisesRegex(sl.StageError, "a player of the Alliance in the log"):
            self.render(lambda e, i: e.update(faction=1), roster=self.roster())

    def test_an_item_level_of_another_moment_is_no_contradiction(self):
        lo = sl.loadout_of(self.players[0], self.specs, self.talents)
        text, record = self.render(roster=self.roster(item_level=lo["ilvl"] + 2))
        self.assertIn("item level %s in raider.io, %s in the log, staged as logged" % (sl.num(lo["ilvl"] + 2), sl.num(lo["ilvl"])), text)
        self.assertEqual(record["members"][0]["item_level"], lo["ilvl"])
        self.assertNotIn("staged as logged", self.render(roster=self.roster())[0])
        for linked, off in ((123, 2), (None, 4), (None, -4)):       # joined to its log, or further off than a change of gear
            with self.assertRaisesRegex(sl.StageError, "contradicts the log .*item level"):
                self.render(roster=self.roster(item_level=lo["ilvl"] + off), linked=linked)

    def try_encode(self, spec, tree):
        try:
            text = self.talents.encode(spec, tree)
            self.talents.decode(text, spec)
            return text
        except sl.TalentError:
            return None

    def test_a_player_the_log_does_not_hold_whole_is_an_error(self):
        def no_talents(details):
            sl.players_of(details)[0]["combatantInfo"]["talentTree"] = []
        with self.assertRaisesRegex(sl.StageError, "no talents in the log"):
            self.render(details=no_talents)
        with self.assertRaisesRegex(sl.StageError, "no CombatantInfo event"):
            self.render(lambda e, i: e.clear() if i == 1 else None)

    def test_what_no_line_gives_stops_a_keystone_party_and_is_said_in_a_raid(self):
        food = lambda e, i: e.update(auras=[{"ability": 451918, "name": "Well Fed"}]) if i == 0 else None  # noqa: E731
        text, _ = self.render(food)
        self.assertIn("# not staged: food: aura 451918 Well Fed names no food", text)
        with self.assertRaisesRegex(sl.StageError, "names no food"):
            self.render(food, keystone=24)
        vantus = lambda e, i: e.update(auras=[{"ability": 1303171, "name": "Vantus Rune: Tides"}]) if i == 0 else None  # noqa: E731
        self.assertIn("# not staged: aura 1303171 Vantus Rune: Tides", self.render(vantus, keystone=24)[0])

    def test_a_weapon_enchant_is_an_oil_or_the_classs_own_or_an_error(self):
        def enchant(n):
            return lambda e, i: e.update(gear=[{} for _ in range(15)] + [{"temporaryEnchant": n}]) if i == 0 else None
        oil = next(iter(self.items.oils))
        self.assertIn("  .bots give %s %d 1" % (sl.bot_names(self.render()[0])[0], self.items.oils[oil]), self.render(enchant(oil))[0])
        own = self.render(enchant(6498))[1]["members"][0]["fields"]["weapon enchant main_hand"]
        self.assertEqual((own["value"], own["source"]), (6498, "logged"))
        with self.assertRaisesRegex(sl.StageError, "temporary enchant 99999999"):
            self.render(enchant(99999999), keystone=24)

    def test_a_guide_names_the_route_of_a_run(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "a.guide").write_text("named_route 1 one tank | raider.io run 771\nnamed_route 2 two given | raider.io run 77, Warcraft Logs X#1\n")
            self.assertEqual([sl.guide_route(r, d) for r in (77, 771, 7)], ["two", "one", None])


@needs_db2
class StoredParties(unittest.TestCase):
    """The committed Mythic+ stages are what the command writes."""

    @classmethod
    def setUpClass(cls):
        w = sl.make_wcl(True, sl.WCL_CACHE, 0, False)
        try:
            for run in STORED_PARTIES:
                log = reference_stage(run)[0]["wcl"]
                w.query(sl.q_combatant_info(log["report"], log["fight"]))
        except sl.StageError as e:
            raise unittest.SkipTest("the Warcraft Logs responses of the stored parties are not cached on this machine: %s" % e)
        if not sl.GearStats().have_tables:
            raise unittest.SkipTest("game tables (data-*/gt) not found")
        cls.wcl, cls.kinds = w, dict(gear_stats=sl.GearStats(), flasks=sl.Flasks(), potions=sl.Potions(), pull_items=sl.PullItems(), runes=True)

    def test_each_stage_is_the_command_s_output(self):
        specs, talents = data()
        for run in STORED_PARTIES:
            doc, path = reference_stage(run)
            ref = json.loads(path.read_text())
            text = sl.render_report(self.wcl, specs, talents, ref["report"], ref["fight"], reference=path.name, ref_players=ref["players"], sources={},
                                    labels={str(p["actor_id"]): p["name"] for p in ref["players"]}, keystone=doc["mythic_level"], route=sl.guide_route(run), **self.kinds)
            self.assertEqual(text, path.with_suffix(".stage").read_text(), "tools/wcl-ref/wcl-ref rebuild run:%d --stage" % run)


class ComposedParties(unittest.TestCase):
    def test_the_parties_file_is_the_stored_stages(self):
        texts = [reference_stage(run)[1].with_suffix(".stage").read_text() for run in STORED_PARTIES + STORED_PARTIES[:1]]
        self.assertEqual(sl.compose(texts)[0], (sl.ROOT / "tools/mplus-run/dungeons/den-of-nalorakk-parties.stage").read_text(),
                         "tools/stage-library/stage-library compose of the stored stages")

    def test_the_parties_file_of_a_level_is_its_stored_stages(self):
        texts = [reference_stage(run)[1].with_suffix(".stage").read_text() for run in (24953478, 23351536, 24460440, 23320902, 27677950)]
        self.assertEqual(sl.compose(texts)[0], (sl.ROOT / "tools/mplus-run/dungeons/den-of-nalorakk-parties-20.stage").read_text(),
                         "tools/stage-library/stage-library compose of the stored stages of the +20 runs")


class FakeServer:
    """Answers tools/observe for the characters of a stage file as a server that staged them right; `edit` changes an answer. The formats are recorded ones."""

    SHEET = ("{n} level 90 spec 264 ilvl {ilvl} | str {strength} agi {agility} sta {stamina} int {intellect} | ap 1017 sp 3736 | health 1041100\n"
             "  rating crit {crit} (29.54% spell, 29.54% melee) haste {haste} (17.11%, spell haste mult 0.8539) mastery {mastery} (24.98 points) vers {vers} (15.54%) leech 0 (0.00%) avoidance 0\n"
             "  aura 86100 'Mail Specialization' eff 0 type 137 misc 0 amount 5\n"
             "  aura 1233713 'Hearty Well Fed' eff 10 type 29 misc -2 amount 50\n"
             "  aura 1264426 'Void-Touched' eff 0 type 29 misc -2 amount 25\n"
             "  aura 1235057 'Flask of Thalassian Resistance' eff 0 type 189 misc 1879048192 amount 165\n"
             "  auras: 206151 'Challenger's Burden', 1233713 'Hearty Well Fed', 1235057 'Flask of Thalassian Resistance', 1264426 'Void-Touched'\n")

    def __init__(self, text, folder, edit=lambda kind, answer: answer):
        self.text, self.folder, self.edit, self.calls = text, Path(folder), edit, []
        self.bots, _ = sl.staged_bots(text)

    def saved(self):
        out = ["# stack: Trinity / 35d767d156f8", ""]
        for n, b in self.bots.items():
            out += ["bot %s %s" % (n, " ".join(b["header"])), "  talents " + b["talents"], "  gear"]
            for slot, g in b["gear"].items():
                line = "    %s=,id=%d" % (slot, g["id"])
                for key, name in (("bonus", "bonus_id"), ("gems", "gem_id"), ("crafted stats", "crafted_stats")):
                    line += ",%s=%s" % (name, "/".join(map(str, g[key]))) if g[key] else ""
                out.append(line + (",enchant_id=%d" % g["enchant"] if g["enchant"] else "") + ",context=16")
            out += ["  bags", "    bag1=,id=114821", "    0.0=,id=6948"]
            out += ["    1.%d=,id=%d,count=%d" % (k, i, c) for k, (i, c) in enumerate(b["gives"].items())]
            out += ["  skill %d %d/100" % kv for kv in b["skills"].items()] + [""]
        return "\n".join(out + [l for l in self.text.splitlines() if l.startswith("party ")]) + "\n"

    def __call__(self, args, timeout=60):
        self.calls.append(args)
        if args[1] == "stage-save":
            path = self.folder / "verify.stage"
            path.write_text(self.edit("save", self.saved()))
            return 0, "Stage save 'verify.stage' started\nsaved: %s\n" % path
        if args[1] == "db":
            rows = ["%s\trune\t%d" % (n, r) for n, b in self.bots.items() for r in b["runes"]]
            return 0, self.edit("db", "name\trune\tx\n" + "\n".join(rows) + "\n")
        if args[2] == "saveall":
            return 0, "All players saved.\n"
        return 0, "".join(self.sheet(line.split()[-1]) for line in args[-1].splitlines())

    def sheet(self, n):
        sheet = self.bots[n]["sheet"]
        rating = sheet["ratings"] or dict.fromkeys(sl.SHEET_KEY, 700)
        text = self.SHEET.format(n=n, ilvl=sheet["item level"] + .4, vers=rating["versatility"] + 165, **{k: rating[k] for k in ("crit", "haste", "mastery")},
                                 **{k: v for k, v in sheet["stats"].items() if k != "armor"})
        slots = {v: k for k, v in sl.SLOT_NAME.items()}
        text += "".join("  item slot %d %d ilvl %d quality 4 inv 1 squish 2 offsetcurve 88583 bonus 41/1587 | 73=189(pct 5259)\n" % (slots[s], self.bots[n]["gear"][s]["id"], lv)
                        for s, lv in self.bots[n]["slots"].items())
        return self.edit("stats " + n, text)


@needs_db2
class Verify(unittest.TestCase):
    """A slice's characters against the stage file they were made from."""

    TEXT = reference_stage(26582959)[1].with_suffix(".stage").read_text()

    def run_on(self, edit=lambda kind, answer: answer, text=None):
        with tempfile.TemporaryDirectory() as d:
            self.server = FakeServer(text or self.TEXT, d, edit)
            return sl.verify_stage("s1", text or self.TEXT, self.server, data()[1], pauses_s=(0, 0, 0))

    def off(self, edit, text=None):
        return {r["name"]: r["off"] for r in self.run_on(edit, text) if r["off"]}

    def test_the_staged_party_is_right_and_the_gaps_are_named(self):
        rows = self.run_on()
        self.assertEqual([r["off"] for r in rows], [[]] * 5)
        text = sl.verify_text(rows)
        self.assertIn("not answered: armor (.bots stats does not print it): every bot", text)
        self.assertTrue(text.endswith("5 of 5 bots as staged"))
        self.assertLessEqual({c[1] for c in self.server.calls}, {"console", "stage-save", "db"})

    def test_a_suffixed_set_keeps_its_lines(self):
        self.assertEqual(self.off(lambda k, a: a, sl.with_suffix(self.TEXT, "aa")), {})

    def test_each_wrong_field_is_named(self):
        first = sl.bot_names(self.TEXT)[0]
        bot = sl.staged_bots(self.TEXT)[0][first]
        head, ring = bot["gear"]["head"], bot["gear"]["finger1"]
        cases = (
            ("save", "%s %s" % (first, bot["header"][0]), "%s Draenei" % first, "not %s" % bot["header"][0]),
            ("save", "head=,id=%d" % head["id"], "head=,id=1", "head id 1, not %d" % head["id"]),
            ("save", "enchant_id=%d" % ring["enchant"], "enchant_id=1", "finger1 enchant 1, not %d" % ring["enchant"]),
            ("save", "party %s," % first, "party ", "grouped with nobody"),
            ("save", "id=271887", "id=1", "item 271887: 0 in the bags"),
            ("db", "%s\trune\t%d" % (first, bot["runes"][0]), "", "Folio runes"),
        )
        for kind, old, new, message in cases:
            found = self.off(lambda k, a: a.replace(old, new) if k == kind else a)
            self.assertTrue(any(message in x for lines in found.values() for x in lines), (message, found))

    def test_the_sheet_is_compared(self):
        n = next(k for k, b in sl.staged_bots(self.TEXT)[0].items() if b["sheet"]["ratings"])
        crit = sl.staged_bots(self.TEXT)[0][n]["sheet"]["ratings"]["crit"]
        found = self.off(lambda k, a: a.replace("rating crit %d" % crit, "rating crit %d" % (crit - 60)) if k == "stats " + n else a)
        self.assertEqual(list(found), [n])
        self.assertRegex(found[n][0], r"^crit %d, not %d" % (crit - 60, crit))
        found = self.off(lambda k, a: re.sub(r"sta \d+", "sta 40000", a) if k == "stats " + n else a)
        self.assertRegex(found[n][0], r"^stamina 40000, not ")

    def test_a_used_consumable_is_no_difference_and_a_missing_one_is(self):
        flask = 241320
        drunk = lambda k, a: re.sub(r"(?m)^    1\.\d+=,id=%d.*\n" % flask, "", a) if k == "save" else a  # noqa: E731
        self.assertEqual(self.off(drunk), {})
        gone = lambda k, a: re.sub(r"(?m)^.*Flask of Thalassian.*\n", "", a) if k.startswith("stats") else drunk(k, a)  # noqa: E731
        self.assertTrue(any("item %d" % flask in x for lines in self.off(gone).values() for x in lines))

    def oiled_party(self, weapons):
        """The differences when a bot's two oils are gone from the bags and `weapons` hold their enchantment, with a file that has no `# consumables:` line."""
        oil_item, enchant = 243734, 8052
        text = re.sub(r"(?m)^# consumables:.*\n", "", self.TEXT)
        n = next(k for k, b in sl.staged_bots(text)[0].items() if b["sheet"]["ratings"])
        text = re.sub(r"(?m)^  \.bots give %s %d \d+\n" % (n, oil_item), "", text)
        text = re.sub(r"(?m)^(bot %s .*\n)" % n, lambda m: m[1] + "  .bots give %s %d 2\n" % (n, oil_item), text)
        have = sl.staged_bots(text)[0][n]["sheet"]["ratings"]
        stats = sl.GearStats(sl.DB2_DIR).enchant_stats(enchant, 0)

        def used(kind, answer):
            if kind == "save":
                return re.sub(r"(?ms)^(bot %s .*?)^    1\.\d+=,id=%d,count=2\n" % (n, oil_item), r"\1", answer)
            if kind == "db":
                return answer + "".join("%s\tslot%d\t%d\n" % (n, slot, enchant) for slot in (15, 16)[:weapons])
            if kind == "stats " + n:
                for k, v in stats.items():
                    answer = answer.replace("%s %d (" % (k, have[k]), "%s %d (" % (k, have[k] + v * weapons))
            return answer

        return n, self.off(used, text)

    def test_oil_on_both_weapons_is_no_difference(self):
        self.assertEqual(self.oiled_party(2)[1], {})

    def test_oil_on_one_of_two_weapons_leaves_one_missing(self):
        n, found = self.oiled_party(1)
        self.assertEqual(found, {n: ["item 243734: 0 in the bags, not 2, and temporary enchantment 8052 on 1 weapon"]})

    def test_oil_gone_without_its_enchantment_says_both(self):
        n, found = self.oiled_party(0)
        self.assertEqual(found, {n: ["item 243734: 0 in the bags, not 2, and temporary enchantment 8052 on no weapon"]})

    def test_an_aura_covers_every_use_and_an_enchantment_one_a_weapon(self):
        rune, oil = {("aura", 1264426)}, {("enchant", 8052)}
        self.assertEqual(sl.item_uses(rune, {1264426: "rune"}, None, 2)[0], 2)
        self.assertEqual(sl.item_uses(rune, {}, None, 2)[0], 0)
        self.assertEqual(sl.item_uses(oil, {}, {"enchants": {15: 8052}}, 2)[0], 1)

    def test_the_client_data_links_a_stage_s_consumables(self):
        got = sl.use_effects()
        self.assertEqual([got[i] for i in (243734, 243733, 241324, 259085)],
                         [{("enchant", 8052)}, {("enchant", 8051)}, {("aura", 1235110)}, {("aura", 1264426)}])
        self.assertIn(("aura", 1233724), got[242747])
        self.assertEqual([i for i in (241288, 271884, 271887) if i in got], [])     # potions

    def test_a_missing_sheet_is_asked_for_again_and_then_is_a_difference(self):
        first, second = sl.bot_names(self.TEXT)[:2]
        asked = []

        def late(kind, answer):
            if kind == "stats " + second:
                asked.append(kind)
            return "" if kind == "stats " + first or kind == "stats " + second and len(asked) == 1 else answer

        self.assertEqual(self.off(late), {first: ["the server gave no stat sheet (.bots stats)"]})
        lines = [c[-1].splitlines() for c in self.server.calls if "bots stats" in c[-1]]
        self.assertEqual([len(x) for x in lines], [5, 2, 1] + 3 * [5, 1, 1])      # a difference is read again after each pause

    def test_a_state_between_two_readings_is_no_difference(self):
        first = sl.bot_names(self.TEXT)[0]
        seen = []

        def passing(kind, answer):
            if kind == "stats " + first:
                seen.append(kind)
                return re.sub(r"sta \d+", "sta 40000", answer) if len(seen) < 4 else answer
            return answer

        self.assertEqual(self.off(passing), {})
        self.assertEqual(len(seen), 4)

    def test_a_guardian_out_of_bear_form_is_compared_as_in_it(self):
        text = reference_stage(26976463)[1].with_suffix(".stage").read_text()
        bear = next(n for n, b in sl.staged_bots(text)[0].items() if b["header"][-2] == "Guardian")
        logged = sl.staged_bots(text)[0][bear]["sheet"]["stats"]["stamina"]

        def standing(value):
            return lambda kind, answer: re.sub(r"sta \d+", "sta %d" % value, answer) if kind == "stats " + bear else answer

        self.assertEqual(self.off(standing(logged / 1.4), text), {})
        self.assertIn(bear, self.off(standing(logged), text))

    def test_a_weapon_oil_is_taken_off_the_ratings(self):
        n = next(k for k, b in sl.staged_bots(self.TEXT)[0].items() if b["sheet"]["ratings"])
        oil = sl.GearStats(sl.DB2_DIR).enchant_stats(8052, 0)
        self.assertTrue(oil)
        have = sl.staged_bots(self.TEXT)[0][n]["sheet"]["ratings"]

        def oiled(kind, answer):
            if kind == "db":
                return answer + "%s\tslot15\t8052\n" % n
            if kind == "stats " + n:
                for k, v in oil.items():
                    answer = answer.replace("%s %d (" % (k, have[k]), "%s %d (" % (k, have[k] + v))
            return answer

        self.assertEqual(self.off(oiled), {})

    def test_a_recorded_sheet_is_read(self):
        got = sl.parse_bot_stats((FIXTURES / "bots-stats.txt").read_text())
        self.assertEqual(got["stats"], {"strength": 270, "agility": 617, "stamina": 52057, "intellect": 3737})
        self.assertEqual(got["ratings"], {"crit": 1131, "haste": 753, "mastery": 459, "versatility": 856 - 165})     # the flask is off
        self.assertEqual((got["item level"], got["flat"], got["auras"][1235057]), (338.4, 75, "Flask of Thalassian Resistance"))
        self.assertEqual(got["slots"]["head"], (271483, 334))
        self.assertIsNone(sl.parse_bot_stats("no such bot"))

    def test_talents_are_compared_by_node(self):
        specs, talents = data()
        bots = sl.staged_bots(self.TEXT)[0]
        n = next(iter(bots))
        ref = talents.decode(bots[n]["talents"], next(s for s in specs.spec if specs.spec_word(s) == bots[n]["header"][-2]))
        with unittest.mock.patch.object(sl, "talent_nodes", lambda t, text: ref["nodes"]):
            self.assertEqual(self.off(lambda k, a: a), {})
        node = next(iter(ref["nodes"]))
        less = {k: v for k, v in ref["nodes"].items() if k != node}
        answers = iter([ref["nodes"], less])
        with unittest.mock.patch.object(sl, "talent_nodes", lambda t, text: next(answers)):
            off, _ = sl.compare_bot(bots[n], dict(bots[n], bags=bots[n]["gives"]), None, None, talents)
        self.assertRegex(off[0], r"^talent node %d: none, not entry" % node)

    def test_the_checkout_that_holds_the_slice_is_asked(self):
        with tempfile.TemporaryDirectory() as d:
            here, main = Path(d) / "worktree", Path(d) / "main"
            for root in (here, main):
                (root / "tools/observe").mkdir(parents=True)
                (root / "tools/observe/observe").write_text("#!/bin/sh\necho %s $1 $2\n" % root.name)
                (root / "tools/observe/observe").chmod(0o755)
            (here / "stacks/active/own").mkdir(parents=True)
            with unittest.mock.patch.multiple(sl, ROOT=here, MAIN=main):
                self.assertEqual(sl.run_observe(["own", "x"]), (0, "worktree own x\n"))
                self.assertEqual(sl.run_observe(["other", "x"]), (0, "main other x\n"))

    def test_a_bot_that_differs_is_read_again_unless_once(self):
        def readings(pauses_s):
            with tempfile.TemporaryDirectory() as d:
                server = FakeServer(self.TEXT, d, lambda kind, answer: answer.replace("id=271887", "id=1") if kind == "save" else answer)
                self.assertTrue(any(r["off"] for r in sl.verify_stage("s1", self.TEXT, server, data()[1], pauses_s=pauses_s)))
            return sum(c[1] == "stage-save" for c in server.calls)
        self.assertEqual((readings((0, 0)), readings(())), (3, 1))
        with tempfile.TemporaryDirectory() as d:
            stage = Path(d) / "x.stage"
            stage.write_text(self.TEXT)
            p = subprocess.run([str(TOOL), "verify", "live", str(stage), "--once"], capture_output=True, text=True)
        self.assertEqual((p.returncode, p.stderr), (2, "stage-library: verify reads a slice's staged characters, never the live stack\n"))

    def test_live_and_a_file_without_bots_are_refused(self):
        with self.assertRaises(sl.StageError):
            sl.verify_stage("live", self.TEXT, lambda *a: (0, ""))
        with self.assertRaises(sl.StageError):
            sl.verify_stage("s1", "# nothing\n", lambda *a: (0, ""))

    def test_eight_parties_take_under_ten_seconds_with_a_slow_console(self):
        text = sl.compose([sl.with_suffix(self.TEXT, s) for s in ("aa", "ab", "ac", "ad", "ae", "af", "ag", "ah")])[0]
        with tempfile.TemporaryDirectory() as d:
            server = FakeServer(text, d)

            def slow(args, timeout=60):
                time.sleep(.5)
                return server(args, timeout)
            talents, t = data()[1], time.time()
            rows = sl.verify_stage("s1", text, slow, talents)
        self.assertEqual((len(rows), [r["off"] for r in rows if r["off"]]), (40, []))
        self.assertLess(time.time() - t, 10)


def run_classes():
    """Each test class in a process of its own, four at a time (some load the client's item tables for a minute); exit 1 when one
    fails or the processes together ran fewer tests than the file holds."""
    suites = {type(t).__name__: 0 for s in unittest.defaultTestLoader.loadTestsFromModule(sys.modules["__main__"]) for t in s}

    def run(name):
        return subprocess.run([sys.executable, str(Path(__file__).resolve()), name], capture_output=True, text=True)

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(run, suites))
    ran = sum(int(m) for r in results for m in re.findall(r"^Ran (\d+) test", r.stderr, re.M))
    want = unittest.defaultTestLoader.loadTestsFromModule(sys.modules["__main__"]).countTestCases()
    for name, r in zip(suites, results):
        if r.returncode:
            print(f"== {name} exit {r.returncode}\n{r.stdout}{r.stderr}", file=sys.stderr)
    failed = [n for n, r in zip(suites, results) if r.returncode]
    print(f"Ran {ran} of {want} tests in {len(suites)} classes; failed: {', '.join(failed) or 'none'}", file=sys.stderr)
    return 1 if failed or ran != want else 0


if __name__ == "__main__":
    if len(sys.argv) > 1:
        unittest.main()
    sys.exit(run_classes())
