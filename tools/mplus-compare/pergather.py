"""`tank-gather`'s tables of every gather, on the clock of its first blow, the logs beside ours.

A gather is gathers.py's. Per creature: the tank's first strike and the damage it has done there when the first other member strikes it.
Per gather: the seconds from the first blow to the stand, the tank's lowest
health until STAND_AFTER_S past the stand, its casts by second from the stand and the defensives that stand LANDING_S after the stand
begins (a log: the `buffs` of its last damage event by then; ours: `member_aura`). The unit of every p is the log (theirs) and the key of one party
(ours), never a creature or a gather: a unit's creatures give their median, its gathers the share of them with a defensive up, and the rank-sum test
compares those; a share at one gather is one yes or no a unit, Fisher's exact test. With one log p can hardly fall under 0.1 (`--more-refs` adds logs).

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import math
from collections import Counter, defaultdict

import frames
import gathers
import phases
import polars as pl
from frames import seconds
from polars import col, lit, when

MC = None
LANDING_S = 1.0         # the defensives are read this long after the stand begins: the pack has arrived at the tank
STAND_AFTER_S = 5       # the seconds past the stand that the casts and the lowest health still cover
BUFF_AGE_S = 4          # a log's defensives are read from a damage event at most this long before the stand
CAST_SHARE = 0.25       # a spell is listed in a second when this share of our parties cast it then
CAST_SOURCES = ("rotation", "cooldown", "walk", "kick", "item", "chain")
ANY = "any of them"


# ---------------------------------------------------------------- the gathers asked

# `asked` is one gather of one unit, a log or a party: `g` is its number in every frame, `creatures` its [(key, entry)], `zero` the second its hits are
# counted from and `stand`, None without one

def log_asked(r, k, gather):
    """A log's gather as asked, its windows in seconds of the log's clock."""
    zero, stand = gather["first"], gather["stand"]
    return dict(k=k, unit=r.label, ref=r, tank=r.by_role("tank")[0], zero=zero, stand=stand, end=(stand if stand is not None else gather["last"]) + STAND_AFTER_S,
                length=None if stand is None else stand - zero, creatures=[(c[1], c[2]) for c in gather["creatures"]])


def our_asked(P, k, got):
    """A party's gather as asked, its windows in milliseconds of the archive."""
    begin, stand = got["begin"], got["stand"]
    end = (stand if stand is not None else max(got["first"].values())) + STAND_AFTER_S * 1000
    return dict(k=k, unit=P, ref=None, tank=P.tank(), begin=begin, lo=min(got["first"].values()) - 1000, stand=stand, end=end,
                length=None if stand is None else (stand - begin) / 1000, creatures=[(c[1], c[2]) for c in got["creatures"]])


# ---------------------------------------------------------------- the plan

HIT = dict(g=pl.Int64, t=pl.Float64, tank=pl.Boolean, key=pl.String, amount=pl.Int64)
LOW = dict(g=pl.Int64, health=pl.Float64)
CAST = dict(g=pl.Int64, n=pl.Int64, s=pl.Float64, spell=pl.Int64)
# a row for each gather whose buffs or auras are known; `spell` null: none is held
UP = dict(g=pl.Int64, spell=pl.Int64)


def shaped(x, shape):
    return x.select([col(c).cast(kind) for c, kind in shape.items()])


def stacked(frames_, shape):
    return pl.concat([shaped(f, shape) for f in frames_]) if frames_ else pl.LazyFrame(schema=shape)


