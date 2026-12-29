"""`idle`: the combat time without an action, over the fight and inside each cooldown, and the casts our log leaves out, a log beside our keys.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import math

import frames
import polars as pl
from frames import deferred, seconds, shared, zero
from polars import col, lit, when

MC = None

# a member is idle in neither a global cooldown nor a cast bar. A hit within HIT_NEAR_S of a cast is that cast's; an ability whose reference hits
# are its casts' in OWN_HITS of the cases strikes at the cast; when our log has under ROWS_LACK of its casts a minute, a hit of ours without a
# cast row is a cast our log leaves out.
IDLE_GCD_S, HIT_NEAR_S, OWN_HITS, ROWS_LACK, IDLE_WINDOW_S, BAR_MAX_S = 1.2, 0.6, 0.9, 0.6, 20.0, 3.0
DEDUPE_MS = 250     # the casts of a log: a spell again within this is the same cast
MEMBER = ["party", "place"]


def combat(times, key):
    """The stretches of combat (x, y) in whole seconds of each `key`, from the seconds `t` of the hits, `i` their order."""
    part = key or [lit(0)]
    return (times.select(*key, t=col("t").cast(pl.Int64)).unique().sort(*key, "t")
            .with_columns(run=((col("t") - col("t").shift(1).over(part)) > MC.COMBAT_GAP_S).fill_null(True).cum_sum().over(part))
            .group_by(*key, "run").agg(x=col("t").min(), y=col("t").max()).filter(col("y") - col("x") >= MC.COMBAT_MIN_S)
            .sort(*key, "x").with_columns(i=pl.int_range(pl.len()).over(part)).drop("run"))


def gaps(actions, stretches, on, key):
    """The seconds `g` inside each stretch (x, y, `i` of its `key`) in which none of `actions` (begin, end; joined `on`) runs, in the order of
    the stretches and of time: an action holds the member for the global cooldown from its begin, or for its cast bar when that is longer."""
    part = [*key, "i"]
    busy = actions.with_columns(end=pl.max_horizontal(col("end"), col("begin") + IDLE_GCD_S))
    inside = (stretches.join(busy, on=on).filter(col("begin") < col("y"), col("end") > col("x")).sort(*part, "begin", "end")
              .with_columns(free=pl.max_horizontal(col("x"), col("end").cum_max().shift(1).over(part))))
    between = inside.filter(col("begin") > col("free")).select(*part, tail=lit(0), at="begin", g=col("begin") - col("free"))
    last = (stretches.join(inside.group_by(part).agg(end=col("end").max()), on=part, how="left")
            .with_columns(free=pl.max_horizontal(col("x"), col("end"))).filter(col("y") > col("free"))
            .select(*part, tail=lit(1), at=lit(0.0), g=col("y") - col("free")))
    return pl.concat([between, last.with_columns(col("g").cast(pl.Float64))]).sort(*part, "tail", "at")


def listed(frame, key, value, order):
    """The values of `value` of each `key` in the order of the columns `order`, to sum as Python sums floats."""
    return frame.group_by(key).agg(col(value).sort_by(order))


def by_key(got):
    """{key values: list} of a `listed` frame."""
    return {row[:-1]: row[-1] for row in got.iter_rows()}


def names_of(rows, spells):
    """The names of the spells of `rows`, looked up once the plan has read them."""
    schema = dict(spell=pl.Int64, name=pl.String)

    def look(found):
        ids = found["spell"].to_list()
        return pl.DataFrame({"spell": ids, "name": [spells.name(i) for i in ids]}, schema=schema)
    return deferred(rows.select("spell").unique(), look, schema)


def uncast(hits, casts, key):
    """The distinct times of `hits` (`t`) with none of `casts` (`t`) of its `key` within HIT_NEAR_S."""
    over_ = math.nextafter(HIT_NEAR_S, math.inf)
    free = (hits.with_columns(from_=col("t") - HIT_NEAR_S).sort("from_")
            .join_asof(casts.select(*key, c="t").sort("c"), left_on="from_", right_on="c", by=key, strategy="forward", check_sortedness=False)
            .filter(col("c").is_null() | (col("c") > col("t") + HIT_NEAR_S)).select(*key, "t", spell=lit(0)))
    # one a time: nothing within HIT_NEAR_S of the last one kept
    return MC.sides.Sides.spaced(free, key, ["t"], over_, over_).drop("spell")


def bars(begins, ends, key):
    """(begin, end) of each of `begins` (`t`) with the first of `ends` (`t`) of its `key` within BAR_MAX_S after it (none: an instant)."""
    return (begins.with_columns(from_=col("t") - 0.05).sort("from_")
            .join_asof(ends.select(*key, e="t").sort("e"), left_on="from_", right_on="e", by=key, strategy="forward", check_sortedness=False)
            .select(*key, begin="t", end=when(col("e") <= col("t") + BAR_MAX_S).then("e").otherwise("t")))


def cross(casts, stretches, on):
    """The parts of the IDLE_WINDOW_S after each of `casts` (`t`, `c` its order) inside the stretches (x, y, `i`) joined `on`."""
    return (casts.join(stretches, on=on).with_columns(u=pl.max_horizontal(col("t"), col("x").cast(pl.Float64)),
                                                     v=pl.min_horizontal(col("t") + IDLE_WINDOW_S, col("y").cast(pl.Float64)))
            .filter(col("v") > col("u")).drop("t", "x", "y").rename({"u": "x", "v": "y"}))


def rows_of(ctx, side, wp, rw):
    """The plan: the gaps and lengths of both sides over the fight and inside each cooldown, and the casts our log leaves out."""
    # the log is read first: a window its pages do not cover stops here
    pressed = side.log_casts(rw)
    blows = side.log_blows(rw)
    spells, r = ctx.spells, ctx.ref
    first = side.log_players().select("sp", actor="first").pipe(shared)
    made = (frames.log_events(r, "Casts", "Friendlies").filter(col("type") == "cast", ~col("ability").is_in(list(MC.NOT_A_CAST)), side.in_window(rw))
            .select("id", t="ts", actor="source", spell="ability", s=seconds(col("ts") - r.zero_ms)))
    names = side.names(spells, wp)

    def log(casts):
        return (side.spaced(casts.join(first, on="actor"), ["actor", "spell"], ["t", "id"], DEDUPE_MS, DEDUPE_MS).join(names, on="spell")
                .select("sp", "name", "id", t="s"))
    casts, every = log(pressed.drop("sp")).pipe(shared), log(made)
    hits = blows.select("sp", "actor", "spell", "s").join(first, on=["sp", "actor"]).join(names, on="spell").select("sp", "name", t="s")
    ref_at = casts.group_by("sp", "name").agg(n=pl.len(), first=col("id").min()).pipe(shared)
    # an ability cast within half a second of the cast before it, as a rule, waits for no global cooldown
    close = (casts.sort("sp", "t", "name").with_columns(before=col("t").shift(1).over("sp")).filter(col("t") - col("before") < 0.5)
             .group_by("sp", "name").agg(near=pl.len()))
    free = ref_at.join(close, on=["sp", "name"], how="left").filter(col("near").fill_null(0) >= 0.4 * col("n")).select("sp", "name").pipe(shared)
    struck = hits.join(ref_at.select("sp", "name"), on=["sp", "name"], how="semi").pipe(shared)
    missed = uncast(struck, every, ["sp", "name"]).group_by("sp", "name").agg(missed=pl.len())
    strikes = (struck.group_by("sp", "name").agg(hits=pl.len()).join(missed, on=["sp", "name"], how="left")
               .filter(col("missed").fill_null(0) <= (1 - OWN_HITS) * col("hits")).select("sp", "name")).pipe(shared)
    # the logs write a cast bar's begin and its end (begincast, cast); our row has its begin, and its hit or heal is its end
    begun = (frames.log_events(r, "Casts", "Friendlies").filter(col("type") == "begincast", side.in_window(rw))
             .join(first, left_on="source", right_on="actor").join(names, left_on="ability", right_on="spell")
             .select("sp", "name", b=seconds(col("ts") - r.zero_ms))).pipe(shared)
    barred = (begun.group_by("sp", "name").agg(begins=pl.len()).join(ref_at, on=["sp", "name"], how="left")
              .filter(col("begins") >= 0.5 * col("n").fill_null(0)).join(free, on=["sp", "name"], how="anti").select("sp", "name")).pipe(shared)
    bar = lambda x: x.join(barred, on=["sp", "name"], how="semi")  # noqa: E731
    plain = lambda x: x.join(barred, on=["sp", "name"], how="anti")  # noqa: E731
    paced = casts.join(free, on=["sp", "name"], how="anti")
    ref_actions = pl.concat([bar(paced).sort("t").join_asof(begun.sort("b"), left_on="t", right_on="b", by=["sp", "name"], check_sortedness=False)
                             .select("sp", "name", begin=when(col("b") >= col("t") - BAR_MAX_S).then("b").otherwise("t"), end="t"),
                             plain(paced).select("sp", "name", begin="t", end="t")]).pipe(shared)
    # combat of the log: the hits of all its players
    ref_combat = combat(blows.select(t="s"), []).pipe(shared)
    ref_spans = side.specs.select("sp").join(ref_combat, how="cross").pipe(shared)

    mine = side.members(wp).filter(col("sp").is_not_null()).select(*MEMBER, "sp").pipe(shared)
    # the minutes of a specialization's windows, summed member by member
    ours_ms = {}
    for _, w, sp, _ in ours_members(ctx, side, wp):
        ours_ms[sp] = ours_ms.get(sp, 0) + (w.hi - w.lo)
    ref_min = (rw.hi - rw.lo) / 60
    ours_min = pl.LazyFrame({"sp": list(ours_ms), "ours_min": [x / 60000 for x in ours_ms.values()]}, schema=dict(sp=pl.Int64, ours_min=pl.Float64))

    cast = side.spaced(side.casts(wp, MC.ALL_SOURCES), ["party", "guid", "spell"], ["t", "rank", "nth", "id"], 350, 350).filter(col("sp").is_not_null())
    at = cast.join(names, on="spell").select(*MEMBER, "sp", "name", t=seconds(col("t"))).pipe(shared)
    landed_hits = side.our_hits(wp).pipe(shared)
    ours_combat = combat(landed_hits.select("party", t=seconds(col("t"))), ["party"]).pipe(shared)
    mine_hits = landed_hits.filter(col("sp").is_not_null()).join(names, on="spell").select(*MEMBER, "sp", "name", "id", ms="t", t=seconds(col("t"))).pipe(shared)
    # ticks and echoes strike without a cast on both sides: only an ability our log has clearly fewer casts of lacks rows
    rows_of_ours = at.group_by("sp", "name").agg(rows=pl.len()).pipe(shared)
    lacking = (strikes.join(ref_at, on=["sp", "name"]).join(ours_min, on="sp").join(rows_of_ours, on=["sp", "name"], how="left")
               .filter(col("ours_min") > 0, col("rows").fill_null(0) / col("ours_min") < ROWS_LACK * col("n") / (col("n") * 0 + ref_min)).select("sp", "name"))
    lacking_hits = mine_hits.join(lacking, on=["sp", "name"], how="semi").pipe(shared)
    extra = uncast(lacking_hits.select(*MEMBER, "name", "t"), at, [*MEMBER, "name"]).pipe(shared)
    order = lacking_hits.group_by("sp", "name").agg(first=pl.struct(*MEMBER, "ms", "id").min())
    missing = (order.join(extra.join(mine, on=MEMBER).group_by("sp", "name").agg(c=pl.len()), on=["sp", "name"])
               .filter(col("c") >= 5).join(rows_of_ours, on=["sp", "name"], how="left").sort("sp", "c", "first", descending=[False, True, False]))

    healed = side.read("heals", wp).join(side.members(wp).select("party", "guid", "place", "sp", "lo", "hi"), on=["party", "guid"]).filter(
        col("t").is_between("lo", "hi"), col("sp").is_not_null()).select(*MEMBER, "sp", spell=zero("spell"), t=seconds(col("t"))).pipe(shared)
    lands = pl.concat([mine_hits.select(*MEMBER, "sp", "name", "t"),
                       healed.join(names_of(healed, spells), on="spell").select(*MEMBER, "sp", "name", "t")])
    lands = bar(lands).select(*MEMBER, "name", "t")
    paced = at.join(free, on=["sp", "name"], how="anti")
    actions = pl.concat([bars(bar(paced).select(*MEMBER, "name", "t"), lands, [*MEMBER, "name"]).select(*MEMBER, begin="begin", end="end"),
                         plain(paced).select(*MEMBER, begin="t", end="t"),
                         extra.select(*MEMBER, begin="t", end="t")]).pipe(shared)

    # over the fight
    spans = mine.join(ours_combat, on="party").pipe(shared)
    out = {"combat": ref_combat.select(d=col("y") - col("x")),
           "ref_gaps": listed(gaps(ref_actions, ref_spans, ["sp"], ["sp"]), ["sp"], "g", ["i", "tail", "at"]),
           "gaps": listed(gaps(actions, spans, MEMBER, MEMBER), MEMBER, "g", ["i", "tail", "at"]),
           "lengths": listed(spans.with_columns(d=col("y") - col("x")), MEMBER, "d", "i")}

    # inside the seconds after each cooldown
    minutes = (rw.hi - rw.lo) / 60
    cds = ref_at.filter(col("n") >= MC.COOLDOWN_CASTS).filter(~(col("n") / (col("n") * 0 + minutes) > MC.COOLDOWN_CPM)).pipe(shared)
    of_cd = cds.select("sp", "name")
    key = ["sp", "name"]
    spans = (cross(casts.join(of_cd, on=key, how="semi").sort("t", "id").select("sp", "name", "t", c=pl.int_range(pl.len())), ref_spans, "sp")
             .sort("sp", "name", "c", "i").with_columns(i=pl.int_range(pl.len()).over(key)).pipe(shared))
    out |= {"cooldowns": cds.sort("sp", "first").select("sp", "name"),
            "ref_in": listed(gaps(ref_actions.drop("name"), spans, ["sp"], key), key, "g", ["i", "tail", "at"]),
            "ref_in_lengths": listed(spans.with_columns(d=col("y") - col("x")), key, "d", "i")}
    key = [*MEMBER, "name"]
    after = at.join(of_cd, on=["sp", "name"], how="semi").sort(*key, "t").select(*key, "t", c=pl.int_range(pl.len()).over(key))
    spans = cross(after, ours_combat, "party").sort(*key, "c", "i").with_columns(i=pl.int_range(pl.len()).over(key)).pipe(shared)
    out |= {"in": listed(gaps(actions, spans, MEMBER, key), key, "g", ["i", "tail", "at"]),
            "in_lengths": listed(spans.with_columns(d=col("y") - col("x")), key, "d", "i"),
            "missing": missing.select("sp", "name", "c", "rows")}
    return out


def ours_members(ctx, side, wp):
    """(party number, window, specialization number, member's place) of our members that are compared, in the order of the parties."""
    at = {spec: i for i, spec in enumerate(side.both)}
    return [(side.number[P], w, at[m["spec"]], i) for P, w in wp for i, m in enumerate(P.members.values()) if m["spec"] in at]


def figures(ctx, got, wp):
    """({sp: (the reference's idle share, ours)}, the rows of the cooldowns, the casts our log leaves out)."""
    side = ctx.sides()
    of = {}
    for party, _, sp, place in ours_members(ctx, side, wp):
        of.setdefault(sp, []).append((party, place))
    ref_length = sum(got["combat"]["d"].to_list())
    ref_gaps, our_gaps, lengths = by_key(got["ref_gaps"]), by_key(got["gaps"]), by_key(got["lengths"])
    shares = {}
    for sp in range(len(side.both)):
        span = sum(sum(lengths.get(k, [])) for k in of.get(sp, []))
        r_share = sum(ref_gaps.get((sp,), [])) / ref_length
        shares[sp] = r_share, sum(sum(our_gaps.get(k, [])) for k in of.get(sp, [])) / span if span else None
    ref_in, ref_in_length, our_in, our_in_length = (by_key(got[n]) for n in ("ref_in", "ref_in_lengths", "in", "in_lengths"))
    inside = []
    for sp, name in got["cooldowns"].iter_rows():
        total = sum(sum(our_in_length.get((*k, name), [])) for k in of.get(sp, []))
        if (sp, name) in ref_in_length and total:
            inside.append([side.both[sp], name, sum(ref_in.get((sp, name), [])) / sum(ref_in_length[sp, name]),
                           sum(sum(our_in.get((*k, name), [])) for k in of.get(sp, [])) / total])
    left_out = [[side.both[sp], name, c, rows or 0] for sp, name, c, rows in got["missing"].iter_rows()]
    return shares, inside, left_out


def section(ctx):
    sec = MC.Section("idle", "Combat time without an action, over the fight and inside each cooldown, and the casts our log leaves out")
    rw = ctx.win.ref(ctx.ref, ctx.parties)
    wp = MC.window_parties(ctx)
    sec.sources += [f"reference {ctx.ref.label}: Casts and DamageDone/Friendlies, {rw.label}", f"ours {ctx.ours_label()}: every cast and "
                    f"Combat.damage.done; {len(wp)} parties, {ctx.win.describe()}",
                    f"idle = combat seconds outside the {IDLE_GCD_S:g} s, or the cast bar, of an action; action = a cast, but no cooldown or defensive cast between "
                    f"two actions of the reference (it shares no global cooldown); inside = the {IDLE_WINDOW_S:g} s after the cooldown's cast; no cast "
                    f"row = hits of ours without a cast within {HIT_NEAR_S:g} s, of an ability that strikes at its cast in {OWN_HITS:.0%} of the reference's hits "
                    f"and has under {ROWS_LACK:.0%} of its casts a minute in our log: "
                    "counted as actions"]
    side = ctx.sides()
    got = yield rows_of(ctx, side, wp, rw)
    shares, inside, left_out = figures(ctx, got, wp)
    rows = []
    for sp, spec in enumerate(side.both):
        r, o = shares[sp]
        rows.append([spec, r, o, MC.ratio(o, r)])
        if ctx.ours:
            sec.gap(f"{spec} idle share of combat", r, o, f"{spec} idle", "idle")
    sec.table("idle share of combat", ["spec", "reference", "ours", "ratio"], rows)
    sec.table("idle share of the seconds after a cooldown", ["spec", "cooldown", "reference", "ours"], sorted(inside, key=lambda r: r[2] - r[3]))
    sec.table("our hits with no cast row (counted as actions)", ["spec", "ability", "hits without a cast", "cast rows"], left_out)
    return sec
