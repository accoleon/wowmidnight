"""What the compiled leveling rows need from the world: the entries a row works on, their spawns near its point, the
respawn time of an unbound row and the target list (`targets.jsonl`).

The world is read once by the compiler (tc-probe's World, the quest objectives, the loot tables); nothing here queries.
A row's entries are `(kind, entries)` pairs: the first entry is the one the row or its objective names, the others do as well.
"""

import dataclasses
import json
import math
import re
from collections import defaultdict

MONSTER, ITEM, GAMEOBJECT, TALKTO = 0, 1, 2, 3           # quest_objectives.Type
RESPAWN_ACTIONS = ("kill", "mob", "talk", "click", "use", "collect")
OBJECT_ACTIONS = ("click", "use")
ITEM_ACTIONS = ("use", "collect", "buy")
# Yards round a point whose spawns a bot waits for: what it looks for by itself, then what it is walked to.
NEAR_YARDS = (120.0, 300.0)
FROM_MAX = 12                                            # sources listed per item, the nearest first
NAME_RE = re.compile(r"^\s*(?:kill|talk|click(?:npc)?|collect|loot|use|buy|accept|turnin)\s+(?:\d+\s+)?(?:the\s+)?([^|#]+?)\s*(?:##|\||$)")
# A scenario goal numbers its criterion (`##step/criterion`) where other goals name a creature or object.
SCENARIO_GOAL_RE = re.compile(r"\|scenariogoal [^|]*##(\d+)(?:/\d+)?")
PLACEHOLDER_NAMES = {"", "Item", "Creature", "Spell", "Object"}


@dataclasses.dataclass
class Facts:
    """`world`: tc-probe's World. `objectives`: quest -> the shown objectives [(Type, ObjectID, Flags)], as a guide counts
    them. `killers`: credit entry -> the creatures that name it in KillCredit1/2. `sources`: item -> [(kind, entry, how)]
    of the loot and the vendors that give it. `credits`: credit entry -> [(kind, entry, action, how)] of the C++ scripts that give it;
    `givers`: the same of every giver."""
    world: object
    objectives: dict = dataclasses.field(default_factory=dict)
    killers: dict = dataclasses.field(default_factory=dict)
    sources: dict = dataclasses.field(default_factory=dict)
    credits: dict = dataclasses.field(default_factory=dict)
    givers: dict = dataclasses.field(default_factory=dict)


def objective_of(r, facts):
    """The row's quest objective `(Type, ObjectID, Flags)`, or None."""
    shown, n = facts.objectives.get(r.get("quest_id"), ()), r.get("objective_index")
    return shown[n - 1] if n and n <= len(shown) else None


def row_entries(r, facts):
    """The `(kind, entries)` pairs a row works on: its own creature, object and item, else its objective's. A `use` row that
    names no creature or object uses its item on the objective's."""
    out, action = [], r["action"]
    goal = SCENARIO_GOAL_RE.search(r.get("raw") or "")
    if goal and int(goal[1]) in (r.get("npc_id"), r.get("gameobject_id"), r.get("item_id")):
        return []
    if r.get("npc_id"):
        out.append(("creature", tuple(dict.fromkeys([r["npc_id"], *(r.get("npc_ids") or ())]))))
    if r.get("gameobject_id") and action in OBJECT_ACTIONS:
        out.append(("gameobject", tuple(dict.fromkeys([r["gameobject_id"], *(r.get("gameobject_ids") or ())]))))
    if r.get("item_id") and action in ITEM_ACTIONS:
        out.append(("item", (r["item_id"],)))
    if not out or action == "use" and out[0][0] == "item":
        out += [p for p in objective_entries(r, facts) if p[0] != "item" or not out]
    return out


def objective_entries(r, facts):
    """The `(kind, entries)` pair of the row's quest objective."""
    typ, entry = (objective_of(r, facts) or (None, 0))[:2]
    if entry > 0 and typ in (MONSTER, TALKTO):
        return [("creature", tuple(dict.fromkeys([entry, *sorted(facts.killers.get(entry, ()))])))]
    if entry > 0 and typ in (ITEM, GAMEOBJECT):
        return [("item" if typ == ITEM else "gameobject", (entry,))]
    return []


