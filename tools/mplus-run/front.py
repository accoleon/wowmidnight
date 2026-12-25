"""The front page of a report: where a level's keys lose their time against the reference log, what each wipe was, what kills, and
which differences between two sets are larger than the spread of their keys."""
import itertools
import math
import random
import statistics
from collections import Counter, defaultdict

GROUP_S = 40         # a wipe's deaths are those of the seconds before it
SHOWN = 8
EXACT = 20000        # up to this many splits of the keys are all counted
KINDS = {"wiped": "wipes", "out": "out of combat", "fight": "fight"}


def split_rows(bounds, side, damage, wipes=()):
    """The seconds of each place in three parts: in a wipe (from the first blow of its fight to the next gather or boss), out of combat, and
    in the fight; and the damage dealt in the last."""
    lost = [False] * side.n
    for w in wipes:
        for i in range(max(0, int(w["from"])), min(side.n, math.ceil(w["until"]))):
            lost[i] = True
    dealt = Counter()
    for x in damage:
        dealt[min(int(x.t), side.n - 1)] += x.amount
    out = []
    for name, a, b in bounds:
        if a is None or b is not None and b < a or b is None and any(s is not None and s > a for _, s, _ in bounds):
            continue
        r = range(int(a), min(side.n, int(b) if b is not None else side.n))
        row = dict(place=name, finished=b is not None, wiped=sum(lost[i] for i in r), out=sum(not lost[i] and not side.fight[i] for i in r),
                   fight=sum(not lost[i] and side.fight[i] for i in r), damage=sum(dealt[i] for i in r if not lost[i] and side.fight[i]))
        out.append(row)
    return out


def beside(side, t, entry):
    """The living creatures in the fight as a boss is begun, by entry."""
    return dict(sorted(Counter(side.entry[g] for g in side.alive[min(int(t), side.n - 1)] if side.entry[g] != entry).items()))


def loss_rows(keys, log):
    """Seconds a key loses to the log per place and part, the largest first: the mean over every key that entered the place, a place the
    key did not finish counted for what it has already lost there."""
    there, by = {p["place"]: p for p in log["split"] if p["finished"]}, defaultdict(list)
    for k in keys:
        for p in k["split"]:
            if p["place"] in there:
                by[p["place"]].append(p)
    out = []
    for name, ps in by.items():
        want = there[name]
        for part in KINDS:
            have = [max(0, p[part] - want[part]) if not p["finished"] else p[part] - want[part] for p in ps]
            out.append(dict(place=name, part=part, keys=len(ps), over=sum(have) / len(keys), ours=statistics.mean(p[part] for p in ps), log=want[part],
                            dps=sum(p["damage"] for p in ps) / max(1, sum(p["fight"] for p in ps)), log_dps=want["damage"] / max(1, want["fight"])))
    return sorted(out, key=lambda r: (-r["over"], r["place"], r["part"]))


def killer_rows(keys):
    """The spells that deal the killing blows; `starts`: that many of them the first death of a group."""
    by = {}
    for k in keys:
        for d in k["deaths_list"]:
            r = by.setdefault((d["killer"], d["spell"]), dict(killer=d["killer"], spell=d["spell"], deaths=0, starts=0, keys=set(), places=Counter(), ready=0))
            r["deaths"] += 1
            r["starts"] += d["first"]
            r["ready"] += bool(d["ready"] or d["external_ready"])
            r["keys"].add(k["key"])
            r["places"][d["place"]] += 1
    rows = [r | dict(keys=len(r["keys"]), places=[p for p, _ in r["places"].most_common(2)]) for r in by.values()]
    return sorted(rows, key=lambda r: (-r["starts"], -r["deaths"], str(r["killer"]), str(r["spell"])))


def chance(a, b):
    """How often keys dealt to the two sets by lot differ in their mean at least as much as `a` and `b` do."""
    pool, n = a + b, len(a)
    gap = abs(statistics.mean(a) - statistics.mean(b)) - 1e-9
    total, rest = sum(pool), len(pool) - n
    apart = lambda some: abs(some / n - (total - some) / rest) >= gap
    if math.comb(len(pool), n) <= EXACT:
        hits = [apart(sum(c)) for c in itertools.combinations(pool, n)]
    else:
        dice = random.Random(1)
        hits = [apart(sum(dice.sample(pool, n))) for _ in range(EXACT)]
    return sum(hits) / len(hits)


MEASURES = (("timed", lambda k: float(k["in_time"])), ("seconds until it was over", lambda k: float(k["end"])),
            ("deaths in 10 min", lambda k: 600 * k["deaths"] / k["end"]), ("wipes in 10 min", lambda k: 600 * len(k["wipes"]) / k["end"]),
            ("enemy forces, %", lambda k: 100 * k["forces"] / k["forces_need"] if k["forces_need"] else 0.0), ("bosses killed", lambda k: float(k["bosses_killed"])),
            ("in wipes, %", lambda k: 100 * sum(p["wiped"] for p in k["split"]) / k["end"]), ("out of combat, %", lambda k: 100 * sum(p["out"] for p in k["split"]) / k["end"]),
            ("damage a fight second, M", lambda k: sum(p["damage"] for p in k["split"]) / max(1, sum(p["fight"] for p in k["split"])) / 1e6))


