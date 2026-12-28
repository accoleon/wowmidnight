"""`mplus-compare timeline`: each member of our keys beside the logged member of its specialization, on the key's clock, by phase.

Each side, a log or a key of ours, is read into one plain dictionary (`read_log`, `read_key`) and every number is counted from those by one
rule. A key is compared with the log `mplus-run report` compares it with. A phase begins and ends with an event: a gather's `draw` runs from
its begin to its stand, `stand` from there to its end, `walk` from there to the next phase's begin (phases.py); a boss is one
phase. A phase our key ends early, by a death or the end of the archive, is compared with as many seconds of the log's phase.

What the two sources hold differs, and the reading levels it: a log has a member's place only at its casts, so ours is read at casts too; a
log's `cast` events hold casts that other abilities make, which `made_casts` leaves out, and item effects, so idle seconds and casts count the spells both sides cast; our movement abilities are
`encounter.move_ability` rows, our offerings `gate` and `boon` rows; an event without a health value has no health, which is not zero; a dead
member's seconds are left out of its idle seconds.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import bisect
import importlib.machinery
import importlib.util
import json
import multiprocessing
import os
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN_DIR = HERE.parent / "mplus-run"
if str(RUN_DIR) not in sys.path:
    sys.path.append(str(RUN_DIR))

import archive as arc  # noqa: E402
import behind  # noqa: E402  (the casts the dungeon puts on a player)
import places  # noqa: E402
import phases as route_phases  # noqa: E402  (the phases of a side by its route's `phase` lines)

MC = None
CAST_S = 2.5         # a member is without a cast from this long after its last one
MIN_PLACES = 3       # a distance from fewer casts is none
MIN_S = 8            # a phase with fewer seconds on either side is not compared
TANK_S = 2           # the tank's cast nearest to a member's gives the distance when it is at most this far off
FAR_YD = 30
STEP_S = 2           # yards moved are the chords between the places of every so many seconds
JUMP_YD = 60         # a longer chord is a teleport
SAME_S = .35         # one spell of one member this close together is one press
ROWS_S = 3           # rows of two features about one press lie this close together
STAY_S = 3.5         # hits of one ability on one member this close together are one landing
CAST_LEAD_S = 3      # the creature's cast that made a landing is this close before its first hit
STOP_S = 12          # an interrupt belongs to a cast begun at most this long before
AFTER_S = 6          # the casts this long after an ability landed on a member are read as the party's answer
LIFT = 2.5           # a spell answers an ability when it comes so many times its usual rate
MIN_CASTS = 3        # from at least so many casts of the logs, in as many windows on either side
WITH_S = .05         # a cast this close to another of the member is one the game made with it
BESIDE_S = 5         # what the others do is read this long before and after a click
MOVE_WORTH_S = 3     # a movement ability, an interrupt or an answer counts as so many member seconds in the ranking
DISTANCE_YD = 40     # a member this much farther or nearer counts as wholly elsewhere in the ranking
PARTS = ("draw", "stand", "walk", "boss")
MOVES = {"Roll", "Chi Torpedo", "Tiger's Lust", "Charge", "Heroic Leap", "Intervene", "Sprint", "Shadowstep", "Grappling Hook", "Blink", "Shimmer",
         "Divine Steed", "Wild Charge", "Stampeding Roar", "Dash", "Tiger Dash", "Ghost Wolf", "Feral Lunge", "Gust of Wind", "Spirit Walk",
         "Angelic Feather", "Wind Rush Totem", "Death's Advance", "Wraith Walk", "Aspect of the Cheetah", "Disengage", "Harpoon", "Burning Rush",
         "Demonic Circle: Teleport", "Blessing of Freedom", "Fel Rush", "Vengeful Retreat", "Infernal Strike", "Hover", "Leap of Faith",
         "Demonic Gateway"}
CLICKS = {"Placing Offering": "offering", "Gather Berries": "gather", "Burn Incense": "incense"}   # the logs' casts of a use
DISPEL_TYPES = {1: "magic", 2: "curse", 3: "disease", 4: "poison", 9: "enrage", 11: "bleed"}
MELEE = (0, 1)
TOTEMS = {5394, 1267068, 108280, 98008}     # Healing Stream, Stormstream, Healing Tide, Spirit Link: each makes a free Chain Heal (Lively Totems)
# casts without a cost that another ability makes and a log does not mark `fake`, by specialization: {spell: the casts beside which it is one, None: always}
MADE = {"Shaman-Restoration": {1064: TOTEMS}, "Warrior-Arms": {12294: None}, "Rogue-Outlaw": {185763: None}, "Rogue-Subtlety": {282449: None},
        "DemonHunter-Havoc": {185123: None}, "Paladin-Retribution": {408385: None}}
# 1261781 is a Defensive Stance that members of every class cast
ENVIRONMENT = behind.ENVIRONMENT | {1261781}


# ---------------------------------------------------------------- pure counting

def union(spans, lo, hi):
    """The length of the union of [(from, to)] inside [lo, hi]."""
    total, at = 0.0, lo
    for a, b in sorted(spans):
        a, b = max(a, at), min(b, hi)
        if b > a:
            total += b - a
            at = b
    return total


def one_press(rows):
    """[(t, name, target)] of [(t, name, target, source)] in the order of t: a name again within SAME_S, or from another feature within ROWS_S, is
    the same press. The source of a logged movement ability is its spell id: a Charge is two spells."""
    out, last = [], {}
    for t, name, target, source in sorted(rows, key=lambda r: r[0]):
        seen = last.get(name)
        if seen and (t - seen[0] < SAME_S or source != seen[1] and t - seen[0] < ROWS_S):
            continue
        last[name] = (t, source)
        out.append((t, name, target))
    return out


def health_pct(hp, most):
    """None for an event that holds no health value."""
    return None if hp is None or not most else 100 * hp / most


def near(track, t, tol):
    return MC.near_sample(track, t, tol) if track else None


def yards(track, lo, hi):
    """The chords of a track between the places of every STEP_S seconds, so that a side with more casts does not count a longer way."""
    times, total, last = [p[0] for p in track], 0.0, None
    t = lo
    while t <= hi:
        i = bisect.bisect_left(times, t)
        if 0 < i < len(track):
            a, b = track[i - 1], track[i]
            k = (t - a[0]) / (b[0] - a[0]) if b[0] > a[0] else 0
            now = (a[1] + k * (b[1] - a[1]), a[2] + k * (b[2] - a[2]))
            if last:
                d = ((now[0] - last[0]) ** 2 + (now[1] - last[1]) ** 2) ** .5
                total += d if d <= JUMP_YD else 0
            last = now
        t += STEP_S
    return total


def measure(side, member, lo, hi, shared):
    """What a member does in [lo, hi): None when it lives for less than MIN_S of it."""
    dead = side["dead"].get(member, [])
    living = hi - lo - union(dead, lo, hi)
    if living < MIN_S:
        return None
    presses = side["presses"].get(member, [])
    casts = [t for t, name, _ in presses if name in shared]
    covered = union([(t, t + CAST_S) for t in casts] + list(dead), lo, hi)
    track, tank = side["track"].get(member, []), side["track"].get(side["tank"], [])
    there = [p for p in track if lo <= p[0] < hi]
    apart = []
    if member != side["tank"]:
        for p in there:
            if q := near(tank, p[0], TANK_S):
                apart.append(((p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2) ** .5)
    return dict(s=hi - lo, living=living, idle=hi - lo - covered, casts=sum(lo <= t < hi for t in casts),
                moves=dict(Counter(name for t, name, _ in presses if lo <= t < hi and name in MOVES)), yards=yards(track, lo, hi), distance=MC.med(apart) if len(apart) >= MIN_PLACES else None,
                far=sum(d > FAR_YD for d in apart) / len(apart) if len(apart) >= MIN_PLACES else None, health=min((p[3] for p in there if p[3] is not None), default=None))


def rates(x):
    """A measure by the minute of living seconds."""
    k = 60 / x["living"]
    return dict(idle=x["idle"] * k, casts=x["casts"] * k, moves=sum(x["moves"].values()) * k, yards=x["yards"] * k, distance=x["distance"], far=x["far"],
                health=x["health"])


def cut_phases(read, end):
    """(phases, events) of one side from `phases.read`. A gather's `draw` runs from its begin to its stand, its `stand` to its end; without
    a stand it has neither. A `walk` is a way of the route, or else what follows a phase to the next begin."""
    out, events = [], []
    add = lambda name, part, a, b, running=False: out.append(dict(place=name, part=part, a=a, b=b, running=running)) if a is not None and b > a else None  # noqa: E731
    next_of = {name: b for name, _, b in route_phases.bounds(read)}
    for i, x in enumerate(read):
        a, name = x["begin"], x["name"]
        if a is None:
            continue
        after = next_of[name]
        b = end if after is None else after
        if x["kind"] == "way":
            add(name, "walk", a, b)
            continue
        done = x["end"] if x["died"] else None
        if x["kind"] == "boss":
            add(name, "boss", a, b if done is None else done, done is None and after is None)
        else:
            if x["stand"] is not None:
                add(name, "draw", a, x["stand"])
                add(name, "stand", x["stand"], b if done is None else done, done is None and after is None)
            events.append((name, a, x["stand"], done))
        if done is not None and not (i + 1 < len(read) and read[i + 1]["kind"] == "way"):
            add(name, "walk", done, b)
    return sorted(out, key=lambda p: p["a"]), events


def phase_at(side, t):
    return next((f"{p['place']}: {p['part']}" for p in side["phases"] if p["a"] <= t < p["b"]), "-")


def first_death(side):
    return min((a for v in side["dead"].values() for a, _ in v), default=float("inf"))


# ---------------------------------------------------------------- reading a log

def made_casts(casts, spec):
    """The indices of [cast event] of one logged member, in the order of time, that it did not press: marked `fake`, put on it by the dungeon, or
    made by another of its abilities (MADE)."""
    out, table = set(), MADE.get(spec, {})
    for i, e in enumerate(casts):
        spell = e["abilityGameID"]
        if e.get("fake") or spell in ENVIRONMENT:
            out.add(i)
        elif spell in table and not any(x.get("cost") for x in e.get("classResources") or []):
            beside = (x["abilityGameID"] for x in casts if abs(x["timestamp"] - e["timestamp"]) <= 1000 * WITH_S)
            if table[spell] is None or any(x in table[spell] for x in beside):
                out.add(i)
    return out


def cast_key(e):
    return e["timestamp"], e["sourceID"], e["abilityGameID"]


def made_of(r):
    """{`cast_key`} of the casts in a log that no player pressed."""
    players, by = r.players(), defaultdict(list)
    for e in r.events("Casts", "Friendlies", check=False):
        if e["type"] == "cast" and e.get("sourceID") in players:
            by[e["sourceID"]].append(e)
    return {cast_key(v[i]) for g, v in by.items() for i in made_casts(v, players[g]["spec"])}


def read_log(selector, layout_path, cache_dir):
    layout, r = places.Layout(Path(layout_path)), MC.resolve_ref(selector, MC.WclCache(cache_dir))
    players, owner, (_, abilities) = r.players(), r.owner(), r.master()
    try:
        damage, taken, fight = places.log_side(MC, layout, r)
        tank = next(iter(r.by_role("tank")), None)
        presses, track, made, freed = defaultdict(list), defaultdict(list), made_of(r), defaultdict(list)
        for e in r.events("Casts", "Friendlies"):
            g, t = e.get("sourceID"), r.fs(e["timestamp"])
            if e["type"] != "cast" or g not in players:
                continue
            if e.get("x") is not None and e.get("resourceActor", 1) == 1:
                track[g].append([t, e["x"] / 100, e["y"] / 100, health_pct(e.get("hitPoints"), e.get("maxHitPoints"))])
            if cast_key(e) in made:
                freed[g].append((t, e["abilityGameID"]))
            elif e.get("abilityGameID") not in MC.NOT_A_CAST and e.get("abilityGameID") not in MELEE:
                presses[g].append((t, e["abilityGameID"], e["targetID"] if e.get("targetID") in players else None, "log"))
        key = lambda e, who: f"{e.get(who + 'ID')}.{e.get(who + 'Instance', 0)}"  # noqa: E731
        enemy, stops = [], []
        for e in r.events("Casts", "Enemies"):
            if e["type"] in ("begincast", "cast") and e.get("abilityGameID") not in MELEE:
                enemy.append((r.fs(e["timestamp"]), e["type"] == "begincast", e["abilityGameID"], key(e, "source"), e.get("targetID") if e.get("targetID") in players else None))
        for e in r.events("Interrupts", "Friendlies"):
            if e["type"] == "interrupt":
                stops.append((r.fs(e["timestamp"]), key(e, "target"), e.get("extraAbilityGameID"), owner.get(e["sourceID"], e["sourceID"]), e.get("abilityGameID")))
        dead = defaultdict(list)
        for e in r.events("Deaths", "Friendlies", check=False):
            if e["type"] == "death" and e.get("targetID") in players:
                t = r.fs(e["timestamp"])
                dead[e["targetID"]].append((t, next((p[0] for p in track[e["targetID"]] if p[0] > t + 1), fight.n)))
    except places.Fail as e:
        raise MC.Fail(str(e))
    read, _, why = route_phases.of_log(layout, r, (damage, fight))
    if why:
        raise MC.Fail(f"log {selector} has no phases: {why}")
    phases, events = cut_phases(read, fight.n)
    return dict(label=str(selector), log=True, end=fight.n, tank=tank, members={g: dict(spec=p["spec"], role=p["role"]) for g, p in players.items()},
                raw=dict(presses), freed=dict(freed), track=dict(track), dead=dict(dead), phases=phases, events=events, hits=[(x.t, x.guid, x.spell) for x in taken if x.spell and x.original],
                enemy=enemy, stops=stops, applied=[], clicks=[], asked=[], auras={}, notes=route_phases.said(read, f"log {selector}"), clock=r.clock(),
                names={i: n for i, n in abilities.items() if n})


# ---------------------------------------------------------------- reading a key

def our_presses(P, guid, lo, hi, by_name):
    """[(second, spell or name, target, feature)] of everything a member cast, whichever feature wrote it."""
    out, second = [], lambda t: (t - P.start) / 1000

    def aim(d):
        if d.get("target_guid") in P.members:
            return d["target_guid"]
        return by_name.get(d.get("target"))
    for t, spell, source, d in MC.our_casts(P, guid, lo, hi, MC.ALL_SOURCES):
        if isinstance(spell, int):
            out.append((second(t), spell, aim(d), source))
    for feature, types in (("encounter", "gather_speed"), ("rotation", ("dispel_cast", "external_cast", "after_tank_cast", "stop_cast"))):
        for t, _, d in P.db.rows([guid], feature, types, lo, hi, P.run):
            if d.get("spell") and d.get("result", "ok") == "ok":
                out.append((second(t), d["spell"], aim(d), feature + ".other"))
    return out


def our_track(P, guid, lo, hi, times):
    """The member's places [second, x, y, health %] at the seconds of its casts alone."""
    rows = P.db.q("select t, x/100.0, y/100.0, hp, max_hp from member_sample where guid=? and run_id=? and t between ? and ? order by t", guid, P.run, lo, hi) \
        if P.db.sampled else [(*r, None, None) for r in P.db.track(guid, P.run, lo, hi)]
    samples, out = [[(t - P.start) / 1000, x, y, health_pct(hp, most)] for t, x, y, hp, most in rows], []
    for t in sorted(times):
        if s := near(samples, t, 1):
            out.append([t, *s[1:]])
    return out


