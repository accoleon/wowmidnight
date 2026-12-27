"""`tank-gather`'s tables of every gather, on the clock of its first blow, the logs beside ours.

A gather is gathers.py's. Per creature: the tank's first strike and the damage it has done there when the first other member strikes it.
Per gather: the seconds from the first blow to the stand (ours: the parties whose one chain makes the gather), the tank's lowest
health until STAND_AFTER_S past the stand, its casts by second from the stand and the defensives that stand LANDING_S after the stand
begins (a log: the `buffs` of its last damage event by then; ours: `member_aura`). The unit of every p is the log (theirs) and the key of one party
(ours), never a creature or a gather: a unit's creatures give their median, its gathers the share of them with a defensive up, and the rank-sum test
compares those; a share at one gather is one yes or no a unit, Fisher's exact test. With one log p can hardly fall under 0.1 (`--more-refs` adds logs).

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import math
from collections import Counter, defaultdict

import gathers

MC = None
LANDING_S = 1.0         # the defensives are read this long after the stand begins: the pack has arrived at the tank
STAND_AFTER_S = 5       # the seconds past the stand that the casts and the lowest health still cover
BUFF_AGE_S = 4          # a log's defensives are read from a damage event at most this long before the stand
CAST_SHARE = 0.25       # a spell is listed in a second when this share of our parties cast it then
CAST_SOURCES = ("rotation", "cooldown", "walk", "kick", "item", "chain")
ANY = "any of them"


def strikes(creatures, tank_hits, other_hits, zero):
    """[(entry, tank's first strike s, its damage there when another first strikes)] of [(key, entry)] from `zero`; the hits are
    [(s, key, amount)] in the order of s. None: the tank never struck it, or nobody else did."""
    mine, others = defaultdict(list), {}
    for t, key, amount in tank_hits:
        mine[key].append((t, amount))
    for t, key, _ in other_hits:
        others.setdefault(key, t)
    out = []
    for key, entry in creatures:
        got, other = mine.get(key), others.get(key)
        out.append((entry, got[0][0] - zero if got else None, None if other is None else sum(a for t, a in got or () if t <= other)))
    return out


def lowest(samples, lo, hi):
    """The lowest health % of [(s, %)] within lo..hi."""
    return min((h for t, h in samples if lo <= t <= hi and h is not None), default=None)


def log_gather(ref, book, g, tank, names):
    """One gather of one log: {creatures, length, low, casts [(s from the stand, spell)], up (names; None unknown)}."""
    zero, stand = g["first"], g["stand"]
    end = (stand if stand is not None else g["last"]) + STAND_AFTER_S
    damage = MC.ref_player_damage(ref, zero - 1, end + 25)
    hits = lambda actors: sorted((d[0], d[5], d[2]) for a in actors for d in damage.get(a, []))  # noqa: E731
    creatures = [(c[1], c[2]) for c in g["creatures"]]
    out = {"creatures": strikes(creatures, hits([tank]), hits([a for a in ref.players() if a != tank]), zero),
           "length": None if stand is None else stand - zero, "casts": [], "up": None}
    track = [(r[0], 100 * r[4] / r[5]) for r in ref.positions().get(f"{tank}.0", []) if r[5]]
    out["low"] = lowest(track, zero, end)
    if stand is None:
        return out
    out["casts"] = [(t - stand, s) for t, s, _, _ in MC.ref_player_casts(ref, zero - 1, end).get(tank, [])]
    latest, landed = {}, stand + LANDING_S
    for e in MC.ref_damage_events(ref, landed - BUFF_AGE_S, landed) + ref.events("DamageTaken", "Friendlies", landed - BUFF_AGE_S, landed):
        side = "sourceID" if e.get("sourceID") == tank else "targetID" if e.get("targetID") == tank else None
        if side and e.get("buffs") is not None:
            latest[side] = max(latest.get(side, e), e, key=lambda x: x["timestamp"])
    if latest:
        held = {int(x) for e in latest.values() for x in e["buffs"].split(".") if x}
        out["up"] = {names(s) for s in held}
    return out


def our_gather(P, got, names, auras):
    """The same of one party's gather."""
    tank, begin, stand = P.tank(), got["begin"], got["stand"]
    last = max(got["first"].values())
    end = (stand if stand is not None else last) + STAND_AFTER_S * 1000
    lo = min(got["first"].values()) - 1000
    hits = lambda guids: sorted((t / 1000, d, a) for g in guids for t, _, a, _, d, _ in MC.our_damage(P, g, lo, end + 25_000))  # noqa: E731
    creatures = [(c[1], c[2]) for _, held, _ in got["parts"] for c in held]
    out = {"creatures": strikes(creatures, hits([tank]), hits([g for g in P.members if g != tank]), begin / 1000),
           "length": None if stand is None else (stand - begin) / 1000, "casts": [], "up": None}
    if P.db.sampled:
        track = [(t, 100 * hp / most) for t, hp, most in P.db.q(
            "select t, hp, max_hp from member_sample where guid=? and run_id=? and t between ? and ? and max_hp>0", tank, P.run, begin, end)]
    else:
        track = [(t, 100 * d["hp"] / d["max_hp"]) for t, _, d in P.db.rows([tank], "damage", "taken", begin, end, P.run)
                 if d.get("max_hp") and d.get("hp") is not None]
    out["low"] = lowest(track, begin, end)
    if stand is None:
        return out
    out["casts"] = [((t - stand) / 1000, s) for t, s, _, _ in MC.dedupe_casts(MC.our_casts(P, tank, begin - 1000, end, CAST_SOURCES))
                    if isinstance(s, int)]
    if auras is not None:
        out["up"] = {names(spell) for spell, rows in auras.get(tank, {}).items()
                     if any(a <= stand / 1000 + LANDING_S <= b for a, b in MC.byplace.aura_up(rows))}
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
    auras = {P: MC.our_auras(P, P.last or 2 ** 62) if MC.aura_casters(P.db) else None for P in parties}
    logs = []
    for r in [ctx.ref, *ctx.more_refs]:
        other = book if r is ctx.ref else gathers.Book(r, [], book.gather_min)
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
    seen = Counter()
    for k, g in enumerate(book.log(), 1):
        at = g["place"], seen[g["place"]]
        seen[g["place"]] += 1
        theirs = [dict(log_gather(r, other, by[at], r.by_role("tank")[0], name), unit=r.label) for r, other, by in logs if at in by and r.by_role("tank")]
        got = [(P, book.ours(P).get(k)) for P in parties]
        ours = [dict(our_gather(P, x, name, auras[P]), alone=len(x["made"]) == 1 and not x["split"], unit=P) for P, x in got if x]
        paired = Counter(book.relation(k, x) for _, x in got)
        sec.notes.append(f"gather {k} at {g['place']}: " + ", ".join(f"{n} of {len(parties)} parties {how}" for how, n in paired.most_common()))
        alone = [x for x in ours if x["alone"]]
        for title, key, side in (("seconds from the first blow to the stand", "length", alone), ("tank's lowest health %", "low", ours)):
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
