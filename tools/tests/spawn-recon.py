#!/usr/bin/env python3
"""Offline test for tools/spawn-recon (item 1225): the Mythic Dungeon Tools table reader, the LittleWigs and DBM
parsers (a raid's BigWigs and DBM boss modules, the EXBoss table, the journal's encounters and difficulties, raid
discovery with no MDT entry, the raid Warcraft Logs difficulty codes), DB2 spell facts, the per-creature ability assembly and the gap, the Warcraft Logs client (cache, token,
paging) against a fake transport, the cast-event analysis and trigger proposal, the spec merge and the SmartAI
drafts.

No network, addon, DB, DB2 or model: the tool imports click, plumbum and wowdb2 lazily, so the standard library
loads it.
"""

import gzip
import importlib.util
import json
import sys
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "spawn-recon" / "spawn-recon"


def load_tool():
    loader = SourceFileLoader("spawn_recon_under_test", str(TOOL))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules[loader.name] = module
    loader.exec_module(module)
    return module


sr = load_tool()
sr.WCL_PACE = 0  # no pacing against the fake transport
pl = sr.pageload  # tools/lib/pageload.py, as the tool imports it


class FakeLoader:
    """Stands in for pageload.Loader: url -> Page, or a PageError to raise."""

    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def load(self, url, tabs=False):
        self.calls.append((url, tabs))
        got = self.pages[url]
        if isinstance(got, Exception):
            raise got
        return got


# A tabbed guide in pageload's sectioned form, the shape the loader stores for a page with tab panes.
SECTIONED_GUIDE = """<!-- pageload sections -->
<!-- pageload-tab:  -->
<h1>Den of Nalorakk Overview</h1><p>Site menu</p>
<!-- pageload-tab: Mythic+ Strategy -->
<p>Interrupt <a href="/spell=5001/earth-bolt">Earth Bolt</a> always.</p>
<!-- pageload-tab: Dungeon Journal / Brute -->
<p>Bone Spike: dodge the spikes.</p>
<!-- pageload-tab: Dungeon Journal / Brute / Abilities -->
<ul><li><a href="https://www.wowhead.com/spell=5004">Gash</a> bleeds; dispel it.</li></ul>
<!-- pageload-tab: Comments (2) -->
<p>A user: always kick Earth Bolt.</p><p>Brute's Bone Spike, dodge it.</p>
"""

MDT = r'''
local _, MDT = ...
local L = MDT.L
local dungeonIndex = 777
MDT.mapInfo[dungeonIndex] = {
  shortName = L["TestShort"],
  englishName = "Test Den",
};
MDT.dungeonEnemies[dungeonIndex] = {
  [1] = {
    ["name"] = "Mender",
    ["id"] = 1001,
    ["count"] = 5,
    ["spells"] = {
      [5001] = { ["interruptible"] = true, },
      [5002] = { },
    },
    ["clones"] = { [1] = { ["x"] = 1.5, ["y"] = -2, ["g"] = 1 }, },
  },
  [2] = {
    ["name"] = [[Brute]],
    ["id"] = 1002,
    ["count"] = -(-7),
    ["spells"] = { [5003] = {}, },
    ["characteristics"] = { ["Taunt"] = true, },
  },
  [3] = {
    ["name"] = "Big Boss",
    ["id"] = 1003,
    ["isBoss"] = true,
    ["spells"] = { [6001] = {}, },
  },
};
'''

LW_TRASH = '''
local mod, CL = BigWigs:NewBoss("Test Den Trash", 9999)
if not mod then return end
mod:SetTrashModule(true)
mod:SetAuraData({
	{7000, header = mod:SpellName(7000)}, -- Carrying Things (environmental)
	{5004, header = 1002, dispel = "bleed", mechanic = "bleeding", tip = CL.x:format(mod:SpellName(5004))}, -- Gash (Brute)
	{5005, soundOnAppliedDose = "none"}, -- Mend Aura (Mender)
	{5006, dispel = "magic"}, -- Something
})
function mod:GetOptions()
	return {
		autotalk,
		{7001, "CASTBAR"}, -- Harsh Things
	}
end
function mod:Harsh()
	self:CastBar(7001, 3.9, 2) -- <Cast: Harsh Things>
	self:Bar(7001, 10.1, self:GetRename(7001))
end
'''

LW_BOSS = '''
local mod, CL = BigWigs:NewBoss("Big Boss", 9999, 1)
mod:SetEncounterID(42)
function mod:GetOptions()
	return {
		6001, -- Smash
		6002, -- Roar
	}
end
'''

DBM_TRASH = '''
local mod	= DBM:NewMod("TestDenTrash", "DBM-Party-Midnight", 5)
mod.isTrashMod = true
mod:AddAuraSoundOption(5004, false, 5004, 1, 3, "bleedyou", 19, 0)--Gash
mod:AddAuraSoundOption(7002, true, 7002, 1, 1, "safenow", 2, 0)--Sheltered
'''

DBM_BOSS = '''
local mod	= DBM:NewMod(2776, "DBM-Party-Midnight", 5, 1311)
mod:SetCreatureID(1999)
local warnRoar = mod:NewCountAnnounce(6002, 3)
local timerSmashCD = mod:NewCDCountTimer(20.5, 6001, nil, nil, nil, 3)
local timerStompCD = mod:NewCDCountTimer(20.5, 6003, nil, nil, nil, 3)
'''


def db2_rows():
    """SpellName/SpellMisc/... rows as wowdb2 would give them (difficulty 0)."""
    ids = [5001, 5002, 5003, 5004, 5005, 5006, 6001, 6002, 6003, 7000, 7001, 7002, 5010]
    return {
        "SpellName": [{"ID": i, "Name": "Spell %d" % i} for i in ids],
        "SpellCastTimes": [{"ID": 1, "Base": 0}, {"ID": 19, "Base": 2500}],
        "SpellRange": [{"ID": 5, "RangeMax1": 40.0}],
        "SpellMisc": [{"SpellID": 5001, "DifficultyID": 0, "CastingTimeIndex": 19, "RangeIndex": 5, "Attributes2": 0},
                      {"SpellID": 5002, "DifficultyID": 0, "CastingTimeIndex": 1, "RangeIndex": 0, "Attributes2": 0x4}],
        "SpellCooldowns": [{"SpellID": 5003, "DifficultyID": 0, "RecoveryTime": 12000, "CategoryRecoveryTime": 0}],
        "SpellCategories": [{"SpellID": 5001, "DifficultyID": 0, "PreventionType": 1, "Mechanic": 0, "DispelType": 0},
                            {"SpellID": 5002, "DifficultyID": 0, "PreventionType": 0, "Mechanic": 0, "DispelType": 1},
                            {"SpellID": 5004, "DifficultyID": 0, "PreventionType": 0, "Mechanic": 15, "DispelType": 0}],
        # 5002 (Mender's) applies the aura 5005 through a trigger effect: the addon's 5005 joins the Mender
        "SpellEffect": [{"SpellID": 5002, "DifficultyID": 0, "EffectIndex": 0, "Effect": 64, "EffectAura": 0,
                         "ImplicitTarget1": 1, "ImplicitTarget2": 0, "EffectTriggerSpell": 5005, "EffectMechanic": 0},
                        {"SpellID": 5003, "DifficultyID": 0, "EffectIndex": 0, "Effect": 2, "EffectAura": 0,
                         "ImplicitTarget1": 6, "ImplicitTarget2": 0, "EffectTriggerSpell": 0, "EffectMechanic": 0}],
    }


