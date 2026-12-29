"""The amounts of single heals and shields, a reference log beside our keys.

A heal's amount is the whole heal: what it restored, what fell over the target's maximum and what a heal absorb took. A shield's amount is
what it absorbed from one application to its removal: its full size only where the damage used it up, so the upper hits are the ones to compare.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import functools

import auras
import frames
import hitsizes
import polars as pl
import stretch
from frames import seconds, zero
from polars import col, lit, when

MC = None
TENTHS = (0.05, 0.25, 0.5, 0.75, 0.95)
BEFORE_S = 0.2   # an aura a heal uses up is gone when the heal lands
NEAR_S = 0.3     # the aura changes shown beside a listed heal
COPY_S = 0.06    # a heal another heal makes lands beside it
LINGER_S = 0.1   # damage of the moment a shield ends is still written against it
# a heal: `i` its place among its side's, `s` seconds, `spec` of who gave it, `healer` and `target` the members (of party `party`), `hp` the
# target's health percent before it
ROW = dict(party=pl.Int64, s=pl.Float64, spec=pl.String, spell=pl.Int64, pet=pl.Boolean, amount=pl.Int64, over=pl.Int64, crit=pl.Boolean, periodic=pl.Boolean,
           target=pl.Int64, itself=pl.Boolean, max=pl.Int64, healer=pl.Int64, ap=pl.Int64, sp=pl.Int64, vers=pl.Int64, hp=pl.Float64)
LOG_FIELDS = dict(overheal=("overheal", pl.Int64), amount0=("amount", pl.Int64), absorbed0=("absorbed", pl.Int64), tick=("tick", pl.Boolean),
                  resource=("resourceActor", pl.Int64), maxhp=("maxHitPoints", pl.Int64), hitpoints=("hitPoints", pl.Int64), ap=("attackPower", pl.Int64),
                  sp=("spellPower", pl.Int64), vers=("versatility", pl.Int64))
WHO = ["party", "healer"]


def numbered(rows):
    return rows.select([col(c).cast(kind) for c, kind in ROW.items()]).with_row_index("i").with_columns(col("i").cast(pl.Int64)).cache()


def ref_heals(ref, rw):
    """The heals of the log's players and their pets on the players."""
    ref.events("Healing", "Friendlies", rw.lo, rw.hi)
    actors = frames.log_actors(ref)
    inside = col("ts").is_between(ref.zero_ms + int(round(rw.lo * 1000)), ref.zero_ms + int(round(rw.hi * 1000)))
    seen = when(col("resource") == 1).then("source").otherwise("target")
    of_self = col("seen") == col("healer")
    return numbered(frames.log_events(ref, "Healing", "Friendlies").filter(inside, col("type") == "heal")
                    .join(actors.filter(col("owner").is_not_null()).select(source="actor", healer="owner"), on="source", maintain_order="left")
                    .join(actors.filter("member").select(healer="actor", spec="spec"), on="healer", maintain_order="left")
                    .join(actors.filter("member").select(target="actor"), on="target", how="semi")
                    .join(frames.log_fields(ref, "Healing", "Friendlies", LOG_FIELDS), on="id", maintain_order="left").sort("id")
                    .with_columns(seen=seen).with_columns(mine=col("seen") == col("target"))
                    .select(party=lit(0), s=seconds(col("ts") - ref.zero_ms), spec="spec", spell="ability", pet=col("source") != col("healer"),
                            amount=zero("amount0") + zero("overheal") + zero("absorbed0"), over=zero("overheal"), crit=(col("hit_type") == 2).fill_null(False),
                            periodic=col("tick").fill_null(False), target="target", itself=col("healer") == col("target"), max=when("mine").then("maxhp"), healer="healer",
                            ap=when(of_self).then("ap"), sp=when(of_self).then("sp"), vers=when(of_self).then("vers"),
                            hp=when(col("mine"), col("maxhp") != 0).then(100 * (col("hitpoints") - zero("amount0")) / col("maxhp"))))