def our_clicks(P, lo, hi):
    """(clicks [(second, member, name or None, entry, incense)], orders not carried out [(second, member, kind, reason)])."""
    clicks, asked = [], []
    for feature in ("gate", "boon"):
        for t, g, d in P.db.rows(list(P.members), feature, "use", lo, hi, P.run):
            if d.get("result") == "used":
                named = re.search(r"'(.+?)'", d.get("summary") or "")
                clicks.append(((t - P.start) / 1000, g, named[1] if named else None, d.get("use_entry"), feature == "boon"))
    for t, g, d in P.db.rows(list(P.members), "controller", "order", lo, hi, P.run):
        if d.get("kind") in ("gate", "boon") and d.get("state") in ("refused", "cancelled", "expired"):
            asked.append(((t - P.start) / 1000, g, f"{d['kind']} {d.get('step') or ''}".strip(), d.get("reason") or d["state"]))
    return clicks, asked


def name_clicks(keys):
    """Our clicks as [(second, member, what, kind)]; a use in combat writes its creature's entry alone, which another use of it names."""
    names = {entry: what for k in keys for _, _, what, entry, _ in k["clicks"] if what}
    for k in keys:
        named = [(t, g, names.get(entry, f"entry {entry}"), boon) for t, g, _, entry, boon in k["clicks"]]
        k["clicks"] = [(t, g, what, "incense" if boon else "offering" if "Offering" in what else "gather") for t, g, what, boon in named]


