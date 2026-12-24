"""Offline tests for tools/wcl-ref/wcl-ref: a fixture response cache, no network, no DB2, no game stack.

Run: uv run --quiet --with pytest --with click python -m pytest -q -p no:cacheprovider tools/wcl-ref/tests
"""
import os
import gzip
import hashlib
import importlib.machinery
import importlib.util
import json
import re
from pathlib import Path

import pytest

CLI = Path(__file__).resolve().parents[1] / "wcl-ref"


@pytest.fixture(scope="module")
def ref():
    loader = importlib.machinery.SourceFileLoader("wcl_ref_cli", str(CLI))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("wcl_ref_cli", loader))
    loader.exec_module(mod)
    return mod


def test_difficulty_tokens_and_stems(ref):
    assert ref.token("raid finder") == "raid-finder" and ref.token("dungeon mythic+") == "dungeon-mythic-plus"
    assert ref.parse_stem("3470-raid-finder-nekzali") == (3470, "raid-finder")
    assert ref.parse_stem("3470-raid-mythic-nekzali") == (3470, "raid-mythic")
    assert ref.parse_stem("1234-dungeon-mythic-plus-some-boss") == (1234, "dungeon-mythic-plus")
    assert ref.parse_stem("1234-dungeon-mythic-some-boss") == (1234, "dungeon-mythic")
    assert ref.slugify("Nek'zali the Soulcoiler") == "nekzali-the-soulcoiler"
    # the game's DifficultyID and Warcraft Logs' difficulty of each name
    assert [ref.DIFFICULTIES[n][:2] for n in ("raid-finder", "raid-normal", "raid-heroic", "raid-mythic")] == [(1, 17), (3, 14), (4, 15), (5, 16)]
    assert ref.DIFFICULTIES["dungeon-mythic-plus"][:2] == (10, 8)
    assert ref.DIFFICULTIES["dungeon-mythic"][:2] == (10, 23)


def test_roles(ref):
    assert {ref.role_of(s) for s in ref.TANKS} == {"tank"} and len(ref.TANKS) == 6
    assert {ref.role_of(s) for s in ref.HEALERS} == {"healer"} and len(ref.HEALERS) == 7
    assert ref.role_of("Warrior-Arms") == ref.role_of("Evoker-Augmentation") == "dps"


def test_cooldown_rule(ref):
    cd = {1: 120000, 2: 90000, 3: 59999, 11: 120000, 21: 120000, 22: 30000, 31: 60000, 32: 0}
    names = {1: "Own", 2: "Cat", 3: "Short", 10: "Twin", 11: "Twin", 20: "Mixed", 21: "Mixed", 22: "Mixed", 30: "Zero",
             31: "Zero", 32: "Zero", 40: "Alone"}
    c = ref.wcllib.Cooldowns.from_tables(cd, names)
    assert (c.ms(1), c.ms(2), c.ms(3)) == (120000, 90000, 59999)
    assert c.ms(10) == 120000        # no row; the spells named Twin that have a row all recover in 60 s or more
    assert c.ms(20) == 0             # no row; a spell named Mixed recovers in 30 s
    assert c.ms(30) == 0             # no row; a spell named Zero has a row of 0
    assert c.ms(40) == 0 and c.ms(99) == 0


class FakeCooldowns:
    names = {500: "Big Spell", 501: "Small Spell"}

    def ms(self, sid):
        return {500: 120000, 501: 10000}.get(sid, 0)


def entry(i, name, icon, total, ilvl=None, abilities=()):
    return dict(id=i, name=name, icon=icon, total=total, itemLevel=ilvl, abilities=[dict(guid=g, name=n) for g, n in abilities])


def test_players_of(ref):
    tables = dict(
        Healing=dict(totalTime=100000, entries=[entry(1, "Aa", "Priest-Holy", 5_000_000, 300), entry(9, "Pet", "Pet", 7)]),
        DamageDone=dict(totalTime=100000, entries=[entry(2, "Bb", "Warrior-Arms", 20_000_000, 310), entry(1, "Aa", "Priest-Holy", 100_000)]),
        DamageTaken=dict(totalTime=100000, entries=[entry(3, "Cc", "Warrior-Protection", 3_000_000, 305)]),
        Casts=dict(totalTime=100000, entries=[]))
    events = [dict(type="cast", sourceID=2, abilityGameID=500, timestamp=1000), dict(type="cast", sourceID=2, abilityGameID=500, timestamp=61000),
              dict(type="cast", sourceID=2, abilityGameID=500, timestamp=61017),   # the same cast logged again on its caster, 17 ms later: once
              dict(type="cast", sourceID=2, abilityGameID=501, timestamp=3), dict(type="begincast", sourceID=2, abilityGameID=500, timestamp=4),
              dict(type="cast", sourceID=9, abilityGameID=500, timestamp=5), dict(type="cast", sourceID=1, abilityGameID=777, timestamp=6)]
    d = dict(tables=tables, cast_events=events, actors=[dict(id=1), dict(id=2), dict(id=3)])
    dur, rows = ref.players_of(d, FakeCooldowns())
    assert dur == 100.0
    assert [r["name"] for r in rows] == ["Warrior-Arms 1", "Priest-Holy 1", "Warrior-Protection 1"]                     # by damage done, labelled by spec; the pet is no player
    bb = rows[0]
    assert (bb["spec"], bb["role"], bb["item_level"]) == ("Warrior-Arms", "dps", 310)
    assert bb["damage_done"] == dict(amount=20_000_000, per_s=200_000.0)
    assert bb["healing_done"]["amount"] == 0
    # only `cast` events of a spell with a 60 s+ cooldown count: two of 500, none of 501 (10 s)
    assert bb["cooldown_casts"] == {"500": dict(name="Big Spell", n=2, cooldown_s=120.0)}
    assert (rows[1]["role"], rows[1]["healing_done"]["per_s"], rows[1]["cooldown_casts"]) == ("healer", 50_000.0, {})
    assert (rows[2]["role"], rows[2]["damage_taken"]["per_s"]) == ("tank", 30_000.0)


def put(cache, query, data):
    cache.mkdir(parents=True, exist_ok=True)
    p = cache / (hashlib.sha256(query.encode()).hexdigest()[:40] + ".json.gz")
    p.write_bytes(gzip.compress(json.dumps({"query": query, "fetched": 1, "data": data}).encode()))


def test_pick_rule(ref, tmp_path):
    cache = tmp_path / "warcraftlogs"
    rankings = [dict(size=10, report=dict(code="SMALL", fightID=1)),
                dict(size=25, report=dict(code="WIPED", fightID=5)),
                dict(size=25, report=dict(code="CLEAN", fightID=3))]
    put(cache, ref.q_rankings(3470, 1), {"worldData": {"encounter": {"characterRankings": {"rankings": rankings}}}})
    fights = {"WIPED": [dict(id=4, encounterID=3470, difficulty=1, kill=False, startTime=0, endTime=1),
                        dict(id=5, encounterID=3470, difficulty=1, kill=True, startTime=0, endTime=1)],
              "CLEAN": [dict(id=2, encounterID=3470, difficulty=3, kill=False, startTime=0, endTime=1),   # another difficulty
                        dict(id=3, encounterID=3470, difficulty=1, kill=True, startTime=0, endTime=1)]}
    for code, fs in fights.items():
        put(cache, ref.q_fights(code), {"reportData": {"report": {"fights": fs}}})
    w = ref.Wcl(cache, offline=True)
    # the size-10 ranking is skipped, the report with a wipe before its kill is skipped, the clean one is the reference
    assert ref.pick(w, 3470, 1, 25) == ("CLEAN", 3) and w.live == 0
    # another difficulty has no cache entry and offline refuses to query
    with pytest.raises(ref.Fail, match="not cached"):
        ref.pick(w, 3470, 3, 25)


def test_query_texts_are_stable(ref):
    # the text is the cache key: a change here orphans every stored response
    assert ref.q_table("C", 7, "Healing") == '{ reportData { report(code: "C") { table(dataType: Healing, fightIDs: [7]) } } }'
    assert ref.q_events("C", 7, None) == ('{ reportData { report(code: "C") { events(dataType: Casts, hostilityType: Friendlies, '
                                          'fightIDs: [7], limit: 10000) { data nextPageTimestamp } } } }')
    assert "startTime: 99" in ref.q_events("C", 7, 99)
    new = ref.q_combined("C", 7)
    assert 'report(code:"C")' in new and "[7]" in new and "$" not in new
    assert ref.q_rankings(3470, 1) == "{ worldData { encounter(id: 3470) { characterRankings(difficulty: 1, metric: dps) } } }"
    # a spec's ranking is the text stage-library sends: both read one cached response
    assert ref.q_spec_rankings(3470, 1, "Priest-Discipline", "hps") == (
        '{ worldData { encounter(id: 3470) { characterRankings(difficulty: 1, metric: hps, className: "Priest", '
        'specName: "Discipline", page: 1) } } }')
    assert ref.q_ability_events("C", 7, [1292034, 5], None) == (
        '{ reportData { report(code: "C") { events(dataType: All, fightIDs: [7], filterExpression: "ability.id in (1292034,5)", '
        'limit: 10000) { data nextPageTimestamp } } } }')


def test_budget_guard(ref, tmp_path):
    calls = []

    def transport(url, body, headers):
        if url.endswith("/token"):
            return {"access_token": "t"}
        query = json.loads(body)["query"]
        calls.append(query)
        if "rateLimitData" in query:
            return {"data": {"rateLimitData": {"limitPerHour": 1000, "pointsSpentThisHour": 990, "pointsResetIn": 120}}}
        return {"data": {}}

    env = tmp_path / "wcl.env"
    env.write_text("WCL_ID=a\nWCL_SECRET=b\n")
    w = ref.Wcl(tmp_path / "cache", reserve=40, env_file=env, transport=transport)
    with pytest.raises(ref.BudgetExhausted, match="resets in 125 s"):
        w.query(ref.q_name(1))
    assert calls and all("rateLimitData" in c for c in calls)       # no data query was sent