def our_heals(wins):
    """`ref_heals` of our parties in their windows. A cast on somebody else's pet or creature is left out, as in a log."""
    for P, _ in wins:
        P.db.q("select d.t from heal_done d limit 0")
    if not wins:
        return numbered(pl.LazyFrame(schema=ROW))
    members = pl.LazyFrame([(i, g, m["spec"]) for i, (P, _) in enumerate(wins) for g, m in P.members.items()], schema=dict(party=pl.Int64, healer=pl.Int64, spec=pl.String),
                           orient="row")
    names = pl.LazyFrame([(i, name, g) for i, (P, _) in enumerate(wins) for name, g in {m["name"]: g for g, m in P.members.items()}.items()],
                         schema=dict(party=pl.Int64, name=pl.String, member=pl.Int64), orient="row")
    window = pl.LazyFrame({"party": range(len(wins)), "lo": [float(w.lo) for _, w in wins], "hi": [float(w.hi) for _, w in wins]},
                          schema=dict(party=pl.Int64, lo=pl.Float64, hi=pl.Float64))
    absent = lit(None, pl.Int64)
    return numbered(frames.heals([P for P, _ in wins], {i: (w.lo, w.hi) for i, (_, w) in enumerate(wins)})
                    .join(window, on="party").filter(col("t").cast(pl.Float64).is_between("lo", "hi"), zero("spell") != 0)
                    .join(names, left_on=["party", "target"], right_on=["party", "name"]).rename({"guid": "healer"}).join(members, on=WHO)
                    .sort("party", "t", "healer", "id")
                    .select(party="party", s=seconds(col("t")), spec="spec", spell="spell", pet=zero("source_entry") != 0, amount=zero("amount"),
                            over=pl.max_horizontal(lit(0), zero("amount") - zero("absorbed") - zero("effective")), crit=col("crit").fill_null(False),
                            periodic=col("periodic").fill_null(False), target="member", itself=col("member") == col("healer"), max="target_max_hp", healer="healer",
                            ap=absent, sp=absent, vers=absent,
                            hp=when(col("target_max_hp") != 0).then(100 * (col("target_hp") - zero("effective")) / col("target_max_hp"))))


def at(values, q):
    """The value `q` of the way up `values` in order, null of none."""
    n = values.len().cast(pl.Int64)
    return values.sort().get(pl.min_horizontal((values.len() * lit(q)).floor().cast(pl.Int64), n - 1), null_on_oob=True)


def listed(rows, marks, spells, spec, count, near):
    """The first `count` heals of `spells` one by one, with the auras of the healer and the target that change near it."""
    out = rows.filter(col("spec") == spec, col("spell").is_in(list(spells))).head(count).cache()
    held = marks.join(auras.firsts(marks, ["party", "actor", "spell"]), on=["party", "actor", "spell"])
    sign = col("kind").replace_strict({"on": "+", "off": "-", "change": "~"})
    for who in ("healer", "target"):
        changed = (out.select("i", "party", "s", actor=who).join(held, on=["party", "actor"]).filter((col("t") - col("s")).abs() <= near)
                   .sort("i", "first", "order").group_by("i", maintain_order=True).agg((sign + col("spell").cast(pl.String)).str.join(" ").alias(f"{who}_auras")))
        out = out.join(changed, on="i", how="left", maintain_order="left").with_columns(col(f"{who}_auras").fill_null(""))
    return out


def listed_table(sec, title, spec, found):
    table = [[r["spell"], f"{r['s']:.2f}", r["target"], r["amount"], 100 * r["amount"] / r["max"] if r["max"] else None, r["over"], "crit" if r["crit"] else "", r["hp"],
              r["ap"], r["sp"], r["vers"], r["healer_auras"], "itself" if r["itself"] else r["target_auras"]] for r in found.iter_rows(named=True)]
    sec.table(f"{spec}: {title}", ["spell", "s", "target", "amount", "% of health", "over", "", "health % before", "attack power", "spell power", "versatility", "healer's auras", "target's auras"], table)