def read_key(path, run, instance, layout_path, label):
    layout, db = places.Layout(Path(layout_path)), arc.Archive(f"{path}:{run}")
    key = next(k for k in db.keys(MC.SPEC_NAMES, layout.mode) if k.instance == instance)
    rows = db.read(key)
    ours = MC.Ours(str(path))
    P = MC.Party(ours, key.run, key.group, key.start_ms, key.level, key.instance)
    P.members = key.members
    lo, hi = key.start_ms, key.start_ms + int(rows.end * 1000)
    P.chain = [(t, g, json.loads(p)) for g in key.members for t, p in ours.q(
        "select t, payload from event where guid=? and run_id=? and feature='pull' and type='chain' and t between ? and ? order by t", g, run, lo, hi)]
    fight = places.Side(layout, rows.damage, [x for x in rows.taken if x.entry], rows.end)
    by_name, tank = {m["name"]: g for g, m in key.members.items()}, key.role("tank")
    raw = {g: our_presses(P, g, lo, hi, by_name) for g in key.members}
    track = {g: our_track(P, g, lo, hi, [r[0] for r in v]) for g, v in raw.items()}
    dead = {}
    for g in key.members:
        back = sorted(t for t, who in rows.revived if who == g)
        dead[g] = [(t, next((x for x in back if x >= t), rows.end)) for t, who in rows.died if who == g]
    second = lambda t: (t - key.start_ms) / 1000  # noqa: E731
    enemy, stops = [], []
    for t, _, kind, d in ours.kind_rows("Combat", "timeline", ("enemy_cast_begin", "enemy_cast"), lo, hi, run):
        if d.get("instance_id") == instance:
            enemy.append((second(t), kind == "enemy_cast_begin", d.get("spell"), d.get("cast_id"), None))
    for t, g, d in ours.rows(list(key.members), "rotation", "interrupt_outcome", lo, hi, run):
        if d.get("result") == "interrupted":
            stops.append((second(t), d.get("cast"), d.get("spell"), g, d.get("kick_spell")))
    applied = [(second(t), d["target_guid"], d.get("aura"), d.get("dispel_type")) for t, _, d in ours.rows(list(key.members), "dispel", "applied", lo, hi, run)
               if d.get("target_guid") in key.members]
    clicks, asked = our_clicks(P, lo, hi)
    read, _, why = route_phases.of_key(layout, path, key, rows, fight)
    phases, events = cut_phases(read, rows.end)
    auras = {g: sorted({s for s, in ours.q("select distinct spell from member_aura where guid=? and run_id=? and t between ? and ?", g, run, lo, hi)})
             for g in key.members} if ours.q("select 1 from sqlite_master where name='member_aura'") else {}
    return dict(label=label, log=False, route=key.route, level=key.level, end=rows.end, tank=tank,
                members={g: dict(spec=m["spec"], role=m["role"]) for g, m in key.members.items()}, raw=raw, track=track, dead={g: v for g, v in dead.items() if v},
                phases=phases, events=events, hits=[(x.t, x.guid, x.spell) for x in rows.taken if x.spell and x.entry and (x.original or x.absorbed)], enemy=enemy, stops=stops,
                applied=applied, clicks=clicks, asked=asked, auras=auras, notes=route_phases.said(read, f"key {label}") + ([f"key {label} has no phases: {why}"] if why else []),
                names={d["spell"]: d["name"] for feature, kind in (("consumable", "used"), ("encounter", "move_ability"))
                       for _, _, d in ours.rows(list(key.members), feature, kind, lo, hi, run) if d.get("spell") and d.get("name")})


# ---------------------------------------------------------------- names and what a creature's ability is

class Facts:
    """Spell names on both sides, and the kinds of a creature's ability by name: every id of a name is one ability."""

    def __init__(self, spells, sides, dispel_types=None):
        self.spells, self.ids, self.by_id = spells, defaultdict(set), dispel_types or {}
        for s in sides:
            for spell in [x[2] for x in s["hits"]] + [x[2] for x in s["enemy"]] + [x[2] for x in s["stops"]] + [x[2] for x in s["applied"]]:
                if spell and spell not in MELEE:
                    self.ids[self.name(spell)].add(spell)
        self.applied = {self.name(x[2]): x[3] for s in sides for x in s["applied"] if x[2]}
        self.stopped = {self.name(x[2]) for s in sides for x in s["stops"] if x[2]}
        self.struck = {self.name(x[2]) for s in sides for x in s["hits"]} | set(self.applied) | {self.name(x[2]) for s in sides for x in s["enemy"] if x[4]}

    def name(self, spell):
        return spell if isinstance(spell, str) else self.spells.name(spell)

    def effects(self, name):
        tables = self.spells._db2()
        return {x for i in self.ids.get(name, ()) for x in (tables[1].get(i, ()) if tables else ())}

    def kinds(self, name):
        """{kind: detail} of an ability on members. Interruptible is one that was interrupted on a side."""
        out, effects = {}, self.effects(name)
        if name in self.stopped:
            out["interruptible"] = ""
        if name not in self.struck:
            return out
        school = self.applied.get(name) or next((DISPEL_TYPES[t] for i in sorted(self.ids[name]) if (t := self.by_id.get(i)) in DISPEL_TYPES), None)
        if any(aura in (26, 455) for _, aura in effects):      # MOD_ROOT, MOD_ROOT_2
            out["root"] = ""
        elif school:
            out["dispellable"] = school
        elif any(effect in (27, 179) or aura in (3, 23, 226) for effect, aura in effects):    # a persistent area, an area trigger, a periodic aura
            out["ground area" if any(effect in (27, 179) for effect, _ in effects) else "lasting damage"] = ""
        return out


