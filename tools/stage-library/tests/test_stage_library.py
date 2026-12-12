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
import unittest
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
        self.assertTrue(lines[-1].startswith("raid "))   # 6 bots
        names = [b.split()[1] for b in bots]
        self.assertEqual(lines[-1].split()[1].split(","), names)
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
        self.assertTrue(text.splitlines()[-1].startswith("party "))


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


if __name__ == "__main__":
    unittest.main()
