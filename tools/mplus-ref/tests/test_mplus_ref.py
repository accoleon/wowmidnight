"""Offline tests for tools/mplus-ref/mplus-ref: recorded fixtures (anonymized), fake transports, no network, no model call.

Run: tools/mplus-ref/tests/selftest.sh
"""
import gzip
import importlib.machinery
import importlib.util
import json
from pathlib import Path

import pytest
from click.testing import CliRunner

HERE = Path(__file__).resolve().parent
CLI = HERE.parent / "mplus-ref"
FIX = HERE / "fixtures"


@pytest.fixture(scope="module")
def mp():
    loader = importlib.machinery.SourceFileLoader("mplus_ref_cli", str(CLI))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("mplus_ref_cli", loader))
    loader.exec_module(mod)
    return mod


@pytest.fixture
def details():
    return json.loads((FIX / "run_details.json").read_text())


def report(mp, details, code="AbC", end_delta_ms=500, level=None, enc=12825):
    _, end = mp.run_window_ms(details)
    start = end - 1_700_000
    return dict(code=code, startTime=start, fights=[dict(
        id=3, encounterID=enc, name="Den of Nalorakk", startTime=8_000, endTime=1_700_000 + end_delta_ms,
        keystoneLevel=level or details["mythic_level"], keystoneTime=details["clear_time_ms"], keystoneBonus=1)])


def test_labels_and_anonymize(mp, details):
    labels = mp.roster_labels(details["roster"])
    assert sorted(labels.values()) == ["Druid-Feral 1", "Monk-Brewmaster 1", "Rogue-Outlaw 1", "Shaman-Restoration 1",
                                       "Warrior-Arms 1"]
    twin = details["roster"] + [dict(character=dict(details["roster"][0]["character"], name="Other"))]
    assert mp.roster_labels(twin)["Other"] == "Shaman-Restoration 2"
    out = mp.anonymize([{"character": details["roster"][0]["character"], "at": 5}], labels)
    assert out == [{"player": "Shaman-Restoration 1", "at": 5}]


def test_match_fights(mp, details):
    good = report(mp, details, "Good", 500)
    other = report(mp, details, "Also", -4000)
    far = report(mp, details, "Far", 9000)
    wrong_level = report(mp, details, "Level", 0, level=details["mythic_level"] + 1)
    wrong_boss = report(mp, details, "Boss", 0, enc=1)
    got = mp.match_fights(details, [far, other, wrong_level, good, wrong_boss], 12825)
    assert [(m["report"], m["fight"]) for m in got] == [("Good", 3), ("Also", 3)]
    assert got[0]["end_delta_s"] == 0.5 and got[0]["keystone_time_delta_ms"] == 0
    assert mp.match_fights(details, [far, wrong_boss], 12825) == []


def test_clock_and_pulls(mp, details):
    match = mp.match_fights(details, [report(mp, details)], 12825)[0]
    clk = mp.clock(details, match, details["videos"])
    # the fight starts 8 s into the report fight list and ends 0.5 s after completion: 1692.5 s long, the run start 1638.1 s before
    off = clk["fight_start_minus_run_start_s"]
    assert off == pytest.approx((match["fight_start_ms"] - (mp.utc_ms(details["completed_at"]) - details["clear_time_ms"])) / 1000)
    v = details["videos"][0]
    assert clk["video_s_at_fight_start"][v["videoId"]] == pytest.approx(v["startVideoTimeSeconds"] + off)
    pulls = mp.pulls_of(details, clk)
    assert [p["boss"] for p in pulls] == ["The Hoardmonger", "Sentinel of Winter", "Nalorakk"]
    first = pulls[0]
    assert first["video_start_s"][v["videoId"]] == pytest.approx(clk["video_s_at_fight_start"][v["videoId"]] + first["fight_start_s"])
    nolog = mp.clock(details, None, details["videos"])
    assert nolog["source"] == "raider.io" and nolog["fight_start_minus_run_start_s"] == 0


def test_record_has_no_names(mp, details):
    labels = mp.roster_labels(details["roster"])
    rec = mp.record_of(details, labels, None, [], 30, "season-x", {}, None)
    text = json.dumps(rec)
    for r in details["roster"]:
        assert r["character"]["name"] not in text and r["character"]["realm"]["slug"] not in text
    assert rec["wcl"] == dict(status="no log", reports_searched=30)
    assert rec["route_key"] == "PJQtgX6" and rec["affixes"] == ["Fortified", "Tyrannical", "Xal'atath's Guile"]
    assert {v["pov"] for v in rec["videos"]} == {"Rogue-Outlaw 1", "Shaman-Restoration 1"}
    assert rec["videos"][0]["url"].startswith("https://www.twitch.tv/videos/")


