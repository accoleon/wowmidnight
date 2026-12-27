"""`mplus-compare align`: one stretch of a key, each of our members beside the logged player of its spec on one clock.

Second 0 is the party's first hit on a creature of `--on` (a creature entry), on both sides, so the same fight is compared although it
began at another second of the key. The sections: the life of every creature of the watched entries; per member and `--step` seconds
the creatures its casts named, its casts in order and its damage on each watched entry; and per member and ability what it did to each
watched entry until the logged creature of `--on` was dead, the largest missing damage first.

Also: each member's first damage after the party's first damage of `--window` (the pull), and whether the tank had struck that creature
by then; the party's damage in the first `--first` seconds after the first hit on the first creature of `--on`, that creature's death
and the casts of its `--casts-of` abilities; and how often each member changes its target (swings.py).

`MC` is the mplus-compare module, set by whoever loads this one.
"""
from collections import Counter, defaultdict

MC = None
SOURCES = ("rotation", "heal", "cooldown", "kick", "item", "lust")
OTHER = "others"
OPENING_S = 15      # the seconds from second 0 in which the casts' aims are counted
FIRST_S = 35        # the default seconds of the first damage on the creature of `--on`
SAME_S = 0.25      # casts of one name this close are one press
ECHO_S = 0.7        # a spell cast by an ability comes this soon after the press, sooner than the shortest global cooldown
ECHO_SHARE = 0.8    # the share of an id's casts that do so when the id is never pressed
CAST_GAP_S = 5      # rows of one ability of one creature this far apart are one cast; its ticks are closer


def first_life(lives, on):
    """(first hit, last hit) of the creature of entry `on` that was hit first; None when none was."""
    return min(((a, b) for e, a, b, *_ in lives.values() if e == on), default=None)


def lives_of(hits):
    """{creature key: (entry, first hit, last hit, damage)} of `hits` [(t, member, spell, amount, entry, key)]."""
    out = {}
    for t, _, _, amount, entry, key in hits:
        e, a, b, total = out.get(key, (entry, t, t, 0))
        out[key] = (entry, min(a, t), max(b, t), total + amount)
    return out


def shifted(side, zero):
    """The side with second 0 at `zero`."""
    return dict(side, zero=zero, hits=[(h[0] - zero, *h[1:]) for h in side["hits"]], casts=[(c[0] - zero, *c[1:]) for c in side["casts"]],
                died={k: t - zero for k, t in side.get("died", {}).items()}, of=[(t - zero, *x) for t, *x in side.get("of", [])])


def in_order(casts, names):
    """The casts as text: a name once with its count when it repeats without another between."""
    out = []
    for _, _, spell, _ in casts:
        if out and out[-1][0] == names(spell):
            out[-1][1] += 1
        else:
            out.append([names(spell), 1])
    return ", ".join(n + (f" x{c}" if c > 1 else "") for n, c in out)


def follows(rows, first, then):
    """The share of the casts of id `then` in `rows` [(t, id)] that come up to ECHO_S after a cast of id `first`."""
    at, near, n = None, 0, 0
    for t, s in rows:
        if s == first:
            at = t
        elif s == then:
            n += 1
            near += at is not None and SAME_S < t - at <= ECHO_S
    return near / n if n else 0.0


def triggered_ids(casts, name):
    """{(member, id)} that are not pressed: nearly all casts of the id follow a cast of another id of the same name, and not the reverse."""
    by_name = defaultdict(list)
    for t, m, s, _ in casts:
        by_name[(m, name(s))].append((t, s))
    out = set()
    for (m, _), rows in by_name.items():
        ids = {s for _, s in rows}
        out |= {(m, b) for a in ids for b in ids if a != b and follows(rows, a, b) >= ECHO_SHARE > follows(rows, b, a)}
    return out


def one_press(casts, name, hurts=()):
    """The casts with one row for each press: an ability and the spells of the same name it casts are one, named by the id in `hurts`
    (those that deal damage) when they come at once."""
    skip = triggered_ids(casts, name)
    last, out = {}, []
    for c in casts:
        if c[1:3] in skip:
            continue
        key = c[1], name(c[2])
        if key not in last or c[0] - out[last[key]][0] > SAME_S:
            last[key] = len(out)
            out.append(c)
        elif c[2] in hurts and out[last[key]][2] not in hurts:
            out[last[key]] = c
    return out


def aimed(casts, label):
    """The creatures the casts named, with their counts, the most first."""
    got = Counter(label(c[3]) for c in casts if c[3])
    return ", ".join(f"{n} {k}" for k, n in got.most_common(3))