def copies(rows, copy, elsewhere=False):
    """Which heals a heal follows on the same target (Nature's Guardian), or with `elsewhere` on any other member (a beacon): the share of each spell's heals with `copy` within
    COPY_S after it, and the copy's amount of the heal's where no other heal of that target could have made it."""
    x = rows.select("i", "spell", "pet", "periodic", "amount", "over", "target", "s", group=lit(0, pl.Int64) if elsewhere else col("target")).with_columns(
        first=col("i").min().over("group"), second=col("s").floor().cast(pl.Int64))
    made, others = x.filter(col("spell") == copy), x.filter(col("spell") != copy)
    others = others.join(made.select("group").unique(), on="group", how="semi").cache()

    def beside(of):
        """The pairs of a heal of `others` and one of `of` in its group a second apart at most."""
        near = of.select("group", c="s", ci="i", camount="amount", ctarget="target", second=pl.concat_list(col("second") - 1, col("second"), col("second") + 1)).explode("second")
        return others.join(near, on=["group", "second"])
    after = beside(made).filter(col("c") - col("s") >= 0, col("c") - col("s") <= COPY_S, col("target") != col("ctarget") if elsewhere else lit(True))
    after = after.group_by("i").agg(followers=pl.len(), copied=col("camount").sort_by("ci").first())
    alone = beside(others).filter((col("c") - col("s")).abs() <= COPY_S).group_by("i").agg(here=pl.len())
    full = (col("amount") != 0) & (col("over") >= col("amount"))
    part = (col("over") != 0) & ~full
    followed = col("followers").is_not_null()
    single = followed & (col("here") == 1) & (lit(elsewhere) | (col("followers") == 1)) & (col("amount") != 0)
    share = when(single).then(100 * col("copied") / col("amount"))
    got = (others.join(after, on="i", how="left").join(alone, on="i", how="left").sort("first", "i").with_row_index("order")
           .group_by("spell", "pet", "periodic").agg(n=pl.len(), full=full.sum(), followed=followed.sum(), part=part.sum(), part_followed=(part & followed).sum(),
                                                     pairs=share.drop_nulls(), order=col("order").min())
           .with_columns(pairs_n=col("pairs").list.len(), p50=col("pairs").list.eval(at(pl.element(), .5)).list.first(),
                         p10=col("pairs").list.eval(at(pl.element(), .1)).list.first(), p90=col("pairs").list.eval(at(pl.element(), .9)).list.first())
           .sort(["n", "order"], descending=[True, False]))
    return got


def copies_table(sec, title, spells, found):
    sec.table(title, ["spell", "ability", "heals", "all overheal", "followed", "followed %", "part overheal", "of them followed", "single pairs", "% middle", "% 10", "% 90"],
              [[r["spell"], ("[pet] " if r["pet"] else "") + spells.name(r["spell"]) + (" (periodic)" if r["periodic"] else ""), r["n"], r["full"], r["followed"],
                100 * r["followed"] / r["n"], r["part"], r["part_followed"], r["pairs_n"], r["p50"], r["p10"], r["p90"]] for r in found.iter_rows(named=True)])


def shields(pieces, marks, spec_of):
    """(spec of the holder, shield, [the sums absorbed between the ends of the aura]) of `pieces` (party, actor, spell, t s, amount)."""
    by = ["party", "actor", "spell"]
    ends = (marks.filter(col("kind") == "off").sort("order", maintain_order=True).with_columns(end=col("t") + LINGER_S, n=pl.int_range(1, pl.len() + 1).over(by))
            .select(*by, "end", "n").sort("end", maintain_order=True))
    sums = (pieces.sort("t").join_asof(ends, left_on="t", right_on="end", by=by, strategy="backward", allow_exact_matches=False, check_sortedness=False)
            .group_by(*by, zero("n").alias("n")).agg(value=col("amount").sum()).filter(col("value") != 0)
            .join(spec_of, on=["party", "actor"]).group_by("spec", "spell").agg(values=col("value")))
    return sums


def by_shield(found):
    return {(spec, spell): values for spec, spell, values in found.iter_rows()} if found is not None else {}


def ref_shields(ref, rw):
    """{(spec of the holder, shield): [absorbed from application to removal]}."""
    marks = auras.log(ref, rw.lo, rw.hi).with_columns(party=lit(0, pl.Int64))
    ref.events("Healing", "Friendlies", rw.lo, rw.hi)
    spec_of = frames.log_actors(ref).filter("member").select(party=lit(0, pl.Int64), actor="actor", spec="spec")
    inside = col("ts").is_between(ref.zero_ms + int(round(rw.lo * 1000)), ref.zero_ms + int(round(rw.hi * 1000)))
    pieces = (frames.log_events(ref, "Healing", "Friendlies").filter(inside, col("type") == "absorbed")
              .select(party=lit(0, pl.Int64), actor="target", spell="ability", t=seconds(col("ts") - ref.zero_ms), amount=zero("amount"))
              .join(spec_of.select("party", "actor"), on=["party", "actor"], how="semi"))
    return shields(pieces, marks, spec_of)