class SourcesTest(unittest.TestCase):
    def setUp(self):
        self.d = sr.mdt_dungeon(MDT, "TestDen")
        self.lw = sr.parse_littlewigs(LW_TRASH, "Trash.lua") + sr.parse_littlewigs(LW_BOSS, "BigBoss.lua")
        self.dbm = sr.parse_dbm(DBM_TRASH, "TestDenTrash.lua") + sr.parse_dbm(DBM_BOSS, "BigBoss.lua")
        self.facts = sr.db2_facts(None, {5001, 5002, 5003, 5004, 5005, 5006, 6001, 6002, 6003, 7000, 7001, 7002},
                                  rows=db2_rows())

    def test_mdt(self):
        d = self.d
        self.assertEqual((d["name"], d["index"]), ("Test Den", 777))
        self.assertEqual([e["id"] for e in d["enemies"]], [1001, 1002, 1003])
        self.assertEqual(d["enemies"][0]["spells"], {5001: {"interruptible": True}, 5002: {}})
        self.assertEqual((d["enemies"][1]["name"], d["enemies"][1]["count"]), ("Brute", 7))
        self.assertTrue(d["enemies"][2]["boss"])

    def test_littlewigs(self):
        aura = {e["spell"]: e for e in self.lw if e["kind"] == "aura"}
        self.assertEqual(aura[5004]["creature"], 1002)
        self.assertEqual((aura[5004]["dispel"], aura[5004]["mechanic"]), ("bleed", "bleeding"))
        self.assertEqual(aura[5005]["creature_name"], "Mender")
        self.assertEqual(aura[7000]["creature_name"], "environmental")
        timers = sorted((e["spell"], e["kind"], e["seconds"]) for e in self.lw if e["kind"].startswith("timer"))
        self.assertEqual(timers, [(7001, "timer:Bar", 10.1), (7001, "timer:CastBar", 3.9)])
        opts = sorted(e["spell"] for e in self.lw if e["kind"] == "option")
        self.assertEqual(opts, [6001, 6002, 7001])

    def test_dbm(self):
        t = [e for e in self.dbm if e["kind"].startswith("timer")]
        self.assertEqual(sorted((e["spell"], e["seconds"], e["creature"]) for e in t),
                         [(6001, 20.5, 1999), (6003, 20.5, 1999)])
        self.assertEqual({e["spell"] for e in self.dbm if e["trash"]}, {5004, 7002})

    def test_db2_facts(self):
        f = self.facts
        self.assertEqual((f[5001]["cast_ms"], f[5001]["kickable"], f[5001]["range"]), (2500, True, 40.0))
        self.assertTrue(f[5002]["channel"])
        self.assertFalse(f[5002]["kickable"])  # no SILENCE prevention
        self.assertEqual(f[5002]["dispel"], "magic")
        self.assertEqual(f[5002]["effects"][0]["trigger"], 5005)
        self.assertEqual(f[5003]["cooldown_ms"], 12000)
        self.assertEqual(f[5004]["mechanic"], "bleed")
        self.assertEqual(f[5003]["effects"][0]["targets"], ["target_enemy"])

    def test_assemble_and_gap(self):
        logs = {"mythic+": [{"creature": 1001, "creature_name": "Mender", "spell": 5001, "casts": 9, "units": 3,
                             "fights": 2, "first": {}, "repeat": {}, "targets": {}, "hp": {}, "hp_first": {},
                             "interrupted": 0.5, "once": 0.0}]}
        cs = {c["id"]: c for c in sr.assemble(self.d, self.lw, self.dbm, self.facts, logs, {1002: [(5003, "x")]})}
        ab = {cid: {a["spell"]: a for a in c["abilities"]} for cid, c in cs.items()}
        self.assertEqual(sorted(ab[1001]), [5001, 5002, 5005])            # 5005 by name and by the trigger effect
        self.assertEqual(ab[1001][5001]["sources"], ["mdt", "db2", "wcl"])
        self.assertTrue(ab[1001][5001]["interruptible"])
        self.assertEqual(ab[1001][5001]["logs"]["mythic+"]["casts"], 9)
        self.assertEqual(sorted(ab[1002]), [5003, 5004])                  # 5004 by header = 1002
        self.assertEqual(ab[1002][5004]["sources"], ["littlewigs", "dbm", "db2"])  # DBM's trash 5004 follows
        self.assertEqual(ab[1002][5003]["sources"], ["mdt", "db2", "wowhead"])
        self.assertEqual(ab[1002][5004]["dispel"], "bleed")
        # the boss module joins the MDT boss by name; DBM's journal-id module follows its placed spells
        self.assertEqual(sorted(ab[1003]), [6001, 6002, 6003])
        self.assertIn("dbm CDCountTimer 20.5s", ab[1003][6001]["addon_timers"])
        self.assertNotIn(1999, cs)
        self.assertEqual(sorted(ab[0]), [5006, 7000, 7001, 7002])          # environmental + unattributed trash
        self.assertIn("littlewigs CastBar 3.9s", ab[0][7001]["addon_timers"])
        world = sr.parse_world("entry\tname\tAIName\tScriptName\tss_id\tevent_type\taction_type\taction_param1\n"
                               "1001\tMender\tSmartAI\t\t0\t0\t11\t5001\n"
                               "1001\tMender\tSmartAI\t\t1\t4\t1\t0\n"
                               "1002\tBrute\t\t\tNULL\tNULL\tNULL\tNULL\n"
                               "1003\tBig Boss\t\tboss_big\tNULL\tNULL\tNULL\tNULL\n")
        self.assertEqual(world[1001]["casts"], [5001])
        self.assertEqual(sr.gap(cs[1001], world), "SmartAI: 1 casts (2 rows)")
        self.assertEqual(sr.gap(cs[1002], world), "no SmartAI casts")
        self.assertEqual(sr.gap(cs[1003], world), "ScriptName boss_big")
        self.assertEqual(sr.gap(cs[1003], None), "not read")
        self.assertEqual(sr.gap(cs[0], world), "not in creature_template")
        report = sr.sources_report(list(cs.values()), world, 1001)
        self.assertIn("1001 Mender: 3 abilities; our DB: SmartAI: 1 casts (2 rows)", report)
        self.assertIn("mythic+", report)

    def test_wowhead_abilities(self):
        html = ("x new Listview({template: 'spell', id: 'abilities', name: WH.TERMS.abilities, data: "
                "[{\"cat\":-8,\"displayName\":\"Burning Fury\",\"id\":195813,\"level\":0,\"name\":\"Burning Fury\","
                "\"schools\":1,modes:{\"mode\":[0]}},{\"id\":195884,\"level\":0,\"name\":\"Fel Blast\"}]});")
        self.assertEqual(sr.parse_wowhead_abilities(html), [(195813, "Burning Fury"), (195884, "Fel Blast")])
        self.assertEqual(sr.parse_wowhead_abilities("<html>no listview</html>"), [])


SECRET = "s3cr3t-value-never-written"


class FakeTransport:
    """Answers the token request and GraphQL queries from a dict of query substrings -> data."""

    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def __call__(self, url, body, headers):
        self.calls.append((url, body, headers))
        if url == sr.WCL_TOKEN_URL:
            return {"access_token": "tok"}
        q = json.loads(body)["query"]
        for needle, data in self.answers:
            if needle in q:
                return {"data": data(q) if callable(data) else data}
        return {"errors": [{"message": "unexpected query %s" % q[:60]}]}


class WclTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.env = self.dir / "wcl.env"
        self.env.write_text("WCL_ID=abc\nexport WCL_SECRET='%s'\n" % SECRET)

    def tearDown(self):
        self.tmp.cleanup()

    def test_cache_token_and_secret(self):
        t = FakeTransport([("rateLimitData", {"rateLimitData": {"limitPerHour": 1000, "pointsSpentThisHour": 5,
                                                                 "pointsResetIn": 60}}),
                           ("worldData", {"worldData": {"expansions": [{"id": 7, "zones": [
                               {"id": 56, "name": "Mythic+ Season 2 (PTR)", "difficulties": [{"id": 10}],
                                "encounters": [{"id": 62825, "name": "Test Den"}]},
                               {"id": 55, "name": "Mythic+ Season 2", "difficulties": [{"id": 10}],
                                "encounters": [{"id": 12825, "name": "Test Den"}]}]}]}})])
        w = sr.Wcl(self.dir / "cache", env_file=self.env, transport=t)
        self.assertEqual(sr.wcl_dungeon_encounter(w, "test den"), (55, 12825))
        self.assertEqual(sr.wcl_dungeon_encounter(w, "Test Den"), (55, 12825))  # second: from the cache
        self.assertEqual((w.live, w.cached), (1, 1))
        self.assertEqual(w.rate()["pointsSpentThisHour"], 5)
        basic = [h["Authorization"] for u, _, h in t.calls if u == sr.WCL_TOKEN_URL]
        self.assertEqual(len(basic), 1)  # one token per run
        for f in (self.dir / "cache").rglob("*"):
            if f.is_file():
                self.assertNotIn(SECRET, gzip.decompress(f.read_bytes()).decode())
        off = sr.Wcl(self.dir / "cache", offline=True, env_file=self.env, transport=t)
        self.assertEqual(sr.wcl_dungeon_encounter(off, "Test Den"), (55, 12825))
        with self.assertRaises(sr.ReconError):
            off.query("{ never { cached } }")
        bad = sr.Wcl(self.dir / "c2", env_file=self.dir / "missing.env", transport=t)
        with self.assertRaises(sr.ReconError) as e:
            bad.query("{ worldData { x } }")
        self.assertNotIn(SECRET, str(e.exception))

    def test_runs_scan_and_paging(self):
        rank = {"worldData": {"encounter": {"characterRankings": {"hasMorePages": False, "rankings": [
            {"report": {"code": "A", "fightID": 3}, "hardModeLevel": 12},
            {"report": {"code": "A", "fightID": 3}, "hardModeLevel": 12},
            {"report": {"code": "B", "fightID": 7}, "hardModeLevel": 14}]}}}}
        scan = {"reportData": {"reports": {"has_more_pages": False, "data": [
            {"code": "N1", "fights": [{"id": 1, "encounterID": 0, "difficulty": None, "gameZone": {"id": 9999}},
                                      {"id": 2, "encounterID": 5, "difficulty": 1, "gameZone": {"id": 9999}},
                                      {"id": 3, "encounterID": 6, "difficulty": 10, "gameZone": {"id": 1}}]},
            {"code": "M1", "fights": [{"id": 4, "encounterID": 9, "difficulty": 10, "gameZone": {"id": 9999}}]},
            {"code": "X1", "fights": [{"id": 5, "encounterID": 9, "difficulty": 10, "gameZone": {"id": 9999}},
                                      {"id": 6, "encounterID": 5, "difficulty": 2, "gameZone": {"id": 9999}}]}]}}}

        def events(q):
            page2 = "startTime: 500" in q
            return {"reportData": {"report": {"events": {
                "data": [{"timestamp": 600 if page2 else 100}], "nextPageTimestamp": None if page2 else 500}}}}
        t = FakeTransport([("characterRankings", rank), ("reports(zoneID", scan), ("events(", events)])
        w = sr.Wcl(self.dir / "cache", env_file=self.env, transport=t)
        self.assertEqual(sr.wcl_keystone_runs(w, 12825, 5), [("A", 3, 12), ("B", 7, 14)])
        counts, picks, scanned = sr.scan_reports(w, 55, 9999, 3)
        self.assertEqual(scanned, 3)
        self.assertEqual({k: len(v) for k, v in counts.items()}, {1: 1, 10: 2, 2: 1})
        self.assertEqual(picks, [("N1", [1, 2], 1), ("M1", [4], 10)])  # X1 mixes two difficulties
        ev = sr.wcl_events(w, "A", [3], "Casts", "Enemies", resources=True)
        self.assertEqual([e["timestamp"] for e in ev], [100, 600])


def fake_report():
    """Two units of creature 900 (instances 1, 2) and one of 901; player 1 is the tank (most melee taken);
    actor 50 is a player's pet and is ignored."""
    actors = [{"id": 10, "gameID": 900, "name": "Caster"}, {"id": 11, "gameID": 901, "name": "Bomber"},
              {"id": 50, "gameID": 777, "name": "Pet", "petOwner": 2}, {"id": -1, "gameID": 0, "name": "Environment"}]
    casts, damage = [], []
    for inst, t0 in ((1, 1000), (2, 50000)):
        # combat starts with a melee swing at t0; bolt begins 3 s later, then every 10 s; the 2nd bolt is kicked
        damage.append({"timestamp": t0, "type": "damage", "sourceID": 10, "sourceInstance": inst, "targetID": 1,
                       "abilityGameID": 1, "fight": 1})
        for k, t in enumerate((t0 + 3000, t0 + 13000, t0 + 14000, t0 + 24000)):
            casts.append({"timestamp": t, "type": "begincast", "sourceID": 10, "sourceInstance": inst,
                          "targetID": -1, "abilityGameID": 5001, "fight": 1})
            if k != 1:
                casts.append({"timestamp": t + 2000, "type": "cast", "sourceID": 10, "sourceInstance": inst,
                              "targetID": 2, "abilityGameID": 5001, "fight": 1, "resourceActor": 1,
                              "hitPoints": 90, "maxHitPoints": 100})
    for t in range(1000, 20000, 2000):
        damage.append({"timestamp": t, "type": "damage", "sourceID": 11, "targetID": 1, "abilityGameID": 1,
                       "fight": 1})
    damage.append({"timestamp": 3000, "type": "damage", "sourceID": 11, "targetID": 2, "abilityGameID": 1, "fight": 1})
    # the Bomber casts once, at death
    casts.append({"timestamp": 30000, "type": "cast", "sourceID": 11, "targetID": -1, "abilityGameID": 5003,
                  "fight": 1, "resourceActor": 1, "hitPoints": 0, "maxHitPoints": 100})
    casts.append({"timestamp": 2000, "type": "cast", "sourceID": 50, "targetID": 11, "abilityGameID": 9, "fight": 1})
    interrupts = [{"timestamp": 1000 + 13500, "type": "interrupt", "sourceID": 2, "targetID": 10, "targetInstance": 1,
                   "abilityGameID": 1766, "extraAbilityGameID": 5001, "fight": 1},
                  {"timestamp": 50000 + 13500, "type": "interrupt", "sourceID": 2, "targetID": 10, "targetInstance": 2,
                   "abilityGameID": 1766, "extraAbilityGameID": 5001, "fight": 1}]
    return {"code": "R", "meta": {"fights": [{"id": 1, "gameZone": {"id": 9999}}], "masterData": {"actors": actors}},
            "casts": casts, "damage": damage, "interrupts": interrupts}


class AnalysisTest(unittest.TestCase):
    def setUp(self):
        self.att = sr.cast_attempts(fake_report())
        self.stats = {(s["creature"], s["spell"]): s for s in sr.summarize(self.att)}

    def test_attempts(self):
        self.assertNotIn(777, {a["creature"] for a in self.att})       # the pet
        bolt = [a for a in self.att if a["spell"] == 5001]
        self.assertEqual(len(bolt), 8)
        self.assertEqual(sorted({a["t"] for a in bolt}), [3000, 13000, 14000, 24000])
        self.assertEqual(sum(a["interrupted"] for a in bolt), 2)
        self.assertEqual({a["target"] for a in bolt if a["done"]}, {"other"})  # player 2 is not the tank

    def test_summary_and_trigger(self):
        s = self.stats[(900, 5001)]
        self.assertEqual((s["casts"], s["units"], s["interrupted"]), (8, 2, 0.25))
        self.assertEqual(s["first"], {"n": 2, "min": 3.0, "median": 3.0, "p90": 3.0, "max": 3.0})
        # intervals after a completed cast only: 13-3 = 10 and 24-14 = 10 per unit (the recast after the kick is not)
        self.assertEqual(s["repeat"]["n"], 4)
        self.assertEqual((s["repeat"]["min"], s["repeat"]["p90"]), (10.0, 10.0))
        self.assertEqual(s["targets"], {"other": 6})
        t = sr.infer_trigger(s)
        self.assertEqual((t["kind"], t["first"], t["repeat"], t["target"]), ("timer", [3.0, 3.0], [10.0, 10.0],
                                                                            "random_not_top"))
        d = sr.infer_trigger(self.stats[(901, 5003)])
        self.assertEqual((d["kind"], d["target"]), ("death", "self"))
        self.assertEqual(sr.infer_trigger(None)["kind"], "unknown")

    def test_aggro_health_and_targets(self):
        base = {"casts": 10, "units": 10, "once": 1.0, "targets": {"tank": 9, "other": 1},
                "repeat": sr.dist([]), "hp_first": {"n": 10, "min": 98.0, "median": 99.0, "max": 100.0}}
        self.assertEqual(sr.infer_trigger(dict(base, first=sr.dist([0, 500, 900] * 3)))["kind"], "aggro")
        hp = dict(base, first=sr.dist([20000] * 10), hp_first={"n": 10, "min": 41.0, "median": 45.0, "max": 49.5})
        t = sr.infer_trigger(hp)
        self.assertEqual((t["kind"], t["hp_max"], t["target"]), ("health_pct", 50, "victim"))
        self.assertEqual(sr.infer_target({"self": 3, "none": 4, "tank": 3}), "self")
        self.assertEqual(sr.infer_target({"ally": 6, "tank": 4}), "ally")
        self.assertEqual(sr.infer_target({"tank": 5, "other": 5}), "random")
        self.assertEqual(sr.pct([1, 2, 3, 4], 90), 3.7)


