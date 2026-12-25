"""The burst windows of a logged run (`mplus-ref burst`), its defensives and healing cooldowns (`mplus-ref guard`), and their anchors in a
guide. No file, network or database is read here.

Times are key seconds. A press is one counted cast of one member (tools/lib/burst_spells.py).
"""
import math
from collections import Counter, namedtuple

from burst_spells import FOLLOW, WINDOW

WAVE_MEMBERS = 3       # members whose long cooldowns together make a window
GAP_S = 12.0        # presses of long cooldowns closer than this are one group
SPAN_S = 30.0       # a group longer than this is cut at its largest gap
REACH_S = 15.0      # a use this near a window joins it
FOLLOW_REACH_S = 10.0
PRE_BOSS_S = 5.0    # a press this long before a boss's first blow is the boss's
FOUGHT_S = 20.0     # the creatures damaged this long from a window's start say which pull it is fought on

# action: a word of the guide line (`potion`, `healthpot`, ...) or a spellbook spell id; target: the specialization of another member
# the spell is cast on, 0 for any other target
Press = namedtuple("Press", "t spec action how name target", defaults=(0,))
Boss = namedtuple("Boss", "entry first last")             # its first and last blow
Gather = namedtuple("Gather", "pulls came")               # route pulls fought at one stand, when the tank came there
Window = namedtuple("Window", "anchor anchor_id anchor_s start presses")    # anchor `route` or `boss`; start: key seconds


def grouped(presses, gap=GAP_S, span=SPAN_S):
    """The presses in groups: chained while less than `gap` apart, a group over `span` long cut at its largest gap."""
    out = []
    for p in sorted(presses, key=lambda p: p.t):
        if out and p.t - out[-1][-1].t < gap:
            out[-1].append(p)
        else:
            out.append([p])

    def cut(group):
        if group[-1].t - group[0].t <= span:
            return [group]
        i = max(range(1, len(group)), key=lambda i: group[i].t - group[i - 1].t)
        return cut(group[:i]) + cut(group[i:])
    return [g for group in out for g in cut(group)]


class _Open:
    def __init__(self, presses):
        self.first, self.last = presses[0].t, presses[-1].t     # the core: what a later use is measured from
        self.presses = list(presses)

    def distance(self, t):
        return max(self.first - t, t - self.last, 0.0)


def _join(windows, presses, reach):
    """Each press into the nearest window within `reach`; -> the ones left."""
    left = []
    for p in presses:
        near = min(windows, key=lambda w: w.distance(p.t), default=None)
        if near and near.distance(p.t) <= reach:
            near.presses.append(p)
        else:
            left.append(p)
    return left


def once(window):
    """The window's presses in time order, each member's use of an action once: a second use is its rotation's."""
    seen = {}
    for p in sorted(window, key=lambda p: p.t):
        seen.setdefault((p.spec, p.action), p)
    return list(seen.values())


def windows(presses):
    """[[Press]] in time order. A window is a group of long cooldowns of WAVE_MEMBERS members or more, or one with a potion or a raid
    haste; a use outside every window joins the nearest within reach, else it is its member's rotation's and is left out."""
    core = grouped([p for p in presses if p.how == WINDOW])
    waves = [_Open(g) for g in core if len({p.spec for p in g}) >= WAVE_MEMBERS or any(p.action in ("potion", "haste") for p in g)]
    taken = {id(p) for w in waves for p in w.presses}
    if waves:
        _join(waves, [p for p in presses if id(p) not in taken and p.how != FOLLOW], REACH_S)
        _join(waves, [p for p in presses if p.how == FOLLOW], FOLLOW_REACH_S)
    return sorted((once(w.presses) for w in waves), key=lambda g: g[0].t)


def engaged(bosses, t):
    """The boss a press at second t belongs to, else None."""
    return next((b for b in bosses if b.first - PRE_BOSS_S <= t <= b.last), None)