def change_table(new, old):
    out = []
    for name, of in MEASURES:
        a, b = [of(k) for k in new], [of(k) for k in old]
        out.append(dict(measure=name, new=statistics.mean(a), old=statistics.mean(b), chance=chance(a, b)))
    return out


def section(level, sets, log, main, table, spell, creature):
    keys = [k for k in sets[main]["keys"] if k["level"] == level]
    if not keys:
        return []
    out = [f"## Front page, +{level}", ""]
    if log:
        lost = [r for r in loss_rows(keys, log) if r["over"] >= 1]
        total = sum(r["over"] for r in lost)
        out += [f"Seconds a key loses to the +{log['level']} log, by place ({total:.0f} s in all; the {SHOWN} largest). A place a key did not finish counts "
                "for what it had lost there by then.", ""]
        out += table(["place", "lost to", "s lost a key", "ours s", "log s", "DPS in the fight, ours / log"],
                     [[r["place"], KINDS[r["part"]], f"{r['over']:.0f}", f"{r['ours']:.0f}" + (f" ({r['keys']} keys)" if r["keys"] < len(keys) else ""),
                       f"{r['log']:.0f}", f"{r['dps'] / 1e6:.2f} / {r['log_dps'] / 1e6:.2f} M" if r["part"] == "fight" else ""] for r in lost[:SHOWN]])
    wipes = []
    for k in keys:
        for w in k["wipes"]:
            group = [d for d in k["deaths_list"] if 0 <= w["t"] - d["t"] < GROUP_S]
            if not group:
                wipes.append([k["key"], f"{w['t']:.0f}", w["place"], "-", "-", "-", "-", "-"])
                continue
            d = group[0]
            hits = ", ".join(f"{x['source']} {spell(x['spell'])} {x['pct']:.0f} %" for x in d["lost"][:3])
            g = next((g for g in reversed(k["gathers"]) if g["begin"] <= d["t"]), None)
            pull = "-" if not g or d["t"] > g["until"] else f"{d['t'] - g['stand']:.0f} s after its stand, " if d["t"] >= g["stand"] else "in the draw, "
            if pull != "-":
                pull += f"{g['pack'] if g['pack'] is not None else '?'} creatures" + (f", {g['beside']} of them already fought" if g["beside"] else "")
            far = "; ".join(f"{x['member'].split('-')[-1]} {x['tank_yd']:.0f}" for x in group if x["tank_yd"] is not None and x["role"] != "tank")
            wipes.append([k["key"], f"{d['t']:.0f}", w["place"], f"{d['member']}: {hits}", ", ".join(f"{n} {c}" for c, n in d["creatures"].items()) or "-", pull,
                          far or "-", ", ".join(d["ready"]) or "-"])
    out += [f"Wipes ({len(wipes)} in {len(keys)} keys):", ""]
    if wipes:
        out += table(["key", "s", "place", "first death: lost in 8 s (of maximum health)", "alive", "last gather", "yd to the tank at death", "ready, not pressed"], wipes)
    killers = killer_rows(keys)
    if killers:
        out += ["What kills, by the groups of deaths it starts:", ""]
        out += table(["killing blow", "starts a group", "deaths", "keys", "mostly at", "a defensive was ready"],
                     [[f"{r['killer']} {spell(r['spell'])}", r["starts"], r["deaths"], r["keys"], ", ".join(r["places"]), r["ready"]] for r in killers[:SHOWN]])
    starts = []
    for i, b in enumerate(keys[0]["bosses"]):
        tries = [(k["key"], t) for k in keys for t in k["bosses"][i]["tries"]]
        theirs = next((x for x in (log or {}).get("bosses", {}).values() if x.get("name") == b["name"]), None)
        if tries:
            show = lambda have: ", ".join(f"{n} {creature(e)}" for e, n in have.items()) or "none"
            starts.append([b["name"], show(theirs["beside"]) if theirs else "-",
                           "; ".join(f"{key} {t['start']:.0f} s: {show(t['beside'])}" + (" (wipe)" if t["wipe"] else "") for key, t in tries)])
    if starts:
        out += ["What else was in the fight as a boss was begun:", ""] + table(["boss", "log", "ours"], starts)
    for name, s in sets.items():
        # A key the server stopped under has no time and no end of its own.
        new, old = ([k for k in have if k["level"] == level and k["result"] != "server stopped"] for have in (keys, s["keys"]))
        if name == main or not old or not new:
            continue
        out += [f"Mean a key against {name} ({len(new)} and {len(old)} keys). By chance: how often a random deal of these keys into two sets differs as "
                "much; above 10 % the difference is not shown to be real.", ""]
        out += table(["", main, name, "by chance"], [[r["measure"], f"{r['new']:.2f}", f"{r['old']:.2f}", f"{100 * r['chance']:.0f} %"] for r in change_table(new, old)])
    return out