class SpecDraftsTest(unittest.TestCase):
    def spec(self, diff="normal"):
        d = sr.mdt_dungeon(MDT, "TestDen")
        stats = sr.summarize(sr.cast_attempts(fake_report()))
        cs = sr.assemble(d, [], [], {}, {"mythic+": stats})
        world = {1002: {"name": "Brute", "AIName": "", "ScriptName": "", "rows": [], "casts": []},
                 1003: {"name": "Big Boss", "AIName": "", "ScriptName": "boss_big", "rows": [], "casts": []}}
        return sr.build_spec(d, 9999, cs, world, diff, 5, {"mythic+": {"reports": [{"code": "R"}], "fights": 1}})

    def test_difficulty_numbers_stay_apart(self):
        sp = self.spec("normal")
        a = {(c["id"], x["spell"]): x for c in sp["creatures"] for x in c["abilities"]}
        self.assertIsNone(a[(1001, 5001)]["logs"])
        self.assertEqual(a[(1001, 5001)]["trigger"]["kind"], "unknown")
        self.assertEqual(a[(1001, 5001)]["logs_other"], {})
        self.assertIsNone(a[(900, 5001)]["logs"])                         # Mythic+ numbers are not Normal's
        self.assertEqual(a[(900, 5001)]["logs_other"]["mythic+"]["casts"], 8)
        mp = {(c["id"], x["spell"]): x for c in self.spec("mythic+")["creatures"] for x in c["abilities"]}
        self.assertEqual(mp[(1001, 5001)]["trigger"]["kind"], "unknown")  # creature 900 is not the Mender
        self.assertEqual(mp[(900, 5001)]["trigger"]["kind"], "timer")
        self.assertIn("mythic+", sr.render_spec_md(self.spec("normal")))

    def test_merge_keeps_review(self):
        old = self.spec("mythic+")
        for c in old["creatures"]:
            for x in c["abilities"]:
                if (c["id"], x["spell"]) == (900, 5001):
                    x.update(confirmed=True, edited=True, note="checked against a video",
                             trigger={"kind": "timer", "first": [2, 4], "repeat": [9, 11], "target": "victim"})
                if (c["id"], x["spell"]) == (1002, 5003):
                    x.update(confirmed=False)
        old["creatures"][0]["abilities"].append({"spell": 4242, "confirmed": True, "note": "gone"})
        new = sr.merge_spec(self.spec("mythic+"), json.loads(json.dumps(old)))
        a = {(c["id"], x["spell"]): x for c in new["creatures"] for x in c["abilities"]}
        self.assertEqual(a[(900, 5001)]["trigger"]["first"], [2, 4])
        self.assertTrue(a[(900, 5001)]["confirmed"])
        self.assertEqual(a[(900, 5001)]["note"], "checked against a video")
        self.assertIs(a[(1002, 5003)]["confirmed"], False)
        self.assertEqual([o["spell"] for o in new["orphaned"]], [4242])
        self.assertIsNone(a[(901, 5003)]["confirmed"])

    def test_drafts(self):
        sp = self.spec("mythic+")
        for c in sp["creatures"]:
            for x in c["abilities"]:
                key = (c["id"], x["spell"])
                if key == (900, 5001):
                    x["confirmed"] = True                          # n 8: drafted, timer
                if key == (901, 5003):
                    x["confirmed"] = True                          # n 1 < 5: skipped
                if key == (1003, 6001):
                    x.update(confirmed=True, edited=True, trigger={"kind": "aggro", "target": "victim"})
                if key == (1002, 5003):
                    x.update(confirmed=True, edited=True,
                             trigger={"kind": "health_pct", "hp_max": 30, "repeat": None, "target": "self"})
        sql, skipped = sr.render_drafts(sp, 5)
        rows = [line for line in sql.splitlines() if line.startswith("(")]
        self.assertEqual(len(rows), 2)
        self.assertIn("(900,0,0,0,'8',0,0,100,0,3000,3000,10000,10000,0,11,5001,0,0,6,0,", rows[0])
        self.assertIn("'Caster - In Combat - Cast ''", rows[0])
        self.assertIn("n 8 casts/2 units", rows[0])
        self.assertIn("(1002,0,0,0,'8',2,0,100,1,0,30,0,0,0,11,5003,0,0,1,0,", rows[1])
        self.assertTrue(rows[-1].endswith(";"))
        self.assertIn("WHERE `entry` IN (900,1002) AND `ScriptName`='';", sql)
        self.assertIn("DELETE FROM `smart_scripts` WHERE `entryorguid` IN (900,1002) AND `source_type`=0;", sql)
        self.assertIn("-- 901 Bomber: 5003  - n 1 < 5 casts; trigger death", skipped)
        self.assertIn("ScriptName boss_big (C++ script", skipped)
        self.assertIn("- unreviewed;", skipped)
        self.assertTrue(all(line.startswith("--") for line in skipped.splitlines()))
        sp["creatures"] = [c for c in sp["creatures"] if c["id"] == 1001]
        empty, _ = sr.render_drafts(sp, 5)
        self.assertIn("-- no reviewed ability to draft", empty)

    def test_smart_row_mapping(self):
        c = {"id": 5, "name": "M"}
        base = {"spell": 77, "name": "S", "sources": ["mdt"], "logs": {"casts": 9, "units": 3}}
        row, _ = sr.smart_row(c, dict(base, trigger={"kind": "timer", "first": [1.5, 4], "repeat": None,
                                                    "target": "victim"}), 3, "normal")
        self.assertTrue(row.startswith("(5,0,3,0,'1',0,0,100,1,1500,4000,0,0,0,11,77,0,0,2,0,"))
        row, _ = sr.smart_row(c, dict(base, cast_flags=2, difficulties="1,2",
                                      trigger={"kind": "death", "target": "ally"}), 0, "normal")
        self.assertTrue(row.startswith("(5,0,0,0,'1,2',6,0,100,0,0,0,0,0,0,11,77,2,0,26,40,"))
        self.assertEqual(sr.smart_row(c, dict(base, trigger={"kind": "unknown", "target": "victim"}), 0, "normal"),
                         (None, "trigger unknown has no SmartAI event"))


