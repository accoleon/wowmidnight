"""`buffs`: every buff each player holds, a log beside our keys.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import functools
from collections import defaultdict

import auras
import polars as pl
from polars import col, lit

MC = None


def longest(spells, held, keys):
    """Of the auras of each `keys` with one name, the one longest up (the first of them in a tie): `keys`, lname, n, up, spell, `first` the order of
    the name's first aura."""
    return (auras.named(held, spells).sort(*keys, "first").sort(*keys, "lname", "up", "first", descending=[False] * (len(keys) + 1) + [True, False])
            .group_by(*keys, "lname", maintain_order=True).agg(col("n").first(), col("up").first(), col("spell").first(), first=col("first").min())
            .sort(*keys, "first"))


def log_held(ref, spells, rw, actors):
    """(actor, buff name, applications, seconds up, spell) of the log's players `actors`."""
    by = ["actor", "spell"]
    marks = auras.log(ref, rw.lo, rw.hi).filter(col("actor").is_in(actors)).with_columns(lo=lit(float(rw.lo)), hi=lit(float(rw.hi))).cache()
    held = auras.spans(marks, by).join(auras.firsts(marks, by), on=by)
    return longest(spells, held, ["actor"]).select("actor", "lname", "n", "up", "spell")


def our_held(spells, wins):
    """(specialization, buff name, applications, [seconds up of each member holding it, in the order of the parties], the first one's spell)."""
    by = ["party", "guid", "spell"]
    members = pl.LazyFrame([(i, place, g, m["spec"], w.lo / 1000, w.hi / 1000) for i, (P, w) in enumerate(wins) for place, (g, m) in enumerate(P.members.items())],
                           schema=dict(party=pl.Int64, place=pl.Int64, guid=pl.Int64, spec=pl.String, lo=pl.Float64, hi=pl.Float64), orient="row")
    marks = auras.ours(wins).join(members, on=["party", "guid"]).cache()
    held = auras.spans(marks, by).join(auras.firsts(marks, by), on=by)
    return (longest(spells, held, ["party", "guid"]).join(members.select("party", "guid", "place", "spec"), on=["party", "guid"])
            .sort("party", "place", "first").group_by("spec", "lname", maintain_order=True).agg(col("n").sum(), col("up"), col("spell").first()))


@functools.cache
def head(ctx):
    """(the section, the log's window, our parties and theirs, {specialization: the logged player compared})."""
    sec = MC.Section("buffs", "Every buff each player holds: applications a minute and time up, reference against ours")
    rw = ctx.win.ref(ctx.ref, ctx.parties)
    wp = MC.window_parties(ctx)
    sec.sources += [f"reference {ctx.ref.label}: Buffs/Friendlies on the players, {rw.label}",
                    f"ours {ctx.ours_label()}: member_aura; {len(wp)} parties, {ctx.win.describe()}",
                    "the log names a buff that stands from before the fight only when it changes; up = share of the window; buffs of one name merge (the longest up counts); missing = the reference holds it and ours never does; "
                    "ours-only = the other way round; passive auras are in neither log"]
    return sec, rw, wp, {spec: ctx.ref_spec(spec)[:1] for spec in ctx.specs()[0]}


def plan(ctx):
    _, rw, wp, firsts = head(ctx)
    log = log_held(ctx.ref, ctx.spells, rw, [a for x in firsts.values() for a in x])
    return {"log": log, **({"ours": our_held(ctx.spells, wp)} if wp else {})}


def section(ctx, got):
    sec, rw, wp, firsts = head(ctx)
    both, ref_only, ours_only = ctx.specs()
    name = ctx.spells.name
    ra = defaultdict(dict)
    for a, k, n, up, spell in got["log"].iter_rows():
        ra[a][k] = n, up, spell
    ours = {(spec, k): (n, up, spell) for spec, k, n, up, spell in got["ours"].iter_rows()} if wp else {}
    rsec, osec = rw.hi - rw.lo, defaultdict(float)
    for P, w in wp:
        for m in P.members.values():
            osec[m["spec"]] += (w.hi - w.lo) / 1000
    held, lacks = defaultdict(list), 0
    for spec in both:
        refs = {}
        for a in firsts[spec]:
            refs = ra.get(a, {})
        mine = {k: v for (s, k), v in ours.items() if s == spec}
        rows = []
        for k in MC.by_name(set(refs) | set(mine)):
            rn, rup, rs = refs.get(k, (0, 0.0, None))
            on, ups, first = mine.get(k, (0, [], None))
            oup = sum(ups)
            s = rs or first
            r, o = rup / rsec, oup / osec[spec] if osec[spec] else None
            flag = "" if not ctx.ours else "missing" if k in refs and k not in mine else "ours-only" if k not in refs else ""
            lacks += flag == "missing"
            if flag:
                held[(flag, k)].append((spec, s, r if flag == "missing" else o))
            if ctx.ours and k in refs:
                sec.gap(f"{spec} buff {name(s)} up", r, o, f"{spec} buffs", "buffs")
            rows.append([s, name(s)[:40], rn / rsec * 60, on / osec[spec] * 60 if osec[spec] else None, r, o, MC.ratio(o, r) if r else None, flag])
        rows.sort(key=lambda r: -max(r[4], r[5] or 0))
        sec.table(f"{spec}: buffs held", ["spell", "buff", "ref a min", "ours a min", "ref up", "ours up", "ratio", "flag"], rows)
    if ctx.ours:
        for flag, title in (("missing", "Buffs the reference holds and ours never does"), ("ours-only", "Buffs only ours holds")):
            sec.table(title, ["spell", "buff", "players", "longest up", "who"],
                      sorted([[v[0][1], name(v[0][1])[:40], len(v), max(x[2] for x in v), " ".join(x[0].split("-")[1] for x in v)]
                              for (f, _), v in held.items() if f == flag], key=lambda r: (-r[2], -r[3])))
        sec.headline = {"buffs the reference holds and ours never does": lacks}
    if ref_only or ours_only:
        sec.notes.append(f"unmatched specs: reference only {ref_only or '-'}, ours only {ours_only or '-'}")
    return sec