def dispel_table(spells):
    """{spell: DispelType} of DB2 SpellCategories; empty without DB2."""
    if not spells._db2():
        return {}
    import wowdb2
    data = os.environ.get("WOWDB2_DATA_DIR") or next(str(d) for d in (MC.ROOT / "data" / "dbc" / "enUS", MC.runtime_root().parent / "wowmidnight" / "data" / "dbc" / "enUS") if d.is_dir())
    return {r["SpellID"]: r["DispelType"] for r in wowdb2.open_table("SpellCategories", directory=data).records if r["DispelType"]}


def name_presses(side, name):
    """Adds `presses`, {member: [(t, name, target)]}, and the logs' clicks."""
    source_of = lambda spell, source: spell if side["log"] and name(spell) in MOVES else source  # noqa: E731
    side["presses"] = {g: one_press([(t, name(s), target, source_of(s, source)) for t, s, target, source in v]) for g, v in side["raw"].items()}
    if side["log"]:
        side["clicks"] = sorted((t, g, n, CLICKS[n]) for g, v in side["presses"].items() for t, n, _ in v if n in CLICKS)


def shared_spells(logs, keys):
    """{spec: (names both sides cast, {name: casts} of the logs alone, {name: casts} of ours alone)}, over every key and log."""
    count = {True: defaultdict(Counter), False: defaultdict(Counter)}
    for s in (*logs, *keys):
        for g, m in s["members"].items():
            count[s["log"]][m["spec"]].update(n for _, n, _ in s["presses"].get(g, []))
    out = {}
    for spec in set(count[True]) & set(count[False]):
        a, b = count[True][spec], count[False][spec]
        out[spec] = (set(a) & set(b), Counter({n: c for n, c in a.items() if n not in b and n not in CLICKS}), Counter({n: c for n, c in b.items() if n not in a}))
    return out


# ---------------------------------------------------------------- phases and members

def pair_members(key, log):
    """[(our member, logged member, spec, role)]: the same specialization, one of the log for one of ours."""
    free, out = defaultdict(list), []
    for a, m in sorted(log["members"].items()):
        free[m["spec"]].append(a)
    for g, m in sorted(key["members"].items()):
        if free[m["spec"]]:
            out.append((g, free[m["spec"]].pop(0), m["spec"], m["role"]))
    return out


def compare_key(key, log, shared):
    """[{place, part, after_death, spec, role, ours_s, log_s, ours, log}] of one key: one row for the seconds before the party's first death, one
    for those after it, which are set beside the whole phase of the log."""
    of, out, died = {(p["place"], p["part"]): p for p in log["phases"]}, [], first_death(key)
    for p in key["phases"]:
        q = of.get((p["place"], p["part"]))
        if not q:
            continue
        for after, lo, hi in ((False, p["a"], min(p["b"], died)), (True, max(p["a"], died), p["b"])):
            if hi - lo < MIN_S:
                continue
            cut = not after and (hi < p["b"] or p["running"])
            until = min(q["b"], first_death(log), q["a"] + hi - lo if cut else q["b"])
            for g, a, spec, role in pair_members(key, log):
                x, y = measure(key, g, lo, hi, shared[spec][0]), measure(log, a, q["a"], until, shared[spec][0]) if until > q["a"] else None
                if x and y:
                    out.append(dict(key=key["label"], route=key["route"], log_label=log["label"], place=p["place"], part=p["part"], after_death=after, cut=cut, spec=spec, role=role,
                                    ours_s=x["living"], log_s=y["living"], ours=rates(x), log=rates(y), ours_moves=x["moves"], log_moves=y["moves"]))
    return out


MEASURES = ("distance", "far", "yards", "idle", "casts", "moves", "health")


def medians(rows):
    """One row per route, phase and specialization: the median of its keys on both sides, the clean seconds and those after a death apart."""
    groups, out = defaultdict(list), []
    for r in rows:
        groups[r["after_death"], r["route"], r["log_label"], r["place"], r["part"], r["spec"], r["role"]].append(r)
    for (after, route, log, place, part, spec, role), v in groups.items():
        row = dict(after_death=after, route=route, log_label=log, place=place, part=part, spec=spec, role=role, keys=len(v), cut=sum(r["cut"] for r in v),
                   ours_s=MC.med([r["ours_s"] for r in v]), log_s=MC.med([r["log_s"] for r in v]))
        for side in ("ours", "log"):
            row[side] = {m: MC.med([r[side][m] for r in v]) for m in MEASURES}
            total = Counter()
            for r in v:
                total.update(r[side + "_moves"])
            row[side + "_moves"] = {n: c / len(v) for n, c in total.most_common()}
        out.append(row)
    return out


def is_staged(key, log):
    """A key that begins at a later place than the log does: its seconds are not the log's."""
    return bool(key["phases"]) and key["phases"][0]["place"] != log["phases"][0]["place"]


def event_rows(pairs):
    """[{route, log, place, event, log second, ours, after_death}]: the seconds of draw, stand and kill of each gather, and a boss's begin and end;
    `ours` {key: second} up to the party's first death, `after_death` those later."""
    seconds, later = defaultdict(dict), defaultdict(dict)

    def events(side):
        for name, *at in side["events"]:
            yield from ((name, e, t) for e, t in zip(("draw", "stand", "kill"), at) if t is not None)
        for p in side["phases"]:
            if p["part"] == "boss":
                yield p["place"], "begin", p["a"]
                if not p["running"]:
                    yield p["place"], "end", p["b"]
    order, logs, staged = [], {}, set()
    for key, log in pairs:
        logs.setdefault((key["route"], log["label"]), log)
        if is_staged(key, log):
            staged.add((key["route"], log["label"]))
        for name, e, t in events(key):
            (seconds if t <= first_death(key) else later)[key["route"], log["label"], name, e][key["label"]] = t
    for (route, label), log in logs.items():
        for name, e, t in sorted(events(log), key=lambda x: x[2]):
            v, dead = seconds.get((route, label, name, e), {}), later.get((route, label, name, e), {})
            if v or dead:
                order.append(dict(route=route, log_label=label, place=name, event=e, log=t, ours=v, after_death=dead, clock=(route, label) not in staged))
    return order


# ---------------------------------------------------------------- clicks

def beside(side, t, but):
    """What the other members do within BESIDE_S of a second: casts, yards to the tank; dead ones are named dead."""
    out = []
    for g, m in sorted(side["members"].items()):
        if g == but:
            continue
        if any(a <= t < b for a, b in side["dead"].get(g, [])):
            out.append(f"{m['spec']} dead")
            continue
        n = sum(abs(x[0] - t) <= BESIDE_S for x in side["presses"].get(g, []))
        p = near(side["track"].get(g), t, BESIDE_S)
        q = near(side["track"].get(side["tank"]), t, BESIDE_S)
        yd = f", {((p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2) ** .5:.0f} yd" if p and q and g != side["tank"] else ""
        out.append(f"{m['spec']} {n} casts{yd}")
    return "; ".join(out)