def test_players_carry_abilities_stats_and_received_buffs(ref):
    ab = lambda guid, name, total: dict(guid=guid, name=name, total=total)
    e = lambda i, name, icon, total, abilities, active: dict(id=i, name=name, icon=icon, total=total, itemLevel=300, activeTime=active,
                                                              abilities=abilities)
    tables = dict(
        Healing=dict(totalTime=100000, entries=[e(1, "Pp", "Priest-Discipline", 5_000_000, [ab(9, "Penance", 900_000)], 90000)]),
        DamageDone=dict(totalTime=100000, entries=[e(1, "Pp", "Priest-Discipline", 1_000_000, [ab(8, "Smite", 600_000), ab(9, "Penance", 400_000)], 80000),
                                                   e(2, "Ww", "Warrior-Arms", 9_000_000, [ab(7, "Slam", 300)], 95000)]),
        DamageTaken=dict(totalTime=100000, entries=[]), Casts=dict(totalTime=100000, entries=[]))
    stamp = iter(range(1000))
    cast = lambda src, sid: dict(type="cast", sourceID=src, abilityGameID=sid, timestamp=1000 * next(stamp))
    events = [cast(1, 8) for _ in range(4)] + [cast(1, 9) for _ in range(3)] + [cast(1, 10060)]
    pi = [dict(timestamp=1000, type="applybuff", sourceID=1, targetID=2), dict(timestamp=1000, type="applybuff", sourceID=1, targetID=1),
          dict(timestamp=11000, type="removebuff", sourceID=1, targetID=2), dict(timestamp=11000, type="removebuff", sourceID=1, targetID=1),
          dict(timestamp=50000, type="applybuff", sourceID=1, targetID=2)]            # still up at the end: 50 s to 100 s
    stat = lambda v: dict(min=v, max=v)
    details = dict(dps=[dict(id=2, combatantInfo=dict(stats=dict(Strength=stat(2000), Intellect=stat(10), Crit=stat(700), Haste=stat(500),
                                                                    Mastery=stat(300), Versatility=stat(100), Stamina=stat(9))))],
                   healers=[dict(id=1, combatantInfo=[])])
    d = dict(tables=tables, cast_events=events, actors=[dict(id=1), dict(id=2)], details=details,
             fights=[dict(startTime=0, endTime=100000)], buffs=dict(auras=[dict(guid=10060, name="Power Infusion")], events={"10060": pi}))
    _, rows = ref.players_of(d, FakeCooldowns())
    ww, pp = rows
    assert (ww["name"], pp["name"]) == ("Warrior-Arms 1", "Priest-Discipline 1") and ww["actor_id"] == 2
    assert ww["stats"] == dict(primary="Strength", primary_value=2000, crit=700, haste=500, mastery=300, versatility=100, stamina=9)
    assert "stats" not in pp and (pp["active_s"], ww["active_s"]) == (90.0, 95.0)
    smite = pp["abilities"]["damage"]["8"]
    assert (smite["casts"], smite["amount"], smite["per_cast"]) == (4, 600_000, 150_000.0)
    assert pp["abilities"]["healing"]["9"]["per_cast"] == 300_000.0
    assert ww["abilities"]["damage"]["7"]["per_cast"] is None
    assert pp["cast_counts"]["10060"]["n"] == 1
    # the buff is received by the warrior only (the priest's own application is no received buff): 10 s + 50 s
    got = ww["buffs_received"]["10060"]
    assert (got["n"], got["uptime_s"], got["uptime_pct"], got["sources"]) == (2, 60.0, 60.0, {"Priest-Discipline 1": 2})
    assert pp["buffs_received"] == {}


def test_fetch_refuses_to_replace_a_stored_reference(ref, tmp_path, monkeypatch):
    from click.testing import CliRunner
    monkeypatch.setattr(ref, "REF_DIR", tmp_path)
    (tmp_path / "3470-raid-finder-x.json").write_text("{}")
    r = CliRunner().invoke(ref.cli, ["fetch", "3470", "--difficulty", "raid finder", "--offline"], standalone_mode=False)
    assert isinstance(r.exception, ref.Fail) and "--replace" in str(r.exception) and "rebuild --online" in str(r.exception)
    # another difficulty has none stored: it goes on to query (the empty offline cache refuses)
    r = CliRunner().invoke(ref.cli, ["fetch", "3470", "--difficulty", "raid-heroic", "--offline", "--cache", str(tmp_path / "c")],
                           standalone_mode=False)
    assert isinstance(r.exception, ref.Fail) and "not cached" in str(r.exception)


def test_rebuild_help_names_exit_code_two(ref):
    from click.testing import CliRunner
    out = CliRunner().invoke(ref.cli, ["rebuild", "--help"]).output
    assert "exit 2" in out and "--online" in out and "exit 1" not in out


def test_buff_query_texts_are_stable(ref):
    assert ref.q_buff_events("C", 7, 10060, None) == (
        '{ reportData { report(code: "C") { events(dataType: Buffs, hostilityType: Friendlies, fightIDs: [7], abilityID: 10060, '
        'limit: 10000) { data nextPageTimestamp } } } }')
    assert ref.q_details("C", 7) == '{ reportData { report(code: "C") { playerDetails(fightIDs: [7], includeCombatantInfo: true) } } }'


# ---------------------------------------------------------------- the shared layer (tools/lib/wcl.py)

def test_difficulty_vocabulary_and_aliases(ref):
    wl = ref.wcllib
    for word in ("raid-finder", "raid finder", "lfr", "Raid_Finder", "LFR"):
        assert wl.difficulty_name(word) == "raid-finder"
    for word in ("mythic+", "dungeon mythic+", "dungeon-mythic-plus", "mythic-plus"):
        assert wl.difficulty_name(word) == "dungeon-mythic-plus"
    assert wl.difficulty_name("dungeon mythic") == "dungeon-mythic" and wl.difficulty_name("raid mythic") == "raid-mythic"
    assert wl.difficulty_name("dungeon normal") == "dungeon-normal" and wl.difficulty_name("m+") == "dungeon-mythic-plus"
    # stage-library's numeric raid difficulties are accepted only where asked for
    assert [wl.difficulty_name(x, numeric=True) for x in "1345"] == ["raid-finder", "raid-normal", "raid-heroic", "raid-mythic"]
    with pytest.raises(wl.WclError, match="is unknown"):
        wl.difficulty_name("3")
    with pytest.raises(wl.WclError, match="is unknown"):
        wl.difficulty_name("easy")
    # the reverse lookup of a game DifficultyID gives the canonical name
    assert [wl.GAME_TO_DIFFICULTY[g] for g in (17, 14, 15, 16, 1, 2, 23, 8)] == [
        "raid-finder", "raid-normal", "raid-heroic", "raid-mythic", "dungeon-normal", "dungeon-heroic", "dungeon-mythic",
        "dungeon-mythic-plus"]
    # a bare normal, heroic or mythic is refused with both choices named
    for bare in ("normal", "heroic", "mythic", "Mythic"):
        with pytest.raises(wl.WclError, match=r"ambiguous difficulty '%s': say raid-%s or dungeon-%s" % (bare, bare.lower(), bare.lower())):
            wl.difficulty_name(bare)
        with pytest.raises(wl.WclError, match="ambiguous"):
            wl.wcl_difficulty(True, bare)
    # one map: a dungeon's mythic and mythic+ fights both carry fight.difficulty 10; the game ids 23 and 8 are not Warcraft Logs codes
    assert wl.wcl_difficulty(False, "dungeon-mythic") == wl.wcl_difficulty(False, "mythic+") == wl.wcl_difficulty(False, "dungeon-mythic") == (10,)
    assert wl.game_difficulty(False, "dungeon-mythic") == 23 and wl.game_difficulty(False, "mythic+") == 8
    assert [wl.wcl_difficulty(True, d) for d in ("lfr", "raid-normal", "raid-heroic", "raid-mythic")] == [(1,), (3,), (4,), (5,)]
    assert wl.game_to_wcl_difficulty(23) == wl.game_to_wcl_difficulty(8) == 10 and wl.game_to_wcl_difficulty(17) == 1
    with pytest.raises(wl.WclError, match="dungeon-normal does not exist for a raid"):
        wl.wcl_difficulty(True, "dungeon-normal")
    with pytest.raises(wl.WclError, match="lfr does not exist for a dungeon"):
        wl.wcl_difficulty(False, "lfr")


def test_every_difficulty_word_selects_the_stored_reference(ref, tmp_path, monkeypatch):
    from click.testing import CliRunner
    monkeypatch.setattr(ref, "REF_DIR", tmp_path)
    monkeypatch.setattr(ref, "ROOT", tmp_path)
    (tmp_path / "3470-raid-finder-x.txt").write_text("text\n")
    (tmp_path / "3470-raid-finder-x.json").write_text("{}")
    for word in ("raid-finder", "raid finder", "lfr"):
        r = CliRunner().invoke(ref.cli, ["show", "3470", "--difficulty", word])
        assert r.exit_code == 0 and "text" in r.output, word
    r = CliRunner().invoke(ref.cli, ["show", "3470", "--difficulty", "raid-heroic"], standalone_mode=False)
    assert isinstance(r.exception, ref.Fail) and "no stored reference" in str(r.exception)
    r = CliRunner().invoke(ref.cli, ["show", "3470", "--difficulty", "mythic"])
    assert r.exit_code == 2 and "ambiguous difficulty 'mythic': say raid-mythic or dungeon-mythic" in r.output
    r = CliRunner().invoke(ref.cli, ["show", "3470", "--difficulty", "easy"])
    assert r.exit_code == 2 and "is unknown" in r.output


def test_budget_guard_waits_for_the_reset(ref, tmp_path, monkeypatch):
    wl = ref.wcllib
    spent = iter([990, 990, 5, 5, 5, 5])
    slept = []

    def transport(url, body, headers):
        if url.endswith("/token"):
            return {"access_token": "t"}
        if "rateLimitData" in json.loads(body)["query"]:
            return {"data": {"rateLimitData": {"limitPerHour": 1000, "pointsSpentThisHour": next(spent), "pointsResetIn": 120}}}
        return {"data": {"ok": 1}}

    monkeypatch.setattr(wl.time, "sleep", lambda s: slept.append(s))
    env = tmp_path / "wcl.env"
    env.write_text("WCL_ID=a\nWCL_SECRET=b\n")
    w = wl.GuardedWcl(tmp_path / "cache", reserve=40, wait=True, env_file=env, transport=transport, log=lambda m: None)
    assert w.query("{ a }") == {"ok": 1}
    assert 125 in slept


def test_cooldown_cache_follows_the_db2_build(ref, tmp_path):
    wl = ref.wcllib

    class Row(dict):
        def __init__(self, parent_id, **kw):
            super().__init__(**kw)
            self.parent_id = parent_id

    class Table:
        def __init__(self, rows):
            self.rows, self.by_id = rows, {r.parent_id: r for r in rows}

        def find(self, **kw):
            return [r for r in self.rows if all(r[k] == v for k, v in kw.items())]

    class Category(dict):
        id = 0

    def category(cid, ms):
        c = Category(ChargeRecoveryTime=ms)
        c.id = cid
        return c

    shield = [Row(871, DifficultyID=0, RecoveryTime=8000, CategoryRecoveryTime=0),        # Shield Wall: 8 s of its own row
              Row(98008, DifficultyID=0, RecoveryTime=0, CategoryRecoveryTime=0)]         # Spirit Link Totem: 0
    charges = Table([Row(871, DifficultyID=0, ChargeCategory=1929), Row(98008, DifficultyID=0, ChargeCategory=1540),
                     Row(5, DifficultyID=0, ChargeCategory=0), Row(1, DifficultyID=14, ChargeCategory=1929)])
    charges.records = []
    recovery = Table([])
    recovery.records = [category(1929, 180000), category(1540, 180000)]
    tables = {"SpellCooldowns": Table([Row(1, DifficultyID=0, RecoveryTime=120000, CategoryRecoveryTime=0)] + shield),
              "SpellName": Table([Row(1, Name="Big"), Row(871, Name="Shield Wall"), Row(98008, Name="Spirit Link Totem")]),
              "SpellCategories": charges, "SpellCategory": recovery}
    c = wl.Cooldowns(tmp_path, open_table=tables.__getitem__, build="b1")
    # a spell on charges recovers through its charge category: the larger of that and its own row
    assert (c.ms(1), c.ms(871), c.ms(98008)) == (120000, 180000, 180000)
    assert c.names[871] == "Shield Wall"
    c.save()
    doc = json.loads((tmp_path / "spell-cooldowns.json").read_text())
    assert doc == {"build": "b1", "ms": {"1": 120000, "871": 180000, "98008": 180000}}

    def unreadable(name):
        raise AssertionError("DB2 read")
    assert wl.Cooldowns(tmp_path, open_table=unreadable, build="b1").ms(1) == 120000     # same build: the cache answers
    with pytest.raises(AssertionError):                                                     # a new build: DB2 is read again
        wl.Cooldowns(tmp_path, open_table=unreadable, build="b2").ms(1)
    assert wl.Cooldowns(tmp_path, open_table=unreadable, build="b2", lenient=True).ms(1) == 0


# ---------------------------------------------------------------- events and players

def run_cli(ref, *args):
    """Invoke the CLI; a ranked read without --rank-by reads the dps (characterRankings) fixtures most tests cache."""
    from click.testing import CliRunner
    args = list(args)
    if args[0] in ("events", "casts", "players", "spawns", "export") and ("--ranked" in args or "--kills" in args) and "--rank-by" not in args:
        args += ["--rank-by", "dps"]
    return CliRunner().invoke(ref.cli, args, standalone_mode=False)


