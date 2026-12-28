"""How full a healer keeps its party, each key beside the log its route was read from: the members' health over the seconds in combat, how long
a member stays hurt and who brings it back, what the healer does while somebody is hurt, and the blows that lead to a death.

A log's health is that of its events that carry hit points; between two of them it stands. Ours is the `member_sample` rows with the health
beside every hit and heal. `MC` is the mplus-compare module, set by whoever loads this one.
"""
import bisect
import json
from collections import Counter, defaultdict

import timeline

MC = None
STEP_S = 0.25
GCD_S = 1.2          # an instant fills this much, a cast its bar when that is longer
HURT, WHOLE = 80, 95     # an episode begins with a hit that takes a member under the first and ends at the second
LOW = 25                 # a near death
AHEAD_S = 4              # the damage a hurt member takes this long after a damage cast begins
GAP_S, SERIES_S = 3, 12  # the blows of a series follow each other at most the first apart, over at most the second
NEAR_S = 1.2             # samples of a moving healer
MADE_S = 0.35            # a heal made by a cast lands this soon after it
BEFORE_S = (4, 2, 1, 0.3)  # full so many seconds before its death, would the member live
STEPS = ("full", "under 90", "under 70", "under 50")
DOING = ("heal", "damage", "other cast", "broken cast", "nothing, moving", "nothing, standing")
DRINKS = {"Drink", "Refreshment", "Food & Drink", "Food and Drink"}


def value(track, t):
    """The last value of [(t, value)] at or before t."""
    i = bisect.bisect_right(track, t, key=lambda r: r[0])
    return track[i - 1][1] if i else None


def inside(spans, t):
    return any(a <= t < b for a, b in spans)


# ---------------------------------------------------------------- reading

def read_log(selector, layout_path, cache_dir):
    side, r = timeline.read_log(selector, layout_path, cache_dir), MC.resolve_ref(selector, MC.WclCache(cache_dir))
    players, owner, (_, abilities) = r.players(), r.owner(), r.master()
    healer = next(iter(r.by_role("healer")), None)
    side["health"] = {g: sorted((p[0], 100 * p[4] / p[5]) for p in r.positions().get(f"{g}.0", []) if p[5]) for g in players}
    most = {g: MC.med([p[5] for p in r.positions().get(f"{g}.0", []) if p[5]]) or 1 for g in players}
    taken, healed, times = [], [], []
    for e in r.events("DamageTaken", "Friendlies"):
        g = e.get("targetID")
        if e["type"] == "damage" and g in players:
            t = r.fs(e["timestamp"])
            if e.get("sourceID") not in players:
                times.append(t)
            if e.get("amount"):
                taken.append((t, g, 100 * (e["amount"] + e.get("overkill", 0)) / most[g], e.get("abilityGameID", 0)))
    for e in r.events("Healing", "Friendlies"):
        src = e.get("sourceID")
        own = src if src in players else owner.get(src)
        if e["type"] == "heal" and own is not None and e.get("targetID") in players:
            g = e["targetID"]
            healed.append((r.fs(e["timestamp"]), own, g, e["abilityGameID"], 100 * e.get("amount", 0) / most[g], 100 * e.get("overheal", 0) / most[g]))
    hurts = set()
    for e in MC.ref_damage_events(r, None, None):
        if e["type"] == "damage" and e.get("targetID") not in players:
            times.append(r.fs(e["timestamp"]))
            if e.get("sourceID") == healer or owner.get(e.get("sourceID")) == healer:
                hurts.add(e["abilityGameID"])
    casts, open_, made = [], None, timeline.made_of(r)
    for e in r.events("Casts", "Friendlies"):
        if e.get("sourceID") != healer or e["type"] not in ("begincast", "cast") or e["abilityGameID"] in MC.NOT_A_CAST or e["abilityGameID"] in timeline.MELEE:
            continue
        t, spell = r.fs(e["timestamp"]), e["abilityGameID"]
        target = e.get("targetID") if e.get("targetID") in players else None
        if e["type"] == "cast" and timeline.cast_key(e) in made:
            open_ = None if open_ and open_[1] == spell else open_
            continue
        if e["type"] == "begincast":
            if open_:
                casts.append([open_[0], min(t, open_[0] + GCD_S), open_[1], open_[2], True])
            open_ = (t, spell, target)
        elif open_ and open_[1] == spell:
            casts.append([open_[0], t, spell, target or open_[2], False])
            open_ = None
        elif not (casts and spell != casts[-1][2] and t - casts[-1][0] <= timeline.WITH_S and abilities.get(spell) == abilities.get(casts[-1][2])):
            casts.append([t, t, spell, target, False])   # a spell of the same name beside it is the one it triggers
    places = r.positions().get(f"{healer}.0", [])
    moving = [((a[0] + b[0]) / 2, MC.math.hypot(b[1] - a[1], b[2] - a[2]) / (b[0] - a[0]) > 2) for a, b in zip(places, places[1:]) if 0.2 <= b[0] - a[0] <= 3]
    side["made"] = [x for x in side["freed"].get(healer, []) if x[1] in timeline.MADE.get(players[healer]["spec"], {})]
    return finish(side, healer, taken, healed, times, casts, hurts, moving, most)


