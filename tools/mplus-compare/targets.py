"""`targets`: what each specialization casts by the number of creatures in the fight, what a cast deals there, and which creature it is aimed at.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import polars as pl
from frames import seconds, shared, zero
from polars import col, lit, when

MC = None


def groups(side, wins, rw, spells):
    """A row (specialization, ability, group, the log's casts, damage and casts of the group, ours) each; `wins` [(party, window)]."""
    s, names, log_min = MC.TARGETS_S, side.names(spells, wins), (rw.hi - rw.lo) / 60
    (pressed, _), log, ours = side.pressed(wins, rw, spells), side.log_blows(rw), side.our_hits(wins)
    blow = pl.concat([ours.select("party", "creature", "spell", "amount", "sp", side=lit(1), player="guid", s=seconds(col("t"))),
                      log.select("creature", "spell", "amount", "sp", "s", side=lit(0), party=lit(-1, pl.Int64), player="actor").select(
                          "party", "creature", "spell", "amount", "sp", "side", "player", "s")])
    one = ["side", "party", "player", "creature"]
    # a player's blows on a creature no more than two reaches apart hold every moment between them within reach of one
    reach = (blow.select(*one, "s").sort(*one, "s").with_columns(n=((col("s") - col("s").shift(1)).over(one) > 2 * s).fill_null(True).cum_sum()).group_by(*one, "n").agg(a=col("s").min(), b=col("s").max())
             .with_columns(bucket=pl.int_ranges(bucket(col("a") - s), bucket(col("b") + s) + 1)).explode("bucket").rename({"player": "by"}))
    p = pressed.join(side.log_players(), on="sp", how="left").filter((col("side") == 1) | (col("player") == col("first"))).with_row_index("cast_no").with_columns(bucket=bucket(col("s"))).pipe(shared)
    near = (p.select("cast_no", "side", "party", "player", "s", "bucket").join(reach, on=["side", "party", "bucket"])
            .filter(col("by") != col("player"), col("a") <= col("s") + s, col("b") >= col("s") - s).group_by("cast_no").agg(others=col("creature").n_unique()))
    grp = pl.coalesce(*[when(col("others") <= top).then(i) for i, (top, _) in enumerate(MC.TARGET_GROUPS)]).cast(pl.Int64)
    g = p.join(near, on="cast_no", how="left").with_columns(grp=grp).sort("s").pipe(shared)
    dealt = (blow.filter(col("sp").is_not_null()).drop("sp").join(names, on="spell").with_columns(until=col("s") + MC.CAST_LATE_S).sort("until")
             .join_asof(g.select("side", "party", "player", "name", "sp", "grp", at="s"), left_on="until", right_on="at", by=["side", "party", "player", "name"], strategy="backward", coalesce=False,
                        check_sortedness=False)
             .filter(col("grp").is_not_null(), col("s") - col("at") <= MC.HIT_AFTER_S).group_by("side", "sp", "name", "grp").agg(damage=col("amount").sum()))
    ability = ["sp", "name"]
    inside = g.filter(col("grp").is_not_null())
    dealt, casts = dealt.pipe(shared), inside.group_by("side", *ability, "grp").agg(casts=pl.len().cast(pl.Int64)).pipe(shared)
    every = inside.sort("side", "party", "place", "s", "name").with_row_index("seen").group_by(ability).agg(
        c0=(col("side") == 0).sum().cast(pl.Int64), c1=(col("side") == 1).sum().cast(pl.Int64), seen=col("seen").min())
    listed = (every.join(side.our_minutes(wins), on="sp", how="left").join(dealt.filter(col("damage") > 0), on=ability, how="semi")
              .filter((col("c0") / log_min >= MC.TARGETS_CPM) | (col("c1") / col("ours_min") >= MC.TARGETS_CPM).fill_null(False)))
    both = listed.join(pl.LazyFrame({"grp": range(len(MC.TARGET_GROUPS))}, schema=dict(grp=pl.Int64)), how="cross")
    for i in (0, 1):
        at = [*ability, "grp"]
        both = (both.join(casts.filter(col("side") == i).select(*at, col("casts").alias(f"n{i}")), on=at, how="left").join(dealt.filter(col("side") == i).select(*at, col("damage").alias(f"d{i}")), on=at, how="left")
                .with_columns(zero(f"n{i}"), zero(f"d{i}")).with_columns(col(f"n{i}").sum().over("sp", "grp").alias(f"all{i}")))
    return both.sort("sp", -col("c0"), "seen", "grp").select("sp", "name", "grp", "n0", "d0", "all0", "n1", "d1", "all1")


def bucket(x):
    return (x / 10).floor().cast(pl.Int64)


def beside(life, aim):
    """What targeted casts name while creatures of several entries live: `own`, by entry the casts while it lives beside another, those on it, and the sum
    of its share of the living creatures at each; `pairs`, by two entries the casts on either over the casts at which both live, the lower
    entry first. `life` party, entry and first and last hit (a, b) of each creature, `aim` party, s and entry `aimed` of each cast."""
    aim = aim.with_row_index("n").with_columns(bucket=bucket(col("s")))
    x = (aim.join(life.with_columns(bucket=pl.int_ranges(bucket(col("a")), bucket(col("b")) + 1)).explode("bucket"), on=["party", "bucket"]).filter(col("s").is_between("a", "b"))
         .group_by("n", "aimed", "entry").agg(count=pl.len()).with_columns(living=col("count").sum().over("n"), entries=pl.len().over("n"), there=(col("entry") == col("aimed")).any().over("n"))
         .filter(col("entries") >= 2, col("there")).pipe(shared))
    own = x.group_by("entry").agg(n=pl.len(), on=(col("entry") == col("aimed")).sum(), even=(col("count") / col("living")).sum())
    other = x.filter(col("entry") != col("aimed")).group_by(a=pl.min_horizontal("entry", "aimed"), b=pl.max_horizontal("entry", "aimed")).agg(
        on=(col("aimed") < col("entry")).sum(), off=(col("aimed") > col("entry")).sum())
    return dict(own=own.select("entry", "n", "on", "even"), pairs=other.select("a", "b", "on", "off"))


def found(got, of):
    """({entry: {n, on, even}}, {(entry, other): [casts on entry, casts on other]}, {entry: name}) of the collected frames of one side of `aims`."""
    own, pairs, names = (got[of, name].rows() for name in ("own", "pairs", "names"))
    return {e: dict(n=n, on=on, even=even) for e, n, on, even in own}, {(a, b): [on, off] for a, b, on, off in pairs}, dict(names)


def dealer():
    return ~col("role").is_in(["tank", "healer"])


def log_aims(side):
    """`beside` of a whole logged fight, and the `names` of the entries."""
    blows = side.log_blows(None).filter(col("entry") != 0)
    life = blows.group_by("creature").agg(col("entry").first(), a=col("s").min(), b=col("s").max()).select("entry", "a", "b", party=lit(-1, pl.Int64))
    aim = (side.log_casts(None, check=False).filter(dealer()).join(side.actors.select("entry", target="actor"), on="target").join(blows.select("entry").unique(), on="entry", how="semi")
           .select("s", aimed="entry", party=lit(-1, pl.Int64)))
    return dict(**beside(life, aim), names=blows.sort("id").group_by("entry").agg(col("name").last()))


def our_aims(side, wins):
    """The same of our parties in their windows."""
    life = side.our_hits(wins).group_by("party", "creature").agg(col("entry").first(), a=seconds(col("t").min()), b=seconds(col("t").max()))
    named = side.casts(wins, ("rotation",)).filter(dealer(), zero("target_entry") != 0)
    names = named.sort("party", "place", "t", "rank", "nth").group_by("target_entry").agg(col("target").last())
    return dict(**beside(life, named.select("party", s=seconds(col("t")), aimed="target_entry")), names=names)


def aims(ctx, sec, wp):
    """(the logs whose casts can be read, the plan {(log or "ours", frame): what it aims at})."""
    logs, plan = [], {}
    for ref in [ctx.ref, *ctx.more_refs]:
        try:
            plan.update({(ref.selector, name): x for name, x in log_aims(ctx.sides(ref)).items()})
        except MC.Fail as e:
            sec.notes.append(f"aims: {ref.label} left out: {e}")
            continue
        logs.append(ref)
    if wp:
        plan.update({("ours", name): x for name, x in our_aims(ctx.sides(), wp).items()})
    return logs, plan


def aim_tables(sec, refs, wp, got):
    """What the damage dealers aim at while creatures of several entries live: a share per log, and ours beside it."""
    if not refs:
        return
    ours = found(got, "ours") if wp else ({}, {}, {})
    logs, names = [(ref, found(got, ref.selector)) for ref in refs], dict(ours[2])
    for _, (*_, named) in logs:
        names.update(named)
    label = lambda e: f"{names.get(e) or '?'} {e}"
    share = lambda row: f"{100 * row['on'] / row['n']:.0f}" if row and row["n"] >= MC.AIM_CASTS else "-"
    even = lambda row: f"{100 * row['even'] / row['n']:.0f}" if row and row["n"] >= MC.AIM_CASTS else "-"
    cols = [r.selector for r, _ in logs]
    rows = []
    for e in MC.by_name({e for _, (by, *_) in logs for e in by} | set(ours[0])):
        got = [by.get(e) for _, (by, *_) in logs]
        if sum(r is not None and r["n"] >= MC.AIM_CASTS for r in got) < min(MC.AIM_LOGS, len(logs)):
            continue
        known = [r for r in got if r and r["n"] >= MC.AIM_CASTS]
        rows.append((MC.med([r["on"] / r["n"] for r in known]), [label(e)] + [share(r) for r in got]
                     + [f"{100 * MC.med([r['even'] / r['n'] for r in known]):.0f}", share(ours[0].get(e)), even(ours[0].get(e))]))
    sec.table("the dealers' targeted casts on a creature's entry while it lives beside another, % per log and ours", ["creature"] + cols
              + ["even split", "ours", "even split, ours"], [r for _, r in sorted(rows, key=lambda r: -r[0])],
              source="an even split: its share of the living creatures")
    rows = []
    for key in MC.by_name({k for _, (_, pairs, _) in logs for k in pairs}):
        got = [pairs.get(key) for _, (_, pairs, _) in logs]
        values = [a / (a + b) for a, b in (p for p in got if p) if a + b >= MC.AIM_CASTS]
        if not MC.agrees(values):
            continue
        first, second = key if MC.med(values) > 0.5 else key[::-1]
        side = 0 if first == key[0] else 1
        cell_ = lambda p: f"{100 * p[side] / sum(p):.0f} ({sum(p)})" if p and sum(p) >= MC.AIM_CASTS else "-"
        rows.append([label(first), label(second)] + [cell_(p) for p in got] + [cell_(ours[1].get(key))])
    sec.table(f"pairs the logs agree on: of the casts on either while both live, % on the first (casts); {MC.AIM_LOGS} logs or more, each "
              f"{100 * MC.AIM_MARGIN:.0f} points off an even split", ["aimed at", "beside"] + cols + ["ours"], sorted(rows))


def section(ctx):
    sec = MC.Section("targets", "What each spec casts by the number of creatures in the fight, and what a cast deals there")
    rw = ctx.win.ref(ctx.ref, ctx.parties)
    wp = MC.window_parties(ctx)
    both, _, _ = ctx.specs()
    sec.sources += [f"reference {ctx.ref.label}: Casts and DamageDone/Friendlies, {rw.label}", f"ours {ctx.ours_label()}: every cast and "
                    f"Combat.damage.done; {len(wp)} parties, {ctx.win.describe()}",
                    f"creatures = those the other four strike within {MC.TARGETS_S:g} s of the cast; share = of the spec's listed casts at that number; "
                    f"listed = damages, and cast {MC.TARGETS_CPM:g} times a minute or more by either side; another id of an ability's name within "
                    "1.5 s of its cast is that cast", MC.PRESSED_NOTE]
    names = [n for _, n in MC.TARGET_GROUPS]
    casts = groups(ctx.sides(), wp, rw, ctx.spells)
    aimed = MC.Section("targets", "")
    refs, plan = aims(ctx, aimed, wp)
    got = yield {"groups": casts, **plan}
    rows = got["groups"].rows()
    share = lambda n, total: f"{n / total:.2f}" if total else "-"  # noqa: E731
    deal = lambda damage, n: f"{damage / n / 1000:.0f}k" if n >= 5 else "-"  # noqa: E731
    for i, spec in enumerate(both):
        shares, deals = {}, {}
        for _, name, _, c0, d0, all0, c1, d1, all1 in (r for r in rows if r[0] == i):
            shares.setdefault(name, [name]).append(f"{share(c0, all0)} / {share(c1, all1)}")
            deals.setdefault(name, [name]).append(f"{deal(d0, c0)} / {deal(d1, c1)}")
        sec.table(f"{spec}: share of the casts by creatures in the fight, reference / ours", ["ability"] + names, list(shares.values()))
        sec.table(f"{spec}: damage a cast by creatures in the fight, reference / ours", ["ability"] + names, list(deals.values()))
    sec.notes += aimed.notes
    aim_tables(sec, refs, wp, got)
    return sec
