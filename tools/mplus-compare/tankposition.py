"""`tank-position`: the tank's speed and direction against its facing, and the pack around it, a log beside our keys.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import math
from collections import defaultdict

MC = None
TP_STEP_S = 0.5        # one row per this many seconds
TP_TOL_S = 0.6         # the nearest creature or tank sample for a row must lie within this many seconds
TP_MAX_SPAN_S = 2.0    # a speed needs two tank samples at most this far apart; a wider span is a gap
MOVE_YD_S = 1.0        # a tank under this speed is standing: no direction
PACK_YD, MELEE_YD = 30.0, 8.0


class OurPositions:
    """The samples of one party's tank and creatures in [lo, hi] ms, read as RefFight's positions are: seconds from the party's start, the tank
    under its guid, a creature under minus its `unit` row."""

    def __init__(self, P, tank, lo, hi):
        self._pos, self._actors, self._players = defaultdict(list), {}, dict(P.members)
        cols = "(t-?)/1000.0, x/100.0, y/100.0, o/1000.0, hp, max_hp"
        self._pos[f"{tank}.0"] = [list(r) for r in P.db.q(f"select {cols} from member_sample where guid=? and run_id=? and t between ? and ? order by t",
                                                          P.start, tank, P.run, lo, hi)]
        for unit, entry, *at in P.db.q(f"select s.unit, u.entry, {cols} from creature_sample s join unit u on u.id=s.unit "
                                       "where s.instance_id=? and s.run_id=? and s.t between ? and ? order by s.t", P.start, P.instance, P.run, lo, hi):
            self._pos[f"{-unit}.0"].append(at)
            self._actors[-unit] = {"type": "NPC", "gameID": entry}

    def positions(self):
        return self._pos

    def master(self):
        return self._actors, {}

    def players(self):
        return self._players

    def near(self, key, t, tol=1.0):
        return MC.near_sample(self._pos.get(key), t, tol)


def rel_deg(rad):
    """An angle in radians as degrees in (-180, 180]."""
    return (math.degrees(rad) + 180) % 360 - 180


def tank_motion(ref, key, t):
    """(speed yd/s, direction deg off facing) of one actor at second t, from the samples around t-0.5 and t+0.5. A span
    under 0.3 s or over TP_MAX_SPAN_S, a speed over MC.JUMP_YD_S, or no facing sample is a gap: (None, None). A speed under MOVE_YD_S
    is standing: (speed, None). Direction is 0 forward, about +-90 a strafe, about 180 a backpedal."""
    a, b, f = ref.near(key, t - TP_STEP_S, 1.0), ref.near(key, t + TP_STEP_S, 1.0), ref.near(key, t, TP_TOL_S)
    if not a or not b or not f or not 0.3 <= b[0] - a[0] <= TP_MAX_SPAN_S:
        return None, None
    d = math.hypot(b[1] - a[1], b[2] - a[2])
    v = d / (b[0] - a[0])
    if v > MC.JUMP_YD_S:
        return None, None
    if v < MOVE_YD_S:
        return v, None
    return v, rel_deg(math.atan2(b[2] - a[2], b[1] - a[1]) - f[3])


def pack_around(ref, tank, keys, t):
    """The creatures alive within PACK_YD of the tank at t (positions within TP_TOL_S): (count, within MELEE_YD, behind within
    MELEE_YD, spread, centroid distance, centroid angle off facing); the tank's position and facing are tank = a near() row."""
    near = []
    for k in keys:
        m = ref.near(k, t, TP_TOL_S)
        if m and m[4] > 0 and math.dist(m[1:3], tank[1:3]) <= PACK_YD:
            near.append(m)
    if not near:
        return 0, 0, 0, None, None, None
    cx, cy = sum(m[1] for m in near) / len(near), sum(m[2] for m in near) / len(near)
    w8 = [m for m in near if math.dist(m[1:3], tank[1:3]) <= MELEE_YD]
    behind = sum(1 for m in w8 if abs(rel_deg(math.atan2(m[2] - tank[2], m[1] - tank[1]) - tank[3])) > 90)
    return (len(near), len(w8), behind, sum(math.dist(m[1:3], (cx, cy)) for m in near) / len(near),
            math.dist((cx, cy), tank[1:3]), rel_deg(math.atan2(cy - tank[2], cx - tank[1]) - tank[3]))