class NotesTest(unittest.TestCase):
    def creatures(self):
        d = sr.mdt_dungeon(MDT, "TestDen")
        facts = sr.db2_facts(None, {5001, 5003}, rows=db2_rows())
        facts[5001]["name"], facts[5003]["name"] = "Earth Bolt", "Bone Spike"
        return sr.assemble(d, sr.parse_littlewigs(LW_TRASH, "Trash.lua"), [], facts)

    def test_video_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "run" / "speech.json"
            p.parent.mkdir()
            p.write_text(json.dumps({"start": 39, "segments": [
                {"start": 1.0, "text": "pull the menders first"},
                {"start": 5.0, "text": "kick that earth bolt now"},
                {"start": 200.0, "text": "another earth bolt"},
                {"start": 210.0, "text": "the Brute's bone spikes, dodge them"},
                {"start": 220.0, "text": "nothing about anything"}]}))
            blocks = sr.speech_blocks(p)
        self.assertEqual(blocks[0], ("video run", 40.0, "pull the menders first"))
        notes = sr.match_notes(blocks, self.creatures())
        got = [(n["creature"], n["spell"], n["at"], n["response"]) for n in notes]
        self.assertEqual(got, [(1001, 5001, 44.0, ["interrupt"]),     # the Mender named 4 s earlier
                               (1001, 5001, 239.0, []),               # only the Mender has it
                               (1002, 5003, 249.0, ["avoid"])])

    def test_guide_blocks_and_attach(self):
        html = ('<h2>Elite Enemies</h2><h3>Brute</h3><ul><li><p><strong><a href="https://www.wowhead.com/'
                'spell=5004">Gash</a></strong></p> <p>A bleed; dispel it.</p></li></ul>'
                '<p>Interrupt <a href="x?spell=5001">Earth&nbsp;Bolt</a> always.</p><script>spell=5003</script>')
        blocks = sr.guide_blocks(html, "guide g")
        self.assertEqual([b[2] for b in blocks], ["Elite Enemies", "Brute", "Gash [spell 5004] A bleed; dispel it.",
                                                  "Interrupt Earth Bolt [spell 5001] always."])
        md = "## Brute\n\n- [Gash](https://www.wowhead.com/spell=5004) bleeds; dispel it\n- tank it\n"
        self.assertEqual([b[2] for b in sr.guide_blocks(md, "g")], ["Brute", "Gash [spell 5004] bleeds; dispel it",
                                                                     "tank it"])
        cs = self.creatures()
        notes = sr.match_notes(blocks, cs)
        self.assertEqual([(n["creature"], n["spell"], n["response"]) for n in notes],
                         [(1002, 5004, ["dispel"]), (1001, 5001, ["interrupt"])])
        spec = {"creatures": [{"id": c["id"], "abilities": [{"spell": a["spell"]} for a in c["abilities"]]}
                              for c in cs]}
        sr.attach_notes(spec, notes)
        a = {(c["id"], x["spell"]): x for c in spec["creatures"] for x in c["abilities"]}
        self.assertEqual(a[(1002, 5004)]["player_response"], ["dispel"])
        self.assertEqual(a[(1001, 5002)]["notes_sources"], [])

    def test_guide_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            url = "https://example.invalid/guide"
            with self.assertRaises(sr.ReconError):
                sr.guide_page(url, tmp, offline=True)
            p = Path(tmp) / ("%s.html.gz" % __import__("hashlib").sha256(url.encode()).hexdigest()[:40])
            p.write_bytes(gzip.compress(b"<p>cached</p>"))
            self.assertEqual(sr.guide_page(url, tmp), "<p>cached</p>")

    def test_sectioned_guide(self):
        # A tabbed guide as tools/lib/pageload.py stores it: the page outside the panes, then one section per pane.
        self.assertEqual([n for n, _ in pl.split_sections(SECTIONED_GUIDE)],
                         ["", "Mythic+ Strategy", "Dungeon Journal / Brute", "Dungeon Journal / Brute / Abilities",
                          "Comments (2)"])
        blocks = sr.guide_blocks(SECTIONED_GUIDE, "guide g")
        self.assertFalse([b for b in blocks if "Comments" in b[0]])          # user comments: skipped by default
        with_comments = sr.match_notes(sr.guide_blocks(SECTIONED_GUIDE, "guide g", comments=True), self.creatures())
        self.assertEqual([(n["creature"], n["spell"]) for n in with_comments if "Comments" in n["source"]],
                         [(1001, 5001), (1002, 5003)])
        tab = "guide g [Mythic+ Strategy]"
        self.assertEqual(blocks[:4], [("guide g", None, "Den of Nalorakk Overview"), ("guide g", None, "Site menu"),
                                      (tab, None, "Mythic+ Strategy"),
                                      (tab, None, "Interrupt Earth Bolt [spell 5001] always.")])
        notes = sr.match_notes(blocks, self.creatures())
        self.assertEqual([(n["creature"], n["spell"], n["source"], n["response"]) for n in notes],
                         [(1001, 5001, "guide g [Mythic+ Strategy]", ["interrupt"]),
                          (1002, 5003, "guide g [Dungeon Journal / Brute]", ["avoid"]),
                          (1002, 5004, "guide g [Dungeon Journal / Brute / Abilities]", ["dispel"])])
        self.assertIsNone(pl.split_sections("<p>a plain page</p>"))
        named = [("", "<p>x</p>"), ("A & B -- C", "<p>y</p>")]
        self.assertEqual(pl.split_sections(pl.sections_html(named)), [("", "<p>x</p>"), ("A & B - - C", "<p>y</p>")])

    def test_guide_page_through_the_loader(self):
        url = "https://example.invalid/tabbed"
        tabbed = pl.Page(url, 200, "Tabbed", "<html>dom</html>",
                         [("", "<p>outside</p>"), ("Overview", "<p>Earth Bolt: interrupt it.</p>")])
        with tempfile.TemporaryDirectory() as tmp:
            fake = FakeLoader({url: tabbed})
            body = sr.guide_page(url, tmp, loader=fake)
            self.assertEqual(fake.calls, [(url, True)])
            self.assertEqual(pl.split_sections(body), tabbed.sections)
            self.assertEqual(sr.guide_page(url, tmp, loader=fake), body)          # cached: no second load
            self.assertEqual(len(fake.calls), 1)
            sr.guide_page(url, tmp, refresh=True, loader=fake)
            self.assertEqual(len(fake.calls), 2)
            plain = "https://example.invalid/plain"                                 # no tabs: the rendered DOM
            dom = FakeLoader({plain: pl.Page(plain, 200, "P", "<p>dom</p>")})
            self.assertEqual(sr.guide_page(plain, tmp, loader=dom), "<p>dom</p>")
            for kind, detail in (("challenge", 'a bot challenge to the headless browser (title "Just a moment...")'),
                                 ("refused", "refused the headless browser (HTTP 403, CloudFront 'Request blocked')")):
                bad = "https://example.invalid/%s" % kind
                with self.assertRaises(sr.ReconError) as cm:
                    sr.guide_page(bad, tmp, loader=FakeLoader({bad: pl.PageError(kind, bad, detail)}))
                self.assertIn("--headed", str(cm.exception))
                self.assertIn("--guide-html FILE", str(cm.exception))
                self.assertFalse((Path(tmp) / ("%s.html.gz" % __import__("hashlib").sha256(
                    bad.encode()).hexdigest()[:40])).exists())

    def test_wowhead_page_through_the_loader(self):
        page = pl.Page("https://www.wowhead.com/npc=1001/mender", 200, "Mender", "<html>Listview</html>")
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(sr.wowhead_page(tmp, 1001, loader=FakeLoader({})))       # no fetch: cache only
            fake = FakeLoader({"https://www.wowhead.com/npc=1001": page,
                               "https://www.wowhead.com/npc=1002": pl.Page("x", 404, "Not found", "")})
            self.assertEqual(sr.wowhead_page(tmp, 1001, fetch=True, loader=fake), "<html>Listview</html>")
            self.assertEqual(sr.wowhead_page(tmp, 1002, fetch=True, loader=fake), "")
            self.assertEqual(sr.wowhead_page(tmp, 1001, loader=FakeLoader({})), "<html>Listview</html>")


class FakeBrowser:
    def __init__(self):
        self.calls = []

    def load(self, url, tabs=False):
        self.calls.append((url, tabs))
        return pl.Page(url, 200, "Rendered", "<p>dom</p>", [("", "<p>x</p>")] if tabs else [], via="firefox")


class LoaderOrderTest(unittest.TestCase):
    """pageload.Loader: the plain fetch first, Firefox only for what the fetch cannot read."""

    def loader(self, answers, browser_only=False):
        self.browser, self.fetched = FakeBrowser(), []

        def fetch(url):
            self.fetched.append(url)
            return answers[url]
        return pl.Loader(browser_only=browser_only, pace=0, fetch=fetch, browser=lambda: self.browser,
                         log=lambda msg: None)

    def test_order(self):
        cf = (403, "u", {"server": "cloudflare"}, "<html><head><title>Just a moment...</title></head></html>")
        wh = (403, "u", {"server": "CloudFront"}, PageloadTest.CLOUDFRONT)
        tabbed = (200, "u", {}, '<title>Guide</title><script>WH.markup.printHtml("[tabs name=\\"a\\"][tab name=\\"B\\"]'
                                '[/tab][/tabs]")</script>')
        ld = self.loader({"plain": (200, "https://x/plain", {}, "<title>Plain</title><p>ok</p>"),
                          "gone": (404, "gone", {}, "nope"), "cf": cf, "wh": wh, "tabbed": tabbed})
        page = ld.load("plain")
        self.assertEqual((page.via, page.title, page.url), ("fetch", "Plain", "https://x/plain"))
        self.assertEqual(page.html, "<title>Plain</title><p>ok</p>")
        self.assertTrue(ld.load("gone").missing)
        self.assertEqual(ld.load("tabbed").via, "fetch")                     # tabs not asked: the plain page
        self.assertEqual(self.browser.calls, [])
        for url in ("cf", "wh"):
            self.assertEqual(ld.load(url).via, "firefox")                    # a challenge / a refusal: Firefox
        self.assertEqual(ld.load("tabbed", tabs=True).sections, [("", "<p>x</p>")])   # panes a browser renders
        self.assertEqual(self.browser.calls, [("cf", False), ("wh", False), ("tabbed", True)])
        forced = self.loader({}, browser_only=True)
        self.assertEqual(forced.load("plain").via, "firefox")
        self.assertEqual(self.fetched, [])                                   # --browser skips the fetch