def click_rows(side, until=float("inf")):
    return [dict(side="log" if side["log"] else "ours", label=side["label"], t=t, spec=side["members"][g]["spec"], what=what, kind=kind, phase=phase_at(side, t),
                 others=beside(side, t, g)) for t, g, what, kind in sorted(side["clicks"]) if t <= until]


# ---------------------------------------------------------------- mechanics

def landings(side, name, facts):
    """[(member, second, last hit)] of an ability on members: hits closer than STAY_S are one landing, which begins with the creature's cast up to
    CAST_LEAD_S before the first; an ability that deals no damage lands with its aura or its cast on a member."""
    ids, hits = facts.ids[name], defaultdict(list)
    for t, g, spell in side["hits"]:
        if spell in ids:
            hits[g].append(t)
    casts, out = sorted(t for t, begin, spell, _, _ in side["enemy"] if spell in ids and not begin), []
    for g, times in hits.items():
        for a, b in places.spans(times, STAY_S):
            i = bisect.bisect_right(casts, a) - 1
            out.append((g, casts[i] if i >= 0 and a - casts[i] <= CAST_LEAD_S else a, b))
    if not hits:
        out = [(g, t, t) for t, g, spell, _ in side["applied"] if spell in ids] or \
              [(g, t, t) for t, begin, spell, _, g in side["enemy"] if spell in ids and not begin and g]
    return sorted(out, key=lambda x: x[1])


def casts_answered(side, name, facts):
    """[(second, answer or None, completed)] of every begun cast of an interruptible ability; the answer is (seconds, spell, who)."""
    ids, out = facts.ids[name], []
    ends = defaultdict(list)
    for t, begin, spell, caster, _ in side["enemy"]:
        if spell in ids and not begin:
            ends[caster].append(t)
    begins = defaultdict(list)
    for t, begin, spell, caster, _ in side["enemy"]:
        if spell in ids and begin:
            begins[caster].append(t)
    for caster, times in begins.items():
        for t, following in zip(times, [*times[1:], float("inf")]):
            hi = min(following, t + STOP_S)
            stop = min(((s, spell, who) for s, on, cast, who, spell in side["stops"] if on == caster and cast in ids and t <= s < hi), default=None)
            who = side["members"].get(stop[2], {}).get("spec", "-") if stop else None
            out.append((t, (stop[0] - t, facts.name(stop[1]), who) if stop else None, not stop and any(t <= e < hi for e in ends[caster])))
    return sorted(out, key=lambda x: x[0])


def log_spans(log, keys):
    """The seconds of the log in the phases these keys played, a phase none of them finished as long as the longest of theirs."""
    out = []
    for q in log["phases"]:
        mine = [p for k in keys for p in k["phases"] if (p["place"], p["part"]) == (q["place"], q["part"])]
        if mine:
            out.append((q["a"], min(q["b"], q["a"] + max(p["b"] - p["a"] for p in mine)) if all(p["running"] for p in mine) else q["b"]))
    return out


def tally(sides, name, kind, facts, spans_of):
    """One ability on one or more sides, in each side's spans of seconds: its landings and how long they hold, or its begun casts and what
    interrupts them."""
    held, casts = [], []
    for side in sides:
        inside = lambda t, spans=spans_of(side): any(a <= t < b for a, b in spans)  # noqa: E731
        if kind == "interruptible":
            casts += [x for x in casts_answered(side, name, facts) if inside(x[0])]
        else:
            held += [b - a for _, a, b in landings(side, name, facts) if inside(a)]
    n, got = len(casts) + len(held), [x[1] for x in casts if x[1]]
    if not n:
        return None
    return dict(n=n, per_side=n / len(sides), held=MC.med(held), answered=len(got) / n, seconds=MC.med([x[0] for x in got]), completed=sum(x[2] for x in casts) / n,
                answers=dict(Counter(f"{x[1]} ({x[2]})" for x in got).most_common()))


def mechanic_rows(route, log, keys, facts):
    """Every harmful ability of a creature on members, and every cast that is interrupted, in the log and in a route's keys: ours before the
    party's first death and after it."""
    spans, out = log_spans(log, keys), []
    clean, dead = lambda k: [(0, min(k["end"], first_death(k)))], [k for k in keys if first_death(k) < k["end"]]  # noqa: E731
    minutes = sum(b - a for k in keys for a, b in clean(k)) / 60
    for name in sorted(facts.ids):
        for kind, detail in facts.kinds(name).items():
            theirs, ours = tally([log], name, kind, facts, lambda _: spans), tally(keys, name, kind, facts, clean)
            after = tally(dead, name, kind, facts, lambda k: [(first_death(k), k["end"])]) if dead else None
            if theirs or ours or after:
                out.append(dict(route=route, log_label=log["label"], ability=name, ids=sorted(facts.ids[name]), kind=kind, detail=detail, log=theirs, ours=ours, after=after,
                                log_min=sum(b - a for a, b in spans) / 60, ours_min=minutes, keys=len(keys)))
    return out


def windows(side, name, facts):
    """The seconds an ability lands on a member, one within AFTER_S of the last left out: the windows do not overlap."""
    out = []
    for t in sorted(a for _, a, _ in landings(side, name, facts)):
        if not out or t > out[-1] + AFTER_S:
            out.append(t)
    return out


def casts_after(sides, name, facts, chosen=lambda side, t: True):
    """({spec: member windows}, {(spec, spell): [seconds after the landing]}): every cast of a member in the windows it was alive at."""
    n, casts = Counter(), defaultdict(list)
    for side in sides:
        starts = [t for t in windows(side, name, facts) if chosen(side, t)]
        for g, m in side["members"].items():
            there = [t for t in starts if not any(a <= t < b for a, b in side["dead"].get(g, []))]
            n[m["spec"]] += len(there)
            for t, spell, _ in side["presses"].get(g, []):
                i = bisect.bisect_right(there, t) - 1
                if i >= 0 and t - there[i] <= AFTER_S:
                    casts[m["spec"], spell].append(t - there[i])
    return n, casts


def usual_rates(sides):
    """{(spec, spell): casts a second of its members' living seconds in the whole key}."""
    seconds, casts = Counter(), Counter()
    for side in sides:
        for g, m in side["members"].items():
            seconds[m["spec"]] += side["end"] - union(side["dead"].get(g, []), 0, side["end"])
            casts.update((m["spec"], spell) for t, spell, _ in side["presses"].get(g, []) if t >= 0)
    return {k: c / seconds[k[0]] for k, c in casts.items() if seconds[k[0]]}


def responses(logs, keys, facts):
    """What the logged members of a specialization cast after an ability landed on the party, by no list of spells: each spell that comes LIFT times its
    usual rate in the AFTER_S seconds after, with ours beside it, over every log and key. `ours_n` counts the windows before the first death."""
    usual, out, specs = usual_rates(logs), [], defaultdict(set)
    for spec, spell in usual:
        specs[spell].add(spec)
    for name in sorted(facts.struck & set(facts.ids) - {"Melee"}):
        n, casts = casts_after(logs, name, facts)
        ours_n, ours = casts_after(keys, name, facts, lambda s, t: t < first_death(s))
        after_n, after = casts_after(keys, name, facts, lambda s, t: t >= first_death(s))
        for (spec, spell), at in casts.items():
            due = usual.get((spec, spell), 0) * n[spec] * AFTER_S
            if spell in CLICKS or len(at) < MIN_CASTS or n[spec] < MIN_CASTS or not due or len(at) / due < LIFT:
                continue
            mine, late = ours.get((spec, spell), []), after.get((spec, spell), [])
            out.append(dict(ability=name, kind=", ".join(facts.kinds(name)) or "hit", spec=spec, spell=spell, specs=len(specs[spell]), log_windows=n[spec], log_casts=len(at), by_chance=due, lift=len(at) / due, log_at=MC.med(at),
                            log_rate=10 * len(at) / n[spec], ours_windows=ours_n[spec], ours_casts=len(mine), ours_at=MC.med(mine), ours_rate=10 * len(mine) / ours_n[spec] if ours_n[spec] else None,
                            after_windows=after_n[spec], after_casts=len(late)))
    return sorted(out, key=lambda x: (-(x["log_rate"] - (x["ours_rate"] or 0)), x["ability"], x["spell"]))