def tank_position_rows(ref, tank_id, lo, hi):
    """One dict per TP_STEP_S from lo to hi (s) at which the tank has a position sample: speed, dir, n30, w8, behind,
    spread, cdist, cang (None where unknown)."""
    pos, (actors, _), pl = ref.positions(), ref.master(), ref.players()
    key = f"{tank_id}.0"
    hostile = [k for k in pos if int(k.split(".")[0]) not in pl and actors.get(int(k.split(".")[0]), {}).get("type") == "NPC"]
    rows = []
    for i in range(int(round((hi - lo) / TP_STEP_S)) + 1):
        t = lo + i * TP_STEP_S
        tp = ref.near(key, t, TP_TOL_S)
        if not tp:
            continue
        v, d = tank_motion(ref, key, t)
        n30, w8, behind, spread, cd, ca = pack_around(ref, tp, hostile, t)
        rows.append({"t": t, "speed": v, "dir": d, "n30": n30, "w8": w8, "behind": behind, "spread": spread, "cdist": cd, "cang": ca})
    return rows


def direction_class(d):
    return "forward" if abs(d) < 45 else "back" if abs(d) > 135 else "strafe"


def phase_summary(rows, stand):
    """Per phase (walk: before the stand, stand: from it): the median speed, the share of moving samples that are forward,
    strafe or back, the seconds from the stand to 90% of the pack within MELEE_YD (the pack = the most creatures within PACK_YD
    in the stand phase), the spread at stand +0/+4/+8 s, the mean count behind."""
    out = {}
    for name, rs in (("walk", [r for r in rows if r["t"] < stand]), ("stand", [r for r in rows if r["t"] >= stand])):
        mv = [direction_class(r["dir"]) for r in rs if r["dir"] is not None]
        s = {"samples": len(rs), "speed": MC.med([r["speed"] for r in rs if r["speed"] is not None]), "moving": len(mv),
             "forward": mv.count("forward") / len(mv) if mv else None, "strafe": mv.count("strafe") / len(mv) if mv else None,
             "back": mv.count("back") / len(mv) if mv else None,
             "behind": sum(r["behind"] for r in rs) / len(rs) if rs else None, "pack": None, "t90": None, "spread": {}}
        if name == "stand":
            s["pack"] = max([r["n30"] for r in rs], default=0)
            s["t90"] = next((r["t"] - stand for r in rs if s["pack"] and r["w8"] >= 0.9 * s["pack"]), None)
            for off in (0, 4, 8):
                s["spread"][off] = next((r["spread"] for r in rs if abs(r["t"] - (stand + off)) < TP_STEP_S / 2), None)
        out[name] = s
    return out


def ours_position_probe(P, w):
    """What the party's telemetry holds for the tank in the window: (rows with x/y, rows carrying a facing, creature rows)."""
    o, tank = P.db, P.tank()
    xy = o.q("select count(*) from event where guid=? and run_id=? and t between ? and ? and x is not null", tank, P.run, w.lo, w.hi)[0][0]
    face = o.q("select count(*) from event where guid=? and run_id=? and t between ? and ? and feature='spacing' and type='posture' "
               "and payload like '%\"what\":\"geometry\"%'", tank, P.run, w.lo, w.hi)[0][0]
    return xy, face


def ours_tank_position(ctx, sec, parties, after_s):
    """The per-phase table of each party of ours, from its samples: from the gather's begin to after_s past its stand."""
    pct = lambda x: None if x is None else round(100 * x)
    walk, close, spreads, rows = [], [], defaultdict(list), []
    for P, w in parties:
        first = min(w.begin, w.lo)     # as the reference's samples: from the gather's begin, or `--before` ahead of the stand
        lo, end = (first - P.start) / 1000, (w.stand - P.start) / 1000
        at = OurPositions(P, P.tank(), first - 2000, w.stand + int(after_s * 1000) + 2000)
        ph = phase_summary(tank_position_rows(at, P.tank(), lo, end + after_s), end)
        walk.append(ph["walk"]["speed"])
        close.append(ph["stand"]["t90"])
        for off, yards in ph["stand"]["spread"].items():
            spreads[off].append(yards)
        rows += [[P.label, n, s["samples"], s["speed"], s["moving"], pct(s["forward"]), pct(s["strafe"]), pct(s["back"]), s["behind"], s["pack"], s["t90"]]
                 for n, s in ph.items()]
    sec.sources.append(f"ours {ctx.ours_label()}: member_sample (the tank) and creature_sample (each creature in combat with the party); "
                       f"{len(parties)} parties")
    sec.table("Ours per phase", ["party", "phase", "samples", "median yd/s", "moving", "forward %", "strafe %", "back %", "mean behind",
                                 "pack within 30", "s to 90% within 8"], rows)
    mid = lambda v: MC.med([x for x in v if x is not None])
    sec.table("Ours: pack spread (yd) after the stand, median of the parties", ["+0 s", "+4 s", "+8 s"], [[mid(spreads[o]) for o in (0, 4, 8)]])
    sec.headline |= {"ours: walk median yd/s": mid(walk), "ours: s to 90% within 8": mid(close),
                     "ours: spread +0/+4/+8 s": "/".join(MC.cell(mid(spreads[o])) for o in (0, 4, 8))}


