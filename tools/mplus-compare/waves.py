"""The waves of one summoned creature, each key beside the log its route was read from: how long its creatures live, who strikes them how soon and
with what, what every member presses meanwhile, and the health the wave costs each member. A wave begins with the summoner's finished cast."""
from collections import Counter, defaultdict

import timeline
import topped

MC = None
APART_S = 3          # creatures struck first within this long after the cast belong to its wave
SPAN_S = 20          # a wave's creatures are read this long


def read_log(selector, layout_path, cache_dir):
    side, r = topped.read_log(selector, layout_path, cache_dir), MC.resolve_ref(selector, MC.WclCache(cache_dir))
    players, owner, (actors, _) = r.players(), r.owner(), r.master()
    side["struck"] = sorted((r.fs(e["timestamp"]), owner.get(e["sourceID"], e["sourceID"]), f"{e['targetID']}.{e.get('targetInstance', 0)}",
                             actors.get(e["targetID"], {}).get("gameID", 0), e.get("abilityGameID", 0), e.get("amount", 0) + e.get("absorbed", 0))
                            for e in MC.ref_damage_events(r, None, None) if e["type"] == "damage" and owner.get(e.get("sourceID"), e.get("sourceID")) in players)
    return side


def read_key(path, run, instance, layout_path, label):
    side = topped.read_key(path, run, instance, layout_path, label)
    o = MC.Ours(str(path))
    P = next(p for p in o.parties() if p.run == run and p.instance == instance)
    lo, marks = P.start, ",".join("?" * len(P.members))
    side["struck"] = [((t - lo) / 1000, g, guid, entry, spell or 0, amount) for t, g, guid, entry, spell, amount in o.q(
        "select d.t, d.guid, u.guid, u.entry, d.spell, coalesce(d.amount, 0) + coalesce(d.absorbed, 0) from damage_done d join unit u on u.id=d.target "
        f"where d.guid in ({marks}) and d.run_id=? and d.t between ? and ? and u.entry order by d.t", *P.members, run, lo, lo + int(side["end"] * 1000))]
    return side


def waves_of(side, entry, summons, burns):
    """[{t, lives, by member: first strike, damage by spell, presses, blows and lowest health}] of the casts of \\a summons."""
    out, blows = [], [x for x in side["struck"] if x[3] == entry]
    for t, begun, spell, _, _ in sorted(side["enemy"], key=lambda e: e[0]):
        if begun or spell != summons:
            continue
        first = {}
        for x in blows:
            if t - 0.5 <= x[0] <= t + SPAN_S:
                first.setdefault(x[2], x[0])
        last = {c: max(x[0] for x in blows if x[2] == c and x[0] <= t + SPAN_S) for c in first}
        end = max(last.values(), default=t + APART_S)
        members = {}
        for g, m in side["members"].items():
            mine = [x for x in blows if x[1] == g and x[2] in first and t - 0.5 <= x[0] <= end]
            damage = Counter()
            for x in mine:
                damage[x[4]] += x[5]
            hurt = [x for x in side["taken"] if x[1] == g and t <= x[0] <= end + 0.5]
            health = [v for s, v in side["health"].get(g, ()) if t <= s <= end + 1]
            got = [x for x in side["healed"] if x[2] == g and t <= x[0] <= end + 1]
            members[g] = dict(spec=m["spec"], first=mine[0][0] - t if mine else None, on=len({x[2] for x in mine}), damage=damage,
                              presses=[(p[0] - t, p[1]) for p in side["raw"].get(g, ()) if t - 3 <= p[0] <= end], burns=sum(x[3] == burns for x in hurt),
                              burnt=sum(x[2] for x in hurt if x[3] == burns), lost=sum(x[2] for x in hurt), low=min(health, default=None),
                              start=topped.value(side["health"].get(g, []), t), healed=sum(x[4] for x in got),
                              died=any(t <= a <= end + 2 for a, _ in side["dead"].get(g, ())))
        out.append(dict(t=t, lives=sorted(last[c] - t for c in first), first=min(first.values(), default=t) - t, members=members))
    return out


def sections(pairs, entry, summons, burns):
    said, seen = {}, set()
    for ours, log in pairs:
        said.update(log["names"])
        said.update({s: n for s, n in (ours.get("names") or {}).items() if s not in said})
    call = lambda s: "auto attack" if s in timeline.MELEE or not s else said.get(s, str(s))  # noqa: E731
    num = lambda v, d=1: "-" if v is None else f"{v:.{d}f}"  # noqa: E731
    rows = []
    for ours, log in pairs:
        for side in (log, ours):
            if side["label"] in seen:
                continue
            seen.add(side["label"])
            for w in waves_of(side, entry, summons, burns):
                rows.append((side, w, log["label"]))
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
                presses.update(call(s) for _, s in m["presses"])
            own = sum(damage.values()) or 1
            print(f"{log:10} {who:5} {spec:22} {num(MC.med([m['first'] for m in ms if m['first'] is not None])):>14}  {num(sum(m['on'] for m in ms) / len(ms)):>9}  {100 * own / whole:>7.0f}  "
                  f"{', '.join(f'{n} {100 * v / own:.0f}' for n, v in damage.most_common(6))}  |  {', '.join(f'{n} {v / len(ms):.1f}' for n, v in presses.most_common(12))}", file=out)
