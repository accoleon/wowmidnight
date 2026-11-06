#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["click>=8.1,<9"]
# ///
"""dungeon_entrances -- LibRover's dungeon/raid entrances diffed against the world DB's entrance data (item 524).

    tools/travel-compiler/dungeon_entrances.py --out build/dungeon-entrances [--db "<mysql cmd>"]

A LibRover entrance is any data_dungeons.lua / data_transit.lua row whose one end lies on a dungeon or raid map
(Map.db2 InstanceType 1/2) and whose other end does not. Its outside point (UiMap % -> world, the travel compiler's
Resolver) is checked against what TrinityCore uses for that instance map:

* entrance triggers: server-side `areatrigger` spawns whose template action teleports to a `world_safe_locs` row on
  the map (AREATRIGGER_ACTION_TELEPORT), and `areatrigger_teleport` rows whose `world_safe_locs` target is on the map, placed by
  AreaTrigger.db2 (ObjectMgr::GetMapEntranceTrigger; `areatrigger_map_entrance` is its fallback)
* exit trigger: an `areatrigger_teleport` row whose AreaTrigger.db2 ContinentID is the map (GetGoBackTrigger)
* Map.db2 CorpseMapID / Corpse: the ghost's entrance, an oracle independent of both LibRover and the world DB
* `access_requirement` rows for the map, `instance_template` parent

Status per row: ok (a trigger within its extent + --radius of the LibRover point), remap (none into this map anywhere,
but one there into another dungeon/raid map: LibRover's UiMap names a legacy map id), far (triggers into the map exist
on the same continent, none near), other-map (triggers only on other maps), missing (no trigger into the map).
For far/missing rows, the AreaTrigger.db2 ids near the point with no `areatrigger_teleport` row are listed as
candidates, with server-side spawns that carry a ScriptName (`s<SpawnId>:<script>`). Writes <out>/report.md and <out>/entrances.tsv (git-ignored build/: derived from licensed addon data).
SELECT only.
"""

from __future__ import annotations

import math
import sys
from collections import defaultdict
from pathlib import Path

import click

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import compile_travel as CT      # noqa: E402
import travel_data as D          # noqa: E402
import travel_db as DB           # noqa: E402

INSTANCE_TYPES = {1: "dungeon", 2: "raid"}
DSL_FILES = ("data_dungeons.lua", "data_transit.lua")


def dist(ax, ay, bx, by):
    return math.hypot(ax - bx, ay - by)


def q(db, sql):
    return db.query(sql)


def load_world(db):
    wsl = {int(i): (int(m), float(x), float(y), float(z))
           for i, m, x, y, z in q(db, "SELECT ID, MapID, LocX, LocY, LocZ FROM world_safe_locs")}
    att = {int(i): (int(p), "") for i, p in q(db, "SELECT ID, PortLocID FROM areatrigger_teleport")}
    try:
        entr = {int(r[0]) for r in q(db, "SELECT PortLocID FROM areatrigger_map_entrance")}
    except Exception:          # the fork table is absent from an upstream-only DB
        entr = set()
    access = defaultdict(list)
    for m, d, lmin, lmax in q(db, "SELECT mapid, difficulty, level_min, level_max FROM access_requirement"):
        access[int(m)].append((int(d), int(lmin), int(lmax)))
    parent = {int(m): int(p) for m, p in q(db, "SELECT map, parent FROM instance_template")}
    # server-side areatrigger spawns: teleport action (AreaTrigger::DoActions, AREATRIGGER_ACTION_TELEPORT -> a
    # world_safe_locs id) or a ScriptName; extent = the larger of ShapeData0/1 (sphere radius / box half-extent)
    spawns = [(int(i), int(m), float(x), float(y), max(float(a), float(b), 1.0), int(w) if w != "NULL" else None, sn)
              for i, m, x, y, a, b, w, sn in q(db,
              "SELECT a.SpawnId, a.MapId, a.PosX, a.PosY, p.ShapeData0, p.ShapeData1, IFNULL(t.ActionParam, 'NULL'), "
              "IF(a.ScriptName <> '', a.ScriptName, IFNULL(NULLIF(p.ScriptName, ''), '-')) FROM areatrigger a "
              "JOIN areatrigger_create_properties p ON p.Id = a.AreaTriggerCreatePropertiesId AND p.IsCustom = a.IsCustom "
              "LEFT JOIN areatrigger_template_actions t ON t.AreaTriggerId = p.AreaTriggerId "
              "AND t.IsCustom = p.IsAreatriggerCustom AND t.ActionType = 2")]
    return wsl, att, entr, access, parent, spawns


