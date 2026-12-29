"""The gathers of a dungeon, a log beside our keys: the gather phases of each side's route (phases.py), paired by their names.

The K-th gather is the K-th gather phase of the log's route, in the route's order, whose creatures the log struck. A party's gather K is
the phase of its own route with that name.

`Book` binds one reference and the parties of a context; `MC` is the mplus-compare module, set by whoever loads this one.
"""
import math
from collections import Counter
from itertools import combinations

import byplace
import phases

MC = None
EXACT_P = 20_000    # arrangements up to which a rank test counts every one

_LOGS = {}          # (report, fight, data file) -> (`read_log`, the reference fallbacks it met)


# ---------------------------------------------------------------- counting

def rank_p(a, b):
    """Two-sided p of the rank-sum test that two samples come from one distribution; None without a value on each side."""
    a, b = [x for x in a if x is not None], [x for x in b if x is not None]
    n, m = len(a), len(b)
    if not n or not m:
        return None
    values = sorted(a + b)
    rank = {}
    for i, v in enumerate(values):
        rank.setdefault(v, []).append(i + 1)
    rank = {v: sum(r) / len(r) for v, r in rank.items()}
    ranks, mean = [rank[v] for v in a + b], n * (n + m + 1) / 2
    seen = abs(sum(ranks[:n]) - mean)
    if math.comb(n + m, min(n, m)) <= EXACT_P:
        k, centre = (n, mean) if n <= m else (m, m * (n + m + 1) / 2)
        got = [abs(sum(c) - centre) >= seen - 1e-9 for c in combinations(ranks, k)]
        return sum(got) / len(got)
    ties = sum(t ** 3 - t for t in Counter(values).values())
    var = n * m / 12 * (n + m + 1 - ties / ((n + m) * (n + m - 1)))
    return math.erfc(max(seen - 0.5, 0) / math.sqrt(2 * var)) if var > 0 else 1.0


def fisher_p(a, n, b, m):
    """Two-sided p of Fisher's exact test that `a` of `n` and `b` of `m` are one share."""
    if not n or not m:
        return None
    hit, total = a + b, n + m
    prob = lambda x: math.comb(n, x) * math.comb(m, hit - x) / math.comb(total, hit)  # noqa: E731
    seen = prob(a)
    return min(1.0, sum(p for x in range(max(0, hit - m), min(hit, n) + 1) if (p := prob(x)) <= seen * (1 + 1e-9)))


def creatures_text(creatures, names):
    """"19 creatures: 7x Thornclaw Gatherer, …" of [(first, key, entry, died)]."""
    got = Counter(c[2] for c in creatures)
    return f"{len(creatures)} creatures: " + ", ".join(f"{n}x {names.get(e, e)}" for e, n in got.most_common())


# ---------------------------------------------------------------- reading the sides

def creatures_of(x, creatures):
    """[(first blow s, creature, entry, died)] of one phase."""
    return [(creatures[k][1], k, creatures[k][0], creatures[k][2]) for k in x["keys"]]


def log_key(ref, layout):
    return ref.code, ref.fight, ref.zero_ms, ref.selector, str(layout.file)


def once(kept, read, ref, layout):
    """(`read(ref, layout)`, the reference fallbacks it met), from `kept` {`log_key`: both} when it is there."""
    key = log_key(ref, layout)
    if key not in kept:
        had, ref.fallbacks = ref.fallbacks, set()
        try:
            kept[key] = read(ref, layout), ref.fallbacks
        finally:
            ref.fallbacks |= had
    got, met = kept[key]
    ref.fallbacks |= met
    return got, met


def fetch_log(ref, layout):
    """(`read_log`, the reference fallbacks it met), read once a process."""
    return once(_LOGS, read_log, ref, layout)


def read_log(ref, layout):
    """(the log's gathers, None), or (None, why it has none)."""
    try:
        read, creatures, why = phases.of_log(layout, ref)
    except byplace.places.Fail as e:
        return None, str(e)
    if why:
        return None, why
    out = []
    for x in read:
        if x["kind"] != "gather" or x["begin"] is None:
            continue
        held = creatures_of(x, creatures)
        out.append(dict(place=x["name"], chain=x["chain"], marked=x["marked"], creatures=held, first=x["begin"], last=held[-1][0], stand=x["stand"],
                        pack_at_tank=x["pack_at_tank"], end=x["end"], how=x["why"] or "at the marked stand"))
    return out, None


def log_boss(ref, layout, entry):
    """(first blow, end) of the fight with the boss `entry` in the log, None without a blow on it. The end is its death; a boss that yields
    has none in a log, and its fight ends with the last blow on it."""
    side = byplace.places.log_rows(MC, layout, ref)[1]
    read, creatures, _ = phases.of_log(layout, ref, side)
    for x in read:
        if x["kind"] == "boss" and x["begin"] is not None and creatures[x["keys"][0]][0] == entry:
            return x["begin"], x["end"] if x["died"] else max(side.last[k] for k in x["keys"])
    return None