def anchored(presses, bosses, gathers, hits, every=False):
    """([Window], [note]) of a run: `hits` [(second, route pull, amount)] are the party's blows on creatures of route pulls.
    The windows are those of `windows`; with `every` each group of presses is one, whoever and how many they are, no use before
    the party's last blow is left out, and a window that begins before its anchor has negative seconds."""
    held = {pull: g.came for g in reversed(gathers) for pull in g.pulls}      # the pull's first gather
    out, notes, parts = [], [], {}
    end = max([t for t, *_ in hits] + [b.last for b in bosses], default=math.inf)
    for p in presses:
        if every and p.t > end:
            notes.append(f"{p.action} {p.name} of spec {p.spec} at {p.t:.1f} s: after the party's last blow of the run: left out")
            continue
        boss = engaged(bosses, p.t)
        parts.setdefault(boss, []).append(p)
    for boss, part in parts.items():
        for group in grouped(part) if every else windows(part):
            first = group[0].t
            if boss:
                anchor, number, origin = "boss", boss.entry, boss.first
            else:
                damage = Counter()
                for t, pull, amount in hits:
                    if first <= t <= first + FOUGHT_S:
                        damage[pull] += amount
                if every and not any(pull in held for pull in damage):
                    # No pull is fought from here on: the pull fought nearest in time.
                    near = min((h for h in hits if h[1] in held), key=lambda h: abs(h[0] - first), default=None)
                    if near:
                        damage = Counter([near[1]])
                        notes.append(f"window at {first:.1f} s: no blow on a route pull within {FOUGHT_S:.0f} s: "
                                     f"anchored on pull {near[1]}, fought at {near[0]:.1f} s")
                elif every:
                    damage = Counter({pull: n for pull, n in damage.items() if pull in held})
                if not damage:
                    notes.append(f"window at {first:.1f} s: no blow on a route pull within {FOUGHT_S:.0f} s: left out "
                                 f"({len(group)} presses)")
                    continue
                anchor, number = "route", damage.most_common(1)[0][0]
                origin = held.get(number)
                if origin is None:
                    notes.append(f"window at {first:.1f} s: pull {number} is in no gather: left out")
                    continue
            after = math.floor(round(first - origin, 3))     # to the log's millisecond: a float's last digit moves no window
            anchor_s = after if every else max(0, after)
            start = origin + anchor_s
            if first < start - 0.05:
                notes.append(f"window at {first:.1f} s begins {origin - first:.1f} s before its anchor "
                             f"({anchor} {number}): the earlier presses are at offset 0")
            out.append(Window(anchor, number, anchor_s, start, group))
    out.sort(key=lambda w: w.start)
    merged = {}
    for w in out:       # two windows at one anchor second are one
        key = w.anchor, w.anchor_id, w.anchor_s
        merged[key] = w._replace(presses=sorted(merged[key].presses + w.presses, key=lambda p: p.t)) if key in merged else w
    return list(merged.values()), sorted(notes)


def guide_lines(route_name, found, word="burst"):
    """The `burst` or `guard` lines of the windows: one per window and member; `route_name` empty for the guide's own route."""
    prefix = f"{route_name}/" if route_name else ""
    out = []
    for w in found:
        for spec in dict.fromkeys(p.spec for p in w.presses):
            mine = [p for p in w.presses if p.spec == spec]
            actions = ", ".join(f"{p.action}@{max(0.0, round(p.t - w.start, 3)):.1f}{f'>{p.target}' if p.target else ''}" for p in mine)
            names = ", ".join(dict.fromkeys(f"{p.action} {p.name}" for p in mine))
            out.append(f"{word} {w.anchor} {prefix}{w.anchor_id} +{w.anchor_s} spec {spec} | {actions}  # log {w.start:.1f} s; {names}")
    return out


def with_windows(text, route_name, lines, head, word="burst"):
    """The guide's text with the `word` lines of the route replaced by `lines` under the comment `head`."""
    mark = f"# {word} windows of route {route_name or 'keystone'}: "

    def own(line):
        t = line.split()
        if len(t) < 3 or t[0] != word:
            return False
        name, sep, _ = t[2].rpartition("/")
        return (name if sep else "") == route_name
    kept = [x for x in text.splitlines() if not own(x) and not x.startswith(mark)]
    while kept and not kept[-1].strip():
        kept.pop()
    return "\n".join([*kept, "", mark + head, *lines]) + "\n"
