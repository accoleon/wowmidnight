"""The auras members and logged players hold, as frames of their changes: `by`, `t` seconds, `kind` on, change or off, `order` of the changes.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import frames
import polars as pl
from frames import seconds, shared
from polars import col, lit, when

MC = None
LOG_KINDS = {"applybuff": "on", "removebuff": "off", "refreshbuff": "change", "applybuffstack": "change", "removebuffstack": "change"}
OUR_SHAPE = dict(party=pl.Int64, guid=pl.Int64, t=pl.Int64, id=pl.Int64, spell=pl.Int64, what=pl.Int64, caster=pl.Int64)


def named(x, spells):
    """`x` with `name` and `lname` of its `spell`."""
    x = x.pipe(shared)
    return x.join(frames.names(spells, x), on="spell", how="left")


def log(ref, lo, hi):
    """The buffs of the log's players in [lo, hi] s: `actor`, `spell`."""
    ref.events("Buffs", "Friendlies", lo, hi)
    members = frames.log_actors(ref).filter("member").select(actor="actor")
    inside = col("ts").is_between(ref.zero_ms + int(round(lo * 1000)), ref.zero_ms + int(round(hi * 1000)))
    return (frames.log_events(ref, "Buffs", "Friendlies").filter(inside, col("type").is_in(list(LOG_KINDS)))
            .join(members, left_on="target", right_on="actor", how="semi")
            .select(actor="target", spell="ability", t=seconds(col("ts") - ref.zero_ms), kind=col("type").replace_strict(LOG_KINDS), order="id").pipe(shared))


def ours(wins, number=None):
    """`member_aura` up to the end of each (party, window), the aura of every caster by itself merged: up while any stands. `party` is the party's
    number among `wins`, or `number`'s of it, `spell` the aura."""
    for P, _ in wins:
        P.db.q("SELECT t, guid, spell, what, caster FROM member_aura limit 0")
    parties = [P for P, _ in wins]
    spans = {i: (0, w.hi) for i, (_, w) in enumerate(wins)}
    make = lambda P, columns, mine: f"select {', '.join(columns)} from member_aura where {mine}"  # noqa: E731
    found = frames.of_parties(parties, spans, {c: kind for c, kind in OUR_SHAPE.items() if c != "party"}, make)
    ends = pl.LazyFrame({"party": range(len(wins)), "hi": [float(w.hi) for _, w in wins]}, schema=dict(party=pl.Int64, hi=pl.Float64))
    aura, one = ["party", "guid", "spell"], ["party", "guid", "spell", "caster"]
    up = when(col("what") == 0).then(1).when(col("what") == 2).then(0).forward_fill().over(one).fill_null(0)
    x = (found.join(ends, on="party").filter(col("t") <= col("hi")).sort("party", "id")
         .with_columns(up=up.cast(pl.Int64)).with_columns(was=col("up").shift(1).over(one).fill_null(0))
         .with_columns(held=(col("up") - col("was")).cum_sum().over(aura)).with_columns(before=col("held") - col("up") + col("was"))
         .filter((col("what") != 2) | (col("held") == 0))
         .with_columns(kind=when(col("what") == 2).then(lit("off")).when(col("what") == 0, col("before") == 0).then(lit("on")).otherwise(lit("change"))))
    # the end of an aura whose caster was not seen holding it says nothing after another end
    again = (col("what") == 2) & (col("was") == 0) & (col("kind").shift(1).over(aura) == "off").fill_null(False)
    out = x.filter(~again).select(*aura, t=seconds(col("t")), kind="kind", order="id")
    if number is not None:
        out = out.with_columns(party=col("party").replace_strict(dict(enumerate(number[P] for P in parties)), return_dtype=pl.Int64))
    return out.pipe(shared)


def firsts(marks, by):
    """The order of the first change of each aura."""
    return marks.group_by(by).agg(first=col("order").min())


def stands(points, marks, by):
    """`points` with `up`: whether the aura of their `by` stands `at` that second. Before its first change it stands unless that change puts it on."""
    first = marks.group_by(by).agg(begins=col("kind").sort_by("order").first())
    changes = marks.sort("t", "order").select(*by, changed="t", to="kind")
    return (points.sort("at").join_asof(changes, left_on="at", right_on="changed", by=by, strategy="backward", check_sortedness=False).join(first, on=by, how="left")
            .with_columns(up=when(col("to").is_not_null()).then(col("to") != "off").otherwise((col("begins") != "on").fill_null(False))).drop("changed", "to", "begins"))


def spans(marks, by):
    """`n` applications and `up` seconds of each aura of `marks` within its `lo`..`hi`: an aura whose first change is not `on` was up from `lo` on,
    one that never ends is up to `hi`; a change before `lo` only says what stands at `lo`."""
    part = [*by, "run"]
    runs = (marks.sort(*by, "order").with_columns(run=(col("kind").shift(1).over(by) == "off").fill_null(False).cum_sum().over(by))
            .group_by(part).agg(kind=col("kind").sort_by("order").first(), at=col("t").sort_by("order").first(), last=col("kind").sort_by("order").last(),
                                end=col("t").sort_by("order").last(), lo=col("lo").first(), hi=col("hi").first()))
    since = when(col("run") == 0, col("kind") != "on").then("lo").when(col("kind") != "off").then("at")
    closed = col("last") == "off"
    return (runs.with_columns(since=since)
            .with_columns(add=when(col("since").is_null()).then(0.0).when(closed).then(pl.max_horizontal(lit(0.0), col("end") - pl.max_horizontal("since", "lo")))
                          .otherwise(col("hi") - pl.max_horizontal("since", "lo")), began=(col("kind") == "on") & (col("at") >= col("lo")))
            .group_by(by).agg(n=col("began").sum().cast(pl.Int64), up=col("add").sort_by("run").cum_sum().last()))
