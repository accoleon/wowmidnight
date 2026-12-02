#!/usr/bin/env bash
# loot-reconcile tests - offline: fixture pages, fake fetcher, no network, no database.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
tool="$here/../loot-reconcile"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

uv run --quiet --script "$tool" --help >/dev/null || { echo "FAIL --help"; exit 1; }

uv run --quiet --with click python3 - "$tool" "$work" <<'PY'
import gzip, importlib.machinery, importlib.util, subprocess, sys, urllib.error
from pathlib import Path

tool, work = sys.argv[1], Path(sys.argv[2])
loader = importlib.machinery.SourceFileLoader("loot_reconcile", tool)
spec = importlib.util.spec_from_loader("loot_reconcile", loader)
lr = importlib.util.module_from_spec(spec)
loader.exec_module(lr)

failures = []


def eq(label, got, want):
    if got != want:
        failures.append(f"{label}: got {got!r}, want {want!r}")


def npc_page(drops=None, skinning=None):
    out = "<html>"
    for name, data in (("drops", drops), ("skinning", skinning)):
        if data is not None:
            # bare keys and single-quoted values, as Wowhead writes them
            out += ("new Listview({template: 'item', id: '%s', name: LANG.tab_drops, _totalCount: 500, "
                    "data: [%s]});\n" % (name, ",".join(data)))
    return out + "</html>"


def ent(i, count, outof, extra=""):
    return "{id:%d,name:'Thing, with: punctuation',count:%d,outof:%d,pctstack:'{1: 80.9, 2: 19.1}'%s}" % (
        i, count, outof, extra)


# 1. lv(): bare keys, single-quoted values, totalCount, modes preferred
tot, d = lr.lv(npc_page(drops=[ent(1, 3, 11), ent(2, 5, 5, ',modes:{"0":{"count":1,"outof":4}}')]), "item", "drops")
eq("lv total", tot, 500)
eq("lv ids", sorted(d), [1, 2])
eq("lv count/outof", lr.count_outof(d[1]), (3, 11))
eq("lv modes['0'] preferred", lr.count_outof(d[2]), (1, 4))
eq("lv absent listview", lr.lv("<html></html>", "item", "drops"), (None, None))

# 2. rate classes
eq("rate >= 90 keeps", lr.rate_class(9, 10), "keep")
eq("rate below 90 rounds to 4 sf", lr.rate_class(3, 11), 27.27)
eq("rate floor", lr.rate_class(1, 100_000_000), 0.0001)
eq("rate 89.99 is below", lr.rate_class(8999, 10000), 89.99)

# 3. classify rules (a)-(d)
item_page = ("new Listview({template: 'npc', id: 'dropped-by', _totalCount: 9, data: ["
             "{id:70,count:2,outof:8},{id:71,count:19,outof:20}]});")
npc = {
    10: npc_page(drops=[ent(100, 95, 100), ent(102, 3, 11)], skinning=[ent(104, 4, 4)]),
    11: "",                                           # cached 404
    12: "<html>no listviews</html>",
    13: npc_page(drops=[ent(100, 1, 1)]),
    14: npc_page(drops=[ent(200, -8, 0), ent(201, -8, 0), ent(202, -8, 0), ent(203, -8, 0), ent(204, 7, 9)]),
}
items = {100: item_page, 103: ""}
cl = lambda e, i: lr.classify(e, i, npc, items)
eq("(a)", cl(10, 100)["chance"], "keep")
eq("(b)", (cl(10, 102)["chance"], cl(10, 102)["source"]), (27.27, "wowhead-npc"))
eq("(d) not listed", (cl(10, 101)["chance"], cl(10, 101)["source"]), ("drop", "wowhead-npc-absent"))
eq("(d) skinning only", cl(10, 104)["chance"], "drop")
eq("(e) unsampled share", (cl(14, 201)["chance"], cl(14, 201)["source"]), (25.0, "wowhead-npc-unsampled"))
eq("(e) sampled sibling keeps its rate", cl(14, 204)["chance"], 77.78)
class Item(dict):
    pass
