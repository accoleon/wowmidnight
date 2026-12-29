"""`healing`: the heals a player gives and the absorbs that stop damage on it, by spell, a log beside our keys.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import functools
from collections import defaultdict

import auras
import frames
import polars as pl
import stretch
from frames import zero
from polars import col, lit, when

MC = None
ROWS = dict(kind=pl.Int64, phase=pl.Int64, side=pl.Int64, party=pl.Int64, t=pl.Int64, guid=pl.Int64, id=pl.Int64, spec=pl.String, spell=pl.Int64, amount=pl.Int64)
# the order a name's first spell is taken in: the log's events as they come, then each of our parties' heals ahead of its absorbs
ORDER = ["side", "party", "phase", "t", "guid", "id"]


def times(st, s):
    """`Stretch.times` of the column of log seconds `s`."""
    return lit(1) if st.ends is None else pl.sum_horizontal([(s <= end).cast(pl.Int64) for end in st.ends])


def log_rows(ref, rw, st):
    """Heals (kind 0) by their giver's specialization, absorbs (kind 1) by their holder's."""
    ref.events("Healing", "Friendlies", rw.lo, rw.hi)
    actors = frames.log_actors(ref)
    inside = col("ts").is_between(ref.zero_ms + int(round(rw.lo * 1000)), ref.zero_ms + int(round(rw.hi * 1000)))
    return (frames.log_events(ref, "Healing", "Friendlies").filter(inside, col("type").is_in(["heal", "absorbed"]))
            .join(actors.filter(col("owner").is_not_null()).select("owner", source="actor"), on="source")
            .join(actors.filter("member").select(owner="actor", giver="spec"), on="owner").join(actors.filter("member").select(target="actor", holder="spec"), on="target")
            .select(kind=when(col("type") == "heal").then(0).otherwise(1), phase=lit(0), side=lit(0), party=lit(0), t="id", guid=lit(0), id="id",
                    spec=when(col("type") == "heal").then("giver").otherwise("holder"), spell="ability",
                    amount=zero("amount") * times(st, frames.seconds(col("ts") - ref.zero_ms))))


def our_rows(wins):
    parties = [P for P, _ in wins]
    spans = {i: (w.lo, w.hi) for i, (_, w) in enumerate(wins)}
    members = pl.LazyFrame([(i, g, m["spec"]) for i, P in enumerate(parties) for g, m in P.members.items()],
                           schema=dict(party=pl.Int64, guid=pl.Int64, spec=pl.String), orient="row")
    names = pl.LazyFrame([(i, m["name"]) for i, P in enumerate(parties) for m in P.members.values()], schema=dict(party=pl.Int64, target=pl.String), orient="row").unique()
    window = pl.LazyFrame({"party": range(len(wins)), "lo": [float(w.lo) for _, w in wins], "hi": [float(w.hi) for _, w in wins]},
                          schema=dict(party=pl.Int64, lo=pl.Float64, hi=pl.Float64))

    def inside(rows):
        return rows.join(window, on="party").filter(col("t").cast(pl.Float64).is_between("lo", "hi")).join(members, on=["party", "guid"])
    given = (inside(frames.heals(parties, spans)).filter(zero("spell") != 0).join(names, on=["party", "target"], how="semi")
             .select(kind=lit(0), phase=lit(0), side=lit(1), party="party", t="t", guid="guid", id="id", spec="spec", spell="spell", amount=zero("effective")))
    part = col("absorbs").str.split(",")
    absorbed = (inside(frames.taken(parties, spans)).with_columns(part=part).explode("part").with_columns(found=col("part").str.extract_groups(r"^(\d+):(\d+)$"))
                .select(kind=lit(1), phase=lit(1), side=lit(1), party="party", t="t", guid="guid", id="id", spec="spec",
                        spell=col("found").struct.field("1").cast(pl.Int64), amount=col("found").struct.field("2").cast(pl.Int64)).drop_nulls("spell"))
    return [given, absorbed]


@functools.cache
def head(ctx):
    """(the section, the log's window, the keys compared)."""
    sec = MC.Section("healing", "Healing and absorbs by the player that gives them and the spell, reference against ours")
    rw = ctx.win.ref(ctx.ref, ctx.parties)
    st = stretch.compared(ctx, sec, rw)
    sec.sources += [f"reference {ctx.ref.label}: Healing/Friendlies (heal and absorbed, pets on their owner), {rw.label}",
                    f"ours {ctx.ours_label()}: heal_done (effective) and damage_taken.absorbs; {len(st.parties)} parties, {ctx.win.describe()}",
                    "per second of the window, on players only; abilities of one name merge"]
    return sec, rw, st


def plan(ctx):
    _, rw, st = head(ctx)
    found = [log_rows(ctx.ref, rw, st), *(our_rows(st.parties) if st.parties else [])]
    rows = auras.named(pl.concat([f.select([col(c).cast(kind) for c, kind in ROWS.items()]) for f in found]), ctx.spells).cache()
    return {"ids": rows.sort(ORDER).group_by("lname").agg(col("spell").first()),
            "sums": rows.group_by("kind", "side", "spec", "lname").agg(col("amount").sum())}


def section(ctx, got):
    sec, rw, st = head(ctx)
    wp = st.parties
    both, _, _ = ctx.specs()
    name = ctx.spells.name
    ids = dict(got["ids"].iter_rows())
    R, O, A, B = (defaultdict(dict) for _ in range(4))
    by = {(0, 0): R, (0, 1): O, (1, 0): A, (1, 1): B}
    for kind, side, spec, k, amount in got["sums"].iter_rows():
        by[kind, side][spec][k] = amount
    osec = 0.0
    for _, w in wp:
        osec += (w.hi - w.lo) / 1000
    for title, ref_by, our_by in (("heals given", R, O), ("absorbs that stopped damage on it", A, B)):
        for spec in both:
            rows = []
            for k in sorted(set(ref_by[spec]) | set(our_by[spec]), key=str):
                r, o = ref_by[spec].get(k, 0) / st.seconds(rw), our_by[spec].get(k, 0) / osec if osec else None
                sec.gap(f"{spec} {title}: {name(ids[k])} /s", r, o, title, "healing")
                rows.append([ids[k], name(ids[k])[:40], r, o, MC.ratio(o, r) if r else None])
            rows.sort(key=lambda x: -max(x[2], x[3] or 0))
            total = [sum(x[i] or 0 for x in rows) for i in (2, 3)]
            sec.table(f"{spec}: {title}, per second", ["spell", "ability", "reference", "ours", "ratio"],
                      [["", "all", total[0], total[1] if osec else None, MC.ratio(total[1], total[0])]] + rows[:40])
    return sec
