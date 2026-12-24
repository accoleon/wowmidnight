"""Where a key falls behind its own log: `mplus-run report`'s "Damage over the clock", "Pulls no log makes" and "Presses".

Seconds are the key's clock. A log's are moved onto it (`places.log_shift`).
"""
import bisect
import math
from collections import Counter, defaultdict, namedtuple


BIN_S = 30
BAD_SHARE = .25         # a bin is bad when ours deals less than the log by this share of the log's mean bin
STRETCHES = 3           # the stretches of a key that are listed
SLOT_S = .7             # casts nearer than this are one press: one per global cooldown
GCD_S = 1.5
IDLE_OVER_S = 2.0       # a gap between presses over this is idle for its seconds past a global cooldown
FIRST_FIGHT_S = 20      # the first gather's fight is the first stretch of fight at least this long
TOP = 3
MIN_BIN_S = 5           # a shorter last bin of a key is left out
# Casts the logs list that no player presses, and the game does not mark `fake`: what the dungeon puts on a player.
ENVIRONMENT = {1235841, 1266193, 1233904, 1252825, 1250701}
# Casts another ability triggers that the logs do not mark `fake`: spec -> [(the triggering casts or None for always, the casts they
# trigger, seconds after the trigger)]. A Bladestorm casts Mortal Strike for as long as it spins; Crusading Strikes is the swing.
TRIGGERED = {"Warrior-Arms": [({446035, 227847}, {12294}, 4.0)], "Paladin-Retribution": [(None, {408385}, 0.0)]}
NOT_STANDING = ("moves", "fight")

Spot = namedtuple("Spot", "entry id x y")       # where a spawn of our rows began to fight, as `corridor.match_spawns` reads one
Contact = namedtuple("Contact", "entry t x y")


# ---------------------------------------------------------------- presses

def pressed(spec, casts):
    """The second of every press of [(second, spell, fake)] of one member: a cast no other ability triggered, one per SLOT_S."""
    casts = sorted((t, s) for t, s, fake in casts if not fake and s not in ENVIRONMENT)
    drop = set()
    for triggers, spells, within in TRIGGERED.get(spec, ()):
        at = [t for t, s in casts if triggers and s in triggers]
        for i, (t, s) in enumerate(casts):
            k = bisect.bisect_right(at, t + .05) - 1
            if s in spells and (triggers is None or k >= 0 and t - at[k] <= within):
                drop.add(i)
    out, last = [], -math.inf
    for i, (t, _) in enumerate(casts):
        if i not in drop and t - last >= SLOT_S:
            out.append(t)
            last = t
    return out


def cut(spans_, holes):
    """`spans_` without the seconds in `holes`."""
    out = list(spans_)
    for x, y in holes:
        out = [p for a, b in out for p in ((a, min(b, x)), (max(a, y), b)) if p[1] > p[0]]
    return out


def idle_of(times, spans_):
    """(presses, seconds, idle seconds) inside the spans; the ends of a span bound a gap as a press does."""
    n, seconds, idle = 0, 0.0, 0.0
    for a, b in spans_:
        inside = times[bisect.bisect_left(times, a):bisect.bisect_right(times, b)]
        n, seconds = n + len(inside), seconds + b - a
        marks = [a, *inside, b]
        idle += sum(y - x - GCD_S for x, y in zip(marks, marks[1:]) if y - x > IDLE_OVER_S)
    return n, seconds, idle


def press_rows(members, blows, dead=(), end=math.inf):
    """[{id, spec, first: (presses, seconds, idle), all: ...}] of [(id, spec, [press seconds])] up to second `end`. `blows`: the fight
    stretches of that side; `dead`: (id, from, to), left out of the member's seconds."""
    fights = [(a, min(b, end)) for a, b in blows if min(b, end) > a]
    first = next(([s] for s in fights if s[1] - s[0] >= FIRST_FIGHT_S), fights[:1])
    out = []
    for who, spec, times in members:
        down = [(a, b) for g, a, b in dead if g == who]
        out.append(dict(id=who, spec=spec, first=idle_of(times, cut(first, down)), all=idle_of(times, cut(fights, down))))
    return out