def our_shields(wins):
    parties = [P for P, _ in wins]
    spec_of = pl.LazyFrame([(i, g, m["spec"]) for i, P in enumerate(parties) for g, m in P.members.items()], schema=dict(party=pl.Int64, actor=pl.Int64, spec=pl.String),
                           orient="row")
    window = pl.LazyFrame({"party": range(len(wins)), "lo": [float(w.lo) for _, w in wins], "hi": [float(w.hi) for _, w in wins]},
                          schema=dict(party=pl.Int64, lo=pl.Float64, hi=pl.Float64))
    part = col("absorbs").str.split(",")
    pieces = (frames.taken(parties, {i: (w.lo, w.hi) for i, (_, w) in enumerate(wins)}).join(window, on="party")
              .filter(col("t").cast(pl.Float64).is_between("lo", "hi")).with_columns(part=part).explode("part")
              .with_columns(found=col("part").str.extract_groups(r"^(\d+):(\d+)$"))
              .select(party="party", actor="guid", spell=col("found").struct.field("1").cast(pl.Int64), t=seconds(col("t")),
                      amount=col("found").struct.field("2").cast(pl.Int64)).drop_nulls("spell"))
    return shields(pieces, auras.ours(wins).rename({"guid": "actor"}), spec_of)


def our_marks(wins):
    return auras.ours(wins).rename({"guid": "actor"})


KEYS = ["spec", "spell", "pet", "periodic", "struck", "up"]


@functools.cache
def head(ctx):
    """(the section, the log's window, the keys compared)."""
    sec = MC.Section("heal-hits", "The single heals that are not critical and the shields by application, reference against ours")
    rw = ctx.win.ref(ctx.ref, ctx.parties)
    st = stretch.compared(ctx, sec, rw)
    sec.sources += [f"reference {ctx.ref.label} Healing/Friendlies, {rw.label}", f"ours {ctx.ours_label()}: heal_done, damage_taken.absorbs, {len(st.parties)} parties",
                    "a heal = restored + overheal + absorbed by a heal absorb; a minute = of the window; % of health = the median heal of the target's maximum health"]
    return sec, rw, st


def keyed(rows, times, marks, spells, by_struck, aura):
    """The heals of `spells`, repeated as their seconds are counted, with the key they are counted under."""
    if by_struck:
        part = ["party", "spec", "spell", "pet"]
        rows = rows.join(hitsizes.struck(rows.with_columns(t=col("s")), part, "target").select("i", "struck"), on="i", how="left")
    else:
        rows = rows.with_columns(struck=lit(0, pl.Int64))
    if spells:
        rows = rows.filter(col("spell").is_in(list(spells)))
    if aura:
        held = marks.filter(col("spell") == aura)
        rows = auras.stands(rows.with_columns(at=col("s") - BEFORE_S, actor=col("healer")), held, ["party", "actor"]).drop("at", "actor")
    else:
        rows = rows.with_columns(up=lit(None, pl.Boolean))
    return rows.with_columns(times=times).filter(col("times") > 0).with_columns(copy=pl.int_ranges(0, col("times"))).explode("copy")


def plan(ctx, spells=(), by_struck=False, aura=None, show=0, copy=None, elsewhere=False):
    sec, rw, st = head(ctx)
    wp = st.parties
    out = {}
    log_times = lit(1) if st.ends is None else pl.sum_horizontal([(col("s") <= end).cast(pl.Int64) for end in st.ends])
    log = ref_heals(ctx.ref, rw)
    held = None
    if aura:
        sec.sources.append(f"up / down: {ctx.spells.name(aura)} {aura} stands on the healer {BEFORE_S * 1000:g} ms before the heal")
    if aura or show:
        held = auras.log(ctx.ref, 0, rw.hi).with_columns(party=lit(0, pl.Int64))
    ref = keyed(log, log_times, held, spells, by_struck, aura)
    try:
        out["shields_log"] = ref_shields(ctx.ref, rw)
    except MC.Fail as e:
        sec.notes.append(f"no shields of the log: {e}")
    mine = our_heals(wp) if wp else None
    if copy:
        out["copies_log"] = copies(log, copy, elsewhere)
        out["copies_ours"] = copies(our_heals(wp) if mine is None else mine, copy, elsewhere)
    marks = our_marks(wp) if wp and (aura or show) else None
    if show:
        for spec in ctx.specs()[0]:
            out[f"listed {spec}"] = listed(log, held, spells, spec, show, NEAR_S)
            for i in range(len(wp)):
                out[f"listed {spec} {i}"] = listed(mine.filter(col("party") == i), marks, spells, spec, show, NEAR_S)
    ours = None if mine is None else keyed(mine, lit(1, pl.Int64), marks, spells, by_struck, aura)
    if wp:
        out["shields_ours"] = our_shields(wp)

    plain = col("amount").filter(~col("crit"))
    of_health = (100 * col("amount") / col("max")).filter(~col("crit"), col("max") != 0)
    columns = [*KEYS, "amount", "over", "crit", "max"]
    both = pl.concat([ref.select(*columns, side=lit(0)), *([] if ours is None else [ours.select(*columns, side=lit(1))])])
    out["cells"] = both.group_by(*KEYS, "side").agg(n=pl.len(), mid=at(plain, 0.5), share=at(of_health, 0.5), crits=col("crit").sum(), over=col("over").sum(),
                                                    total=col("amount").sum(), heals=plain.len(), **{f"q{i}": at(plain, q) for i, q in enumerate(TENTHS)})
    return out