npc[70], npc[71], npc[72] = "", "<html></html>", ""
eq("(c) 404 page, item lists it low", (cl(70, 100)["chance"], cl(70, 100)["source"]), (25.0, "wowhead-item"))
eq("(c) no drops listview, item lists it high", cl(71, 100)["chance"], "keep")
eq("(c) creature absent from item page", (cl(72, 100)["chance"], cl(72, 100)["source"]), ("drop", "wowhead-item-absent"))
eq("(c) item page empty", cl(70, 103)["source"], "wowhead-item-absent")

# 4. greens parsing
greens = """--       200939 Chromatic Pocketwatch: 4510/1808770 = 0.2493%
-- Chromatic Pocketwatch at 0.1335%
UPDATE `creature_loot_template` SET `Chance` = 0.1335
 WHERE `ItemType` = 0 AND `Item` = 200939 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (191476);
UPDATE `creature_loot_template` SET `Chance` = 0.2493
 WHERE `ItemType` = 0 AND `Item` = 200939 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0
   AND `Entry` IN (5,6);
"""
g = lr.parse_greens(greens)
eq("greens per-creature", g[(191476, 200939)]["source"], "wowhead-npc")
eq("greens pooled", (g[(5, 200939)]["source"], g[(5, 200939)]["count"], g[(5, 200939)]["outof"]),
   ("wowhead-item-pooled", 4510, 1808770))
eq("greens rows", len(g), 3)

# 5. port rows: only Chance >= 100, GroupId 0, QuestRequired 0, ItemType 0
sql = ("INSERT INTO `creature_loot_template`\n(`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`,"
       " `GroupId`, `MinCount`, `MaxCount`, `Comment`)\n"
       "VALUES (10,0,100,100,0,1,0,1,1,''),(10,0,101,100,0,1,0,1,1,''),(10,0,102,100,0,1,0,1,1,''),"
       "(10,0,103,50,0,1,0,1,1,''),(10,0,104,100,1,1,0,1,1,''),(10,0,105,100,0,1,2,1,1,''),"
       "(10,1,106,100,0,1,0,1,1,''),(11,0,100,100,0,1,0,1,1,'a, (b)');\n")
rows = lr.port_rows(sql)
eq("port rows", [(r["Entry"], r["Item"]) for r in rows], [(10, 100), (10, 101), (10, 102), (11, 100)])

# 6. outputs
table = lr.reconcile_table(rows, g, {10: npc[10], 11: ""}, {100: item_page, 101: "", 102: ""})
eq("table (11,100) via item page absent", table[(11, 0, 100)]["source"], "wowhead-item-absent")
eq("table includes greens", (191476, 0, 200939) in table, True)
tsv = work / "t.tsv"
lr.write_tsv(str(tsv), table)
lines = tsv.read_text().splitlines()
eq("tsv header", lines[0], "Entry\tItemType\tItem\tChance\tsource\tcount\toutof")
eq("tsv sorted", lines[1:], sorted(lines[1:], key=lambda l: tuple(int(x) for x in l.split("\t")[:3])))
eq("tsv drop row", "10\t0\t101\tdrop\twowhead-npc-absent\t\t" in lines, True)
eq("tsv pooled row", "5\t0\t200939\t0.2493\twowhead-item-pooled\t4510\t1808770" in lines, True)
out = lr.render_sql(table, set(g), {102: "Thing"})
eq("sql update", "UPDATE `creature_loot_template` SET `Chance` = 27.27\n WHERE `ItemType` = 0 AND `Item` = 102"
   " AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0\n   AND `Entry` IN (10);" in out, True)
eq("sql name comment", "-- Thing (102) at 27.27%" in out, True)
eq("sql delete", "AND (`Entry`, `Item`) IN ((10,101),(11,100));" in out, True)
eq("sql LootID reset for emptied entries", "   WHERE `Entry` IN (10,11) AND `LootID` = `Entry`" in out, True)
eq("sql keeps (a) silent", "Item` = 100 " not in out, True)
eq("sql greens silent", "200939" not in out, True)
eq("sql counts", "-- Rows: 1 kept at 100, 1 rewritten to a retail chance, 2 deleted." in out, True)

# 7. fetch: 404 caches an empty page, never overwrites, 403 backs off then gives up, Cloudflare refuses
cache = work / "cache"
(cache / "npc").mkdir(parents=True)
(cache / "npc" / "1.html.gz").write_bytes(gzip.compress(b"KEEP"))
calls, sleeps = [], []