def events_fixture(ref, tmp_path, monkeypatch):
    monkeypatch.setattr(ref, "REF_DIR", tmp_path / "ref")
    (tmp_path / "ref").mkdir()
    (tmp_path / "ref" / "3470-raid-finder-x.json").write_text(json.dumps(dict(report="R", fight=7, encounter_name="Nek")))
    cache = tmp_path / "cache"
    put(cache, ref.q_fights("R"), {"reportData": {"report": {"fights": [
        dict(id=7, encounterID=3470, difficulty=1, kill=True, startTime=1000, endTime=201000)]}}})
    put(cache, ref.q_actors_all("R"), {"reportData": {"report": {"masterData": {
        "actors": [dict(id=1, name="Boss", type="NPC", subType="Boss"), dict(id=2, name="Pri", type="Player", subType="Priest"),
                   dict(id=3, name="War", type="Player", subType="Warrior")],
        "abilities": [dict(gameID=555, name="Barrage")]}}}})
    put(cache, ref.q_details("R", 7), {"reportData": {"report": {"playerDetails": {"data": {"playerDetails": {
        "healers": [dict(id=2, icon="Priest-Discipline")], "dps": [dict(id=3, icon="Warrior-Arms")], "tanks": []}}}}}})
    cast = lambda t: dict(timestamp=t, type="cast", sourceID=1, abilityGameID=555)
    dmg = lambda t, tgt, amount, **kw: dict(timestamp=t, type="damage", sourceID=1, targetID=tgt, abilityGameID=555, amount=amount, **kw)
    put(cache, ref.q_ability_events("R", 7, [555], None), {"reportData": {"report": {"events": {"data": [
        cast(11000), dmg(11000, 2, 1000, x=5, y=6), dmg(11000, 3, 3000, absorbed=500),
        cast(41000), dmg(41000, 2, 2000), dmg(41000, 3, 4000), {"timestamp": 41000, "type": "applydebuff", "sourceID": 1,
                                                                  "targetID": 2, "abilityGameID": 555}],
        "nextPageTimestamp": None}}}})
    return cache


def test_events_timeline_and_summary(ref, tmp_path, monkeypatch):
    cache = events_fixture(ref, tmp_path, monkeypatch)
    r = run_cli(ref, "events", "3470", "--ability", "555", "--offline", "--cache", str(cache), "--json")
    assert r.exception is None, r.exception
    doc = json.loads(r.stdout)
    k = doc["kills"][0]
    assert (k["report"], k["fight"], k["reference"], k["duration_s"]) == ("R", 7, True, 200.0)
    first = k["events"][1]                      # the first damage event: seconds from the pull, units named, x and y kept
    assert (first["t_s"], first["type"], first["source"], first["target"]) == (10.0, "damage", "Boss", "Priest-Discipline#2")
    assert (first["amount"], first["x"], first["y"], first["ability_name"]) == (1000, 5, 6, "Barrage")
    s = k["summary"]["555"]
    assert s["first_s"] == 10.0 and s["casts"] == 2 and s["types"] == {"cast": 2, "damage": 4, "applydebuff": 1}
    assert s["interval_s"]["median"] == 30.0                     # between the casts of the one source
    assert s["volleys"] == 2 and s["targets_per_volley"]["median"] == 2.0
    # amount per target hit: damage + absorbed of one volley and target
    assert sorted(s["amount_per_target"][x] for x in ("min", "max")) == [1000, 4000] and s["amount_per_target"]["n"] == 4
    text = run_cli(ref, "events", "3470", "--ability", "555", "--offline", "--cache", str(cache)).stdout
    assert "Priest-Discipline#2" in text and "summary per ability" in text and "interval 30.0" in text


def test_events_type_filter_and_difficulty(ref, tmp_path, monkeypatch):
    cache = events_fixture(ref, tmp_path, monkeypatch)
    r = run_cli(ref, "events", "3470", "--ability", "555", "--offline", "--cache", str(cache), "--json",
                "--type", "applydebuff", "--difficulty", "lfr")
    doc = json.loads(r.stdout)
    assert [e["type"] for e in doc["kills"][0]["events"]] == ["applydebuff"] and doc["difficulty"] == "raid-finder"
    # a second stored difficulty makes the choice ambiguous without --difficulty
    (tmp_path / "ref" / "3470-raid-heroic-x.json").write_text("{}")
    r = run_cli(ref, "events", "3470", "--ability", "555", "--offline", "--cache", str(cache))
    assert isinstance(r.exception, ref.Fail) and "pass --difficulty" in str(r.exception)
    r = run_cli(ref, "events", "3470", "--ability", "x", "--offline", "--cache", str(cache))
    assert "ability ids" in r.output or "ability ids" in str(r.exception)


def details(*players):
    roles = {"tanks": [], "healers": [], "dps": []}
    for role, p in players:
        roles[role].append(p)
    return {"reportData": {"report": {"playerDetails": {"data": {"playerDetails": roles}}}}}


def combatant(pid, name, icon, ilvl, crit, talents):
    stats = {"Intellect": dict(min=3000, max=3000 + pid), "Crit": dict(min=crit, max=crit), "Haste": dict(min=500, max=500),
             "Mastery": dict(min=400, max=400), "Versatility": dict(min=100, max=100), "Stamina": dict(min=9, max=9),
             "Item Level": dict(min=ilvl, max=ilvl)}
    return dict(id=pid, name=name, icon=icon, combatantInfo=dict(stats=stats, talentTree=[dict(id=t, rank=1, nodeID=t) for t in talents]))


def test_players_census_over_ranked_kills(ref, tmp_path, monkeypatch):
    monkeypatch.setattr(ref, "REF_DIR", tmp_path / "ref")
    monkeypatch.setattr(ref, "talent_names", lambda ids: {i: f"Talent {i}" for i in ids})
    (tmp_path / "ref").mkdir()
    (tmp_path / "ref" / "3470-raid-finder-x.json").write_text(json.dumps(dict(report="R", fight=7, encounter_name="Nek")))
    cache = tmp_path / "cache"
    rank = lambda name, code, fid: dict(name=name, size=25, report=dict(code=code, fightID=fid))
    put(cache, ref.q_spec_rankings(3470, 1, "Priest-Discipline", "hps"), {"worldData": {"encounter": {"characterRankings": {
        "rankings": [rank("A", "K1", 1), rank("B", "K2", 2), rank("A", "K1", 1), rank("C", "K3", 3)]}}}})
    put(cache, ref.q_details("K1", 1), details(("healers", combatant(5, "A", "Priest-Discipline", 330, 700, [1, 2, 3])),
                                               ("dps", combatant(6, "Other", "Warrior-Arms", 300, 900, [9]))))
    put(cache, ref.q_details("K2", 2), details(("healers", combatant(5, "B", "Priest-Discipline", 334, 800, [1, 2, 4]))))
    r = run_cli(ref, "players", "3470", "--kills", "2", "--spec", "Priest-Discipline", "--offline", "--cache", str(cache), "--json")
    assert r.exception is None, r.exception
    doc = json.loads(r.stdout)
    assert [k["report"] for k in doc["kills"]] == ["K1", "K2"] and doc["players"] == 2 and list(doc["specs"]) == ["Priest-Discipline"]
    c = doc["specs"]["Priest-Discipline"]
    assert (c["role"], c["n"], c["item_level"]["median"], c["item_level"]["min"], c["item_level"]["max"]) == ("healer", 2, 332.0, 330, 334)
    assert c["stats"]["Crit"]["median"] == 750.0 and c["primary"]["Intellect"]["max"] == 3005
    t = c["talents"]
    assert (t["distinct"], t["with_talents"], t["top_loadouts"][0]["n"]) == (2, 2, 1)
    assert {e["id"]: e["n"] for e in t["entries"]} == {1: 2, 2: 2, 3: 1, 4: 1} and t["entries"][0]["name"] == "Talent 1"
    assert all("name" not in p for p in doc["roster"])                       # no retail character name
    text = run_cli(ref, "players", "3470", "--kills", "2", "--spec", "Priest-Discipline", "--offline", "--cache", str(cache)).stdout
    assert "item level median 332.0 (330-334)" in text and "3 Talent 3 x1" in text and "in every loadout: 2; in some: 2" in text


def test_players_without_spec_counts_every_player(ref, tmp_path, monkeypatch):
    monkeypatch.setattr(ref, "REF_DIR", tmp_path / "ref")
    monkeypatch.setattr(ref, "talent_names", lambda ids: {})
    cache = tmp_path / "cache"
    put(cache, ref.q_rankings(3470, 1), {"worldData": {"encounter": {"characterRankings": {
        "rankings": [dict(name="A", size=25, report=dict(code="K1", fightID=1))]}}}})
    put(cache, ref.q_details("K1", 1), details(("healers", combatant(5, "A", "Priest-Discipline", 330, 700, [1])),
                                               ("dps", combatant(6, "B", "Warrior-Arms", 300, 900, [])),
                                               ("tanks", combatant(7, "C", "Warrior-Protection", 310, 600, [2]))))
    r = run_cli(ref, "players", "3470", "--difficulty", "raid finder", "--kills", "1", "--offline", "--cache", str(cache), "--json")
    doc = json.loads(r.stdout)
    assert list(doc["specs"]) == ["Warrior-Protection", "Priest-Discipline", "Warrior-Arms"]        # tank, healer, damage
    assert doc["specs"]["Warrior-Arms"]["talents"]["with_talents"] == 0
    r = run_cli(ref, "players", "3470", "--difficulty", "raid finder", "--spec", "Priest", "--offline")
    assert "Class-Spec" in str(r.exception)


def test_summarize_counts_one_cast_per_source_and_ability_within_the_window(ref):
    evs = [dict(type="cast", sourceID=1, targetID=2, timestamp=9700), dict(type="cast", sourceID=1, targetID=1, timestamp=9717),
           dict(type="cast", sourceID=1, targetID=2, timestamp=160700), dict(type="cast", sourceID=1, targetID=1, timestamp=160717)]
    assert ref.summarize(evs, 0)["casts"] == 2


