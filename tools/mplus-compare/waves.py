"""The waves of one summoned creature, each key beside the log its route was read from: how long its creatures live, who strikes them how soon and
with what, what every member presses meanwhile, and the health the wave costs each member. A wave begins with the summoner's finished cast."""
from collections import Counter, defaultdict

import frames
import polars as pl
import timeline
import topped
from frames import seconds
from polars import col, lit

MC = None
APART_S = 3          # creatures struck first within this long after the cast belong to its wave
SPAN_S = 20          # a wave's creatures are read this long
BLOW = dict(side=pl.Int64, t=pl.Float64, member=pl.Int64, creature=pl.String, spell=pl.Int64, amount=pl.Int64, n=pl.Int64)
WAVE = ["side", "wave"]
MEMBER = ["side", "wave", "member"]


def blows_of(sides, entry):
    """The members' hits on creatures of `entry` on every side, `n` their place in the order of their side."""
    out, ours = [], [(i, side) for i, side in enumerate(sides) if not side["log"]]
    for i, side in enumerate(sides):
        if side["log"]:
            r = side["ref"]
            out.append(MC.sides.of(r, ()).log_blows(None).filter(col("actor").is_in(list(r.players())), col("entry") == entry)
                       .select(side=lit(i), t="s", member="actor", creature=pl.format("{}.{}", col("creature") // 1000, col("creature") % 1000), spell="spell", amount="amount")
                       .sort("t", "member", "creature", "spell", "amount").with_columns(n=pl.int_range(pl.len())))
    if ours:
        spans = {n: (side["lo"], side["hi"]) for n, (_, side) in enumerate(ours)}
        at = pl.LazyFrame([(n, i, int(side["lo"])) for n, (i, side) in enumerate(ours)], schema=dict(party=pl.Int64, side=pl.Int64, start=pl.Int64), orient="row")
        out.append(frames.hits([side["party"] for _, side in ours], spans).filter(col("entry") == entry).join(at, on="party").sort("side", "t", "guid", "id")
                   .select("side", t=seconds(col("t") - col("start")), member="guid", creature=col("target").fill_null(""), spell="own_spell", amount="amount",
                           n=pl.int_range(pl.len()).over("side")))
    return pl.concat([x.select(col(c).cast(kind) for c, kind in BLOW.items()) for x in out]) if out else pl.LazyFrame(schema=BLOW)


def plan(sides, entry, summons, burns):
    """{waves, members, damage, presses, names}: the finished rows of the waves of every side, `side` its number among `sides`, the logs first."""
    member = dict(side=pl.Int64, member=pl.Int64)
    of, healer = timeline.rows_of(sides), topped.rows_of(sides)
    casts = of["enemy"].select("t", "spell", side="s", begun="begin", n="seq")
    taken = healer["taken"].select("t", "member", "spell", side="s", value="amount")
    healed = healer["healed"].select("t", "member", side="s", value="eff")
    health = healer["health"].select("t", "member", side="s", value="v")
    raw = of["raw"].select("t", "member", "spell", "grp", "rank", "nth", "id", side="s")
    dead = pl.LazyFrame([(i, g, *v) for i, side in enumerate(sides) for g, every in side["dead"].items() for v in every], schema=dict(**member, t=pl.Float64, back=pl.Float64), orient="row", strict=False)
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
        presses=within(raw, col("at") - 3, col("end")).sort(*MEMBER, "grp", "t", "rank", "nth", "id").select(*MEMBER, "spell"),
        names=of["names"].sort("s", "seq").select("s", "spell", "name"))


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
    logs, keys, beside = {}, {}, {}
    for ours, log in pairs:
        logs.setdefault(log["label"], log)
        keys.setdefault(ours["label"], ours)
        beside.setdefault(log["label"], log["label"])
        beside.setdefault(ours["label"], log["label"])
    sides = [*logs.values(), *keys.values()]
    got = frames.results(plan(sides, entry, summons, burns))
    named, said = defaultdict(dict), {}
    for i, spell, name in got["names"].iter_rows():
        named[sides[i]["label"]][spell] = name
    for ours, log in pairs:
        said = {**named[ours["label"]], **said, **log["names"]}
    spells = MC.Spells(extra=said)
    call = lambda s: "auto attack" if s in timeline.MELEE or not s else spells.name(s)  # noqa: E731
    num = lambda v, d=1: "-" if v is None else f"{v:.{d}f}"  # noqa: E731
    found = {side["label"]: (side, waves) for side, waves in zip(sides, waves_of(sides, got))}
    rows = [(found[label][0], w, log) for label, log in beside.items() for w in found[label][1]]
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