def ref_events(ref, data_type, hostility, lo, hi, notes):
    try:
        return ref.events(data_type, hostility, lo, hi)
    except MC.Fail as e:
        notes.append(str(e))
        return []


def ref_side(ref, lo, hi, on=None, casts_of=()):
    actors, _ = ref.master()
    entry = lambda key: (actors.get(int(str(key).split(".")[0])) or {}).get("gameID")  # noqa: E731
    players = ref.players()
    hits = [(t, a, s, amount, entry(key), key) for a, rows in MC.ref_player_damage(ref, lo, hi).items() for t, s, amount, _, _, key in rows]
    casts = [(t, a, s, entry(target) if target in actors and target not in players else None)
             for a, rows in MC.ref_player_casts(ref, lo, hi, dedupe_ms=250).items() for t, s, target, _ in rows]
    notes, died, of = [], {}, []
    for e in ref_events(ref, "Deaths", "Enemies", lo, hi, notes) if on else []:
        if e["type"] == "death" and entry(e.get("targetID")) == on:
            died.setdefault(f'{e["targetID"]}.{e.get("targetInstance", 0)}', ref.fs(e["timestamp"]))
    for data_type, hostility in (("Casts", "Enemies"), ("DamageTaken", "Friendlies"), ("Healing", "Enemies")) if casts_of else ():
        for e in ref_events(ref, data_type, hostility, lo, hi, notes):
            if e.get("abilityGameID") in casts_of and entry(e.get("sourceID")) == on:
                of.append((ref.fs(e["timestamp"]), e["abilityGameID"], f'{e["sourceID"]}.{e.get("sourceInstance", 0)}'))
    return {"label": ref.label, "members": {a: p["spec"] for a, p in players.items()}, "hits": sorted(hits, key=lambda h: h[0]),
            "casts": sorted(casts, key=lambda c: c[0]), "names": {a.get("gameID"): a.get("name") for a in actors.values() if a.get("gameID")},
            "tank": next((a for a, p in players.items() if p["role"] == "tank"), None), "died": died, "of": sorted(of), "notes": notes}


def our_side(P, lo, hi, on=None, casts_of=()):
    a, b = P.start + int(lo * 1000), P.start + int(hi * 1000)
    hits, casts = [], []
    for g in P.members:
        hits += [((t - P.start) / 1000, g, s, amount, entry, guid) for t, s, amount, _, guid, entry in MC.our_damage(P, g, a, b)]
        casts += [((t - P.start) / 1000, g, s, d.get("target_entry")) for t, s, _, d in MC.dedupe_casts(MC.our_casts(P, g, a, b, SOURCES))]
    second = lambda t: (t - P.start) / 1000  # noqa: E731
    died, of = {}, []
    if on:
        for t, _, d in P.db.rows(list(P.members), "damage", "done", a, b, P.run):
            if d.get("killed") and d.get("target_entry") == on:
                died.setdefault(d.get("target_guid", ""), second(t))
    if casts_of:
        for t, _, d in P.db.rows(list(P.members), "damage", "taken", a, b, P.run):
            if d.get("spell") in casts_of and d.get("source_entry") == on:
                of.append((second(t), d["spell"], d.get("source_guid", "")))
        low = {(entry, lo_): guid for guid, entry, lo_ in P.db.q("select guid, entry, low from unit where entry=?", on)} \
            if P.db.q("select 1 from sqlite_master where name='unit'") else {}
        for t, _, _, d in P.db.kind_rows("Combat", "timeline", ("enemy_cast_begin", "enemy_cast", "enemy_heal"), a, b, P.run):
            if d.get("spell") in casts_of and d.get("caster_entry") == on and d.get("instance_id") == P.instance:
                of.append((second(t), d["spell"], low.get((on, d.get("caster_guid")), "")))
    return {"label": P.label, "members": {g: m["spec"] for g, m in P.members.items()}, "hits": sorted(hits, key=lambda h: h[0]),
            "casts": sorted(casts, key=lambda c: c[0]), "names": {}, "tank": P.tank(), "died": died, "of": sorted(of),
            "notes": []}


def by_id(sides, name):
    """`name`, with the spell id behind the names under which several ids deal damage in `sides`: each id is a hit of its own."""
    ids = defaultdict(set)
    for side in sides:
        for h in side["hits"]:
            ids[name(h[2])].add(h[2])
    return lambda s: f"{name(s)} ({s})" if len(ids[name(s)]) > 1 and name(s) != "Auto Attack" else name(s)