def load_db2(dbc_dir):
    db2 = DB.Db2(str(dbc_dir), str(CT.repo_root() / "dev-tools" / "wowdb2"))
    maps = {}
    for r in db2.table("Map").records:
        maps[int(r.id)] = dict(name=str(r["MapName"]), itype=int(r["InstanceType"]), corpse_map=int(r["CorpseMapID"]),
                               corpse=(float(r["CorpseX"]), float(r["CorpseY"])), parent=int(r["ParentMapID"]))
    trig = {tid: (m, x, y, ext) for tid, m, x, y, ext in db2.area_triggers()}
    return maps, trig


def librover_rows(libdir, resolver):
    """Every two-node row of the DSL files, both ends resolved -> list of dicts (unresolved ends kept as reasons)."""
    aliases, errors, out = {}, [], []
    for fname in DSL_FILES:
        hold = {}
        rows = D.parse_dsl_file(str(libdir / fname), None, aliases, hold, errors)
        for line, text, nodes, op, opts in rows:
            if op is None or len(nodes) != 2:
                continue
            ends = []
            for n in nodes:
                if isinstance(n, str):
                    n = aliases.get(n.lstrip("@"))
                ends.append(n)
            if any(n is None for n in ends):
                continue
            res = [resolver.resolve_ui(n) for n in ends]
            res = [resolver.resolve_ui(n, lua=True) if isinstance(x, str) else x for n, x in zip(ends, res)]
            out.append(dict(file=fname, line=line, text=text, op=op, opts=opts, nodes=ends, res=res,
                            title=D.clean_title(opts)))
    return out, errors


def classify(rows, maps):
    """Keep rows with exactly one end on a dungeon/raid map; orient them (outside, inside)."""
    keep = []
    for r in rows:
        kinds = [None if isinstance(x, str) else maps.get(x[0], {}).get("itype") for x in r["res"]]
        inst = [k in INSTANCE_TYPES for k in kinds]
        if inst.count(True) != 1:
            continue
        i = inst.index(True)
        o = 1 - i
        if isinstance(r["res"][o], str):
            r.update(inside=r["res"][i], outside=None, out_err=r["res"][o])
        else:
            r.update(inside=r["res"][i], outside=r["res"][o], out_err=None)
        r["dir"] = "enter" if o == 0 else "exit"
        keep.append(r)
    return keep