def test_clip_and_video_selection(mp, details):
    v = details["videos"][0]
    s, e = mp.clip_of(details, v)
    assert s == v["startVideoTimeSeconds"] - mp.CLIP_LEAD_S and e == int(v["startVideoTimeSeconds"] + details["clear_time_ms"] / 1000) + mp.CLIP_TAIL_S
    names = lambda w: [x["character"]["spec"]["name"] for x in mp.select_videos(details["videos"], {}, w)]
    assert names("all") == ["Outlaw", "Restoration"] and names("none") == [] and names("outlaw") == ["Outlaw"]
    assert names("Rogue-Outlaw") == ["Outlaw"] and names("shaman") == ["Restoration"]
    assert mp.video_url(dict(videoType="youtube", videoId="abc")) == "https://www.youtube.com/watch?v=abc"
    with pytest.raises(mp.Fail):
        mp.video_url(dict(videoType="x", videoId="1"))


class FakeTransport:
    def __init__(self, *answers):
        self.answers, self.urls = list(answers), []

    def __call__(self, url):
        self.urls.append(url)
        return self.answers.pop(0)


def test_rio_cache_pace_and_429(mp, tmp_path):
    sleeps = []
    page = json.dumps({"rankings": []}).encode()
    t = FakeTransport((429, {"Retry-After": "7"}, b"{}"), (200, {}, page), (200, {}, page))
    rio = mp.Rio(tmp_path, transport=t, pace=6, sleep=sleeps.append)
    assert rio.runs_page("s", "world", "d", "all", 0) == []
    assert 7 in sleeps and rio.live == 2 and len(t.urls) == 2
    rio.runs_page("s", "world", "d", "all", 0)           # cached: no request
    assert rio.cached == 1 and len(t.urls) == 2
    rio.runs_page("s", "world", "d", "all", 1)           # a second live request waits the pace
    assert len(t.urls) == 3 and any(0 < s <= 6 for s in sleeps[1:])
    off = mp.Rio(tmp_path, offline=True, transport=t)
    with pytest.raises(mp.Fail, match="offline"):
        off.runs_page("s", "world", "d", "all", 2)
    assert len(list(tmp_path.glob("*.json.gz"))) == 2


def test_rio_errors(mp, tmp_path):
    bad = mp.Rio(tmp_path, transport=FakeTransport((400, {}, b'{"message":"page must be less"}')), pace=0)
    with pytest.raises(mp.Fail, match="page must be less"):
        bad.get("x", [("a", 1)])
    with pytest.raises(mp.Fail, match="page 100"):
        bad.runs_page("s", "world", "d", "all", 101)
    always = mp.Rio(tmp_path, transport=lambda u: (429, {}, b"{}"), pace=0, sleep=lambda s: None)
    with pytest.raises(mp.Fail, match="429"):
        always.get("x", [("a", 2)])
    assert not list(tmp_path.glob("*.json.gz"))


def test_scan_candidates_filters(mp, tmp_path):
    page = (FIX / "runs_page.json").read_bytes()
    rio = mp.Rio(tmp_path, transport=FakeTransport((200, {}, page)), pace=0)
    args = dict(season="s", region="world", dungeon="d", affixes="all", page=0, pages=1, min_key=0, max_key=0)
    got = list(mp.scan_candidates(rio, args))
    assert len(got) == 2 and all(r["videos"] for r in got)
    rio2 = mp.Rio(tmp_path, offline=True)
    assert list(mp.scan_candidates(rio2, dict(args, min_key=99))) == []


class FakeWcl:
    """Answers the two Warcraft Logs queries of find_logs from fixtures; counts the queries."""

    def __init__(self, mp, details, reports):
        self.mp, self.details, self.reports, self.queries = mp, details, reports, []

    def query(self, q):
        self.queries.append(q)
        if "recentReports" in q:
            _, end = self.mp.run_window_ms(self.details)
            rows = [dict(code=r["code"], startTime=r["startTime"], endTime=end + 60_000, zone=dict(name="x")) for r in self.reports]
            rows.append(dict(code="old", startTime=1, endTime=2, zone=dict(name="y")))
            return dict(characterData=dict(character=dict(recentReports=dict(data=rows))))
        code = q.split('code: "')[1].split('"')[0]
        rep = next(r for r in self.reports if r["code"] == code)
        return dict(reportData=dict(report=dict(startTime=rep["startTime"], fights=rep["fights"])))


