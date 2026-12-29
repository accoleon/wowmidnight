"""`audit`: the damage per in-combat second per specialization and ability, a log beside our keys.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import math

import polars as pl
from frames import shared, zero
from polars import col, lit, when
from sides import over

MC = None


def tables(side, st, rw, spells):
    """The plan {spec, party, abilities, creatures: the finished rows}; `st` is the `stretch.Stretch` compared."""
    w = dict(cuts=st.cuts(rw), copies=st.copies, ends=st.ends, cut=st.parties, specs=side.both)
    names, specs = side.names(spells, st.parties), side.specs
    casts, ours, log = side.casts(st.parties, ("rotation", "heal")), side.our_hits(st.parties), side.log_blows(rw)
    cuts = pl.LazyFrame({"copy": range(len(w["cuts"])), "until": w["cuts"]}, schema=dict(copy=pl.Int64, until=pl.Float64))
    # one copy of each log player for every compared key, cut at that key's stretch
    copied = lambda x: (x.filter(col("sp").is_not_null()).join(cuts, how="cross").filter(col("s") <= col("until"))  # noqa: E731
                        .with_columns(side=lit(0), player=col("copy") * 100000 + col("actor")))
    mine = lambda x: x.filter(col("sp").is_not_null()).with_columns(side=lit(1), copy="party", player=col("party") * 100 + col("place"))  # noqa: E731
    who = ["side", "copy", "player", "sp"]
    second = col("s").floor().cast(pl.Int64)
    h = pl.concat([x.select(*who, "s", "spell", "amount", "pet", "crit", "creature", "t", "id", sec=second) for x in (mine(ours), copied(log.rename({"ts": "t"})))])
    c = pl.concat([mine(casts).select(*who, "s", "spell", "t", "rank", "nth", "id"),
                   copied(side.log_casts(rw)).select(*who, "s", "spell", "t", rank=lit(0, pl.Int64), nth="id", id="id")])
    n = col("creature").n_unique().cast(pl.Int64)
    struck = pl.concat([ours.filter(col("amount") > 0).group_by(copy="party", sec=second).agg(n=n).select("copy", "sec", "n", side=lit(1)),
                        log.filter(col("amount") > 0).group_by(sec=second).agg(n=n).join(cuts, how="cross").select("copy", "sec", "n", side=lit(0))])
    h, c, struck = h.pipe(shared), c.pipe(shared), struck.pipe(shared)
    fights = (pl.concat([h.select(*who, "s"), c.select(*who, "s")]).sort("side", "player", "s")
              .with_columns(fight=((col("s") - col("s").shift(1)).over("side", "player") > MC.GAP_S).fill_null(True).cum_sum())
              .group_by(*who, "fight").agg(a=col("s").min(), b=col("s").max()))
    bins = h.group_by(*who, "sec").agg(n=n, amount=col("amount").filter(col("amount") > 0).sum())
    seven = col("n") >= 7
    player = (fights.group_by(who).agg(secs=(col("b") - col("a") + 1).sum())
              .join(bins.group_by(who).agg(damage=col("amount").sum(), bins=pl.len().cast(pl.Int64), struck=col("n").sum(), damage7=col("amount").filter(seven).sum(), secs7=seven.sum().cast(pl.Int64)),
                    on=who, how="left").with_columns(pl.col("damage", "bins", "struck", "damage7", "secs7").fill_null(0)))
    fights, player = fights.pipe(shared), player.pipe(shared)
    total = player.group_by("side", "sp").agg(pl.col("damage", "secs", "damage7", "secs7").sum(), struck=over(col("struck").sum(), col("bins").sum()), players=pl.len().cast(pl.Int64))
    one = lambda x, i: x.filter(col("side") == i).drop("side")  # noqa: E731
    spec = (specs.join(one(total, 0), on="sp", how="left").join(one(total, 1), on="sp", how="left", suffix="_o").sort("sp")
            .with_columns(log=over(col("damage"), col("secs")), ours=over(col("damage_o"), col("secs_o")), log7=over(col("damage7"), col("secs7")), ours7=over(col("damage7_o"), col("secs7_o")))
            .select("spec", col("damage") / w["copies"], col("secs") / w["copies"], "log", (col("damage_o") / col("players_o")).fill_null(0), (col("secs_o") / col("players_o")).fill_null(0), "ours",
                    ratio=over(col("ours"), col("log")), struck="struck", struck_o="struck_o", log7="log7", ours7="ours7", ratio7=over(col("ours7"), col("log7"))))
    rate = player.group_by("side", "copy", "sp").agg(rate=over(col("damage").sum(), col("secs").sum()))
    keys = pl.LazyFrame({"i": range(len(w["cut"])), "party": [side.number[P] for P, _ in st.parties]}, schema=dict(i=pl.Int64, party=pl.Int64)).with_columns(
        copy=col("i") if w["ends"] is not None else lit(0, pl.Int64))
    party = (keys.join(one(rate, 1).rename({"copy": "party"}), on="party").group_by("i", "copy")
             .agg(col("rate").sum().alias("all"), *[col("rate").filter(col("sp") == i).sum().alias(f"s{i}") for i in range(len(w["specs"]))])
             .join(one(rate, 0).group_by("copy").agg(log=col("rate").sum()), on="copy", how="left").sort(-col("all"), "i")
             .select("i", "all", over(col("all"), col("log")).alias("of"), *[pl.col(f"s{i}") for i in range(len(w["specs"]))]))
    return dict(spec=spec, party=party, abilities=abilities(names, h, c, total), creatures=creatures(names, specs, h, struck, fights, total))


def abilities(names, h, c, total):
    """A row per spell of either side, by damage a second."""
    first = ["player", "phase", "t", "rank", "nth", "id"]
    x = pl.concat([h.filter(col("amount") > 0).select("side", "sp", "player", "t", "id", "spell", "amount", "crit", pet=col("pet") != 0, phase=lit(0), rank=lit(0, pl.Int64), nth=lit(0, pl.Int64)),
                   c.select("side", "sp", "player", "t", "id", "spell", amount=lit(0, pl.Int64), crit=lit(None, pl.Boolean), pet=lit(False), phase=lit(1), rank="rank", nth="nth")])
    key = ["sp", "pet", "spell"]
    a = (x.sort(first).with_row_index("seen").group_by("side", *key).agg(col("amount").sum(), hits=(col("phase") == 0).sum().cast(pl.Int64), crits=col("crit").sum().cast(pl.Int64), known=col("crit").is_not_null().sum().cast(pl.Int64),
         plain=col("amount").filter(~col("crit")).sum(), casts=(col("phase") == 1).sum().cast(pl.Int64), seen=col("seen").min()).join(names, on="spell").pipe(shared))
    log, ours = a.filter(col("side") == 0), a.filter(col("side") == 1)
    # the same ability under another id on our side
    alias = log.sort("seen").group_by("sp", "lname").agg(to_pet=col("pet").last(), to_spell=col("spell").last())
    moved = (ours.join(log, on=key, how="anti").join(alias, on=["sp", "lname"]).join(ours.select("sp", to_pet="pet", to_spell="spell"), on=["sp", "to_pet", "to_spell"], how="anti")
             .sort("seen").unique(["sp", "to_pet", "to_spell"], keep="first", maintain_order=True).select(*key, "to_pet", "to_spell"))
    ours = ours.join(moved, on=key, how="left").with_columns(pet=pl.coalesce("to_pet", "pet"), spell=pl.coalesce("to_spell", "spell")).drop("to_pet", "to_spell")
    plain = col("known") - col("crits")
    s = (pl.concat([log, ours]).join(total.select("side", "sp", "secs", total="damage"), on=["side", "sp"])
         .with_columns(per=when(col("casts") != 0).then("casts").when(~col("pet")).then(col("casts").sum().over("side", "sp", "lname")).otherwise(0))
         .select("side", *key, "amount", "casts", cpm=over(col("casts"), col("secs") / 60), hits_cast=over(col("hits"), col("per")), share=over(col("amount"), col("total")).fill_null(0) * 100,
                 per_hit=over(col("amount"), col("hits")), crit=over(col("crits"), col("known")) * 100, rate=over(col("amount"), col("secs")), plain=when(plain >= 5).then(col("plain") / plain)))
    side = lambda i: s.filter(col("side") == i).drop("side")  # noqa: E731
    amount, casts, amount_o, casts_o, r, ro = (zero(n) for n in ("amount", "casts", "amount_o", "casts_o", "rate", "rate_o"))
    ratio = over(ro, r)
    flag = (when(amount > 0, amount_o == 0).then(lit("MISSING")).when(amount_o > 0, amount == 0).then(lit("ours-only"))
            .when(casts > 0, casts_o == 0, amount == 0).then(lit("MISSING (cast)")).when(casts_o > 0, casts == 0, amount_o == 0).then(lit("ours-only (cast)"))
            .when(ratio < 0.6).then(lit("low")).otherwise(lit("")))
    mark = when("pet").then(lit("[pet] ")).otherwise(lit(""))
    return (s.select(key).unique().join(side(0), on=key, how="left").join(side(1), on=key, how="left", suffix="_o").join(names, on="spell")
            .filter(amount + casts + amount_o + casts_o > 0)
            .sort("sp", -(r + ro), pl.format("('{}', {})", when("pet").then(lit("pet")).otherwise(lit("")), "spell"))
            .select("sp", "spell", (mark + col("name")).str.slice(0, 40), "cpm", "hits_cast", "share", "per_hit", "crit", "rate", "cpm_o", "hits_cast_o", "share_o", "per_hit_o", "rate_o",
                    ratio=ratio, lost=r - ro, flag=flag, crit_o="crit_o", plain="plain", plain_o="plain_o", plain_ratio=over(col("plain_o"), col("plain"))))


def creatures(names, specs, h, struck, fights, total):
    """The damage a second by class of creatures struck: all of it, then the largest abilities."""
    classes = len(MC.CREATURE_CLASSES)
    cls = pl.coalesce(*[when(col("n").is_between(lo, 10 ** 9 if hi == math.inf else hi)).then(i) for i, (lo, hi, _) in enumerate(MC.CREATURE_CLASSES)]).cast(pl.Int64)
    st, spell = struck.select("side", "copy", "sec", cls=cls), ["sp", "pet", "lname"]
    secs = (fights.with_columns(sec=pl.int_ranges(col("a").floor().cast(pl.Int64), col("b").floor().cast(pl.Int64) + 1)).explode("sec")
            .join(st, on=["side", "copy", "sec"]).group_by("side", "sp", "cls").agg(secs=pl.len().cast(pl.Int64)))
    hit = h.filter(col("amount") > 0).join(st, on=["side", "copy", "sec"]).join(names, on="spell").with_columns(pet=col("pet") != 0)
    named = hit.group_by(*spell, "name").agg(last=pl.struct(1 - col("side"), "player", "t", "id").max()).sort("last").group_by(spell).agg(col("name").last())
    d = hit.group_by("side", "cls", *spell).agg(damage=col("amount").sum(), hits=pl.len().cast(pl.Int64))
    every = secs.group_by("side", "sp").agg(every=col("secs").sum())
    quote = when(col("lname").str.contains("'", literal=True)).then(lit('"')).otherwise(lit("'"))
    text = pl.format("({}, {}{}{})", when("pet").then(lit("True")).otherwise(lit("False")), quote, "lname", quote)
    top = (d.group_by("side", *spell).agg(col("damage").sum()).join(every, on=["side", "sp"], how="left").group_by(spell).agg(rate=(col("damage") / col("every").fill_null(0).clip(1)).sum())
           .sort("sp", -col("rate"), text).with_columns(place=pl.int_range(1, pl.len() + 1).over("sp")).filter(col("place") <= MC.CREATURE_ABILITIES).join(named, on=spell)
           .select(*spell, "place", label=(when("pet").then(lit("[pet] ")).otherwise(lit("")) + col("name")).str.slice(0, 40)))
    whole = specs.select("sp", pet=lit(None, pl.Boolean), lname=lit(None, pl.String), place=lit(0, pl.Int64), label=lit("all damage"))
    sums = pl.concat([d.group_by("side", "sp", "cls").agg(pl.col("damage", "hits").sum()).with_columns(place=lit(0, pl.Int64)),
                      d.join(top, on=spell).select("side", "sp", "cls", "damage", "hits", "place")])

    def one(i):
        of = lambda x: x.filter(col("side") == i).drop("side")  # noqa: E731
        return (pl.concat([whole, top]).join(pl.LazyFrame({"cls": range(classes)}, schema=dict(cls=pl.Int64)), how="cross").join(of(secs), on=["sp", "cls"], how="left")
                .join(of(total).select("sp", "players"), on="sp", how="left").join(of(sums), on=["sp", "cls", "place"], how="left")
                .select("sp", "place", "cls", "label", secs=zero("secs"), damage=zero("damage"), hits=zero("hits"), players=zero("players").clip(1)))
    cells = lambda x: [when(col(f"secs{x}") != 0).then(col(f"secs{x}") / col(f"players{x}")).alias(f"a{x}"), over(col(f"damage{x}"), col(f"secs{x}")).alias(f"b{x}"),  # noqa: E731
                       over(col(f"hits{x}"), col(f"secs{x}")).alias(f"c{x}"), over(col(f"damage{x}"), col(f"hits{x}")).alias(f"d{x}")]
    short = over(col("damage"), col("secs")) - over(col("damage_o"), col("secs_o"))
    fewer = when(col("hits") > 0, col("hits_o") > 0).then((over(col("hits"), col("secs")) - over(col("hits_o"), col("secs_o"))) * col("damage") / col("hits")).otherwise(short)
    return (one(0).join(one(1), on=["sp", "place", "cls"], suffix="_o").filter(when(col("place") == 0).then(col("secs") + col("secs_o")).otherwise(col("hits") + col("hits_o")) > 0)
            .sort("sp", "place", "cls").select("sp", "label", "cls", *cells(""), *cells("_o"), short=short, fewer=fewer, smaller=short - fewer))


def section(ctx):
    sec = MC.Section("audit", "Damage per in-combat second per spec and ability")
    rw = ctx.win.ref(ctx.ref, ctx.parties)
    st = MC.stretch.compared(ctx, sec, rw)
    both, ref_only, ours_only = ctx.specs()
    sec.sources += [f"reference {ctx.ref.label} DamageDone/Friendlies and Casts/Friendlies events, {rw.label}",
                    f"ours {ctx.ours_label()}: Combat.damage.done (target_entry > 0), Combat.rotation.cast_verified / cast_unverified "
                    f"(not-cast reasons out), Combat.heal.cast of unverified spells; {len(st.parties)} parties, window {ctx.win.describe()}",
                    f"in-combat seconds: a player's damage and cast times merged where <= {MC.GAP_S:g} s apart, +1 s per interval (both sides)",
                    "damage = amount plus absorbed on both sides", MC.PRESSED_NOTE]
    got = yield tables(ctx.sides(), st, rw, ctx.spells)
    out = {name: x.rows() for name, x in got.items()}
    rows = [list(r) for r in out["spec"]]
    for r in rows:
        sec.gap(f"{r[0]} damage per in-combat second", r[3], r[6], "spec /cs", f"audit: {rw.label}")
    log, ours = sum(r[3] or 0 for r in rows), sum(r[6] or 0 for r in rows)
    if ctx.ours:
        # A wipe ends a party's window, so the plain ratio also moves with the place the wipes stand at; the one on packs does so less.
        packs = [(r[10], r[11]) for r in rows if r[10] and r[11]]
        sec.headline = {"party ratio": MC.ratio(ours, log), "party ratio 7+ tgt": MC.ratio(sum(o for _, o in packs), sum(r for r, _ in packs)) if packs else None,
                        **{f"{r[0]} ratio": r[7] for r in rows}}
    else:
        sec.headline = {"party /cs": log, **{f"{r[0]} /cs": r[3] for r in rows}}
    sec.table("Per spec, reference against ours pooled over the parties",
              ["spec", "ref dmg", "ref cs", "ref /cs", "ours dmg/party", "ours cs/party", "ours /cs", "ratio /cs", "tgt/s ref",
               "tgt/s ours", "ref /s 7+ tgt", "ours /s 7+ tgt", "ratio 7+ tgt"], [*rows, ["party (sum of /cs)", None, None, log, None, None, ours or None, MC.ratio(ours, log)] + [None] * 5],
              "tgt/s = distinct hostile targets damaged per 1-s bin with damage; 7+ tgt = only the 1-s bins with 7 or more targets")
    if ref_only or ours_only:
        sec.notes.append(f"unmatched specs (left out of the party sum): reference only {ref_only or '-'}, ours only {ours_only or '-'}")
    if st.parties:
        log_s = lambda P: [st.rows[P][0]] if st.rows else []  # noqa: E731
        sec.table("Per party: damage per in-combat second, sum of the matched specs",
                  ["party", "window s", "ends", *(["log s"] if st.rows else []), "sum /cs", "of ref"] + [s.split("-")[1][:6] for s in both],
                  [[(at := st.parties[r[0]])[0].label, (at[1].hi - at[1].lo) / 1000, at[1].label, *log_s(at[0]), *r[1:]] for r in out["party"]],
                  "of ref = against the log over the party's own log seconds" if st.rows else None)
    for i, spec in enumerate(both):
        listed = [list(r[1:]) for r in out["abilities"] if r[0] == i]
        sec.table(f"{spec}: abilities, reference against ours (pooled)",
                  ["spell", "ability", "ref cpm", "ref hit/c", "ref %", "ref dmg/hit", "ref crit%", "ref /cs", "ours cpm", "ours hit/c",
                   "ours %", "ours dmg/hit", "ours /cs", "ratio", "lost /cs", "flag", "ours crit%", "ref plain hit", "ours plain hit", "plain ratio"], listed,
                  "cpm = casts per in-combat minute; hit/c = damage events per cast; plain hit = the mean of the hits that are not critical")
        sec.table(f"{spec}: damage a second by the number of creatures struck, all and the {MC.CREATURE_ABILITIES} largest abilities",
                  ["ability", "creatures", "ref s", "ref /s", "ref hits/s", "ref per hit", "ours s", "ours /s", "ours hits/s", "ours per hit",
                   "short /s", "fewer hits", "smaller hits"], [[r[1], MC.CREATURE_CLASSES[r[2]][2], *r[3:]] for r in out["creatures"] if r[0] == i],
                  "creatures = those the whole party of the side strikes in a 1-s bin; s = the player's in-combat seconds of the class (mean a player), "
                  "a second with no creature struck is in none; short = reference - ours /s, fewer hits = the missing hits/s at the reference's "
                  "damage a hit, smaller hits = the rest")
        for r in listed if ctx.ours else ():
            if r[7]:
                sec.gap(f"{spec} {r[1]} /cs", r[7], r[12] or 0.0, f"{spec} ability /cs", "audit ability table")
    return sec