class PageloadTest(unittest.TestCase):
    """tools/lib/pageload.py's classification, without a browser."""

    CLOUDFRONT = ('<html><head><title>ERROR: The request could not be satisfied</title></head><body><h1>403 ERROR'
                  '</h1>Request blocked.<pre>Generated by cloudfront (CloudFront)</pre></body></html>')

    def test_challenge(self):
        self.assertIn("Just a moment", pl.challenge_marker(403, "Just a moment...", "<html></html>"))
        self.assertIn("cf_chl_opt", pl.challenge_marker(503, "", "<script>window._cf_chl_opt={}</script>"))
        self.assertEqual(pl.challenge_marker(202, "", "", {"x-amzn-waf-action": "challenge"}), "AWS WAF challenge")
        big = "<p>guide</p>" * 5000 + '<script src="https://challenges.cloudflare.com/turnstile/v0/api.js"></script>'
        self.assertIsNone(pl.challenge_marker(200, "Den of Nalorakk Guide", big))   # a widget on a normal page
        self.assertIsNone(pl.challenge_marker(403, "ERROR: The request could not be satisfied", self.CLOUDFRONT))

    def test_refusal(self):
        self.assertEqual(pl.refusal(403, "ERROR: The request could not be satisfied", self.CLOUDFRONT),
                         "HTTP 403, CloudFront 'Request blocked': ERROR: The request could not be satisfied")
        self.assertIsNone(pl.refusal(404, "Not found", ""))
        self.assertIsNone(pl.refusal(200, "ok", "<p>ok</p>"))
        self.assertEqual(pl.refusal(500, "", "", {"server": "cloudflare"}), "HTTP 500, Cloudflare")
        e = pl.PageError("refused", "u", "d")
        self.assertIn("--headed", e.hint)
        self.assertEqual(pl.PageError("unreachable", "u", "d").hint, "")


BW_RAID = '''
local mod, CL = BigWigs:NewBoss("Test Sentinels", 3004, 2874)
if not mod then return end
mod:RegisterEnableMob(258557, 258556) -- Breath of Test, Blood of Test
mod:SetEncounterID(3445)
local stasisCD = 46
local timers = {
	[1295397] = {  -- Restless
		[1] = { [40] = 71 },
		[2] = { [40] = 40 },
	},
}
mod:SetAuraData({
	{1296880, soundOnApplied = "warning", difficulty = "mythic"}, -- Shifting Protovenom
})
function mod:OnEncounterStart()
	self:Bar(1284588, stasisCD, CL.count:format(1)) -- Vitriolic Stasis
	self:Bar(1296878, 36, "x")
end
'''

DBM_RAID = '''
local mod	= DBM:NewMod(2874, "DBM-Raids-Test", 1, 1320)
mod:SetCreatureID(258558, 258557)--Blood, Breath
mod:SetEncounterID(3445)
mod:SetZone(3004)
mod:RegisterCombat("combat")
local timerStasisCD = mod:NewCDCountTimer(20.5, 1284588, nil, nil, nil, 3)
local timerProtoCD = mod:NewCDCountTimer(20.5, 1296878, nil, nil, nil, 3)--Mythic Only
local warnSlam = mod:NewCountAnnounce(1284458, 2)
'''

EXBOSS = '''-- Auto-generated.
local EncounterData = {
    meta = { schema = "v2" },
    maps = {
        [3004] = {
            mapID = 3004, mapName = "\xe7\x83\x88", category = "\xe5\x9b\xa2\xe6\x9c\xac",
            bosses = {
                [3445] = {
                    encounterID = 3445, bossName = "x", journalEncounterID = 2874,
                    events = {
                        [10] = { eventID = 10, eventName = "a", spellID = 1284458, castType = "begincast",
                                 castDuration = 1.5, channelDuration = nil, firstSeenSec = 12, cdSeriesSec = 30,
                                 severity = 2 },
                        [11] = { eventID = 11, eventName = "b", spellID = 1284588, castType = "channel",
                                 castDuration = nil, channelDuration = 30, firstSeenSec = nil, cdSeriesSec = nil,
                                 severity = 1 },
                    },
                },
            },
        },
    },
}
return EncounterData
'''


def journal_rows():
    def sec(i, parent, typ, spell, mask, title="s", enc=2874):
        return {"ID": i, "JournalEncounterID": enc, "Title": title, "ParentSectionID": parent, "Type": typ,
                "SpellID": spell, "DifficultyMask": mask}

    return {"instances": [{"ID": 1320, "Name": "Test Abyss", "MapID": 3004}],
            "encounters": [{"ID": 2874, "Name": "Test Sentinels", "JournalInstanceID": 1320,
                            "DungeonEncounterID": 3445, "OrderIndex": 2},
                           {"ID": 2888, "Name": "First Boss", "JournalInstanceID": 1320,
                            "DungeonEncounterID": 3470, "OrderIndex": 1}],
            "sections": [sec(1, 0, 1, 0, -1, "Breath of Test"), sec(2, 1, 2, 1284458, -1),
                         sec(3, 0, 2, 1284588, -1), sec(4, 0, 1, 0, 0, "Mythic Add"),
                         sec(5, 4, 2, 1296878, -1), sec(6, 0, 2, 1284207, 0), sec(7, 0, 2, 555, -1, enc=2888)],
            "xdiff": [{"section": 4, "difficulty": 16}, {"section": 6, "difficulty": 15},
                      {"section": 6, "difficulty": 16}, {"section": 6, "difficulty": 220}]}


class RaidTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addons = Path(self.tmp.name)
        (self.addons / "MythicDungeonTools" / "Midnight").mkdir(parents=True)
        (self.addons / "BigWigs_TestAbyss").mkdir()
        (self.addons / "BigWigs_TestAbyss" / "Sentinels.lua").write_text(BW_RAID)
        (self.addons / "BigWigs_TestAbyss" / "!Options.lua").write_text("-- options")
        (self.addons / "DBM-Raids-Test" / "TestAbyss").mkdir(parents=True)
        (self.addons / "DBM-Raids-Test" / "TestAbyss" / "Sentinels.lua").write_text(DBM_RAID)
        (self.addons / "EXBossData").mkdir()
        (self.addons / "EXBossData" / "EncounterData.lua").write_text(EXBOSS)

    def tearDown(self):
        self.tmp.cleanup()

    def test_bigwigs_raid_module(self):
        info = sr.parse_boss_mod(BW_RAID, "Sentinels.lua")
        self.assertEqual((info["kind"], info["map"], info["journal"], info["encounter"]), ("bigwigs", 3004, 2874, 3445))
        self.assertEqual(info["creatures"], [(258557, "Breath of Test"), (258556, "Blood of Test")])
        e = sr.parse_littlewigs(BW_RAID, "Sentinels.lua")
        bars = {(x["spell"], x["seconds"]) for x in e if x["kind"].startswith("timer:")}
        self.assertEqual(bars, {(1284588, 46.0), (1296878, 36.0)})      # a local number resolves
        self.assertEqual([x["difficulty"] for x in e if x["spell"] == 1296880], ["mythic"])
        gaps = [x["note"] for x in e if x["kind"].startswith("gap:")]
        self.assertIn("stage 1: next 71s after a 40s bar", gaps)
        self.assertIsNone(sr.parse_boss_mod("-- not a module", "!Options.lua"))

    def test_dbm_raid_module(self):
        info = sr.parse_boss_mod(DBM_RAID, "Sentinels.lua")
        self.assertEqual((info["kind"], info["map"], info["journal"], info["encounter"]), ("dbm", 3004, 2874, 3445))
        self.assertEqual(info["creatures"], [(258558, "Blood"), (258557, "Breath")])
        e = sr.parse_dbm(DBM_RAID, "Sentinels.lua")
        diff = {x["spell"]: x["difficulty"] for x in e}
        self.assertEqual((diff[1296878], diff[1284588]), ("mythic", None))

    def test_exboss_block(self):
        got = sr.exboss_parse(EXBOSS)[3004]["bosses"][3445]
        self.assertEqual(got["journal"], 2874)
        self.assertEqual([(e["spell"], e["cast_type"], e["cast_s"], e["channel_s"], e["first_s"], e["cd_s"],
                           e["severity"]) for e in got["events"]],
                         [(1284458, "begincast", 1.5, None, 12, 30, 2), (1284588, "channel", None, 30, None, None, 1)])
        self.assertEqual(sr.load_exboss(self.addons, 3004)[3445]["events"][0]["spell"], 1284458)
        self.assertEqual(sr.load_exboss(self.addons, 1), {})

    def test_journal_difficulty(self):
        raid = sr.raid_from_rows(journal_rows(), 3004)
        self.assertEqual([e["id"] for e in raid["encounters"]], [3470, 3445])       # journal order
        sp = raid["encounters"][1]["spells"]
        self.assertEqual(sp[1284458]["label"], "all")
        self.assertEqual(sp[1296878]["label"], "Mythic only")                      # limited by its parent section
        self.assertEqual(sp[1296878]["creature_section"], "Mythic Add")
        self.assertEqual(sp[1284207]["label"], "Heroic/Mythic")                    # id 220 is no raid difficulty
        self.assertEqual(sp[1284458]["creature_section"], "Breath of Test")
        self.assertIsNone(sr.raid_from_rows({"instances": [], "encounters": [], "sections": [], "xdiff": []}, 1))

    def test_discovery_without_mdt(self):
        with self.assertRaises(sr.ReconError):
            sr.find_mdt(self.addons, "Test Abyss")
        raid = sr.discover_raid(self.addons, None, 3004, rows=journal_rows())
        enc = {e["id"]: e for e in raid["encounters"]}[3445]
        self.assertEqual([(c["id"], c["kinds"]) for c in enc["creatures"]],
                         [(258558, ["dbm"]), (258557, ["dbm", "bigwigs"]), (258556, ["bigwigs"])])
        self.assertEqual({e["source"] for e in enc["entries"]}, {"bigwigs", "dbm"})
        narrowed = sr.discover_raid(self.addons, None, 3004, encounter=3445, rows=journal_rows())
        self.assertEqual([e["id"] for e in narrowed["encounters"]], [3445])
        with self.assertRaisesRegex(sr.ReconError, "no encounter 1"):
            sr.discover_raid(self.addons, None, 3004, encounter=1, rows=journal_rows())

    def test_mismatch_and_assemble(self):
        raid = sr.discover_raid(self.addons, None, 3004, encounter=3445, rows=journal_rows())
        tsv = ("entry\tname\tAIName\tScriptName\tss_id\tevent_type\taction_type\taction_param1\tspawns\n"
               "258556\tHousehold Attendant\tNULL\t\tNULL\tNULL\tNULL\tNULL\t14\n"
               "258557\tBreath of Test\tNULL\t\tNULL\tNULL\tNULL\tNULL\t1\n"
               "258558\tBlood of Test\tNULL\t\tNULL\tNULL\tNULL\tNULL\t0\n")
        world = sr.parse_world(tsv)
        self.assertEqual(world[258556]["spawns"], 14)
        text = "\n".join(sr.raid_mismatches(raid, world, 3004))
        self.assertIn("only BigWigs: 258556; only DBM: 258558", text)
        self.assertIn("BigWigs names creature 258556 'Blood of Test'; our DB has 'Household Attendant' with 14 spawns",
                      text)
        self.assertIn("creature 258558 'Blood of Test' has no spawn on map 3004", text)
        self.assertNotIn("258557 'Breath of Test'", text)
        d = sr.raid_dungeon(raid, world)
        entries = raid["encounters"][0]["entries"]
        lw = [e for e in entries if e["source"] == "bigwigs"]
        dbm = [e for e in entries if e["source"] == "dbm"]
        cs = {c["id"]: c for c in sr.assemble(d, lw, dbm, {})}
        slam = {a["spell"]: a for a in cs[258557]["abilities"]}[1284458]       # the Breath section's spell
        self.assertEqual(slam["sources"], ["journal", "exboss", "dbm"])
        self.assertEqual(slam["exboss"][0]["cd_s"], 30)
        stasis = {a["spell"]: a for a in cs[258558]["abilities"]}[1284588]     # no creature section: the first one
        self.assertIn("littlewigs Bar 46s", stasis["addon_timers"])
        self.assertEqual(stasis["journal"]["label"], "all")
        proto = {a["spell"]: a for a in cs[258558]["abilities"]}[1296878]
        self.assertEqual(proto["journal"]["label"], "Mythic only")
        self.assertEqual(proto["addon_difficulty"], ["mythic"])
        self.assertEqual(cs[258558]["encounter"], 3445)
        sources = sr.sources_report(list(cs.values()), world)
        self.assertIn("Mythic only", sources)
        self.assertIn("channel 30s", sources)

    def test_difficulty_by_instance_type(self):
        self.assertEqual([sr.wcl_difficulty(True, d) for d in ("lfr", "normal", "heroic", "mythic")],
                         [(1,), (3,), (4,), (5,)])
        self.assertEqual([sr.game_difficulty(True, d) for d in ("lfr", "normal", "heroic", "mythic")],
                         ["17", "14", "15", "16"])
        self.assertEqual(sr.wcl_difficulty(False, "normal"), (1,))           # a dungeon keeps its codes (short names in)
        self.assertEqual(sr.game_difficulty(False, "mythic+"), "8")
        with self.assertRaisesRegex(sr.ReconError, "lfr does not exist for a dungeon"):
            sr.wcl_difficulty(False, "lfr")
        with self.assertRaisesRegex(sr.ReconError, "mythic\\+ does not exist for a raid"):
            sr.game_difficulty(True, "mythic+")

    def test_difficulty_vocabulary_and_dungeon_mythic_code(self):
        # a dungeon encounter's fights carry fight.difficulty 10 (Mythic and Mythic+), never 23: one map for every tool
        self.assertEqual(sr.wcl_difficulty(False, "mythic"), (10,))
        self.assertEqual(sr.wcl_difficulty(False, "mythic+"), (10,))
        self.assertEqual(sr.game_difficulty(False, "mythic"), "23")
        for word, short in (("raid-finder", "lfr"), ("raid finder", "lfr"), ("lfr", "lfr"), ("dungeon-mythic-plus", "mythic+"),
                            ("dungeon mythic+", "mythic+"), ("mythic+", "mythic+"), ("dungeon-mythic", "mythic"),
                            ("dungeon-normal", "normal"), ("raid-heroic", "heroic"), ("raid mythic", "mythic"), ("m+", "mythic+")):
            self.assertEqual(sr.short_difficulty(word), short, word)
        self.assertEqual(sr.wcl_difficulty(False, "dungeon-heroic"), (2,))
        for bare in ("normal", "heroic", "mythic"):
            with self.assertRaisesRegex(sr.ReconError, "ambiguous difficulty '%s': say raid-%s or dungeon-%s" % ((bare,) * 3)):
                sr.short_difficulty(bare)
        with self.assertRaisesRegex(sr.ReconError, "is unknown"):
            sr.short_difficulty("easy")
        with self.assertRaisesRegex(sr.ReconError, "dungeon-normal does not exist for a raid"):
            sr.wcl_difficulty(True, "dungeon-normal")

    def test_raid_kills_and_fight_start(self):
        ranks = {"worldData": {"encounter": {"fightRankings": {"rankings": [
            {"report": {"code": c, "fightID": i}} for i, c in enumerate("AABCDEFGH", 1)]}}}}
        t = FakeTransport([("fightRankings(difficulty: 3, page: 1)", ranks)])
        env = Path(self.tmp.name) / "wcl.env"
        env.write_text("WCL_ID=a\nWCL_SECRET=b\n")
        w = sr.Wcl(Path(self.tmp.name) / "cache", env_file=env, transport=t)
        self.assertEqual(len(sr.wcl_raid_kills(w, 3470, 3, 20)), 8)                # distinct reports only
        picks = sr.wcl_raid_kills(w, 3470, 3, 3)
        self.assertEqual(len(picks), 3)
        self.assertEqual(len({c for c, _ in picks}), 3)
        rep = fake_report()
        for f in rep["meta"]["fights"]:
            f["startTime"] = 1000
        by_unit = {a["unit"]: a for a in sr.cast_attempts(rep, from_fight=True)}
        plain = {a["unit"]: a for a in sr.cast_attempts(rep)}
        self.assertEqual(set(by_unit), set(plain))
        for u, a in by_unit.items():
            self.assertEqual(a["t"], a["ts"] - 1000)                               # from the fight's start
        raid_stats = sr.summarize(list(by_unit.values()))
        st = dict(raid_stats[0], encounter=3470)
        self.assertIn("3470", sr.timing_report([st], {}, "normal"))

    def trash_wcl(self, answers):
        env = Path(self.tmp.name) / "wcl.env"
        env.write_text("WCL_ID=a\nWCL_SECRET=b\n")
        return sr.Wcl(Path(self.tmp.name) / "cache", env_file=env, transport=FakeTransport(answers))

    def trash_fights_answer(self, q):
        z = {"id": 3004}
        reps = {"A": [{"id": 1, "encounterID": 0, "difficulty": None, "gameZone": z},      # trash, no difficulty
                      {"id": 2, "encounterID": 3470, "difficulty": 3, "gameZone": z},
                      {"id": 3, "encounterID": 0, "difficulty": 3, "gameZone": z},
                      {"id": 4, "encounterID": 0, "difficulty": None, "gameZone": {"id": 1}}],  # another map
                "B": [{"id": 1, "encounterID": 0, "difficulty": None, "gameZone": z},
                      {"id": 2, "encounterID": 3470, "difficulty": 3, "gameZone": z},
                      {"id": 3, "encounterID": 3445, "difficulty": 4, "gameZone": z}],        # two difficulties
                "C": [{"id": 1, "encounterID": 0, "difficulty": 4, "gameZone": z},           # Heroic trash
                      {"id": 2, "encounterID": 3470, "difficulty": 4, "gameZone": z}]}
        code = q.split('report(code: "')[1].split('"')[0]
        return {"reportData": {"report": {"fights": reps[code]}}}

    def test_trash_fights_take_the_difficulty_from_the_boss_fights(self):
        w = self.trash_wcl([("fights { id encounterID", self.trash_fights_answer)])
        self.assertEqual(sr.wcl_trash_fights(w, "A", 3004, (3,)), [1, 3])
        self.assertEqual(sr.wcl_trash_fights(w, "B", 3004, (3,)), [])      # boss fights carry two difficulties
        self.assertEqual(sr.wcl_trash_fights(w, "C", 3004, (3,)), [])
        self.assertEqual(sr.wcl_trash_fights(w, "C", 3004, (4,)), [1])

    def test_raid_trash_logs_per_pull_and_guard(self):
        ranks = lambda q: {"worldData": {"encounter": {"fightRankings": {"rankings": [  # noqa: E731
            {"report": {"code": c, "fightID": 2}} for c in ("A", "A", "C")]}}}}
        rep = fake_report()
        rep["meta"]["fights"] = [{"id": 1, "gameZone": {"id": 3004}}]

        def events(q):
            return {"reportData": {"report": {"events": {"data": [], "nextPageTimestamp": None}}}}

        w = self.trash_wcl([("fightRankings", ranks), ("fights { id encounterID", self.trash_fights_answer),
                            ("masterData", {"reportData": {"report": {"fights": rep["meta"]["fights"],
                                                                      "masterData": rep["meta"]["masterData"]}}}),
                            ("events(", events)])
        self.assertEqual(sr.wcl_raid_report_codes(w, 3470, 3), ["A", "C"])
        said = []
        got, picked = sr.raid_trash_logs(w, ["A", "C"], 3004, (3,), 5, echo=said.append)
        self.assertEqual(picked, [{"code": "A", "fights": [1, 3]}])         # C has no Normal trash
        self.assertEqual(got, [])
        stopped, none = sr.raid_trash_logs(w, ["A"], 3004, (3,), 5, guard=lambda: "limit", echo=said.append)
        self.assertEqual((stopped, none), ([], []))
        self.assertIn("stopping after 0 reports: limit", said)
        spread = sr.raid_trash_logs(w, list("AAAAAA"), 3004, (3,), 2)[1]
        self.assertEqual(len(spread), 2)

    def trash_world(self):
        tsv = ("entry\tname\tAIName\tScriptName\tss_id\tevent_type\taction_type\taction_param1\tspawns\n"
               "258557\tBreath of Test\tNULL\t\tNULL\tNULL\tNULL\tNULL\t1\n"
               "700\tVenom Juggernaut\tNULL\t\tNULL\tNULL\tNULL\tNULL\t35\n"
               "701\tStory Liadrin\tNULL\t\tNULL\tNULL\tNULL\tNULL\t1\n"
               "702\tScripted Add\tNULL\tboss_add\tNULL\tNULL\tNULL\tNULL\t4\n"
               "703\tOff Map Thing\tNULL\t\tNULL\tNULL\tNULL\tNULL\t0\n")
        return sr.parse_world(tsv)

    def trash_spec(self):
        raid = sr.discover_raid(self.addons, None, 3004, encounter=3445, rows=journal_rows())
        world = self.trash_world()
        seen = [{"creature": 704, "creature_name": "Log Only", "spell": 6100, "casts": 9, "units": 3, "fights": 3,
                 "first": sr.dist([2, 3, 4]), "repeat": sr.dist([10, 11, 12]), "targets": {"tank": 9},
                 "hp": sr._hp([]), "hp_first": sr._hp([]), "interrupted": 0.0, "once": 0.0,
                 "encounter": sr.TRASH},
                {"creature": 700, "creature_name": "Venom Juggernaut", "spell": 6001, "casts": 12, "units": 4,
                 "fights": 3, "first": sr.dist([5, 6, 7]), "repeat": sr.dist([20, 21, 22]), "targets": {"tank": 12},
                 "hp": sr._hp([]), "hp_first": sr._hp([]), "interrupted": 0.0, "once": 0.0,
                 "encounter": sr.TRASH}]
        boss_seen = dict(seen[0], creature=258557)
        self.assertEqual(sr.without_boss_trash(seen + [boss_seen, dict(boss_seen, encounter=3445)], {258557}),
                         seen + [dict(boss_seen, encounter=3445)])
        trash = sr.raid_trash_ids(world, {258557}, seen)
        d = sr.raid_dungeon(raid, world, trash)
        cs = sr.assemble(d, [], [], {}, {"normal": seen}, {701: []})
        return d, cs, world, trash

    def test_trash_creatures_in_sources_and_spec(self):
        d, cs, world, trash = self.trash_spec()
        # the map's spawned creatures without a ScriptName, plus the trash the logs show; not the boss
        self.assertEqual(trash, {700, 701, 704})
        by = {c["id"]: c for c in cs}
        self.assertEqual((by[700]["count"], by[700]["boss"], by[700]["name"]), (35, False, "Venom Juggernaut"))
        self.assertEqual([a["spell"] for a in by[700]["abilities"]], [6001])
        self.assertEqual(by[700]["abilities"][0]["logs"]["normal"]["casts"], 12)
        self.assertEqual(by[704]["abilities"][0]["sources"], ["wcl"])
        self.assertEqual(by[701]["abilities"], [])                          # a story NPC: nothing invented
        self.assertNotIn(702, by)                                           # ScriptName: not trash
        self.assertNotIn(703, by)                                           # no spawn on the map
        self.assertTrue(by[258557]["boss"])
        sp = sr.build_spec(d, 3004, cs, world, "normal", 5, {})
        flags = {c["id"]: c["trash"] for c in sp["creatures"]}
        self.assertEqual((flags[700], flags[701], flags[704], flags[258557]), (True, True, True, False))
        md = sr.render_spec_md(sp)
        self.assertIn("## 701 Story Liadrin - no SmartAI casts\n\nNo ability from any source", md)
        self.assertIn("| 6001 |", md)

    def test_raid_drafts_cover_trash_only(self):
        d, cs, world, _ = self.trash_spec()
        sp = sr.build_spec(d, 3004, cs, world, "normal", 5, {})
        for c in sp["creatures"]:
            for a in c["abilities"]:
                a["confirmed"] = True
        boss = next(c for c in sp["creatures"] if c["id"] == 258557)
        boss["abilities"].append({"spell": 1, "name": "Slam", "confirmed": True, "edited": True, "sources": ["journal"],
                                  "trigger": {"kind": "aggro", "target": "victim"}, "logs": None})
        for c in sp["creatures"]:
            if c["id"] == 704:
                c["script_name"] = "boss_add"
        sql, skipped = sr.render_drafts(sp, 5)
        rows = [line for line in sql.splitlines() if line.startswith("(")]
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0].startswith("(700,0,0,0,'14',0,0,100,"))        # a raid's Normal is difficulty 14
        self.assertIn("WHERE `entry` IN (700) AND `ScriptName`='';", sql)
        self.assertIn("-- 258557 Breath of Test: 1 Slam - raid boss encounter", skipped)
        self.assertIn("-- 704 Log Only: 6100", skipped)
        self.assertIn("ScriptName boss_add", skipped)


if __name__ == "__main__":
    unittest.main()
