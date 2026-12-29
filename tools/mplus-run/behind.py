"""Where a key falls behind its own log: what `mplus-run report`'s "Damage by place and part" reads from a log's seconds and from ours, and its
"Pulls no log makes" and "Presses".

Seconds are the key's clock, a log's too (`RefFight.fs`).
"""
import bisect
import math
from collections import Counter, defaultdict, namedtuple


SLOT_S = .7             # casts nearer than this are one press: one per global cooldown
GCD_S = 1.5
IDLE_OVER_S = 2.0       # a gap between presses over this is idle for its seconds past a global cooldown
FIRST_FIGHT_S = 20      # the first gather's fight is the first stretch of fight at least this long
TOP = 3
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

def log_timeline(damage, spec_of):
    """{second: [creatures struck, {entry: damage}, {spec: damage}]} of the frame of a log's hits: a plan generator (tables.py)."""
    from polars import col
    x = damage.lazy().filter(col("amount") != 0).with_columns(s=col("t").cast(int).clip(0)).with_row_index("n")
    got = yield dict(
        count=x.group_by("s").agg(col("target").n_unique(), n=col("n").min()).sort("n").select("s", "target"),
        entries=x.group_by("s", "entry").agg(col("amount").sum(), n=col("n").min()).sort("n").select("s", "entry", "amount"),
        guids=x.group_by("s", "guid").agg(col("amount").sum(), n=col("n").min()).sort("n").select("s", "guid", "amount"))
    by, specs = defaultdict(dict), defaultdict(Counter)
    for s, entry, amount in got["entries"].rows():
        by[s][str(entry)] = amount
    for s, g, amount in got["guids"].rows():
        specs[s][spec_of(g)] += amount
    return {str(s): [n, by[s], dict(specs[s])] for s, n in got["count"].rows()}


def log_window(log, start, seconds):
    """A log's `seconds` from second `start`: its damage, by entry and by spec, the creatures struck per second, those in the fight and those
    killed, the enemy forces added and the idle seconds per spec."""
    lo, hi = round(start), round(start + seconds)
    by, specs, struck = Counter(), Counter(), 0
    for s in range(lo, hi):
        if got := log["timeline"].get(str(s)):
            struck += got[0]
            by.update(got[1])
            specs.update(got[2])
    alive, forces, need = log["alive"][lo:hi], log["reach"]["forces"], log["forces_need"]
    had = lambda t: next((total for u, total in reversed(forces) if u < t), 0)
    return dict(start=start, seconds=seconds, damage=sum(by.values()), struck_s=struck / max(1, hi - lo), by=dict(by), specs=dict(specs),
                alive=sum(alive) / max(1, len(alive)), killed=bisect.bisect_left(log["killed"], start + seconds) - bisect.bisect_left(log["killed"], start),
                forces_pct=100 * (had(start + seconds) - had(start)) / need if need else None,
                idle={spec: bisect.bisect_left(v, hi) - bisect.bisect_left(v, lo) for spec, v in log["idle"].items()}, dead={})


def log_clock(timeline, ours, end):
    """(the log's damage up to second `end`, the second a key with `ours` damage is behind it: `end` less the second the log had dealt as much)."""
    total, theirs, at = 0, 0, None
    for s, got in sorted((int(s), v) for s, v in timeline.items()):
        n = sum(got[1].values())
        total += n
        if s < end:
            theirs += n
        if at is None and ours and total >= ours:
            at = s
    return theirs, None if at is None else end - at


def walked(on, positions, spawn_of, lo, hi):
    """Seconds lo to hi of a key: the damage by "spawn|entry", the tank's yards and its first and last place."""
    by, yd, start, stop, previous = Counter(), 0.0, None, None, None
    for target, entry, amount in on[lo, hi]:
        by[f"{spawn_of.get(target, 0)}|{entry}"] += amount
    for t, x, y in positions:
        if lo <= t < hi:
            start, stop = start or (x, y), (x, y)
            if previous and t - previous[0] <= 6 and math.dist(previous[1:], (x, y)) <= 30 * max(t - previous[0], .1):
                yd += math.dist(previous[1:], (x, y))
        previous = (t, x, y)
    return dict(by=dict(by), yd=yd, at=(start, stop))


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


def explain(key, part, lo, hi, by_log, names, places_at):
    """What explains a loss in the seconds lo to hi of a key, of which `part` is what `walked` gives: what we struck, what the log struck,
    the tank's walk, the stands and waits."""
    name = lambda entry: names.get(str(entry), str(entry))
    mine = []
    for k, n in Counter(part["by"]).most_common(TOP):
        spawn, entry = k.split("|")
        mine.append(f"{name(entry)} {spawn} {n / 1e6:.0f}" if spawn != "0" else f"{name(entry)} {n / 1e6:.0f}")
    walk = f"{part['yd']:.0f} yd"
    if part["at"][0]:
        walk += f", {places_at(lo)} ({part['at'][0][0]:.0f},{part['at'][0][1]:.0f}) to {places_at(hi - 1)} ({part['at'][1][0]:.0f},{part['at'][1][1]:.0f})"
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
    return [", ".join(mine) or "-", ", ".join(f"{name(e)} {n / 1e6:.0f}" for e, n in Counter(by_log).most_common(TOP)) or "-", walk,
            "; ".join(words) or "-"]


def places_of(key):
    starts = sorted((p["start"], p["place"]) for p in key["places"])
    return lambda t: next((n for a, n in reversed(starts) if a <= t), "start")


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
