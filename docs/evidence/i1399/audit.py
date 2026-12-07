# /// script
# requires-python = ">=3.12"
# dependencies = ["click>=8.1,<9", "plumbum>=2.0,<3", "numpy>=2,<3", "websockets>=13,<17"]
# ///
"""Map-2444 LoreWalker pack (guid 99000002..99037263) vs Wowhead g_mapperData: per spawn, 2D yd to the
nearest same-id Wowhead point on a fitted floor. Writes spawns.tsv (per spawn) and entries.tsv (per entry+zone)."""
import importlib.machinery, importlib.util, sys, math, csv, collections
p = "/home/accoleon/wowmidnight/tools/dungeon-recon/dungeon-recon"
spec = importlib.util.spec_from_loader("dr", importlib.machinery.SourceFileLoader("dr", p))
dr = importlib.util.module_from_spec(spec); spec.loader.exec_module(dr)
import numpy as np
J = sys.argv[1]; GATE = 15.0
LO, HI = 99000002, 99037263
rows = list(csv.DictReader(open(J + "/spawns.raw"), delimiter="\t"))
spawns = [dr.Spawn(int(r["guid"]), int(r["id"]), float(r["position_x"]), float(r["position_y"]),
                   float(r["position_z"]), r["name"]) for r in rows]
ids = sorted({s.id for s in spawns})
floors = dr.load_floors(ids, dr.DEFAULT_CACHE)
asg = dr.uimap_assignments(2444, dr.DB2_DIR)
by_id = collections.defaultdict(list)
for s in spawns: by_id[s.id].append((s.x, s.y))
by_id = {k: np.array(v) for k, v in by_id.items()}
class Fit:
    def __init__(s, uimap, points, ids, errors, reason=""): s.uimap, s.points, s.ids, s.errors, s.reason = uimap, points, ids, errors, reason
recs = collections.defaultdict(lambda: {"ui": None, "pts": []})
for cid, fl in floors.items():
    for f in fl:
        recs[f.key]["ui"] = f.uimap
        if cid in by_id: recs[f.key]["pts"] += [(cid, x, y) for x, y in f.coords]
fits = {}
for key, rec in recs.items():
    cands = [rec["ui"]] if rec["ui"] is not None else sorted(asg)
    best = None
    for ui in cands:
        if ui not in asg or not rec["pts"]: continue
        errs = []
        for cid, xp, yp in rec["pts"]:
            w = dr.to_world(asg[ui], xp, yp)
            if w: errs.append(float(np.min(np.hypot(by_id[cid][:, 0] - w[0], by_id[cid][:, 1] - w[1]))))
        if errs:
            sc = (-sum(e <= 5.0 for e in errs), float(np.median(errs)))
            if best is None or sc < best[0]: best = (sc, ui, errs)
    ids_n = len({c for c, _, _ in rec["pts"]})
    if best is None or best[0][0] == 0: fits[key] = Fit(None, len(rec["pts"]), ids_n, [], "no fit")
    else: fits[key] = Fit(best[1], len(rec["pts"]), ids_n, best[2])
sys.path.insert(0, "/home/accoleon/wowmidnight/dev-tools/wowdb2"); import wowdb2
_at = {int(r["ID"]): r for r in wowdb2.open_table("AreaTable", directory=str(dr.DB2_DIR)).records}
areas = {k: r.get("AreaName_lang") or r.get("ZoneName") or "" for k, r in _at.items()}
def top(a):
    # climb to the area whose parent has no parent (the zone under the continent)
    while a in _at:
        par = int(_at[a].get("ParentAreaID") or 0)
        if not par or par not in _at or not int(_at[par].get("ParentAreaID") or 0): return a
        a = par
    return a
zone = {int(r["guid"]): int(r["zoneId"] or 0) or top(int(r["areaId"] or 0)) for r in rows}
fac = {int(r["ID"]): int(r.get("EnemyGroup") or 0) for r in wowdb2.open_table("FactionTemplate", directory=str(dr.DB2_DIR)).records}
tm = {int(r["entry"]): r for r in csv.DictReader(open(J + "/tmpl.raw"), delimiter="\t")}
def kind(cid):
    r = tm.get(cid)
    if not r: return "?"
    if r["type"] == "8": return "critter"
    return "hostile" if fac.get(int(r["faction"]), 0) & 1 else "not_hostile"
pts = {}
for cid, fl in floors.items():
    out = []
    for f in fl:
        ft = fits.get(f.key)
        if ft and ft.uimap:
            for x, y in f.coords:
                w = dr.to_world(asg[ft.uimap], x, y)
                if w: out.append(w)
    pts[cid] = np.array(out) if out else None
with open(J + "/fits.tsv", "w") as fo:
    fo.write("floor\tuimap\tsightings\tids\tmedian_yd\treason\n")
    for k, f in sorted(fits.items()):
        fo.write("%s\t%s\t%d\t%d\t%s\t%s\n" % (k, f.uimap, f.points, f.ids, "%.1f" % float(np.median(f.errors)) if f.errors else "-", f.reason))
agg = collections.defaultdict(lambda: {"pack": 0, "surplus": 0, "b60": 0, "b200": 0, "far": 0, "nopts": 0, "uncached": 0})
nonpack = collections.Counter(s.id for s in spawns if not (LO <= s.guid <= HI))
name = {s.id: s.name for s in spawns}
with open(J + "/spawns.tsv", "w") as fo:
    fo.write("guid\tid\tzone\tx\ty\tz\tnearest_wowhead_yd\tstatus\n")
    for s in spawns:
        if not (LO <= s.guid <= HI): continue
        a = agg[(s.id, zone[s.guid])]; a["pack"] += 1
        if s.id not in floors: st, d = "uncached", None; a["uncached"] += 1
        elif pts[s.id] is None: st, d = "no_wowhead_points", None; a["nopts"] += 1
        else:
            d = float(np.min(np.hypot(pts[s.id][:, 0] - s.x, pts[s.id][:, 1] - s.y)))
            st = "surplus" if d > GATE else "ok"
            if d > GATE: a["surplus"] += 1; a["b60" if d <= 60 else "b200" if d <= 200 else "far"] += 1
        fo.write("%d\t%d\t%d\t%.1f\t%.1f\t%.1f\t%s\t%s\n" % (s.guid, s.id, zone[s.guid], s.x, s.y, s.z, "-" if d is None else "%.1f" % d, st))
with open(J + "/entries.tsv", "w") as fo:
    fo.write("id\tkind\tname\tzone\tzone_name\tpack_spawns\tother_spawns\twowhead_points\tsurplus_gt15yd\tyd15_60\tyd60_200\tgt200yd\tno_points\tuncached\n")
    for (cid, z), a in sorted(agg.items(), key=lambda kv: -kv[1]["surplus"]):
        fo.write("%d\t%s\t%s\t%d\t%s\t%d\t%d\t%s\t%d\t%d\t%d\t%d\t%d\t%d\n" % (cid, kind(cid), name[cid], z, areas.get(z, ""), a["pack"], nonpack[cid],
                 "-" if cid not in floors else (0 if pts[cid] is None else len(pts[cid])), a["surplus"], a["b60"], a["b200"], a["far"], a["nopts"], a["uncached"]))
tot = collections.Counter()
for a in agg.values(): tot.update(a)
print(dict(tot), "entries", len({k[0] for k in agg}))
