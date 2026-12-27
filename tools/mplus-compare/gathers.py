"""The gathers of a dungeon, one definition for a log and for a key of ours: the creatures drawn to one stand.

A place of the dungeon (the data file's `[[place]]`, begun where `tools/mplus-run/places.py` says) holds one gather: the creatures the
party first strikes in it, however long it pauses between them. It holds two when every creature of the first is dead before the next
is struck. A boss's place has none; a walk to a place, and what is struck before the first place, belong to the gather that follows.
The K-th gather is the K-th of the log's with `gather_min` creatures or more.

A log's stand is where its tank first stands, `gather_min` creatures struck, near where it was as they died; ours is the chain's
`stand` row, which the server writes as the stand begins.

Ours are the tank controller's chains: a creature belongs to the last chain begun before it was first struck. A chain belongs to the
log's gather of the same place whose creatures it holds. Two chains in one gather, and one chain over two, are reported as that.

`Book` binds one reference and the parties of a context; `MC` is the mplus-compare module, set by whoever loads this one.
"""
import math
import multiprocessing
import statistics
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path

import byplace

MC = None
EDGE_S = 1.0        # a creature struck this long before a place begins belongs to it: the start is a row written beside the blow
HOLD_YD_S = 3.5     # a tank slower than this for two seconds stands
FOUGHT_YD = 20      # a stand lies this near where the tank was as the gather's creatures died
MAKER_SHARE = 0.2   # a chain with this share of a gather's creatures makes it; with fewer, it strays into it
EXACT_P = 20_000    # arrangements up to which a rank test counts every one
WORKERS = 4         # keys read at once

_KEYS = {}          # (archive, run, instance, data file) -> the creatures and places of a key
_LOGS = {}          # (report, fight, data file, gather_min) -> (`read_log`, the reference fallbacks it met)


# ---------------------------------------------------------------- counting

def place_gathers(creatures, bounds, places, bosses=()):
    """[{place, creatures: [(first, key, entry, died)]}] of one side in time order. `creatures`: {key: (entry, first blow, died or None)};
    `bounds`: places.place_bounds, in the same seconds."""
    at = sorted((a, i) for i, (_, a, _) in enumerate(bounds) if a is not None)
    found = {}
    for key, (entry, first, died) in creatures.items():
        i = next((i for a, i in reversed(at) if a - EDGE_S <= first), at[0][1] if at else None)
        if i is None or places[i].get("boss") or entry in bosses:
            continue
        while i + 1 < len(places) and not places[i + 1].get("boss") and (
                places[i].get("after") or i == 0 and not places[i].get("pulls") and not places[i].get("creatures")):
            i += 1
        found.setdefault(i, []).append((first, key, entry, died))
    out = []
    for i in sorted(found):
        group = []
        for c in sorted(found[i], key=lambda c: (c[0], str(c[1]))):
            if group and all(x[3] is not None and x[3] <= c[0] for x in group):
                out.append({"place": places[i]["name"], "creatures": group})
                group = []
            group.append(c)
        out.append({"place": places[i]["name"], "creatures": group})
    return out


def unplaced(bounds, places):
    """The places holding a gather whose beginning a side does not tell."""
    return [name for i, ((name, a, _), p) in enumerate(zip(bounds, places)) if i and a is None and not p.get("boss") and not p.get("after")]


def tank_stand(speed, since, until, there=lambda s: True):
    """The first second from `since` to `until` from which the tank stands for two seconds `there`; None when it never does."""
    s = math.ceil(since)
    while s <= until:
        a, b = speed(s + 0.5), speed(s + 1.5)
        if a is not None and b is not None and a < HOLD_YD_S and b < HOLD_YD_S and there(s):
            return float(s)
        s += 1
    return None


def where_fought(at, deaths):
    """second -> whether the tank was within FOUGHT_YD of its median place at the seconds `deaths`. `at`: second -> (x, y) or None.
    Every second passes when the track holds none of the deaths."""
    held = [p for p in (at(t) for t in deaths) if p]
    if not held:
        return lambda s: True
    x, y = (statistics.median(p[i] for p in held) for i in (0, 1))
    return lambda s: (p := at(s)) is not None and math.hypot(p[0] - x, p[1] - y) <= FOUGHT_YD


