"""`kicks`: enemy casts begun, interrupted, stopped and completed per caster, a log beside our keys.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import functools
import math
from collections import Counter

import frames
import polars as pl
from frames import zero
from polars import col, lit, when

MC = None
TIMELINE = ("enemy_cast_begin", "enemy_cast")
CAST = dict(caster_entry=pl.Int64, instance_id=pl.Int64)
OUTCOME = dict(victim_entry=pl.Int64, result=pl.String)
ROW = dict(type=pl.String, t=pl.Int64, payload=pl.String)


def counted(found):
    """{creature entry: Counter} of the rows (entry, what, how many)."""
    out = {}
    for entry, what, n in found.iter_rows() if found is not None else ():
        out.setdefault(entry, Counter())[what] = n
    return out


def log_counts(ref, rw):
    inside = col("ts").is_between(ref.zero_ms + int(round(rw.lo * 1000)), ref.zero_ms + int(round(rw.hi * 1000)))
    creatures = frames.log_actors(ref).filter(col("entry") != 0).select("actor", "entry")
    ref.events("Casts", "Enemies", rw.lo, rw.hi)
    one = ["source", "instance"]
    casts = (frames.log_events(ref, "Casts", "Enemies").filter(inside, col("type").is_in(["begincast", "cast"]))
             .join(creatures, left_on="source", right_on="actor").sort("id").with_columns(instance=zero("source_instance"))
             .with_columns(was=col("type").shift(1).over(one), began=col("ts").shift(1).over(one))
             .select("entry", what=when(col("type") == "begincast").then(lit("begun"))
                     .when(col("was") == "begincast", col("ts") - col("began") <= 15000).then(lit("completed"))).drop_nulls("what"))
    ref.events("Interrupts", "Friendlies", rw.lo, rw.hi)
    stopped = (frames.log_events(ref, "Interrupts", "Friendlies").filter(inside, col("type") == "interrupt")
               .join(creatures, left_on="target", right_on="actor").select("entry", what=lit("interrupted")))
    return pl.concat([casts, stopped]).group_by("entry", "what").len()


def our_counts(wins):
    """The casts of the creatures in each party's instance, which the rows of a run hold, and the members' kicks."""
    runs = {}
    for i, (P, w) in enumerate(wins):
        runs.setdefault((P.db.path, P.run), []).append((i, P, w))
    found = []
    for (path, run), of in runs.items():
        sql = (f"select type, t, payload from {of[0][1].db.events_of('timeline', TIMELINE)} where subsystem = 'Combat' and feature = 'timeline' and type in {TIMELINE} "
               f"and run_id = {int(run)} and t between {math.floor(min(w.lo for *_, w in of))} and {math.ceil(max(w.hi for *_, w in of))}")
        got = pl.defer(lambda path=path, sql=sql: frames.query(path, sql).cast(ROW), schema=ROW).cache()
        rows = got.select("type", "t", col("payload").str.json_decode(pl.Struct(CAST))).unnest("payload")
        for _, P, w in of:
            there = lit(True) if P.instance is None else col("instance_id").is_null() | (col("instance_id") == P.instance)
            found.append(rows.filter(col("t").cast(pl.Float64).is_between(float(w.lo), float(w.hi)), there)
                         .select(entry="caster_entry", what=when(col("type") == "enemy_cast_begin").then(lit("begun")).otherwise(lit("completed"))))
    window = pl.LazyFrame({"party": range(len(wins)), "lo": [float(w.lo) for _, w in wins], "hi": [float(w.hi) for _, w in wins]},
                          schema=dict(party=pl.Int64, lo=pl.Float64, hi=pl.Float64))
    kicks = frames.payload([P for P, _ in wins], {"rotation": ("interrupt_outcome",)}, OUTCOME, {i: (w.lo, w.hi) for i, (_, w) in enumerate(wins)})
    found.append(kicks.join(window, on="party").filter(col("t").cast(pl.Float64).is_between("lo", "hi"))
                 .select(entry="victim_entry", what=when(col("result") == "interrupted").then(lit("interrupted")).otherwise(lit("no_cast"))))
    return pl.concat(found).group_by("entry", "what").len()


@functools.cache
def head(ctx):
    """(the section, the log's window, our parties and theirs)."""
    sec = MC.Section("kicks", "Enemy casts begun, interrupted, stopped and completed per caster")
    rw = ctx.win.ref(ctx.ref, ctx.parties)
    wp = MC.window_parties(ctx)
    sec.sources += [f"reference {ctx.ref.label}: Casts/Enemies (begincast, cast) and Interrupts/Friendlies, {rw.label}",
                    f"ours {ctx.ours_label()}: Combat.timeline.enemy_cast_begin / enemy_cast of the party's instance, the members' "
                    f"Combat.rotation.interrupt_outcome; {len(wp)} parties, {ctx.win.describe()}",
                    "completed = a cast with a begincast of the same unit within 15 s before; stopped = begun - interrupted - completed"]
    return sec, rw, wp


def plan(ctx):
    _, rw, wp = head(ctx)
    return {"log": log_counts(ctx.ref, rw), **({"ours": our_counts(wp)} if wp else {})}


def section(ctx, got):
    sec, _, wp = head(ctx)
    actors, _ = ctx.ref.master()
    R = counted(got["log"])
    names = {a.get("gameID"): a.get("name") for a in actors.values()}
    O = counted(got.get("ours"))
    n = max(1, len(wp))
    rows = []
    for ent in sorted(MC.by_name(set(R) | set(O)), key=lambda e: -(R.get(e, Counter())["begun"] + O.get(e, Counter())["begun"] / n)):
        r, ob = R.get(ent, Counter()), O.get(ent, Counter())
        if not (r["begun"] or ob["begun"] or r["interrupted"] or ob["interrupted"]):
            continue
        rows.append([f"{names.get(ent) or ent} ({ent})", r["begun"], r["interrupted"], r["completed"],
                     max(0, r["begun"] - r["interrupted"] - r["completed"]), MC.ratio(r["interrupted"], r["begun"])]
                    + ([ob["begun"] / n, ob["interrupted"] / n, ob["completed"] / n,
                        max(0, ob["begun"] - ob["interrupted"] - ob["completed"]) / n, MC.ratio(ob["interrupted"], ob["begun"]),
                        ob["no_cast"] / n] if ctx.ours else [None] * 6))
        if ctx.ours:
            sec.gap(f"{names.get(ent) or ent} interrupted share", MC.ratio(r["interrupted"], r["begun"]),
                    MC.ratio(ob["interrupted"], ob["begun"]) or 0.0, "kick share", "kicks table")
    sec.table("Per caster: reference counts, ours per party", ["caster (entry)", "ref begun", "ref interrupted", "ref completed",
              "ref stopped", "ref int share", "ours begun", "ours interrupted", "ours completed", "ours stopped", "ours int share",
              "ours kicks on no cast"], rows)
    sec.headline = {"interrupted share ref": MC.ratio(sum(r[2] for r in rows), sum(r[1] for r in rows)),
                    "interrupted share ours": MC.ratio(sum(r[7] or 0 for r in rows), sum(r[6] or 0 for r in rows))}
    return sec