def check(rows, maps, trig, wsl, att, entr, access, parent, spawns, radius):
    into = defaultdict(list)            # map -> [(tid, trigger map, x, y, extent, wsl)]; a spawn's tid is "s<SpawnId>"
    bound = set()
    scripted = defaultdict(list)        # map -> [(spawn id, x, y, script)] server-side spawns with a script, no teleport
    for sid, m, x, y, ext, w, sn in spawns:
        if w is not None and w in wsl:
            into[wsl[w][0]].append((f"s{sid}", m, x, y, ext, w))
        elif sn != "-":
            scripted[m].append((sid, x, y, sn))
    for tid, (pl, _n) in att.items():
        loc = wsl.get(pl)
        t = trig.get(tid)
        if t:
            bound.add(tid)
        if loc and t:
            into[loc[0]].append((tid, t[0], t[1], t[2], t[3], pl))
    exits = defaultdict(list)           # instance map -> [(tid, target map)]
    for tid, (pl, _n) in att.items():
        t, loc = trig.get(tid), wsl.get(att[tid][0])
        if t and loc:
            exits[t[0]].append((tid, loc[0]))
    entrance_only = defaultdict(list)
    for pl in entr:
        if pl in wsl:
            entrance_only[wsl[pl][0]].append(pl)
    unbound = defaultdict(list)          # continent -> [(tid, x, y, ext)] AreaTrigger.db2 rows with no teleport row
    for tid, (m, x, y, ext) in trig.items():
        if tid not in bound:
            unbound[m].append((tid, x, y, ext))

    wsl_count = defaultdict(int)
    for m, *_ in wsl.values():
        wsl_count[m] += 1
    out = []
    for r in rows:
        mid = r["inside"][0]
        mp = maps[mid]
        rec = dict(src=f"{r['file']}:{r['line']}", dir=r["dir"], map=mid, name=mp["name"],
                   itype=INSTANCE_TYPES[mp["itype"]], title=r["title"],
                   access=len(access.get(mid, ())), parent=parent.get(mid),
                   exit=",".join(f"{t}->{m}" for t, m in sorted(exits.get(mid, ()))) or "-",
                   map_entrance=",".join(map(str, sorted(entrance_only.get(mid, ())))) or "-")
        trigs = into.get(mid, [])
        rec["wsl_on_map"] = wsl_count.get(mid, 0)
        rec["triggers"] = ",".join(f"{t}@{m}" for t, m, *_ in sorted(trigs, key=str)) or "-"
        if r["outside"] is None:
            rec.update(status="unresolved", note=r["out_err"], omap=None, ox=None, oy=None, d=None, corpse_d=None,
                       candidates="-")
            out.append(rec)
            continue
        om, ox, oy = r["outside"][:3]
        rec.update(omap=om, ox=ox, oy=oy)
        same = [(dist(ox, oy, x, y) - ext, t, ext) for t, m, x, y, ext, _pl in trigs if m == om]
        if same:
            gap, t, ext = min(same)
            rec["d"], rec["near_trigger"] = round(gap + ext), t
            rec["status"] = "ok" if gap <= radius else "far"
        else:
            rec["d"], rec["near_trigger"] = None, None
            rec["status"] = "other-map" if trigs else "missing"
        if not trigs:                   # none into this map anywhere, one here into another: LibRover names a sibling map id
            other = sorted((dist(ox, oy, x, y) - ext, t, tm) for tm, ts in into.items() if tm != mid
                           and maps.get(tm, {}).get("itype") in INSTANCE_TYPES
                           for t, m, x, y, ext, _pl in ts if m == om and dist(ox, oy, x, y) - ext <= radius)
            if other:
                _g, t, tm = other[0]
                rec["status"] = "remap"
                rec["note"] = f"trigger {t} here leads to map {tm} {maps[tm]['name']}"
        cm = mp["corpse_map"]
        rec["corpse_d"] = round(dist(ox, oy, *mp["corpse"])) if cm == om else None
        rec["corpse_map"] = cm
        if rec["status"] != "ok":
            near = sorted((dist(ox, oy, x, y), t) for t, x, y, _e in unbound.get(om, ()) if dist(ox, oy, x, y) <= 150)
            sc = sorted((dist(ox, oy, x, y), f"s{i}:{sn}") for i, x, y, sn in scripted.get(om, ())
                        if dist(ox, oy, x, y) <= 150)
            rec["candidates"] = ",".join(f"{t}({d:.0f}yd)" for d, t in near[:5] + sc[:3]) or "-"
        else:
            rec["candidates"] = "-"
        rec.setdefault("note", "")
        out.append(rec)
    return out, into


COLS = ("status", "dir", "map", "name", "itype", "src", "title", "omap", "ox", "oy", "d", "near_trigger", "triggers",
        "corpse_map", "corpse_d", "exit", "map_entrance", "wsl_on_map", "access", "parent", "candidates", "note")


def fmt(v):
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.1f}"
    return str(v)