def pair(listed, ours, chain_of):
    """{k: [(chain, [creatures of ours], how many of their entries the log's gather holds)]}, the largest first: which of our chains
    hold the creatures of the log's gather k (from 1, `listed` in order). `ours`: place_gathers of a key; `chain_of`: {key: chain}.
    Each creature of ours, in time order, fills the earliest gather of its place that still lacks one of its entry; one more than the
    log holds stays with the creature before it. A place whose creatures share no entry with the log's is not paired."""
    out = {}
    for place in dict.fromkeys(g["place"] for g in ours):
        same = {k: Counter(c[2] for c in g["creatures"]) for k, g in enumerate(listed, 1) if g["place"] == place}
        held = sorted((c for g in ours if g["place"] == place for c in g["creatures"]), key=lambda c: (c[0], str(c[1])))
        left, took = {k: Counter(v) for k, v in same.items()}, []
        for c in held:
            k = next((k for k in left if left[k][c[2]] > 0), None)
            if k is not None:
                left[k][c[2]] -= 1
            took.append(k)
        first = next((k for k in took if k is not None), None)
        if first is None:
            continue
        for c, k in zip(held, took):
            first = k if k is not None else first
            out.setdefault(first, {}).setdefault(chain_of.get(c[1]), []).append(c)
    of = lambda k, creatures: sum((Counter(c[2] for c in creatures) & Counter(c[2] for c in listed[k - 1]["creatures"])).values())  # noqa: E731
    return {k: sorted(((chain, held, of(k, held)) for chain, held in v.items()), key=lambda x: (-x[2], -len(x[1]), str(x[0])))
            for k, v in out.items()}


def makers(parts):
    """The chains of one gather's `pair` rows that make it, the largest first; the rest stray into it."""
    total = sum(len(held) for _, held, _ in parts)
    return [p for i, p in enumerate(parts) if not i or len(p[1]) >= max(2, MAKER_SHARE * total)]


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

def creatures_of(damage, killed):
    """{key: (entry, first blow of the party, died)} of places.Side's damage rows."""
    out = {}
    for x in damage:
        if x.target not in out or x.t < out[x.target][1]:
            out[x.target] = (x.entry, x.t, killed.get(x.target))
    return out


def log_key(ref, layout, gather_min):
    return ref.code, ref.fight, ref.zero_ms, ref.selector, str(layout.file), gather_min


def fetch_log(ref, layout, gather_min):
    """(`read_log`, the reference fallbacks it met), read once a process."""
    key = log_key(ref, layout, gather_min)
    if key not in _LOGS:
        had, ref.fallbacks = ref.fallbacks, set()
        try:
            _LOGS[key] = read_log(ref, layout, gather_min), ref.fallbacks
        finally:
            ref.fallbacks |= had
    got, met = _LOGS[key]
    ref.fallbacks |= met
    return got, met


def read_log(ref, layout, gather_min):
    """(the log's gathers of `gather_min` creatures or more, None), or (None, why it has none by place)."""
    try:
        damage, _, side = byplace.places.log_side(MC, layout, ref)
    except byplace.places.Fail as e:
        return None, str(e)
    killed = {b["encounter"] for b in layout.bosses}
    bounds = byplace.places.place_bounds(layout.places, side, killed, log=str(ref.record.get("run_id") or ref.selector), lead=ref.lead_s)
    if missing := unplaced(bounds, layout.places):
        return None, f"the data file {layout.file.name} gives log {ref.record.get('run_id') or ref.selector} no start for {', '.join(missing)} (log_fight_s)"
    bosses = set(layout.creature.values())
    listed = [g for g in place_gathers(creatures_of(damage, side.killed), bounds, layout.places, bosses) if len(g["creatures"]) >= gather_min]
    tanks = ref.by_role("tank")
    for i, g in enumerate(listed):
        g["first"] = g["creatures"][0][0]
        g["last"] = g["creatures"][-1][0]
        end = listed[i + 1]["creatures"][0][0] if i + 1 < len(listed) else side.n
        enough = g["creatures"][min(gather_min, len(g["creatures"])) - 1][0]
        g["stand"], g["how"] = None, "-"
        if tanks and ref.positions():
            key = f"{tanks[0]}.0"
            there = where_fought(lambda t: (p := ref.near(key, t, 2.0)) and (p[1], p[2]), [c[3] for c in g["creatures"] if c[3] is not None])
            g["stand"] = tank_stand(lambda t: ref.speed(key, t), enough, min(end, max(c[3] or end for c in g["creatures"])), there)
            g["how"] = "tank stands where they die" if g["stand"] is not None else "-"
        elif tanks:
            g["stand"], g["how"] = round(g["last"], 1), "last first blow (no positions cached)"
    return listed, None


