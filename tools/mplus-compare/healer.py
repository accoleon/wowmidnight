"""`healer`: the party's damage taken and the healer's healing by the second from the stand, the roles healed, the casts on a target near full health
and, of ours, the projection the heal pick read against the damage that arrived.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import json

import frames
import polars as pl
from frames import seconds, zero
from polars import col, lit, when

MC = None
ROLES = ("tank", "healer", "dps")
PROJECTION = dict(target=pl.String, now_pct=pl.String, projected_pct=pl.String, loss_pct=pl.String, rate_loss_pct=pl.String, incoming=pl.String)
NUMBERS = ("now_pct", "projected_pct", "loss_pct", "rate_loss_pct")     # read as text: a whole number of the payload stays one


def bucket(s):
    """The whole second a time from the stand falls in."""
    return s.floor().cast(pl.Int64)


def number(name):
    return col(name).cast(pl.Float64).fill_null(0)


def proactive(casts):
    """(casts at 90% health or more, casts with a known target health) of the casts [rel, pct] in the 30 s from the stand."""
    known = casts.filter(col("rel").is_between(0, 30), col("pct").is_not_null())
    return known.select((col("pct") >= 90).sum(), pl.len())


def middle(values):
    """The median of a sorted list of numbers or of their texts."""
    n = len(values)
    return MC.med([json.loads(v) if isinstance(v, str) else v for v in values[(n - 1) // 2:n // 2 + 1]])


def log_plan(ctx, rw, healer, ticks):
    """The log's frames of `section`."""
    st, ref = rw.stand, ctx.ref
    players = ref.players()
    lo, hi = rw.begin - 2, st + 31
    S, window = ctx.sides(), MC.Win(lo, hi)
    for kind in ("DamageTaken", "Healing", "Casts"):
        ref.events(kind, "Friendlies", lo, hi)      # raises where no page covers the window
    dt, hl, cs = (frames.log_events(ref, kind, "Friendlies").filter(S.in_window(window)) for kind in ("DamageTaken", "Healing", "Casts"))
    dt, hl = dt.cache(), hl.cache()
    s = seconds(col("ts") - ref.zero_ms)
    who = when(col("resource_actor") == 2).then("target").when(col("resource_actor") == 1).then("source")
    health = (pl.concat([dt, hl, cs]).filter(zero("max_hp") != 0).select(actor=who, at=s, pct=lit(100.0) * col("hp") / col("max_hp"))
              .filter(col("actor").is_in(list(players))).sort("actor", "at", "pct"))
    heals = hl.filter(col("source") == healer, col("type").is_in(["heal", "absorbed"])).with_columns(sec=bucket(s - st), amount=zero("amount")).cache()
    roles = pl.LazyFrame([(a, p["role"]) for a, p in players.items()], schema=dict(target=pl.Int64, role=pl.String), orient="row")
    casts = (S.log_casts(window).filter(col("actor") == healer).select("target", rel=col("s") - st, before=col("s") - 0.001).sort("before")
             .join_asof(health.sort("at"), left_on="before", right_on="at", by_left="target", by_right="actor", check_sortedness=False)
             .select("rel", "pct"))
    return dict(
        ref_taken=dt.filter(col("type") == "damage", col("target").is_in(list(players)), ~col("ability").is_in(list(ticks)).fill_null(False))
        .group_by(sec=bucket(s - st)).agg((zero("amount") + zero("absorbed")).sum()),
        ref_heal=heals.group_by("sec").agg(col("amount").sum()),
        ref_targets=heals.filter(col("sec").is_between(0, 29)).join(roles, on="target").group_by("role").agg(col("amount").sum()),
        ref_proactive=proactive(casts))