def per_ability(side, member, watched, length, name):
    """{(ability, entry or OTHER): [damage, hits]} and {ability: casts} of a member in seconds 0 to `length`."""
    done, cast = defaultdict(lambda: [0, 0]), Counter()
    for t, m, s, amount, entry, _ in side["hits"]:
        if m == member and 0 <= t <= length:
            row = done[(name(s), entry if entry in watched else OTHER)]
            row[0] += amount
            row[1] += 1
    for t, m, s, _ in side["casts"]:
        if m == member and 0 <= t <= length:
            cast[name(s)] += 1
    return done, cast


def opening_aims(side, member, label):
    """(casts that name a creature in the opening, {creature: share of them}) of a member."""
    got = Counter(label(c[3]) for c in side["casts"] if c[1] == member and c[3] and 0 <= c[0] <= OPENING_S)
    n = sum(got.values())
    return n, {k: v / n for k, v in got.most_common()}


def first_damage(sides, label):
    """Rows of each member's first damage, ours and its logged player, from the first damage of its side."""
    rows, tags = [], []
    for side in sides:
        done = [h for h in side["hits"] if h[3] > 0]
        first, tank = {}, {}
        for h in done:
            first.setdefault(h[1], h)
            if h[1] == side.get("tank"):
                tank.setdefault(h[5], h[0])
        tags.append((min((h[0] for h in done), default=None), first, tank))
    for member, spec in sorted(sides[0]["members"].items(), key=lambda x: x[1]):
        for i, (side, (tag, first, tank)) in enumerate(zip(sides, tags)):
            for m in [member] if not i else [g for g, sp in side["members"].items() if sp == spec]:
                who, h = "log" if not i else side["label"], first.get(m)
                if h is None:
                    rows.append([spec, who, "-", "-", "-", "-"])
                    continue
                struck = "-" if m == side.get("tank") or side.get("tank") is None else "yes" if tank.get(h[5], h[0] + 1) <= h[0] else "no"
                rows.append([spec, who, f"{h[0] + side['zero']:.1f}", f"{h[0] - tag:.1f}", label(h[4]), struck])
    return rows


def first_seconds(sides, on, seconds):
    """(rows of the party's damage in the first `seconds` after the first hit on the creature of `on`, the creature of each side)."""
    lives = [lives_of(s["hits"]) for s in sides]
    keys = [min((k for k, v in x.items() if v[0] == on), key=lambda k: x[k][1], default=None) for x in lives]
    totals = []
    for side in sides:
        total, on_it = Counter(), Counter()
        for t, m, _, amount, _, key in side["hits"]:
            if 0 <= t < seconds:
                total[m] += amount
                if key == keys[len(totals)]:
                    on_it[m] += amount
        totals.append((total, on_it))
    rows = [["party", "log" if not i else s["label"], sum(t.values()) / 1e3, sum(o.values()) / 1e3] for i, (s, (t, o)) in enumerate(zip(sides, totals))]
    for member, spec in sorted(sides[0]["members"].items(), key=lambda x: x[1]):
        for i, (side, (total, on_it)) in enumerate(zip(sides, totals)):
            for m in [member] if not i else [g for g, sp in side["members"].items() if sp == spec]:
                rows.append([spec, "log" if not i else side["label"], total[m] / 1e3, on_it[m] / 1e3])
    return rows, keys


def cast_seconds(of, spell, key):
    """The seconds at which a creature's ability began: its rows, those CAST_GAP_S apart or closer taken as one cast."""
    out, last = [], None
    for t, s, k in of:
        if s == spell and k == key:
            if last is None or t - last > CAST_GAP_S:
                out.append(t)
            last = t
    return out


