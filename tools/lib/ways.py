"""Distances from a way on the ground, 2D world yards: shared by `mplus-ref corridor`, the dungeon guide compiler and `mplus-run`."""
import math

JUMP_YD = 40.0         # a step longer than this is a gate or a release, not a walk: no way runs along it
AGGRO_YD = 17.0        # a resting creature notices a member of its own level this near: 15 yd (Creature::GetAttackDistance) and the member's
#                        combat reach, rounded up


def segment_distance(p, a, b):
    """The distance of point p from the segment a-b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    u = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n)) if n else 0.0
    return math.hypot(p[0] - a[0] - u * dx, p[1] - a[1] - u * dy)


def way_distance(p, way):
    """The distance of p from the way [(x, y, ...), ...]; infinite without a point. A step longer than JUMP_YD is no part of it."""
    best = min((math.dist(p[:2], q[:2]) for q in way), default=math.inf)
    for a, b in zip(way, way[1:]):
        if math.dist(a[:2], b[:2]) <= JUMP_YD:
            best = min(best, segment_distance(p, a, b))
    return best