def log_frames(asked):
    """The hits, health, casts of the tank and the buffs as the pack lands of the logs' gathers, a list of frames each: one a log, its gathers rows of its windows."""
    hits, low, casts, up = [], [], [], []
    for r in dict.fromkeys(x["ref"] for _, x in asked):
        S, mine = MC.sides.of(r, ()), [(g, x) for g, x in asked if x["ref"] is r]
        tank = mine[0][1]["tank"]

        def rows(frame, at, windows, kind=pl.Int64):
            """The rows of `frame` in each window [(g, zero, stand, from, to)], `at` within it."""
            bounds = pl.LazyFrame(windows, schema=dict(g=pl.Int64, zero=pl.Float64, stand=pl.Float64, from_=kind, to=kind), orient="row")
            return frame.join_where(bounds, col(at) >= col("from_"), col(at) <= col("to"))

        def windows(lo, hi, held):
            """`held` with the time stamps of the seconds lo(x) to hi(x)."""
            return [(g, x["zero"], x["stand"], *S.bounds(MC.Win(lo(x), hi(x)))) for g, x in held]
        kinds = {g: S.log_kind(MC.Win(x["zero"] - 1, x["end"] + 25)) for g, x in mine}
        for kind in dict.fromkeys(kinds.values()):
            found = rows(S.blows_of(kind).filter(col("actor").is_in(list(r.players()))), "ts", windows(lambda x: x["zero"] - 1, lambda x: x["end"] + 25, [(g, x) for g, x in mine if kinds[g] == kind]))
            hits.append(found.select("g", t="s", tank=col("actor") == tank, key=pl.format("{}.{}", col("creature") // 1000, col("creature") % 1000), amount="amount"))
        seconds_ = [(g, x["zero"], x["stand"], float(x["zero"]), float(x["end"])) for g, x in mine]
        low.append(rows(frames.log_positions(r).filter(col("key") == f"{tank}.0", col("max_hp").fill_null(0) != 0), "t", seconds_, pl.Float64).select("g", health=100 * col("hp") / col("max_hp")))
        stood = [(g, x) for g, x in mine if x["stand"] is not None]
        if not stood:
            continue
        for _, x in stood:      # raises where no page covers the window
            r.events("Casts", "Friendlies", x["zero"] - 1, x["end"])
            r.events("DamageTaken", "Friendlies", x["stand"] + LANDING_S - BUFF_AGE_S, x["stand"] + LANDING_S)
        casts.append(rows(S.log_casts(None, check=False).filter(col("actor") == tank), "t", windows(lambda x: x["zero"] - 1, lambda x: x["end"], stood)).sort("g", "t", "id").select(
            "g", n=pl.int_range(pl.len()), s=col("s") - col("stand"), spell="spell"))
        landed = {g: S.log_kind(MC.Win(x["stand"] + LANDING_S - BUFF_AGE_S, x["stand"] + LANDING_S)) for g, x in stood}
        seen = []
        for n, kind in enumerate([*dict.fromkeys(landed.values()), ("DamageTaken", "Friendlies")]):
            now = windows(lambda x: x["stand"] + LANDING_S - BUFF_AGE_S, lambda x: x["stand"] + LANDING_S, [(g, x) for g, x in stood if landed[g] == kind or kind[1] == "Friendlies" and kind[0] == "DamageTaken"])
            held = frames.log_events(r, *kind).filter((col("source") == tank) | (col("target") == tank)).join(frames.log_fields(r, *kind, dict(buffs=("buffs", pl.String))), on="id")
            seen.append(rows(held.filter(col("buffs").is_not_null()), "ts", now).select("g", "ts", "id", "buffs", kind=lit(n), own=(col("source") == tank).fill_null(False)))
        # the buffs of the tank's last event as a source and as a target, the first of its moment
        up.append(pl.concat(seen).sort("ts", "kind", "id", descending=[True, False, False]).group_by("g", "own", maintain_order=True).agg(col("buffs").first())
                  .select("g", spell=col("buffs").str.split(".")).explode("spell").with_columns(col("spell").cast(pl.Int64, strict=False)))
    return hits, low, casts, up


def our_frames(ref, asked, parties):
    """The same of the parties' gathers, the buffs apart."""
    hits, low, casts = [], [], []
    if not asked:
        return hits, low, casts
    number = {P: i for i, P in enumerate(parties)}
    wins = pl.LazyFrame([(g, number[x["unit"]], x["tank"], x["lo"], x["begin"], x["stand"], x["end"]) for g, x in asked],
                        schema=dict(g=pl.Int64, party=pl.Int64, tank=pl.Int64, lo=pl.Int64, begin=pl.Int64, stand=pl.Int64, end=pl.Int64), orient="row")
    spans = {}
    for _, x in asked:
        a, b = spans.get(number[x["unit"]], (x["lo"], x["end"] + 25_000))
        spans[number[x["unit"]]] = min(a, x["lo"]), max(b, x["end"] + 25_000)
    hits.append(frames.hits(parties, spans).join(wins, on="party").filter(col("t").is_between("lo", col("end") + 25_000)).select(
        "g", t=seconds(col("t")) - seconds(col("begin")), tank=col("guid") == col("tank"), key=col("target").fill_null(""), amount="amount"))
    inside = col("t").is_between("begin", "end")
    health = 100 * col("hp") / col("max_hp")
    sampled = {i: spans[i] for i, P in enumerate(parties) if i in spans and P.db.sampled}
    if sampled:
        tanks = {id(x["unit"]): x["tank"] for _, x in asked}
        found = frames.of_parties(parties, sampled, {**frames.ROW, "hp": pl.Int64, "max_hp": pl.Int64}, lambda P, columns, mine: (
            f"select {', '.join(columns)} from member_sample where {mine} and guid={int(tanks[id(P)])} and max_hp>0"))
        low.append(found.join(wins, on="party").filter(inside).select("g", health=health))
    rest = {i: spans[i] for i, P in enumerate(parties) if i in spans and not P.db.sampled}
    if rest:
        low.append(frames.taken(parties, rest).join(wins, left_on=["party", "guid"], right_on=["party", "tank"])
                   .filter(inside, col("max_hp").fill_null(0) != 0, col("hp").is_not_null()).select("g", health=health))
    S = MC.sides.Sides(ref, tuple(parties))
    S.whole = True
    if stood := [(g, x) for g, x in asked if x["stand"] is not None]:
        around = [(x["unit"], MC.Win(x["begin"] - 1000, x["end"])) for _, x in stood]
        stands = pl.LazyFrame([(n, x["tank"], g, x["stand"]) for n, (g, x) in zip(S.ids(around), stood)], schema=dict(party=pl.Int64, guid=pl.Int64, g=pl.Int64, stand=pl.Int64), orient="row")
        cast = S.spaced(S.casts(around, CAST_SOURCES), ["party", "guid", "spell"], ["t", "rank", "nth", "id"], 350, 350)
        casts.append(cast.join(stands, on=["party", "guid"]).sort("g", "t", "rank", "nth", "id").select("g", n=pl.int_range(pl.len()), s=seconds(col("t") - col("stand")), spell="spell"))
    return hits, low, casts


def our_up(asked, parties):
    """The spells each party's tank holds as the pack lands, of its gathers with a stand; no row for a party whose archive does not tell its auras."""
    number = {P: i for i, P in enumerate(parties)}
    held = [(g, number[x["unit"]], x["tank"], x["stand"]) for g, x in asked if x["stand"] is not None and MC.aura_casters(x["unit"].db)]
    wins = pl.LazyFrame(held, schema=dict(g=pl.Int64, party=pl.Int64, guid=pl.Int64, stand=pl.Int64), orient="row")
    until = {i: int(P.last or 2 ** 62) for i, P in enumerate(parties)}
    at = seconds(col("stand")) + LANDING_S
    up = (frames.held(parties, until).join(wins, on=["party", "guid"]).filter(col("a").is_null() | (seconds(col("a")) <= at), col("b").is_null() | (at <= seconds(col("b"))))
          .select("g", "spell"))
    return [wins.select("g", spell=lit(None, pl.Int64)), up]


def plan(ref, theirs, ours, parties):
    """{creatures, low, casts, up}: the finished rows of the gathers asked, `theirs` of the logs and `ours` of the parties, as [(g, asked)]."""
    hits, low, casts, up = log_frames(theirs)
    for into, more in zip((hits, low, casts), our_frames(ref, ours, parties)):
        into += more
    up += our_up(ours, parties)
    creatures = pl.LazyFrame([(g, n, key) for g, x in [*theirs, *ours] for n, (key, _) in enumerate(x["creatures"])],
                             schema=dict(g=pl.Int64, n=pl.Int64, key=pl.String), orient="row")
    zeros = pl.LazyFrame([(g, x["zero"] if x["ref"] else 0.0) for g, x in [*theirs, *ours]], schema=dict(g=pl.Int64, zero=pl.Float64), orient="row")
    hit = stacked(hits, HIT)
    mine = hit.filter(col("tank")).select("g", "key", "t", "amount")
    other = hit.filter(~col("tank")).group_by("g", "key").agg(other=col("t").min())
    dealt = (mine.join(other, on=["g", "key"]).filter(col("t") <= col("other")).group_by("g", "key").agg(dealt=col("amount").sum()))
    # the tank's first strike and its damage there when another member first strikes it; null: the tank never struck it, or nobody else did
    struck = (creatures.join(mine.group_by("g", "key").agg(first=col("t").min()), on=["g", "key"], how="left").join(other, on=["g", "key"], how="left")
              .join(dealt, on=["g", "key"], how="left").join(zeros, on="g")
              .select("g", "n", strike=col("first") - col("zero"), dealt=when(col("other").is_not_null()).then(col("dealt").fill_null(0))))
    return dict(creatures=struck.sort("g", "n"), low=stacked(low, LOW).group_by("g").agg(col("health").min()), casts=stacked(casts, CAST).sort("g", "n"),
                up=stacked(up, UP).unique())


def measured(ref, theirs, ours, parties, name):
    """{g: {creatures, length, low, casts [(s from the stand, spell)], up (names; None unknown)}} of the gathers asked."""
    outputs = plan(ref, theirs, ours, parties)
    got = frames.results(outputs)
    out = {g: dict(creatures=[], length=x["length"], low=None, casts=[], up=None) for g, x in [*theirs, *ours]}
    entries = {g: [e for _, e in x["creatures"]] for g, x in [*theirs, *ours]}
    for g, n, strike, dealt in got["creatures"].iter_rows():
        out[g]["creatures"].append((entries[g][n], strike, dealt))
    for g, health in got["low"].iter_rows():
        out[g]["low"] = health
    for g, _, s, spell in got["casts"].iter_rows():
        out[g]["casts"].append((s, spell))
    for g, spell in got["up"].iter_rows():
        out[g]["up"] = (out[g]["up"] or set()) | ({name(spell)} if spell is not None else set())
    return out


def per_unit(side, entry, value):
    """[median of `value` of one unit's creatures of `entry` (None: all of them)], one a unit of `side` that holds such a creature."""
    held = ([value(row) for row in x["creatures"] if entry is None or row[0] == entry] for x in side)
    return [MC.med(v) for v in held if v]


def shares(units):
    """[the share of its gathers with the defensive up] of {unit: [up, known]}; a unit with no known gather has none."""
    return [up / known for up, known in units.values() if known]


def percent(values):
    v = MC.med(values)
    return None if v is None else f"{100 * v:.0f} %"


def middle(values):
    v = MC.med(values)
    return None if v is None else round(v, 1)


def tables(sec, ctx):
    """Adds the per-gather tables to `sec`."""
    book = ctx.win.exact()
    if book is None:
        sec.notes.append("no tables by gather: gathers are only approximate here (" + (ctx.win.book.why if ctx.win.book else "no layout") + ")")
        return
    tanks = ctx.ref.by_role("tank")
    spec = ctx.ref.players()[tanks[0]]["spec"]
    parties = [P for P in ctx.parties if P.tank() and P.members[P.tank()]["spec"] == spec] or [P for P in ctx.parties if P.tank()]
    name = ctx.spells.name
    major = sorted(MC.own_defensives(MC.SPEC_ID.get(spec)).values())
    labels = book.names()
    logs = []
    for r in [ctx.ref, *ctx.more_refs]:
        other = book if r is ctx.ref else gathers.Book(r, [])
        listed = other.log()
        if listed is None:
            sec.notes.append(f"log {r.label} is left out of the tables by gather: {other.why}")
            continue
        seen, by = Counter(), {}
        for g in listed:
            by[g["place"], seen[g["place"]]] = g
            seen[g["place"]] += 1
        logs.append((r, other, by))
    summary, creature_rows, cast_rows = [], [], []
    totals = {d: ({}, {}) for d in [*major, ANY]}     # (logs, keys): {unit: [gathers with it up, gathers known]}
    seen, theirs_asked, ours_asked, found = Counter(), [], [], []
    for k, g in enumerate(book.log(), 1):
        at = g["place"], seen[g["place"]]
        seen[g["place"]] += 1
        got = [(P, book.ours(P).get(k)) for P in parties]
        theirs_asked += [log_asked(r, k, by[at]) for r, _, by in logs if at in by and r.by_role("tank")]
        ours_asked += [our_asked(P, k, x) for P, x in got if x]
        found.append(got)
    theirs_asked = list(enumerate(theirs_asked))
    ours_asked = list(enumerate(ours_asked, len(theirs_asked)))
    values = measured(ctx.ref, theirs_asked, ours_asked, parties, name)
    seen = Counter()
    for k, g in enumerate(book.log(), 1):
        seen[g["place"]] += 1
        theirs = [dict(values[i], unit=x["unit"]) for i, x in theirs_asked if x["k"] == k]
        ours = [dict(values[i], unit=x["unit"]) for i, x in ours_asked if x["k"] == k]
        got = found[k - 1]
        paired = Counter(book.relation(k, x) for _, x in got)
        sec.notes.append(f"gather {k} at {g['place']}: " + ", ".join(f"{n} of {len(parties)} parties {how}" for how, n in paired.most_common()))
        for title, key, side in (("seconds from the first blow to the stand", "length", ours), ("tank's lowest health %", "low", ours)):
            a, b = [x[key] for x in theirs], [x[key] for x in side]
            summary.append([k, g["place"], title, middle(a), middle(b), sum(v is not None for v in b), gathers.rank_p(a, b)])
        for d in [*major, ANY]:
            count = []
            for side, units in zip((theirs, ours), totals[d]):
                known = [(x["unit"], bool(set(major) & x["up"]) if d == ANY else d in x["up"]) for x in side if x["up"] is not None]
                count += [sum(up for _, up in known), len(known)]
                for unit, up in known:
                    have = units.setdefault(unit, [0, 0])
                    have[0] += up
                    have[1] += 1
            summary.append([k, g["place"], f"{d} stands as the pack lands", f"{count[0]}/{count[1]}", f"{count[2]}/{count[3]}", count[3], gathers.fisher_p(*count)])
        entries = Counter(c[2] for c in g["creatures"])
        for entry, _ in [*entries.most_common(), (None, 0)]:
            struck = [per_unit(side, entry, lambda r: r[1]) for side in (theirs, ours)]
            dealt = [per_unit(side, entry, lambda r: None if r[2] is None else r[2] / 1000) for side in (theirs, ours)]
            creature_rows.append([k, "all" if entry is None else labels.get(entry, entry), len(struck[0]), len(struck[1]), middle(struck[0]), middle(struck[1]),
                                  gathers.rank_p(*struck), middle(dealt[0]), middle(dealt[1]), gathers.rank_p(*dealt)])
        logged, mine = defaultdict(list), defaultdict(Counter)
        for x in theirs[:1]:
            for t, s in x["casts"]:
                logged[math.floor(t)].append(name(s))
        arrived = [x for x in ours if x["length"] is not None]
        for x in arrived:
            for second, s in {(math.floor(t), name(s)) for t, s in x["casts"]}:
                mine[second][s] += 1
        first = -math.ceil(theirs[0]["length"]) if theirs and theirs[0]["length"] is not None else -10
        for second in range(first, STAND_AFTER_S):
            often = [f"{s} {100 * n / len(arrived):.0f}%" for s, n in sorted(mine[second].items(), key=lambda x: (-x[1], x[0]))
                     if n >= CAST_SHARE * len(arrived)]
            if logged[second] or often:
                cast_rows.append([k, f"{second:+d}", ", ".join(logged[second]) or "-", ", ".join(often) or "-"])
    sec.sources.append(phases.RULE)
    sec.sources.append("by gather: the clock of the gather's first blow; the logs' value is the median over them (a share: logs that have it), "
                       "ours over the keys that hold the gather; damage in thousands; p against the logs' values")
    sec.table("By gather: length, health and the defensives that stand as the pack lands",
              ["#", "place", "term", "logs", "ours", "keys", "p"], summary,
              "one value a log and a key of one party; p between those values (a share: Fisher's exact test of the logs and keys that have it)")
    landed = [[d, f"{sum(u for u, _ in a.values())}/{sum(n for _, n in a.values())}", f"{sum(u for u, _ in b.values())}/{sum(n for _, n in b.values())}",
               percent(shares(a)), percent(shares(b)), gathers.rank_p(shares(a), shares(b))] for d, (a, b) in totals.items()]
    sec.table(f"Defensives that stand {LANDING_S:g} s after a stand begins, all gathers",
              ["defensive", "logs", "ours", "median log", "median key", "p"], landed,
              "logs and ours: gathers with it up of the gathers known; the unit of the medians and of p is the log and the key of one party, "
              "each with the share of its own gathers")
    sec.table("By creature: the tank's first strike (s) and its damage there (k) when another member first strikes it",
              ["#", "creature", "logs", "keys", "strike log", "ours", "p", "damage log", "ours", "p"], creature_rows,
              "the unit is the log and the key of one party: the median of its creatures of the row, then the median of the units; p between the units' medians")
    sec.table(f"The tank's casts by second from the stand (the first log; ours: the share of the parties, from {CAST_SHARE:.0%})",
              ["#", "s", "log", "ours"], cast_rows)
    if landed and parties:
        sec.headline.update({f"{d} as the pack lands": f"{sum(u for u, _ in b.values())}/{sum(n for _, n in b.values())}" for d, (_, b) in totals.items()})
