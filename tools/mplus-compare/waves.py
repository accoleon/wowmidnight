"""The waves of one summoned creature, each key beside the log its route was read from: how long its creatures live, who strikes them how soon and
with what, what every member presses meanwhile, and the health the wave costs each member. A wave begins with the summoner's finished cast."""
from collections import Counter, defaultdict

import frames
import polars as pl
import timeline
import topped
from frames import seconds
from polars import col, lit, when

MC = None
APART_S = 3          # creatures struck first within this long after the cast belong to its wave
SPAN_S = 20          # a wave's creatures are read this long
BLOW = dict(side=pl.Int64, t=pl.Float64, member=pl.Int64, creature=pl.String, spell=pl.Int64, amount=pl.Int64, n=pl.Int64)
WAVE = ["side", "wave"]
MEMBER = ["side", "wave", "member"]


def read_log(selector, layout_path, cache_dir):
    return dict(topped.read_log(selector, layout_path, cache_dir), cache=cache_dir)


def read_key(path, run, instance, layout_path, label):
    side = topped.read_key(path, run, instance, layout_path, label)
    P = next(p for p in MC.Ours(str(path)).parties() if p.run == run and p.instance == instance)
    return dict(side, party=(str(path), P.run, P.group, P.start, P.level, P.instance, P.members))


