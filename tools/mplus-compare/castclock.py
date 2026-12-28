"""When creatures cast: the seconds from a creature's first strike to its first cast of an ability, and from one cast of it to the next.

A creature's first strike is the first blow between it and the party (`places.Side`'s life), and the first after a wipe. A cast is timed at its
begin: the begin of its cast bar, or the cast itself where a side has no begin of it. Our rows hold a cast bar's casts alone; an ability of which
a side has no cast is read, on both sides alike, from its direct hits on the members, hits close together being one use.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import bisect
from collections import defaultdict

MC = None
BAR_S = 15.0        # a finished cast this soon after a begin belongs to that cast
USE_S = 1.5         # begins, or hits, of one ability by one creature closer than this are one use
AHEAD_S = 5.0       # a cast this long before the first strike still belongs to the fight
LEAST = 2           # an ability is listed with this many uses on the two sides together


def begins(rows):
    """The seconds at which casts begin, of the rows [(s, whether it is a begin)] of one ability of one creature. A finished cast is one of its own
    only without a begin near: beside a cast bar a log also has the casts that carry its effect, other spells of the ability's name."""
    bars = [t for t, begin in rows if begin]
    return uses([*bars, *(t for t, begin in rows if not begin and not any(b - USE_S <= t <= b + BAR_S for b in bars))])


def uses(times):
    """The first of every run of `times` whose steps are under USE_S."""
    times = sorted(times)
    return [t for i, t in enumerate(times) if not i or t - times[i - 1] >= USE_S]


def starts(life, wipes):
    """The first strikes of a creature with the spans `life`: its first, and the first after each wipe."""
    out = [life[0][0]]
    for w in sorted(wipes):
        after = next((a for a, _ in life if a > w), None)
        if after is not None and after != out[-1]:
            out.append(after)
    return out


def clock(side, times):
    """{(creature's name, ability): (first [s], repeat [s], creatures' fights)} of `times` {(creature, ability): [s]} on one side."""
    fights, of, out = {}, defaultdict(int), {}
    for key, (name, life) in side["fights"].items():
        fights[key] = starts(life, side["wipes"])
        of[name] += len(fights[key])
    for (key, ability), at in times.items():
        if key not in fights:
            continue
        by = defaultdict(list)
        for t in at:
            i = bisect.bisect_right(fights[key], t + AHEAD_S) - 1
            if i >= 0:
                by[i].append(t)
        name = side["fights"][key][0]
        first, repeat, _ = out.setdefault((name, ability), ([], [], of[name]))
        for i, v in by.items():
            first.append(v[0] - fights[key][i])
            repeat += [b - a for a, b in zip(v, v[1:])]
    return out


def read(side, call):
    """({(creature, ability): [s]} by its casts, the same by its direct hits) of one side."""
    rows, hits = defaultdict(list), defaultdict(list)
    for t, key, spell, begin in side["casts"]:
        rows[key, call(spell)].append((t, begin))
    for t, key, spell in side["direct"]:
        hits[key, call(spell)].append(t)
    return {k: begins(v) for k, v in rows.items()}, {k: uses(v) for k, v in hits.items()}


def compare(log, keys, call):
    """([(creature, ability, "casts" or "hits", the log's `clock` row, ours)], the abilities only the log's casts tell of)."""
    sides = [[(s, *read(s, call)) for s in group] for group in ([log], keys)]
    known = [{(s["fights"][k][0], a) for s, casts, _ in group for k, a in casts if k in s["fights"]} for group in sides]
    struck = [{(s["fights"][k][0], a) for s, _, hits in group for k, a in hits if k in s["fights"]} for group in sides]
    out, unread = [], []
    for name, ability in sorted(known[0] | known[1] | struck[0] | struck[1]):
        pair = name, ability
        how = "casts" if pair in known[1] and (pair in known[0] or pair not in struck[0]) else "hits"
        if how == "hits" and pair not in struck[0] | struck[1]:
            unread.append(pair)
            continue
        got = []
        for group in sides:
            first, repeat, of = [], [], 0
            for s, casts, hits in group:
                times = {k: v for k, v in (casts if how == "casts" else hits).items() if k[1] == ability and s["fights"].get(k[0], ("",))[0] == name}
                a, b, _ = clock(s, times).get(pair, ([], [], 0))
                first, repeat = first + a, repeat + b
                of += sum(len(starts(life, s["wipes"])) for n, life in s["fights"].values() if n == name)
            got.append((first, repeat, of))
        if sum(len(first) + len(repeat) for first, repeat, _ in got) >= LEAST:
            out.append((name, ability, how, *got))
    return out, unread


def section(log, keys, call, top):
    found, unread = compare(log, keys, call)
    sec = MC.Section(f"creature-casts-{log['label']}", f"log {log['label']}: when creatures cast, seconds from their first strike and from cast to cast; log / ours over {len(keys)} keys")
    sec.sources += ["first strike: the first blow between the creature and the party, and the first after a wipe; a cast is timed at its begin; medians, with their counts",
                    "read from `casts`: a log's enemy casts, our enemy_cast_begin and enemy_cast rows (written for a cast with a cast bar alone); `hits`: an ability "
                    f"one side has no cast of, by its direct hits on members on both sides, hits under {USE_S:g} s apart being one use",
                    "cast by: the creatures' fights in which it was cast, of all; one that ends before the cast counts in no median"]
    middle = MC.med

    def apart(row):
        return max((abs(middle(a) - middle(b)) for a, b in zip(row[3][:2], row[4][:2]) if a and b), default=-1)
    pair = lambda a, b, d: " / ".join("-" if v is None else f"{v:.{d}f}" for v in (a, b))  # noqa: E731
    sec.table(f"The casts of creatures, the {top} whose times differ most", ["creature", "ability", "read from", "cast by", "first cast s", "of", "repeat s", "of"],
              [[name, ability, how, f"{len(a[0])} of {a[2]} / {len(b[0])} of {b[2]}", pair(middle(a[0]), middle(b[0]), 1), pair(len(a[0]), len(b[0]), 0),
                pair(middle(a[1]), middle(b[1]), 1), pair(len(a[1]), len(b[1]), 0)]
               for name, ability, how, a, b in sorted(found, key=lambda r: (-apart(r), r[:2]))[:top]])
    if unread:
        sec.notes.append("cast in the log, of which ours has neither a cast row nor a hit (enemy_cast is not written for a cast without a cast bar): "
                         + ", ".join(f"{name}: {ability}" for name, ability in unread))
    return sec
