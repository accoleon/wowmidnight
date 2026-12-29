"""`cooldowns`: the cooldowns a log casts together and the damage they give on a pack, beside our keys'.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import polars as pl
from frames import seconds, shared
from polars import col, lit

MC = None

# a partner stands within so many seconds of a cast of a cooldown in this share of the reference's casts
PARTNER_S, PARTNER_SHARE = 3.0, 0.6
BURST_S, BURST_HITS = 12, 5       # the damage of a cast: of the seconds after it, where they strike so many creatures
MEMBER = ["sp", "party", "place"]
DEDUPE_MS = 250                   # the casts of a log: a spell again within this is the same cast


def apart(rows, key, gap):
    """The casts of `rows` as one a name each 1.5 s: a row closer than `gap` of its `t` behind the row of its name before it is left out."""
    part = [*key, "lname"]
    return (rows.sort(*key, "t", "spell").with_columns(prev=col("t").shift(1).over(part))
            .filter(col("prev").is_null() | (col("t") - col("prev") >= gap)).drop("prev"))


def damage(casts, hits, key):
    """The damage of each cast of `casts` (with `at`, its second) whose BURST_S strike BURST_HITS creatures or more, from `hits` of its `key`."""
    casts = casts.with_row_index("cast")
    near = pl.concat([casts.with_columns(bucket=(col("at") / (col("at") * 0 + BURST_S)).floor() + n) for n in (0, 1)])
    struck = hits.with_columns(bucket=(col("s") / (col("s") * 0 + BURST_S)).floor())
    got = (near.join(struck, on=[*key, "bucket"]).filter(col("s") >= col("at"), col("s") <= col("at") + BURST_S)
           .group_by("cast").agg(n=col("creature").n_unique(), amount=col("amount").sum()).filter(col("n") >= BURST_HITS))
    return casts.join(got, on="cast").group_by("sp", "lname").agg(n=pl.len(), total=col("amount").sum())


def followed(casts, others, key):
    """`casts` of a cooldown, each with `partner` (the name asked about): `near`, one of `others` of that name lies within PARTNER_S of it, and
    `ahead`, within PARTNER_S before it."""
    found = others.select(*key, partner="lname", found="at").sort("found")
    return (casts.with_columns(from_=col("at") - PARTNER_S).sort("from_")
            .join_asof(found, left_on="from_", right_on="found", by=[*key, "partner"], strategy="forward", check_sortedness=False)
            .with_columns(near=(col("found") <= col("at") + PARTNER_S).fill_null(False), ahead=(col("found") <= col("at")).fill_null(False)))


def rows_of(ctx, side, wp, rw):
    """The plan: `pairs`, the abilities cast together with each cooldown, and `bursts`, their damage into a pack, each in the order it is listed."""
    # the log is read first: a window its pages do not cover stops here
    window = side.log_casts(rw)
    blows = side.log_blows(rw)
    whole = side.log_casts(None, check=False)
    minutes = ctx.ref.fs(ctx.ref.end_ms) / 60
    names = side.names(ctx.spells, wp)
    first = side.log_players().select("sp", actor="first").pipe(shared)

    def log(casts):
        kept = side.spaced(casts, ["actor", "spell"], ["t", "id"], DEDUPE_MS, DEDUPE_MS).join(first, on=["sp", "actor"]).join(names, on="spell")
        return kept.select("sp", "name", "lname", "spell", "id", ms="t", t="s")
    pressed = log(window).pipe(shared)
    ref = apart(pressed, ["sp"], 1.5).with_columns(at=col("t")).with_columns(i=pl.int_range(pl.len())).pipe(shared)
    every = apart(log(whole), ["sp"], 1.5).group_by("sp", "lname").agg(every=pl.len())
    abilities = ref.group_by("sp", "lname").agg(times=pl.len(), i=col("i").min()).pipe(shared)
    label = pressed.group_by("sp", "lname").agg(label=col("name").sort_by("ms", "id").last()).pipe(shared)
    cds = (abilities.join(every, on=["sp", "lname"]).filter(col("every") >= MC.COOLDOWN_CASTS)
           .filter(~(col("every") / (col("every") * 0 + minutes) > MC.COOLDOWN_CPM)).join(label, on=["sp", "lname"])).pipe(shared)

    cast = side.landed(wp, MC.ALL_SOURCES).filter(col("sp").is_not_null()).join(names, on="spell")
    ours = apart(cast, MEMBER, 1500).with_columns(at=seconds(col("t"))).select(*MEMBER, "lname", "at").pipe(shared)
    struck = side.our_hits(wp).filter(col("sp").is_not_null()).select(*MEMBER, "amount", "creature", s=seconds(col("t")))
    ref_struck = blows.join(first, on=["sp", "actor"]).select("sp", "s", "amount", "creature")

    mine = lambda x: x.join(cds.select("sp", "lname"), on=["sp", "lname"], how="semi")  # noqa: E731
    ref_cds, our_cds = mine(ref).pipe(shared), mine(ours).pipe(shared)
    ref_dmg = damage(ref_cds.select("sp", "lname", "at"), ref_struck, ["sp"])
    our_dmg = damage(our_cds, struck, MEMBER).rename({"n": "ours_n", "total": "ours_total"})
    bursts = (cds.join(ref_dmg, on=["sp", "lname"]).join(our_dmg, on=["sp", "lname"], how="left").filter(col("n") >= 3).sort("sp", "i")
              .select("sp", "label", "n", "total", "ours_n", "ours_total"))

    pairs = (cds.select("sp", "lname", "label", "times", "i").join(abilities.select("sp", partner="lname", of="times", j="i"), on="sp")
             .filter(col("partner") != col("lname"), col("of") <= 4 * col("times")))
    asked = ref_cds.select("sp", "lname", "at").join(pairs.select("sp", "lname", "partner"), on=["sp", "lname"])
    shares = followed(asked, ref, ["sp"]).group_by("sp", "lname", "partner").agg(near=col("near").sum(), ahead=col("ahead").sum())
    paired = (pairs.join(shares, on=["sp", "lname", "partner"]).filter(col("near") / col("times") >= PARTNER_SHARE)
                 .join(label.select("sp", partner="lname", other="label"), on=["sp", "partner"])).pipe(shared)
    asked = our_cds.join(paired.select("sp", "lname", "partner"), on=["sp", "lname"])
    members = (followed(asked, ours, MEMBER).group_by("sp", "lname", "partner", "party", "place").agg(h=col("near").sum(), m=pl.len())
               .group_by("sp", "lname", "partner").agg(col("h").sort_by("party", "place"), col("m").sort_by("party", "place")))
    total = our_cds.group_by("sp", "lname").agg(cast=pl.len())
    paired = (paired.join(total, on=["sp", "lname"], how="left").join(members, on=["sp", "lname", "partner"], how="left", maintain_order="left")
                 .sort("sp", "i", "j"))
    return {"pairs": paired, "bursts": bursts}


def section(ctx):
    sec = MC.Section("cooldowns", "The cooldowns the reference casts together, and how often ours does; the damage they give on a pack")
    rw = ctx.win.ref(ctx.ref, ctx.parties)
    wp = MC.window_parties(ctx)
    sec.sources += [f"reference {ctx.ref.label}: Casts and DamageDone/Friendlies, {rw.label}", f"ours {ctx.ours_label()}: every cast that landed, at its "
                    f"landing, and Combat.damage.done; {len(wp)} parties, {ctx.win.describe()}",
                    f"cooldown = cast at most {MC.COOLDOWN_CPM:g} times a minute and {MC.COOLDOWN_CASTS} times or more by the reference over its whole fight, "
                    f"listed when it casts it in the window; partner = an ability within {PARTNER_S:g} s of {PARTNER_SHARE:.0%} or more of its casts and no more than four times as often cast; damage = of the {BURST_S} s "
                    f"after a cast that strike {BURST_HITS} creatures or more"]
    side = ctx.sides()
    got = yield rows_of(ctx, side, wp, rw)
    for sp, spec in enumerate(side.both):
        rows, burst = [], []
        for r in got["bursts"].filter(col("sp") == lit(sp)).iter_rows(named=True):
            rv, ov = r["total"] / r["n"], r["ours_total"] / r["ours_n"] if r["ours_n"] else None
            burst.append([r["label"], r["n"], r["ours_n"] or 0, rv, ov, MC.ratio(ov, rv)])
        for r in got["pairs"].filter(col("sp") == lit(sp)).iter_rows(named=True):
            share, n = r["near"] / r["times"], r["cast"] or 0
            o = sum(h / m * m for h, m in zip(r["h"] or [], r["m"] or [])) / n if n else None
            rows.append([r["label"], r["other"], r["times"], share, r["ahead"] / r["times"], n, o])
            if ctx.ours:
                sec.gap(f"{spec} {r['label']} with {r['other']}", share, o, f"{spec} pairs", "cooldowns")
        rows.sort(key=lambda r: ((r[6] or 0) - r[3], r[0]))
        sec.table(f"{spec}: cast together", ["cooldown", "partner", "ref casts", "ref share", "partner ahead", "ours casts", "ours share"], rows)
        sec.table(f"{spec}: damage of the {BURST_S} s after a cast into {BURST_HITS} creatures or more",
                  ["cooldown", "ref casts", "ours casts", "reference", "ours", "ratio"], sorted(burst, key=lambda r: r[5] or 0))
    return sec