def read_key(path, run, instance, layout_path, runtime):
    """(the gathers of one key of ours by place in its seconds, of any size; the key's start ms), None without such a key."""
    layout = byplace.places.Layout(Path(layout_path))
    db = byplace.arc.Archive(f"{path}:{run}", runtime)
    key = next((k for k in db.keys(MC.SPEC_NAMES, layout.mode) if k.instance == instance), None)
    if key is None:
        return None
    rows = db.read(key)
    side = byplace.places.Side(layout, rows.damage, [x for x in rows.taken if x.entry], rows.end)
    bounds = byplace.places.key_bounds(layout, rows, side)
    found = place_gathers(creatures_of(rows.damage, side.killed), bounds, layout.places, set(layout.creature.values()))
    return found, key.start_ms


class Book:
    """The gathers of one reference and of the parties beside it. `why`: why they are not by place (then the callers split the
    old way and say it is approximate)."""

    def __init__(self, ref, parties, gather_min):
        self.ref, self.parties, self.gather_min = ref, list(parties), gather_min
        self.layout, self.why, self._log, self._ours = None, None, None, {}
        try:
            self.layout = byplace.places.Layout(byplace.dungeon_file(ref))
        except (MC.Fail, AttributeError, KeyError) as e:
            self.why = str(e)

    def log(self):
        """The log's gathers; None with `why`."""
        if self._log is None and self.why is None:
            self._log, self.why = fetch_log(self.ref, self.layout, self.gather_min)[0]
        return self._log

    def names(self):
        actors, _ = self.ref.master()
        return {a.get("gameID"): a.get("name") for a in actors.values() if a.get("gameID")}

    def _wanted(self):
        return {P: (str(P.db.path), P.run, P.instance, str(self.layout.file)) for P in self.parties}

    def preload(self, pool, refs):
        """Reads the gathers of the logs and keys in `pool`, for the processes forked afterwards. What fails is left to the analysis that
        needs it to read again and report."""
        if self.layout is None:
            return
        logs = {log_key(r, self.layout, self.gather_min): pool.submit(fetch_log, r, self.layout, self.gather_min) for r in refs}
        runtime = MC.runtime_root()
        keys = {k: pool.submit(read_key, *k, runtime) for k in dict.fromkeys(self._wanted().values())}
        for found, cache in ((logs, _LOGS), (keys, _KEYS)):
            for key, job in found.items():
                if job.exception() is None:
                    cache[key] = job.result()

    def _read_keys(self):
        want = self._wanted()
        missing = [k for k in dict.fromkeys(want.values()) if k not in _KEYS]
        runtime = MC.runtime_root()
        if len(missing) > 1:
            with ProcessPoolExecutor(min(WORKERS, len(missing)), mp_context=multiprocessing.get_context("fork")) as pool:
                for k, got in zip(missing, pool.map(read_key, *zip(*missing), [runtime] * len(missing))):
                    _KEYS[k] = got
        elif missing:
            _KEYS[missing[0]] = read_key(*missing[0], runtime)
        return want

    def ours(self, P):
        """{k: party gather} of one party against the log's gathers (times in ms): parts (the `pair` rows), main (its chain), begin
        (the first blow on a creature of the gather), stand (the main chain's `stand` row, the controller's own start of the stand; None without one), first ({key: first blow}), split
        (the other gathers its main chains make)."""
        if P in self._ours:
            return self._ours[P]
        log = self.log()
        if log is None:
            return {}
        for Q, key in self._read_keys().items():
            got = _KEYS[key]
            if got is None:
                self._ours[Q] = {}
                continue
            groups, start = got
            chains = Q.chains()
            begins = sorted((e["begin"], c) for c, e in chains.items() if e["begin"] is not None)
            ms = lambda t: start + int(round(t * 1000))  # noqa: E731
            chain_of = {c[1]: next((cid for b, cid in reversed(begins) if b <= ms(c[0]) + 500), None) for g in groups for c in g["creatures"]}
            paired = pair(log, groups, chain_of)
            out = {}
            for k, parts in paired.items():
                made = makers(parts)
                main = made[0][0]
                first = {c[1]: ms(c[0]) for _, held, _ in parts for c in held}
                begin = min(first[c[1]] for _, held, _ in made for c in held)
                stand = (chains.get(main) or {}).get("stand")
                split = sorted({j for chain, _, _ in made if chain is not None for j, other in paired.items()
                                if j != k and chain in [p[0] for p in makers(other)]})
                out[k] = {"parts": parts, "made": made, "main": main, "begin": begin, "stand": stand if stand is not None and stand >= begin else None,
                          "first": first, "split": split}
            self._ours[Q] = out
        return self._ours[P]

    # ------------------------------------------------------------ saying what was paired

    def relation(self, k, got):
        """How one party's gather k stands to the log's."""
        if got is None:
            return "none of ours holds its creatures"
        parts = []
        if len(got["made"]) > 1:
            parts.append(f"{len(got['made'])} of ours make 1 of the log's")
        if got["split"]:
            parts.append(f"1 of ours makes gathers {', '.join(map(str, sorted([k, *got['split']])))} of the log's")
        return "; ".join(parts) or "1 to 1"

    def log_text(self, k):
        g = self.log()[k - 1]
        return f"gather {k} at {g['place']} ({creatures_text(g['creatures'], self.names())})"

    def said(self, k):
        """The lines that name the creatures and place of gather k on each side."""
        if self.log() is None or not 0 < k <= len(self.log()):
            return []
        out = [f"log {self.ref.label} {self.log_text(k)}"]
        rows = Counter()
        sizes = {}
        for P in self.parties:
            got = self.ours(P).get(k)
            how = self.relation(k, got)
            rows[how] += 1
            if got:
                sizes.setdefault(how, []).append((sum(len(held) for _, held, _ in got["parts"]), sum(n for _, _, n in got["parts"])))
        span = lambda v: f"{min(v)}" if min(v) == max(v) else f"{min(v)}-{max(v)}"  # noqa: E731
        for how, n in rows.most_common():
            v = sizes.get(how)
            out.append(f"ours at {self.log()[k - 1]['place']}: {n} of {len(self.parties)} parties {how}"
                       + (f" ({span([a for a, _ in v])} creatures, {span([b for _, b in v])} of the log's entries)" if v else ""))
        return out