def blows_of(sides, entry):
    """The members' hits on creatures of `entry` on every side, `n` their place in the order of their side."""
    out, ours, opened = [], [], {}
    for i, side in enumerate(sides):
        if side["log"]:
            r = MC.resolve_ref(side["label"], MC.WclCache(side["cache"]))
            out.append(MC.sides.of(r, ()).log_blows(None).filter(col("actor").is_in(list(r.players())), col("entry") == entry)
                       .select(side=lit(i), t="s", member="actor", creature=pl.format("{}.{}", col("creature") // 1000, col("creature") % 1000), spell="spell", amount="amount")
                       .sort("t", "member", "creature", "spell", "amount").with_columns(n=pl.int_range(pl.len())))
        else:
            path, *key, members = side["party"]
            Q = MC.Party(opened.get(path) or opened.setdefault(path, MC.Ours(path)), *key)
            Q.members = members
            ours.append((i, Q, side["end"]))
    if ours:
        parties = [P for _, P, _ in ours]
        spans = {n: (P.start, P.start + int(end * 1000)) for n, (_, P, end) in enumerate(ours)}
        at = pl.LazyFrame([(n, i, int(P.start)) for n, (i, P, _) in enumerate(ours)], schema=dict(party=pl.Int64, side=pl.Int64, start=pl.Int64), orient="row")
        out.append(frames.hits(parties, spans).filter(col("entry") == entry).join(at, on="party").sort("side", "t", "guid", "id")
                   .select("side", t=seconds(col("t") - col("start")), member="guid", creature=col("target").fill_null(""), spell="own_spell", amount="amount",
                           n=pl.int_range(pl.len()).over("side")))
    return pl.concat([x.select(col(c).cast(kind) for c, kind in BLOW.items()) for x in out]) if out else pl.LazyFrame(schema=BLOW)


def table(parts, shape):
    """One frame of [(the values of a row's first columns, the rows of the others)], `n` the row's place among them."""
    every = [pl.LazyFrame(rows, schema=list(shape)[len(head):], orient="row", strict=False).select(
        *[lit(v, shape[c]).alias(c) for c, v in zip(shape, head)], *[col(c).cast(kind, strict=False) for c, kind in list(shape.items())[len(head):]])
        .with_columns(n=pl.int_range(pl.len())) for head, rows in parts if rows]
    return pl.concat(every) if every else pl.LazyFrame(schema={**shape, "n": pl.Int64})


def plan(sides, entry, summons, burns):
    """{waves, members, damage, presses}: the finished rows of the waves of every side, `side` its number among `sides`."""
    member = dict(side=pl.Int64, member=pl.Int64)
    casts = table([((i,), [(t, begun, spell) for t, begun, spell, _, _ in side["enemy"]]) for i, side in enumerate(sides)],
                  dict(side=pl.Int64, t=pl.Float64, begun=pl.Boolean, spell=pl.Int64))
    taken = table([((i,), side["taken"]) for i, side in enumerate(sides)], dict(**{"side": pl.Int64}, t=pl.Float64, member=pl.Int64, value=pl.Float64, spell=pl.Int64))
    healed = table([((i,), [(x[0], x[2], x[4]) for x in side["healed"]]) for i, side in enumerate(sides)],
                   dict(side=pl.Int64, t=pl.Float64, member=pl.Int64, value=pl.Float64))
    health = table([((i, g), v) for i, side in enumerate(sides) for g, v in side["health"].items()], dict(**member, t=pl.Float64, value=pl.Float64))
    raw = table([((i, g), [(x[0], x[1]) for x in v]) for i, side in enumerate(sides) for g, v in side["raw"].items()], dict(**member, t=pl.Float64, spell=pl.Int64))
    dead = table([((i, g), v) for i, side in enumerate(sides) for g, v in side["dead"].items()], dict(**member, t=pl.Float64, back=pl.Float64))
    crew = pl.LazyFrame([(i, g) for i, side in enumerate(sides) for g in side["members"]], schema=member, orient="row")

    begun = (casts.filter(~col("begun"), col("spell") == summons).sort("side", "t", "n").select("side", at="t", wave=pl.int_range(pl.len()).over("side"))
             .pipe(frames.shared))
    near = (begun.join(blows_of(sides, entry), on="side").filter(col("t").is_between(col("at") - 0.5, col("at") + SPAN_S))).pipe(frames.shared)
    creatures = near.group_by(*WAVE, "creature").agg(first=col("t").min(), last=col("t").max())
    spans = creatures.group_by(WAVE).agg(lives=col("last"), end=col("last").max(), first=col("first").min())
    waves = (begun.join(spans, on=WAVE, how="left").select(*WAVE, "at", lives=col("lives"), end=col("end").fill_null(col("at") + APART_S),
                                                           first=col("first").fill_null(col("at")) - col("at")).pipe(frames.shared))
    each = waves.select(*WAVE, "at", "end").join(crew, on="side").pipe(frames.shared)

    def within(x, lo, hi):
        """The rows of a member's `x` from `lo` to `hi` of each wave."""
        return each.join(x, on=["side", "member"]).filter(col("t").is_between(lo, hi))
    mine = near.join(waves.select(*WAVE, "end"), on=WAVE).filter(col("t") <= col("end")).sort(*MEMBER, "n").pipe(frames.shared)
    members = each
    for got in (mine.group_by(MEMBER).agg(first=col("t").min(), on=col("creature").n_unique()),
                within(taken, col("at"), col("end") + 0.5).group_by(MEMBER).agg(burns=(col("spell") == burns).sum(),
                                                                               burnt=col("value").filter(col("spell") == burns).sum()),
                within(health, col("at"), col("end") + 1).group_by(MEMBER).agg(low=col("value").min()),
                within(healed, col("at"), col("end") + 1).group_by(MEMBER).agg(healed=col("value").sum()),
                within(dead, col("at"), col("end") + 2).group_by(MEMBER).agg(died=lit(True))):
        members = members.join(got, on=MEMBER, how="left")
    return dict(
        waves=waves.sort(*WAVE),
        members=members.select(*MEMBER, first=col("first") - col("at"), on=col("on").fill_null(0), burns=col("burns").fill_null(0), burnt=col("burnt").fill_null(0),
                               low="low", healed=col("healed").fill_null(0), died=col("died").fill_null(False)),
        damage=mine.group_by(*MEMBER, "spell").agg(amount=col("amount").sum(), n=col("n").min()).sort(*MEMBER, "n"),
        presses=within(raw, col("at") - 3, col("end")).sort(*MEMBER, "n").select(*MEMBER, "spell"))


def waves_of(sides, got):
    """Per side, [{t, lives, first, members {member: its row}}] of its waves, from the results of `plan`."""
    out, rows = [[] for _ in sides], {}
    for i, n, at, lives, _, first in got["waves"].iter_rows():
        members = {g: dict(spec=m["spec"], damage=Counter(), presses=[]) for g, m in sides[i]["members"].items()}
        out[i].append(dict(t=at, lives=sorted(t - at for t in lives or ()), first=first, members=members))
        rows[i, n] = members
    for row in got["members"].iter_rows(named=True):
        rows[row.pop("side"), row.pop("wave")][row.pop("member")].update(row)
    for i, n, g, spell, amount, _ in got["damage"].iter_rows():
        rows[i, n][g]["damage"][spell] += amount
    for i, n, g, spell in got["presses"].iter_rows():
        rows[i, n][g]["presses"].append(spell)
    return out


def sections(pairs, entry, summons, burns):
    said, seen = {}, set()
    for ours, log in pairs:
        said = {**ours["names"], **said, **log["names"]}
    spells = MC.Spells(extra=said)
    call = lambda s: "auto attack" if s in timeline.MELEE or not s else spells.name(s)  # noqa: E731
    num = lambda v, d=1: "-" if v is None else f"{v:.{d}f}"  # noqa: E731
    sides, logs = [], []
    for ours, log in pairs:
        for side in (log, ours):
            if side["label"] not in seen:
                seen.add(side["label"])
                sides.append(side)
                logs.append(log["label"])
    found = waves_of(sides, frames.results(plan(sides, entry, summons, burns)))
    rows = [(side, w, log) for side, waves, log in zip(sides, found, logs) for w in waves]
    return rows, call, num


def text(pairs, entry, summons, burns, out):
    rows, call, num = sections(pairs, entry, summons, burns)
    sums = defaultdict(list)
    for side, w, log in rows:
        sums[log, "log" if side["log"] else "ours"].append(w)
    print("log        side  waves  first strike s  lives s, middle  burn hits a member  burnt % a member  healed % a member  lowest health, middle  members under 30 %  deaths", file=out)
    for (log, who), ws in sorted(sums.items()):
        ms = [m for w in ws for m in w["members"].values()]
        print(f"{log:10} {who:5} {len(ws):5}  {num(MC.med([w['first'] for w in ws])):>14}  {num(MC.med([x for w in ws for x in w['lives']])):>15}"
              f"  {num(sum(m['burns'] for m in ms) / len(ms)):>18}  {num(sum(m['burnt'] for m in ms) / len(ms), 0):>16}  {num(sum(m['healed'] for m in ms) / len(ms), 0):>17}"
              f"  {num(MC.med([m['low'] for m in ms if m['low'] is not None]), 0):>21}  {sum((m['low'] or 100) < 30 for m in ms):>8} of {len(ms):<7}  {sum(m['died'] for m in ms):>6}", file=out)
    print("\nlog        side  spec                   first strike s  creatures  share %  strikes it with, % of its damage                                     presses a wave", file=out)
    for (log, who), ws in sorted(sums.items()):
        by = defaultdict(list)
        for w in ws:
            for m in w["members"].values():
                by[m["spec"]].append(m)
        whole = sum(sum(m["damage"].values()) for ms in by.values() for m in ms) or 1
        for spec, ms in sorted(by.items(), key=lambda kv: -sum(sum(m["damage"].values()) for m in kv[1])):
            damage, presses = Counter(), Counter()
            for m in ms:
                for s, v in m["damage"].items():
                    damage[call(s)] += v
                presses.update(call(s) for s in m["presses"])
            own = sum(damage.values()) or 1
            print(f"{log:10} {who:5} {spec:22} {num(MC.med([m['first'] for m in ms if m['first'] is not None])):>14}  {num(sum(m['on'] for m in ms) / len(ms)):>9}  {100 * own / whole:>7.0f}  "
                  f"{', '.join(f'{n} {100 * v / own:.0f}' for n, v in damage.most_common(6))}  |  {', '.join(f'{n} {v / len(ms):.1f}' for n, v in presses.most_common(12))}", file=out)
