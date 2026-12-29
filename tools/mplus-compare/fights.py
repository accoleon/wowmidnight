"""`leaves` and `follow`: what a party leaves alive when its tank walks to a far pull, and how far its members are from the walking tank, a log
beside our keys.

A group `g` is one party whose creatures and places are read: 0 the log's, then ours in their order. Its creatures are `f`, listed in the order
of `order`, fighting from `a` to `b`; times are seconds, places yards.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import itertools
import math
from collections import Counter

import frames
import polars as pl
from frames import distances, seconds, shared, zero
from polars import col, lit, when

MC = None

# leaves: a pull is the creatures whose fights begin within PULL_GAP_S of each other; the tank left for it when it was last within a tenth of the
# way of where it came from, in the LEAVE_BACK_S before. A creature in the fight for FOUGHT_S or more is fought, a younger one is of the gather
# still being drawn. A creature stays behind when, from the leave to LEAVE_BACK_S past the pull's begin, it lives through BEHIND_S in a row over
# LEAVE_YD from every member and moves less than BEHIND_YD in them: one that follows, catches up or is still fought from afar does not.
LEAVE_YD, LEAVE_BACK_S, PULL_GAP_S, FOUGHT_S, LEAVE_MIN_HP, BEHIND_S, BEHIND_YD = 40.0, 25.0, 6.0, 25.0, 3e6, 8, 10.0
# follow: the seconds the tank walks at FOLLOW_YD_S or more, FOLLOW_FOES or more creatures in the fight, in stretches of FOLLOW_MIN_S or longer
FOLLOW_YD_S, FOLLOW_FOES, FOLLOW_MIN_S, FOLLOW_TOL_S, FOLLOW_FAR_YD = 3.0, 3, 5, 1.2, 40.0

TRACK = dict(g=pl.Int64, m=pl.Int64, t=pl.Float64, x=pl.Float64, y=pl.Float64, n=pl.Int64)
FIGHTER = dict(g=pl.Int64, f=pl.Int64, order=pl.Int64, name=pl.String, a=pl.Float64, b=pl.Float64)


def empty(shape):
    return pl.LazyFrame(schema=shape)


# ---------------------------------------------------------------- the log

def positions(ref):
    """(key "actor.instance", t, x, y, n) of every sample of the log, `n` in the order of each actor's time."""
    pos = ref.positions()
    lengths = [len(samples) for samples in pos.values()]
    # the samples turned into columns by the iterators, without a step of Python's own a sample
    columns = list(zip(*itertools.chain.from_iterable(pos.values()))) or [(), (), ()]
    keys = list(itertools.chain.from_iterable(map(itertools.repeat, pos, lengths)))
    return pl.LazyFrame([pl.Series("key", keys, pl.String), *(pl.Series(name, values, pl.Float64, strict=False) for name, values in zip("txy", columns)),
                         pl.Series("n", range(len(keys)), pl.Int64)])


def places_of(places, ids):
    """The track of each actor of `ids` [(m, actor id)] as group 0."""
    who = pl.LazyFrame({"key": [f"{k}.0" for _, k in ids], "m": [m for m, _ in ids]}, schema=dict(key=pl.String, m=pl.Int64))
    return (who.join(places, on="key").with_columns(g=lit(0, pl.Int64)).select([col(c) for c in TRACK]))


