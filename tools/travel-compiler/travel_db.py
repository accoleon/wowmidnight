"""World-DB / DB2 facts for the compile-time cross-check (item 521).

The world tables come through tc-probe's `Db` (tools/tc-probe/world.py; by default its snapshot of what live
loads): `load_tables` reads the matcher's few tables, `load_diag` every spawn for `--diagnose`. The DB2 side
(`wowdb2`): AreaTrigger positions, item -> use-spell, UiMapXMapArt phases. `Facts` is the in-memory result the
matcher queries.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict

CELL = 100.0
NPCFLAG_GOSSIP = 0x1
NPCFLAG_SPELLCLICK = 0x1000000
NPCFLAG_FLIGHTMASTER = 0x2000   # UnitDefines.h UNIT_NPC_FLAG_FLIGHTMASTER
PORTAL_GO_TYPES = (10, 22)          # goober, spellcaster: always a portal candidate
# Other types are portals only by name: TDB has 'Portal to X' / 'Instance Portal' as generic (5), door (0), etc.
# (measured 2026-10-14: 105 type-5 and 13 type-0 templates named like portals; a bare 'Gate' door is NOT one).
PORTAL_NAME_TYPES = (0, 1, 2, 3, 5, 8, 30, 43)
PORTAL_NAME_RE = re.compile(r"portal|teleporter|waygate|gateway|beacon|\brift\b|rootway|mole machine|translocat",
                            re.I)


def is_portal_template(typ, name):
    if typ in PORTAL_GO_TYPES:
        return True
    return typ in PORTAL_NAME_TYPES and bool(PORTAL_NAME_RE.search(str(name or "")))


class Grid:
    """Points bucketed by (map, 100-yard cell) for radius queries."""

    def __init__(self):
        self.cells = defaultdict(list)

    def add(self, map_id, x, y, payload):
        self.cells[(map_id, int(x // CELL), int(y // CELL))].append((x, y, payload))

    def near(self, map_id, x, y, radius):
        span = int(radius // CELL) + 1
        cx, cy = int(x // CELL), int(y // CELL)
        out = []
        for gx in range(cx - span, cx + span + 1):
            for gy in range(cy - span, cy + span + 1):
                for px, py, payload in self.cells.get((map_id, gx, gy), ()):
                    d = math.hypot(px - x, py - y)
                    if d <= radius:
                        out.append((d, payload))
        out.sort(key=lambda t: t[0])
        return out


class Facts:
    def __init__(self):
        self.gameobjects = Grid()      # payload (entry, spell|None)
        self.creatures = Grid()        # payload (entry, flags frozenset{'spellclick','gossip'}, spells tuple)
        self.triggers = Grid()         # payload (trigger_id, extent, tgt_map, tgt_x, tgt_y)
        self.trigger_exits = defaultdict(list)    # map -> [(trigger_id, x, y, tgt_map, tgt_x, tgt_y)]: a chain's exit
        self.crossable_maps = set()    # Map.db2 MapType != 1 (not a continent): a trigger chain may cross one
        self.spell_targets = defaultdict(list)    # spell -> [(map, x, y)]
        self.events = {}               # description.lower() -> event id
        self.transports = []           # (entry, name)
        self.item_spells = {}          # item -> [spell]
        self.taxi_spawns = defaultdict(list)      # flight master npc entry -> [(map, x, y)]
        self.flightmasters = Grid()               # payload: entry of every spawned npcflag-FLIGHTMASTER creature
        self.taxi_npcflag = {}                    # LibTaxi npcid -> creature_template.npcflag (absent: no template)
        self.map_creatures = {}                   # map -> creature spawn count
        self.gossip_menus = defaultdict(list)     # creature entry -> [MenuID] (creature_template_gossip)
        self.gossip_options = defaultdict(list)   # MenuID -> [(OptionID, OptionText, ActionMenuID)]
        self.gossip_actions = defaultdict(set)    # (creature entry, menu, option) -> {action_type} of SmartAI event 62 rows
        self.script_names = {}                    # creature entry -> non-empty ScriptName (a C++ script)
        self.spell_scripts = set()                # spells with a C++ SpellScript (spell_script_names): unverifiable
        self.go_names = {}                        # gameobject entry -> name: a titled edge's object must match its title
        self.npc_names = {}                       # creature entry -> name (gossip / spellclick creatures)
        self.counts = {}


# --- sources ----------------------------------------------------------------------------------------

def _num(v):
    if v == "NULL" or v == "\\N":
        return None
    try:
        return int(v)
    except ValueError:
        try:
            return float(v)
        except ValueError:
            return v


def _rows(db, sql):
    return [tuple(_num(c) for c in row) for row in db.query(sql)]


def _by_ids(db, sql, ids):
    """`sql` (ending in `IN`) over `ids` in chunks of 2000."""
    ids = sorted(set(int(i) for i in ids))
    out = []
    for i in range(0, len(ids), 2000):
        out += _rows(db, f"{sql} ({','.join(str(x) for x in ids[i:i + 2000])})")
    return out


def load_tables(db, taxi_ids=()):
    """The matcher's world tables (SELECT-only through tc-probe's `Db`) -> {name: row tuples}."""
    t = {}
    t["creature_template"] = _rows(
        db, f"SELECT entry, npcflag FROM creature_template WHERE npcflag & {NPCFLAG_GOSSIP | NPCFLAG_SPELLCLICK}")
    t["npc_spellclick_spells"] = _rows(db, "SELECT npc_entry, spell_id FROM npc_spellclick_spells")
    # item 748: the gossip option a kind-4 edge selects
    t["creature_template_gossip"] = _rows(db, "SELECT CreatureID, MenuID FROM creature_template_gossip")
    t["gossip_menu_option"] = _rows(
        db, "SELECT MenuID, OptionID, REPLACE(REPLACE(REPLACE(OptionText, CHAR(9), ' '), CHAR(10), ' '), CHAR(13), ' '), "
        "ActionMenuID FROM gossip_menu_option")
    t["smart_gossip_select"] = _rows(
        db, "SELECT entryorguid, event_param1, event_param2, action_type FROM smart_scripts "
        "WHERE source_type = 0 AND event_type = 62 AND entryorguid > 0")
    t["creature_script"] = _rows(
        db, f"SELECT entry, ScriptName FROM creature_template WHERE ScriptName <> '' AND npcflag & {NPCFLAG_GOSSIP}")
    t["creature_name"] = _rows(
        db, f"SELECT entry, name FROM creature_template WHERE npcflag & {NPCFLAG_GOSSIP | NPCFLAG_SPELLCLICK} "
        "OR entry IN (SELECT npc_entry FROM npc_spellclick_spells)")
    t["gameobject_template"] = [r for r in _rows(
        db, "SELECT entry, type, IF(type = 10, Data10, Data0), name FROM gameobject_template "    # goober spell: Data10
        f"WHERE type IN {PORTAL_GO_TYPES + PORTAL_NAME_TYPES}") if is_portal_template(r[1], r[3])]
    t["areatrigger_teleport"] = _rows(db, "SELECT ID, PortLocID FROM areatrigger_teleport")
    t["world_safe_locs"] = _rows(db, "SELECT ID, MapID, LocX, LocY FROM world_safe_locs")
    t["spell_script_names"] = _rows(db, "SELECT spell_id FROM spell_script_names WHERE spell_id > 0")
    t["spell_target_position"] = _rows(db, "SELECT ID, MapID, PositionX, PositionY FROM spell_target_position")
    t["game_event"] = _rows(db, "SELECT eventEntry, description FROM game_event")
    t["transports"] = _rows(db, "SELECT entry, name FROM transports")
    spawn_sql = "SELECT id, map, position_x, position_y FROM {} WHERE id IN"
    t["creature"] = _by_ids(db, spawn_sql.format("creature"), {r[0] for r in t["creature_template"]}
                            | {r[0] for r in t["npc_spellclick_spells"]})
    t["gameobject"] = _by_ids(db, spawn_sql.format("gameobject"), {r[0] for r in t["gameobject_template"]})
    t["taxi_creature"] = _by_ids(db, spawn_sql.format("creature"), taxi_ids)
    # item 699: a LibTaxi npc with no spawn - another flight master at the node, its template's flag, the map's spawns
    t["flightmaster_creature"] = _rows(
        db, "SELECT c.id, c.map, c.position_x, c.position_y FROM creature c JOIN creature_template t "
        f"ON t.entry = c.id WHERE t.npcflag & {NPCFLAG_FLIGHTMASTER}")
    t["taxi_template"] = _by_ids(db, "SELECT entry, npcflag FROM creature_template WHERE entry IN", taxi_ids)
    t["map_creatures"] = _rows(db, "SELECT map, COUNT(*) FROM creature GROUP BY map")
    return t


def load_diag(db):
    """--diagnose: every gameobject/creature spawn with its name, for 'nearest fact of any kind'."""
    grid = Grid()
    for i, m, x, y, typ, name in _rows(db, "SELECT g.id, g.map, g.position_x, g.position_y, t.type, t.name "
                                           "FROM gameobject g JOIN gameobject_template t ON t.entry = g.id"):
        grid.add(int(m), float(x), float(y), ("go", i, name, f"type {typ}"))
    for i, m, x, y, name, flag in _rows(db, "SELECT c.id, c.map, c.position_x, c.position_y, t.name, t.npcflag "
                                            "FROM creature c JOIN creature_template t ON t.entry = c.id"):
        grid.add(int(m), float(x), float(y), ("cr", i, name, f"npcflag {flag}"))
    return grid


# --- DB2 ---------------------------------------------------------------------------------------------

class Db2:
    def __init__(self, dbc_dir, repo_dev_tools):
        import sys
        if repo_dev_tools not in sys.path:
            sys.path.insert(0, repo_dev_tools)
        import wowdb2
        self.wowdb2 = wowdb2
        self.dir = dbc_dir
        self._cache = {}

    def table(self, name):
        if name not in self._cache:
            self._cache[name] = self.wowdb2.open_table(name, self.dir)
        return self._cache[name]

    def area_triggers(self):
        for r in self.table("AreaTrigger").records:
            extent = max(float(r.get("Radius") or 0), 0.5 * math.hypot(float(r.get("BoxLength") or 0),
                                                                        float(r.get("BoxWidth") or 0)))
            yield (r.id, int(r["ContinentID"]), float(r["PosX"]), float(r["PosY"]), extent)

    def spell_triggers(self):
        """Item 748: spell -> [spell it casts] by TRIGGER_SPELL (64) / FORCE_CAST (140): a portal's click spell is often
        a force-cast of the teleport that carries the spell_target_position row."""
        out = defaultdict(list)
        for r in self.table("SpellEffect").records:
            if int(r["Effect"]) in (64, 140) and int(r["EffectTriggerSpell"] or 0):
                out[int(r["SpellID"])].append(int(r["EffectTriggerSpell"]))
        return out

    def crossable_maps(self):
        return {int(r.id) for r in self.table("Map").records if int(r["MapType"]) != 1}

    def item_spells(self):
        eff = {r.id: (int(r["SpellID"]), int(r["TriggerType"])) for r in self.table("ItemEffect").records}
        out = defaultdict(list)
        for r in self.table("ItemXItemEffect").records:
            e = eff.get(int(r["ItemEffectID"]))
            item = r.parent_id if hasattr(r, "parent_id") else None
            if e and e[0] and e[1] == 0 and item:
                out[int(item)].append(e[0])
        return out

    def all_triggers(self):
        g = Grid()
        for tid, mp, x, y, extent in self.area_triggers():
            g.add(mp, x, y, ("at", tid, "", f"extent {extent:.0f}"))
        return g

    def taxi_nodes(self):
        """TaxiNodes DB2 -> {id: (ContinentID, PosX, PosY, PosZ, Name)}."""
        return {int(r.id): (int(r["ContinentID"]), float(r["PosX"]), float(r["PosY"]), float(r["PosZ"]),
                            str(r["Name"])) for r in self.table("TaxiNodes").records}

    def mapart(self, uimap):
        return [(int(r["PhaseID"]), int(r["UiMapArtID"]))
                for r in self.table("UiMapXMapArt").records if int(r.parent_id) == uimap]


def build_facts(tables, db2):
    """world tables (dict of row lists) + DB2 -> Facts."""
    f = Facts()
    flags = defaultdict(set)
    for entry, npcflag in tables["creature_template"]:
        if int(npcflag) & NPCFLAG_SPELLCLICK:
            flags[entry].add("spellclick")
        if int(npcflag) & NPCFLAG_GOSSIP:
            flags[entry].add("gossip")
    click = defaultdict(list)
    for npc, spell in tables["npc_spellclick_spells"]:
        flags[npc].add("spellclick")
        click[npc].append(int(spell))
    for guid, mp, x, y in tables["creature"]:
        if guid in flags:
            f.creatures.add(int(mp), float(x), float(y),
                            (int(guid), frozenset(flags[guid]), tuple(click.get(guid, ()))))
    gospell = {}
    for entry, typ, d0, name in tables["gameobject_template"]:
        gospell[entry] = int(d0) if typ in PORTAL_GO_TYPES and d0 else None   # spellcaster Data0, goober Data10
        f.go_names[int(entry)] = "" if name is None else str(name)
    f.npc_names = {int(e): "" if n is None else str(n) for e, n in tables.get("creature_name", ())}
    for entry, mp, x, y in tables["gameobject"]:
        f.gameobjects.add(int(mp), float(x), float(y), (int(entry), gospell.get(entry)))
    locs = {int(i): (int(m), float(x), float(y)) for i, m, x, y in tables["world_safe_locs"]}
    tele = {int(i): locs.get(int(p)) for i, p in tables["areatrigger_teleport"]}
    for tid, mp, x, y, extent in db2.area_triggers():
        tgt = tele.get(tid)
        if tgt:
            f.triggers.add(mp, x, y, (tid, extent, tgt[0], tgt[1], tgt[2]))
            f.trigger_exits[mp].append((tid, x, y, tgt[0], tgt[1], tgt[2]))
    f.crossable_maps = db2.crossable_maps()
    for sid, mp, x, y in tables["spell_target_position"]:
        f.spell_targets[int(sid)].append((int(mp), float(x), float(y)))
    f.spell_scripts = {int(r[0]) for r in tables.get("spell_script_names", ()) if r[0] and int(r[0]) > 0}
    triggers = db2.spell_triggers() if hasattr(db2, "spell_triggers") else {}
    for sid in list(triggers):
        seen, todo = {sid}, list(triggers[sid])
        while todo and not f.spell_targets.get(sid) and len(seen) < 8:   # the first triggered spell with a target
            t = todo.pop(0)
            if t not in seen:
                seen.add(t)
                f.spell_targets[sid] = list(f.spell_targets.get(t, ()))
                todo += triggers.get(t, [])
        if not f.spell_targets.get(sid):
            f.spell_targets.pop(sid, None)
    for entry, mp, x, y in tables.get("taxi_creature", ()):
        f.taxi_spawns[int(entry)].append((int(mp), float(x), float(y)))
    for entry, mp, x, y in tables.get("flightmaster_creature", ()):
        f.flightmasters.add(int(mp), float(x), float(y), int(entry))
    f.taxi_npcflag = {int(e): int(fl or 0) for e, fl in tables.get("taxi_template", ())}
    f.map_creatures = {int(m): int(n) for m, n in tables.get("map_creatures", ())}
    for cid, menu in tables.get("creature_template_gossip", ()):
        f.gossip_menus[int(cid)].append(int(menu))
    for menu, opt, text, action in tables.get("gossip_menu_option", ()):
        f.gossip_options[int(menu)].append((int(opt), "" if text is None else str(text), int(action or 0)))
    for ent, menu, opt, action in tables.get("smart_gossip_select", ()):
        f.gossip_actions[(int(ent), int(menu), int(opt))].add(int(action))
    f.script_names = {int(e): str(n) for e, n in tables.get("creature_script", ()) if n}
    f.events = {str(d).lower(): int(e) for e, d in tables["game_event"]}
    f.transports = [(int(e), str(n)) for e, n in tables["transports"]]
    f.item_spells = dict(db2.item_spells())
    f.counts = {k: len(v) for k, v in tables.items()}
    return f