def test_find_logs(mp, details):
    w = FakeWcl(mp, details, [report(mp, details, "One", 500), report(mp, details, "Two", 1500)])
    found, searched = mp.find_logs(w, details, 12825)
    assert searched == 2 and [m["report"] for m in found] == ["One", "Two"]
    assert sum("recentReports" in q for q in w.queries) == 5 and "old" not in " ".join(w.queries)
    none, searched = mp.find_logs(FakeWcl(mp, details, []), details, 12825)
    assert none == [] and searched == 0


def test_save_run_without_log_or_video(mp, details, tmp_path, monkeypatch):
    monkeypatch.setattr(mp, "STORE", tmp_path / "store")
    monkeypatch.setattr(mp, "ROOT", tmp_path)
    monkeypatch.setattr(mp, "dungeon_encounter", lambda w, name: 12825)
    page = json.dumps(details).encode()
    rio = mp.Rio(tmp_path / "cache", transport=FakeTransport((200, {}, page)), pace=0)
    w = FakeWcl(mp, details, [])
    path = mp.save_run(rio, w, "season-mn-2", details["keystone_run_id"], "none", False, False)
    doc = json.loads(path.read_text())
    assert path.parent.name == "den-of-nalorakk" and doc["wcl"]["status"] == "no log" and doc["videos"][0]["media"] is None
    assert [r["run_id"] for _, r in mp.stored_runs("den-of-nalorakk")] == [details["keystone_run_id"]]
    assert mp.find_stored(details["keystone_run_id"])[0] == path


def test_save_run_with_log_and_video(mp, details, tmp_path, monkeypatch):
    monkeypatch.setattr(mp, "STORE", tmp_path / "store")
    monkeypatch.setattr(mp, "ROOT", tmp_path)
    monkeypatch.setattr(mp, "dungeon_encounter", lambda w, name: 12825)
    monkeypatch.setattr(mp, "export_wcl", lambda match, offline: ("12825-dungeon-mythic-plus-den-of-nalorakk", ""))
    calls = []

    def fake_tool(cmd):
        calls.append([str(c) for c in cmd])
        return "fetch: downloaded /media/mplus-1-rogue-outlaw-9-s1-e2.mp4\n"
    monkeypatch.setattr(mp, "run_tool", fake_tool)
    rio = mp.Rio(tmp_path / "cache", transport=FakeTransport((200, {}, json.dumps(details).encode())), pace=0)
    w = FakeWcl(mp, details, [report(mp, details, "One", 500)])
    path = mp.save_run(rio, w, "season-mn-2", details["keystone_run_id"], "outlaw", False, False)
    doc = json.loads(path.read_text())
    assert doc["wcl"]["report"] == "One" and doc["wcl"]["stem"].startswith("12825-")
    assert [bool(v["media"]) for v in doc["videos"]] == [True, False]
    assert doc["videos"][0]["media"]["file"] == "mplus-1-rogue-outlaw-9-s1-e2.mp4"
    assert calls.pop()[1:] == ["rebuild", f"run:{details['keystone_run_id']}", "--stage", "--online"]     # its party, once the run is stored
    assert len(calls) == 1 and "--no-cookies" in calls[0] and calls[0][2].startswith("https://www.twitch.tv/videos/")
    assert doc["pulls"][0]["video_start_s"]