def http(code):
    return urllib.error.HTTPError("u", code, "x", {}, None)


def fake_get(url):
    calls.append(url)
    if url.endswith("=2"):
        raise http(404)
    if url.endswith("=3"):
        return b"<html>ok</html>"
    if url.endswith("=4"):
        raise http(403)
    return b"<title>Just a moment...</title>"


n = lr.fetch_missing([("npc", 1), ("npc", 2), ("npc", 3)], cache, 8, get=fake_get, sleep=sleeps.append,
                     clock=lambda: 0.0, say=lambda m: None)
eq("fetch skips cached", [c for c in calls if c.endswith("=1")], [])
eq("fetch count", n, 2)
eq("fetch cached page kept", lr.read_page("npc", 1, cache), "KEEP")
eq("fetch 404 caches empty", lr.read_page("npc", 2, cache), "")
eq("fetch ok cached", lr.read_page("npc", 3, cache), "<html>ok</html>")
eq("fetch paced", sleeps, [8])
sleeps.clear()
try:
    lr.fetch_missing([("npc", 4)], cache, 8, get=fake_get, sleep=sleeps.append, clock=lambda: 0.0, say=lambda m: None)
    failures.append("403 did not refuse")
except lr.Refusal:
    pass
eq("403 backs off 600s x5 between 6 tries", sleeps, [600] * 5)
eq("403 leaves no page", (cache / "npc" / "4.html.gz").exists(), False)
try:
    lr.fetch_missing([("npc", 5)], cache, 8, get=fake_get, sleep=sleeps.append, clock=lambda: 0.0, say=lambda m: None)
    failures.append("cloudflare did not refuse")
except lr.Refusal as e:
    eq("cloudflare message", "Cloudflare" in str(e), True)
eq("cloudflare leaves no page", (cache / "npc" / "5.html.gz").exists(), False)

# 8. CLI: reconcile refuses (exit 2) listing uncached pages, then succeeds
(work / "p.sql").write_text(sql)
(work / "g.sql").write_text(greens)
base = [tool, "reconcile", "--sql", str(work / "p.sql"), "--greens", str(work / "g.sql"),
        "--out-tsv", str(work / "o.tsv"), "--out-sql", str(work / "o.sql"), "--cache", str(work / "c2")]
r = subprocess.run(["uv", "run", "--quiet", "--script"] + base, capture_output=True, text=True)
eq("reconcile exit 2 without pages", r.returncode, 2)
eq("reconcile names missing ids", "npc pages not cached: 10,11" in r.stderr, True)
(work / "c2" / "npc").mkdir(parents=True)
(work / "c2" / "item").mkdir(parents=True)
(work / "c2" / "npc" / "10.html.gz").write_bytes(gzip.compress(npc[10].encode()))
(work / "c2" / "npc" / "11.html.gz").write_bytes(gzip.compress(b""))
r = subprocess.run(["uv", "run", "--quiet", "--script"] + base, capture_output=True, text=True)
eq("reconcile exit 2 without item page", (r.returncode, "item pages not cached: 100" in r.stderr), (2, True))
(work / "c2" / "item" / "100.html.gz").write_bytes(gzip.compress(item_page.encode()))
r = subprocess.run(["uv", "run", "--quiet", "--script"] + base, capture_output=True, text=True)
eq("reconcile ok", r.returncode, 0)
eq("reconcile wrote both", ((work / "o.tsv").exists(), (work / "o.sql").exists()), (True, True))

# 9. currency rows (item 1158): every rule branch, the rows filter, the SQL, the TSV merge, the CLI
def cur_ent(i, count, outof, extra=""):
    return '{"id":%d,"modes":{"mode":[0],"0":{"count":%d,"outof":%d}},"count":%d,"stack":[6],"unconfirmedDrop":%s%s}' % (
        i, count, outof, count, "true" if count == 0 else "false", extra)