def our_plan(ctx, wp, ticks):
    """Our frames of `section`: the seconds are buckets from each party's stand."""
    S = ctx.sides()
    parties, members = [], []
    for P, w in wp:
        i = S.number[P]
        parties.append((i, P.by_role("healer")[0], float((w.begin or w.stand - 20000) - 2000), float(w.stand + 31000), float(w.stand)))
        members += [(i, g, m["name"], m["role"] + " " + m["spec"]) for g, m in P.members.items()]
    at = pl.LazyFrame(parties, schema=dict(party=pl.Int64, healer=pl.Int64, lo=pl.Float64, hi=pl.Float64, stand=pl.Float64), orient="row")
    members = pl.LazyFrame(members, schema=dict(party=pl.Int64, guid=pl.Int64, name=pl.String, r=pl.String), orient="row")
    by_name = members.unique(["party", "name"], keep="last", maintain_order=True).drop("guid")
    wins = [(S.parties[i], MC.Win(lo, hi)) for i, _, lo, hi, _ in parties]
    within, sec = col("t").is_between("lo", "hi"), bucket(seconds(col("t") - col("stand")))
    taken = (S.read("taken", wins).join(at, on="party").filter(within).join(members.select("party", "guid", "r"), on=["party", "guid"])
             .with_columns(tick=col("spell").is_in(list(ticks)).fill_null(False), removed=zero("health_removed"), sec=sec).sort("party", "t", "guid", "id")
             .with_columns(a=when(col("tick")).then(0).when(zero("original") != 0).then("original").otherwise(zero("damage"))).cache())
    heals = (S.read("heals", wins).join(at, on="party").filter(within, col("guid") == col("healer")).with_columns(sec=sec, effective=zero("effective"))
             .join(by_name, left_on=["party", "target"], right_on=["party", "name"], how="left").sort("party", "t", "id").cache())
    # a member's full health: the last its damage rows name, else the first a heal on it names
    hurt = taken.filter(zero("max_hp") != 0).group_by("party", "r").agg(hit=col("max_hp").last())
    mended = heals.filter(col("r").is_not_null(), zero("target_max_hp") != 0).group_by("party", "r").agg(healed=col("target_max_hp").first())
    most = hurt.join(mended, on=["party", "r"], how="full", coalesce=True).select("party", "r", most=pl.coalesce("hit", "healed")).cache()

    def rows_of(feature, kind, fields):
        rows = frames.payload(S.parties, {feature: (kind,)}, fields, {i: (lo, hi) for i, _, lo, hi, _ in parties})
        return (rows.join(at, on="party").filter(within, col("guid") == col("healer"))
                .join(by_name, left_on=["party", "target"], right_on=["party", "name"], how="left").join(most, on=["party", "r"], how="left")
                .with_columns(rel=seconds(col("t") - col("stand"))))
    verified = rows_of("rotation", "cast_verified", dict(target=pl.String, hp_from=pl.Float64)).select(
        "rel", pct=when(col("most").is_not_null()).then(lit(100.0) * col("hp_from") / col("most")))
    picks = (rows_of("heal", "cast", PROJECTION).filter(col("r").is_not_null(), col("rel") <= 30).sort("party", "t", "id")
             .with_columns(most=col("most").fill_null(1), phase=when(col("rel") < 0).then(lit("gather")).otherwise(lit("stand")))
             .with_row_index("pick").cache())
    came = (picks.select("pick", "party", "r", at="t").join(taken.select("party", "r", "t", "a", "removed"), on=["party", "r"])
            .filter(col("t") >= col("at"), col("t") < col("at") + 2500).group_by("pick").agg(col("a", "removed").sum()))
    ordered = lambda n: col(n).sort_by(col(n).cast(pl.Float64)).drop_nulls()  # noqa: E731
    projected = (picks.join(came, on="pick", how="left")
                 .with_columns(actual=lit(100) * zero("a") / col("most"), gone=lit(100) * zero("removed") / col("most"))
                 .group_by("r", "phase").agg(picks=pl.len(), **{n: ordered(n) for n in NUMBERS}, actual=col("actual").sort(), gone=col("gone").sort(),
                                             nothing=(number("projected_pct") < 1).sum(), swing=col("incoming").str.contains("swing", literal=True).fill_null(False).sum())
                 .sort("r", "phase"))
    return dict(
        our_taken=taken.filter(~col("tick")).group_by("party", "sec").agg(col("a").sum()),
        our_heal=heals.group_by("party", "sec").agg(col("effective").sum()),
        our_targets=heals.filter(col("r").is_not_null(), col("sec").is_between(0, 29)).group_by(role=col("r").str.split(" ").list.first())
        .agg(col("effective").sum()),
        our_proactive=proactive(verified),
        our_projection=projected)


def windows(ctx):
    """(the log's healers, the log's window, our parties with a healer, the pools' tick spells)."""
    ctx.win = ctx.win.stand_kind()
    hs = ctx.ref.by_role("healer")
    rw = ctx.win.ref(ctx.ref, ctx.parties)
    wp = [(P, w) for P, w in MC.window_parties(ctx) if P.by_role("healer")]
    return hs, rw, wp, {k["pool"]["tick"] for k in MC.SPEC_KIT.values() if k.get("pool")}


def plan(ctx):
    hs, rw, wp, ticks = windows(ctx)
    return {**(log_plan(ctx, rw, hs[0], ticks) if hs else {}), **(our_plan(ctx, wp, ticks) if wp else {})}


