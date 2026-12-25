"""The order in which each damage dealer of a logged run strikes the kinds of creature of a gather (`mplus-ref strike`), and its lines in a
guide. No file, network or database is read here.

Times are key seconds. An attack is one auto attack, or one cast at a hostile creature of a member without auto attacks: both show the
target the member has selected.
"""
from collections import namedtuple

TURN_S = 4.0        # a turn to another kind shorter than this is an interrupt, a stop or a step out of reach, no step of the order
TURN_ATTACKS = 3    # and one with fewer attacks says too little
DEAD_S = 1.0        # a death this long after the turn is what the member turned for
AUTOS = 20          # a member with fewer auto attacks in the run is read by its casts

Attack = namedtuple("Attack", "t entry pull unit", defaults=[None])     # the creature's entry, route pull (None: of no pull) and key
Stage = namedtuple("Stage", "pulls start end")      # the route pulls of a gather, the tank's stand, its end
Step = namedtuple("Step", "entry start seconds attacks of dead")    # `attacks` of the member's `of` attacks in these seconds are on the kind; dead: the
                                                                    # creature it struck last was dead as it turned


def stages(gathers, bosses):
    """The gathers of a run as stages: one ends as the tank comes to the next stand or as a boss takes its first blow."""
    out = []
    starts = sorted([g.came for g in gathers] + [b.first for b in bosses])
    for g in gathers:
        if any(b.first <= g.came <= b.last for b in bosses):
            continue        # fought beside the boss: the boss is the target
        end = next((t for t in starts if t > g.came), float("inf"))
        out.append(Stage(frozenset(g.pulls), g.came, end))
    return out


def steps(attacks, deaths=None, turn_s=TURN_S, turn_attacks=TURN_ATTACKS):
    """[Step] of one member's attacks in a stage, `deaths` {creature key: second}: its turns from kind to kind, the short ones left out. A turn left out counts as time of the
    step before it (the first one's as the next step's); the turns left on both sides of it are one step when they are on one kind."""
    attacks = sorted(attacks)
    turns = []          # [entry, start, end]
    for a in attacks:
        if turns and turns[-1][0] == a.entry:
            turns[-1][2] = a.t
        else:
            if turns:
                turns[-1][2] = a.t
            turns.append([a.entry, a.t, a.t])

    def count(turn, last):
        inside = [a for a in attacks if turn[1] <= a.t and (a.t < turn[2] or last and a.t == turn[2])]
        return sum(a.entry == turn[0] for a in inside), len(inside)
    while turns:
        short = [(end - start, i) for i, (entry, start, end) in enumerate(turns)
                 if end - start < turn_s or count(turns[i], i == len(turns) - 1)[0] < turn_attacks]
        if not short:
            break
        _, i = min(short)
        entry, start, end = turns.pop(i)
        if i:
            turns[i - 1][2] = end
        elif turns:
            turns[0][1] = start
        if 0 < i < len(turns) and turns[i - 1][0] == turns[i][0]:
            turns[i - 1][2] = turns.pop(i)[2]

    def dead(entry, start, end):
        struck = [a.unit for a in attacks if a.entry == entry and start <= a.t < end]
        return bool(struck) and (deaths or {}).get(struck[-1], float("inf")) <= end + DEAD_S
    return [Step(*turn, *count(turn, i == len(turns) - 1), i < len(turns) - 1 and dead(*turn))._replace(seconds=turn[2] - turn[1])
            for i, turn in enumerate(turns)]


def guide_lines(route_name, stage, by_spec, names):
    """The `strike` lines of a stage, one per member: {spec: [Step]}; `route_name` empty for the guide's own route."""
    prefix = f"{route_name}/" if route_name else ""
    return [f"strike route {prefix}{min(stage.pulls)}-{max(stage.pulls)} spec {spec} | {', '.join(f'{s.entry} {round(s.seconds, 3):.1f}{" dead" * s.dead}' for s in found)}"
            f"  # log {found[0].start:.1f} s; " + ", ".join(f"{names.get(s.entry, s.entry)} {s.attacks} of {s.of}" for s in found)
            for spec, found in by_spec.items() if found]