def test_save_run_logs_only(mp, details, tmp_path, monkeypatch):
    monkeypatch.setattr(mp, "STORE", tmp_path / "store")
    monkeypatch.setattr(mp, "ROOT", tmp_path)
    monkeypatch.setattr(mp, "dungeon_encounter", lambda w, name: 12825)
    monkeypatch.setattr(mp, "export_wcl", lambda match, offline: ("12825-dungeon-mythic-plus-den-of-nalorakk", ""))
    calls = []

    def fake_tool(cmd):
        calls.append(cmd[1])
        raise mp.Fail("cannot be staged as logged")
    monkeypatch.setattr(mp, "run_tool", fake_tool)
    novideo = dict(details, videos=[])
    rio = mp.Rio(tmp_path / "cache", transport=FakeTransport((200, {}, json.dumps(novideo).encode())), pace=0)
    path = mp.save_run(rio, FakeWcl(mp, details, [report(mp, details, "One", 500)]), "season-mn-2", details["keystone_run_id"],
                       "all", False, False, True)
    doc = json.loads(path.read_text())
    assert calls == ["rebuild"]     # no tool call for a video, and a refused stage keeps the run
    assert doc["videos"] == [] and doc["wcl"]["status"] == "matched" and doc["wcl"]["report"] == "One"
    assert doc["clock"]["source"] == "warcraftlogs"
    with pytest.raises(mp.Fail):
        mp.save_run(rio, FakeWcl(mp, details, []), "season-mn-2", details["keystone_run_id"], "all", False, False, True)


def test_video_without_start_time(mp, details):
    v = dict(details["videos"][0], startVideoTimeSeconds=None, videoType="youtube", videoId="yt1")
    assert mp.clip_of(details, v) == (0, 0)
    assert "yt1" not in mp.clock(details, None, [v])["video_s_at_fight_start"]
    s = mp.summarize(dict(details, videos=[v]), mp.roster_labels(details["roster"]), None, [], None)
    assert "no start" in mp.line_of(s)


def test_find_logs_skips_a_refused_character(mp, details):
    class Refusing(FakeWcl):
        def query(self, q):
            if "Player1" in q:
                raise mp.Fail("warcraftlogs: no database points remaining")
            return super().query(q)
    found, searched = mp.find_logs(Refusing(mp, details, [report(mp, details, "One", 500)]), details, 12825)
    assert [m["report"] for m in found] == ["One"]


def test_scan_candidates_pages_down_to_the_key_range(mp, tmp_path):
    def page(*levels):
        return json.dumps(dict(rankings=[dict(run=dict(keystone_run_id=l * 100 + i, mythic_level=l, videos=[{"x": 1}]))
                                         for i, l in enumerate(levels)])).encode()
    t = FakeTransport((200, {}, page(25, 24)), (200, {}, page(14, 13)), (200, {}, page(13, 12)), (200, {}, page(11, 10)))
    rio = mp.Rio(tmp_path, transport=t, pace=0)
    args = dict(season="s", region="world", dungeon="d", affixes="all", page=0, pages=10, min_key=13, max_key=13)
    assert [r["mythic_level"] for r in mp.scan_candidates(rio, args)] == [13, 13]
    assert len(t.urls) == 4   # the fourth page lies wholly below 13: paging stops there


def test_wcl_key_candidates_skips_rows_without_a_server(mp, tmp_path):
    class W:
        def query(self, q):
            rows = [dict(name="A"), dict(name="B", server=None), dict(name="C", server=dict(name="Area 52", region="XX"))]
            return dict(worldData=dict(encounter=dict(characterRankings=dict(rankings=rows, hasMorePages=False))))
    args = dict(wcl_key=8, players=10)
    assert list(mp.wcl_key_candidates(mp.Rio(tmp_path, offline=True), W(), args, 1)) == []
    assert args["no_server"] == 2


def test_logs_only_keeps_runs_without_a_video(mp, tmp_path):
    page = (FIX / "runs_page.json").read_bytes()
    rio = mp.Rio(tmp_path, transport=FakeTransport((200, {}, page)), pace=0)
    args = dict(season="s", region="world", dungeon="d", affixes="all", page=0, pages=1, min_key=0, max_key=0, logs_only=True)
    assert len(list(mp.scan_candidates(rio, args))) == 5


def test_summarize_reports_timed_and_specs(mp, details):
    s = mp.summarize(details, mp.roster_labels(details["roster"]), None, [], None)
    assert s["timed"] == (details["clear_time_ms"] <= details["keystone_time_ms"]) and len(s["specs"]) == len(details["roster"])


def raced(details):
    """The fixture's roster with a race on each character."""
    races = ["Dwarf", "Night Elf", "Human", "Tauren", "Orc"]
    return dict(details, roster=[dict(r, character=dict(r["character"], race=dict(name=n))) for r, n in zip(details["roster"], races)])


def test_record_keeps_each_race(mp, details):
    d = raced(details)
    rec = mp.record_of(d, mp.roster_labels(d["roster"]), None, [], 0, "season-x", {}, None)
    assert [r["race"] for r in rec["roster"]] == ["Dwarf", "Night Elf", "Human", "Tauren", "Orc"]
    assert d["roster"][0]["character"]["name"] not in json.dumps(rec)