def swing_tables(sec, ref, parties, log_start, log_hi, until, ours_windows=None):
    """Each member's target changes beside its logged player, from the start of the party's window to `until`, else to its first wipe,
    else to the window's end; the log over as many seconds from `log_start`. Without `ours_windows` a party's window is the log's."""
    rows, why, without = [], [], []
    for P in parties:
        if ours_windows is not None and P not in ours_windows:
            continue
        start, hi = (log_start, log_hi) if ours_windows is None else ours_windows[P]
        deaths = [((t - P.start) / 1000, g) for g, times in P.deaths.items() for t in times]
        revived = [((t - P.start) / 1000, g) for t, g, _ in P.db.rows(list(P.members), "death", "revived", P.start, P.start + int(1e8), P.run)]
        wipe = MC.swings.first_wipe(deaths, revived, set(P.members), float("inf"))
        end = MC.swings.span_end(until, wipe and wipe[0], hi)
        log_end = log_start + (end - start)
        players = ref.players()
        for g, m in sorted(P.members.items(), key=lambda x: x[1]["spec"]):
            logged = next((a for a, p in players.items() if p["spec"] == m["spec"]), None)
            if logged is None or m["role"] == "healer" or m["spec"] in MC.swings.NO_MEASURE:
                without.append(m["spec"])
                continue
            ours, kicks, assist = MC.swings.our_side(P.db.q, P.run, g, P.start, end)
            log = MC.swings.log_side(ref, logged, m["spec"], log_end)
            a = MC.swings.measure([x for x in log[0] if x[0] >= log_start], [x for x in log[1] if x[0] >= log_start])
            b = MC.swings.measure([x for x in ours if x[0] >= start], [x for x in kicks if x[0] >= start])
            if not a or not b:
                without.append(f"{m['spec']} (no swing in {'the log' if not a else P.label})")
                continue
            rows += [[m["spec"], "log", f"{log_start:g}-{log_end:.0f}", *MC.swings.rates(a)], [m["spec"], P.label, f"{start:g}-{end:.0f}", *MC.swings.rates(b)]]
            why += [[m["spec"], P.label, reason, n] for reason, n in sorted(MC.swings.reasons(b["pairs"], assist).items(), key=lambda x: (-x[1], x[0]))]
    if without:
        sec.notes.append("no target changes by the auto attack for: " + ", ".join(dict.fromkeys(without)))
    sec.table("target changes by the auto attack, key seconds", ["spec", "side", "s", *MC.swings.COLUMNS], rows)
    sec.table("our target changes by the reason of the target row before them", ["spec", "side", "reason", "changes"], why)


