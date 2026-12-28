"""The damage the members take from creatures, each key beside the log its route was read from, split into factors that multiply up to it:
the seconds the creature is alive, its hits (or swings) a second alive, the share of them that lands and the size of one that lands. Beside
them the size of a hit before armor and every reduction, and the creature an ability comes from on each side.

Damage is before absorbs and after armor and every other reduction (a log's amount + overkill + absorbed + blocked, ours `original`), so what
a shield or Stagger takes counts alike on both sides; Stagger's own ticks have no creature as their source and are no part of it. A creature is
alive in its spans of `places.Side`. A difference in damage is shared among the factors by their logarithms: the shares add up to it exactly.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import bisect
import math
from collections import Counter, defaultdict
from pathlib import Path

import castclock
import phases
import timeline

arc, places = phases.arc, phases.places
MC = None
FACTORS = ("alive", "hits", "lands", "size")
WHO = ("tank", "others")
SWING = 0
LANDS_WCL = (1, 2, 3, 4, 5, 6)      # hit, critical, absorbed, blocked, critically blocked, glancing
OUTCOMES = ("hit", "dodge", "parry", "miss")
BRAWLER = 195630                    # Elusive Brawler
BANDS = ((0, 0, "0"), (1, 2, "1-2"), (3, 5, "3-5"), (6, 10, "6-10"), (11, math.inf, "11 and more"))
SOURCE_SHARE = 0.1                  # a creature with this share of an ability's hits on one side and none on the other makes a difference
BEHIND_S = 1.0                      # a log's creature and tank are placed by samples at most this far from the swing
UNIT = 1e6


# ---------------------------------------------------------------- pure counting

def worth(a, b):
    """The difference in damage from side a to side b, by factor. Each side is (seconds alive, hits, hits that land, damage). Without damage on
    a side the first factor that is missing there has all of it."""
    factors = [(s, n / s if s else 0, l / n if n else 0, d / l if l else 0) for s, n, l, d, *_ in (a, b)]
    out = [0.0] * len(FACTORS)
    if a[3] and b[3]:
        mean = a[3] if a[3] == b[3] else (b[3] - a[3]) / math.log(b[3] / a[3])
        return [mean * math.log(y / x) for x, y in zip(*factors)]
    if a[3] or b[3]:
        out[next(i for i, v in enumerate(factors[bool(a[3])]) if not v)] = b[3] - a[3]
    return out


def unreduced(original, clean, versatility, auras):
    """A swing's damage before armor and every reduction, from our row: `original` is after both, `clean` what armor (and a block) took,
    `versatility` and `auras` ("spell:percent,...") the factors ahead of armor. None without a factor to undo by."""
    factor = 1 - (versatility or 0) / 100
    for aura in (auras or "").split(","):
        factor *= 1 + (int(aura.split(":")[1]) / 100 if aura else 0)
    return (original + clean) / factor if factor > 0 else None


def whose(a, b):
    """How the creatures {(name, entry): hits} an ability comes from differ between the two sides: "differs" (none in common), "in part" (one with
    SOURCE_SHARE of a side's hits has none on the other), "" (not at all, or it hits on one side only)."""
    if not a or not b:
        return ""
    if not set(a) & set(b):
        return "differs"
    alone = [n / sum(x.values()) for x, y in ((a, b), (b, a)) for k, n in x.items() if k not in y]
    return "in part" if max(alone, default=0) >= SOURCE_SHARE else ""


def before(track, t):
    """The last value of [(t, value)] ahead of t: what a swing of that moment met."""
    i = bisect.bisect_left(track, t, key=lambda r: r[0])
    return track[i - 1][1] if i else 0


def from_behind(tank, creature):
    """Whether a creature at (x, y) is behind a tank at (x, y, heading)."""
    return math.cos(math.atan2(creature[1] - tank[1], creature[0] - tank[0]) - tank[2]) < 0


def overlap(spans, a, b):
    return sum(max(0.0, min(b, y) - max(a, x)) for x, y in spans)


# ---------------------------------------------------------------- reading

def finished(read):
    """{place: (from, to)} of the phases a side is done with: another follows, or its creatures are dead."""
    ended = {x["name"]: x["end"] for x in read if x["died"]}
    return {name: (a, ended[name] if b is None else b) for name, a, b in phases.bounds(read) if b is not None or name in ended}


def a_side(label, log, tank, members, read, fight, hits, creature, stacks, loose, names, clock=None, entry=None, casts=(), direct=(), wipes=()):
    """`hits`: [(s, member, creature, its name, spell, outcome, damage, from behind or None, damage before every reduction or None)]; `entry`:
    {creature: its entry}; `casts`: [(s, creature, spell, whether it begins)]; `direct`: [(s, creature, spell)] of the hits that are no ticks."""
    return dict(label=label, log=log, tank=tank, members=members, places=finished(read), order=[x["name"] for x in read], hits=sorted(hits, key=lambda h: h[0]),
                lives=[(creature[g], v) for g, v in fight.life.items() if creature.get(g)], stacks=stacks, loose=loose, names=names, clock=clock,
                entry=entry or {}, casts=casts, direct=direct, wipes=wipes, fights={g: (creature[g], v) for g, v in fight.life.items() if creature.get(g) and v})


def read_log(selector, layout_path, cache_dir):
    layout, r = places.Layout(Path(layout_path)), MC.resolve_ref(selector, MC.WclCache(cache_dir))
    players, owner, (actors, abilities) = r.players(), r.owner(), r.master()
    try:
        damage, _, fight = places.log_side(MC, layout, r)
    except places.Fail as e:
        raise MC.Fail(str(e))
    read, _, why = phases.of_log(layout, r, (damage, fight))
    if why:
        raise MC.Fail(f"log {selector} has no phases: {why}")
    tank, hits, loose = next(iter(r.by_role("tank")), None), [], []
    direct = []
    for e in r.events("DamageTaken", "Friendlies"):
        g, src, spell = e.get("targetID"), e.get("sourceID"), e.get("abilityGameID", 0)
        if e["type"] != "damage" or g not in players or src in players or src in owner or spell in MC.REDIRECTS:
            continue
        t, size = r.fs(e["timestamp"]), sum(e.get(k, 0) for k in ("amount", "overkill", "absorbed", "blocked"))
        actor = actors.get(src) or {}
        if not actor.get("gameID"):
            loose.append((t, size))
            continue
        key, spell = f"{src}.{e.get('sourceInstance', 0)}", SWING if spell in timeline.MELEE else spell
        how, behind = "hit" if e["hitType"] in LANDS_WCL else MC.AVOID_WCL.get(e["hitType"], "other"), None
        if g == tank and spell == SWING:
            me, it = r.near(f"{g}.0", t, BEHIND_S), r.near(key, t, BEHIND_S)
            behind = from_behind(me[1:4], it[1:3]) if me and it else None
        hits.append((t, g, key, actor.get("name", ""), spell, how, size, behind, e.get("unmitigatedAmount") or None))
        if spell != SWING and not e.get("tick"):
            direct.append((t, key, spell))
    stacks = []
    for e in r.events("Buffs", "Friendlies", check=False):
        if e.get("abilityGameID") == BRAWLER and e.get("targetID") == tank:
            kind = e["type"]
            if kind in ("applybuff", "removebuff", "applybuffstack", "removebuffstack"):
                stacks.append((r.fs(e["timestamp"]), e["stack"] if kind.endswith("stack") else int(kind == "applybuff")))
    casts = [(r.fs(e["timestamp"]), f"{e.get('sourceID')}.{e.get('sourceInstance', 0)}", e["abilityGameID"], e["type"] == "begincast")
             for e in r.events("Casts", "Enemies") if e["type"] in ("begincast", "cast") and e.get("abilityGameID") not in timeline.MELEE]
    actor = lambda g: actors.get(int(g.split(".")[0])) or {}  # noqa: E731
    creature = {g: actor(g).get("name") for g in fight.life}
    return a_side(str(selector), True, tank, {g: dict(spec=p["spec"], role=p["role"]) for g, p in players.items()}, read, fight, hits, creature, stacks, loose,
                  {i: n for i, n in abilities.items() if n}, r.clock(), {h[2]: actor(h[2]).get("gameID", 0) for h in hits}, casts, direct)


def read_key(path, run, instance, layout_path, label):
    layout, db = places.Layout(Path(layout_path)), arc.Archive(f"{path}:{run}")
    key = next(k for k in db.keys(MC.SPEC_NAMES, layout.mode) if k.instance == instance)
    rows, ours = db.read(key), MC.Ours(str(path))
    fight = places.Side(layout, rows.damage, [x for x in rows.taken if x.entry], rows.end)
    read, _, why = phases.of_key(layout, path, key, rows, fight)
    if why:
        raise MC.Fail(f"key {label} has no phases: {why}")
    lo, hi, marks, tank = key.start_ms, key.start_ms + int(rows.end * 1000), ",".join("?" * len(key.members)), key.role("tank")
    hits, loose, direct, entries = [], [], [], {}
    for t, g, unit, entry, name, spell, outcome, size, front, kind, clean, versatility, auras in ours.q(
            "select d.t, d.guid, u.guid, u.entry, u.name, coalesce(d.spell, 0), d.outcome, coalesce(d.original, 0), d.front, d.kind, d.clean, d.vers_dr / 1000.0, d.taken_auras from damage_taken d left join unit u on u.id=d.source "
            f"where d.guid in ({marks}) and d.run_id=? and d.t between ? and ? order by d.t", *key.members, run, lo, hi):
        if spell in MC.REDIRECTS:
            continue
        if not unit:
            loose.append(((t - lo) / 1000, size))
        elif entry:
            how = "hit" if outcome not in MC.NO_HIT_OURS else outcome
            # a critical swing is left out: `clean` is what armor took ahead of its doubling
            whole = unreduced(size, clean, versatility, auras) if how == "hit" and outcome != "crit" and clean is not None else None
            hits.append(((t - lo) / 1000, g, unit, name, spell, how, size if how == "hit" else 0, None if front is None or g != tank or spell != SWING else not front, whole))
            entries[unit] = entry
            if spell != SWING and kind == "spell":
                direct.append(((t - lo) / 1000, unit, spell))
    stacks = [((t - lo) / 1000, 0 if what == 2 else n or 1) for t, what, n in ours.q(
        "select t, what, stacks from member_aura where guid=? and run_id=? and spell=? and t between ? and ? order by id", tank, run, BRAWLER, lo, hi)] \
        if ours.q("select 1 from sqlite_master where name='member_aura'") else []
    creature, low = {}, {}
    for unit, name, entry, counter in ours.q("select guid, name, entry, low from unit where entry"):
        creature[unit] = name
        if unit in fight.life:
            low[entry, counter] = unit
    casts = [((t - lo) / 1000, low[d["caster_entry"], d["caster_guid"]], d["spell"], what == "enemy_cast_begin")
             for t, _, what, d in ours.kind_rows("Combat", "timeline", ("enemy_cast_begin", "enemy_cast"), lo, hi, run)
             if d.get("instance_id") == instance and (d.get("caster_entry"), d.get("caster_guid")) in low]
    return a_side(label, False, tank, {g: dict(spec=m["spec"], role=m["role"]) for g, m in key.members.items()}, read, fight, hits, creature, stacks, loose, {}, None,
                  entries, casts, direct, rows.wipes)


# ---------------------------------------------------------------- counting

def count(side, common, call):
    """{place: {(who, creature, ability): [hits, hits that land, damage, damage before every reduction, hits it is known of]}} and {place: {creature: seconds alive}} of the places of `common`."""
    dealt, alive = defaultdict(lambda: defaultdict(lambda: [0] * 5)), defaultdict(Counter)
    at = sorted((side["places"][p], p) for p in common)
    starts = [a for (a, _), _ in at]
    for t, g, _, name, spell, how, size, _, whole in side["hits"]:
        i = bisect.bisect_right(starts, t) - 1
        if i >= 0 and t < at[i][0][1]:
            row = dealt[at[i][1]]["tank" if g == side["tank"] else "others", name, call(spell)]
            row[0] += 1
            row[1] += how == "hit"
            row[2] += size
            if whole:
                row[3] += whole
                row[4] += 1
    for (a, b), place in at:
        for name, spans in side["lives"]:
            if s := overlap(spans, a, b):
                alive[place][name] += s
    return dealt, alive


def one_creature(sides):
    """{(who, creature, ability): (who, creatures, ability)}: an ability whose creatures the two sides name differently throughout is one row."""
    held = [defaultdict(set), defaultdict(set)]
    for i, dealt in enumerate(sides):
        for rows in dealt:
            for by in rows.values():
                for _, name, ability in by:
                    held[i][ability].add(name)
    apart = {a: " | ".join(sorted(held[0][a] | held[1][a])) for a in set(held[0]) & set(held[1]) if not held[0][a] & held[1][a]}
    return lambda k: (k[0], apart.get(k[2], k[1]), k[2])


def compare(pairs, call):
    """{place: {(who, creature, ability): (log's sums, our sums)}} over the pairs, each sum (seconds alive, and `count`'s), and
    {place: keys}, and the (creature, ability) without a life to read. The log counts once for each key, in the places that key and the log both
    finished. A creature that is not struck in a place where it hits has no life there: its rows count the seconds of the place on both sides."""
    read = []
    for key, log in pairs:
        common = set(key["places"]) & set(log["places"])
        read.append([(side, common, *count(side, common, call)) for side in (log, key)])
    one = one_creature([[r[i][2] for r in read] for i in (0, 1)])
    never = {one(k)[1:] for sides in read for _, common, dealt, alive in sides for p in common for k in dealt[p] if not sum(alive[p][c] for c in one(k)[1].split(" | "))}
    out, n = defaultdict(lambda: defaultdict(lambda: ([0] * 6, [0] * 6))), Counter()
    for sides in read:
        for place in sides[0][1]:
            n[place] += 1
            merged = [defaultdict(lambda: [0] * 5) for _ in sides]
            named = defaultdict(set)
            for to, (_, _, dealt, _) in zip(merged, sides):
                for k, v in dealt[place].items():
                    named[one(k)].add(k[1])
                    for i, x in enumerate(v):
                        to[one(k)][i] += x
            for k in named:
                for i, (side, _, _, _) in enumerate(sides):
                    a, b = side["places"][place]
                    row = out[place][k][i]
                    row[0] += b - a if k[1:] in never else sum(sides[i][3][place][c] for c in k[1].split(" | "))
                    for j, x in enumerate(merged[i].get(k, (0,) * 5)):
                        row[j + 1] += x
    return out, n, never


def summed(rows):
    return tuple([sum(r[i][j] for r in rows) for j in range(6)] for i in (0, 1))


def origins(pairs, call):
    """{ability: (log's, ours)} of the spells that hit a member in the places both sides finished: `from` {(creature's name, entry): hits}, `ids`,
    and the sums of `count` without the hits. The log counts once for each key."""
    out = defaultdict(lambda: tuple({"from": Counter(), "ids": set(), "sums": [0] * 4} for _ in range(2)))
    for key, log in pairs:
        common = set(key["places"]) & set(log["places"])
        for i, side in enumerate((log, key)):
            spans = sorted(side["places"][p] for p in common)
            begun = [a for a, _ in spans]
            for t, _, unit, name, spell, how, size, _, whole in side["hits"]:
                at = bisect.bisect_right(begun, t) - 1
                if spell == SWING or how != "hit" or at < 0 or t >= spans[at][1]:
                    continue
                x = out[call(spell)][i]
                x["from"][name, side["entry"].get(unit, 0)] += 1
                x["ids"].add(spell)
                for j, v in enumerate((1, size, whole or 0, bool(whole))):
                    x["sums"][j] += v
    return out


def swings(pairs):
    """{place or "all": (log's, ours)} of the tank's swings: Counter of outcomes, `behind` of `placed`, the stacks met, {band: (avoided, swings)}."""
    out = defaultdict(lambda: tuple(dict(how=Counter(), placed=0, behind=0, avoided=0, avoided_behind=0, stacks=[], bands=defaultdict(lambda: [0, 0])) for _ in range(2)))
    for key, log in pairs:
        common = set(key["places"]) & set(log["places"])
        for i, side in enumerate((log, key)):
            for t, g, _, _, spell, how, _, behind, _ in side["hits"]:
                if g != side["tank"] or spell != SWING:
                    continue
                place = next((p for p in common if side["places"][p][0] <= t < side["places"][p][1]), None)
                if place is None:
                    continue
                stack = before(side["stacks"], t) if side["stacks"] else None
                for where in ("all", place):
                    c = out[where][i]
                    c["how"][how] += 1
                    if behind is not None:
                        c["placed"] += 1
                        c["behind"] += behind
                        c["avoided"] += how != "hit"
                        c["avoided_behind"] += behind and how != "hit"
                    if stack is not None:
                        c["stacks"].append(stack)
                        band = c["bands"][next(n for a, b, n in BANDS if a <= stack <= b)]
                        band[0] += how != "hit"
                        band[1] += 1
    return out


# ---------------------------------------------------------------- the report

def two(a, b, digits=1):
    return " / ".join("-" if v is None else f"{v:.{digits}f}" for v in (a, b))


def share(a, b):
    return 100 * a / b if b else None


def factor_cells(a, b, n):
    """The four factors and the size before every reduction, log / ours, the seconds a key."""
    return [two(a[0] / n, b[0] / n, 0), two(*(x[1] / x[0] if x[0] else None for x in (a, b)), 3), two(*(share(x[2], x[1]) for x in (a, b)), 0),
            two(*(x[3] / x[2] / 1000 if x[2] else None for x in (a, b)), 0), two(*(x[4] / x[5] / 1000 if x[5] else None for x in (a, b)), 0)]


def section(log, pairs, call, top):
    found, n, marked = compare(pairs, call)
    spec = log["members"][log["tank"]]["spec"] if log["tank"] in log["members"] else "no tank"
    sec = MC.Section(f"taken-{log['label']}", f"log {log['label']} ({spec}): the damage the members take from creatures, before absorbs; log / ours over {len(pairs)} keys")
    sec.sources += [phases.RULE, "only places both sides finished; the log counts once for each key, in that key's places; M = millions a key",
                    "difference = ours - log, shared among alive (seconds the creature is alive), hits (hits or swings a second alive), lands (share that is not dodged, "
                    "parried, missed or immune) and size (of a hit that lands); the four add up to it"]
    keys, parts = len(pairs), [f"by {f}" for f in FACTORS]
    whole = defaultdict(list)
    for by in found.values():
        for k, v in by.items():
            whole[k].append(v)
    whole = {k: summed(v) for k, v in whole.items()}
    m = lambda v, k: round(v / UNIT / k, 1) + 0.0  # noqa: E731

    def line(rows, k):
        got = [worth(*v) for v in rows]
        a, b = (sum(v[i][3] for v in rows) for i in (0, 1))
        return [m(a, k), m(b, k), m(b - a, k), *(m(sum(g[i] for g in got), k) for i in range(4))]
    table = [["all", keys, who, *line([v for k, v in whole.items() if who in ("all", k[0])], keys)] for who in ("all", *WHO)]
    for place in [p for p in log["order"] if p in found]:
        table += [[place, n[place], who, *line([v for k, v in found[place].items() if k[0] == who], n[place])] for who in WHO]
    sec.table("By place, M a key", ["place", "keys", "who", "log", "ours", "difference", *parts], table)

    def ranked(items):
        return sorted(items, key=lambda x: -abs(x[3][1][3] - x[3][0][3]) / x[1])[:top]
    cols = ["who", "creature", "ability", "log M", "ours M", "difference", *parts, "s alive a key", "a s alive", "lands %", "size, k", "before reductions, k"]
    row = lambda k, v, x: [k[0], k[1] + (" *" if k[1:] in marked else ""), k[2], *line([v], x), *factor_cells(*v, x)]  # noqa: E731
    sec.table("The largest differences over all places", cols, [row(k, v, x) for _, x, k, v in ranked([("all", keys, k, v) for k, v in whole.items()])],
              "* = never struck on a side: alive counts the seconds of the place")
    sec.table("The largest differences of one place", ["place", *cols],
              [[p, *row(k, v, x)] for p, x, k, v in ranked([(p, n[p], k, v) for p, by in found.items() for k, v in by.items()])])
    said = lambda x: ", ".join(f"{name} {entry} ({n / keys:.0f})" for (name, entry), n in x["from"].most_common(3)) + (f", {len(x['from']) - 3} more" if len(x["from"]) > 3 else "") or "-"  # noqa: E731
    order = {"differs": 0, "in part": 1, "": 2}
    each = sorted(((order[whose(a["from"], b["from"])], -(a["sums"][1] + b["sums"][1]), name, a, b) for name, (a, b) in origins(pairs, call).items()), key=lambda r: r[:3])
    shown = [r for i, r in enumerate(each) if r[0] < 2 or i < top]
    sec.table("The creature each ability comes from", ["ability", "spells", "log: creature entry (hits a key)", "ours", "creature", "size, k", "before reductions, k"],
              [[name, "/".join(map(str, sorted(a["ids"] | b["ids"]))), said(a), said(b), next(w for w, n in order.items() if n == how),
                two(*(x["sums"][1] / x["sums"][0] / 1000 if x["sums"][0] else None for x in (a, b)), 0), two(*(x["sums"][2] / x["sums"][3] / 1000 if x["sums"][3] else None for x in (a, b)), 0)]
               for how, _, name, a, b in shown],
              f"differs = no creature in common; in part = a creature with {SOURCE_SHARE:.0%} of a side's hits has none on the other; those first, then by damage")
    sec.notes.append("before reductions: a log's unmitigatedAmount; ours of the swings alone, undone from the row's armor part (`clean`), `vers_dr` and `taken_auras`, critical ones left "
                     "out. A spell's or a tick's `damage_taken` row does not hold it: it would need the damage ahead of the victim's damage-taken modifiers and armor")
    got = swings(pairs)
    rows = []
    for place in ["all", *(p for p in log["order"] if p in got)]:
        a, b = got[place]
        if a["how"] or b["how"]:
            total = [sum(x["how"].values()) for x in (a, b)]
            rows.append([place, two(*(t / (keys if place == "all" else n[place]) for t in total), 0), *(two(*(share(x["how"][h], t) for x, t in zip((a, b), total))) for h in OUTCOMES),
                         two(*(share(x["behind"], x["placed"]) for x in (a, b))), *([two(*(sum(x["stacks"]) / len(x["stacks"]) if x["stacks"] else None for x in (a, b)))] if a["stacks"] and b["stacks"] else [])])
    if rows:
        brawler = bool(got["all"][0]["stacks"] and got["all"][1]["stacks"])
        sec.table("The swings at the tank, log / ours", ["place", "swings a key", *(f"{h} %" for h in OUTCOMES), "from behind %", *(["Elusive Brawler stacks met"] if brawler else [])],
                  [r[:7 + brawler] + [None] * (7 + brawler - len(r)) for r in rows], "hit = also one absorbed or staggered whole")
        if brawler:
            a, b = got["all"]
            sec.table("The swings at the tank by the Elusive Brawler stacks they meet, log / ours", ["stacks", "of the swings %", "avoided %"],
                      [[name, two(*(share(x["bands"][name][1], len(x["stacks"])) for x in (a, b))), two(*(share(*x["bands"][name]) for x in (a, b)))] for _, _, name in BANDS])
        a = got["all"][0]
        if a["placed"]:
            sec.notes.append(f"from behind: ours is the server's own flag; the log's is read from the places and the facing within {BEHIND_S:g} s of {a['placed']} of its "
                             f"{sum(a['how'].values())} swings, and is an estimate: {a['avoided_behind']} of the {a['avoided']} avoided ones there read as from behind, which no tank avoids by dodge or parry")
    loose = [0, 0]
    for key, _ in pairs:
        for i, side in enumerate((log, key)):
            spans = [side["places"][p] for p in set(key["places"]) & set(log["places"])]
            loose[i] += sum(v for t, v in side["loose"] if any(a <= t < b for a, b in spans)) / UNIT / keys
    sec.notes.append(f"left out, damage that names no creature: {two(*loose)} M a key")
    return sec


def analyse(pairs, top=30, notes=()):
    logs = list({id(b): b for _, b in pairs}.values())
    spells = MC.Spells(extra={int(i): n for s in logs for i, n in s["names"].items()})
    call = lambda s: "swing" if s == SWING else spells.name(s)  # noqa: E731
    out = [section(log, [p for p in pairs if p[1] is log], call, top) for log in logs]
    out += [castclock.section(log, [k for k, own in pairs if own is log], call, 2 * top) for log in logs]
    out[0].notes += notes
    return out
