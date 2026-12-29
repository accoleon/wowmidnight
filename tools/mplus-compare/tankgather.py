"""`tank-gather`: the tank's casts by category and spell, its walk speed and first damage in the gather, a log beside our keys, and by
gather (pergather.py).

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import math
from collections import Counter

import frames
import pergather
import polars as pl
from frames import seconds, zero
from polars import col, lit
from sides import WHO

MC = None
SOURCES = ("rotation", "cooldown", "walk", "kick", "item", "chain")
CAST_GAP_MS = 350       # the same spell this soon after the last one counted is the same cast
SPOT_MS = 250           # one position this long: a burst of rows at one spot is one position


def span_of(w):
    """(begin, end) of the tank's figures: a window's begin to its stand, or all of a window whose stand is its begin (FROM-TO, a boss)."""
    return (w.begin, w.stand) if w.stand > w.begin else (w.lo, w.hi)


def windows(ctx):
    """(the log's tank, its specialization and window, our parties' tank windows of that specialization, and whether they are every tank's); None
    without a tank in the log."""
    ctx.win = ctx.win.stand_kind()
    tanks = ctx.ref.by_role("tank")
    if not tanks:
        return None
    spec = ctx.ref.players()[tanks[0]]["spec"]
    rw = ctx.win.ref(ctx.ref, ctx.parties)
    allp = [(P, w) for P, w in MC.window_parties(ctx) if P.tank()]
    wp = [(P, w) for P, w in allp if P.members[P.tank()]["spec"] == spec]
    # no party has the reference tank's spec: the categories still compare one tank with another
    return tanks[0], spec, rw, wp or allp, bool(allp) and not wp


def our_plan(ctx, wp):
    """Our frames of `section`, `place_` the party's place among `wp` (`Sides.spaced` uses `n`)."""
    S = ctx.sides()
    parties, secs = [], []
    for n, (P, w) in enumerate(wp):
        i, (b, end) = S.number[P], span_of(w)
        parties.append((i, P.tank(), float(b), float(end), float(b - 3000), float(end + 3000), n))
        secs += [(i, s) for s in range(int(b), int(end), 1000)]
    at = pl.LazyFrame(parties, schema=dict(party=pl.Int64, guid=pl.Int64, b=pl.Float64, end=pl.Float64, lo=pl.Float64, hi=pl.Float64, place_=pl.Int64), orient="row")
    grid = pl.LazyFrame(secs, schema=dict(party=pl.Int64, s=pl.Int64), orient="row")
    wins = [(P, MC.Win(*(x + d for x, d in zip(span_of(w), (-3000, 3000))))) for P, w in wp]
    spans = {S.number[P]: (w.lo, w.hi) for P, w in wins}
    t = col("t")

    casts = S.casts(wins, SOURCES).join(at.select("party", "guid", "b", "end", "place_"), on=WHO).filter(t >= col("b"), t < col("end"))
    casts = (S.spaced(casts, [*WHO, "spell"], ["t", "rank", "nth", "id"], CAST_GAP_MS, CAST_GAP_MS).sort("place_", "t", "rank", "nth", "id")
             .with_row_index("row"))
    around = t.is_between("lo", "hi")
    sampled = frames.samples(S.parties, spans).join(at, on=WHO).filter(around)
    has = lambda P, w: P.db.sampled and P.db.q("select 1 from member_sample where guid=? and run_id=? and t between ? and ? limit 1", P.tank(), P.run, w.lo, w.hi)  # noqa: E731
    written = frames.event_places(S.parties, {S.number[P]: spans[S.number[P]] for P, w in wins if not has(P, w)}).join(at, on=WHO).filter(around)
    places = pl.concat([sampled, written]).with_columns(spell=lit(0))
    places = S.spaced(places, ["party"], ["t", "id"], SPOT_MS, SPOT_MS)
    moved = lambda c: col(c).sort_by("t", "id").last() - col(c).sort_by("t", "id").first()  # noqa: E731
    walked = (places.join(grid, on="party").filter(t.is_between(col("s"), col("s") + 1000)).group_by("party", "s")
              .agg(dx=moved("x"), dy=moved("y"), dt=moved("t"), rows=pl.len()).filter(col("rows") >= 2, col("dt") >= 400))
    gathered = t.is_between("b", "end")
    health = (S.read("taken", wins).join(at, on=WHO).filter(gathered, zero("max_hp") > 0).group_by("party")
              .agg(health=(lit(100.0) * col("hp") / col("max_hp")).sort_by("t", "id").last()))
    struck = (S.read("hits", wins).join(at, on=WHO).filter(gathered).group_by("party").agg(t=t.min(), end=col("end").first())
              .filter(col("t") != 0).select(before=seconds(col("end") - col("t"))))
    return dict(our_casts=casts.group_by("place_", "spell").agg(first=col("row").min(), casts=pl.len()).sort("first").drop("first"), our_walked=walked.select("dx", "dy", "dt"),
                our_health=health.select("health"), our_struck=struck)


def section(ctx):
    sec = MC.Section("tank-gather", "The tank's gather: casts per category, walk speed, first damage to the stand")
    found = windows(ctx)
    if not found:
        sec.notes.append("the reference has no tank")
        yield {}
        return sec
    T, spec, rw, wp, others = found
    sid = MC.SPEC_ID.get(spec)
    beg, st = span_of(rw)
    whole = st != rw.stand   # the window marks no begin ahead of its stand: all of it is measured
    ends, at_end = ("window's start to its end", "end of the window") if whole else ("gather begin to stand", "stand")
    if others:
        sec.notes.append(f"no party's tank is {spec}: ours is every party's tank ("
                         + ", ".join(sorted({P.members[P.tank()]['spec'] for P, w in wp})) + "), compared by role; the spells differ")
    sec.sources += [f"reference {ctx.ref.label} {spec}: Casts/Friendlies {beg:g}-{st:g} s; positions from every cached page with "
                    f"resources; {rw.label}",
                    f"ours {ctx.ours_label()}: the tank's rotation, cooldown, walk (move_ability ok), kick, item and chain "
                    f"(draw, tag_cast, ring) casts, the same spell within 0.35 s once; event x/y; {ends}; {len(wp)} parties",
                    f"categories: the tool's spec table ({'present' if sid in MC.SPEC_KIT else 'absent'}), DB2 spell effects for the rest; "
                    "speed = distance per second between position samples, seconds under 40 yd/s"]
    # pergather.py reads the keys of the gathers in processes of their own, which have to start ahead of the collecting
    if (book := ctx.win.exact()) and ctx.parties:
        book.ours(ctx.parties[0])
    casts = (ctx.sides().log_casts(MC.Win(beg - 2, st + 2)).filter(col("actor") == T).select("id", "s", "spell").sort("id")
             .select("s", "spell"))
    got = yield {"casts": casts, **(our_plan(ctx, wp) if wp else {})}
    rc = got["casts"].rows()
    rcat = Counter(ctx.spells.category(s, sid) for t, s in rc if beg <= t < st)
    rdur = st - beg
    spd = [v for v in (ctx.ref.speed(f"{T}.0", s + 0.5) for s in range(int(beg), int(st))) if v is not None and v < 40]  # a lookup a second
    o_cat, o_spell, cat_of = Counter(), Counter(), {}
    tot_s, durs = 0.0, []
    for P, w in wp:
        b, end = span_of(w)
        durs.append((end - b) / 1000)
        tot_s += (end - b) / 1000
    for n, s, casts in got["our_casts"].iter_rows() if wp else ():
        P = wp[n][0]
        cat_of[s] = ctx.spells.category(s, P.members[P.tank()]["spec_id"])
        o_cat[cat_of[s]] += casts
        o_spell[s] += casts
    o_spd = [v for dx, dy, dt in (got["our_walked"].iter_rows() if wp else ()) if (v := math.hypot(dx, dy) / (dt / 1000)) < 40]
    hp_end, first_dmg = (got[n].to_series().to_list() if wp else [] for n in ("our_health", "our_struck"))
    ts_ = tot_s or None
    rows = [[c, rcat.get(c, 0) / rdur, o_cat.get(c, 0) / ts_ if ts_ else None, MC.ratio(o_cat.get(c, 0) / ts_, rcat.get(c, 0) / rdur) if ts_ else None]
            for c in MC.CATEGORIES]
    sec.table(f"Casts per second of the {'window' if whole else 'gather'} by category (reference {rdur:g} s; ours {tot_s:.0f} party-s over {len(wp)} parties)",
              ["category", "reference /s", "ours /s", "ratio"], rows)
    sec.table("Walk", ["term", "reference", "ours (median)", "ratio"],
              [["tank speed median yd/s", MC.med(spd), MC.med(o_spd), MC.ratio(MC.med(o_spd), MC.med(spd))],
               ["window length s" if whole else "gather length s (begin to stand)", rdur, MC.med(durs), MC.ratio(MC.med(durs), rdur)],
               [f"first damage to {at_end} s", None, MC.med(first_dmg), None], [f"tank health % at the {at_end}", None, MC.med(hp_end), None]])
    sec.gap("tank walk speed", MC.med(spd), MC.med(o_spd), "tank walk", f"tank-gather: {rw.label}")
    if ts_:
        sec.gap("tank mitigation/control casts /s in the gather", rcat.get("mitigation/control", 0) / rdur,
                o_cat.get("mitigation/control", 0) / ts_, "tank casts", "tank-gather category table", higher_is_better=False)
    sec.headline = {"walk speed ref yd/s": MC.med(spd), "walk speed ours yd/s": MC.med(o_spd),
                    "mitigation/control ref /s": rcat.get("mitigation/control", 0) / rdur,
                    "mitigation/control ours /s": o_cat.get("mitigation/control", 0) / ts_ if ts_ else None}
    rs = Counter(s for t, s in rc if beg <= t < st)
    sec.table("Casts per second by spell", ["spell", "category", "reference /s", "ours /s", "ours per party"],
              [[ctx.spells.name(s), cat_of.get(s) or ctx.spells.category(s, sid), rs.get(s, 0) / rdur, o_spell.get(s, 0) / ts_ if ts_ else None,
                o_spell.get(s, 0) / len(wp) if wp else None]
               for s in sorted(MC.by_name(set(rs) | set(o_spell)), key=lambda s: -(rs.get(s, 0) / rdur + (o_spell.get(s, 0) / ts_ if ts_ else 0)))])
    sec.table("Reference cast timeline (s of the log's clock)", ["t", "spell", "category"],
              [[round(t, 2), ctx.spells.name(s), ctx.spells.category(s, sid)] for t, s in rc])
    pergather.tables(sec, ctx)
    return sec