def write(out_dir, recs, maps, into, rows_total, errors, radius):
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "entrances.tsv", "w") as fh:
        fh.write("\t".join(COLS) + "\n")
        for r in recs:
            fh.write("\t".join(fmt(r.get(c)) for c in COLS) + "\n")
    by_map = defaultdict(list)
    for r in recs:
        by_map[r["map"]].append(r)
    rank = {"ok": 0, "remap": 1, "far": 2, "other-map": 3, "missing": 4, "unresolved": 5}
    worst = {m: max((x for x in rs if x["dir"] == "enter") or rs, key=lambda x: rank[x["status"]])["status"]
             for m, rs in by_map.items()}
    # a map is "ok" when any of its entering rows is ok (multi-entrance instances)
    for m, rs in by_map.items():
        if any(x["status"] == "ok" for x in rs):
            worst[m] = "ok"
    L = ["# LibRover dungeon/raid entrances vs the world DB", "",
         f"Rows parsed with an instance end: {len(recs)} (of {rows_total} two-node rows); parse errors: {len(errors)}; "
         f"match radius {radius:.0f} yd beyond the trigger's extent.", ""]
    cnt = defaultdict(int)
    for r in recs:
        cnt[r["status"]] += 1
    L += ["## Rows by status", "", "| status | rows |", "|---|---|"]
    L += [f"| {k} | {cnt[k]} |" for k in sorted(cnt, key=rank.get)] + [""]
    mc = defaultdict(int)
    for s in worst.values():
        mc[s] += 1
    L += ["## Instance maps by status (ok if any LibRover row matches)", "", "| status | maps |", "|---|---|"]
    L += [f"| {k} | {mc[k]} |" for k in sorted(mc, key=rank.get)] + [""]
    for status, head in (("remap", "Remap: a trigger at the LibRover entrance leads to another map id of the instance"),
                         ("missing", "Missing: no `areatrigger_teleport` into the map"),
                         ("other-map", "Other map: triggers into the map exist only on another continent"),
                         ("far", "Mismatch: triggers into the map exist, none near the LibRover entrance"),
                         ("unresolved", "LibRover outside point unresolved")):
        ms = sorted(m for m, s in worst.items() if s == status)
        L += [f"## {head} ({len(ms)} maps)", ""]
        if not ms:
            L += ["none", ""]
            continue
        L += ["| map | name | type | LibRover row | outside (map x,y) | nearest trigger (yd) | triggers into map | "
              "corpse map / yd | map_entrance | world_safe_locs on map | access rows | candidates within 150 yd | note |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for m in ms:
            for r in by_map[m]:
                o = f"{r['omap']} {r['ox']:.0f},{r['oy']:.0f}" if r.get("omap") is not None else r["note"]
                L.append(f"| {m} | {r['name']} | {r['itype']} | {r['src']} ({r['dir']}) | {o} | "
                         f"{fmt(r.get('near_trigger'))} ({fmt(r.get('d'))}) | {r['triggers']} | "
                         f"{fmt(r.get('corpse_map'))} / {fmt(r.get('corpse_d'))} | {r['map_entrance']} | "
                         f"{r['wsl_on_map']} | {r['access']} | {r['candidates']} | {r.get('note', '')} |")
        L.append("")
    # instance maps with entrance triggers that LibRover never names
    unnamed = sorted(m for m in into if m in maps and maps[m]["itype"] in INSTANCE_TYPES and m not in by_map)
    L += [f"## Dungeon/raid maps with an entrance trigger and no LibRover row ({len(unnamed)})", "",
          ", ".join(f"{m} {maps[m]['name']}" for m in unnamed) or "none", ""]
    if errors:
        L += ["## Parse errors", ""] + [f"- {e}" for e in errors[:50]] + [""]
    (out_dir / "report.md").write_text("\n".join(L))


@click.command()
@click.option("--client", type=click.Path(), default=None, help="client _retail_ dir (default: <checkout>/client/_retail_)")
@click.option("--dbc", type=click.Path(), default=None, help="DB2 dir (default: <checkout>/data/dbc/enUS)")
@click.option("--db", default=None, help="mysql command prefix (default: tc-probe's snapshot)")
@click.option("--out", type=click.Path(), default="build/dungeon-entrances", show_default=True)
@click.option("--radius", default=80.0, show_default=True, help="yards beyond a trigger's extent that still match")
def main(client, dbc, db, out, radius):
    root = CT.runtime_root()
    client_dir = Path(client) if client else root / "client" / "_retail_"
    dbc_dir = Path(dbc) if dbc else root / "data" / "dbc" / "enUS"
    libdir = client_dir / CT.LIBROVER_SUB
    cg = CT.load_guide_compiler()
    resolver = CT.Resolver(cg, str(client_dir), str(dbc_dir))
    source = CT.tcworld.Db(db or CT.tcsnapshot.MYSQL_CMD)
    maps, trig = load_db2(dbc_dir)
    wsl, att, entr, access, parent, spawns = load_world(source)
    rows, errors = librover_rows(libdir, resolver)
    recs, into = check(classify(rows, maps), maps, trig, wsl, att, entr, access, parent, spawns, radius)
    out_dir = Path(out) if Path(out).is_absolute() else CT.repo_root() / out
    write(out_dir, recs, maps, into, len(rows), errors, radius)
    cnt = defaultdict(int)
    for r in recs:
        cnt[r["status"]] += 1
    click.echo(f"dungeon_entrances: {len(recs)} rows; " + ", ".join(f"{k} {v}" for k, v in sorted(cnt.items()))
               + f" -> {out_dir}/report.md")


if __name__ == "__main__":
    main()
