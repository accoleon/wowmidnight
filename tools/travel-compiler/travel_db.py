"""World-DB / DB2 facts for the compile-time cross-check (item 521).

Two interchangeable sources of the same few world tables:

* `MysqlSource`  SELECT-only through a mysql command prefix (the guide compiler's `--db` form);
* `DumpSource`   a streaming read of a TDB `*_world_*.sql` dump (offline; no stack needed).

and the DB2 side (`wowdb2`): AreaTrigger positions, item -> use-spell, UiMapXMapArt phases.
`Facts` is the in-memory result the matcher queries.
"""

from __future__ import annotations

import math
import re
import shlex
import subprocess
from collections import defaultdict

CELL = 100.0
NPCFLAG_GOSSIP = 0x1
NPCFLAG_SPELLCLICK = 0x1000000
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


class MysqlSource:
    def __init__(self, cmd):
        self.cmd = shlex.split(cmd)

    def query(self, sql):
        proc = subprocess.run(self.cmd + [sql], capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"world DB query failed: {proc.stderr.strip()[:300]}")
        return [tuple(_num(c) for c in line.split("\t")) for line in proc.stdout.splitlines() if line]

    def tables(self):
        return self

    def load(self, taxi_ids=()):
        t = {}
        t["creature_template"] = self.query(
            f"SELECT entry, npcflag FROM creature_template WHERE npcflag & {NPCFLAG_GOSSIP | NPCFLAG_SPELLCLICK}")
        t["npc_spellclick_spells"] = self.query("SELECT npc_entry, spell_id FROM npc_spellclick_spells")
        # item 748: the gossip option a kind-4 edge selects (read-only SELECTs)
        t["creature_template_gossip"] = self.query("SELECT CreatureID, MenuID FROM creature_template_gossip")
        t["gossip_menu_option"] = self.query(
            "SELECT MenuID, OptionID, REPLACE(REPLACE(REPLACE(OptionText, CHAR(9), ' '), CHAR(10), ' '), CHAR(13), ' '), "
            "ActionMenuID FROM gossip_menu_option")
        t["smart_gossip_select"] = self.query(
            "SELECT entryorguid, event_param1, event_param2, action_type FROM smart_scripts "
            "WHERE source_type = 0 AND event_type = 62 AND entryorguid > 0")
        t["creature_script"] = self.query(
            f"SELECT entry, ScriptName FROM creature_template WHERE ScriptName <> '' AND npcflag & {NPCFLAG_GOSSIP}")
        t["creature_name"] = self.query(
            f"SELECT entry, name FROM creature_template WHERE npcflag & {NPCFLAG_GOSSIP | NPCFLAG_SPELLCLICK} "
            "OR entry IN (SELECT npc_entry FROM npc_spellclick_spells)")
        t["gameobject_template"] = self.query(
            "SELECT entry, type, IF(type = 10, Data10, Data0), name FROM gameobject_template "    # goober spell: Data10
            f"WHERE type IN {PORTAL_GO_TYPES + PORTAL_NAME_TYPES}")
        t["gameobject_template"] = [r for r in t["gameobject_template"] if is_portal_template(r[1], r[3])]
        t["areatrigger_teleport"] = self.query("SELECT ID, PortLocID FROM areatrigger_teleport")
        t["world_safe_locs"] = self.query("SELECT ID, MapID, LocX, LocY FROM world_safe_locs")
        t["spell_script_names"] = self.query("SELECT spell_id FROM spell_script_names WHERE spell_id > 0")
        t["spell_target_position"] = self.query(
            "SELECT ID, MapID, PositionX, PositionY FROM spell_target_position")
        t["game_event"] = self.query("SELECT eventEntry, description FROM game_event")
        t["transports"] = self.query("SELECT entry, name FROM transports")
        ids = sorted({r[0] for r in t["creature_template"]} | {r[0] for r in t["npc_spellclick_spells"]})
        t["creature"] = []
        for i in range(0, len(ids), 2000):
            chunk = ",".join(str(x) for x in ids[i:i + 2000])
            t["creature"] += self.query(
                f"SELECT id, map, position_x, position_y FROM creature WHERE id IN ({chunk})")
        gids = sorted(r[0] for r in t["gameobject_template"])
        t["gameobject"] = []
        for i in range(0, len(gids), 2000):
            chunk = ",".join(str(x) for x in gids[i:i + 2000])
            t["gameobject"] += self.query(
                f"SELECT id, map, position_x, position_y FROM gameobject WHERE id IN ({chunk})")
        t["taxi_creature"] = []
        tids = sorted(set(int(i) for i in taxi_ids))
        for i in range(0, len(tids), 2000):
            chunk = ",".join(str(x) for x in tids[i:i + 2000])
            t["taxi_creature"] += self.query(
                f"SELECT id, map, position_x, position_y FROM creature WHERE id IN ({chunk})")
        return t