def section(ctx, got):
    sec = MC.Section("healer", "Healer: per-second timeline, heal targets, proactive casts, the projection against actual damage")
    hs, rw, wp, ticks = windows(ctx)
    st = rw.stand
    players = ctx.ref.players()
    sec.sources += [f"reference {ctx.ref.label} healer {players[hs[0]]['spec'] if hs else '-'}: DamageTaken/Friendlies, Healing/Friendlies, "
                    f"Casts/Friendlies {rw.begin - 2:g}-{st + 31:g} s ({rw.label})",
                    f"ours {ctx.ours_label()}: the healer's Combat.heal.cast (the projection the heal pick read), Combat.heal.done, "
                    f"Combat.rotation.cast_verified, the members' Combat.damage.taken; {len(wp)} parties, gather begin - 2 s to stand + 31 s",
                    "projection check: the pick's numbers against the target's damage in the next 2.5 s (`original`, pool ticks out) "
                    "and the health removed (pool ticks in), % of max health; taken = amount + absorbed, pool ticks out"]
    pairs = lambda name: {key: v for key, v in got[name].iter_rows()} if name in got else {}  # noqa: E731
    ref_taken, ref_heal, ref_tgt = (pairs(n) for n in ("ref_taken", "ref_heal", "ref_targets"))
    o_tgt = pairs("our_targets")
    rp, op = (got[n].row(0) if n in got else (0, 0) for n in ("ref_proactive", "our_proactive"))
    seconds_of = range(-25, 32)
    by_party = {n: {(party, s): v for party, s, v in got[n].iter_rows()} if n in got else {} for n in ("our_taken", "our_heal")}
    numbers = [ctx.sides().number[P] for P, _ in wp]
    ours_taken, ours_heal = ({s: [by_party[n].get((i, s), 0) for i in numbers] for s in seconds_of} for n in ("our_taken", "our_heal"))
    prow = [[r, phase, n, middle(now), middle(to), middle(loss), middle(rate), middle(actual), middle(gone), nothing, swing]
            for r, phase, n, now, to, loss, rate, actual, gone, nothing, swing in (got["our_projection"].iter_rows() if "our_projection" in got else ())]
    tl = []
    for s in range(-6, 30, 2):
        rt = (ref_taken.get(s, 0) + ref_taken.get(s + 1, 0)) / 2 if hs else None
        rh = (ref_heal.get(s, 0) + ref_heal.get(s + 1, 0)) / 2 if hs else None
        tl.append([f"{s:+d}..{s + 2:+d}", rt, rh, MC.med([(a + b) / 2 for a, b in zip(ours_taken[s], ours_taken[s + 1])]),
                   MC.med([(a + b) / 2 for a, b in zip(ours_heal[s], ours_heal[s + 1])])])
    sec.table("Per-second timeline from the stand (2-s means; ours median over the parties)",
              ["s from stand", "ref party taken /s", "ref healer effective /s", "ours party taken /s", "ours healer effective /s"], tl)
    rt_ = sum(ref_tgt.values()) if hs else 0
    ot_ = sum(o_tgt.values())
    sec.table("Heal targets, stand 0-30 s: share of the healer's effective healing by target role", ["role", "reference", "ours"],
              [[r, MC.ratio(ref_tgt.get(r, 0), rt_) if hs else None, MC.ratio(o_tgt.get(r, 0), ot_)] for r in ROLES])
    sec.table("Casts on a target at 90% health or more (proactive), stand 0-30 s", ["side", "proactive", "casts with a known target health",
              "share"], [["reference", rp[0], rp[1], MC.ratio(rp[0], rp[1])], ["ours", op[0], op[1], MC.ratio(op[0], op[1])]])
    if prow:
        sec.table("Ours: projection at the heal pick against the damage that arrived (medians, % of max health)",
                  ["target", "phase", "picks", "now %", "projected %", "predicted loss %", "rate loss %", "actual original %",
                   "actual removed %", "projected 0", "swing term"], prow, "Combat.heal.cast against Combat.damage.taken in the next 2.5 s")
    tank_stand = next((r for r in prow if r[0].startswith("tank") and r[1] == "stand"), None)
    if tank_stand:
        sec.headline = {"tank picks at the stand": tank_stand[2], "predicted loss %": tank_stand[5], "actual original %": tank_stand[7],
                        "actual removed %": tank_stand[8], "projected 0": tank_stand[9]}
    sec.headline.update({"proactive share ref": MC.ratio(rp[0], rp[1]), "proactive share ours": MC.ratio(op[0], op[1])})
    return sec
