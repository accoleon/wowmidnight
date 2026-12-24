"""`mplus-compare align`: one stretch of a key, each of our members beside the logged player of its spec on one clock.

Second 0 is the party's first hit on a creature of `--on` (a creature entry), on both sides, so the same fight is compared although it
began at another second of the key. The sections: the life of every creature of the watched entries; per member and `--step` seconds
the creatures its casts named, its casts in order and its damage on each watched entry; and per member and ability what it did to each
watched entry until the logged creature of `--on` was dead, the largest missing damage first.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
from collections import Counter, defaultdict

MC = None
SOURCES = ("rotation", "heal", "cooldown", "kick", "item", "lust")
OTHER = "others"
OPENING_S = 15      # the seconds from second 0 in which the casts' aims are counted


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
    return dict(side, zero=zero, hits=[(h[0] - zero, *h[1:]) for h in side["hits"]], casts=[(c[0] - zero, *c[1:]) for c in side["casts"]])


def in_order(casts, names):
    """The casts as text: a name once with its count when it repeats without another between."""
    out = []
    for _, _, spell, _ in casts:
        if out and out[-1][0] == names(spell):
            out[-1][1] += 1
        else:
            out.append([names(spell), 1])
    return ", ".join(n + (f" x{c}" if c > 1 else "") for n, c in out)


def aimed(casts, label):
    """The creatures the casts named, with their counts, the most first."""
    got = Counter(label(c[3]) for c in casts if c[3])
    return ", ".join(f"{n} {k}" for k, n in got.most_common(3))


def ref_side(ref, lo, hi):
    actors, _ = ref.master()
    entry = lambda key: (actors.get(int(str(key).split(".")[0])) or {}).get("gameID")  # noqa: E731
    players = ref.players()
    hits = [(t, a, s, amount, entry(key), key) for a, rows in MC.ref_player_damage(ref, lo, hi).items() for t, s, amount, _, _, key in rows]
    casts = [(t, a, s, entry(target) if target in actors and target not in players else None)
             for a, rows in MC.ref_player_casts(ref, lo, hi, dedupe_ms=250).items() for t, s, target, _ in rows]
    return {"label": ref.label, "members": {a: p["spec"] for a, p in players.items()}, "hits": sorted(hits, key=lambda h: h[0]),
            "casts": sorted(casts, key=lambda c: c[0]), "names": {a.get("gameID"): a.get("name") for a in actors.values() if a.get("gameID")}}


def our_side(P, lo, hi):
    a, b = P.start + int(lo * 1000), P.start + int(hi * 1000)
    hits, casts = [], []
    for g in P.members:
        hits += [((t - P.start) / 1000, g, s, amount, entry, guid) for t, s, amount, _, guid, entry in MC.our_damage(P, g, a, b)]
        casts += [((t - P.start) / 1000, g, s, d.get("target_entry")) for t, s, _, d in MC.dedupe_casts(MC.our_casts(P, g, a, b, SOURCES))]
    return {"label": P.label, "members": {g: m["spec"] for g, m in P.members.items()}, "hits": sorted(hits, key=lambda h: h[0]),
            "casts": sorted(casts, key=lambda c: c[0]), "names": {}}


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


def section(ref, parties, spells, on, watched, before, after, step, key_window):
    sec = MC.Section("align", "One stretch of the key, member beside member on one clock")
    lo, hi = key_window
    r = ref_side(ref, lo, hi)
    label = lambda e: r["names"].get(e) or str(e)  # noqa: E731
    zero = first_life(lives_of(r["hits"]), on)
    if zero is None:
        raise MC.Fail(f"the reference hits no creature {on} from {lo:g} to {hi:g} s")
    sides, dead = [shifted(r, zero[0])], zero[1] - zero[0]
    for P in parties:
        ours = our_side(P, lo, hi)
        at = first_life(lives_of(ours["hits"]), on)
        if at is None:
            sec.notes.append(f"{P.label}: no hit on {label(on)} from {lo:g} to {hi:g} s")
        else:
            sides.append(shifted(ours, at[0]))
    name = lambda s: "Auto Attack" if not s or s in (1, 6603, 75) else spells.name(s)  # noqa: E731
    sec.sources += [f"second 0 = the first hit on {label(on)} ({on}); damage and casts of the party from {lo:g} to {hi:g} s of the key, pets with their owner",
                    f"abilities: seconds 0 to {dead:.0f}, when the logged {label(on)} took its last hit; damage in thousands"]
    rows = []
    for i, side in enumerate(sides):
        who = "log" if not i else side["label"]
        for entry, a, b, total in sorted(lives_of(side["hits"]).values(), key=lambda x: (x[0], x[1])):
            if entry in watched and a <= after:
                rows.append([label(entry), who, a + side["zero"], a, b, b - a, total / 1e3])
    sec.table("life of the watched creatures", ["creature", "side", "key s", "first hit", "last hit", "lived", "damage k"], rows)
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
            whole.append([spec, "log" if not i else side["label"], sum(h[3] for h in hits) / 1e3, sum(h[3] for h in hits if h[4] == on) / 1e3, n,
                          share.get(label(on), 0.0), ", ".join(f"{k} {v:.0%}" for k, v in list(share.items())[:3])])
        tables.append((f"{spec}: casts and damage every {step:g} s", ["s", "side", "aimed at", "casts", *[label(e) + " k" for e in watched], "others k", "struck"], rows))
        got = [per_ability(s, m, watched, dead, name) for s, m in pairs]
        rows = []
        for ability in {a for done, _ in got for a, _ in done} | {a for _, cast in got[:1] for a in cast}:
            ours = got[1:]
            mean = lambda f: sum(f(x) for x in ours) / len(ours) if ours else None  # noqa: E731
            cols = [ability, got[0][1][ability], mean(lambda x: x[1][ability])]
            missing = 0
            for e in (*watched, OTHER):
                a, b = got[0][0][(ability, e)] if (ability, e) in got[0][0] else (0, 0), mean(lambda x: x[0][(ability, e)][0] if (ability, e) in x[0] else 0)
                cols += [a[0] / 1e3, (b or 0) / 1e3]
                missing += a[0] - (b or 0)
            rh = [v for (n, _), v in got[0][0].items() if n == ability]
            oh = [v for x in ours for (n, _), v in x[0].items() if n == ability]
            each = lambda v: sum(x[0] for x in v) / sum(x[1] for x in v) / 1e3 if sum(x[1] for x in v) else None  # noqa: E731
            cols += [sum(x[1] for x in rh), sum(x[1] for x in oh) / len(ours) if ours else None, each(rh), each(oh), missing / 1e3]
            if any(cols[3:-1]) or cols[1]:
                rows.append(cols)
        rows.sort(key=lambda x: -x[-1])
        total = ["all", None, None, *[sum(x[k] or 0 for x in rows) for k in range(3, 3 + 2 * len(watched) + 2)], None, None, None, None, sum(x[-1] for x in rows)]
        tables.append((f"{spec}: abilities until {label(on)} is dead in the log",
                  ["ability", "casts log", "ours", *[f"{label(e)} {w}" for e in watched for w in ("log", "ours")], "others log", "ours", "hits log", "ours",
                   "a hit log", "ours", "missing"], [total] + rows))
    sec.table(f"members: damage until {label(on)} is dead in the log, aims of seconds 0 to {OPENING_S}",
              ["spec", "side", "damage k", f"on {label(on)} k", "casts aimed", f"on {label(on)}", "aimed at"], whole)
    for t in tables:
        sec.table(*t)
    return sec
