"""`survival`: the tank's damage taken, avoidance, absorbs, deferred-damage pool and healing received, a log beside our keys.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
from collections import Counter

import frames
import polars as pl
import stretch
from frames import zero
from polars import col, lit, when

MC = None
HIT = ["spec", "name"]


def named(column, name):
    """`name` of each id of a column, asked once an id."""
    def look(ids):
        found = ids.unique().to_list()
        return ids.replace_strict(found, [name(i) for i in found], return_dtype=pl.String) if found else ids.cast(pl.String)
    return col(column).map_batches(look, return_dtype=pl.String, is_elementwise=True)


def summed(rows, values):
    """A row a (spec, ability): each of `values` a member, added up in the order of the rows."""
    return rows.group_by(HIT, maintain_order=True).agg((v / col("of")).cum_sum().last().alias(f"v{i}") for i, v in enumerate(values))


def ref_taken(ref, spells, events):
    """[hits, unmitigated, before absorbs, absorbed, taken] a player of each (spec, ability), of the DamageTaken events (a frame) on the members
    from what is no member or pet of theirs."""
    players, own, abilities = ref.players(), ref.owner(), ref.master()[1]
    count = Counter(p["spec"] for p in players.values())
    hits = events.filter(col("type") == "damage", col("target").is_in(list(players)), ~col("source").is_in([*players, *own]).fill_null(False),
                         ~col("hit_type").is_in(list(MC.AVOID_WCL)).fill_null(False), ~col("ability").is_in(list(MC.REDIRECTS)).fill_null(False))
    who = pl.LazyFrame([(a, p["spec"], count[p["spec"]]) for a, p in players.items()], schema=dict(target=pl.Int64, spec=pl.String, of=pl.Int64), orient="row")
    absorbed = zero("absorbed")
    name = named("ability", lambda s: "Melee" if s == 1 else abilities.get(s) or spells.name(s))
    return summed(hits.join(who, on="target", maintain_order="left").with_columns(name=name),
                  [lit(1), zero("unmitigated"), zero("amount") + absorbed + zero("blocked"), absorbed, zero("amount")])


def our_taken(spells, parties, events):
    """[hits, before absorbs, absorbed, taken] a member of the specialization of each (spec, ability), of the rows (`events`: frames.taken) with a
    creature as their source in each party's window. `parties`: [(party number, party, its window)]."""
    count = Counter(m["spec"] for _, P, _ in parties for m in P.members.values())
    who = pl.LazyFrame([(i, g, m["spec"], count[m["spec"]], float(w.lo), float(w.hi), at) for at, (i, P, w) in enumerate(parties) for g, m in P.members.items()],
                       schema=dict(party=pl.Int64, guid=pl.Int64, spec=pl.String, of=pl.Int64, lo=pl.Float64, hi=pl.Float64, at=pl.Int64), orient="row")
    hits = (events.join(who, on=["party", "guid"]).filter(col("t").is_between("lo", "hi"), zero("source_entry") != 0,
                                                          ~col("outcome").is_in(list(MC.NO_HIT_OURS)).fill_null(False),
                                                          ~col("spell").is_in(list(MC.REDIRECTS)).fill_null(False))
            .sort("at", "t", "guid", "id").with_columns(name=named("spell", lambda s: spells.name(s or 0))))
    return summed(hits, [lit(1), zero("original"), zero("absorbed"), zero("health_removed")])


