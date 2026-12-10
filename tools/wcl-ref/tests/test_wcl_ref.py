"""Offline tests for tools/wcl-ref/wcl-ref: a fixture response cache, no network, no DB2, no game stack.

Run: uv run --quiet --with pytest --with click python -m pytest -q -p no:cacheprovider tools/wcl-ref/tests
"""
import gzip
import hashlib
import importlib.machinery
import importlib.util
import json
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
    assert ref.parse_stem("3470-raid-finder-nekzali") == (3470, "raid finder")
    assert ref.parse_stem("3470-mythic-nekzali") == (3470, "mythic")
    assert ref.parse_stem("1234-dungeon-mythic-plus-some-boss") == (1234, "dungeon mythic+")
    assert ref.parse_stem("1234-dungeon-mythic-some-boss") == (1234, "dungeon mythic")
    assert ref.slugify("Nek'zali the Soulcoiler") == "nekzali-the-soulcoiler"
    # the game's DifficultyID and Warcraft Logs' difficulty of each name
    assert [ref.DIFFICULTIES[n][:2] for n in ("raid finder", "normal", "heroic", "mythic")] == [(1, 17), (3, 14), (4, 15), (5, 16)]
    assert ref.DIFFICULTIES["dungeon mythic+"][:2] == (10, 8)


def test_roles(ref):
    assert {ref.role_of(s) for s in ref.TANKS} == {"tank"} and len(ref.TANKS) == 6
    assert {ref.role_of(s) for s in ref.HEALERS} == {"healer"} and len(ref.HEALERS) == 7
    assert ref.role_of("Warrior-Arms") == ref.role_of("Evoker-Augmentation") == "dps"


def test_cooldown_rule(ref):
    c = ref.Cooldowns.__new__(ref.Cooldowns)
    c.cd = {1: 120000, 2: 90000, 3: 59999, 11: 120000, 21: 120000, 22: 30000, 31: 60000, 32: 0}
    c.names = {1: "Own", 2: "Cat", 3: "Short", 10: "Twin", 11: "Twin", 20: "Mixed", 21: "Mixed", 22: "Mixed", 30: "Zero",
               31: "Zero", 32: "Zero", 40: "Alone"}
    c.by_name = {}
    for sid, ms in c.cd.items():
        c.by_name.setdefault(c.names[sid], []).append(ms)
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
    events = [dict(type="cast", sourceID=2, abilityGameID=500), dict(type="cast", sourceID=2, abilityGameID=500),
              dict(type="cast", sourceID=2, abilityGameID=501), dict(type="begincast", sourceID=2, abilityGameID=500),
              dict(type="cast", sourceID=9, abilityGameID=500), dict(type="cast", sourceID=1, abilityGameID=777)]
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


def test_legacy_cache_is_rekeyed_and_pick_rule(ref, tmp_path):
    legacy, cache = tmp_path / "wcl", tmp_path / "warcraftlogs"
    legacy.mkdir()

    def old(query, variables, data):
        key = hashlib.sha256(json.dumps([query, variables], sort_keys=True).encode()).hexdigest()
        (legacy / (key + ".json")).write_text(json.dumps({"data": data}))

    rankings = [dict(size=10, report=dict(code="SMALL", fightID=1)),
                dict(size=25, report=dict(code="WIPED", fightID=5)),
                dict(size=25, report=dict(code="CLEAN", fightID=3))]
    text, old_pair = ref.q_rankings(3470, 1)
    old(*old_pair, {"worldData": {"encounter": {"characterRankings": {"rankings": rankings}}}})
    fights = {"WIPED": [dict(id=4, encounterID=3470, difficulty=1, kill=False, startTime=0, endTime=1),
                        dict(id=5, encounterID=3470, difficulty=1, kill=True, startTime=0, endTime=1)],
              "CLEAN": [dict(id=2, encounterID=3470, difficulty=3, kill=False, startTime=0, endTime=1),   # another difficulty
                        dict(id=3, encounterID=3470, difficulty=1, kill=True, startTime=0, endTime=1)]}
    for code, fs in fights.items():
        old(*ref.q_fights(code)[1], {"reportData": {"report": {"fights": fs}}})
    w = ref.Wcl(cache, offline=True, legacy=legacy)
    # the size-10 ranking is skipped, the report with a wipe before its kill is skipped, the clean one is the reference
    assert ref.pick(w, 3470, 1, 25) == ("CLEAN", 3)
    assert w.imported == 3 and w.live == 0
    # the responses now sit under the new keys: a second client without the legacy cache reads them
    w2 = ref.Wcl(cache, offline=True)
    assert ref.pick(w2, 3470, 1, 25) == ("CLEAN", 3) and w2.imported == 0
    # another difficulty has no earlier cache entry and offline refuses to query
    with pytest.raises(ref.Fail, match="not cached"):
        ref.pick(w2, 3470, 3, 25)