def test_resources_store_the_healers_mana_and_rebuild_keeps_it(ref, tmp_path, monkeypatch):
    monkeypatch.setattr(ref, "REF_DIR", tmp_path / "ref")
    (tmp_path / "ref").mkdir()
    path = tmp_path / "ref" / "3470-raid-finder-x.json"
    path.write_text(json.dumps(dict(report="R", fight=7, encounter_name="Nek", duration_s=100.0, players=[
        dict(name="Shaman-Restoration 1", actor_id=4, spec="Shaman-Restoration", role="healer"),
        dict(name="Mage-Frost 1", actor_id=5, spec="Mage-Frost", role="dps")])))
    cache = tmp_path / "cache"
    put(cache, ref.q_fights("R"), {"reportData": {"report": {"fights": [
        dict(id=7, encounterID=3470, difficulty=1, kill=True, startTime=1000, endTime=101000)]}}})
    cast = lambda t, amount, cost=None, kind="cast": dict(
        type=kind, timestamp=1000 + t * 1000, classResources=[dict(amount=amount, max=250000, type=0, **({"cost": cost} if cost else {}))])
    put(cache, ref.q_player_resources("R", 7, 4, None, 101000), {"reportData": {"report": {"events": {"data": [
        cast(1, 250000, 5000), cast(10, 100000), dict(cast(11, 99999), type="begincast"), cast(50, 40000, 20000), cast(90, 80000)],
        "nextPageTimestamp": None}}}})
    put(cache, ref.q_player_gains("R", 7, 4, None, 101000), {"reportData": {"report": {"events": {"data": [
        dict(type="resourcechange", timestamp=20000, resourceChange=1200, waste=200, resourceChangeType=0),
        dict(type="resourcechange", timestamp=30000, resourceChange=500, waste=0, resourceChangeType=1)], "nextPageTimestamp": None}}}})
    monkeypatch.setenv("WCL_ENV", str(tmp_path / "missing.env"))
    r = run_cli(ref, "resources", "3470", "--cache", str(cache), "--json")
    assert r.exception is None, r.exception
    m = json.JSONDecoder().raw_decode(r.output)[0]["players"][0]["mana"]
    assert [p["name"] for p in json.JSONDecoder().raw_decode(r.output)[0]["players"]] == ["Shaman-Restoration 1"]   # healers only
    # readings (1, 250000) (10, 100000) (50, 40000) (90, 80000) held to 100 s; 25000 spent, 1000 energized (the waste and the other resource left out)
    assert (m["start"], m["min"], m["end"], m["max"], m["spent"], m["energized"], m["gained"]) == (250000, 40000, 80000, 250000, 25000, 1000, 0)
    stored = json.loads(path.read_text())["player_resources"]["Shaman-Restoration 1"]
    assert stored["samples"][0] == [1.0, 250000] and stored["spent"] == 25000 and stored["casts"] == 4 and stored["costed"] == 2
    # under the 50000 line (20 %): 6.7 s of the fall from 100000 at 10 s to 40000 at 50 s, 10 s of the rise to 80000 at 90 s
    assert m["below_low_s"] == 16.7
    r = run_cli(ref, "resources", "3470", "--offline", "--cache", str(tmp_path / "none"))
    assert r.exception is None and "Shaman-Restoration 1" in r.output and "250000" in r.output
    r = run_cli(ref, "resources", "3470", "--player", "Mage-Frost", "--offline")
    assert isinstance(r.exception, ref.Fail) and "no stored mana" in str(r.exception)
    ref.write(path.with_suffix(""), "t\n", {"report": "R", "fight": 7})
    assert "Shaman-Restoration 1" in json.loads(path.read_text())["player_resources"]
    ref.write(path.with_suffix(""), "t\n", {"report": "R2", "fight": 7})
    assert "player_resources" not in json.loads(path.read_text())


def test_buffs_stores_the_player_tables_and_rebuild_keeps_them(ref, tmp_path, monkeypatch):
    monkeypatch.setattr(ref, "REF_DIR", tmp_path / "ref")
    (tmp_path / "ref").mkdir()
    path = tmp_path / "ref" / "3470-raid-finder-x.json"
    path.write_text(json.dumps(dict(report="R", fight=7, encounter_name="Nek", duration_s=200.0, players=[
        dict(name="Paladin-Retribution 1", actor_id=4, spec="Paladin-Retribution"),
        dict(name="Priest-Holy 1", actor_id=5, spec="Priest-Holy")])))
    cache = tmp_path / "cache"
    put(cache, ref.q_fights("R"), {"reportData": {"report": {"fights": [
        dict(id=7, encounterID=3470, difficulty=1, kill=True, startTime=1000, endTime=201000)]}}})
    put(cache, ref.q_player_buffs("R", 7, 4), {"reportData": {"report": {"table": {"data": {"auras": [
        dict(guid=10, name="Rare", totalUses=2, totalUptime=20000), dict(guid=11, name="Common", totalUses=20, totalUptime=190000)]}}}}})
    # the credentials file is never read: the cache answers
    monkeypatch.setenv("WCL_ENV", str(tmp_path / "missing.env"))
    r = run_cli(ref, "buffs", "3470", "--player", "Paladin-Retribution", "--cache", str(cache), "--json")
    assert r.exception is None, r.exception
    doc = json.JSONDecoder().raw_decode(r.output)[0]   # the points line follows on stderr
    assert [(a["spell"], a["per_min"], a["uptime_pct"]) for a in doc["players"][0]["auras"]] == [(11, 6.0, 95.0), (10, 0.6, 10.0)]
    stored = json.loads(path.read_text())["player_buffs"]["Paladin-Retribution 1"]
    assert stored["duration_s"] == 200.0 and stored["auras"][0]["applications"] == 20
    # --offline answers from the stored .json with no cache and no client
    r = run_cli(ref, "buffs", "3470", "--player", "Paladin-Retribution 1", "--offline", "--cache", str(tmp_path / "none"))
    assert r.exception is None and "Common" in r.output and "95.0" in r.output
    r = run_cli(ref, "buffs", "3470", "--player", "Priest-Holy", "--offline")
    assert isinstance(r.exception, ref.Fail) and "no stored buffs" in str(r.exception)
    # a rewrite of the same report and fight keeps player_buffs; another kill drops it
    stem = path.with_suffix("")
    ref.write(stem, "t\n", {"report": "R", "fight": 7})
    assert "Paladin-Retribution 1" in json.loads(path.read_text())["player_buffs"]
    ref.write(stem, "t\n", {"report": "R2", "fight": 7})
    assert "player_buffs" not in json.loads(path.read_text())


def test_write_keeps_the_hand_set_fields(ref, tmp_path):
    stem = tmp_path / "3470-raid-finder-x"
    ref.write(stem, "text\n", {"report": "A"})
    stored = json.loads(stem.with_suffix(".json").read_text())
    assert "stage_starts" not in stored
    stored.update(stage_starts=[0, 55.5], avoidable=[1])
    stem.with_suffix(".json").write_text(json.dumps(stored))
    # a rebuild or `fetch --replace` writes a fresh document: the two fields survive, the rest is replaced
    ref.write(stem, "text2\n", {"report": "B"})
    again = json.loads(stem.with_suffix(".json").read_text())
    assert (again["report"], again["stage_starts"], again["avoidable"]) == ("B", [0, 55.5], [1])


# ---------------------------------------------------------------- casts

def cast_entry(pid, icon, total, typ="Druid"):
    return dict(id=pid, name="Retail Name", type=typ, icon=icon, total=total)


def test_casts_per_minute_per_player_and_spec(ref, tmp_path, monkeypatch):
    monkeypatch.setattr(ref, "REF_DIR", tmp_path / "ref")
    (tmp_path / "ref").mkdir()
    (tmp_path / "ref" / "3470-raid-finder-x.json").write_text(json.dumps(dict(report="R", fight=7)))
    cache = tmp_path / "cache"
    rank = lambda code, fid: dict(name="N", size=25, report=dict(code=code, fightID=fid))
    put(cache, ref.q_rankings(3470, 1), {"worldData": {"encounter": {"characterRankings": {
        "rankings": [rank("K1", 1), rank("K2", 2), rank("K1", 1)]}}}})
    for code, fid, length in (("K1", 1, 120000), ("K2", 2, 60000)):
        put(cache, ref.q_fights(code), {"reportData": {"report": {"fights": [
            dict(id=fid, encounterID=3470, difficulty=1, kill=True, startTime=1000, endTime=1000 + length)]}}})
        put(cache, ref.q_ability_names(code), {"reportData": {"report": {"masterData": {"abilities": [
            dict(gameID=8936, name="Regrowth"), dict(gameID=774, name="Rejuvenation")]}}}})
    table = lambda *entries: {"data": {"entries": list(entries)}}
    put(cache, ref.q_cast_tables("K1", 1, [8936, 774]), {"reportData": {"report": {
        "a8936": table(cast_entry(5, "Druid-Restoration", 12), cast_entry(6, "Druid-Restoration", 6),
                       cast_entry(9, "Druid-Feral", 0), cast_entry(70, None, 4, "Pet"), cast_entry(71, "Druid-Restoration", 9, "Pet")),
        "a774": table(cast_entry(5, "Druid-Restoration", 30))}}})
    put(cache, ref.q_cast_tables("K2", 2, [8936, 774]), {"reportData": {"report": {
        "a8936": table(cast_entry(5, "Druid-Restoration", 3)), "a774": table()}}})
    r = run_cli(ref, "casts", "3470", "--ability", "8936,774", "--kills", "2", "--offline", "--cache", str(cache), "--json")
    assert r.exception is None, r.exception
    doc = json.loads(r.stdout)
    assert doc["ability_names"] == {"8936": "Regrowth", "774": "Rejuvenation"} and doc["difficulty"] == "raid-finder"
    k1, k2 = doc["kills"]
    assert (k1["report"], k1["duration_s"], k2["duration_s"]) == ("K1", 120.0, 60.0)
    got = {(r["ability"], r["actor"]): (r["spec"], r["casts"], r["per_min"]) for r in k1["players"]}
    # the table's totals; a pet and a player without a cast are skipped; never a character name
    assert got == {(8936, 5): ("Druid-Restoration", 12, 6.0), (8936, 6): ("Druid-Restoration", 6, 3.0),
                   (774, 5): ("Druid-Restoration", 30, 15.0)}
    assert "Retail Name" not in r.stdout
    s = doc["summary"]["8936"]["Druid-Restoration"]
    assert (s["players"], s["kills"], s["median"], s["min"], s["max"]) == (3, 2, 3.0, 3.0, 6.0)
    assert doc["summary"]["774"]["Druid-Restoration"]["players"] == 1
    text = run_cli(ref, "casts", "3470", "--ability", "8936,774", "--kills", "2", "--offline", "--cache", str(cache)).stdout
    assert "Druid-Restoration#5" in text and "12 casts" in text and "6.00/min" in text and "8936 Regrowth" in text
    assert "Retail Name" not in text


# ---------------------------------------------------------------- interrupts and dungeon bosses

def test_window_queries(ref):
    win = (5000, 9000)
    assert ref.span(None) == "" and ref.span(None, 7) == ", startTime: 7" and ref.span(win) == ", startTime: 5000, endTime: 9000"
    assert ref.span(win, 6000) == ", startTime: 6000, endTime: 9000"
    assert "fightIDs: [7], startTime: 5000, endTime: 9000)" in ref.q_table("C", 7, "Healing", win)
    assert "startTime: 5000, endTime: 9000, includeCombatantInfo" in ref.q_details("C", 7, win)
    combined = ref.q_combined("C", 7, win)
    assert combined.count("startTime: 5000, endTime: 9000") == 5 and "fights(fightIDs:[7]){" in combined
    assert ref.q_combined("C", 7) == ref.q_combined("C", 7, None) and "startTime:" not in ref.q_combined("C", 7)


def test_interrupt_section_counts_kicks_and_fractions(ref):
    boss = dict(sourceID=10, sourceInstance=1)
    bars = [dict(timestamp=1000, type="begincast", abilityGameID=555, **boss),     # kicked by two players: interrupted, 2 kicks
            dict(timestamp=5000, type="begincast", abilityGameID=555, **boss),     # completes
            dict(timestamp=7000, type="cast", abilityGameID=555, **boss),
            dict(timestamp=9000, type="begincast", abilityGameID=555, **boss),     # kicked at once: interrupted, 1 kick
            dict(timestamp=12000, type="begincast", abilityGameID=556, **boss)]    # nobody kicks; the caster died
    kick = lambda t, who, aid=1766: dict(timestamp=t, type="cast", sourceID=who, abilityGameID=aid, targetID=10, targetInstance=1)
    kicks = [kick(1500, 2), kick(1600, 3, 6552), kick(9100, 2), kick(20000, 2)]   # the last one hits nothing
    stops = [dict(timestamp=1505, type="interrupt", sourceID=2, abilityGameID=1766, extraAbilityGameID=555, targetID=10, targetInstance=1),
             dict(timestamp=9105, type="interrupt", sourceID=2, abilityGameID=1766, extraAbilityGameID=555, targetID=10, targetInstance=1)]
    sec = ref.interrupt_section(dict(enemy_casts=bars, interrupts=stops, kicks=kicks), 0,
                                {2: "Rogue-Subtlety", 3: "Warrior-Arms"}, {555: "Poison Bolt", 556: "Roar"})
    sp = sec["spells"]["555"]
    assert (sp["begun"], sp["completed"], sp["interrupted"], sp["interrupted_fraction"]) == (3, 1, 2, 2 / 3)
    assert (sp["kicks"], sp["kicks_on_interrupted"], sp["kicks_per_interrupted"]) == (3, 3, 1.5)
    assert (sp["kicks_not_landed"], sp["name"]) == (1, "Poison Bolt")        # Warrior's Pummel at 1600 had no `interrupt` event
    assert sec["spells"]["556"]["interrupted"] == 0 and sec["spells"]["556"]["interrupted_fraction"] == 0
    assert sec["by_spec"] == {"Rogue-Subtlety": 2}
    assert (sec["kick_casts"], sec["kick_casts_landed"], sec["kick_casts_not_landed_fraction"]) == (4, 2, 0.5)
    assert sec["not_landed_note"] is None