def section(ref, parties, spells, on, watched, before, after, step, key_window, first_s=FIRST_S, casts_of=(), until=None,
            ours_windows=None, named=None):
    """`key_window` (lo, hi) key seconds of both sides; a named window gives each party its own in `ours_windows`, and its `named`."""
    sec = MC.Section("align", "One stretch of the key, member beside member on one clock")
    lo, hi = key_window
    if ours_windows is None:
        ours_windows = {P: key_window for P in parties}
    stretch = f"the window {named}" if named else f"{lo:g} to {hi:g} s of the key"
    r = ref_side(ref, lo, hi, on, casts_of)
    label = lambda e: r["names"].get(e) or str(e)  # noqa: E731
    name = lambda s: "Auto Attack" if not s or s in (1, 6603, 75) else spells.name(s)  # noqa: E731
    zero = first_life(lives_of(r["hits"]), on)
    if zero is None:
        raise MC.Fail(f"the reference hits no creature {on} from {lo:g} to {hi:g} s")
    sides, dead = [shifted(r, zero[0])], zero[1] - zero[0]
    for P in parties:
        if P not in ours_windows:
            sec.notes.append(f"{P.label}: no {named}")
            continue
        ours = our_side(P, *ours_windows[P], on, casts_of)
        at = first_life(lives_of(ours["hits"]), on)
        if at is None:
            sec.notes.append(f"{P.label}: no hit on {label(on)} in {stretch}")
        else:
            sides.append(shifted(ours, at[0]))
    for side in sides:
        side["casts"] = one_press(side["casts"], name, {h[2] for h in side["hits"]})
    sec.sources += [f"second 0 = the first hit on {label(on)} ({on}); damage and casts of the party in {stretch}, pets with their owner; damage = amount plus absorbed",
                    f"abilities: seconds 0 to {dead:.0f}, when the logged {label(on)} took its last hit; damage in millions; a cast = one press; ids of one name that deal damage have a row each, the casts on the pressed id's; a cast at a target = one that names a creature, which an area ability does not"]
    rows = []
    for i, side in enumerate(sides):
        who = "log" if not i else side["label"]
        for entry, a, b, total in sorted(lives_of(side["hits"]).values(), key=lambda x: (x[0], x[1])):
            if entry in watched and a <= after:
                rows.append([label(entry), who, a + side["zero"], a, b, b - a, total / 1e3])
    sec.table("life of the watched creatures", ["creature", "side", "key s", "first hit", "last hit", "lived", "damage k"], rows)
    sec.notes += [n for s in sides for n in s.get("notes", [])]
    sec.table(f"first damage after the pull (the first damage of each side in {stretch})",
              ["spec", "side", "key s", "s after the pull", "creature struck", "tank had struck it"], first_damage(sides, label))
    got, keys = first_seconds(sides, on, first_s)
    sec.table(f"damage in the first {first_s:g} s after the first hit on {label(on)}", ["member", "side", "all k", f"on {label(on)} k"], got)
    rows = []
    for i, (side, key) in enumerate(zip(sides, keys)):
        began = [cast_seconds(side.get("of", []), s, key) for s in casts_of]
        died = side.get("died", {}).get(key)
        rows.append(["log" if not i else side["label"], f"{side['zero']:.1f}", "-" if died is None else f"{died:.1f}",
                     *[", ".join(f"{t:.0f}" for t in x) or "-" for x in began]])
    sec.table(f"{label(on)}: its death and casts, seconds after the first hit on it",
              ["side", "first hit, key s", "died", *[f"{name(s)} ({s})" for s in casts_of]], rows)
    if parties:
        swing_tables(sec, ref, parties, lo, hi, until, ours_windows)
    whole, tables = [], []
    for member, spec in sorted(r["members"].items(), key=lambda x: x[1]):
        pairs = [(sides[0], member)] + [(s, g) for s in sides[1:] for g, sp in s["members"].items() if sp == spec]
        rows, second = [], -before
        while second < after:
            for i, (side, m) in enumerate(pairs):
                casts = [c for c in side["casts"] if c[1] == m and second <= c[0] < second + step]
                hits = [h for h in side["hits"] if h[1] == m and second <= h[0] < second + step]
                on_entry = Counter()
                for h in hits:
                    on_entry[h[4] if h[4] in watched else OTHER] += h[3]
                rows.append([f"{second:g}", "log" if not i else "ours", aimed(casts, label), in_order(casts, name),
                             *[on_entry[e] / 1e3 for e in watched], on_entry[OTHER] / 1e3, len({h[5] for h in hits})])
            second += step
        for i, (side, m) in enumerate(pairs):
            n, share = opening_aims(side, m, label)
            hits = [h for h in side["hits"] if h[1] == m and 0 <= h[0] <= dead]
            whole.append([spec, "log" if not i else side["label"], sum(h[3] for h in hits) / 1e6, sum(h[3] for h in hits if h[4] == on) / 1e6,
                          sum(1 for c in side["casts"] if c[1] == m and 0 <= c[0] <= dead), n,
                          share.get(label(on), 0.0), ", ".join(f"{k} {v:.0%}" for k, v in list(share.items())[:3])])
        tables.append((f"{spec}: casts and damage every {step:g} s", ["s", "side", "aimed at", "casts", *[label(e) + " k" for e in watched], "others k", "struck"], rows))
        effect = by_id([{"hits": [h for h in s["hits"] if h[1] == m]} for s, m in pairs], name)
        got = [per_ability(s, m, watched, dead, effect) for s, m in pairs]
        rows = []
        for ability in {a for done, _ in got for a, _ in done} | {a for _, cast in got[:1] for a in cast}:
            ours = got[1:]
            mean = lambda f: sum(f(x) for x in ours) / len(ours) if ours else None  # noqa: E731
            cols = [ability, got[0][1][ability], mean(lambda x: x[1][ability])]
            missing = 0
            for e in (*watched, OTHER):
                a, b = got[0][0][(ability, e)] if (ability, e) in got[0][0] else (0, 0), mean(lambda x: x[0][(ability, e)][0] if (ability, e) in x[0] else 0)
                cols += [a[0] / 1e6, (b or 0) / 1e6]
                missing += a[0] - (b or 0)
            rh = [v for (n, _), v in got[0][0].items() if n == ability]
            oh = [v for x in ours for (n, _), v in x[0].items() if n == ability]
            each = lambda v: sum(x[0] for x in v) / sum(x[1] for x in v) / 1e3 if sum(x[1] for x in v) else None  # noqa: E731
            cols += [sum(x[1] for x in rh), sum(x[1] for x in oh) / len(ours) if ours else None, each(rh), each(oh), missing / 1e6]
            if any(cols[3:-1]) or cols[1]:
                rows.append(cols)
        rows.sort(key=lambda x: -x[-1])
        total = ["all", None, None, *[sum(x[k] or 0 for x in rows) for k in range(3, 3 + 2 * len(watched) + 2)], None, None, None, None, sum(x[-1] for x in rows)]
        tables.append((f"{spec}: abilities until {label(on)} is dead in the log",
                  ["ability", "casts log", "ours", *[f"{label(e)} M {w}" for e in watched for w in ("log", "ours")], "others M log", "ours", "hits log", "ours",
                   "a hit k log", "ours", "missing M"], [total] + rows))
    sec.table(f"members: damage until {label(on)} is dead in the log, aims of seconds 0 to {OPENING_S}",
              ["spec", "side", "damage M", f"on {label(on)} M", "casts", f"casts at a target, 0-{OPENING_S} s", f"at {label(on)}", "at"], whole)
    for t in tables:
        sec.table(*t)
    return sec
