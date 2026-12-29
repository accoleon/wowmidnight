"""`mana`: the healer's mana every MANA_STEP_S beside the logged healer's, what each spent it on and what gave it back.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import math
import re
from collections import Counter

import frames
import polars as pl
import stretch
from frames import seconds, zero
from polars import col, lit, when
from sides import WHO

MC = None
MANA_STEP_S = 10
FREE_PAIR_S = (0.5, 4.0)   # a cast's cost is read from the next cast's reading this long after it
NEAR_FULL = 0.995          # a reading this near the most held has lost regeneration to the cap
REGEN_PAIR_S = 6           # two casts farther apart may have a drink between them
REGEN_BELOW = 0.97         # a member this full gains less than it regenerates
CAST_ORDER = ["n", "t", "rank", "nth", "id"]     # our casts: party by party, in time


def middle(name):
    """The median of a group's floats, the mean of the two middle ones of an even count."""
    ordered = col(name).sort()
    return (ordered.get((pl.len() - 1) // 2) + ordered.get(pl.len() // 2)) / 2


def in_order_of(groups):
    """Groups in the order of their `first`, which is left out."""
    return groups.sort("first").drop("first")


def steps(lo, hi):
    """The starts of the series' steps."""
    return pl.LazyFrame({"s": list(range(int(lo), math.ceil(hi), MANA_STEP_S))}, schema=dict(s=pl.Int64))


def read_by(hi):
    """The second a step's reading lies ahead of, in a series that ends at `hi`."""
    return pl.min_horizontal(col("s") + MANA_STEP_S, hi).cast(pl.Float64).alias("before")


def series(at, readings, by=None):
    """A row of `at` (the steps) with `share`, the last reading [(sec, share)] by its end, null before the first. `readings` sorted by `sec`, the
    later of two at one second last."""
    return at.sort("before").join_asof(readings, left_on="before", right_on="sec", by=by, strategy="backward", allow_exact_matches=False, check_sortedness=False)


def counted_times(second, ends):
    """How many of the compared log windows hold the log's second."""
    return lit(1) if ends is None else sum(((second <= end).cast(pl.Int64) for end in ends), lit(0))


def regeneration(readings, gains, by):
    """A row of `by` with `pairs`, `low`, `middle`, `high`: the lower quarter, the median and the upper quarter of the mana regained a minute, in % of the full
    mana, between two successive readings. `readings`: `by`, `place` in their order, `sec`, `held` (the share before the cast), `cost` (its share or null: such a
    pair is left out); `gains`: `by`, `sec`, `gain` (its share)."""
    following = lambda name: col(name).shift(-1).over(by, order_by="place")  # noqa: E731
    pairs = (readings.with_columns(until=following("sec"), then=following("held"))
             .filter(col("cost").is_not_null(), (col("until") - col("sec")).is_between(0.5, REGEN_PAIR_S), pl.max_horizontal("held", "then") <= REGEN_BELOW))
    given = (pairs.select(by, "place", "sec", "until").join(gains.select(by, "gain", at="sec"), on=by).filter(col("sec") < col("at"), col("at") <= col("until"))
             .group_by(by, "place").agg(col("gain").sum()))
    rates = pairs.join(given, on=[by, "place"], how="left").select(
        by, rate=6000 * (col("then") - col("held") + col("cost") - col("gain").fill_null(0.0)) / (col("until") - col("sec")))
    at = lambda q: col("rate").sort().get((q * (pl.len() - 1)).floor().cast(pl.Int64))  # noqa: E731
    return rates.group_by(by).agg(pl.len().alias("pairs"), at(0.25).alias("low"), at(0.5).alias("middle"), at(0.75).alias("high"))


def gain_pages(ref, actor, lo, hi):
    """The Resources pages of one player that cover [lo, hi]; None when none are cached."""
    pages = [x for x in ref._event_pages("Resources", "Friendlies", True) if re.search(rf"sourceID: ?{actor}\b", ref.pages[x[0]])]
    # filtered pages, so their spans are read here: the merge counts only unfiltered ones as coverage
    covered = pages and ref._covered([(start, end) for _, _, start, end in pages], ref.zero_ms + int(lo * 1000), ref.zero_ms + int(hi * 1000))
    return pages if covered else None


def gain_frame(ref, pages):
    """The events of these pages in the columns a mana gain is read from."""
    rows = [(e["timestamp"], e["type"], e.get("sourceID"), e.get("abilityGameID"), e.get("resourceChangeType"), e.get("resourceChange", 0) - e.get("waste", 0))
            for e in ref._merged(pages)[0]]
    return pl.LazyFrame(rows, schema=dict(ts=pl.Int64, type=pl.String, source=pl.Int64, ability=pl.Int64, rtype=pl.Int64, gained=pl.Int64), orient="row")


def windows(ctx, sec):
    """(the log's window, its healers, the compared stretch, our compared parties with a healer, {party: its own window}). `sec` takes the source
    lines of the compared keys."""
    rw = ctx.win.ref(ctx.ref, ctx.parties)
    hs = ctx.ref.by_role("healer")
    st = stretch.compared(ctx, sec, rw)
    wp = [(P, w) for P, w in st.parties if P.by_role("healer")]
    return rw, hs, st, wp, dict(MC.window_parties(ctx))


def log_plan(ctx, rw, healer, st, wp):
    """The log's frames of `section`, and the price of each spell as a share of the full mana."""
    ref, S = ctx.ref, ctx.sides()
    ref.events("Casts", "Friendlies", rw.lo, rw.hi)      # raises where no page covers the window
    ref.events("Healing", "Friendlies", rw.lo, rw.hi)
    casts = (frames.log_made(ref).filter(S.in_window(rw), col("source") == healer, ~col("ability").is_in(list(MC.NOT_A_CAST)).fill_null(False))
             .sort("id").with_columns(s=seconds(col("ts") - ref.zero_ms)).with_columns(times=counted_times(col("s"), st.ends)).pipe(frames.shared))
    held = (casts.join(frames.log_resources(ref).filter(col("rtype") == 0, zero("most") != 0), on="id")
            .with_columns(paid=when(zero("cost") != 0).then(col("cost") / col("most"))).pipe(frames.shared))
    price = held.filter(col("paid").is_not_null()).group_by("ability").agg(price=middle("paid")).pipe(frames.shared)
    paid = held.group_by("id").agg(paid=col("paid").sort_by("nth").drop_nulls().last())
    pressed = casts.filter(~col("made")).join(paid, on="id", how="left").sort("id").with_columns(paid=col("paid").fill_null(0.0))
    most = held.select(rmax=col("most").max().fill_null(0.0))
    heal = (frames.log_events(ref, "Healing", "Friendlies").filter(S.in_window(rw), col("source") == healer, col("type").is_in(["heal", "absorbed"]))
            .with_columns(times=counted_times(seconds(col("ts") - ref.zero_ms), st.ends)))
    readings = held.select("id", "nth", sec=col("s") - rw.stand, share=col("held") / col("most"))
    out = dict(
        ref_series=series(steps(rw.lo - rw.stand, rw.hi - rw.stand).with_columns(read_by(lit(float(rw.hi - rw.stand)))), readings.sort("sec", "id", "nth"))
        .select("s", "share").sort("s"),
        ref_price=price,
        ref_casts=in_order_of(pressed.group_by("ability").agg(first=col("id").min(), casts=col("times").sum(), free=(col("times") * (col("paid") == 0)).sum(),
                                                               spent=(col("paid") * col("times")).sort_by("id").cum_sum().last())),
        ref_heal=heal.group_by("ability").agg((zero("amount") * col("times")).sum()))
    cut, s, given = max(st.cuts(rw)), seconds(col("ts") - ref.zero_ms), pl.LazyFrame(schema=dict(side=pl.Int64, sec=pl.Float64, gain=pl.Float64))
    if pages := gain_pages(ref, healer, rw.lo, cut):
        gains = (gain_frame(ref, pages).with_row_index("id").filter(col("type") == "resourcechange", col("rtype") == 0, col("source") == healer, s.is_between(rw.lo, cut))
                 .join(most, how="cross")
                 .with_columns(part=when(col("rmax") != 0).then(col("gained") / col("rmax") * counted_times(s, st.ends)).otherwise(0.0)))
        given = gains.filter(col("rmax") != 0).select(side=lit(0, pl.Int64), sec=s, gain=col("gained") / col("rmax"))
        out["ref_gains"] = in_order_of(gains.group_by("ability").agg(first=col("id").min(), gained=col("part").sort_by("id").cum_sum().last()))
    read = held.sort("s", "id", "nth").with_row_index("place").select("place", side=lit(0, pl.Int64), sec=(col("s") - rw.stand) + rw.stand, held=col("held") / col("most"),
                                                                       cost=zero("cost") / col("most"))
    out["ref_rate"] = regeneration(read, given, "side")
    return out, price


def our_plan(ctx, rw, wp, full, price):
    """Our frames of `section`."""
    S = ctx.sides()
    at = pl.LazyFrame([(S.number[P], P.by_role("healer")[0], float(w.lo), float(w.hi), float(max(w.lo, P.start)), float(full[P].hi), float(w.stand), n)
                       for n, (P, w) in enumerate(wp)],
                      schema=dict(party=pl.Int64, guid=pl.Int64, lo=pl.Float64, hi=pl.Float64, after=pl.Float64, full=pl.Float64, stand=pl.Float64, n=pl.Int64), orient="row")
    spans = {S.number[P]: (w.lo, full[P].hi) for P, w in wp}
    died = (frames.payload(S.parties, {"death": ("died",)}, {"cause": pl.String}, spans).join(at, on=["party", "guid"]).filter(col("t") >= col("after"))
            .group_by("party").agg(death=col("t").min()))
    dies = col("death").is_not_null() & (col("death") != 0)
    # a window ends at the healer's death; the series runs on the party's own clock, to the end of its own window
    bounds = (at.join(died, on="party", how="left")
              .with_columns(end=when(dies).then(pl.min_horizontal("hi", "death")).otherwise("hi"),
                            last=when(dies).then(pl.min_horizontal("full", "death")).otherwise("full"))
              .pipe(frames.shared))
    wins = [(P, MC.Win(w.lo, full[P].hi)) for P, w in wp]
    # a cast's row is written when the cast is verified, so the rows of the window's last casts lie after its end
    written = {i: (lo, hi + MC.VERIFY_MAX_MS) for i, (lo, hi) in spans.items()}
    power = (frames.payload(S.parties, {"rotation": ("cast_verified", "cast_unverified")}, {"power_before": pl.Int64}, written)
             .select("party", "guid", "id", nth="t", power="power_before", source=lit("rotation")))
    casts = (S.casts(wins, ("rotation", "heal")).join(bounds.select("party", "guid", "end", "last", "stand", "n"), on=WHO).filter(col("t") <= col("last"))
             .join(power, on=["party", "guid", "source", "id", "nth"], how="left").pipe(frames.shared))
    with_mana = casts.filter(col("source") == "rotation", zero("power") > 0)
    top = with_mana.group_by("party").agg(top=col("power").max()).pipe(frames.shared)
    readings = (with_mana.join(top, on="party").select("party", "n", "t", "rank", "nth", "id", sec=seconds(col("t") - col("stand")), share=col("power") / col("top"))
                .sort("sec", "n", "t", "rank", "nth", "id").select("party", "sec", "share"))
    lo, hi = rw.lo - rw.stand, rw.hi - rw.stand
    ends = seconds(col("last") - col("stand"))
    grid = bounds.join(steps(lo, hi), how="cross").filter(col("s") < ends.ceil()).select("party", "n", "s", read_by(ends))
    cast = casts.filter(col("t") <= col("end"))
    pairs = (cast.join(top, on="party").join(price.rename({"ability": "spell"}), on="spell", how="left")
             .with_columns(next_t=col("t").shift(-1).over("party", order_by=CAST_ORDER), y=col("power").shift(-1).over("party", order_by=CAST_ORDER))
             .with_columns(dt=seconds(col("next_t") - col("t")), rise=col("y") - col("power"), cost=col("price").fill_null(0.0) * col("top"))
             .filter(zero("power") != 0, zero("y") != 0, col("y") < lit(NEAR_FULL) * col("top"), col("dt").is_between(*FREE_PAIR_S)).pipe(frames.shared))
    rate = pairs.with_columns(rate=(col("rise") + col("cost")) / col("dt")).group_by("party").agg(
        fast=col("rate").sort().get((0.9 * (pl.len() - 1)).floor().cast(pl.Int64)), rate=middle("rate"))
    paid = col("cost") > col("rate") * col("dt")
    read = pairs.join(rate, on="party").filter(paid, (col("fast") - col("rate")) * col("dt") < col("cost") / 2)
    within = col("t").is_between("lo", "end")
    heals = S.read("heals", [(P, w) for P, w in wp]).join(bounds, on=["party", "guid"]).filter(within)
    energize = (frames.payload(S.parties, {"metrics": ("energize", "periodic_energize")}, {"spell": pl.Int64, "power": pl.Int64, "change": pl.Int64}, spans)
                .join(bounds, on=["party", "guid"]).filter(within).join(top, on="party", how="left").pipe(frames.shared))
    held = (cast.filter(col("source") == "rotation", zero("power") > 0).join(top, on="party").join(price.rename({"ability": "spell"}), on="spell", how="left")
            .sort(CAST_ORDER).with_row_index("place").select("place", "n", sec=seconds(col("t")), held=col("power") / col("top"), cost="price"))
    given = energize.filter(col("power") == 0, zero("top") != 0).select("n", sec=seconds(col("t")), gain=zero("change") / col("top"))
    return dict(
        our_rate=regeneration(held, given, "n"),
        our_bounds=bounds.sort("n").select("lo", "end"),
        our_series=series(grid, readings, by="party").select("n", "s", "share").sort("n", "s"),
        our_casts=in_order_of(cast.sort(CAST_ORDER).with_row_index("row").group_by("spell").agg(first=col("row").min(), casts=pl.len())),
        our_read=read.group_by("spell").agg(read=pl.len(), free=(col("rate") * col("dt") - col("rise") < col("cost") / 2).sum()),
        our_heal=heals.group_by("spell").agg(zero("effective").sum()),
        our_energize=energize.select(rows=pl.len()),
        our_gains=in_order_of(energize.filter(col("power") == 0, zero("top") != 0).sort("n", "t", "id").with_row_index("row").group_by("spell")
                              .agg(first=col("row").min(), gained=(zero("change") / col("top")).sort_by("row").cum_sum().last())))


def section(ctx):
    """The healer's mana beside the logged healer's, what each spent it on and what gave it back."""
    sec = MC.Section("mana", "Healer's mana: the reading every 10 s, the casts it went to and the gains")
    rw, hs, st, wp, full = windows(ctx, sec)
    sec.sources += [f"reference {ctx.ref.label}: the mana (classResources) of Casts/Friendlies, {rw.lo:g}-{rw.hi:g} s; a cast costs what its event says",
                    f"ours {ctx.ours_label()}: `power_before` of the healer's verified casts, its Combat.heal.done; {len(wp)} parties",
                    "ours spends the reference's median paid cost a cast, less the share of casts seen to spend under half of it: the next cast's "
                    "`power_before` within 4 s, the member's regeneration taken off. A cost that is lowered but not below half is priced as paid"]
    if not hs:
        sec.notes.append("the reference has no healer")
        yield {}
        return sec
    out, price = log_plan(ctx, rw, hs[0], st, wp)
    got = yield {**out, **(our_plan(ctx, rw, wp, full, price) if wp else {})}

    def counted(name, column):
        """A Counter of a frame's rows by their first column, in their order."""
        out = Counter()
        for row in got[name].iter_rows(named=True) if name in got else ():
            out[next(iter(row.values()))] = row[column]
        return out
    rs = dict(got["ref_series"].iter_rows())
    price = dict(got["ref_price"].iter_rows())
    rcasts, rfree, rspent = (counted("ref_casts", n) for n in ("casts", "free", "spent"))
    rheal, ocasts, oheal = counted("ref_heal", "amount"), counted("our_casts", "casts"), counted("our_heal", "effective")
    read, free, ogain = counted("our_read", "read"), counted("our_read", "free"), counted("our_gains", "gained")
    gain_rows = got["our_energize"].item() if wp else 0
    ours = [(P, {}) for P, _ in wp]
    for n, s, share in got["our_series"].iter_rows() if wp else ():
        ours[n][1][s] = share
    lived = 0.0
    for lo, end in got["our_bounds"].iter_rows() if wp else ():
        lived += (end - lo) / 1000
    sec.table(f"Mana, % of the most held, at the end of each {MANA_STEP_S} s (a party's column ends with its healer's death)",
              ["s", "reference", *(P.suffix or P.group for P, _ in ours)],
              [[f"{s:+d}", None if v is None else round(100 * v), *(None if x.get(s) is None else round(100 * x[s]) for _, x in ours)] for s, v in rs.items()])
    dur = st.seconds(rw)
    rows = []
    for spell in set(rcasts) | set(ocasts):
        rn, on = 60 * rcasts[spell] / dur, 60 * ocasts[spell] / lived if lived else None
        pc = price.get(spell)
        unpaid = free[spell] / read[spell] if read[spell] else 0
        rows.append([ctx.spells.name(spell), spell, rn, on, None if pc is None else 100 * pc,
                     None if pc is None else 100 * MC.ratio(rfree[spell], rcasts[spell]) if rcasts[spell] else None,
                     read[spell] or None, 100 * unpaid if read[spell] else None,
                     None if pc is None else 60 * 100 * rspent[spell] / dur,
                     None if pc is None or on is None else 100 * pc * on * (1 - unpaid), rheal[spell] / dur, oheal[spell] / lived if lived else None])
    rows.sort(key=lambda r: -max(r[8] or 0, r[9] or 0, (r[2] + (r[3] or 0)) / 1000))
    sec.table("Casts and mana a minute (cost: % of the full mana; no cost: free, or no cast of it in the reference)",
              ["spell", "id", "ref casts", "our casts", "cost %", "ref free %", "our casts read", "our free %", "ref mana %", "our mana %",
               "ref healing /s", "our healing /s"], rows)
    sec.headline = {"mana spent % a minute ref": sum(r[8] or 0 for r in rows), "mana spent % a minute ours": sum(r[9] or 0 for r in rows)}
    gains = "ref_gains" in got
    if not gains:
        sec.notes.append("no gains of the reference: no Resources page of its healer is cached (tools/wcl-ref/wcl-ref resources)")
    rgain = counted("ref_gains", "gained")
    rates = {name: {who: r for who, *r in got[name].iter_rows()} for name in ("ref_rate", "our_rate") if name in got}
    none = [0, None, None, None]
    sec.table("Regeneration, % of the full mana a minute, between two casts at most 6 s apart, both under 97 % (the mana gained plus the first cast's "
              "cost, less the gains listed below; the middle half of the pairs)",
              ["side", "pairs", "a quarter under", "median", "a quarter over"],
              [["reference", *rates["ref_rate"].get(0, none)], *([P.suffix or P.group, *rates["our_rate"].get(n, none)] for n, (P, _) in enumerate(ours))])
    if wp and not gain_rows:
        sec.notes.append("no gains of ours: the archive holds no `Combat.metrics.energize` row, which older servers wrote only under `Bot.Debug.SpellHits`")
    if rgain or ogain:
        sec.table("Mana gained by source, % of the full mana a minute (regeneration is in neither)", ["spell", "id", "reference", "ours"],
                  [[ctx.spells.name(s), s, None if not gains else 100 * 60 * rgain[s] / dur,
                    100 * 60 * ogain[s] / lived if lived and gain_rows else None]
                   for s in sorted(set(rgain) | set(ogain), key=lambda s: -(rgain[s] / dur + (ogain[s] / lived if lived else 0)))])
    return sec