def unanswered(found):
    """The rows of `responses` ours do at under half the logs' rate, in enough windows of ours to tell."""
    return [x for x in found if x["ours_windows"] >= MIN_CASTS and x["ours_rate"] < x["log_rate"] / 2]


def never_cast(pairs, shared, held):
    """Every spell the logged members of a specialization cast and ours never do, by any feature's rows: its casts in the whole logs and in the phases our
    keys played; what speaks for a proc or an item's effect is beside it: the share of its casts made together with another, and how many specializations cast it."""
    logs, played, with_other, specs = {id(b): b for _, b in pairs}, Counter(), Counter(), defaultdict(set)
    for i, log in logs.items():
        spans = log_spans(log, [k for k, b in pairs if id(b) == i])
        for g, v in log["presses"].items():
            times = [t for t, _, _ in v]
            for k, (t, spell, _) in enumerate(v):
                spec = log["members"][g]["spec"]
                specs[spell].add(spec)
                played[spec, spell] += any(a <= t < b for a, b in spans)
                with_other[spec, spell] += any(0 <= j < len(v) and j != k and abs(times[j] - t) <= WITH_S for j in (k - 1, k + 1))
    out = [dict(spec=spec, spell=n, casts=c, played=played[spec, n], together=with_other[spec, n] / c, specs=len(specs[n]), aura_keys=held[spec][n])
           for spec, (_, only, _) in shared.items() for n, c in only.items()]
    return sorted(out, key=lambda x: (-x["played"], -x["casts"], x["spec"], x["spell"]))


# ---------------------------------------------------------------- the ranking

def ranked(rows, events, mechanics, missing, clicks, n_keys):
    """The differences by member seconds of one key, the largest first. Every kind of difference is put in that one unit: idle seconds as they are; a
    distance as the share of the phase it makes at DISTANCE_YD; a movement ability, an interrupt or an answer ours do not give as MOVE_WORTH_S; an event of
    the clock by how much longer the part before it is."""
    out = []

    def add(score, route, where, who, what, log, ours, keys):
        if score >= 1:
            out.append(dict(score=round(score, 1), route=route, where=where, who=who, what=what, log=log, ours=ours, keys=keys))
    for r in rows:
        if r["after_death"]:
            continue
        a, b, s, base = r["log"], r["ours"], r["ours_s"], (r["route"], f"{r['place']}: {r['part']}", r["spec"])
        add(abs(b["idle"] - a["idle"]) / 60 * s, *base, "seconds without a cast, per minute", a["idle"], b["idle"], r["keys"])
        add(abs(b["moves"] - a["moves"]) / 60 * s * MOVE_WORTH_S, *base, "movement abilities, per minute", a["moves"], b["moves"], r["keys"])
        if a["distance"] is not None and b["distance"] is not None:
            add(min(abs(b["distance"] - a["distance"]) / DISTANCE_YD, 1) * s, *base, "yards to the tank", a["distance"], b["distance"], r["keys"])
    last = {}
    for e in events:
        ours, before = MC.med(e["ours"].values()), last.get((e["route"], e["log_label"]))
        if ours is None:
            continue
        if before:
            both = [(e["ours"][k] - before["ours"][k]) for k in e["ours"] if k in before["ours"]]
            if both:
                add(abs(MC.med(both) - (e["log"] - before["log"])), e["route"], e["place"], "party", f"seconds from {before['place']} {before['event']} to {e['event']}",
                    e["log"] - before["log"], MC.med(both), len(both))
        elif e["clock"]:
            add(abs(ours - e["log"]), e["route"], e["place"], "party", f"second of the {e['event']}", e["log"], ours, len(e["ours"]))
        last[e["route"], e["log_label"]] = e
    for m in mechanics:
        a, b = m["log"], m["ours"]
        if not a or not b:
            continue
        n = b["per_side"]
        if m["kind"] == "interruptible":
            add(abs(b["completed"] - a["completed"]) * n * MOVE_WORTH_S, m["route"], m["ability"], "party", "share of casts completed", a["completed"], b["completed"], m["keys"])
        elif m["kind"] != "interruptible":
            add(abs(b["held"] - a["held"]) * n, m["route"], m["ability"], "party", f"seconds under the {m['kind']}", a["held"], b["held"], m["keys"])
    for x in missing:
        add((x["log_rate"] - x["ours_rate"]) / 10 * x["ours_windows"] / n_keys * MOVE_WORTH_S, "all", x["ability"], x["spec"],
            f"{x['spell']} in the {AFTER_S} s after, in 10 windows ({x['log_casts']} casts in {x['log_windows']}, {x['ours_casts']} in {x['ours_windows']})", x["log_rate"], x["ours_rate"], n_keys)
    for route, kind, log, ours, keys in clicks:
        add(abs(ours - log) * MOVE_WORTH_S, route, "clicks", "party", f"{kind} clicks to the same second", log, ours, keys)
    return sorted(out, key=lambda x: (-x["score"], x["route"], x["where"], x["who"]))


def click_counts(pairs):
    """[(route, kind, clicks of the log, median of ours, keys)], each key against the log to the key's own first death or
    end, a key staged at a later place against the places it played."""
    by = defaultdict(list)
    for key, log in pairs:
        until, spans = min(key["end"], first_death(key)), log_spans(log, [key])
        of_log = [k for t, _, _, k in log["clicks"] if (any(a <= t < b for a, b in spans) if is_staged(key, log) else t <= until)]
        for kind in ("offering", "incense"):
            by[key["route"], kind].append((of_log.count(kind), sum(k == kind and t <= until for t, _, _, k in key["clicks"])))
    return [(route, kind, MC.med([a for a, _ in v]), MC.med([b for _, b in v]), len(v)) for (route, kind), v in by.items() if any(map(any, v))]


# ---------------------------------------------------------------- which log, and the whole

SHARED = ("byplace", "align", "swings", "timeline", "gathers", "phases", "pergather", "kills", "stretch", "topped", "taken", "castclock")   # the modules that hold `MC`


def load_run():
    """mplus-run as a module: its choice of the log a key is compared with."""
    if "mplus_run_for_timeline" in sys.modules:
        return sys.modules["mplus_run_for_timeline"]
    loader = importlib.machinery.SourceFileLoader("mplus_run_for_timeline", str(RUN_DIR / "mplus-run"))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("mplus_run_for_timeline", loader))
    kept = sys.modules.get("mplus_compare")
    sys.modules["mplus_run_for_timeline"] = mod
    # mplus-run loads its own copy of mplus-compare, which points the shared modules at itself: they stay with this one
    shared = {m: m.MC for name in SHARED if (m := sys.modules.get(name))}
    loader.exec_module(mod)
    for m, mc in shared.items():
        m.MC = mc
    if kept:
        sys.modules["mplus_compare"] = kept
    else:
        sys.modules.pop("mplus_compare", None)
    return mod