def taken_table(ctx, sec, rw, got, parties):
    """The damage each member takes from each enemy ability in the window."""
    ref, ours = ({(spec, name): v for spec, name, *v in got[n].iter_rows()} for n in ("ref_taken", "our_taken"))
    roles = {p["spec"]: p["role"] for p in ctx.ref.players().values()}
    roles.update({m["spec"]: m["role"] for P, _ in parties for m in P.members.values()})
    rows = []
    for spec in sorted(roles, key=lambda s: (MC.ROLE_ORDER[roles[s]], s)):
        held = any(m["spec"] == spec for P, _ in parties for m in P.members.values())
        keys = sorted(MC.by_name({k for k in set(ref) | set(ours) if k[0] == spec}), key=lambda k: -(ref.get(k, [0] * 5)[2] + ours.get(k, [0] * 4)[1]))
        for k in [None, *keys] if keys else []:
            a = [sum(ref[x][i] for x in keys if x in ref) for i in range(5)] if k is None else ref.get(k, [0] * 5)
            b = [sum(ours[x][i] for x in keys if x in ours) for i in range(4)] if k is None else ours.get(k, [0] * 4)
            rows.append([spec, "all" if k is None else k[1][:40], *a, *(b if held else [None] * 4)])
    ours_s = MC.med([(w.hi - w.lo) / 1000 for _, w in parties])
    sec.table(f"Damage taken in the window by member and enemy ability, a member (reference {rw.hi - rw.lo:g} s; ours {MC.cell(ours_s)} s, "
              f"{len(parties)} parties)",
              ["member", "ability", "ref hits", "ref unmitigated", "ref before absorbs", "ref absorbed", "ref taken",
               "ours hits", "ours before absorbs", "ours absorbed", "ours taken"], rows,
              "hits = the hits that land (no miss, dodge, parry or immune); unmitigated = the log's amount ahead of armor and every reduction, "
              "which ours does not record; before absorbs = after armor and damage-taken modifiers (log amount + absorbed + blocked, ours "
              "`original`); taken = health removed; absorbed holds what Stagger takes; a death does not cut the window; damage redirected from an ally (Blessing of Sacrifice) is left out")


def total_by(frame, value, *by):
    return frame.group_by(*by, maintain_order=True).agg(value.sum())


def window(ctx, sec):
    """(the tank, its specialization, the log's window, the compared parties, those of them with the specialization's tank); None without a tank in
    the log. `sec` takes the source lines of the compared keys."""
    ctx.win = ctx.win.stand_kind()
    tanks = ctx.ref.by_role("tank")
    if not tanks:
        return None
    spec = ctx.ref.players()[tanks[0]]["spec"]
    rw = ctx.win.ref(ctx.ref, ctx.parties)
    counted = stretch.compared(ctx, sec, rw).parties
    return tanks[0], spec, rw, counted, [(P, w) for P, w in counted if P.tank() and P.members[P.tank()]["spec"] == spec]


def pool_of(spec):
    return MC.SPEC_KIT.get(MC.SPEC_ID.get(spec), {}).get("pool")


def ref_plan(ctx, T, pool, rw):
    """The log's frames of `section`."""
    ctx.ref.events("DamageTaken", "Friendlies", rw.lo, rw.hi)     # raises where no page covers the window
    ctx.ref.events("Healing", "Friendlies", rw.lo, rw.hi)
    S = ctx.sides()
    dt = frames.log_events(ctx.ref, "DamageTaken", "Friendlies").filter(S.in_window(rw)).cache()
    heal = frames.log_events(ctx.ref, "Healing", "Friendlies").filter(S.in_window(rw))
    mine = dt.filter(col("target") == T, col("type") == "damage")
    avoided = col("hit_type").is_in(list(MC.AVOID_WCL)).fill_null(False)
    swing = col("ability").eq_missing(1)
    own = (col("source") == T).fill_null(False)
    ticking = own | (col("ability") == pool["tick"]).fill_null(False) if pool else own
    amount, full = zero("amount") + zero("overkill"), zero("amount") + zero("absorbed")
    landed = mine.filter(~avoided)
    return dict(
        ref_one=mine.select(swings_avoided=(avoided & swing).sum(), taken=when(~avoided).then(amount).otherwise(0).sum(), swings=(swing & (avoided | ~ticking)).sum()),
        ref_ticked=landed.filter(ticking).select(tick=amount.sum(), tick_full=full.sum()),
        ref_sources=total_by(landed.filter(~ticking), full, "source", "ability"),
        ref_healed=heal.filter(col("target") == T, col("type").is_in(["absorbed", "heal"])).group_by("type", "ability", maintain_order=True).agg(zero("amount").sum()),
        ref_pool=dt.filter(col("target") == T, col("ability") == (pool["tick"] if pool else -1), col("type") == "damage")
        .select(first=zero("amount").first(), last=zero("amount").last(), n=pl.len()),
        ref_taken=ref_taken(ctx.ref, ctx.spells, dt))