def test_interrupt_section_without_kick_casts_cannot_read_not_landed(ref):
    sec = ref.interrupt_section(dict(enemy_casts=[dict(timestamp=1, type="begincast", abilityGameID=5, sourceID=1)],
                                     interrupts=[], kicks=[]), 0, {}, {})
    assert sec["kick_casts_not_landed_fraction"] is None and "cannot be read" in sec["not_landed_note"]
    assert "cannot be read" in "\n".join(ref.interrupt_text(sec))


def test_merge_interrupts_adds_counts_and_recomputes_rates(ref):
    def one(begun, interrupted, kicks, spec):
        return dict(spells={"5": dict(name="Bolt", begun=begun, completed=begun - interrupted, interrupted=interrupted, kicks=kicks,
                                      kicks_on_interrupted=kicks, kicks_not_landed=0)},
                    interrupt_events=interrupted, by_spec={spec: interrupted}, kick_casts=kicks, kick_casts_landed=kicks)
    m = ref.merge_interrupts([one(4, 2, 3, "A"), one(6, 4, 5, "A")])
    sp = m["spells"]["5"]
    assert (m["runs"], sp["begun"], sp["interrupted"], sp["interrupted_fraction"], sp["kicks_per_interrupted"]) == (2, 10, 6, 0.6, 8 / 6)
    assert m["by_spec"] == {"A": 6} and m["kick_casts_not_landed_fraction"] == 0


def test_dungeon_runs_boss_window_and_lowest_keystone(ref, tmp_path):
    wcl = ref.wcllib
    cache = tmp_path / "wcl"
    w = ref.Wcl(cache, offline=True)
    rank = lambda lvl, page, extra="": ("{ worldData { encounter(id: 12825) { characterRankings(metric: dps%s, page: %d) } } }"
                                        % (", bracket: %d" % (lvl - 1) if lvl else "", page))
    put(cache, rank(2, 1), {"worldData": {"encounter": {"characterRankings": {"rankings": []}}}})
    put(cache, rank(3, 1), {"worldData": {"encounter": {"characterRankings": {"hasMorePages": False, "rankings": [
        dict(report=dict(code="A", fightID=4), hardModeLevel=3), dict(report=dict(code="A", fightID=4), hardModeLevel=3),
        dict(report=dict(code="B", fightID=9), hardModeLevel=3)]}}}})
    assert wcl.lowest_keystone_runs(w, 12825, 5, lowest=2, highest=4) == (3, [("A", 4, 3), ("B", 9, 3)])
    base = ('{ reportData { report(code: "A") { events(dataType: %s, fightIDs: [4], hostilityType: Enemies, filterExpression: '
            '"%s", limit: 1) { data } } } }')
    put(cache, base % ("Deaths", 'target.name = \\"Sentinel of Winter\\"'), {"reportData": {"report": {"events": {"data": [dict(timestamp=9000)]}}}})
    put(cache, base % ("All", 'source.name = \\"Sentinel of Winter\\"'), {"reportData": {"report": {"events": {"data": [dict(timestamp=4000)]}}}})
    assert wcl.boss_window(w, "A", 4, "Sentinel of Winter") == (4000, 9000)
    put(cache, (base % ("Deaths", 'target.name = \\"Sentinel of Winter\\"')).replace('"A"', '"B"').replace("[4]", "[9]"),
        {"reportData": {"report": {"events": {"data": []}}}})
    assert wcl.boss_window(w, "B", 9, "Sentinel of Winter") is None
    # dungeon_kills names the dungeon's ranking encounter, takes the lowest key level and keeps the runs that show the boss's death
    put(cache, "{ worldData { expansions { id zones { id name difficulties { id } encounters { id name } } } } }", {"worldData": {
        "expansions": [dict(id=7, zones=[dict(id=55, name="Mythic+ Season 2", difficulties=[dict(id=10)],
                                              encounters=[dict(id=12825, name="Den of Nalorakk")])])]}})
    found = ref.dungeon_kills(w, 3208, 5, None, "Sentinel of Winter", "Den of Nalorakk")
    assert found == [("A", 4, 3, (4000, 9000), "Sentinel of Winter")]


def test_dungeon_difficulties_other_than_mythic_plus_are_refused(ref):
    r = run_cli(ref, "fetch", "3208", "--difficulty", "dungeon-normal", "--offline")
    assert isinstance(r.exception, ref.Fail) and "only Mythic+" in str(r.exception)


# ---------------------------------------------------------------- spawns

def spawn_response(*units):
    """A q_spawns response: units = (gameID, actor id, name, instances, groups)."""
    return {"reportData": {"report": {
        "fights": [{"enemyNPCs": [dict(gameID=g, id=i, instanceCount=n, groupCount=gr, petOwner=None) for g, i, _, n, gr in units]}],
        "masterData": {"actors": [dict(id=i, name=nm, gameID=g, subType="NPC", petOwner=None) for g, i, nm, _, _ in units]}}}}


def test_spawns_rows_come_from_enemy_npcs_and_actors(ref):
    rows = ref.spawns_of(spawn_response((259927, 1, "Boss", 1, 2), (261509, 2, "Amani", 12, 2), (5, 3, "Gone", 0, 0))["reportData"]["report"])
    assert [(r["entry"], r["name"], r["instance_count"], r["group_count"]) for r in rows] == [
        (261509, "Amani", 12, 2), (259927, "Boss", 1, 2), (5, "Gone", 0, 0)]
    assert ref.q_spawns("C", 7).startswith('{ reportData { report(code: "C") { fights(fightIDs: [7]) { enemyNPCs {')


def test_spawn_summary_counts_a_kill_without_the_entry_as_zero(ref):
    kills = [dict(duration_s=120.0, spawns=[dict(entry=1, name="Amani", instance_count=12, group_count=2)]),
             dict(duration_s=60.0, spawns=[dict(entry=1, name="Amani", instance_count=6, group_count=1)]),
             dict(duration_s=60.0, spawns=[dict(entry=2, name="Boss", instance_count=1, group_count=1)])]
    amani = next(r for r in ref.spawn_summary(kills) if r["entry"] == 1)
    assert (amani["per_kill"]["mean"], amani["per_kill"]["min"], amani["per_kill"]["max"]) == (6.0, 0, 12)
    assert (amani["kills_with"], amani["mean_where_present"]) == (2, 9.0)
    assert (amani["per_min"]["mean"], amani["per_min"]["min"], amani["per_min"]["max"]) == (4.0, 0.0, 6.0)   # 6, 6 and 0 a minute


def test_spawns_command_over_ranked_kills(ref, tmp_path, monkeypatch):
    monkeypatch.setattr(ref, "REF_DIR", tmp_path / "ref")
    (tmp_path / "ref").mkdir()
    (tmp_path / "ref" / "3470-raid-finder-x.json").write_text(json.dumps(dict(report="R", fight=7, encounter_name="Nek")))
    cache = tmp_path / "cache"
    rank = lambda code, fid: dict(name="N", size=25, report=dict(code=code, fightID=fid))
    put(cache, ref.q_rankings(3470, 1), {"worldData": {"encounter": {"characterRankings": {"rankings": [rank("K1", 1), rank("K2", 2)]}}}})
    for code, fid, length, units in (("K1", 1, 120000, [(9, 1, "Amani", 12, 2)]), ("K2", 2, 60000, [(8, 2, "Boss", 1, 1)])):
        put(cache, ref.q_fights(code), {"reportData": {"report": {"fights": [
            dict(id=fid, encounterID=3470, difficulty=1, kill=True, startTime=1000, endTime=1000 + length)]}}})
        put(cache, ref.q_spawns(code, fid), spawn_response(*units))
    r = run_cli(ref, "spawns", "3470", "--kills", "2", "--offline", "--cache", str(cache), "--json")
    assert r.exception is None, r.exception
    doc = json.loads(r.stdout)
    amani = next(x for x in doc["summary"] if x["entry"] == 9)
    assert (amani["per_kill"]["mean"], amani["per_kill"]["max"], amani["kills_with"]) == (6.0, 12, 1)
    text = run_cli(ref, "spawns", "3470", "--kills", "2", "--offline", "--cache", str(cache)).stdout
    assert "Amani" in text and "K1#1 120.0 s" in text


def test_offline_fetch_without_the_spawns_response_keeps_none(ref, tmp_path):
    class Offline:
        offline = True

        def query(self, q):
            raise ref.Fail("not cached")
    w = Offline()
    try:
        spawns = ref.spawns_of(ref.report_of(w, ref.q_spawns("C", 7)))
    except ref.Fail:
        spawns = None
    assert spawns is None


# ---------------------------------------------------------------- export

def export_cache(ref, tmp_path, monkeypatch, wipe_first=False):
    """A cache for two ranked kills (K1 after a wipe, K2 clean) and every fetch_fight query stubbed to fixed documents."""
    monkeypatch.setattr(ref, "REF_DIR", tmp_path / "ref")
    cache = tmp_path / "cache"
    rank = lambda code, fid, size=25: dict(name="N", size=size, report=dict(code=code, fightID=fid))
    put(cache, ref.q_rankings(3470, 1), {"worldData": {"encounter": {"characterRankings": {"rankings": [
        rank("K1", 2), rank("K2", 1), rank("K3", 1, 10)]}}}})
    put(cache, ref.q_name(3470), {"worldData": {"encounter": {"name": "Nek'zali the Great"}}})
    fights = {"K1": [dict(id=1, encounterID=3470, difficulty=1, kill=False, startTime=0, endTime=5000),
                     dict(id=2, encounterID=3470, difficulty=1, kill=True, startTime=0, endTime=120000)],
              "K2": [dict(id=1, encounterID=3470, difficulty=1, kill=True, startTime=0, endTime=90000)],
              "K3": [dict(id=1, encounterID=3470, difficulty=1, kill=True, startTime=0, endTime=60000)]}
    for code, fs in fights.items():
        put(cache, ref.q_fights(code), {"reportData": {"report": {"fights": fs}}})
    return cache


def stub_export(ref, monkeypatch):
    calls = []
    monkeypatch.setattr(ref, "fetch_fight", lambda w, code, fid, win=None: calls.append((code, fid)) or {})
    monkeypatch.setattr(ref, "build", lambda enc, diff, size, name, code, fid, d, cd, *a: (
        f"text {code}#{fid}", dict(report=code, fight=fid, encounter=enc, difficulty=diff, size=size)))
    monkeypatch.setattr(ref, "stage_file", lambda code, fid, out, *a: Path(out).write_text("stage"))
    return calls