def data_file(keys, name):
    folder = Path(os.environ.get("MPLUS_RUN_DUNGEONS") or RUN_DIR / "dungeons")
    found = [p for p in sorted(folder.glob("*.toml")) if (p.stem == name if name else places.Layout(p).mode in {k.challenge_mode for k in keys})]
    if not found:
        raise MC.Fail(f"no dungeon data file under {folder} for {name or 'these keys'}")
    return found[0]


def collect(specs, ref=None, dungeon=None, party=None, level=None, cache=None, readers=None):
    """(pairs [(key, log)], notes): every key of the archives beside its log, read in parallel. `readers`: another (read_key, read_log)."""
    key_reader, log_reader = readers or (read_key, read_log)
    cache, found, notes = str(cache or MC.runtime_root() / "cache" / "warcraftlogs"), [], []
    for spec in specs:
        try:
            db = arc.Archive(spec, MC.runtime_root())
        except (arc.ArchiveError, RuntimeError) as e:
            raise MC.Fail(str(e))
        found += [(db, k) for k in db.keys(MC.SPEC_NAMES) if (not party or k.label in party) and (not level or k.level == level)]
    if not found:
        raise MC.Fail("no keystone of the archives matches")
    layout = data_file([k for _, k in found], dungeon)
    dun = load_run().Dungeon(layout)
    found = [(db, k) for db, k in found if k.challenge_mode == dun.mode]
    many = len({db.label for db, _ in found}) > 1
    unread, logs = {}, {}
    specs_of = lambda k: [m["spec"] for m in k.members.values()]  # noqa: E731

    def chosen(k):
        if ref:
            return ref
        got = dun.log_beside(k.route, k.level, specs_of(k), unread)
        return got["log"] if got else None
    MC.WclCache(cache)      # the index of the cache is written once, before the processes read it
    with ProcessPoolExecutor(os.cpu_count() or 4, mp_context=multiprocessing.get_context("fork")) as pool:
        jobs = [pool.submit(key_reader, str(db.path), k.run, k.instance, str(layout), f"{db.label} {k.label}" if many else k.label) for db, k in found]
        while want := {c for _, k in found if (c := chosen(k))} - set(logs):
            for run, job in {run: pool.submit(log_reader, run, str(layout), cache) for run in sorted(want)}.items():
                try:
                    logs[run] = job.result()
                except MC.Fail as e:
                    if ref:
                        raise
                    unread[run] = str(e)
                    notes.append(f"log {run} is not read: {e}")
        sides = [j.result() for j in jobs]
    pairs = [(s, logs[c]) for s, (_, k) in zip(sides, found) if (c := chosen(k))]
    if not pairs:
        raise MC.Fail("no stored log to compare these keys with: " + "; ".join(notes or ["mplus-ref list"]))
    notes += [f"key {s['label']}: no stored log" for s, (_, k) in zip(sides, found) if not chosen(k)]
    for (_, k), s in zip(found, sides):
        own = dun.own_log(k.route)
        if not ref and own != chosen(k):
            notes.append(f"key {s['label']} (route {k.route}): route's own log {own or 'none'}; compared with {chosen(k)}, the choice of mplus-run report")
    return pairs, notes


def analyse(pairs, notes=(), spells=None, dispel_types=None):
    """The whole result as one dictionary of plain values."""
    logs, keys = list({id(b): b for _, b in pairs}.values()), [a for a, _ in pairs]
    spells = spells or MC.Spells(extra={int(i): n for s in logs for i, n in s["names"].items()})
    facts = Facts(spells, [*logs, *keys], dispel_table(spells) if dispel_types is None else dispel_types)
    for s in (*logs, *keys):
        name_presses(s, facts.name)
    name_clicks(keys)
    shared = shared_spells(logs, keys)
    rows = [r for key, log in pairs for r in compare_key(key, log, shared)]
    middle, events = medians(rows), event_rows(pairs)
    routes = defaultdict(list)
    for key, log in pairs:
        routes[key["route"], log["label"]].append((key, log))
    mechanics = [m for (route, _), v in sorted(routes.items()) for m in mechanic_rows(route, v[0][1], [k for k, _ in v], facts)]
    found = responses(logs, keys, facts)
    clicks = {f"{route} / log {label}": click_rows(v[0][1], max(k["end"] for k, _ in v)) + [r for k, _ in v for r in click_rows(k)] for (route, label), v in sorted(routes.items())}
    held = defaultdict(Counter)
    for k in keys:
        for g, v in k["auras"].items():
            held[k["members"][g]["spec"]].update({facts.name(s) for s in v})
    only_ours = [dict(spec=spec, spell=n, casts=c) for spec, (_, _, b) in sorted(shared.items()) for n, c in b.most_common()]
    counts = click_counts(pairs)
    asked = Counter((k["route"], what, why) for k in keys for _, _, what, why in k["asked"])
    unpaired = sorted({f"{k['label']}: {m['spec']}" for k, log in pairs for g, m in k["members"].items() if g not in {x[0] for x in pair_members(k, log)}})
    return dict(pairs=[dict(key=k["label"], route=k["route"], level=k["level"], log=log["label"], end=k["end"], first_death=None if first_death(k) == float("inf") else first_death(k))
                       for k, log in pairs], clocks=[c for s in logs if (c := s["clock"])], ranked=ranked(middle, events, mechanics, unanswered(found), counts, len(keys)), events=events, medians=middle, keys=rows,
                clicks=clicks, click_counts=counts, orders_not_done=[dict(route=r, order=w, reason=y, n=n) for (r, w, y), n in asked.most_common()], mechanics=mechanics, responses=found, missing=unanswered(found),
                never_cast=never_cast(pairs, shared, held), only_ours=only_ours, notes=[*notes, *(n for s in (*logs, *keys) for n in s["notes"]), *([f"members without their specialization in the log: {', '.join(unpaired)}"] if unpaired else [])])


# ---------------------------------------------------------------- the report

def counted(by, n=3, digits=0):
    return ", ".join(f"{name} {c:.{digits}f}" for name, c in list(by.items())[:n]) or "-"


def two(a, b, d=0):
    f = lambda x: "-" if x is None else f"{x:.{d}f}"  # noqa: E731
    return f"{f(a)} / {f(b)}"


def member_table(rows):
    cols = ["phase", "member", "keys", "s", "yd to the tank", f"% over {FAR_YD} yd", "yd moved/min", "s without a cast/min", "casts/min", "lowest health %", "movement abilities"]
    pct = lambda x: None if x is None else 100 * x  # noqa: E731
    out = []
    for r in rows:
        a, b = r["log"], r["ours"]
        out.append([f"{r['place']}: {r['part']}", r["spec"], r.get("keys", r.get("key")), two(r["log_s"], r["ours_s"]), two(a["distance"], b["distance"]), two(pct(a["far"]), pct(b["far"])),
                    two(a["yards"], b["yards"]), two(a["idle"], b["idle"], 1), two(a["casts"], b["casts"], 1), two(a["health"], b["health"]),
                    f"{counted(r['log_moves'], digits=1)} / {counted(r['ours_moves'], digits=1)}"])
    return cols, out