def our_plan(ctx, pool, counted, wp):
    """Our frames of `section`."""
    S = ctx.sides()
    taken = S.read("taken", counted)
    spans = {S.number[P]: (w.lo, w.hi) for P, w in wp}
    held = pl.LazyFrame([(S.number[P], P.tank(), float(w.lo), float(w.hi), float(max(w.lo, P.start)), P.name_of(P.tank()), at) for at, (P, w) in enumerate(wp)],
                        schema=dict(party=pl.Int64, guid=pl.Int64, lo=pl.Float64, hi=pl.Float64, after=pl.Float64, tname=pl.String, at=pl.Int64), orient="row")
    out = dict(our_taken=our_taken(ctx.spells, [(S.number[P], P, w) for P, w in counted], taken))
    if not wp:
        return out
    died = (frames.payload(S.parties, {"death": ("died",)}, {"cause": pl.String}, spans).join(held, on=["party", "guid"])
            .filter(col("t") >= col("after")).group_by("party").agg(death=col("t").min()))
    # each window is cut at the tank's death
    bounds = (held.join(died, on="party", how="left")
              .with_columns(end=when((col("death") != 0) & (col("death") <= col("hi"))).then("death").otherwise("hi"))
              .cache())
    alive = bounds.filter((col("end") - col("lo")) / 1000 > 0)
    within = col("t").is_between("lo", "end")
    rows = taken.join(alive, on=["party", "guid"]).filter(within).cache()
    avoid = col("outcome").is_in(list(MC.AVOID_OURS)).fill_null(False)
    melee = (col("spell") == 0).fill_null(False)
    hit = rows.filter(~avoid)
    ticks = (col("spell") == pool["tick"]).fill_null(False) & (zero("source_entry") == 0) if pool else lit(False)
    direct = hit.filter(~ticks)
    absorbs = (hit.select(part=col("absorbs").str.split(",")).explode("part").filter(col("part").str.contains(":", literal=True))
               .select(part=col("part").str.split(":"))
               .select(spell=col("part").list.get(0).str.strip_chars().cast(pl.Int64), amount=col("part").list.get(1).str.strip_chars().cast(pl.Int64))
               .filter(col("spell") != (pool["absorb"] if pool else -1)))
    source = when(col("source").fill_null("") == "").then(lit("?")).otherwise("source")
    out.update(
        our_bounds=bounds.sort("at").select("lo", "hi", "death", "end"),
        our_health=hit.select(taken=zero("health_removed").sum()),
        our_avoided=rows.filter(avoid, melee).select(swings=pl.len(), swings_avoided=pl.len()),
        our_absorbs=total_by(absorbs, col("amount"), "spell"),
        our_ticked=hit.filter(ticks).select(tick=zero("health_removed").sum()),
        our_came=direct.select(incoming=zero("original").sum(), pool_in=when(col("death").is_null() | (col("t") < col("death"))).then(zero("staggered")).otherwise(0).sum(),
                               swings=melee.sum(), landed=melee.sum(), behind=(melee & (col("front") == False).fill_null(False)).sum()),  # noqa: E712
        our_sources=total_by(direct.with_columns(source=source, spell=zero("spell")), zero("original"), "source", "spell"),
        our_heals=total_by(S.read("heals", counted).join(alive.drop("guid"), on="party").filter(within, col("target") == col("tname"))
                           .with_columns(spell=zero("spell")), zero("effective"), "spell"))
    if pool:
        cleared = frames.payload(S.parties, {"damage": ("stagger_cleared",)}, {"spell": pl.Int64, "amount": pl.Int64}, spans)
        out["our_cleared"] = cleared.join(alive, on=["party", "guid"]).filter(within, zero("spell") != 0).select(cleared=zero("amount").sum())
    return out


def plan(ctx):
    found = window(ctx, MC.Section("survival", ""))
    if not found:
        return {}
    T, spec, rw, counted, wp = found
    pool = pool_of(spec)
    return {**ref_plan(ctx, T, pool, rw), **our_plan(ctx, pool, counted, wp)}