def test_export_one_fight_writes_named_files_outside_the_reference_dir(ref, tmp_path, monkeypatch):
    cache = export_cache(ref, tmp_path, monkeypatch)
    calls = stub_export(ref, monkeypatch)
    r = run_cli(ref, "export", "--report", "K2", "--fight", "1", "--out", str(tmp_path / "out"), "--offline", "--cache", str(cache))
    assert r.exception is None, r.exception
    names = sorted(p.name for p in (tmp_path / "out").iterdir())
    assert names == ["nekzali-the-great-K2-1.json", "nekzali-the-great-K2-1.stage", "nekzali-the-great-K2-1.txt"] and calls == [("K2", 1)]
    doc = json.loads((tmp_path / "out" / names[0]).read_text())
    assert (doc["encounter"], doc["difficulty"]) == (3470, "raid-finder")
    assert not (tmp_path / "ref").exists()


def test_export_refuses_a_wipe_unless_allowed(ref, tmp_path, monkeypatch):
    cache = export_cache(ref, tmp_path, monkeypatch)
    stub_export(ref, monkeypatch)
    args = ["export", "--report", "K1", "--fight", "1", "--out", str(tmp_path / "out"), "--offline", "--cache", str(cache)]
    r = run_cli(ref, *args)
    assert isinstance(r.exception, ref.Fail) and "--allow-wipe" in str(r.exception)
    assert run_cli(ref, *args, "--allow-wipe", "--no-stage").exception is None


def test_export_ranked_clean_and_default_size_report_each_kill(ref, tmp_path, monkeypatch):
    cache = export_cache(ref, tmp_path, monkeypatch)
    calls = stub_export(ref, monkeypatch)
    r = run_cli(ref, "export", "3470", "--ranked", "2", "--difficulty", "raid finder", "--clean", "--out", str(tmp_path / "out"),
                "--offline", "--cache", str(cache), "--no-stage")
    assert r.exception is None, r.exception
    lines = r.stdout.splitlines()
    assert "rank 1 by dps raid-finder K1#2 120.0 s size 25: skipped, a wipe of the encounter before the kill" in lines
    assert "rank 2 by dps raid-finder K2#1 90.0 s size 25: written" in lines and "rank 3 by dps raid-finder K3#1 60.0 s size 10: written" in lines
    assert calls == [("K2", 1), ("K3", 1)]
    calls.clear()
    r = run_cli(ref, "export", "3470", "--ranked", "3", "--difficulty", "lfr", "--clean", "--default-size", "--out",
                str(tmp_path / "out2"), "--offline", "--cache", str(cache), "--no-stage")
    assert "rank 3 by dps raid-finder K3#1 60.0 s size 10: skipped, size 10 is not 25" in r.stdout and calls == [("K2", 1)]


def test_export_stores_a_whole_mythic_plus_run_with_its_keystone(ref, tmp_path, monkeypatch):
    cache = export_cache(ref, tmp_path, monkeypatch)
    keys = []
    monkeypatch.setattr(ref, "fetch_fight", lambda w, code, fid, win=None: {})
    monkeypatch.setattr(ref, "build", lambda enc, diff, size, name, code, fid, d, cd, keystone=None, *a: keys.append(keystone) or (
        "t", dict(report=code, fight=fid, encounter=enc, difficulty=diff, keystone=keystone)))
    stage = []
    monkeypatch.setattr(ref, "stage_file", lambda *a: stage.append(a))
    put(cache, ref.q_fights("MP"), {"reportData": {"report": {"fights": [
        dict(id=1, encounterID=12825, difficulty=10, kill=True, startTime=0, endTime=1600000)]}}})
    put(cache, ref.q_keystone("MP", 1), {"reportData": {"report": {"fights": [dict(keystoneLevel=24)]}}})
    put(cache, ref.q_name(12825), {"worldData": {"encounter": {"name": "Den of Nalorakk"}}})
    r = run_cli(ref, "export", "--report", "MP", "--fight", "1", "--store", "--offline", "--cache", str(cache))
    assert r.exception is None, r.exception
    assert keys == [24] and [a[:2] for a in stage] == [("MP", 1)]     # its party is staged as a raid's kill is
    doc = json.loads((tmp_path / "ref" / "12825-dungeon-mythic-plus-den-of-nalorakk.json").read_text())
    assert (doc["difficulty"], doc["keystone"]) == ("dungeon-mythic-plus", 24)


def test_export_needs_one_mode(ref, tmp_path):
    r = run_cli(ref, "export", "--out", str(tmp_path), "--offline")
    assert isinstance(r.exception, ref.Fail) and "--report CODE --fight ID" in str(r.exception)


def test_export_refuses_a_fight_of_another_difficulty(ref, tmp_path, monkeypatch):
    cache = export_cache(ref, tmp_path, monkeypatch)
    stub_export(ref, monkeypatch)
    r = run_cli(ref, "export", "--report", "K2", "--fight", "1", "--difficulty", "raid-heroic", "--out", str(tmp_path / "o"),
                "--offline", "--cache", str(cache))
    assert isinstance(r.exception, ref.Fail) and "is raid-finder" in str(r.exception) and "not raid-heroic" in str(r.exception)
    assert run_cli(ref, "export", "--report", "K2", "--fight", "1", "--difficulty", "lfr", "--out", str(tmp_path / "o"),
                   "--offline", "--cache", str(cache), "--no-stage").exception is None


# ---------------------------------------------------------------- several stored references per encounter

def test_store_names_the_first_kill_default_and_skips_a_stored_kill(ref, tmp_path, monkeypatch):
    cache = export_cache(ref, tmp_path, monkeypatch)
    calls = stub_export(ref, monkeypatch)
    args = ["export", "3470", "--ranked", "3", "--difficulty", "lfr", "--clean", "--store", "--offline", "--cache", str(cache), "--no-stage"]
    r = run_cli(ref, *args)
    assert r.exception is None, r.exception
    names = sorted(p.name for p in (tmp_path / "ref").glob("*.json"))
    assert names == ["3470-raid-finder-nekzali-the-great-K3-1.json", "3470-raid-finder-nekzali-the-great.json"]
    assert calls == [("K2", 1), ("K3", 1)]
    assert json.loads((tmp_path / "ref" / "3470-raid-finder-nekzali-the-great.json").read_text())["rank"] == 2
    # a second run fetches nothing again: both are stored
    calls.clear()
    r = run_cli(ref, *args)
    assert calls == [] and "rank 2 by dps raid-finder K2#1 90.0 s size 25: already stored as 3470-raid-finder-nekzali-the-great.json" in r.stdout
    # --replace rewrites the stored files of the kill, not a new name
    r = run_cli(ref, *args, "--replace")
    assert calls == [("K2", 1), ("K3", 1)] and len(list((tmp_path / "ref").glob("*.json"))) == 2


def test_export_needs_out_or_store(ref, tmp_path):
    for extra in ([], ["--out", str(tmp_path), "--store"]):
        r = run_cli(ref, "export", "3470", "--ranked", "1", "--difficulty", "lfr", "--offline", *extra)
        assert isinstance(r.exception, ref.Fail) and "--out DIR or --store" in str(r.exception)


def store_two(ref, tmp_path, monkeypatch):
    monkeypatch.setattr(ref, "REF_DIR", tmp_path)
    monkeypatch.setattr(ref, "ROOT", tmp_path)
    for stem, code, fid, rank, spawns in (("3470-raid-finder-x", "AAA", 22, 1, [dict(entry=7, name="Add", kind="NPC", instance_count=3,
                                                                                    group_count=1, pet_owner=None)]),
                                          ("3470-raid-finder-x-BBB-47", "BBB", 47, 2, None)):
        (tmp_path / f"{stem}.json").write_text(json.dumps(dict(report=code, fight=fid, rank=rank, size=25, duration_s=120.0,
                                                               encounter_name="X", players=[], spawns=spawns)))
        (tmp_path / f"{stem}.txt").write_text(f"text {code}\n")
        (tmp_path / f"{stem}.stage").write_text(f"stage {code}\n")


def test_selecting_a_stored_reference(ref, tmp_path, monkeypatch):
    store_two(ref, tmp_path, monkeypatch)
    assert ref.stored_reference(3470, None)[2]["report"] == "AAA"
    assert ref.stored_reference(3470, None, "BBB#47")[2]["report"] == "BBB"
    assert ref.stored_reference(3470, "raid-finder", "BBB")[2]["fight"] == 47
    for bad in ("CCC#1", "BBB#9", "BBB#x"):
        with pytest.raises(ref.Fail):
            ref.stored_reference(3470, None, bad)
    assert run_cli(ref, "show", "3470").stdout.count("text") == 1 and "text AAA" in run_cli(ref, "show", "3470").stdout
    assert "text BBB" in run_cli(ref, "show", "3470", "--ref", "BBB#47").stdout
    assert run_cli(ref, "path", "3470", "--ref", "BBB#47").stdout.strip() == str(tmp_path / "3470-raid-finder-x-BBB-47.stage")
    assert run_cli(ref, "path", "3470").stdout.strip() == str(tmp_path / "3470-raid-finder-x.stage")


def test_a_stored_raider_io_run_names_its_reference(ref, tmp_path, monkeypatch):
    store_two(ref, tmp_path, monkeypatch)
    for f in list(tmp_path.glob("3470-raid-finder-x-BBB-47.*")):
        f.rename(tmp_path / ("12825-dungeon-mythic-plus-x-BBB-47" + f.suffix))
    mplus = tmp_path / "mplus"
    (mplus / "den").mkdir(parents=True)
    monkeypatch.setattr(ref, "MPLUS_DIR", mplus)
    (mplus / "den" / "77.json").write_text(json.dumps(dict(wcl=dict(status="matched", encounter_id=12825, report="BBB", fight=47))))
    (mplus / "den" / "78.json").write_text(json.dumps(dict(wcl=dict(status="no log"))))
    stage = tmp_path / "12825-dungeon-mythic-plus-x-BBB-47.stage"
    assert run_cli(ref, "path", "run:77").stdout.strip() == str(stage)
    assert "no Warcraft Logs fight" in str(run_cli(ref, "path", "run:78").exception)
    assert "raider.io run 79 is not stored; tools/mplus-ref/mplus-ref save 79" in str(run_cli(ref, "path", "run:79").exception)
    assert ref.reference_of("3470@lfr:AAA")["report"] == ref.reference_of("3470")["report"] == "AAA"
    stage.unlink()
    assert "wcl-ref rebuild run:77 --stage" in str(run_cli(ref, "path", "run:77").exception)
    for bad in ("run:x", "nalorakk"):
        with pytest.raises(ref.Fail):
            ref.reference_of(bad)


def test_rebuild_writes_the_named_references_and_their_stages(ref, tmp_path, monkeypatch):
    store_two(ref, tmp_path, monkeypatch)
    for f in tmp_path.glob("*.json"):
        f.write_text(json.dumps(json.loads(f.read_text()) | dict(keystone=24)))
    staged = []
    monkeypatch.setattr(ref, "fetch_fight", lambda w, code, fid, win=None: {})
    monkeypatch.setattr(ref, "build", lambda enc, diff, size, name, code, fid, d, cd, keystone=None, *a: ("t", dict(report=code, fight=fid, size=size, keystone=keystone)))
    monkeypatch.setattr(ref, "stage_file", lambda code, fid, out, *a: staged.append((code, out.name)))
    r = run_cli(ref, "rebuild", "3470:BBB#47", "--stage", "--cache", str(tmp_path / "cache"))
    assert r.exception is None, r.exception
    assert staged == [("BBB", "3470-raid-finder-x-BBB-47.stage")]     # a keystone run's too, and no other reference's
    staged.clear()
    assert run_cli(ref, "rebuild", "3470", "--cache", str(tmp_path / "cache")).exception is None and not staged

    def refuse(code, *a):
        raise ref.Fail("cannot be staged as logged")
    monkeypatch.setattr(ref, "stage_file", refuse)
    assert "not rebuilt" in str(run_cli(ref, "rebuild", "3470", "--stage", "--cache", str(tmp_path / "cache")).exception)