def standing(spawns):
    """The spawns that are there by default: no object that waits for a script, and none of a game event unless all are."""
    there = [s for s in spawns if s.respawn >= 0]
    return [s for s in there if not any(e > 0 for e in s.events)] or there


def spawns_near(spawns, map_id, x, y):
    """`(the spawns near the point, yards to the nearest)`: those on the map within the first of NEAR_YARDS that holds
    one, else the nearest one alone. `([], None)` when none stands on the map; every one of the map without a point."""
    on_map = [s for s in spawns if s.map == map_id]
    if not on_map or x is None or y is None:
        return on_map, None
    at = sorted(((math.hypot(s.x - x, s.y - y), s.guid, s) for s in on_map), key=lambda d: d[:2])
    for reach in NEAR_YARDS:
        if at[0][0] <= reach:
            return [s for d, _g, s in at if d <= reach], at[0][0]
    return [at[0][2]], at[0][0]


class Spawns:
    """The standing spawns of entries on a map, kept per run: rows of many guides ask for the same ones."""

    def __init__(self, facts):
        self.facts, self._of, self._near = facts, {}, {}

    def of(self, kind, entries):
        """Spawns of creatures or objects; of an item, the ones of everything that gives it."""
        key = (kind, entries)
        if key not in self._of:
            pairs = [(k, e) for i in entries for k, e, _how in self.facts.sources.get(i, ())] if kind == "item" \
                else [(kind, e) for e in entries]
            self._of[key] = standing([s for k, e in pairs for s in self.facts.world.spawns(k, e)])
        return self._of[key]

    def near(self, kind, entries, map_id, x, y):
        key = (kind, entries, map_id, x, y)
        if key not in self._near:
            self._near[key] = spawns_near(self.of(kind, entries), map_id, x, y)
        return self._near[key]


def fill_unbound_respawn(records, facts, spawns):
    """`respawn_s` of the unbound rows: the shortest respawn of the target's spawns near the point, since the bot goes on
    with the first one that is back. A bound row keeps its value. Returns how many rows got one."""
    got = 0
    for r in records:
        if r.get("bound") or r.get("respawn_s") is not None or r["action"] not in RESPAWN_ACTIONS \
                or r.get("map_id") is None or r.get("instance_map") is not None:
            continue
        # An item in the bags is not waited for; a creature nothing spawns is stood in for by the objective's own.
        pairs = [p for p in row_entries(r, facts) if r["action"] != "use" or p[0] != "item"]
        for kind, entries in dict.fromkeys(pairs + objective_entries(r, facts)):
            near, _yd = spawns.near(kind, entries, r["map_id"], r.get("world_x"), r.get("world_y"))
            if near:
                r["respawn_s"] = min(s.respawn for s in near)
                got += 1
                break
    return got


# --- the target list ------------------------------------------------------------------------------------------------

def addon_name(r):
    """The name the addon gives the row's target, or None (RestedXP names no item and gives a quest's title)."""
    if r.get("npc_name") and r["action"] not in ("accept", "turnin"):
        return r["npc_name"]
    m = NAME_RE.match(r.get("raw") or "")
    name = m.group(1).strip() if m else ""
    return None if name in PLACEHOLDER_NAMES else name


def giver_target(r, facts):
    """`(role, kind, entries)` of an accept or turn-in row: the npc the addon names, else the quest's own starter or
    ender nearest the point first. The kind is `quest` when neither names one."""
    role = "starter" if r["action"] == "accept" else "ender"
    rel = facts.world.quest_givers(r["quest_id"])
    known = [(g.kind, g.entry) for g in (rel.starters if role == "starter" else rel.enders)]

    def yards(k, e):
        return min((math.hypot(s.x - r["world_x"], s.y - r["world_y"]) for s in facts.world.spawns(k, e)
                    if s.map == r.get("map_id") and r.get("world_x") is not None), default=math.inf)
    known.sort(key=lambda g: (yards(*g), g))
    named = ("creature", r["npc_id"]) if r.get("npc_id") else None
    first = named or (known[0] if known else ("quest", r["quest_id"]))
    return role, first, [g for g in known if g != first]