def added(counter, rows, key):
    """Adds the (group, sum) rows of a frame to `counter` under `key(group)`."""
    for *group, total in rows.iter_rows():
        counter[key(*group)] += total


def section(ctx, got):
    sec = MC.Section("survival", "Tank survival: damage taken, avoidance, absorbs, the deferred-damage pool, healing received")
    found = window(ctx, sec)
    if not found:
        sec.notes.append("the reference has no tank")
        return sec
    T, spec, rw, counted, wp = found
    pool = pool_of(spec)
    sec.sources += [f"reference {ctx.ref.label} {spec} (actor {T}): DamageTaken/Friendlies and Healing/Friendlies events, {rw.label}",
                    f"ours {ctx.ours_label()}: the {spec} tank's Combat.damage.taken and Combat.damage.stagger_cleared, the members' "
                    f"Combat.heal.done on the tank; {len(wp)} parties, {ctx.win.describe()}, cut at the tank's death; rates per alive "
                    "second pooled over the parties",
                    "units: after armor and damage-taken modifiers, before absorbs (Warcraft Logs amount + absorbed, ours `original`); "
                    + (f"pool = {pool['name']} (absorb {pool['absorb']}, tick {pool['tick']}); the reference's cleared amount = absorbed "
                       "into the pool - ticks - the pool's change (pool = tick x " + str(pool["tick_share"]) + "), ours the "
                       "stagger_cleared rows of a spell" if pool else "no deferred-damage pool for this spec")]
    dur = rw.hi - rw.lo
    actors, abil = ctx.ref.master()
    nm = lambda aid: actors.get(aid, {}).get("name", f"actor {aid}")
    an = lambda s: "Melee" if s == 1 else abil.get(s) or ctx.spells.name(s)
    R, src_rows, heal_by, absorb_by = Counter(), Counter(), Counter(), Counter()
    R.update(got["ref_one"].row(0, named=True))
    R.update(got["ref_ticked"].row(0, named=True))
    R["incoming"] = got["ref_sources"].get_column("amount").sum()
    added(src_rows, got["ref_sources"], lambda source, ability: (nm(source), an(ability)))
    for kind, ability, total in got["ref_healed"].iter_rows():
        if kind == "heal":
            R["heal"] += total
            heal_by[an(ability)] += total
        elif pool and ability == pool["absorb"]:
            R["pool_in"] += total
        else:
            absorb_by[an(ability)] += total
    ref_v = {"taken": R["taken"] / dur, "incoming": R["incoming"] / dur, "heal": R["heal"] / dur, "swings_s": R["swings"] / dur,
             "avoided_share": MC.ratio(R["swings_avoided"], R["swings"]), "absorbs_other": sum(absorb_by.values()) / dur}
    if pool:
        first, last, n = got["ref_pool"].row(0)
        p0 = first * pool["tick_share"] if n else 0
        p1 = last * pool["tick_share"] if n else 0
        cleared = R["pool_in"] - R["tick_full"] - (p1 - p0)
        ref_v.update({"tick": R["tick"] / dur, "pool_in": R["pool_in"] / dur, "cleared": cleared / dur,
                      "cleared_share": MC.ratio(cleared, R["pool_in"])})
        ref_v["eff_loss"] = (R["taken"] - R["tick"] + R["pool_in"] - cleared - R["heal"]) / dur
    else:
        ref_v["eff_loss"] = (R["taken"] - R["heal"]) / dur

    O, o_heal_by, o_absorb_by, o_src = Counter(), Counter(), Counter(), Counter()
    secs, deaths = 0.0, []
    if wp:
        for (P, w), (lo, hi, death, end) in zip(wp, got["our_bounds"].iter_rows()):
            if death and death <= hi:
                deaths.append((death - w.stand) / 1000)
            alive = (end - lo) / 1000
            if alive > 0:
                secs += alive
        for name in ("our_health", "our_avoided", "our_ticked", "our_came", *(["our_cleared"] if pool else [])):
            O.update(got[name].row(0, named=True))
        added(o_absorb_by, got["our_absorbs"], ctx.spells.name)
        added(o_src, got["our_sources"], lambda source, spell: (source, ctx.spells.name(spell)))
        added(o_heal_by, got["our_heals"], ctx.spells.name)
        O["heal"] = got["our_heals"].get_column("effective").sum()
    ours_v = {}
    if secs:
        ours_v = {"taken": O["taken"] / secs, "incoming": O["incoming"] / secs, "heal": O["heal"] / secs,
                  "swings_s": O["swings"] / secs, "avoided_share": MC.ratio(O["swings_avoided"], O["swings"]),
                  "absorbs_other": sum(o_absorb_by.values()) / secs}
        if pool:
            ours_v.update({"tick": O["tick"] / secs, "pool_in": O["pool_in"] / secs, "cleared": O["cleared"] / secs,
                           "cleared_share": MC.ratio(O["cleared"], O["pool_in"])})
            ours_v["eff_loss"] = (O["taken"] - O["tick"] + O["pool_in"] - O["cleared"] - O["heal"]) / secs
        else:
            ours_v["eff_loss"] = (O["taken"] - O["heal"]) / secs
    labels = [("eff_loss", "effective health loss /s (health lost + pool growth - healing)", False),
              ("taken", "health removed /s (pool ticks included)", False), ("incoming", "incoming after mitigation /s", False),
              ("heal", "healing received /s (effective)", True), ("absorbs_other", "absorbs other than the pool /s", True),
              ("swings_s", "melee swings per s", False), ("avoided_share", "share of swings avoided", True)]
    if pool:
        labels[2:2] = [("tick", f"{pool['name']} ticks /s", False), ("pool_in", f"absorbed into {pool['name']} /s", False),
                       ("cleared", f"{pool['name']} cleared /s", True), ("cleared_share", f"{pool['name']} cleared share", True)]
    sec.table(f"{spec}: per second of the window (reference {dur:g} s; ours {secs:.0f} tank-alive s over {len(wp)} parties)",
              ["term", "reference", "ours", "ratio"], [[lab, ref_v.get(k), ours_v.get(k), MC.ratio(ours_v.get(k), ref_v.get(k))]
                                                       for k, lab, _ in labels])
    for k, lab, hib in labels:
        sec.gap(f"tank {lab}", ref_v.get(k), ours_v.get(k), "survival rate", f"survival: {rw.label}", hib)
    sec.headline = {"effective loss ref /s": ref_v["eff_loss"], "effective loss ours /s": ours_v.get("eff_loss")}
    if pool:
        sec.headline.update({"cleared share ref": ref_v["cleared_share"], "cleared share ours": ours_v.get("cleared_share")})
    if O["landed"]:
        sec.notes.append(f"ours: {O['behind']} of {O['landed']} landed swings came from behind the tank (`front` false)")
    if deaths:
        sec.notes.append(f"ours: the tank dies in {len(deaths)} of {len(wp)} windows, {min(deaths):.1f}-{max(deaths):.1f} s after the stand")
    sd = secs or 1
    sec.table("Healing received by spell, per second", ["spell", "reference", "ours"],
              [[k, heal_by.get(k, 0) / dur, o_heal_by.get(k, 0) / sd] for k in sorted(MC.by_name(set(heal_by) | set(o_heal_by)),
               key=lambda k: -(heal_by.get(k, 0) / dur + o_heal_by.get(k, 0) / sd))][:15])
    sec.table("Absorbs other than the pool, per second", ["spell", "reference", "ours"],
              [[k, absorb_by.get(k, 0) / dur, o_absorb_by.get(k, 0) / sd] for k in sorted(MC.by_name(set(absorb_by) | set(o_absorb_by)),
               key=lambda k: -(absorb_by.get(k, 0) / dur + o_absorb_by.get(k, 0) / sd))][:10])
    taken_table(ctx, sec, rw, got, counted)
    sec.table("Incoming damage by source creature and ability, per second", ["source | ability", "reference", "ours"],
              [[f"{a} | {b}", src_rows.get((a, b), 0) / dur, o_src.get((a, b), 0) / sd]
               for a, b in sorted(MC.by_name(set(src_rows) | set(o_src)), key=lambda k: -(src_rows.get(k, 0) / dur + o_src.get(k, 0) / sd))][:15])
    return sec
