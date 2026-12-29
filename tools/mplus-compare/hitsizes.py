"""`hits`: the spread of the plain hits of abilities per specialization, a log beside our keys.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
from collections import defaultdict

import auras
import frames
import polars as pl
import stretch
from frames import seconds, shared, zero
from polars import col, lit, when

MC = None
AFTER_MITIGATION = dict(unmitigated=("unmitigatedAmount", pl.Int64))


def walk(x, part, reach):
    """`x` with `strike`, the number of the strike among those of its `part` that each row of `x` (seconds `t`) is in: the rows at most `reach` s
    after the first of them are one strike. A row further than that behind the row before it begins one whatever came before, and the stretches
    between such rows are walked side by side."""
    x = (x.sort(*part, "t", maintain_order=True).with_columns(n=pl.int_range(pl.len()).over(part), free=(col("t") - col("t").shift(1).over(part) > reach).fill_null(True))
         .with_columns(stretch=col("free").cum_sum().over(part)))
    key = [*part, "stretch"]
    found = [x.filter("free")]
    last, rest = found[0], x.filter(~col("free"))
    while last.height:
        last = (rest.join(last.select(*key, n0="n", at="t"), on=key, nulls_equal=True).filter(col("n") > col("n0"), col("t") - col("at") > reach)
                .filter(col("n") == col("n").min().over(key)).select(x.columns))
        found.append(last)
    first = pl.concat(found).select(*part, "n").sort(*part, "n").with_columns(strike=pl.int_range(pl.len()).over(part)).sort("n")
    return x.sort("n").join_asof(first, on="n", by=part, strategy="backward", check_sortedness=False).drop("n", "free", "stretch")


def struck(x, part, target):
    """`x` with `struck`, the targets of the strike each row is in."""
    reach = MC.STRIKE_S
    x = frames.deferred(x, lambda df: walk(df, part, reach), {**x.collect_schema(), "strike": pl.Int64}).pipe(shared)
    return x.join(x.group_by(*part, "strike").agg(struck=col(target).n_unique()), on=[*part, "strike"], nulls_equal=True, maintain_order="left").drop("strike")


def target_group(count):
    return pl.coalesce([when(count <= top).then(lit(i, pl.Int64)) for i, (top, _) in enumerate(MC.TARGET_GROUPS)])


def on_creature_marks(on_creature):
    """`auras.stands` marks of `RefFight.creature_aura`: {(player, creature): changes}."""
    rows = [(a, target, s, kind, i) for (a, target), marks in on_creature.items() for i, (s, kind) in enumerate(marks)]
    return pl.LazyFrame(rows, schema=dict(actor=pl.Int64, target=pl.String, t=pl.Float64, kind=pl.String, order=pl.Int64), orient="row")


KEY = ["pet", "spell", "up", "on", "struck"]


def section(ctx, spells, aura=None, target_aura=None, by_struck=False):
    """The spread of the plain hits of `spells` per spec: equal lower and middle hits and a smaller mean are a buff that stands for less time,
    a spread that is smaller throughout is the hit itself. Apart by an aura on the player, by one of the player's own on the creature it hits (the
    log alone) and by the creatures one strike hits."""
    sec = MC.Section("hits", "The spread of the hits that are not critical, reference against ours")
    rw = ctx.win.ref(ctx.ref, ctx.parties)
    st = stretch.compared(ctx, sec, rw)
    wp = st.parties
    sec.sources += [f"reference {ctx.ref.label} DamageDone/Friendlies, {rw.label}", f"ours {ctx.ours_label()}: damage_done without the critical flag, "
                    f"{len(wp)} parties, {ctx.win.describe()}; pets apart"]
    if aura:
        sec.sources.append(f"up / down: {ctx.spells.name(aura)} {aura} stands on the player at the hit")
    if target_aura:
        sec.sources.append(f"on / not on the target: the player's own {ctx.spells.name(target_aura)} {target_aura} stands on the creature at the hit")
        if wp:
            sec.notes.append("ours is not split by the aura on the target: the archive holds the auras of members alone")
    if by_struck:
        sec.sources.append(f"N struck: the creatures the strike hits, critical hits among them; a strike = the hits of one ability of one player at most {MC.STRIKE_S * 1000:g} ms after its first")
    sec.sources.append("after mitigation: the median share of a plain hit's unmitigated amount that lands (armor, the creature's own reductions), the log alone")
    wp = st.parties
    side = ctx.sides()
    blows, kind = side.log_blows(rw), side.blows_kind(rw)
    held = auras.log(ctx.ref, 0, rw.hi).filter(col("spell") == aura) if aura else None
    on_marks = on_creature_marks(ctx.ref.creature_aura(target_aura, rw.hi)) if target_aura else None

    def keyed(x, by, strikes_of, held, on_marks):
        """`x` (the player `by`, seconds `at`) with the columns up, on and struck of the key; `strikes_of`: the struck creatures of each hit."""
        if strikes_of is None:
            x = x.with_columns(struck=lit(0, pl.Int64))
        else:
            x = x.join(strikes_of, on=[*by, "pet", "spell", "at", "target"], how="left", nulls_equal=True).with_columns(struck=target_group(col("struck")))
        x = auras.stands(x, held, by) if held is not None else x.with_columns(up=lit(False))
        if on_marks is None:
            return x.with_columns(on=lit(None, pl.Boolean))
        return auras.stands(x.rename({"up": "held"}), on_marks, [*by, "target"]).rename({"up": "on", "held": "up"})

    def strikes_of(x, by):
        return struck(x.with_columns(t=col("at")), [*by, "pet", "spell"], "target").select(*by, "pet", "spell", "at", "target", "struck").unique() if by_struck else None

    chosen = col("spell").is_in(list(spells))
    raw = frames.log_events(ctx.ref, *kind).select("id", "ability", "hit_type", "absorbed", landed="amount", source="source", unit="target", instance="target_instance")
    target = col("unit").cast(pl.String) + "." + zero("instance").cast(pl.String)
    log = blows.join(raw.select("id", "unit", "instance"), on="id").with_columns(pet=col("pet") != 0, at=col("s"), target=target).filter(chosen).pipe(shared)
    log_strikes = strikes_of(log, ["actor"])
    ref_times = lit(1, pl.Int64) if st.ends is None else pl.sum_horizontal([(col("at") <= end).cast(pl.Int64) for end in st.ends])
    plain = keyed(log.filter(~col("crit")), ["actor"], log_strikes, held, on_marks).select("sp", *KEY, "amount", times=ref_times, side=lit(0))

    # a share lands on a creature the player hit at that moment with one of the abilities
    there = log.select("actor", "ts", "target").unique()
    owners = side.actors.filter(col("owner").is_not_null()).select(source="actor", actor="owner", owned=~col("member"))
    shares = (blows.select("id", "sp", "ts").join(raw, on="id").join(frames.log_fields(ctx.ref, *kind, AFTER_MITIGATION), on="id")
              .filter(zero("unmitigated") != 0, (col("hit_type") != 2).fill_null(True), col("ability").is_in([s or 1 for s in spells]))
              .join(owners, on="source")
              .with_columns(pet="owned", spell=when(col("ability") == 1).then(0).otherwise("ability"), at=seconds(col("ts") - ctx.ref.zero_ms),
                            target=target)
              .join(there, on=["actor", "ts", "target"], how="semi"))
    shares = (keyed(shares, ["actor"], log_strikes, held, on_marks)
              .select("sp", *KEY, share=(zero("landed") + zero("absorbed")) / col("unmitigated"), times=ref_times, side=lit(0)))

    ours = []
    if wp:
        mine = side.our_hits(wp).filter(chosen).with_columns(pet=col("pet") != 0, at=seconds(col("t")), target=col("creature").cast(pl.String))
        mine = mine.pipe(shared)
        marks = auras.ours(wp, side.number).filter(col("spell") == aura) if aura else None
        ours = [keyed(mine.filter(~col("crit").fill_null(False)), ["party", "guid"], strikes_of(mine, ["party", "guid"]), marks, None)
                .select("sp", *KEY, "amount", times=lit(1, pl.Int64), side=lit(1))]

    def repeated(x):
        return x.filter(col("sp").is_not_null(), col("times") > 0).with_columns(copy=pl.int_ranges(0, col("times"))).explode("copy")

    def at(x, q):
        n = pl.len()
        return x.sort().get(pl.min_horizontal((lit(q) * n).floor().cast(pl.Int64), n.cast(pl.Int64) - 1), null_on_oob=True)

    by = ["sp", *KEY]
    got = (repeated(pl.concat([plain, *ours])).group_by(*by, "side")
           .agg(hits=pl.len(), **{f"q{i}": at(col("amount"), q) for i, q in enumerate(MC.HIT_TENTHS)}))
    part = col("share").sort()
    landed = repeated(shares).group_by(by).agg(share=(part.get((pl.len() - 1) // 2) + part.get(pl.len() // 2)) / 2)
    found = yield {"hits": got, "landed": landed}
    both = ctx.sides().both
    cells = {(r[0], r[1:6], r[6]): r[7:] for r in found["hits"].iter_rows()}
    median = {(r[0], r[1:6]): r[6] for r in found["landed"].iter_rows()}
    keys = defaultdict(set)
    for sp, key, _ in cells:
        keys[sp].add(key)

    def label(key):
        pet, spell, up, on, hit = key
        said = [("down", "up")[up]] if aura else []
        said += [("not on the target", "on the target")[on]] if on is not None else []
        said += [f"{MC.TARGET_GROUPS[hit][1]} struck"] if by_struck else []
        return ", ".join([("[pet] " if pet else "") + ctx.spells.name(spell), *said])

    for spec in ctx.specs()[0]:
        rows = []
        sp = both.index(spec)
        for key in sorted(keys[sp], key=lambda k: (k[0], k[1], k[2], k[4], k[3] is None, k[3] or False)):
            for s, said in enumerate(("reference", "ours")):
                values = cells.get((sp, key, s))
                if target_aura and not values:
                    continue
                count, *quantiles = values or (0, *[None] * len(MC.HIT_TENTHS))
                rows.append([key[1], label(key), said, count] + list(quantiles) + [median.get((sp, key)) if said == "reference" else None])
        if rows:
            sec.table(spec, ["spell", "ability", "side", "hits"] + [f"{q:.0%} below" for q in MC.HIT_TENTHS] + ["after mitigation"], rows)
    return sec