def test_no_default_needs_a_selector(ref, tmp_path, monkeypatch):
    store_two(ref, tmp_path, monkeypatch)
    (tmp_path / "3470-raid-finder-x.json").rename(tmp_path / "3470-raid-finder-x-AAA-22.json")
    with pytest.raises(ref.Fail, match="no default"):
        ref.stored_reference(3470, None)
    assert ref.stored_reference(3470, None, "AAA#22")[2]["report"] == "AAA"


def test_list_marks_the_default(ref, tmp_path, monkeypatch):
    store_two(ref, tmp_path, monkeypatch)
    out = run_cli(ref, "list", "3470", "--difficulty", "lfr").stdout.splitlines()
    assert out[1].split() == ["3470", "raid-finder", "AAA#22", "1", "?", "120.0", "s", "25", "default"]
    assert out[2].split() == ["3470", "raid-finder", "BBB#47", "2", "?", "120.0", "s", "25"]
    assert isinstance(run_cli(ref, "list", "999").exception, ref.Fail)


def test_spawns_reads_a_stored_kill_from_the_store(ref, tmp_path, monkeypatch):
    store_two(ref, tmp_path, monkeypatch)
    cache = tmp_path / "cache"
    put(cache, ref.q_rankings(3470, 1), {"worldData": {"encounter": {"characterRankings": {"rankings": [
        dict(name="N", size=25, report=dict(code="AAA", fightID=22))]}}}})   # no fight or spawn response cached: the store answers
    r = run_cli(ref, "spawns", "3470", "--kills", "1", "--offline", "--cache", str(cache), "--json")
    assert r.exception is None, r.exception
    doc = json.loads(r.stdout)
    assert doc["kills"][0]["stored"] and doc["summary"][0]["entry"] == 7
    r = run_cli(ref, "spawns", "3470", "--ref", "AAA#22", "--offline", "--cache", str(cache), "--json")
    assert json.loads(r.stdout)["kills"][0]["report"] == "AAA"
    r = run_cli(ref, "spawns", "3470", "--ref", "BBB#47", "--offline", "--cache", str(cache))
    assert isinstance(r.exception, ref.Fail) and "without spawns" in str(r.exception)


def test_fetch_replaces_only_the_default(ref, tmp_path, monkeypatch):
    store_two(ref, tmp_path, monkeypatch)
    assert [p.name for p in ref.existing(3470, "raid-finder")] == ["3470-raid-finder-x.json"]


def test_a_stem_with_report_and_fight_parses_as_its_encounter_and_difficulty(ref):
    assert ref.parse_stem("3470-raid-finder-nekzali-D6ztC3fcP7Vm8gkG-47") == (3470, "raid-finder")


# ---------------------------------------------------------------- ranking by execution

def fight_rank(code, fid, size=25, duration=100000):
    return dict(report=dict(code=code, fightID=fid), duration=duration, size=size)


def test_ranked_kills_default_to_execution_fight_rankings(ref, tmp_path):
    cache = tmp_path / "cache"
    assert ref.q_fight_rankings(3470, 1, "execution") == \
        "{ worldData { encounter(id: 3470) { fightRankings(difficulty: 1, metric: execution) } } }"
    put(cache, ref.q_fight_rankings(3470, 1, "execution"), {"worldData": {"encounter": {"fightRankings": {"rankings": [
        fight_rank("E1", 3), fight_rank("E2", 16, 24), fight_rank("E3", 2)]}}}})
    put(cache, ref.q_fight_rankings(3470, 1, "speed"), {"worldData": {"encounter": {"fightRankings": {"rankings": [
        fight_rank("S1", 1)]}}}})
    w = ref.make_client(cache, 0, False, True)
    assert ref.ranked_kills(w, 3470, "raid-finder", 2) == [("E1", 3, None), ("E3", 2, None)]
    assert ref.ranked_kills(w, 3470, "raid-finder", 2, rank_by="speed") == [("S1", 1, None)]


def test_export_ranked_by_execution_records_rank_and_ranking(ref, tmp_path, monkeypatch):
    cache = export_cache(ref, tmp_path, monkeypatch)
    put(cache, ref.q_fight_rankings(3470, 1, "execution"), {"worldData": {"encounter": {"fightRankings": {"rankings": [
        fight_rank("K2", 1)]}}}})
    stub_export(ref, monkeypatch)
    r = run_cli(ref, "export", "3470", "--ranked", "1", "--difficulty", "lfr", "--store", "--rank-by", "execution", "--offline", "--cache", str(cache), "--no-stage")
    assert r.exception is None, r.exception
    assert "rank 1 by execution raid-finder K2#1 90.0 s size 25: written" in r.stdout
    doc = json.loads(next((tmp_path / "ref").glob("*.json")).read_text())
    assert (doc["rank"], doc["rank_by"]) == (1, "execution")


def test_stack_sh_resolves_references_to_one_composed_file_of_separate_raids(tmp_path):
    """`stack.sh stage --ref` helper against the stored references: one .stage per reference, several composed with no shared bot name."""
    import subprocess
    root = CLI.parents[2]
    script = f'ROOT={root}; eval "$(sed -n "/^stage_ref_file() {{/,/^}}/p" {root}/stack.sh)"; stage_ref_file "$@"'
    run = lambda *a: subprocess.run(["bash", "-c", script, "x", *a], capture_output=True, text=True, env={**os.environ, "TMPDIR": str(tmp_path)})
    one = run("3470:4FPYv9xTKHgcLfrM#2")
    assert one.returncode == 0 and one.stdout.strip().endswith("3470-raid-finder-nekzali-4FPYv9xTKHgcLfrM-2.stage")
    assert run("3470").stdout.strip().endswith("3470-raid-finder-nekzali.stage")
    two = run("3470", "3470:4FPYv9xTKHgcLfrM#2", "3470:vNkXcCVTYx2p8BZD#3")
    assert two.returncode == 0, two.stderr
    text = Path(two.stdout.strip()).read_text()
    raids = [l for l in text.splitlines() if l.startswith("raid ")]
    names = [n for r in raids for n in r[5:].split(",")]
    assert len(raids) == 3 and len(names) == 75 and len({n.lower() for n in names}) == 75
    party = run("run:26968381")
    assert party.returncode == 0 and "keystone_route blood" in Path(party.stdout.strip()).read_text()
    both = Path(run("run:26968381", "3470", "run:27217303").stdout.strip()).read_text()
    assert (len(re.findall("(?m)^party ", both)), len(re.findall("(?m)^raid ", both))) == (2, 1)
    assert run("run:1").returncode == 1 and run("run:26968381", "run:26968381").returncode == 1
    assert run("3470", "3470").returncode == 1 and run("3470:ZZZ#1").returncode == 1


def test_stored_raid_finder_stages_enter_their_finder_wing_at_once():
    """Every stored raid finder .stage has a `finder` line under its raid block; the Nek'zali ones name wing 3316 (The Soulcoilers)."""
    stages = sorted((CLI.parents[2] / "docs" / "reference" / "wcl").glob("*-raid-finder-*.stage"))
    assert stages
    for f in stages:
        lines = f.read_text().splitlines()
        raid = [i for i, l in enumerate(lines) if l.startswith("raid ")]
        assert len(raid) == 1 and lines[raid[0] + 1].startswith("  finder"), f.name
        if f.name.startswith("3470-"):
            assert lines[raid[0] + 1] == "  finder 3316", f.name
        else:
            assert re.fullmatch(r"  finder 331[6-9]", lines[raid[0] + 1]), f.name   # the wing that holds the encounter


def test_stage_file_keeps_the_finder_line_stage_library_writes(ref, tmp_path, monkeypatch):
    """`stage_file` is `stage-library from-report`: its output, finder line included, is the .stage."""
    fake = tmp_path / "from-report"
    fake.write_text('#!/usr/bin/env bash\nout=""\nwhile [ $# -gt 0 ]; do [ "$1" = --out ] && out="$2"; shift; done\n'
                    'printf "raid A,B\\n  finder 3316\\n" > "$out"\n')
    fake.chmod(0o755)
    monkeypatch.setattr(ref, "STAGE_LIBRARY", fake)
    out = tmp_path / "x.stage"
    ref.stage_file("K1", 2, out, True, tmp_path, 1, False, {"players": []})
    assert out.read_text() == "raid A,B\n  finder 3316\n"


# ---------------------------------------------------------------- off-role players (the finder_role pick, shared with stage-library and telemetry)

def seat_player(name, spec, casts, taken=0, healed=0, taunt=False):
    counts = {"1": dict(name="Melee", n=casts)}
    if taunt:
        counts["355"] = dict(name="Taunt", n=1)
    return dict(name=name, spec=spec, cast_counts=counts, damage_taken=dict(amount=taken), healing_done=dict(amount=healed))


def test_off_role_pick_on_the_vnkxc_nekzali_reference(ref):
    doc = json.loads((ref.REF_DIR / "3470-raid-finder-nekzali-vNkXcCVTYx2p8BZD-3.json").read_text())
    picks, note = ref.wcllib.off_role_players(doc["players"], (2, 5, 18))   # the seats of wing 3316
    assert note is None
    # three tank specs: Growl is the only taunt cast; Blood (91 casts) has fewer casts than Protection (180)
    assert {k: v[0] for k, v in picks.items()} == {"DeathKnight-Blood 1": "dps"}
    assert "no taunt cast, 91 casts" in picks["DeathKnight-Blood 1"][1]


def test_off_role_pick_stored_references(ref):
    for stem, seats, want in (("4FPYv9xTKHgcLfrM-2", (2, 5, 18), "healer"), ("", (2, 5, 18), "dps")):   # "": the default, YrXcwT3CxzbGtPQg#1
        doc = json.loads((ref.REF_DIR / f"3470-raid-finder-nekzali{'-' + stem if stem else ''}.json").read_text())
        picks, note = ref.wcllib.off_role_players(doc["players"], seats)
        assert note is None and {v[0] for v in picks.values()} == {want}, stem
        assert len(picks) == (1 if want == "healer" else 2), stem
    fits = json.loads((ref.REF_DIR / "3470-raid-finder-nekzali-c8N64RMyFKbCwGJD-2.json").read_text())
    assert ref.wcllib.off_role_players(fits["players"], (2, 5, 18)) == ({}, None)


def test_off_role_pick_rules(ref):
    w = ref.wcllib
    tanks = [seat_player("a", "Warrior-Protection", 50, taunt=True), seat_player("b", "DeathKnight-Blood", 300),
             seat_player("c", "Druid-Guardian", 200, taunt=True), seat_player("d", "Paladin-Protection", 120, taken=5)]
    # no taunt first (b), then the fewest casts; with equal casts the least damage taken
    picks, _ = w.off_role_players(tanks, (2, 0, 2))
    assert sorted(picks) == ["b", "d"] and {v[0] for v in picks.values()} == {"dps"}
    tie = [seat_player("x", "Warrior-Protection", 10, taken=9), seat_player("y", "DeathKnight-Blood", 10, taken=2)]
    assert list(w.off_role_players(tie, (1, 0, 1))[0]) == ["y"]
    healers = [seat_player("h1", "Priest-Holy", 40, healed=9), seat_player("h2", "Priest-Discipline", 40, healed=3),
               seat_player("h3", "Shaman-Restoration", 90)]
    # the least healing done first (h3 has none logged), the fewest casts on a tie
    assert list(w.off_role_players(healers, (0, 2, 1))[0]) == ["h3"]
    healers[2] = seat_player("h3", "Shaman-Restoration", 90, healed=3)
    assert list(w.off_role_players(healers, (0, 2, 1))[0]) == ["h2"]
    # too many damage specs, a healer short: a damage spec of a class that can heal, the fewest casts
    damage = [seat_player("m", "Mage-Arcane", 5), seat_player("r", "Paladin-Retribution", 80), seat_player("f", "Druid-Feral", 60),
              seat_player("hp", "Priest-Holy", 70)]
    picks, _ = w.off_role_players(damage, (0, 2, 2))
    assert {k: v[0] for k, v in picks.items()} == {"f": "healer"}
    # seats are a role that the class cannot take: nothing is picked and the note says why
    picks, note = w.off_role_players([seat_player("a", "Warrior-Protection", 5), seat_player("b", "Warrior-Arms", 5)], (0, 1, 1))
    assert picks == {} and "no assignment fits" in note
    picks, note = w.off_role_players(tanks, (1, 0, 1))
    assert picks == {} and "no assignment fits" in note
    assert w.off_role_players(tanks, (4, 0, 0)) == ({}, None)