def sections(doc, top=30, per_key=True):
    S, out = MC.Section, []
    s = S("ranked", "The largest differences")
    s.sources.append("member seconds of one key: idle seconds as they are; yards to the tank as the share of the phase they make at "
                     f"{DISTANCE_YD} yd; a movement ability, an interrupt or an answer as {MOVE_WORTH_S} s; the clock by the longer or shorter part. Median of a route's keys before "
                     "the party's first death; both directions are listed")
    d = lambda x: f"{x:.2f}" if isinstance(x, float) and abs(x) < 1 else f"{x:.1f}"  # noqa: E731
    s.table(f"The {min(top, len(doc['ranked']))} largest of {len(doc['ranked'])}", ["#", "member s", "route", "where", "who", "what", "log", "ours", "keys"],
            [[i, r["score"], r["route"], r["where"], r["who"], r["what"], d(r["log"]), d(r["ours"]), r["keys"]] for i, r in enumerate(doc["ranked"][:top], 1)])
    s.table("The keys", ["key", "route", "level", "log", "read to s", "first death s"], [[p["key"], p["route"], p["level"], p["log"], round(p["end"]), p["first_death"]] for p in doc["pairs"]])
    s.notes += doc["notes"]
    out.append(s)
    each = lambda by: " ".join(f"{k}:{t:.0f}" for k, t in sorted(by.items())) or "-"  # noqa: E731
    s = S("phases", "Phases by event: log / ours")
    s.sources.append(f"draw: a gather's begin; stand: its stand; kill: its end; {route_phases.RULE}")
    s.table("Seconds of the key", ["route", "place", "event", "log", "ours, median", "keys", "each key", "after a death"],
            [[e["route"], e["place"], e["event"], round(e["log"]), round(MC.med(e["ours"].values())) if e["ours"] else None, len(e["ours"]), each(e["ours"]), each(e["after_death"])]
             for e in doc["events"]])
    out.append(s)
    s = S("members", "Members by phase: log / ours")
    s.sources.append(f"places at casts on both sides; a second counts as without a cast from {CAST_S} s after the last one, over the spells both sides cast; "
                     "a phase our keys end early is compared with as many seconds of the log's; dead seconds left out")
    for route in sorted({r["route"] for r in doc["medians"]}):
        for after in (False, True):
            if rows := [r for r in doc["medians"] if r["route"] == route and r["after_death"] == after]:
                s.table(f"{route}, log {rows[0]['log_label']}: " + ("after the party's first death (the log's whole phase)" if after else "before the party's first death"), *member_table(rows))
    out.append(s)
    s = S("clicks", "Offerings and other clicks")
    s.table("Clicks to the same second (each key's first death or end), median", ["route", "kind", "log", "ours", "keys"], [list(x) for x in doc["click_counts"]])
    if doc["orders_not_done"]:
        s.table("Our orders not carried out", ["route", "order", "reason", "orders"], [[x["route"], x["order"], x["reason"], x["n"]] for x in doc["orders_not_done"]])
    for title, rows in doc["clicks"].items():
        s.table(title, ["side", "key", "second", "who", "what", "phase", f"the others within {BESIDE_S} s"],
                [[r["side"], r["label"], f"{r['t']:.0f}", r["spec"], r["what"], r["phase"], r["others"]] for r in rows])
    s.notes.append("a log holds a gathering only when it is a cast (Gather Berries), so gathers are not counted against each other")
    out.append(s)
    s = S("mechanics", "Harmful abilities: log / ours before the party's first death")
    s.sources.append(f"no list of spells is searched: a row is any spell of a logged member that comes at least {LIFT} times its usual rate of the whole key in the {AFTER_S} s after the ability landed on the "
                     f"party, from at least {MIN_CASTS} casts. A high ratio can be chance or the size of the pack that came with the ability: read it with its windows, its casts and the casts its usual rate "
                     "makes there; a spell many specializations cast is an item's or the place's effect")
    s.table("What the logged members cast after an ability landed and ours cast less than half as often", ["ability", "kind", "member", "spell", "specs of the logs that cast it", "log: casts / windows", "casts by the usual rate", "times usual",
            "log at s", "ours: casts / windows", "ours at s", "in 10 windows, log / ours", "ours after a death"],
            [[x["ability"], x["kind"], x["spec"], x["spell"], x["specs"], f"{x['log_casts']} / {x['log_windows']}", round(x["by_chance"], 1), round(x["lift"], 1), round(x["log_at"], 1),
              f"{x['ours_casts']} / {x['ours_windows']}", x["ours_at"] and round(x["ours_at"], 1), two(x["log_rate"], x["ours_rate"], 1), f"{x['after_casts']} / {x['after_windows']}"] for x in doc["missing"]])
    rest = [x for x in doc["responses"] if x not in doc["missing"]]
    s.notes.append(f"{len(rest)} further such rows are in report.json (`responses`): ours cast the spell about as often, or met the ability in fewer than {MIN_CASTS} windows")
    pct = lambda x, k: None if not x else 100 * x[k]  # noqa: E731
    get = lambda x, k: x[k] if x else None  # noqa: E731
    per_min = lambda m: two(m["log"] and m["log"]["n"] / m["log_min"], m["ours"] and m["ours"]["n"] / m["ours_min"], 1)  # noqa: E731
    s.table("Casts that are interrupted, by route", ["route", "cast", "begun/min", "interrupted %", "s to the interrupt", "completed %", "the log's interrupts", "ours", "ours after a death: n, interrupted %"],
            [[m["route"], m["ability"], per_min(m), two(pct(m["log"], "answered"), pct(m["ours"], "answered")), two(get(m["log"], "seconds"), get(m["ours"], "seconds"), 1),
              two(pct(m["log"], "completed"), pct(m["ours"], "completed")), counted(get(m["log"], "answers") or {}), counted(get(m["ours"], "answers") or {}),
              f"{m['after']['n']}, {100 * m['after']['answered']:.0f}" if m["after"] else "-"] for m in doc["mechanics"] if m["kind"] == "interruptible"])
    s.table("Landings on members, by route", ["route", "ability", "kind", "landings/min", "s from the landing to its last hit", "ours after a death: n, s"],
            [[m["route"], m["ability"], f"{m['kind']} {m['detail']}".strip(), per_min(m), two(get(m["log"], "held"), get(m["ours"], "held"), 1),
              f"{m['after']['n']}, {m['after']['held']:.1f}" if m["after"] else "-"] for m in doc["mechanics"] if m["kind"] != "interruptible"])
    out.append(s)
    s = S("never", "Abilities only one side casts")
    s.sources.append("over every feature's rows of ours, the movement abilities and orders among them, by name. These casts are left out of idle seconds and casts. A log's casts hold procs and item "
                     "effects: one made together with another cast, or by members of many specializations, is likely one. Where our members carried its aura, ours have it "
                     "without a row of the cast")
    s.table("What logged members cast and our members of the specialization never do", ["spec", "spell", "casts in the phases ours played", "in the whole logs", "% together with another cast",
            "specs that cast it", "keys of ours with its aura on the member"],
            [[x["spec"], x["spell"], x["played"], x["casts"], round(100 * x["together"]), x["specs"], x["aura_keys"]] for x in doc["never_cast"]])
    s.table("What only ours cast", ["spec", "spell", "casts"], [[x["spec"], x["spell"], x["casts"]] for x in doc["only_ours"]])
    out.append(s)
    if per_key:
        s = S("keys", "Members by phase, each key: log / ours")
        for after in (False, True):
            for route in sorted({r["route"] for r in doc["keys"]}):
                if rows := [r for r in doc["keys"] if r["route"] == route and r["after_death"] == after]:
                    cols, table = member_table(rows)
                    s.table(f"{route}: " + ("after the party's first death" if after else "before the party's first death"), [c if c != "keys" else "key" for c in cols], table)
        out.append(s)
    return out