# ---------------------------------------------------------------- damage over the clock

def log_timeline(damage):
    """{second: [creatures struck, {entry: damage}]} of a log's hits."""
    by, hit = defaultdict(Counter), defaultdict(set)
    for x in damage:
        if x.amount:
            s = max(0, int(x.t))
            by[s][str(x.entry)] += x.amount
            hit[s].add(x.target)
    return {str(s): [len(hit[s]), dict(by[s])] for s in by}


def our_bins(damage, positions, spawn_of, end):
    """Per BIN_S of the key: damage, (second, creature) pairs struck, damage by "spawn|entry", the tank's yards and its first and last place."""
    out = [dict(damage=0, struck=0, by=Counter(), yd=0.0, start=None, stop=None) for _ in range(max(1, math.ceil(end / BIN_S)))]
    hit = set()
    for x in damage:
        if x.amount and 0 <= x.t < end:
            b = out[int(x.t // BIN_S)]
            b["damage"] += x.amount
            b["by"][f"{spawn_of.get(x.target, 0)}|{x.entry}"] += x.amount
            hit.add((int(x.t), x.target))
    for s, _ in hit:
        out[s // BIN_S]["struck"] += 1
    previous = None
    for t, x, y in positions:
        if not 0 <= t < end:
            continue
        b = out[int(t // BIN_S)]
        b["start"], b["stop"] = b["start"] or (x, y), (x, y)
        if previous and t - previous[0] <= 6 and math.dist(previous[1:], (x, y)) <= 30 * max(t - previous[0], .1):
            b["yd"] += math.dist(previous[1:], (x, y))
        previous = (t, x, y)
    return [b | {"by": dict(b["by"])} for b in out]


def holdups(rows, approach, end):
    """[(from, to, what, detail)] the party stood or was held by; an instant has from == to."""
    out = []
    stands = [(t, why) for t, _, kind, _, why in rows.reasons if kind == "pull.stand_reason"]
    for (t, why), (u, _) in zip(stands, stands[1:] + [(end, "")]):
        if why not in NOT_STANDING and u > t:
            out.append((t, u, "reason none" if why in ("", "none") else why, ""))
    held = None
    for t, _, kind, result, why in rows.reasons:
        if kind == "pull.healer_hold":
            if result == "held":
                held = held or (t, " ".join(why.split()[:3]))
            elif result in ("ready", "gave_up") and held:
                out.append((held[0], t, "healer hold" + (", gave up" if result == "gave_up" else ""), held[1]))
                held = None
        elif kind == "pull.chain" and result == "way_pull":
            out.append((t, t, "way_pull", ""))
    if held:
        out.append((held[0], end, "healer hold", held[1]))
    out += [(t, t, f"approach {result}", f"{name} {spawn}" if name else "") for t, result, name, spawn in approach if result == "blocked"]
    return sorted(out)


def curve(key, log, names):
    """Per bin of a key beside its log: {from, to, ours, log, struck_ours, struck_log, behind, ...}."""
    seconds = {int(s): v for s, v in log["timeline"].items()}
    clock, total = [], 0
    for s in sorted(seconds):
        total += sum(seconds[s][1].values())
        clock.append((total, s))
    totals = [c for c, _ in clock]
    out, ran, other = [], 0, 0
    for i, b in enumerate(key["bins"]):
        lo, hi = i * BIN_S, min((i + 1) * BIN_S, key["end"])
        if hi - lo < MIN_BIN_S:
            break
        theirs, struck, by = 0, 0, Counter()
        for s in range(lo, math.ceil(hi)):
            if s in seconds:
                n, got = seconds[s]
                struck += n
                by.update(got)
                theirs += sum(got.values())
        ran, other = ran + b["damage"], other + theirs
        k = bisect.bisect_left(totals, ran)
        behind = hi - clock[k][1] if ran and k < len(clock) else None
        out.append(dict(start=lo, stop=hi, ours=b["damage"], log=theirs, ran_ours=ran, ran_log=other, behind=behind, struck_ours=b["struck"] / (math.ceil(hi) - lo),
                        struck_log=struck / (math.ceil(hi) - lo), by_log=dict(by), by_ours=b["by"], yd=b["yd"], at=(b["start"], b["stop"])))
    return out


def stretches(bins):
    """[(first bin, last bin, lost)] of neighbouring bad bins, the most lost first."""
    if not bins:
        return []
    bad = BAD_SHARE * sum(b["log"] for b in bins) / len(bins)
    out, open_ = [], None
    for i, b in enumerate(bins):
        lost = b["log"] - b["ours"]
        if lost > 0 and lost >= bad:
            if open_:
                open_[1], open_[2] = i, open_[2] + lost
            else:
                open_ = [i, i, lost]
                out.append(open_)
        else:
            open_ = None
    return sorted(map(tuple, out), key=lambda x: (-x[2], x[0]))


def stretch_row(key, bins, a, b, lost, names, places_at):
    part = bins[a:b + 1]
    lo, hi = part[0]["start"], part[-1]["stop"]
    ours, theirs = Counter(), Counter()
    for x in part:
        ours.update(x["by_ours"])
        theirs.update(x["by_log"])
    name = lambda entry: names.get(str(entry), str(entry))
    mine = []
    for k, n in ours.most_common(TOP):
        spawn, entry = k.split("|")
        mine.append(f"{name(entry)} {spawn} {n / 1e6:.0f}" if spawn != "0" else f"{name(entry)} {n / 1e6:.0f}")
    seconds = hi - lo
    ends = [x["at"] for x in part if x["at"][0]]
    walk = f"{sum(x['yd'] for x in part):.0f} yd"
    if ends:
        walk += f", {places_at(lo)} ({ends[0][0][0]:.0f},{ends[0][0][1]:.0f}) to {places_at(hi - 1)} ({ends[-1][1][0]:.0f},{ends[-1][1][1]:.0f})"
    off = sum(s["walked"] for s in (key["off_route"]["walk"] or {}).get("stretches", []) if s["from"] < hi and s["to"] > lo)
    if off >= 5:
        walk += f", {off:.0f} yd of an off-route stretch"
    held = [(t, u) for t, u, what, _ in key["holdups"] if what.startswith("healer hold")]
    spent = Counter()
    for t, u, what, detail in key["holdups"]:
        d = min(u, hi) - max(t, lo)
        if d > 0 and not (what == "healers" and any(a < u and b > t for a, b in held)):     # the hold says the same and whom
            spent[what, detail] += d
    words = [f"{what} {d:.0f} s" + (f" ({detail})" if detail else "") for (what, detail), d in spent.most_common(TOP) if d >= 1]
    instants = Counter((what, detail) for t, u, what, detail in key["holdups"] if t == u and lo <= t < hi)
    words += [what + (f" {detail}" if detail else "") + (f" x{n}" if n > 1 else "") for (what, detail), n in instants.most_common(TOP)]
    return [f"{lo}-{hi:.0f}", f"{lost / 1e6:.0f}", f"{sum(x['ours'] for x in part) / 1e6:.0f} / {sum(x['log'] for x in part) / 1e6:.0f}",
            f"{sum(x['struck_ours'] * (x['stop'] - x['start']) for x in part) / seconds:.1f} / {sum(x['struck_log'] * (x['stop'] - x['start']) for x in part) / seconds:.1f}",
            ", ".join(mine) or "-", ", ".join(f"{name(e)} {n / 1e6:.0f}" for e, n in theirs.most_common(TOP)) or "-", walk, "; ".join(words) or "-"]


def places_of(key):
    starts = sorted((p["start"], p["place"]) for p in key["places"])
    return lambda t: next((n for a, n in reversed(starts) if a <= t), "start")


def damage_sections(level, keys, logs, names, table):
    """(the ranked stretches, the curves key by key) of the keys of one level; `logs`: key label -> its log's (run, tables)."""
    have = [(k, *logs[k["key"]]) for k in keys if k["key"] in logs and logs[k["key"]][1].get("timeline")]
    if not have:
        return [], []
    head, ranked, full = [], [], []
    for key, run, log in have:
        bins = curve(key, log, names)
        if not bins:
            continue
        found = stretches(bins)
        last = bins[-1]
        behind = "-" if last["behind"] is None else f"{last['behind']:.0f}"
        head.append([key["key"], run, f"{last['ran_ours'] / 1e6:.0f} / {last['ran_log'] / 1e6:.0f}", f"{last['stop']:.0f}", behind,
                     ", ".join(f"{bins[a]['start']}-{bins[b]['stop']:.0f} s {-lost / 1e6:.0f} M" for a, b, lost in found[:TOP]) or "-"])
        ranked += [(lost, key["key"], stretch_row(key, bins, a, b, lost, names, places_of(key))) for a, b, lost in found[:STRETCHES]]
        row = lambda f: [f(x) for x in bins]
        full += [f"### {key['key']} beside log {run}", ""] + table(["from s"] + [str(x["start"]) for x in bins], [
            ["ours M"] + row(lambda x: f"{x['ours'] / 1e6:.0f}"),
            ["log M"] + row(lambda x: f"{x['log'] / 1e6:.0f}"),
            ["ours - log M"] + row(lambda x: f"{(x['ours'] - x['log']) / 1e6:+.0f}"),
            ["total ours - log M"] + row(lambda x: f"{(x['ran_ours'] - x['ran_log']) / 1e6:+.0f}"),
            ["s behind"] + row(lambda x: "-" if x["behind"] is None else f"{x['behind']:.0f}"),
            ["struck per s, ours"] + row(lambda x: f"{x['struck_ours']:.1f}"),
            ["struck per s, log"] + row(lambda x: f"{x['struck_log']:.1f}")])
    top = [f"## Damage over the clock, +{level}", "",
           f"Party damage on creatures (pets with their owners) in each {BIN_S} s of the key's clock, beside the key's own log over the same seconds. "
           f"`s behind`: the second a key is at less the second its log had dealt as much. A bin is bad when ours is short by {100 * BAD_SHARE:.0f} % "
           "of the log's mean bin; neighbouring bad bins are one stretch. Every bin: *Damage over the clock, key by key*.", ""]
    top += table(["key", "log", "damage M, ours / log", "to s", "s behind", "the largest losses"], head)
    if ranked:
        top += [f"The stretches by the damage lost ({STRETCHES} of each key):", ""]
        top += table(["key", "s", "lost M", "ours / log M", "struck per s, ours / log", "we struck (spawn, M)", "the log struck (M)", "the tank's walk", "stands and waits"],
                     [[k, *r] for _, k, r in sorted(ranked, key=lambda x: (-x[0], x[1]))])
    return top, [f"## Damage over the clock, key by key, +{level}", ""] + full


# ---------------------------------------------------------------- pulls no log makes

def unlogged(sets_keys, log_contacts, match):
    """{spawn id: {entry}} of the spawns our keys fought that no log's creatures are. `sets_keys`: every key of every set, whose first
    places of each spawn are what `match` (corridor.match_spawns) holds a log's creatures against."""
    spots = [Spot(f["entry"], f["spawn"], f["x"], f["y"]) for k in sets_keys for f in k["fought"] if f["x"] is not None]
    seen = set()
    for contacts in log_contacts:
        seen.update(match([Contact(*c) for c in contacts], spots))
    return {s.id for s in spots} - seen


def pull_section(keys, sets, main, spawns, table):
    """The table of the main set's fights with `spawns`, one row per spawn."""
    by = defaultdict(list)
    for k in keys:
        for f in k["fought"]:
            if f["spawn"] in spawns:
                by[f["spawn"]].append((k["key"], f))
    out = ["## Pulls no log makes", "", f"Spawns the parties of {main} fight that neither the key's own log nor any other stored log of the dungeon has a creature of "
           "(a log's creature is the spawn of its entry nearest to where it was first seen). Per key: the second the fight began, the seconds the creature was fought, "
           "why it was pulled.", ""]
    if not by:
        return out + ["None.", ""]
    old = {n: s["keys"] for n, s in sets.items() if n != main}
    rows = []
    for spawn, got in sorted(by.items(), key=lambda x: (-sum(f["seconds"] for _, f in x[1]), x[0])):
        health = max((f["health"] or 0 for _, f in got), default=0)
        rows.append([got[0][1]["name"], spawn, f"{health / 1e6:.1f}" if health else "-", f"{len({k for k, _ in got})}/{len(keys)}"]
                    + [f"{sum(any(f['spawn'] == spawn for f in k['fought']) for k in ks)}/{len(ks)}" for ks in old.values()]
                    + [f"{sum(f['seconds'] for _, f in got) / len(got):.0f}",
                       "; ".join(f"{k} {f['t']:.0f} s ({f['seconds']:.0f} s, {f['reason']})" for k, f in sorted(got, key=lambda x: x[1]["t"]))])
    return out + table(["creature", "spawn", "health M", "keys"] + [f"keys of {n}" for n in old] + ["mean s fought", "per key"], rows)


# ---------------------------------------------------------------- the press tables

def rate(x):
    n, seconds, idle = x
    return "-" if not seconds else f"{60 * n / seconds:.0f}/min, {100 * idle / seconds:.0f} %"


def count(x):
    n, seconds, idle = x
    return f"{n} in {seconds:.0f} s, idle {idle:.0f}"


def total(rows):
    return [sum(r[i] for r in rows) for i in range(3)]


def press_sections(level, keys, logs, table):
    """(the sum per spec, the rows key by key); `logs`: key label -> its log's (run, tables). A log is counted to the second its key is."""
    pairs = []
    for k in keys:
        if k["key"] not in logs:
            continue
        run, log = logs[k["key"]]
        theirs = {p["spec"]: p for p in press_rows(log.get("presses") or [], log.get("blows") or [], end=k["end"])}
        pairs += [(k["key"], run, p, theirs[p["spec"]]) for p in k["presses"] if p["spec"] in theirs]
    if not pairs:
        return [], []
    by = defaultdict(list)
    for _, _, mine, log in pairs:
        by[mine["spec"]].append((mine, log))
    head = [f"## Presses, +{level}", "",
            f"A press is a cast no other ability triggered, one per global cooldown ({SLOT_S} s apart). Idle: a gap between presses over {IDLE_OVER_S:.0f} s, "
            f"less {GCD_S} s. Over the first gather's fight (the first fight of {FIRST_FIGHT_S} s and more of each side) and over all fight seconds, a log to the second its key is read to; ours "
            "without the member's dead seconds, a log's deaths are not told apart. Cells: presses a minute, share of the seconds idle. Summed over the keys.", ""]
    head += table(["spec", "keys", "first gather: log", "first gather: ours", "all fights: log", "all fights: ours"],
                  [[spec, len(v), rate(total([x["first"] for _, x in v])), rate(total([x["first"] for x, _ in v])), rate(total([x["all"] for _, x in v])),
                    rate(total([x["all"] for x, _ in v]))] for spec, v in sorted(by.items())])
    full = [f"## Presses, key by key, +{level}", "", "Cells: presses in the seconds counted, idle seconds.", ""]
    full += table(["key", "log", "spec", "first gather: log", "first gather: ours", "all fights: log", "all fights: ours"],
                  [[k, run, mine["spec"], count(log["first"]), count(mine["first"]), count(log["all"]), count(mine["all"])] for k, run, mine, log in pairs])
    return head, full