def stage_tail(name):
    """The group block's property lines of a stored reference .stage (the lines after its `raid`/`party` line)."""
    lines = (CLI.parents[2] / "docs" / "reference" / "wcl" / name).read_text().splitlines()
    last = max(i for i, l in enumerate(lines) if l.startswith(("raid ", "party ")))
    return lines[last + 1:]


def test_stored_venomous_abyss_stages_enter_their_wing_and_clear_the_bosses_before(ref):
    # raid finder wing 3316 (Nek'zali, The Twin Fangs), 3317 (Entombed Sentinels, Vashnik), 3318, 3319
    assert stage_tail("3455-raid-finder-vashnik.stage") == ["  finder 3317", "  cleared 3445"]
    twin = stage_tail("3421-raid-finder-twin-fangs.stage")
    assert twin[0] == "  finder 3316" and twin[1].startswith("  cleared 3470") and len(twin) == 3
    assert twin[2].startswith("  worldstate 31740 5  # Fury of the Dead week 5, 2026-10-")
    assert stage_tail("3421-raid-finder-twin-fangs-c8N64RMyFKbCwGJD-7.stage")[2].startswith("  worldstate 31740 7  # ")
    assert stage_tail("3470-raid-finder-nekzali.stage") == ["  finder 3316"]
    assert stage_tail("3445-raid-finder-entombed-sentinels.stage") == ["  finder 3317"]
    assert stage_tail("3492-raid-finder-ulatek.stage") == ["  finder 3319", "  cleared 3429"]
    # a report that starts at the fight: the journal order's bosses, said in a comment
    fallback = stage_tail("3420-raid-finder-sszorak.stage")
    assert fallback[0] == "  finder 3318" and fallback[1].startswith("  cleared 3497  # ") and "journal order" in fallback[1]


def utc_ms(*a):
    import datetime
    return int(datetime.datetime(*a, tzinfo=datetime.timezone.utc).timestamp() * 1000)


def test_weekly_buff_percent_by_reset(ref):
    reset = utc_ms(2026, 9, 15, 15)
    assert ref.weekly_buff(3421, reset - 1) is None
    assert ref.weekly_buff(3421, reset) == (31740, 1, 1, "Fury of the Dead")
    assert ref.weekly_buff(3421, reset + 7 * 86400000 - 1)[1:3] == (1, 1)
    assert ref.weekly_buff(3421, reset + 7 * 86400000)[1:3] == (2, 2)
    assert ref.weekly_buff(3421, utc_ms(2026, 10, 14, 20))[1:3] == (5, 5)
    assert ref.weekly_buff(3421, utc_ms(2026, 11, 1, 3))[1:3] == (7, 7)
    assert ref.weekly_buff(3421, utc_ms(2027, 6, 1))[1:3] == (37, 15)   # capped
    assert ref.weekly_buff(3208, reset) is None   # a map without the buff


def test_worldstate_line_follows_cleared_or_finder(ref, tmp_path):
    doc = dict(encounter_id=3421, report_start_ms=utc_ms(2026, 10, 14, 19), fight_start_ms=60000)
    st = tmp_path / "a.stage"
    st.write_text("bot x\n\nraid x\n  finder 3316\n  cleared 3470\n")
    ref.add_worldstate(st, doc)
    ref.add_worldstate(st, doc)   # idempotent
    assert st.read_text() == ("bot x\n\nraid x\n  finder 3316\n  cleared 3470\n"
                              "  worldstate 31740 5  # Fury of the Dead week 5, 2026-10-14\n")
    st.write_text("raid x\n  finder 3316\n")
    ref.add_worldstate(st, doc)
    assert st.read_text().splitlines()[2].startswith("  worldstate 31740 5")
    st.write_text("raid x\n  finder 3316\n")
    ref.add_worldstate(st, dict(doc, encounter_id=3208))
    assert st.read_text() == "raid x\n  finder 3316\n"


def test_report_fights_query_is_the_text_stage_library_sends(ref):
    loader = importlib.machinery.SourceFileLoader("stage_library_for_ref", str(CLI.parents[1] / "stage-library" / "stage-library"))
    sl = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(sl)
    assert sl.q_fights("AbC12345") == ref.q_fights("AbC12345")


# ---------------------------------------------------------------- damage by target per phase, enemy unit lifetimes

def test_phase_windows_and_damage_by_target(ref):
    f = dict(startTime=1000, endTime=101000, phaseTransitions=[dict(id=1, startTime=1000), dict(id=2, startTime=41000)])
    assert ref.phase_windows(f) == [(1, 1000, 41000), (2, 41000, 101000)]
    assert ref.phase_windows(dict(startTime=0, endTime=5)) == []
    tables = [[dict(guid=9, name="Boss", total=300), dict(guid=8, name="Add", total=100)], [dict(guid=9, name="Boss", total=60)]]
    got = ref.phase_damage(f, tables)
    assert [(p["phase"], p["start_s"], p["end_s"], p["amount"]) for p in got] == [(1, 0.0, 40.0, 400), (2, 40.0, 100.0, 60)]
    assert [(t["entry"], t["amount"], t["per_s"]) for t in got[0]["targets"]] == [(9, 300, 7.5), (8, 100, 2.5)]
    assert got[1]["targets"][0]["per_s"] == 1.0


def test_unit_lifetimes_per_entry_with_alive_units(ref):
    dmg = [dict(targetID=5, targetInstance=1, timestamp=11000), dict(targetID=5, targetInstance=1, timestamp=12000),
           dict(targetID=5, targetInstance=2, timestamp=13000), dict(targetID=5, targetInstance=3, timestamp=21000),
           dict(targetID=6, targetInstance=1, timestamp=1000), dict(targetID=77, targetInstance=1, timestamp=1500)]
    deaths = [dict(targetID=5, targetInstance=1, timestamp=21000), dict(targetID=5, targetInstance=2, timestamp=43000)]
    rows = ref.unit_lifetimes(1000, 100.0, {5: (261509, "Amani"), 6: (259927, "Boss")}, dmg, deaths)   # actor 77 is no NPC of the fight
    amani, boss = rows
    assert (amani["entry"], amani["n"], amani["alive_at_kill"], amani["median_lifetime_s"]) == (261509, 3, 1, 20.0)
    first, second, third = amani["units"]
    assert (first["first_s"], first["death_s"], first["lifetime_s"]) == (10.0, 20.0, 10.0)
    assert (second["lifetime_s"], third["alive"], third["death_s"], third["lifetime_s"]) == (30.0, True, None, 80.0)   # alive: to the end
    assert (boss["n"], boss["alive_at_kill"], boss["median_lifetime_s"]) == (1, 1, None)


def test_phase_and_unit_query_texts_are_stable(ref):
    assert ref.q_target_table("C", 7, (10, 20)) == ('{ reportData { report(code: "C") { table(dataType: DamageDone, hostilityType: '
                                                    'Friendlies, viewBy: Target, fightIDs: [7], startTime: 10, endTime: 20) } } }')
    assert ref.q_unit_events("C", 7, "Deaths", None, 99) == ('{ reportData { report(code: "C") { events(dataType: Deaths, '
                                                              'hostilityType: Enemies, fightIDs: [7], limit: 10000) { data nextPageTimestamp } } } }')
    # a later page names its end: a startTime alone returns no events
    assert "startTime: 50, endTime: 99" in ref.q_unit_events("C", 7, "DamageTaken", 50, 99)


def test_write_keeps_stored_phases_and_adds_when_the_rebuild_lacks_them(ref, tmp_path):
    stem = tmp_path / "3470-raid-finder-x"
    doc = dict(report="A", fight=1, damage_done=dict(phases=[dict(phase=1)]), adds=[dict(entry=1)])
    ref.write(stem, "t\n", doc)
    ref.write(stem, "t\n", dict(report="A", fight=1, damage_done=dict(amount=1)))
    kept = json.loads(stem.with_suffix(".json").read_text())
    assert kept["damage_done"]["phases"] == [dict(phase=1)] and kept["adds"] == [dict(entry=1)]


def test_every_page_of_a_paged_query_names_the_fights_end(ref):
    """A later page with a startTime and no endTime returns nothing: every paged query names the end from its second page on."""
    builders = [lambda s, e: ref.q_events("C", 7, s, None, e), lambda s, e: ref.q_enemy_casts("C", 7, s, None, e),
                lambda s, e: ref.q_interrupts("C", 7, s, None, e), lambda s, e: ref.q_kick_casts("C", 7, s, None, e),
                lambda s, e: ref.q_buff_events("C", 7, 10060, s, None, e), lambda s, e: ref.q_ability_events("C", 7, [1], s, None, e),
                lambda s, e: ref.q_unit_events("C", 7, "Deaths", s, e)]
    for build in builders:
        assert "endTime" not in build(None, 99) and "startTime: 50, endTime: 99" in build(50, 99)

    class Pages:
        def __init__(self):
            self.queries = []

        def query(self, q):
            self.queries.append(q)
            n = len(self.queries)
            page = dict(data=[n], nextPageTimestamp=10 * n if n < 3 else None)
            return dict(reportData=dict(report=dict(events=page)))

    w = Pages()
    assert ref.paged(w, lambda s, e: ref.q_events("C", 7, s, None, e), 99) == [1, 2, 3]
    assert "startTime" not in w.queries[0] and all("endTime: 99" in q for q in w.queries[1:])


def test_enemy_cast_times_keep_the_begincast_of_a_bar_that_never_completed(ref):
    boss = dict(sourceID=1, sourceInstance=0)
    evs = [dict(type="begincast", timestamp=1000, abilityGameID=5, **boss), dict(type="cast", timestamp=3000, abilityGameID=5, **boss),
           dict(type="begincast", timestamp=5000, abilityGameID=5, **boss),                     # the caster died: no cast
           dict(type="begincast", timestamp=7000, abilityGameID=5, sourceID=2, sourceInstance=0),
           dict(type="cast", timestamp=9000, abilityGameID=5, sourceID=2, sourceInstance=0),
           dict(type="cast", timestamp=4000, abilityGameID=6, **boss)]                         # instant: no begincast
    casts, starts = ref.enemy_cast_times(evs, 0)
    assert casts == {5: [3.0, 9.0], 6: [4.0]}
    assert starts == {5: [1.0, 5.0, 7.0], 6: [4.0]}


def test_event_row_keeps_the_stack_count(ref):
    units, names = {1: "Boss", 2: "Priest-Discipline#2"}, {1290336: "Eternal Venom"}
    row = ref.event_row(dict(timestamp=1500, type="applydebuffstack", sourceID=1, targetID=2, abilityGameID=1290336, stack=3),
                        1000, units, names)
    assert (row["t_s"], row["type"], row["target"], row["stack"]) == (0.5, "applydebuffstack", "Priest-Discipline#2", 3)
    assert "stack" not in ref.event_row(dict(timestamp=1000, type="damage", sourceID=1, targetID=2, abilityGameID=1290336,
                                             amount=5), 1000, units, names)