def cur_page(cur=None, drops=None):
    out = "<html>"
    if drops is not None:
        out += "new Listview({template: 'item', id: 'drops', _totalCount: 3, data: [%s]});\n" % ",".join(drops)
    if cur is not None:
        out += ("new Listview({template: 'currency', id: 'drop-currency', name: LANG.tab_drops, _totalCount: 4, "
                "data:[%s]});\n" % ",".join(cur))
    return out + "</html>"


cnpc = {
    20: cur_page(cur=[cur_ent(1, 95, 100), cur_ent(2, 3, 11), cur_ent(3, 0, 500), cur_ent(4, 2, 0), cur_ent(5, 0, 0)]),
    21: cur_page(drops=[ent(100, 1, 1)]),                 # drops only: currency absent
    22: cur_page(cur=[cur_ent(1, 1, 1)]),                 # drop-currency only
    23: "",                                               # cached 404
    24: "<html>no listviews</html>",
    25: cur_page(cur=[cur_ent(1, 1, 100_000_000)]),
}
cc = lambda e, c: lr.classify_currency(e, c, cnpc)
eq("cur >= 90 keeps", (cc(20, 1)["chance"], cc(20, 1)["source"]), ("keep", "wowhead-npc"))
eq("cur below 90", (cc(20, 2)["chance"], cc(20, 2)["source"], cc(20, 2)["count"], cc(20, 2)["outof"]),
   (27.27, "wowhead-npc", 3, 11))
eq("cur unconfirmed drops", (cc(20, 3)["chance"], cc(20, 3)["source"]), ("drop", "wowhead-npc-unconfirmed"))
eq("cur unsampled keeps", (cc(20, 4)["chance"], cc(20, 4)["source"], cc(20, 4)["outof"]),
   ("keep", "wowhead-npc-unsampled", 0))
eq("cur count 0 with outof 0 drops", (cc(20, 5)["chance"], cc(20, 5)["source"]), ("drop", "wowhead-npc-unconfirmed"))
eq("cur absent (page has drop-currency)", (cc(20, 9)["chance"], cc(20, 9)["source"]), ("drop", "wowhead-npc-absent"))
eq("cur absent (page has drops only)", (cc(21, 1)["chance"], cc(21, 1)["source"]), ("drop", "wowhead-npc-absent"))
eq("cur absent (page has drop-currency only)", cc(22, 2)["source"], "wowhead-npc-absent")
eq("cur listed on drop-currency only", cc(22, 1)["chance"], "keep")
eq("cur nodata 404", (cc(23, 1)["chance"], cc(23, 1)["source"]), ("drop", "wowhead-npc-nodata"))
eq("cur nodata no listviews", cc(24, 1)["source"], "wowhead-npc-nodata")
cnpc[26] = cur_page(cur=['{"id":1,"modes":{"mode":[3],"3":{"count":0,"outof":14610}},"count":0,"unconfirmedDrop":true}'])
eq("cur listed only for other modes", (cc(26, 1)["chance"], cc(26, 1)["source"]), ("drop", "wowhead-npc-unconfirmed"))
eq("cur floor", cc(25, 1)["chance"], 0.0001)

csql = ("INSERT INTO `creature_loot_template`\n(`Entry`, `ItemType`, `Item`, `Chance`, `QuestRequired`, `LootMode`,"
        " `GroupId`, `MinCount`, `MaxCount`, `Comment`)\n"
        "VALUES (20,2,1,100,0,1,0,1,1,''),(20,2,2,100,0,1,0,1,1,''),(20,2,3,100,0,1,0,1,1,''),(20,2,4,100,0,1,0,1,1,''),"
        "(20,2,9,100,0,1,0,1,1,''),(20,2,5,50,0,1,0,1,1,''),(20,0,6,100,0,1,0,1,1,''),(23,2,1,100,0,1,0,1,1,'');\n")
crows = lr.port_rows(csql, 2)
eq("currency port rows", [(r["Entry"], r["Item"]) for r in crows], [(20, 1), (20, 2), (20, 3), (20, 4), (20, 9), (23, 1)])
eq("item port rows unchanged by currencies", [(r["Entry"], r["Item"]) for r in lr.port_rows(csql)], [(20, 6)])
ctab = lr.reconcile_table(crows, {}, cnpc, {}, 2)
eq("currency table keys", sorted(ctab)[:2], [(20, 2, 1), (20, 2, 2)])
csqlout = lr.render_sql(ctab, set(), {2: "Thing"}, 2)
eq("currency header", "currency loot rows held at Chance 100" in csqlout and "unconfirmed drop" in csqlout, True)
eq("currency update", "UPDATE `creature_loot_template` SET `Chance` = 27.27\n WHERE `ItemType` = 2 AND `Item` = 2 AND"
   " `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0\n   AND `Entry` IN (20);" in csqlout, True)
