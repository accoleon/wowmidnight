"""A logged run as a replay file (`mplus-ref replay`): where each player stood and what it cast, on the key's clock.

Events are Warcraft Logs event rows with resources; times stay report milliseconds until the file is written. Only `spell_facts`
reads a file (the client's DB2).
"""
import math
import sys
from collections import Counter, defaultdict, namedtuple
from pathlib import Path

SOURCE, TARGET = 1, 2              # an event's `resourceActor`: whose x, y the row carries
SAME_CAST_MS = 250                 # one player's casts of one spell this close are one press
BAR_SLACK = 1.3, 500               # a cast bar lasts at most its DB2 base time times this, plus this many ms
BAR_MIN_MS = 100                   # a begin this near its completed cast is an instant one, no bar
BAR_MAX_MS = 10_000                # the longest bar of a spell DB2 gives no cast time
NAMESAKE_MS = 1500                 # another id of one name this soon after is what the press triggered, as far as a log tells
CREATURE_TOL_MS = 1000             # a creature's place this far from a cast is where it was at the cast
BEGINS = ("begincast", "empowerstart")
PASSIVE = 0x40                     # SPELL_ATTR0_PASSIVE

Fact = namedtuple("Fact", "passive cast_ms")
# t: the millisecond the server presses it (where its bar began); done: the millisecond of the completed cast
Press = namedtuple("Press", "t done source spell target instance bar")


def places(events):
    """{(actor, instance): [(ms, x, y)]} in world yards. A row's x, y are those of the actor `resourceActor` names, never of
    the other one; the log's x, y (yards * 100) are world (y, -x)."""
    found = {}
    for e in events:
        side = {SOURCE: "source", TARGET: "target"}.get(e.get("resourceActor"))
        if side is None or "x" not in e or e.get(f"{side}ID") is None:
            continue
        key = e[f"{side}ID"], e.get(f"{side}Instance", 0)
        found.setdefault((key, e["timestamp"]), (e["y"] / 100, -e["x"] / 100))
    out = defaultdict(list)
    for (key, t), (x, y) in sorted(found.items()):
        out[key].append((t, x, y))
    return dict(out)


def near(samples, t, tol=CREATURE_TOL_MS):
    """(x, y) of the sample nearest to t within tol, else None."""
    best = min(samples or (), key=lambda s: abs(s[0] - t), default=None)
    return best[1:] if best and abs(best[0] - t) <= tol else None


def thinned(samples, zero_ms):
    """The samples without repeated places: one that stands where the last kept one does is kept only in a new second of the clock."""
    out = []
    for t, x, y in samples:
        if out and (math.floor((t - zero_ms) / 1000) == math.floor((out[-1][0] - zero_ms) / 1000)
                    and (f"{x:.2f}", f"{y:.2f}") == (f"{out[-1][1]:.2f}", f"{out[-1][2]:.2f}")):
            continue
        out.append((t, x, y))
    return out


def longest_gap(samples):
    """(milliseconds, from) of the longest stretch between two samples; (0, None) with fewer than two."""
    return max(((b[0] - a[0], a[0]) for a, b in zip(samples, samples[1:])), default=(0, None))


def bar_limit(fact):
    return fact.cast_ms * BAR_SLACK[0] + BAR_SLACK[1] if fact and fact.cast_ms else BAR_MAX_MS


def presses(events, players, facts):
    """([Press] of the players' completed casts in the order of `t`, Counter of the repeats by spell). A completed cast takes the millisecond of the open bar of
    its spell; a bar that another begin replaces, or that is older than the spell's cast time allows, was cancelled. A repeat
    within SAME_CAST_MS is the same press."""
    out, repeats, bar, last = [], Counter(), {}, {}
    for e in sorted(events, key=lambda e: (e["timestamp"], e["type"] not in BEGINS)):
        source, spell, t = e.get("sourceID"), e.get("abilityGameID"), e["timestamp"]
        if source not in players:
            continue
        if e["type"] in BEGINS:
            bar[source] = spell, t
        elif e["type"] == "cast":
            if t - last.get((source, spell), -math.inf) < SAME_CAST_MS:
                repeats[spell] += 1
                continue
            last[source, spell] = t
            start = t
            if source in bar and bar[source][0] == spell:
                begun = bar.pop(source)[1]
                if t - begun <= bar_limit(facts.get(spell)):
                    start = begun
            out.append(Press(start, t, source, spell, e.get("targetID"), e.get("targetInstance", 0), t - start >= BAR_MIN_MS))
    return sorted(out, key=lambda p: (p.t, p.source)), repeats


def shared_millisecond(rows):
    """{spell: (casts at the millisecond of another cast of the same player, Counter of those other spells)} of [Press]. A cast
    with a bar is none a parent triggered: the instant cast queued behind it lands on its last millisecond."""
    at = defaultdict(list)
    for p in rows:
        at[p.source, p.done].append(p.spell)
    out = {}
    for p in rows:
        if not p.bar:
            others = list(at[p.source, p.done])
            others.remove(p.spell)
            if others:
                spell = p.spell
                count, beside = out.get(spell, (0, Counter()))
                beside.update(set(others))
                out[spell] = count + 1, beside
    return out


def after_namesake(rows, names):
    """{spell: (casts within NAMESAKE_MS after the same player's cast of another id with its name, Counter of those ids)}."""
    out, last = {}, defaultdict(dict)
    for p in sorted(rows, key=lambda p: (p.source, p.done)):
        name = names.get(p.spell, p.spell)
        before = [spell for spell, done in last[p.source, name].items() if spell != p.spell and 0 < p.done - done < NAMESAKE_MS]
        if before:
            count, beside = out.get(p.spell, (0, Counter()))
            beside.update(before)
            out[p.spell] = count + 1, beside
        last[p.source, name][p.spell] = p.done
    return out


def spell_facts(dbc, ids):
    """{spell id: Fact} of the ids the client data (`dbc`: a DB2 directory) has at difficulty 0."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "dev-tools" / "wowdb2"))
    import wowdb2
    times = {r.id: r["Base"] for r in wowdb2.open_table("SpellCastTimes", directory=str(dbc)).records}
    ids = set(ids)
    return {r.parent_id: Fact(bool(r["Attributes1"] & PASSIVE), times.get(r["CastingTimeIndex"], 0))
            for r in wowdb2.open_table("SpellMisc", directory=str(dbc)).find(DifficultyID=0) if r.parent_id in ids}