def section(ctx, got, spells=(), by_struck=False, least=5, show=0, copy=None):
    sec, rw, st = head(ctx)
    wp = st.parties
    if copy:
        copies_table(sec, f"heals followed by {ctx.spells.name(copy)} {copy}: the log", ctx.spells, got["copies_log"])
        copies_table(sec, f"heals followed by {ctx.spells.name(copy)} {copy}: ours", ctx.spells, got["copies_ours"])
    if show:
        for spec in ctx.specs()[0]:
            listed_table(sec, "single heals of the log", spec, got[f"listed {spec}"])
            for i, (P, _) in enumerate(wp):
                listed_table(sec, f"single heals of {P.suffix}", spec, got[f"listed {spec} {i}"])
    osec = 0
    for _, w in wp:
        osec += (w.hi - w.lo) / 1000
    rs, os_ = by_shield(got.get("shields_log")), by_shield(got.get("shields_ours"))
    minutes = {"r": st.seconds(rw) / 60, "o": osec / 60 or 1}
    name = ctx.spells.name
    cells = {}
    for r in got["cells"].iter_rows(named=True):
        cells.setdefault(tuple(r[c] for c in KEYS), {})[r["side"]] = r
    none = dict(n=0, mid=None, share=None, crits=0, over=0, total=0, heals=0, **{f"q{i}": None for i in range(len(TENTHS))})

    def said(k):
        return (f", {k[4]} healed" if by_struck else "") + ("" if k[5] is None else ", up" if k[5] else ", down")
    keys = sorted(cells, key=str)
    for spec in ctx.specs()[0]:
        rows = []
        for k in (k for k in keys if k[0] == spec):
            r, o = (cells[k].get(side, none) for side in (0, 1))
            if max(r["n"], o["n"]) < least:
                continue
            label = ("[pet] " if k[2] else "") + name(k[1]) + (" (periodic)" if k[3] else "") + said(k)
            mids = [r["mid"], o["mid"]]
            over = [100 * x["over"] / max(1, x["total"]) if x["n"] else None for x in (r, o)]
            crit = [100 * x["crits"] / x["n"] if x["n"] else None for x in (r, o)]
            rows.append([k[1], label[:44], r["n"] / minutes["r"], o["n"] / minutes["o"], *mids, MC.ratio(mids[1], mids[0]) if all(mids) else None,
                         r["share"], o["share"], *crit, *over, r["total"] / minutes["r"] / 60 + o["total"] / minutes["o"] / 60])
        rows.sort(key=lambda x: -x[-1])
        if rows:
            sec.table(f"{spec}: heals", ["spell", "ability", "log /min", "ours /min", "log plain", "ours plain", "ratio", "log % of health", "ours % of health", "log crit %",
                                     "ours crit %", "log over %", "ours over %"], [x[:-1] for x in rows])
        if spells and rows:
            sec.table(f"{spec}: spread of the plain heals", ["spell", "ability", "side", "heals"] + [f"{q:.0%} below" for q in TENTHS],
                      [[k[1], name(k[1]) + said(k), side, x["heals"], *(x[f"q{i}"] for i in range(len(TENTHS)))]
                       for k in keys if k[0] == spec
                       for side, x in (("log", cells[k].get(0, none)), ("ours", cells[k].get(1, none)))])
        rows = []
        for k in sorted((k for k in {*rs, *os_} if k[0] == spec and (not spells or k[1] in spells)), key=str):
            r, o = rs.get(k, []), os_.get(k, [])
            if max(len(r), len(o)) >= least:
                q = [sorted(x)[min(int(p * len(x)), len(x) - 1)] if x else None for p in (0.5, 0.95) for x in (r, o)]
                rows.append([k[1], name(k[1])[:40], len(r) / (rw.hi - rw.lo) * 60, len(o) / minutes["o"], *q, MC.ratio(q[3], q[2]) if r and o else None])
        rows.sort(key=lambda x: -max(x[6] or 0, x[7] or 0))
        if rows:
            sec.table(f"{spec}: shields on it, absorbed by one application", ["spell", "shield", "log /min", "ours /min", "log middle", "ours middle", "log 95 % below",
                                                                         "ours 95 % below", "ratio"], rows)
    return sec