def section(ctx):
    sec = MC.Section("tank-position", "The tank's movement against its facing, and the pack around it, per 0.5 s")
    ctx.win = ctx.win.stand_kind()
    tanks = ctx.ref.by_role("tank")
    if not tanks:
        sec.notes.append("the reference has no tank")
        return sec
    if not ctx.ref.positions():
        raise MC.Fail(f"no cached event page of {ctx.ref.label} carries positions (resources); fetch one with tools/wcl-ref/wcl-ref")
    rw = ctx.win.ref(ctx.ref, ctx.parties)
    lo, hi, stand = min(rw.begin, rw.stand - ctx.win.before), rw.stand + ctx.win.after, rw.stand
    T = tanks[0]
    rows = tank_position_rows(ctx.ref, T, lo, hi)
    sec.sources += [f"reference {ctx.ref.label} {ctx.ref.players()[T]['spec']}: positions (x, y yards; facing radians) of the tank and of every NPC "
                    f"actor, nearest sample within {TP_TOL_S:g} s; {rw.label}",
                    f"speed and direction from the tank's samples at t-0.5 and t+0.5 (span 0.3-{TP_MAX_SPAN_S:g} s); a dash is a gap: a span "
                    f"outside that, a speed over {MC.JUMP_YD_S:g} yd/s (a Roll or a jump between samples), no facing; direction (0 forward, "
                    f"+-90 strafe, 180 back) only above {MOVE_YD_S:g} yd/s; forward under 45 deg, back over 135; creatures alive within "
                    f"{PACK_YD:g} yd; close = within {MELEE_YD:g} yd; behind = close and over 90 deg off facing; spread = mean distance to the "
                    "centroid; centroid angle off facing"]
    sec.table("Tank and pack per 0.5 s (seconds of the log's clock; - = no sample or a jump)",
              ["t", "phase", "yd/s", "dir deg", "within 30", "within 8", "behind", "spread", "centroid yd", "centroid deg"],
              [[r["t"], "walk" if r["t"] < stand else "stand", r["speed"], None if r["dir"] is None else round(r["dir"]), r["n30"], r["w8"],
                r["behind"], r["spread"], r["cdist"], None if r["cang"] is None else round(r["cang"])] for r in rows])
    ph = phase_summary(rows, stand)
    pct = lambda x: None if x is None else round(100 * x)
    sec.table(f"Per phase (the stand at {stand:g} s)", ["phase", "samples", "median yd/s", "moving", "forward %", "strafe %", "back %",
                                                        "mean behind", "pack within 30", "s to 90% within 8"],
              [[n, s["samples"], s["speed"], s["moving"], pct(s["forward"]), pct(s["strafe"]), pct(s["back"]), s["behind"], s["pack"], s["t90"]]
               for n, s in ph.items()])
    sp = ph["stand"]["spread"]
    sec.table("Pack spread (yd) after the stand", ["+0 s", "+4 s", "+8 s"], [[sp.get(0), sp.get(4), sp.get(8)]])
    sec.headline = {"walk median yd/s": ph["walk"]["speed"], "stand: s to 90% within 8": ph["stand"]["t90"],
                    "spread +0/+4/+8 s": "/".join(MC.cell(sp.get(o)) for o in (0, 4, 8))}
    if ctx.ours:
        wp = [(P, w) for P, w in MC.window_parties(ctx) if P.tank()]
        sampled = [(P, w) for P, w in wp if P.db.sampled]
        if sampled:
            ours_tank_position(ctx, sec, sampled, hi - stand)
            return sec
        probes = [ours_position_probe(P, w) for P, w in wp]
        sec.sources.append(f"ours {ctx.ours_label()}: the tank's rows with x/y, Combat.spacing.posture geometry rows (x, y, facing, one target); "
                           f"{len(wp)} parties")
        sec.notes.append("ours: no positions in telemetry (needs a facing for the tank at each sample, and x, y and health for every creature "
                         "around it: Combat.spacing.posture geometry carries the bot's facing and one target's position only; no row carries "
                         "the pack). In the window: "
                         + (f"{sum(p[0] for p in probes)} tank rows with x/y, {sum(p[1] for p in probes)} with a facing, 0 creature positions "
                            f"over {len(wp)} parties" if wp else "no party has the window"))
    return sec