def made_heals(heals, triggers):
    """[s] of the heals [s] of one spell that a cast of `triggers` [s] made; the heals of one strike are one."""
    out, last = [], None
    for t in sorted(heals):
        if last is None or t - last > MC.STRIKE_S:
            i = bisect.bisect_right(triggers, t) - 1
            if i >= 0 and t - triggers[i] <= MADE_S:
                out.append(t)
            last = t
    return out


def read_key(path, run, instance, layout_path, label):
    side = timeline.read_key(path, run, instance, layout_path, label)
    o = MC.Ours(str(path))
    P = next(p for p in o.parties() if p.run == run and p.instance == instance)
    lo, hi, marks = P.start, P.start + int(side["end"] * 1000), ",".join("?" * len(P.members))
    second = lambda t: (t - P.start) / 1000  # noqa: E731
    healer = next(iter(P.by_role("healer")), None)
    names = {m["name"]: g for g, m in P.members.items()}
    health, most, moving = defaultdict(list), defaultdict(int), []
    for t, g, hp, top, flags in o.q(f"select t, guid, hp, max_hp, flags from member_sample where guid in ({marks}) and run_id=? and t between ? and ? order by t",
                                    *P.members, run, lo, hi):
        if top:
            health[g].append((second(t), 100 * hp / top))
            most[g] = max(most[g], top)
        if g == healer:
            moving.append((second(t), bool(flags & 2)))
    taken, healed, times = [], [], []
    for t, g, lost, over, hp, top, spell, source in o.q(
            f"select t, guid, health_removed, overkill, hp, max_hp, spell, source from damage_taken where guid in ({marks}) and run_id=? and t between ? and ? order by t",
            *P.members, run, lo, hi):
        if source:
            times.append(second(t))
        if lost and top:
            taken.append((second(t), g, 100 * (lost + (over or 0)) / top, spell or 0))
            health[g].append((second(t), 100 * hp / top))
    for t, g, target, spell, amount, eff, absorbed, hp, top in o.q(
            f"select d.t, d.guid, u.name, d.spell, d.amount, d.effective, d.absorbed, d.target_hp, d.target_max_hp from heal_done d join unit u on u.id=d.target "
            f"where d.guid in ({marks}) and d.run_id=? and d.t between ? and ? order by d.t", *P.members, run, lo, hi):
        if target in names and top:
            healed.append((second(t), g, names[target], spell or 0, 100 * (eff or 0) / top, 100 * max(0, (amount or 0) - (absorbed or 0) - (eff or 0)) / top))
            health[names[target]].append((second(t), 100 * hp / top))
    hurts = {s for s, in o.q("select distinct spell from damage_done where guid=? and run_id=? and t between ? and ?", healer, run, lo, hi)}
    times += [second(t) for t, in o.q(f"select t from damage_done where guid in ({marks}) and run_id=? and t between ? and ?", *P.members, run, lo, hi)]
    bars = o.q("select t, spell from member_sample where guid=? and run_id=? and t between ? and ? and flags & 24 and spell is not null order by t", healer, run, lo, hi)
    seen, casts = [t for t, _ in bars], []
    rows = MC.dedupe_casts(MC.our_casts(P, healer, lo, hi, MC.ALL_SOURCES))
    lost = [(t - (d.get("read_ms") or 0), d.get("spell"), d.get("target")) for t, _, d in o.rows([healer], "rotation", ("cast_unverified",), lo, hi, run)
            if d.get("why") in MC.LOST_CAST]
    for t, spell, broken, target in sorted([(t, s, False, d.get("target")) for t, s, _, d in rows if isinstance(s, int)] + [(t, s, True, n) for t, s, n in lost], key=lambda c: c[0]):
        end, i = t, bisect.bisect_left(seen, t)
        while i < len(seen) and seen[i] - end <= 1.2 * MC.SAMPLE_MS and bars[i][1] == spell:
            end, i = seen[i], i + 1
        casts.append([second(t), second(end + MC.SAMPLE_MS // 2 if end > t else t), spell, names.get(target), broken])
    side["made"] = []
    for spell, makers in timeline.MADE.get(side["members"].get(healer, {}).get("spec"), {}).items():
        at = sorted(second(t) for t, s, _, _ in rows if s in makers)
        side["made"] += [(t, spell) for t in made_heals([x[0] for x in healed if x[1] == healer and x[3] == spell], at)]
    side["health"] = {g: sorted(v, key=lambda r: r[0]) for g, v in health.items()}
    return finish(side, healer, taken, healed, times, casts, hurts, moving, most)


def finish(side, healer, taken, healed, times, casts, hurts, moving, most):
    casts.sort(key=lambda c: c[0])
    for a, b in zip(casts, casts[1:]):
        a[1] = max(a[0], min(a[1], b[0])) if a[1] > b[0] else a[1]
    side.update(healer=healer, taken=sorted(taken), healed=sorted(healed), casts=casts, hurts=hurts, moving=sorted(moving), most=most,
                fights=[(a, b) for a, b in MC.combat_stretches(sorted(times)) if b > a])
    return side


# ---------------------------------------------------------------- counting

def kinds(side, name):
    """What the healer's spells do, by name: a heal is what heals a member, damage what strikes a creature, both of them by the cast's target."""
    gives = {name(s) for _, g, _, s, _, _ in side["healed"] if g == side["healer"]}
    return gives, {name(s) for s in side["hurts"] if s} - {None}


def kind_of(side, cast, gives, hurts, name):
    n = name(cast[2])
    if n in gives and (n not in hurts or cast[3] is not None):
        return "heal"
    return "damage" if n in hurts else "other cast"


def grid(side):
    for a, b in side["fights"]:
        t = a
        while t < b:
            yield t
            t += STEP_S


def alive_health(side, t):
    out = {}
    for g, track in side["health"].items():
        if not inside(side["dead"].get(g, ()), t):
            v = value(track, t)
            if v is not None:
                out[g] = v
    return out


def series(side, g, t):
    """(the blows that end at t, the health before the first of them, the lowest health the same blows and heals leave when the member starts full)."""
    blows = [x for x in side["taken"] if x[1] == g and t - SERIES_S <= x[0] <= t + 0.05]
    first = len(blows) - 1
    while first > 0 and blows[first][0] - blows[first - 1][0] <= GAP_S:
        first -= 1
    if not blows:
        return [], None, None
    blows = blows[first:]
    before = value([x for x in side["health"][g] if x[0] < blows[0][0] - 0.001], blows[0][0])
    heals = [(x[0], x[4] + x[5]) for x in side["healed"] if x[2] == g and blows[0][0] < x[0] <= t]
    at = low = 100
    for _, change in sorted([(x[0], -x[2]) for x in blows] + heals):
        at = min(100, at + change)
        low = min(low, at)
    return blows, before, low


def saved_from(side, g, t):
    """The latest of BEFORE_S: full that long before the end, the blows and heals after it leave the member alive. None: not even then."""
    for back in BEFORE_S:
        at, alive = 100, True
        change = [(x[0], -x[2]) for x in side["taken"] if x[1] == g and t - back < x[0] <= t + 0.05]
        change += [(x[0], x[4] + x[5]) for x in side["healed"] if x[2] == g and t - back < x[0] <= t]
        for _, c in sorted(change):
            at = min(100, at + c)
            alive = alive and at > 0
        if alive:
            return back
    return None


def count(side, name):
    """Every figure of one key or log, by part of the route (`all` holds the whole)."""
    gives, hurts = kinds(side, name)
    H, members = side["healer"], side["members"]
    role = {g: "healer" if g == H else m["role"] for g, m in members.items()}
    share = defaultdict(Counter)       # (part, role) -> seconds by step
    doing = defaultdict(Counter)       # (part, state of the party) -> seconds by what the healer does
    busy = []
    for a, b, spell, target, broken in side["casts"]:
        busy.append((a, max(b, a + GCD_S), "broken cast" if broken else kind_of(side, (a, b, spell, target), gives, hurts, name)))
    starts = [x[0] for x in busy]
    move_t = [x[0] for x in side["moving"]]
    part_of = lambda t: timeline.phase_at(side, t)  # noqa: E731
    for t in grid(side):
        now, part = alive_health(side, t), part_of(t)
        for g, v in now.items():
            for where in ("all", part):
                c = share[where, role[g]]
                c["s"] += STEP_S
                for step, yes in zip(STEPS, (v >= 99, v < 90, v < 70, v < 50)):
                    c[step] += STEP_S * yes
        if H not in now:
            continue
        i = bisect.bisect_right(starts, t) - 1
        what = next((busy[j][2] for j in range(i, max(-1, i - 3), -1) if busy[j][1] > t), None)
        if what is None:
            j = bisect.bisect_left(move_t, t)
            near = [side["moving"][k] for k in (j - 1, j) if 0 <= k < len(move_t) and abs(move_t[k] - t) <= NEAR_S]
            what = "nothing, moving" if near and min(near, key=lambda x: abs(x[0] - t))[1] else "nothing, standing"
        low = min(now.values())
        state = "all at 90 and more" if low >= 90 else "lowest 70 to 90" if low >= 70 else "lowest 50 to 70" if low >= 50 else "lowest under 50"
        for where in ("all", part):
            for s in ("every second", state):
                doing[where, s][what] += STEP_S
                doing[where, s]["s"] += STEP_S
    others = Counter(name(c[2]) for c in side["casts"] if not c[4] and inside(side["fights"], c[0]) and kind_of(side, c, gives, hurts, name) == "other cast")
    back = defaultdict(list)           # (part, role) -> (seconds, ended whole, by healer, by itself, by others)
    for g, track in side["health"].items():
        begun = None
        for (_, was), (t, v) in zip(track, track[1:]):
            if begun is None and was >= HURT > v and inside(side["fights"], t):
                begun = t
            elif begun is not None and (v >= WHOLE or inside(side["dead"].get(g, ()), t)):
                by = Counter()
                for x in side["healed"]:
                    if x[2] == g and begun < x[0] <= t:
                        by["healer" if x[1] == H and g != H else "itself" if x[1] == g else "others"] += x[4]
                for where in ("all", part_of(begun)):
                    back[where, role[g]].append((t - begun, v >= WHOLE, by["healer"], by["itself"], by["others"]))
                begun = None
    begins = defaultdict(list)         # (part, heal or damage, spell) -> (lowest, target's health, hurt member struck soon by how much)
    for a, _, spell, target, broken in side["casts"]:
        if broken or not inside(side["fights"], a):
            continue
        kind, now = kind_of(side, (a, a, spell, target), gives, hurts, name), alive_health(side, a - 0.01)
        if kind == "other cast" or not now:
            continue
        coming = max((sum(x[2] for x in side["taken"] if x[1] == g and a < x[0] <= a + AHEAD_S) for g, v in now.items() if v < 90), default=0)
        for where in ("all", part_of(a)):
            begins[where, kind, name(spell)].append((min(now.values()), now.get(target) if target else None, coming))
    flow = defaultdict(Counter)        # part -> % of a member's health taken, given by the healer, by others, over
    for t, g, amount, _ in side["taken"]:
        for where in ("all", part_of(t)):
            flow[where]["taken"] += amount
    spells = defaultdict(lambda: [0, 0.0, 0.0])
    for t, own, _, spell, eff, over in side["healed"]:
        for where in ("all", part_of(t)):
            flow[where]["healer" if own == H else "others"] += eff
            flow[where]["over"] += over if own == H else 0
        if own == H:
            k = spells[name(spell)]
            k[0], k[1], k[2] = k[0] + 1, k[1] + eff, k[2] + over
    for a, b in side["fights"]:
        t = a
        while t < b:
            flow[part_of(t)]["s"] += STEP_S
            flow["all"]["s"] += STEP_S
            t += STEP_S
    falls = []
    for g, track in side["health"].items():
        ends = [(a, True) for a, *_ in side["dead"].get(g, ())]
        ends += [(t, False) for (_, was), (t, v) in zip(track, track[1:]) if was >= LOW > v and not any(abs(t - d) < SERIES_S and t <= d for d, _ in ends)]
        last = -SERIES_S
        for t, dead in sorted(ends):
            if not dead and t - last < SERIES_S:
                continue
            last = t
            blows, before, low = series(side, g, t)
            if blows:
                did = [(a - t, "broken cast" if broken else name(spell), "it" if to == g else "another" if to else "")
                       for a, _, spell, to, broken in side["casts"] if t - 8 <= a <= t] if g != H or not dead else []
                falls.append(dict(t=t, spec=members[g]["spec"], role=role[g], died=dead, before=before, from_full=low, blows=len(blows), span=t - blows[0][0],
                                  by=[(name(s) if s else "swing", round(v)) for _, _, v, s in blows if v >= 3][-8:], part=part_of(t), saved=saved_from(side, g, t),
                                  did=[f"{a:.1f} {n}{' on ' + to if to else ''}" for a, n, to in did]))
    mana = [t for t, n, _ in ((x[0], name(x[1]), 0) for x in side["raw"].get(H, [])) if n in DRINKS]
    return dict(label=side["label"], share={k: dict(v) for k, v in share.items()}, doing={k: dict(v) for k, v in doing.items()}, back=dict(back), begins=dict(begins), made=Counter(name(s) for t, s in side["made"] if inside(side["fights"], t)),
                flow={k: dict(v) for k, v in flow.items()}, spells=dict(spells), falls=sorted(falls, key=lambda f: f["t"]), drinks=len(mana), others=others, end=side["end"])


def shown(side, lo, hi):
    """[lo, hi] of one key: the health of every member each half second, the blows of 3 % and more, and the healer's casts and heals."""
    name = MC.Spells(extra={int(i): n for i, n in side["names"].items()}).name
    sec = MC.Section("shown", f"{side['label']}, seconds {lo:g}-{hi:g}")
    who = sorted(side["members"], key=lambda g: (side["members"][g]["role"] != "tank", g != side["healer"]))
    spec = {g: side["members"][g]["spec"].split("-")[1] for g in who}
    rows, t = [], lo
    while t < hi:
        blows = " ".join(f"{spec[g]}:{name(s) if s else 'swing'} {v:.0f}" for x, g, v, s in side["taken"] if t <= x < t + 0.5 and v >= 3)
        casts = " ".join(f"{'(broken) ' if broken else ''}{name(s)}{'>' + spec[to] if to in spec else ''} {b - a:.1f}s" for a, b, s, to, broken in side["casts"] if t <= a < t + 0.5)
        heals = Counter()
        for x, own, g, s, eff, over in side["healed"]:
            if t <= x < t + 0.5 and own == side["healer"]:
                heals[spec[g], name(s)] += eff
        now = alive_health(side, t)
        rows.append([f"{t:.1f}", *(round(now[g]) if g in now else "dead" for g in who), blows, casts, " ".join(f"{g}+{v:.0f} {n}" for (g, n), v in heals.items() if v >= 3)])
        t += 0.5
    sec.table("health %", ["s", *(spec[g] for g in who), "blows", "the healer begins", "the healer's heals"], rows)
    return sec


# ---------------------------------------------------------------- the report

def total(docs, field, key):
    out = Counter()
    for d in docs:
        out.update(d[field].get(key, {}))
    return out


def pct(c, what):
    return 100 * c[what] / c["s"] if c["s"] else None


def pair(a, b):
    return " / ".join("-" if v is None else f"{v:.1f}" if abs(v) < 10 else f"{v:.0f}" for v in (a, b))


def middle(rows, i):
    return MC.med([r[i] for r in rows if r[i] is not None]) if rows else None


def sections(groups, parts):
    """`groups` [(log's label, healer's specialization, the log's count, [our counts])]."""
    out = []
    for label, spec, log, ours in groups:
        sec = MC.Section(f"topped-{label}", f"{spec}, log {label}: how full the healer keeps its party; every cell log / ours over {len(ours)} keys")
        sec.sources += [f"in combat: a blow by or on the party, gaps up to {MC.GAP_S:g} s closed; % of maximum health",
                        "a log's health stands between its events, ours is sampled twice a second and at every hit and heal"]
        names = ["all", *[p for p in parts if any(k[0] == p for d in (log, *ours) for k in d["share"])]]
        both = lambda f, k: (total([log], f, k), total(ours, f, k))  # noqa: E731
        sec.table("Member seconds in combat", ["part", "role", "member s a key", "at 99 % and more", "under 90 %", "under 70 %", "under 50 %"],
                  [[p, r, pair(a["s"], b["s"] / len(ours)), *(pair(pct(a, s), pct(b, s)) for s in STEPS)]
                   for p in names for r in ("tank", "healer", "dps") for a, b in [both("share", (p, r))] if a["s"] or b["s"]])
        sec.table("Health taken and given, % of a member's health a second of combat", ["part", "s a key", "taken", "by the healer", "its overheal", "by others", "healer's share of what is taken"],
                  [[p, pair(a["s"], b["s"] / len(ours)), *(pair(*(x[w] / x["s"] if x["s"] else None for x in (a, b))) for w in ("taken", "healer", "over", "others")),
                    pair(*(100 * x["healer"] / x["taken"] if x["taken"] else None for x in (a, b)))] for p in names for a, b in [both("flow", p)]])
        rows = []
        for p in names:
            for r in ("tank", "healer", "dps"):
                a, b = log["back"].get((p, r), []), [x for d in ours for x in d["back"].get((p, r), [])]
                if a or b:
                    by = [[100 * sum(x[i] for x in side) / (sum(sum(x[2:5]) for x in side) or 1) for i in (2, 3, 4)] for side in (a, b)]
                    rows.append([p, r, pair(len(a), len(b) / len(ours)), pair(middle(a, 0), middle(b, 0)), pair(MC.quantile([x[0] for x in a], .9) if a else None,
                                 MC.quantile([x[0] for x in b], .9) if b else None), *(pair(x, y) for x, y in zip(*by))])
        sec.table(f"From a hit under {HURT} % until {WHOLE} % again", ["part", "role", "times a key", "s, middle", "s, 90 %", "by the healer %", "by itself %", "by others %"], rows)
        sec.table("What the healer does, % of the seconds in combat", ["part", "the party", "s a key", *DOING],
                  [[p, s, pair(a["s"], b["s"] / len(ours)), *(pair(pct(a, w), pct(b, w)) for w in DOING)]
                   for p in names for s in ("every second", "all at 90 and more", "lowest 70 to 90", "lowest 50 to 70", "lowest under 50")
                   if p == "all" or s in ("every second",) for a, b in [both("doing", (p, s))] if a["s"] or b["s"]])
        rows, free = [], {n for d in (log, *ours) for n in d["made"]}
        for kind in ("heal", "damage"):
            spells = Counter()
            for d in (log, *ours):
                for (p, k, n), v in d["begins"].items():
                    if p == "all" and k == kind:
                        spells[n] += len(v)
            for n in [None, *(n for n, c in spells.most_common(14) if c >= 5)]:
                got = [[x for d in side for (p, k, m), v in d["begins"].items() if p == "all" and k == kind and n in (None, m) for x in v] for side in ([log], ours)]
                per = lambda test: pair(*(100 * sum(map(test, v)) / len(v) if v else None for v in got))  # noqa: E731
                rows.append([kind, n or "all", pair(len(got[0]) / log["end"] * 60, len(got[1]) / sum(d["end"] for d in ours) * 60),
                             pair(log["made"][n] / log["end"] * 60, sum(d["made"][n] for d in ours) / sum(d["end"] for d in ours) * 60) if n in free else None, pair(*(middle(v, 0) for v in got)),
                             per(lambda x: x[0] < 90), per(lambda x: x[0] < 70), per(lambda x: x[2] >= 20), pair(*(middle(v, 1) for v in got)),
                             pair(*(100 * sum(x[1] >= 90 for x in w) / len(w) if (w := [x for x in v if x[1] is not None]) else None for v in got))])
        sec.table("At the begin of each cast in combat", ["kind", "spell", "pressed a minute", "made by another cast a minute", "lowest member, middle", "somebody under 90, %", "under 70, %",
                                                          f"a member under 90 loses 20 and more in {AHEAD_S} s, %", "target's health, middle", "target at 90 and more, %"], rows,
                  f"a cast another one makes (a totem's free Chain Heal) is in no other column: a log has it as a cast without a cost beside the totem, ours as a heal within {MADE_S:g} s of it")
        other = Counter()
        for d in (log, *ours):
            other.update(d["others"])
        length = log["end"] / 60, sum(d["end"] for d in ours) / 60
        sec.table("Other casts of the healer in combat, a minute", ["spell", "log / ours"],
                  [[n, pair(log["others"][n] / length[0], sum(d["others"][n] for d in ours) / length[1])] for n, c in other.most_common(20)])
        names_ = Counter()
        for d in (log, *ours):
            for n, v in d["spells"].items():
                names_[n] += v[1]
        minutes = log["end"] / 60, sum(d["end"] for d in ours) / 60
        rows = []
        for n, _ in names_.most_common(16):
            a, b = log["spells"].get(n, [0, 0, 0]), [sum(d["spells"].get(n, [0, 0, 0])[i] for d in ours) for i in range(3)]
            rows.append([n, *(pair(a[i] / minutes[0], b[i] / minutes[1]) for i in (0, 1)), pair(*(100 * x[2] / (x[1] + x[2]) if x[1] + x[2] else None for x in (a, b)))])
        sec.table("The healer's heals", ["spell", "heals a minute", "% of a member's health a minute", "overhealing %"], rows)
        falls = [("log", f) for f in log["falls"]] + [(d["label"], f) for d in ours for f in d["falls"]]
        summary = []
        for who, got in (("log", log["falls"]), ("ours", [f for d in ours for f in d["falls"]])):
            for died in (True, False):
                v = [f for f in got if f["died"] == died]
                n = 1 if who == "log" else len(ours)
                summary.append([who, "deaths" if died else f"under {LOW} %", len(v) / n, MC.med([f["before"] for f in v if f["before"] is not None]) if v else None,
                                sum(f["before"] is not None and f["before"] < 90 for f in v), sum(f["from_full"] > 0 for f in v) if died else sum(f["from_full"] >= LOW for f in v), len(v)])
        sec.table("Deaths and near deaths", ["side", "what", "a key", "health before the first blow, middle", "of them under 90", "not from full health", "all"], summary)
        sec.table("Deaths that full health some seconds before the end would have prevented", ["side", *(f"{x:g} s" for x in BEFORE_S), "not even then"],
                  [[who, *(sum(f["saved"] is not None and f["saved"] >= x for f in got) for x in BEFORE_S), sum(f["saved"] is None for f in got)]
                   for who, side in (("log", [log]), ("ours", ours)) for got in [[f for d in side for f in d["falls"] if f["died"]]]])
        sec.table("The deaths", ["key", "s", "part", "member", "health before", "lowest from full", "blows", "over s", "lives when full s before",
                                "the last blows, % of its health", "the healer's casts of the last 8 s"],
                  [[who, f["t"], f["part"], f["spec"], f["before"], f["from_full"], f["blows"], f["span"], f["saved"], ", ".join(f"{n} {v}" for n, v in f["by"]), ", ".join(f["did"])] for who, f in falls if f["died"]])
        out.append(sec)
    return out


def analyse(pairs, spells=None):
    logs = {id(b): b for _, b in pairs}
    spells = spells or MC.Spells(extra={int(i): n for s in logs.values() for i, n in s["names"].items()})
    counted = {i: count(s, spells.name) for i, s in logs.items()}
    by, parts = defaultdict(list), []
    for key, log in pairs:
        by[id(log)].append(count(key, spells.name))
    for s in logs.values():
        parts += [n for p in s["phases"] if (n := f"{p['place']}: {p['part']}") not in parts]
    return sections([(logs[i]["label"], logs[i]["members"][logs[i]["healer"]]["spec"], counted[i], v) for i, v in by.items()], parts)