def build_targets(records, facts, spawns):
    """One dict per (role, kind, entry, map, quest, objective) the leveling rows need, in the order of the rows."""
    out = {}
    for r in records:
        if r.get("instance_map") is not None:
            continue
        action, quest = r["action"], r.get("quest_id")
        if action in ("accept", "turnin"):
            if not quest:
                continue
            role, first, others = giver_target(r, facts)
            wanted = [(role, first, others, None)]
        elif action in (*RESPAWN_ACTIONS, "objective", "buy"):
            obj = objective_of(r, facts)
            wanted = [("target", (kind, entries[0]), [(kind, e) for e in entries[1:]], obj)
                      for kind, entries in row_entries(r, facts)]
        else:
            continue
        for role, first, others, obj in wanted:
            index = r.get("objective_index") if role == "target" else None
            key = (role, *first, r.get("map_id"), quest, index)
            t = out.get(key)
            if t is None:
                t = out[key] = {"role": role, "kind": first[0], "entry": first[1], "name": None, "map": r.get("map_id"),
                                "quest": quest, "objective": index, "objective_type": obj[0] if obj else None,
                                "objective_id": obj[1] if obj else None, "named": False, "actions": [], "any_of": [],
                                "point": None, "area": r.get("area_id"), "needs": {}}
                if role != "target":
                    finding = facts.world.giver_defect(quest, role)
                    t["exempt"] = finding[1] if finding and finding[0].endswith("_exempt") else None
            t["name"] = t["name"] or addon_name(r)
            t["named"] = t["named"] or first[1] in (r.get("npc_id"), r.get("gameobject_id"), r.get("item_id"))
            if action not in t["actions"]:
                t["actions"].append(action)
            t["any_of"] += [list(o) for o in others if list(o) not in t["any_of"]]
            need = t["needs"].setdefault((r["source"], r["guide"], r.get("faction") or "Both"), {"orders": [], "points": []})
            if r["order"] not in need["orders"]:
                need["orders"].append(r["order"])
            points = [(r.get("world_x"), r.get("world_y"))] + [(p["x"], p["y"]) for p in r.get("hunt_points") or ()
                                                               if p["map_id"] == r.get("map_id")]
            for x, y in points:
                if x is not None and y is not None and [x, y] not in need["points"]:
                    need["points"].append([x, y])
                    t["point"] = t["point"] or [x, y]
    for t in out.values():
        x, y = t["point"] or (None, None)
        kind, entries = t["kind"], (t["entry"], *(e for k, e in t["any_of"] if k == t["kind"]))
        near, yards = spawns.near(kind, entries, t["map"], x, y) if kind != "quest" else ([], None)
        t["spawns_near"], t["nearest_yd"] = len(near) if yards is None or yards <= NEAR_YARDS[-1] else 0, yards and round(yards, 1)
        t["respawn_s"] = min((s.respawn for s in near), default=None)
        if kind == "item":
            listed = facts.sources.get(t["entry"], ())
            order = {(k, e): spawns_near(standing(facts.world.spawns(k, e)), t["map"], x, y)[1] for k, e, _how in listed}
            ranked = sorted(listed, key=lambda g: (order[g[:2]] is None, order[g[:2]] or 0.0, g))
            t["from"] = [{"kind": k, "entry": e, "how": how, "nearest_yd": order[k, e] and round(order[k, e], 1)}
                         for k, e, how in ranked[:FROM_MAX]]
            t["from_count"] = len(listed)
        script = facts.credits.get(t["objective_id"], ()) if t["objective_type"] == MONSTER else ()
        if script:
            t["script_credit"] = [list(g) for g in script]
        t["needs"] = [{"source": s, "guide": g, "faction": f, **need} for (s, g, f), need in t["needs"].items()]
    return list(out.values())


def target_lines(targets):
    return (json.dumps(t, ensure_ascii=False) + "\n" for t in targets)


def killers_of(templates):
    """credit entry -> {creatures that name it in KillCredit1/2}. `templates`: entry -> {"kc": {entries}}."""
    out = defaultdict(set)
    for e, info in templates.items():
        for c in info["kc"]:
            out[c].add(e)
    return dict(out)
