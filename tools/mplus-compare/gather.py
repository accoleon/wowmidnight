"""`gather`: the first damage from the stand, the casts around it and their targets, and how close the log's new pack stands to its tank.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import json
import math

import frames
import polars as pl
from frames import seconds, zero
from polars import col, lit
from sides import WHO

MC = None


def our_plan(ctx, S, wp, both):
    """Our frames of `section`: a row a member of a specialization on both sides, the burst and area casts, the first of them after the stand."""
    at, members, kits, runs, casts = [], [], [], [], []
    for P, w in wp:
        b, s, i = w.begin, w.stand, S.number[P]
        end = min([x for x in P.wipes if x > b] + [s + 30000])
        at.append((i, float(P.start), float(b), float(s), float(end), float(b - 6000), float(end + 3000), float(b - 1000), float(s + 30000), (s - b) / 1000,
                   (min(end, s + 30000) - s) / 1000))
        runs.append((P, MC.Win(P.start, end + 3000)))
        casts.append((P, MC.Win(b - 6000, end)))
        for g, m in P.members.items():
            if m["spec"] in both:
                members.append((i, g, m["spec"], len(members)))
                kits += [(i, g, spell) for spell in dict.fromkeys(MC.SPEC_KIT.get(m["spec_id"], {}).get("burst", []))]
    at = pl.LazyFrame(at, schema=dict(party=pl.Int64, **{n: pl.Float64 for n in ("start", "b", "stand", "end", "lo", "hi", "soon", "stack_end", "before_s", "stack_s")}),
                      orient="row")
    members = pl.LazyFrame(members, schema=dict(party=pl.Int64, guid=pl.Int64, spec=pl.String, member=pl.Int64), orient="row")
    kits = pl.LazyFrame(kits, schema=dict(party=pl.Int64, guid=pl.Int64, spell=pl.Int64), orient="row")
    amount, t = col("amount"), col("t")
    hits = S.read("hits", runs).join(at, on="party").cache()
    struck = hits.filter(t.is_between("lo", "hi")).group_by("party", "creature").agg(first=t.min(), soon=col("soon").first())
    old = hits.filter(t.is_between("start", "lo")).select("party", "creature").unique()
    new = struck.filter(col("first") >= col("soon")).join(old, on=["party", "creature"], how="anti").select("party", "creature", new=lit(True))
    mine = (hits.filter(t.is_between("lo", "hi")).join(members, on=WHO).join(new, on=["party", "creature"], how="left")
            .with_columns(col("new").fill_null(False)).cache())
    dealt = (mine.filter(t <= col("end")).group_by(WHO).agg(
        first=t.filter("new").min(), before=amount.filter(col("new"), t >= col("b"), t < col("stand")).sum(),
        stack=amount.filter(col("new"), t >= col("stand"), t < col("stack_end")).sum()))
    per = (members.join(at, on="party").join(dealt, on=WHO, how="left").sort("member")
           .select("spec", "before_s", "stack_s", first=seconds(col("first") - col("stand")), before=zero("before"), stack=zero("stack")))
    cast = (S.casts(casts, MC.ALL_SOURCES).join(kits, on=[*WHO, "spell"], how="semi").join(members, on=WHO).join(at.select("party", "stand"), on="party")
            .with_row_index("cast").cache())
    reached = (cast.select("cast", *WHO, at="t").join(mine.select(*WHO, "t", "creature"), on=WHO).filter(t >= col("at"), t < col("at") + 3000)
               .group_by("cast").agg(n=col("creature").n_unique()))
    cast = (cast.join(reached, on="cast", how="left").select(*WHO, "spec", "spell", n=zero("n").cast(pl.Int64), rel=seconds(col("t") - col("stand")))
            .cache())
    key = "spec", "spell"
    return dict(
        our_members=per,
        our_casts=cast.group_by(key).agg(before=col("n").filter(col("rel") < 0), after=col("n").filter(col("rel") >= 0)),
        our_first=cast.filter(col("rel") >= 0).group_by(*WHO, *key).agg(col("rel").min()).group_by(key).agg("rel"))


def our_side(got):
    """({spec: [seconds from the stand to the first damage on the new pack, per member]}, {spec: [damage a second on it before the stand]},
    {spec: [from the stand]}, {(spec, spell): {"before", "after": the creatures of each cast, "first": each member's first cast s}})."""
    first, before, stack, burst = {}, {}, {}, {}
    for spec, before_s, stack_s, from_stand, a, b in got["our_members"].iter_rows():
        if from_stand is not None:
            first.setdefault(spec, []).append(from_stand)
        before.setdefault(spec, []).append(a / max(0.001, before_s))
        stack.setdefault(spec, []).append(b / max(0.001, stack_s))
    for spec, spell, early, late in got["our_casts"].iter_rows():
        burst[spec, spell] = {"before": early, "after": late, "first": []}
    for spec, spell, rels in got["our_first"].iter_rows():
        burst[spec, spell]["first"] = rels
    return first, before, stack, burst


def bounds_plan(S, wp):
    """The `fighting`, `near` and `far_yd` of the tank's first collapse_bound row of each party's chain, read as text."""
    fields = dict(result=pl.String, chain=pl.Int64, fighting=pl.String, near=pl.String, far_yd=pl.String)
    tanks = pl.LazyFrame([(S.number[P], P.tank(), w.chain, float(P.start)) for P, w in wp],
                         schema=dict(party=pl.Int64, guid=pl.Int64, chain=pl.Int64, start=pl.Float64), orient="row")
    return (frames.payload(S.parties, {"pull": ("chain",)}, fields).filter(col("result") == "collapse_bound")
            .join(tanks, on=["party", "guid", "chain"], nulls_equal=True).filter(col("t") >= col("start")).sort("t", "id")
            .group_by("party").agg(col("fighting", "near", "far_yd").first()))


def collapse_bounds(S, wp, found):
    """[[party, fighting, near, farthest yd]] of the parties that have the row."""
    rows = {party: [None if v is None else json.loads(v) for v in values] for party, *values in found.iter_rows()}
    return [[P.label, *rows[S.number[P]]] for P, _ in wp if S.number[P] in rows]


def windows(ctx):
    """(the log's window, our parties' windows, the specializations on both sides)."""
    ctx.win = ctx.win.stand_kind()
    rw = ctx.win.ref(ctx.ref, ctx.parties)
    return rw, MC.window_parties(ctx), ctx.specs()[0]


def plan(ctx):
    rw, wp, both = windows(ctx)
    st, beg = rw.stand, rw.begin
    lo, hi = beg - 6, st + 30
    S = ctx.sides()
    blows, earlier = S.log_blows(MC.Win(lo, hi)), S.log_blows(MC.Win(0, lo))
    casts = S.log_casts(MC.Win(lo, hi))
    s, amount = col("s"), col("amount")
    new = (blows.group_by("creature").agg(first=s.min()).filter(col("first") >= beg - 1)
           .join(earlier.select("creature").unique(), on="creature", how="anti").select("creature", new=lit(True)))
    new = new.cache()
    blows = blows.join(new, on="creature", how="left").with_columns(col("new").fill_null(False)).sort("id").cache()
    kits = pl.LazyFrame([(a, spell) for spec in both for a in ctx.ref_spec(spec) for spell in dict.fromkeys(MC.SPEC_KIT.get(MC.SPEC_ID.get(spec), {}).get("burst", []))],
                        schema=dict(actor=pl.Int64, spell=pl.Int64), orient="row")
    cast = casts.join(kits, on=["actor", "spell"], how="semi").select("id", "actor", "spell", at="s").cache()
    reached = (cast.select("id", "actor", "at").join(blows.select("actor", "s", "creature"), on="actor").filter(s >= col("at"), s < col("at") + 3)
               .group_by("id").agg(n=col("creature").n_unique()))
    ctx.ref.events("Deaths", "Enemies", None, hi, check=False)
    died = (frames.log_events(ctx.ref, "Deaths", "Enemies").filter(col("ts").is_between(ctx.ref.start_ms, ctx.ref.zero_ms + int(round(hi * 1000))))
            .group_by("target", zero("target_instance")).agg(col("ts").last()))
    out = dict(
        pack=new.select("creature"),
        dealt=blows.group_by("actor").agg(first=s.filter("new").first(), gather=amount.filter(col("new"), s >= beg, s < st).sum(),
                                          stack=amount.filter(col("new"), s >= st, s < st + 30).sum()),
        casts=cast.join(reached, on="id", how="left").sort("id").select("actor", "spell", "at", n=zero("n")),
        died=died)
    if wp:
        out.update(our_plan(ctx, S, wp, both), bounds=bounds_plan(S, wp))
    return out


def section(ctx, got):
    sec = MC.Section("gather", "Gather to stack: first damage from the stand, burst casts and their targets, compaction")
    rw, wp, both = windows(ctx)
    st, beg = rw.stand, rw.begin
    lo, hi = beg - 6, st + 30
    sec.sources += [f"reference {ctx.ref.label}: DamageDone/Friendlies and Casts/Friendlies events {lo:g}-{hi:g} s; {rw.label}",
                    f"ours {ctx.ours_label()}: Combat.damage.done and every cast row (rotation, heal, cooldown, kick, item, lust, the "
                    f"chain's draw / tag_cast / ring), each party's gather window ({ctx.win.spec}); {len(wp)} parties, "
                    "each from the gather's begin - 6 s to the party's next wipe or stand + 30 s",
                    "creatures = distinct creatures the player damages in the 3 s after the cast; the new pack = creatures first hit "
                    "from begin - 1 s that took no damage before the window, on both sides"]
    dealt = {actor: rest for actor, *rest in got["dealt"].iter_rows()}
    rcast = {}
    for actor, spell, at, n in got["casts"].iter_rows():
        rcast.setdefault((actor, spell), []).append((round(at - st, 1), n))
    our_first, our_g, our_s, our_burst = our_side(got) if wp else ({}, {}, {}, {})

    fd_rows, burst_rows = [], []
    for spec in both:
        for a in ctx.ref_spec(spec):
            fr, gathered, stacked = dealt.get(a, (None, 0, 0))
            gd = gathered / max(0.001, st - beg)
            sd = stacked / 30
            first = our_first.get(spec, [])
            fd_rows.append([spec, None if fr is None else round(fr - st, 1), gd, sd, MC.med(first),
                            min(first) if first else None, MC.med(our_g.get(spec, [])), MC.med(our_s.get(spec, []))])
            sec.gap(f"{spec} stack damage /s", sd, MC.med(our_s.get(spec, [])), "gather stack /s", f"gather: {rw.label}")
            for sp in MC.SPEC_KIT.get(MC.SPEC_ID.get(spec), {}).get("burst", []):
                rr = rcast.get((a, sp), [])
                ob = our_burst.get((spec, sp))
                if not rr and not ob:
                    continue
                ob = ob or {"before": [], "after": [], "first": []}
                rf = next(((x, n) for x, n in rr if x >= 0), (None, None))
                burst_rows.append([spec, ctx.spells.name(sp), " ".join(f"{x:+g}/{n}" for x, n in rr) or "-", rf[0], rf[1],
                                   len(ob["before"]), MC.med(ob["before"]), len(ob["after"]), MC.med(ob["after"]), MC.med(ob["first"])])
                if rf[1]:
                    sec.gap(f"{spec} {ctx.spells.name(sp)} creatures in the 3 s after the cast", rf[1], MC.med(ob["after"]),
                            "burst targets", "gather burst table")
    sec.table("First damage on the new pack (s from the stand) and damage per second in the gather and the stack",
              ["spec", "ref first", "ref gather /s", "ref stack /s", "ours first (median)", "ours earliest", "ours gather /s (median)",
               "ours stack /s (median)"], fd_rows)
    sec.table("Burst and area casts around the stand: reference time/creatures, ours pooled",
              ["spec", "cast", "ref (s from stand / creatures)", "ref first after", "ref creatures", "ours before n", "ours before creatures",
               "ours after n", "ours after creatures", "ours first after (median per party)"], burst_rows)
    sg = lambda v: "-" if v is None else f"{v:+.1f}"
    sec.headline = {f"{r[0].split('-')[1]} {r[1]} first after the stand / creatures": f"ref {sg(r[3])} s/{MC.cell(r[4])}, ours {sg(r[9])} s/{MC.cell(r[8])}"
                    for r in burst_rows if r[3] is not None}
    tanks = ctx.ref.by_role("tank")
    newpack = [f"{c // 1000}.{c % 1000}" for c in got["pack"].get_column("creature").to_list()]
    if tanks and newpack:
        deaths = {f"{target}.{instance}": ctx.ref.fs(ts) for target, instance, ts in got["died"].iter_rows()}
        comp = []
        for k in range(0, 30, 2):       # one lookup of a position a creature of the pack
            t = st + k + 1
            tk = ctx.ref.near(f"{tanks[0]}.0", t)
            pts = [ctx.ref.near(u, t) for u in newpack if deaths.get(u, 1e9) >= t]
            pts = [(p[1], p[2]) for p in pts if p and p[4] > 0]
            if not pts:
                continue
            cx, cy = sum(x for x, y in pts) / len(pts), sum(y for x, y in pts) / len(pts)
            comp.append([f"+{k}", len(pts), sum(math.hypot(x - cx, y - cy) for x, y in pts) / len(pts),
                         sum(math.hypot(x - tk[1], y - tk[2]) <= 8 for x, y in pts) if tk else None])
        if comp:
            sec.table("Reference pack compaction around the tank (new-pack creatures with a position)",
                      ["s from stand", "creatures", "spread yd (mean to centroid)", "within 8 yd of the tank"], comp,
                      "positions: every cached page of the report with resources")
    cb = collapse_bounds(ctx.sides(), wp, got["bounds"]) if wp else []
    if cb:
        sec.table("Ours: the chain's collapse_bound row", ["party", "fighting", "near", "farthest yd"], cb,
                  "Group.pull.chain result=collapse_bound")
    return sec