def test_races_fills_stored_runs_from_the_cache(mp, details, tmp_path, monkeypatch):
    monkeypatch.setattr(mp, "STORE", tmp_path / "store")
    monkeypatch.setattr(mp, "runtime_root", lambda: tmp_path)
    plain = dict(details, roster=[dict(r, character={k: v for k, v in r["character"].items() if k != "race"})
                                  for r in details["roster"]])
    old = mp.record_of(plain, mp.roster_labels(plain["roster"]), None, [], 0, "season-mn-2", {}, None)
    path = tmp_path / "store" / "den-of-nalorakk" / f"{old['run_id']}.json"
    path.parent.mkdir(parents=True)
    mp.write_doc(path, old)
    cli = CliRunner()
    missing = cli.invoke(mp.cli, ["races", "--offline"])
    assert isinstance(missing.exception, mp.Fail) and json.loads(path.read_text()) == old
    rio = mp.make_rio(False)
    rio.transport = FakeTransport((200, {}, json.dumps(raced(details)).encode()))
    rio.details("season-mn-2", old["run_id"])   # fills the cache
    assert cli.invoke(mp.cli, ["races", str(old["run_id"]), "--offline"]).exit_code == 0
    new = json.loads(path.read_text())
    assert [r.pop("race") for r in new["roster"]] == ["Dwarf", "Night Elf", "Human", "Tauren", "Orc"] and new == old
    before = path.read_bytes()
    assert "0 updated, 0 already" not in cli.invoke(mp.cli, ["races", "--offline"]).output
    assert [r["race"] for r in json.loads(path.read_text())["roster"]][0] == "Dwarf"


def test_the_roster_keeps_talents_and_item_level(mp, details):
    d = dict(details, roster=[dict(r, items=dict(item_level_equipped=330.5 + i), character=dict(r["character"], race=dict(name="Dwarf"), talentLoadout=dict(loadoutText=f"C{i}")))
                        for i, r in enumerate(details["roster"])])
    doc = mp.record_of(d, mp.roster_labels(d["roster"]), None, [], None, "s", {}, None)
    assert [(r["talents"], r["item_level"]) for r in doc["roster"]] == [(f"C{i}", 330.5 + i) for i in range(5)]
    assert not mp.add_races(doc, d)
    doc["roster"][0]["talents"] = "old"
    assert mp.add_races(doc, d) and doc["roster"][0]["talents"] == "C0"


def test_add_races_refuses_another_roster(mp, details):
    d = raced(details)
    doc = dict(run_id=1, roster=[dict(label="Mage-Frost 1", **{"class": "Mage"}, spec="Frost")])
    with pytest.raises(mp.Fail, match="Mage-Frost 1"):
        mp.add_races(doc, d)
    assert "race" not in doc["roster"][0]


def test_cache_events_pages_the_whole_fight(mp):
    wcl = dict(report="AbC", fight=3, report_start_ms=1_000_000, fight_start_ms=1_008_000, fight_end_ms=1_020_000)
    asked = []

    class Fake:
        def query(self, q):
            asked.append(q)
            if "events(" not in q:
                return {}
            first = "dataType: DamageDone, hostilityType: Friendlies" in q and "startTime: 8000," in q
            return {"reportData": {"report": {"events": {"data": [{}, {}], "nextPageTimestamp": 12_000 if first else None}}}}

    got = mp.cache_events(Fake(), wcl)
    assert got[("DamageDone", "Friendlies")] == (2, 4) and got[("Deaths", "Enemies")] == (1, 2)
    assert len(got) == len(mp.EVENT_PAGES) and all("endTime: 20000" in q for q in asked if "events(" in q)
    assert sum("startTime: 12000" in q for q in asked) == 1
    assert any("masterData" in q for q in asked) and any("playerDetails(fightIDs: [3])" in q for q in asked)


def test_cache_events_stops_on_a_page_that_does_not_advance(mp):
    wcl = dict(report="AbC", fight=3, report_start_ms=0, fight_start_ms=8_000, fight_end_ms=20_000)

    class Stuck:
        def query(self, q):
            return {"reportData": {"report": {"events": {"data": [], "nextPageTimestamp": 8_000}}}}

    with pytest.raises(mp.Fail):
        mp.cache_events(Stuck(), wcl)