class Book:
    """The gathers of one reference and of the parties beside it. `why`: why there are none."""

    def __init__(self, ref, parties):
        self.ref, self.parties = ref, list(parties)
        self.layout, self.why, self._log, self._keys, self._ours, self.none = None, None, None, None, {}, {}
        try:
            self.layout = byplace.places.Layout(byplace.dungeon_file(ref))
        except (MC.Fail, AttributeError, KeyError) as e:
            self.why = str(e)

    def log(self):
        """The log's gathers; None with `why`."""
        if self._log is None and self.why is None:
            self._log, self.why = fetch_log(self.ref, self.layout)[0]
        return self._log

    def names(self):
        actors, _ = self.ref.master()
        return {a.get("gameID"): a.get("name") for a in actors.values() if a.get("gameID")}

    def key(self, P):
        """(phases, creatures, why none, the key's start ms) of a party, None without its key; the keys of all parties are read at once."""
        if self._keys is None:
            self._keys = {Q: got and (*got[3], got[1].start_ms) for Q, got in zip(self.parties, byplace.read_parties(self.layout, self.parties))}
        return self._keys[P]

    def bosses(self, P):
        """[(entry, first blow ms, death ms or None)] of the bosses one party struck."""
        got = self.key(P)
        if got is None or got[2]:
            return []
        read, creatures, _, start = got
        ms = lambda t: None if t is None else start + int(round(t * 1000))  # noqa: E731
        return [(creatures[x["keys"][0]][0], ms(x["begin"]), ms(x["end"]) if x["died"] else None)
                for x in read if x["kind"] == "boss" and x["begin"] is not None]

    def ours(self, P):
        """{k: one party's gather against the log's gather k} (times in ms): chain, creatures [(first s, creature, entry, died)], first
        ({creature: first blow}), begin, stand (None without one, with `why`), order (the chain's `stand` row, the controller's stand
        order), pack_at_tank (`phases.PACKED`, for `anchors`)."""
        if P in self._ours:
            return self._ours[P]
        log = self.log()
        if log is None:
            return {}
        for Q in self.parties:
            self._ours[Q] = {}
            if self.key(Q) is None:
                continue
            read, creatures, why, start = self.key(Q)
            if why:
                self.none[Q] = why
            ms = lambda t: None if t is None else start + int(round(t * 1000))  # noqa: E731
            mine = {x["name"]: x for x in read if x["kind"] == "gather" and x["begin"] is not None}
            for k, g in enumerate(log, 1):
                if x := mine.get(g["place"]):
                    held = creatures_of(x, creatures)
                    self._ours[Q][k] = dict(chain=x["chain"], creatures=held, first={c[1]: ms(c[0]) for c in held}, begin=ms(x["begin"]),
                                            stand=ms(x["stand"]), pack_at_tank=ms(x["pack_at_tank"]), why=x["why"], order=ms(x["order"]))
        return self._ours[P]

    # ------------------------------------------------------------ saying what was paired

    def relation(self, k, got):
        """How one party's gather k stands to the log's."""
        if got is None:
            return "none of its creatures struck"
        return got["why"] or "at the marked stand"

    def log_text(self, k):
        g = self.log()[k - 1]
        return f"gather {k} at {g['place']} ({creatures_text(g['creatures'], self.names())})"

    def said(self, k):
        """The lines that name the creatures and place of gather k on each side."""
        if self.log() is None or not 0 < k <= len(self.log()):
            return []
        g = self.log()[k - 1]
        out = [f"log {self.ref.label} {self.log_text(k)}: {g['how']}"]
        rows, sizes = Counter(), []
        for P in self.parties:
            got = self.ours(P).get(k)
            rows[self.none.get(P) or self.relation(k, got)] += 1
            if got:
                sizes.append(len(got["creatures"]))
        if sizes:
            span = f"{min(sizes)}" if min(sizes) == max(sizes) else f"{min(sizes)}-{max(sizes)}"
            out.append(f"ours at {g['place']}: {span} marked creatures struck")
        out += [f"ours at {g['place']}: {n} of {len(self.parties)} parties: {how}" for how, n in rows.most_common()]
        return out


# ---------------------------------------------------------------- the pairing table of `anchors`

def anchor_tables(sec, book):
    log, names = book.log(), book.names()
    sec.sources += [phases.RULE, phases.PACKED]
    sec.table("Reference gathers (the gather phases of its route)", ["#", "phase", "chain", "creatures", "of the marked", "begin", "stand", "stand - begin",
                                                                    "pack at the tank, s", "end", "at the stand", "dead by the stand", "creatures held"],
              [[k, g["place"], g["chain"] or None, len(g["creatures"]), g["marked"], round(g["first"], 1), g["stand"],
                None if g["stand"] is None else round(g["stand"] - g["first"], 1),
                None if g["pack_at_tank"] is None else round(g["pack_at_tank"] - g["first"], 1), g["end"], g["how"],
                None if g["stand"] is None else sum(c[3] is not None and c[3] <= g["stand"] for c in g["creatures"]), creatures_text(g["creatures"], names).split(": ", 1)[1]]
               for k, g in enumerate(log, 1)])
    if not book.parties:
        return
    rows = []
    for k, g in enumerate(log, 1):
        for P in book.parties:
            got = book.ours(P).get(k)
            if got is None:
                rows.append([k, g["place"], P.label, None, None, None, None, None, None, None, book.relation(k, got)])
                continue
            second = lambda t: None if t is None else round((t - P.start) / 1000, 1)  # noqa: E731
            rows.append([k, g["place"], P.label, got["chain"] or None, len(got["creatures"]), second(got["begin"]), second(got["stand"]),
                         None if got["stand"] is None else round((got["stand"] - got["begin"]) / 1000, 1),
                         None if got["pack_at_tank"] is None else round((got["pack_at_tank"] - got["begin"]) / 1000, 1),
                         None if got["stand"] is None or got["order"] is None else round((got["order"] - got["stand"]) / 1000, 1), book.relation(k, got)])
    sec.table("Our gathers of the same phases (seconds of the key)",
              ["#", "phase", "party", "chain", "creatures", "begin", "stand", "stand - begin", "pack at the tank, s", "controller's stand order, s after arrival",
               "at the stand"], rows)