# ---------------------------------------------------------------- the pairing table of `anchors`

def anchor_tables(sec, book):
    log, names = book.log(), book.names()
    sec.table("Reference gathers (the creatures first struck in each place)", ["#", "place", "creatures", "first blow", "last first blow", "stand",
                                                                                "length", "stand from", "dead by the stand", "creatures held"],
              [[k, g["place"], len(g["creatures"]), round(g["first"], 1), round(g["last"], 1), g["stand"],
                None if g["stand"] is None else round(g["stand"] - g["first"], 1), g["how"],
                None if g["stand"] is None else sum(c[3] is not None and c[3] <= g["stand"] for c in g["creatures"]), creatures_text(g["creatures"], names).split(": ", 1)[1]]
               for k, g in enumerate(log, 1)])
    if not book.parties:
        return
    rows = []
    for k, g in enumerate(log, 1):
        for P in book.parties:
            got = book.ours(P).get(k)
            if got is None:
                rows.append([k, g["place"], P.label, "-", None, None, None, None, None, book.relation(k, got)])
                continue
            held = sum(len(h) for _, h, _ in got["parts"])
            chains = " + ".join(f"{c if c is not None else 'no chain'} ({len(h)})" for c, h, _ in got["parts"])
            second = lambda t: None if t is None else round((t - P.start) / 1000, 1)  # noqa: E731
            rows.append([k, g["place"], P.label, chains, held, sum(n for _, _, n in got["parts"]), second(got["begin"]), second(got["stand"]),
                         None if got["stand"] is None else round((got["stand"] - got["begin"]) / 1000, 1), book.relation(k, got)])
    sec.table("Pairing: the log's gathers and our chains that hold their creatures (seconds of the key)",
              ["#", "place", "party", "chains (creatures)", "creatures", "of the log's entries", "first blow", "stand", "length", "pairing"], rows)