eq("currency name comment", "-- Thing (2) at 27.27%" in csqlout, True)
eq("currency delete", "WHERE `ItemType` = 2 AND `Chance` >= 100 AND `QuestRequired` = 0 AND `GroupId` = 0\n"
   "   AND (`Entry`, `Item`) IN ((20,3),(20,9),(23,1));" in csqlout, True)
eq("currency LootID reset", "   WHERE `Entry` IN (20,23) AND `LootID` = `Entry`" in csqlout, True)
eq("currency no item statements", "`ItemType` = 0" not in csqlout, True)
eq("currency counts", "-- Rows: 2 kept at 100, 1 rewritten to a retail chance, 3 deleted." in csqlout, True)

# TSV merge keeps the other rows, replaces equal keys
mt = work / "m.tsv"
lr.write_tsv(str(mt), table)
before = mt.read_text().splitlines()
lr.write_tsv(str(mt), ctab, merge=True)
after = mt.read_text().splitlines()
eq("merge keeps item rows", [l for l in after if l.split("\t")[1] == "0"], before[1:])
eq("merge adds currency rows", "20\t2\t3\tdrop\twowhead-npc-unconfirmed\t0\t500" in after, True)
eq("merge unsampled row", "20\t2\t4\t100\twowhead-npc-unsampled\t2\t0" in after, True)
eq("merge sorted", after[1:], sorted(after[1:], key=lambda l: tuple(int(x) for x in l.split("\t")[:3])))
lr.write_tsv(str(mt), ctab, merge=True)
eq("merge idempotent", mt.read_text().splitlines(), after)

# CLI: rows / reconcile --item-type 2 with only npc pages, merged into an existing tsv
(work / "cp.sql").write_text(csql)
(work / "c3" / "npc").mkdir(parents=True)
for e, t in ((20, cnpc[20]), (23, "")):
    (work / "c3" / "npc" / f"{e}.html.gz").write_bytes(gzip.compress(t.encode()))
cbase = [tool, "reconcile", "--item-type", "2", "--sql", str(work / "cp.sql"), "--out-tsv", str(work / "co.tsv"),
         "--out-sql", str(work / "co.sql"), "--cache", str(work / "c3"), "--merge-tsv"]
(work / "co.tsv").write_text("Entry\tItemType\tItem\tChance\tsource\tcount\toutof\n7\t0\t7\t100\twowhead-npc\t1\t1\n")
r = subprocess.run(["uv", "run", "--quiet", "--script"] + cbase, capture_output=True, text=True)
eq("currency reconcile ok (no item pages needed)", r.returncode, 0)
eq("currency summary", "drop\twowhead-npc-nodata\t1" in r.stdout and "keep\twowhead-npc-unsampled\t1" in r.stdout, True)
eq("currency merge via CLI keeps item row", "7\t0\t7\t100\twowhead-npc\t1\t1" in (work / "co.tsv").read_text(), True)
r = subprocess.run(["uv", "run", "--quiet", "--script", tool, "rows", "--item-type", "2", "--sql", str(work / "cp.sql")],
                   capture_output=True, text=True)
eq("rows --item-type 2", len(r.stdout.splitlines()), 7)
r = subprocess.run(["uv", "run", "--quiet", "--script", tool, "rows", "--sql", str(work / "cp.sql")],
                   capture_output=True, text=True)
eq("rows default is items", len(r.stdout.splitlines()), 2)

if failures:
    for f in failures:
        print("FAIL " + f)
    sys.exit(1)
print("PASS loot-reconcile (0 failures)")
PY
rc=$?
if [ "$rc" -eq 0 ]; then echo "loot-reconcile tests: OK"; else echo "loot-reconcile tests: FAIL"; fi
exit "$rc"