def log_fighters(ctx, side, rw):
    """(the creatures the log's party killed, its hits on them (f, s, amount)): what is left of one is the damage still to come."""
    r = ctx.ref
    blows = side.log_blows(rw).with_columns(first=col("id").min().over("actor"))
    begin = empty(dict(creature=pl.Int64, took=pl.Float64))
    try:
        r.events("DamageTaken", "Friendlies", rw.lo, rw.hi)
        begin = (frames.log_events(r, "DamageTaken", "Friendlies").filter(side.in_window(rw), col("target").is_in(list(r.players())), col("source").is_not_null())
                 .group_by(creature=col("source") * 1000 + zero("source_instance")).agg(took=seconds(col("ts").min() - r.zero_ms)))
    except MC.Fail:
        pass
    found = (blows.group_by("creature").agg(total=col("amount").sum(), a=col("s").min(), b=col("s").max(), name=col("name").first(),
                                            seen=pl.struct("first", "id").min())
             .filter(col("total") >= LEAVE_MIN_HP).join(begin, on="creature", how="left")
             .sort("seen").with_columns(f=pl.int_range(pl.len()), a=pl.min_horizontal("a", "took"), g=lit(0, pl.Int64), name=col("name").fill_null("?"),
                                        key=pl.format("{}.{}", col("creature") // 1000, col("creature") % 1000)).with_columns(order="f").pipe(shared))
    hits = found.select("f", "creature", "total").join(blows.select("creature", "s", "amount"), on="creature")
    return found, hits.select("f", "s", "amount", "total")


# ---------------------------------------------------------------- ours

def read(parties, make, shape):
    """The rows of `make(party's number, party)`, a query with the columns `shape`, of each party of ours, `g` its group."""
    at = {id(P): i for i, P in enumerate(parties)}
    found = frames.of_parties(parties, None, shape, lambda P, columns, _: f"select {', '.join(columns)} from ({make(at[id(P)], P)})")
    return found.with_columns(g=col("party") + 1).drop("party")


def our_tracks(wp):
    """The places of our members in their windows: their samples, or for a member without any the places its events were written at."""
    def make(i, P):
        w = wp[i][1]
        mine = f"guid in ({', '.join(str(int(g)) for g in P.members)}) and run_id = {int(P.run)} and t between {w.lo!r} and {w.hi!r}"
        events = f"select guid, t, x * 1.0 as x, y * 1.0 as y, id as n from event where {mine} and x is not null"
        if not P.db.sampled:
            return events
        return (f"select guid, t, x / 100.0 as x, y / 100.0 as y, rowid as n from member_sample where {mine} union all "
                f"{events} and guid not in (select guid from member_sample where {mine})")
    rows = read([P for P, _ in wp], make, dict(guid=pl.Int64, t=pl.Int64, x=pl.Float64, y=pl.Float64, n=pl.Int64))
    return rows.select("g", m="guid", t=seconds(col("t")), x="x", y="y", n="n").pipe(shared)


def our_fighters(wp):
    """(the creatures of our parties, from their combat spans, their health samples (g, f, t, x, y, hp, max_hp, n)); seconds of the server clock."""
    def spans(i, P):
        w = wp[i][1]
        return f"run_id = {int(P.run)} and instance_id = {int(P.instance)} and begin_ms between {w.lo!r} and {w.hi!r}", w.hi

    def combat(i, P):
        where, _ = spans(i, P)
        return f"select c.id, c.unit, u.name, c.begin_ms, c.end_ms from creature_combat c join unit u on u.id = c.unit where {where}"

    def samples(i, P):
        where, hi = spans(i, P)
        lo = wp[i][1].lo
        return (f"select unit, t, x / 100.0 as x, y / 100.0 as y, hp, max_hp, rowid as n from creature_sample where instance_id = {int(P.instance)} and run_id = {int(P.run)} "
                f"and t >= {lo!r} and t <= (select max(coalesce(nullif(end_ms, 0), {hi!r})) from creature_combat where {where}) "
                f"and unit in (select unit from creature_combat where {where})")
    parties = [P for P, _ in wp]
    ends = pl.LazyFrame({"g": range(1, len(wp) + 1), "hi": [float(w.hi) for _, w in wp]}, schema=dict(g=pl.Int64, hi=pl.Float64))
    units = (read(parties, combat, dict(id=pl.Int64, unit=pl.Int64, name=pl.String, begin_ms=pl.Int64, end_ms=pl.Int64)).join(ends, on="g")
             .sort("g", "begin_ms", "id").with_columns(f=pl.int_range(pl.len()), last=when(zero("end_ms") != 0).then(col("end_ms").cast(pl.Float64)).otherwise("hi")).pipe(shared))
    hp = read(parties, samples, dict(unit=pl.Int64, t=pl.Int64, x=pl.Float64, y=pl.Float64, hp=pl.Int64, max_hp=pl.Int64, n=pl.Int64))
    hp = (units.select("g", "unit", "f", "begin_ms", "last").join(hp, on=["g", "unit"]).filter(col("t") >= col("begin_ms"), col("t") <= col("last"))
          .select("g", "f", t=seconds(col("t")), x="x", y="y", hp="hp", max_hp="max_hp", n="n")).pipe(shared)
    big = hp.group_by("f").agg(top=col("max_hp").sort_by("t", "n").first()).filter(col("top") >= LEAVE_MIN_HP)
    found = (units.join(big, on="f", how="semi").select("g", "f", "name", a=seconds(col("begin_ms")), b=seconds(col("last")), order="f")
             .sort("g", "order").pipe(shared))
    return found, hp.join(found.select("f"), on="f", how="semi").pipe(shared)


# ---------------------------------------------------------------- leaves

def departures(fighters, tank):
    """(g, p, leave, yd, begin) of the pulls among the fight begins of `fighters` that the `tank` of the group (g, t, x, y) walked more than
    LEAVE_YD to."""
    pulls = (fighters.select("g", begin="a").sort("g", "begin")
             .filter(((col("begin") - col("begin").shift(1).over("g")) > PULL_GAP_S).fill_null(True)).with_columns(p=pl.int_range(pl.len()).over("g")))
    way = (pulls.join(tank.select("g", "t", "x", "y", "n"), on="g")
           .filter(col("t") >= col("begin") - LEAVE_BACK_S, col("t") <= col("begin") + 1.5).sort("g", "p", "t", "n")
           .with_columns(ex=col("x").last().over("g", "p"), ey=col("y").last().over("g", "p"), rows=pl.len().over("g", "p")).filter(col("rows") >= 3))
    far = distances(way, col("x") - col("ex"), col("y") - col("ey"), "far").with_columns(most=col("far").max().over("g", "p")).filter(col("most") > LEAVE_YD)
    return (far.filter(col("far") >= 0.9 * col("most")).group_by("g", "p").agg(leave=col("t").max(), yd=col("most").first(), begin=col("begin").first())
            .sort("g", "p").pipe(shared))


def place_at(asked, tracks, by, names):
    """`asked` with `names` (x, y), where the actor `by` of `tracks` is at its `at`, on the line between the samples around it: a log has a
    sample of a creature only when something strikes it or it strikes. Null ahead of the first sample and past the last."""
    marked = (tracks.sort(*by, "t", "n")
              .with_columns(j=pl.int_range(pl.len()).over(by), pt=col("t").shift(1).over(by), px=col("x").shift(1).over(by), py=col("y").shift(1).over(by))
              .sort("t", "n"))
    got = asked.sort("at").join_asof(marked, left_on="at", right_on="t", by=by, strategy="forward", check_sortedness=False)
    pt, px, py = (pl.coalesce(a, b) for a, b in (("pt", "t"), ("px", "x"), ("py", "y")))
    share = when(col("t") > pt).then((col("at") - pt) / (col("t") - pt)).otherwise(1.0)
    there = col("t").is_not_null() & ~((col("j") == 0) & (col("t") > col("at")))
    x, y = names
    return got.with_columns((when(there).then(px + share * (col("x") - px))).alias(x), (when(there).then(py + share * (col("y") - py))).alias(y)).drop(
        "t", "x", "y", "n", "j", "pt", "px", "py")


def stays_behind(asked, creatures, members):
    """The (g, p, f) of `asked` (with `leave`, `until` and the creature's end `b`) whose creature stays behind the party."""
    grid = (asked.with_columns(n=(pl.min_horizontal("until", "b") - col("leave")).cast(pl.Int64) + 1).filter(col("n") > 0)
            .with_columns(i=pl.int_ranges(0, "n")).explode("i").select("g", "p", "f", "i", at=col("leave") + col("i")))
    at = place_at(grid, creatures.select("g", "f", "t", "x", "y", "n"), ["g", "f"], ("cx", "cy")).filter(col("cx").is_not_null()).pipe(shared)
    who = members.select("g", "m").unique()
    near = place_at(at.join(who, on="g"), members.select("g", "m", "t", "x", "y", "n"), ["g", "m"], ("mx", "my")).filter(col("mx").is_not_null())
    away = (distances(near, col("cx") - col("mx"), col("cy") - col("my"), "d").group_by("g", "p", "f", "i").agg(near=col("d").min(), cx=col("cx").first(),
                                                                                                                cy=col("cy").first())
            .filter(col("near") > LEAVE_YD))
    cand = ["g", "p", "f"]
    # the seconds in a row in which nobody is near
    rows = away.sort(*cand, "i").with_columns(run=col("i") - pl.int_range(pl.len()).over(cand))
    rows = rows.with_columns(ox=col("cx").shift(BEHIND_S).over(*cand, "run"), oy=col("cy").shift(BEHIND_S).over(*cand, "run")).filter(col("ox").is_not_null())
    return distances(rows, col("ox") - col("cx"), col("oy") - col("cy"), "moved").filter(col("moved") < BEHIND_YD).select(cand).unique()


def left_alive(pulls, fighters, health):
    """(g, p, f, leave, until, order, name, a, b, share) of the creatures fighting when the tank leaves for a pull; `health(asked)` gives each its
    `share` of health at `leave`."""
    asked = (pulls.select("g", "p", "leave", until=col("begin") + LEAVE_BACK_S).join(fighters, on="g")
             .filter(col("a") < col("leave") - 2, col("b") > col("leave") + 0.5))
    return health(asked).filter(col("share") > 0)


def log_health(hits):
    def health(asked):
        left = (asked.select("p", "f", "leave").join(hits, on="f").filter(col("s") > col("leave")).group_by("p", "f")
                .agg(left=col("amount").sum(), total=col("total").first()))
        return asked.join(left, on=["p", "f"], how="left").with_columns(share=zero("left") / col("total")).drop("left", "total")
    return health


def our_health(samples):
    def health(asked):
        hp = samples.select("g", "f", "t", "hp", "max_hp", "n").sort("t", "n").drop("n")
        return (asked.with_columns(at=col("leave") + 0.3).sort("at")
                .join_asof(hp, left_on="at", right_on="t", by=["g", "f"], strategy="backward", check_sortedness=False)
                .with_columns(share=when(col("t").is_null()).then(1.0).otherwise(col("hp") / col("max_hp"))).drop("at", "t", "hp", "max_hp"))
    return health


def left_behind(fighters, health, creatures, tank, members):
    """(the pulls far away, the creatures alive at each with their share of health, seconds in the fight and whether they stay behind)."""
    pulls = departures(fighters, tank)
    alive = left_alive(pulls, fighters, health).pipe(shared)
    stays = stays_behind(alive, creatures, members).with_columns(stays=lit(True))
    alive = (alive.join(stays, on=["g", "p", "f"], how="left")
             .select("g", "p", "order", "name", "share", age=col("leave") - col("a"), stays=col("stays").fill_null(False)))
    return pulls.select("g", "p", "leave", "yd"), alive


def fighting(wp):
    """The parties of ours whose archive holds the creatures' combat spans."""
    return [(P, w) for P, w in wp if P.db.q("select 1 from sqlite_master where name='creature_combat'")]


def leaves_rows(ctx, rw, wp):
    """The plan: `pulls` far away of both sides and the creatures `alive` at each."""
    ref_tanks = ctx.ref.by_role("tank")
    side, parts = ctx.sides(), []
    if ref_tanks:
        fighters, hits = log_fighters(ctx, side, rw)
        places = positions(ctx.ref)
        creatures = fighters.select("key", "g", "f").join(places, on="key", maintain_order="left_right")
        players = list(ctx.ref.players())
        tank = places_of(places, [(0, ref_tanks[0])])
        parts.append(left_behind(fighters.select(list(FIGHTER)), log_health(hits), creatures, tank, places_of(places, list(enumerate(players)))))
    ours = fighting(wp)
    if ours:
        fighters, samples = our_fighters(ours)
        tracks = our_tracks(ours)
        tanks = pl.LazyFrame({"g": range(1, len(ours) + 1), "m": [P.tank() for P, _ in ours]}, schema=dict(g=pl.Int64, m=pl.Int64))
        tank = tracks.join(tanks, on=["g", "m"], how="semi", maintain_order="left")
        parts.append(left_behind(fighters.select(list(FIGHTER)), our_health(samples), samples, tank, tracks))
    none = (empty(dict(g=pl.Int64, p=pl.Int64, leave=pl.Float64, yd=pl.Float64)),
            empty(dict(g=pl.Int64, p=pl.Int64, order=pl.Int64, name=pl.String, share=pl.Float64, age=pl.Float64, stays=pl.Boolean)))
    pulls, alive = (pl.concat(list(x)) for x in zip(*(parts or [none])))
    return {"pulls": pulls.sort("g", "p"), "alive": alive.sort("g", "p", "order")}


def leaves(ctx):
    sec = MC.Section("leaves", "What is alive in the fight when the tank leaves it for a pull far away")
    rw, wp = ctx.win.ref(ctx.ref, ctx.parties), MC.window_parties(ctx)
    sec.sources += [f"reference {ctx.ref.label}: DamageDone and DamageTaken/Friendlies, the tank's places, {rw.label}", f"ours {ctx.ours_label()}: "
                    f"creature_combat, creature_sample, the members' samples; {len(wp)} parties, {ctx.win.describe()}",
                    f"a pull whose begin is over {LEAVE_YD:g} yd from where the tank stood in the {LEAVE_BACK_S:g} s before; fought = in the fight for "
                    f"{FOUGHT_S:g} s or more; creatures of {LEAVE_MIN_HP / 1e6:g}M health or more; health left = the sum of their health shares",
                    f"stays behind = from the leave to {LEAVE_BACK_S:g} s past the pull's begin it lives {BEHIND_S} s in a row over {LEAVE_YD:g} yd from every member and moves "
                    f"under {BEHIND_YD:g} yd in them, a place between two samples read on the line between them; the health, the kinds and the list below hold only those"]
    got = yield leaves_rows(ctx, rw, wp)
    alive_at = {}
    for g, p, _, name, share, age, stays in got["alive"].iter_rows():
        alive_at.setdefault((g, p), []).append((name, share, age, stays))
    ours = fighting(wp)
    sides = {"reference": [], "ours": []}
    for g, p, t, yd in got["pulls"].iter_rows():
        side, who, start = ("ours", ours[g - 1][0].label, ours[g - 1][0].start / 1000) if g else ("reference", "reference", 0)
        sides[side].append((who, start, t, yd, alive_at.get((g, p), [])))
    med, quantile = MC.med, MC.quantile
    rows, names, over = {}, {}, []
    for side, pulls in sides.items():
        left = [(who, start, t, yd, [c for c in alive if c[2] >= FOUGHT_S and c[3]], len(alive)) for who, start, t, yd, alive in pulls if alive]
        some = [f for *_, f, _ in left if f]
        health = [sum(c[1] for c in f) for f in some]
        rows[side] = [len(pulls), len(left), sum(any(c[2] >= FOUGHT_S for c in alive) for *_, alive in pulls), len(some), med([len(f) for f in some]) if some else None,
                      med([max(c[1] for c in f) for f in some]) if some else None,
                      med(health) if health else None, quantile(health, 0.9)]
        for who, start, t, yd, f, n in left:
            for name, h, *_ in f:
                names.setdefault(name, {"reference": [], "ours": []})[side].append(h)
            if side == "ours" and f:
                over.append([who, round(t - start), yd, n, len(f), sum(c[1] for c in f),
                             ", ".join(f"{k} {c}" for k, c in Counter(x[0] for x in f).most_common(4))])
    what = ["pulls far away", "with a living fight behind", "with fought creatures in it", "with fought creatures that stay behind", "of those: creatures (median)", "healthiest of them (median)",
            "fought health left, whole creatures (median)", "the same (nine in ten below)"]
    sec.table("the tank leaves for a pull far away", ["", "reference", "ours"], [[k, a, b] for k, a, b in zip(what, rows["reference"], rows["ours"])])
    if rows["reference"][7] is not None and rows["ours"][7] is not None:
        sec.gap("fought health left behind", rows["reference"][7], rows["ours"][7], "leaves", "leaves", higher_is_better=False)
    count = {side: max(1, rows[side][1]) for side in sides}
    kinds = [[n] + [x for side in sides for x in (len(d[side]) / count[side], med(d[side]) if d[side] else None)]
             for n, d in names.items() if len(d["reference"]) + len(d["ours"]) >= 3]
    sec.table("fought creatures left behind, by kind", ["creature", "ref a pull", "ref health", "ours a pull", "ours health"], sorted(kinds, key=lambda r: -r[3]))
    sec.table("our pulls with the most fought health left behind", ["party", "at s", "yd", "alive", "stay behind", "health left", "those that stay behind"],
              sorted(over, key=lambda r: -r[5])[:15])
    return sec


# ---------------------------------------------------------------- follow

def nearest(asked, track, by, names):
    """`asked` with `names` (t, x, y) of the sample of `track` nearest to its `at`, null when none is within FOLLOW_TOL_S; the earlier of two as
    near."""
    before, after = (track.sort("t", "n").select(*by, col("t").alias(f"{n}t"), col("x").alias(f"{n}x"), col("y").alias(f"{n}y")) for n in ("e", "l"))
    got = (asked.sort("at").join_asof(before, left_on="at", right_on="et", by=by, strategy="backward", allow_exact_matches=False, check_sortedness=False)
           .join_asof(after, left_on="at", right_on="lt", by=by, strategy="forward", check_sortedness=False))
    early = ((col("et") - col("at")).abs() <= FOLLOW_TOL_S).fill_null(False)
    late = ((col("lt") - col("at")).abs() <= FOLLOW_TOL_S).fill_null(False)
    take = late & (~early | ((col("lt") - col("at")).abs() < (col("et") - col("at")).abs()).fill_null(False))
    return got.with_columns(when(take).then(col(f"l{c}")).when(early).then(col(f"e{c}")).alias(name) for c, name in zip("txy", names)).drop(
        "et", "ex", "ey", "lt", "lx", "ly")


def walked(windows, tank, fights, members, tracks):
    """(the walks (g, walk, begin, end), the yards from the walking tank (g, walk, second, spec, place, d) a member and second). `windows` [(g, lo, hi)] in seconds, `tank` (g, t, x, y),
    `fights` (g, a, b), `members` (g, m, spec, place) beside the tank, `tracks` (g, m, t, x, y)."""
    seconds_ = pl.LazyFrame([(g, t) for g, lo, hi in windows for t in range(math.ceil(lo), int(hi) + 1)], schema=dict(g=pl.Int64, second=pl.Int64), orient="row")
    at = seconds_.with_columns(at=(col("second") - 1).cast(pl.Float64))
    at = nearest(at, tank, ["g"], ("at_t", "ax", "ay")).with_columns(at=(col("second") + 1).cast(pl.Float64))
    at = nearest(at, tank, ["g"], ("bt", "bx", "by")).filter(col("at_t").is_not_null(), col("bt").is_not_null(), col("bt") - col("at_t") >= 0.8)
    speed = distances(at, col("ax") - col("bx"), col("ay") - col("by"), "way").with_columns(v=col("way") / (col("bt") - col("at_t")))
    moving = speed.filter(col("v") > FOLLOW_YD_S, col("v") < MC.JUMP_YD_S).select("g", "second")
    busy = (moving.join(fights.select("g", "a", "b"), on="g").filter(col("a") < col("second"), col("second") < col("b"))
            .group_by("g", "second").agg(n=pl.len()).filter(col("n") >= FOLLOW_FOES))
    walks = (busy.sort("g", "second").with_columns(walk=((col("second") - col("second").shift(1).over("g")) > 2).fill_null(True).cum_sum().over("g"))
             .filter(col("second").max().over("g", "walk") - col("second").min().over("g", "walk") >= FOLLOW_MIN_S)
             .with_columns(at=col("second").cast(pl.Float64)).select("g", "walk", "second", "at")).pipe(shared)
    bounds = walks.group_by("g", "walk").agg(begin=col("second").min(), end=col("second").max())
    walks = nearest(walks, tank, ["g"], ("at_t", "ax", "ay")).filter(col("at_t").is_not_null())
    each = nearest(walks.join(members, on="g"), tracks, ["g", "m"], ("mt", "mx", "my")).filter(col("mt").is_not_null())
    return bounds, distances(each, col("ax") - col("mx"), col("ay") - col("my"), "d").select("g", "walk", "second", "spec", "place", "d")


def followers(wp):
    return [(P, w) for P, w in fighting(wp) if P.db.sampled]


def follow_rows(ctx, rw, wp):
    """The plan: the `yards` of each side and specialization, those of each of our `walks`, and the walks' `bounds`."""
    tanks, parts = ctx.ref.by_role("tank"), []
    member = dict(g=pl.Int64, m=pl.Int64, spec=pl.String, place=pl.Int64)
    if tanks:
        pos, players = positions(ctx.ref), ctx.ref.players()
        fighters, _ = log_fighters(ctx, ctx.sides(), rw)
        who = pl.LazyFrame([(0, k, x["spec"], i) for i, (k, x) in enumerate(players.items()) if k != tanks[0]], schema=member, orient="row")
        parts.append(walked([(0, rw.lo, rw.hi)], places_of(pos, [(0, tanks[0])]), fighters, who, places_of(pos, [(k, k) for k in players])))
    ours = followers(wp)
    if ours:
        fighters, _ = our_fighters(ours)
        tracks = our_tracks(ours)
        tank_of = pl.LazyFrame({"g": range(1, len(ours) + 1), "m": [P.tank() for P, _ in ours]}, schema=dict(g=pl.Int64, m=pl.Int64))
        tank = tracks.join(tank_of, on=["g", "m"], how="semi", maintain_order="left")
        who = pl.LazyFrame([(g, k, m["spec"], i) for g, (P, _) in enumerate(ours, 1) for i, (k, m) in enumerate(P.members.items()) if k != P.tank()],
                           schema=member, orient="row")
        parts.append(walked([(g, w.lo / 1000, w.hi / 1000) for g, (_, w) in enumerate(ours, 1)], tank, fighters, who, tracks))
    none = (empty(dict(g=pl.Int64, walk=pl.UInt32, begin=pl.Int64, end=pl.Int64)),
            empty(dict(g=pl.Int64, walk=pl.UInt32, second=pl.Int64, spec=pl.String, place=pl.Int64, d=pl.Float64)))
    bounds, each = (pl.concat(list(x)) for x in zip(*(parts or [none])))
    each = each.pipe(shared)
    # the specializations of a walk in the order they first have a member placed
    walks = (each.filter(col("g") > 0).group_by("g", "walk", "spec").agg("d", first=pl.struct("second", "place").min()).sort("g", "walk", "first")
             .drop("first"))
    return {"yards": each.group_by(ours=col("g") > 0, spec=col("spec")).agg("d"), "walks": walks, "bounds": bounds.sort("g", "walk")}


def follow(ctx):
    sec = MC.Section("follow", "How far each member is from the tank while it walks with a living fight")
    rw, wp = ctx.win.ref(ctx.ref, ctx.parties), MC.window_parties(ctx)
    sec.sources += [f"reference {ctx.ref.label}: places, DamageDone and DamageTaken/Friendlies, {rw.label}", f"ours {ctx.ours_label()}: member_sample, "
                    f"creature_combat; {len(wp)} parties, {ctx.win.describe()}",
                    f"the seconds the tank walks at {FOLLOW_YD_S:g} yd/s or more with {FOLLOW_FOES} or more creatures in the fight, in stretches of "
                    f"{FOLLOW_MIN_S} s or longer; far = over {FOLLOW_FAR_YD:g} yd; a member away for a task of its own (an offering, an incense) counts too"]
    got = yield follow_rows(ctx, rw, wp)
    med, quantile = MC.med, MC.quantile
    yards = {"reference": {}, "ours": {}}
    for mine, spec, d in got["yards"].iter_rows():
        yards["ours" if mine else "reference"][spec] = d
    ours = followers(wp)
    bounds = {(g, walk): (begin, end) for g, walk, begin, end in got["bounds"].iter_rows()}
    walks = {}
    for g, walk, spec, d in got["walks"].iter_rows():
        walks.setdefault((g, walk), {})[spec] = med(d)
    stretches = []
    for (g, walk), each in walks.items():
        P = ours[g - 1][0]
        begin, end = bounds[g, walk]
        stretches.append([P.label, round(begin - P.start / 1000), end - begin, med(list(each.values())),
                          ", ".join(f"{s.split('-')[-1]} {d:.0f}" for s, d in sorted(each.items(), key=lambda x: -x[1]))])
    rows = []
    for spec in [*sorted({*yards["reference"], *yards["ours"]}), None]:
        row = [spec or "party"]
        for side in ("reference", "ours"):
            d = yards[side].get(spec, []) if spec else [y for v in yards[side].values() for y in v]
            row += [len(d), med(d), quantile(d, 0.9), sum(y > FOLLOW_FAR_YD for y in d) / len(d)] if d else [0, None, None, None]
        rows.append([f"{x:.2f}" if i in (4, 8) and x is not None else x for i, x in enumerate(row)])
    sec.table("yards to the tank", ["member", "ref s", "ref median", "ref nine in ten", "ref far", "ours s", "ours median", "ours nine in ten", "ours far"], rows)
    if rows[-1][2] and rows[-1][6]:
        sec.gap("party's yards to the walking tank", rows[-1][2], rows[-1][6], "follow", "follow", higher_is_better=False)
    sec.table("our walks with the party farthest off", ["party", "at s", "seconds", "median yd", "members"], sorted(stretches, key=lambda r: -r[2] * r[3])[:15])
    return sec