def test_query_texts_are_stable(ref):
    # the text is the cache key: a change here orphans every stored response
    assert ref.q_table("C", 7, "Healing")[0] == '{ reportData { report(code: "C") { table(dataType: Healing, fightIDs: [7]) } } }'
    assert ref.q_events("C", 7, None)[0] == ('{ reportData { report(code: "C") { events(dataType: Casts, hostilityType: Friendlies, '
                                             'fightIDs: [7], limit: 10000) { data nextPageTimestamp } } } }')
    assert "startTime: 99" in ref.q_events("C", 7, 99)[0]
    new, (old_text, variables) = ref.q_combined("C", 7)
    assert 'report(code:"C")' in new and "[7]" in new and "$" not in new
    assert variables == {"c": "C", "f": [7]} and "$f" in old_text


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
    with pytest.raises(ref.BudgetExhausted, match="resets in 120 s"):
        w.ask(*ref.q_name(1))
    assert len(calls) == 1 and "rateLimitData" in calls[0]       # no data query was sent


def test_players_carry_abilities_stats_and_received_buffs(ref):
    ab = lambda guid, name, total: dict(guid=guid, name=name, total=total)
    e = lambda i, name, icon, total, abilities, active: dict(id=i, name=name, icon=icon, total=total, itemLevel=300, activeTime=active,
                                                              abilities=abilities)
    tables = dict(
        Healing=dict(totalTime=100000, entries=[e(1, "Pp", "Priest-Discipline", 5_000_000, [ab(9, "Penance", 900_000)], 90000)]),
        DamageDone=dict(totalTime=100000, entries=[e(1, "Pp", "Priest-Discipline", 1_000_000, [ab(8, "Smite", 600_000), ab(9, "Penance", 400_000)], 80000),
                                                   e(2, "Ww", "Warrior-Arms", 9_000_000, [ab(7, "Slam", 300)], 95000)]),
        DamageTaken=dict(totalTime=100000, entries=[]), Casts=dict(totalTime=100000, entries=[]))
    cast = lambda src, sid: dict(type="cast", sourceID=src, abilityGameID=sid)
    events = [cast(1, 8)] * 4 + [cast(1, 9)] * 3 + [cast(1, 10060)]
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
    r = CliRunner().invoke(ref.cli, ["fetch", "3470", "--difficulty", "heroic", "--offline", "--cache", str(tmp_path / "c"),
                                     "--legacy-cache", str(tmp_path / "l")], standalone_mode=False)
    assert isinstance(r.exception, ref.Fail) and "not cached" in str(r.exception)


def test_rebuild_help_names_exit_code_two(ref):
    from click.testing import CliRunner
    out = CliRunner().invoke(ref.cli, ["rebuild", "--help"]).output
    assert "exit 2" in out and "--online" in out and "exit 1" not in out


def test_buff_query_texts_are_stable(ref):
    assert ref.q_buff_events("C", 7, 10060, None)[0] == (
        '{ reportData { report(code: "C") { events(dataType: Buffs, hostilityType: Friendlies, fightIDs: [7], abilityID: 10060, '
        'limit: 10000) { data nextPageTimestamp } } } }')
    assert ref.q_details("C", 7)[0] == '{ reportData { report(code: "C") { playerDetails(fightIDs: [7], includeCombatantInfo: true) } } }'