VALUE_RE = re.compile(
    r"\s*(?:'((?:[^'\\]|\\.|'')*)'|(NULL)|(-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)|(0x[0-9A-Fa-f]+))\s*([,)])")
ROWSTART_RE = re.compile(r"\((\d+),(\d+),")


def parse_tuple(line, pos):
    """Parse one `(v,v,...)` starting at line[pos]=='(' -> (values, end_pos)."""
    pos += 1
    vals = []
    while True:
        m = VALUE_RE.match(line, pos)
        if not m:
            raise ValueError(f"cannot parse row near {line[pos:pos + 40]!r}")
        s, null, num, hexv, sep = m.groups()
        if s is not None:
            vals.append(re.sub(r"\\(.)|''", lambda g: g.group(1) or "'", s))
        elif null:
            vals.append(None)
        elif num is not None:
            vals.append(float(num) if ("." in num or "e" in num.lower()) else int(num))
        else:
            vals.append(int(hexv, 16))
        pos = m.end()
        if sep == ")":
            return vals, pos


def iter_rows(line):
    pos = line.index("(")
    n = len(line)
    while pos < n and line[pos] == "(":
        vals, pos = parse_tuple(line, pos)
        yield vals
        if pos < n and line[pos] == ",":
            pos += 1


class DumpSource:
    """Stream a TDB world dump once; keep only the columns the cross-check needs."""

    SMALL = {
        "creature_template": ["entry", "npcflag", "ScriptName", "name"],
        "npc_spellclick_spells": ["npc_entry", "spell_id"],
        "creature_template_gossip": ["CreatureID", "MenuID"],
        "gossip_menu_option": ["MenuID", "OptionID", "OptionText", "ActionMenuID"],
        "smart_scripts": ["entryorguid", "source_type", "event_type", "event_param1", "event_param2", "action_type"],
        "gameobject_template": ["entry", "type", "Data0", "name", "Data10"],
        "areatrigger_teleport": ["ID", "PortLocID"],
        "world_safe_locs": ["ID", "MapID", "LocX", "LocY"],
        "spell_target_position": ["ID", "MapID", "PositionX", "PositionY"],
        "spell_script_names": ["spell_id"],
        "game_event": ["eventEntry", "description"],
        "transports": ["entry", "name"],
    }
    BIG = {"creature": ["id", "map", "position_x", "position_y"],
           "gameobject": ["id", "map", "position_x", "position_y"]}

    def __init__(self, path):
        self.path = path

    def _scan(self, want, ids=None):
        """One pass over the dump: `want` is {table: columns}; `ids` {table: id set} turns on the keyed fast path
        (the row's 2nd value is the id, as in `creature`/`gameobject`)."""
        schema, tables = {}, {k: [] for k in want}
        cur_create = None
        with open(self.path, encoding="utf-8", errors="replace", buffering=1 << 22) as fh:
            for line in fh:
                if line.startswith("CREATE TABLE `"):
                    name = line[14:line.index("`", 14)]
                    cur_create = name if name in want else None
                    if cur_create:
                        schema[cur_create] = []
                    continue
                if cur_create:
                    if line.startswith("  `"):
                        schema[cur_create].append(line[3:line.index("`", 3)])
                    elif line.startswith(")"):
                        cur_create = None
                    continue
                if not line.startswith("INSERT INTO `"):
                    continue
                name = line[13:line.index("`", 13)]
                if name not in want:
                    continue
                idx = [schema[name].index(c) for c in want[name]]
                if ids and name in ids:
                    keep = ids[name]
                    for m in ROWSTART_RE.finditer(line):
                        if int(m.group(2)) in keep:
                            try:
                                vals, _ = parse_tuple(line, m.start())
                            except ValueError:
                                continue
                            tables[name].append(tuple(vals[i] for i in idx))
                else:
                    for vals in iter_rows(line):
                        tables[name].append(tuple(vals[i] for i in idx))
        return tables

    def load(self, taxi_ids=()):
        tables = self._scan(self.SMALL)
        ct = tables["creature_template"]
        tables["creature_script"] = [(r[0], r[2]) for r in ct if len(r) > 2 and r[2] and r[1] and int(r[1]) & NPCFLAG_GOSSIP]
        click_ids = {r[0] for r in tables["npc_spellclick_spells"]}
        tables["creature_name"] = [(r[0], r[3]) for r in ct if len(r) > 3 and (
            r[0] in click_ids or (r[1] and int(r[1]) & (NPCFLAG_GOSSIP | NPCFLAG_SPELLCLICK)))]
        tables["creature_template"] = [tuple(r[:2]) for r in ct
                                       if r[1] and int(r[1]) & (NPCFLAG_GOSSIP | NPCFLAG_SPELLCLICK)]
        tables["smart_gossip_select"] = [(r[0], r[3], r[4], r[5]) for r in tables.pop("smart_scripts", ())
                                         if r[1] == 0 and r[2] == 62 and r[0] and int(r[0]) > 0]
        tables["gameobject_template"] = [(r[0], r[1], r[4] if len(r) > 4 and r[1] == 10 else r[2], r[3])   # goober: Data10
                                         for r in tables.get("gameobject_template", ()) if is_portal_template(r[1], r[3])]
        ids = {"creature": {r[0] for r in tables["creature_template"]} | {r[0] for r in tables["npc_spellclick_spells"]},
               "gameobject": {r[0] for r in tables["gameobject_template"]}}
        tables.update(self._scan(self.BIG, ids))
        tables["taxi_creature"] = []
        if taxi_ids:
            tables["taxi_creature"] = self._scan({"creature": self.BIG["creature"]},
                                                 {"creature": set(int(i) for i in taxi_ids)})["creature"]
        return tables


def load_diag(path):
    """--diagnose (TDB dump only): every gameobject/creature spawn with its name, for 'nearest fact of any kind'."""
    src = DumpSource(path)
    gt = {r[0]: (r[1], r[2]) for r in src._scan({"gameobject_template": ["entry", "type", "name"]})["gameobject_template"]}
    ct = {r[0]: (r[1], r[2]) for r in src._scan({"creature_template": ["entry", "name", "npcflag"]})["creature_template"]}
    got = src._scan({"gameobject": ["id", "map", "position_x", "position_y"],
                     "creature": ["id", "map", "position_x", "position_y"]}, {"gameobject": set(gt), "creature": set(ct)})
    grid = Grid()
    for i, m, x, y in got["gameobject"]:
        grid.add(int(m), float(x), float(y), ("go", i, gt[i][1], f"type {gt[i][0]}"))
    for i, m, x, y in got["creature"]:
        grid.add(int(m), float(x), float(y), ("cr", i, ct[i][0], f"npcflag {ct[i][1]}"))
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
