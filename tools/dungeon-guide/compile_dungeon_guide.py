#!/usr/bin/env python3
"""Compile `dungeon_guides/*.guide` into one characters-DB migration (SQL): the native dungeon guides.

A native guide (roadmap item 1231) is one committed, line-based source file per dungeon. It replaces the Zygor
dungeon guide for its instance map: `tools/guide-compiler/compile_guides.py` skips a Zygor dungeon whose map
has a file here. The grammar is `tools/dungeon-guide/README.md`. This tool is the build step, the way
`tools/rotation-dsl/compile_dsl.py` is for `bot_rotations_dsl/`:

    compile_dungeon_guide.py [--dir dungeon_guides] [--out build/dungeon-guides/bot_dungeon_guides.sql]
                             [--write] [--check] [--offline] [--quiet]
                             [--db "mysql command prefix"] [--dbc DIR] [--mmaps DIR]

It **reports by default and writes nothing**; `--write` writes `--out` (a slice later passes
`--out <slice tree>/sql/updates/characters/master/<allocated name>.sql`); `--check` compiles to a temporary file
and diffs it against `--out`. It **refuses loudly**: a file that does not parse, or fails a compile check below,
refuses the whole run (exit 1, nothing written, every problem printed as `file:line: what`).

The compile checks (skipped by `--offline`, which exists for tests and never writes):

  * every consecutive walk leg and the leg from the last walk point to the kill point is FOLLOWABLE under
    `dev-tools/nav-links` (the polygon cap 74 and the `--mmaps` navmesh);
  * a kill entry is in `world.creature_template` and has a spawn on the instance map;
  * a floor's UiMap is one of the instance map's UiMaps (client DB2 `UiMapAssignment`, read through wowdb2);
  * a use's / gate use's gameobject or creature entry is in the world DB, and a gossip menu + option is in
    `gossip_menu_option`.

The output is one idempotent migration: per file, DELETE the map's native rows, then INSERT them (a re-run
changes nothing). `bot_guide_step` rows of source `native` and ids `1000000000 + map * 1000 + n`;
the Zygor rows of the map stay in the table. `bot_dungeon_guide` of the map (any source: the native key replaces
Zygor's), `bot_guide_step_path` of the native ids, `bot_instance_route` of the map, `bot_nav_link` kind `use`
of the map and `bot_dungeon_gate` of the map are replaced.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "guide-compiler"))
from pycommon import atomic_write, parser, repo_root  # noqa: E402

import compile_guides as cg  # noqa: E402  (step_insert_sql, sqlq, the entrance / UiMap readers)

_REPO = str(repo_root())

SOURCE = "native"
# The reserved bot_guide_step id range: BASE + map * 1000 + n (Zygor's ids are the row index, 0..~216628).
STEP_ID_BASE = cg.NATIVE_STEP_ID_BASE
STEPS_PER_MAP = 1000
ROLES = ("EVERYONE", "TANK", "HEALER", "DAMAGE")
FACTIONS = ("Both", "Alliance", "Horde")
USE_TYPES = ("gameobject", "creature")
BOSS_RADIUS = cg.INSTANCE_ROUTE_DEFAULT_RADIUS
GUIDE_SUFFIX = ".guide"


# ---------------------------------------------------------------------------
# The model
# ---------------------------------------------------------------------------

@dataclass
class Walk:
    line: int
    x: float
    y: float
    z: float
    uimap: int
    label: str


@dataclass
class Use:
    line: int
    type: str
    entry: int
    menu: int | None
    option: int | None
    frm: tuple
    to: tuple
    radius: float
    comment: str


@dataclass
class GateUse:
    line: int
    type: str
    entry: int
    menu: int | None
    option: int | None
    comment: str


@dataclass
class Gate:
    line: int
    boss: int
    ws_id: int
    ws_value: int
    uses: list = field(default_factory=list)


@dataclass
class Kill:
    line: int
    entry: int
    x: float
    y: float
    uimap: int
    radius: float | None
    label: str
    walks: list = field(default_factory=list)
    tips: list = field(default_factory=list)       # (line, role or None, text)


@dataclass
class Guide:
    path: str
    slug: str
    sha: str
    name: str = ""
    map_id: int = 0
    floors: dict = field(default_factory=dict)      # floor number -> UiMap id
    floor_lines: dict = field(default_factory=dict)
    faction: str = "Both"
    level_min: int | None = None
    level_max: int | None = None
    intro: list = field(default_factory=list)       # (line, role or None, text)
    uses: list = field(default_factory=list)
    gates: list = field(default_factory=list)
    kills: list = field(default_factory=list)


class Problems:
    def __init__(self):
        self.items = []

    def add(self, path, line, message):
        self.items.append((path, line, message))

    def __len__(self):
        return len(self.items)

    def print(self):
        for path, line, message in self.items:
            print(f"{_rel(path)}:{line}: {message}")


def _rel(path):
    rel = os.path.relpath(path)
    return path if rel.startswith(os.pardir) else rel


def _repo_rel(path):
    rel = os.path.relpath(path, _REPO)
    return path if rel.startswith(os.pardir) else rel


# ---------------------------------------------------------------------------
# Parse
# ---------------------------------------------------------------------------

class _Bad(Exception):
    pass


def _num(token, what):
    try:
        return float(token)
    except ValueError:
        raise _Bad(f"{what} must be a number, got {token!r}") from None


def _int(token, what):
    try:
        return int(token)
    except ValueError:
        raise _Bad(f"{what} must be a whole number, got {token!r}") from None


def _want(tokens, n, usage):
    if len(tokens) != n:
        raise _Bad(f"expected `{usage}`")


def _split_label(rest):
    """`words | label` -> (words, label)."""
    head, sep, label = rest.partition("|")
    return head.strip(), label.strip()


def parse_text(text, path, problems):
    """The Guide of a source text, or None after adding every problem found (line by line)."""
    guide = Guide(path=path, slug=os.path.basename(path)[: -len(GUIDE_SUFFIX)] if path.endswith(GUIDE_SUFFIX)
                  else os.path.basename(path), sha=hashlib.sha256(text.encode("utf-8")).hexdigest())
    start = len(problems)
    pending = []            # walks waiting for their kill
    prev = "header"         # header | tip | use | gate | with | walk | kill
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        word, _, rest = line.partition(" ")
        rest = rest.strip()
        try:
            prev = _parse_line(guide, word, rest, lineno, pending, prev)
        except _Bad as exc:
            problems.add(path, lineno, str(exc))
    for walk in pending:
        problems.add(path, walk.line, "walk has no kill after it (a walk compiles to the path of the next kill)")
        break
    if not guide.name:
        problems.add(path, 1, "no `dungeon NAME` line")
    if not guide.map_id:
        problems.add(path, 1, "no `map ID` line")
    if not guide.floors:
        problems.add(path, 1, "no `floor N UIMAP` line")
    if not guide.kills:
        problems.add(path, 1, "no `kill` line")
    kill_entries = {k.entry for k in guide.kills}
    for gate in guide.gates:
        if gate.boss not in kill_entries:
            problems.add(path, gate.line, f"gate boss {gate.boss} is not the entry of a `kill` line")
        if not gate.uses:
            problems.add(path, gate.line, "gate has no `with` line")
    ids = 0
    for k in guide.kills:
        ids += 1 + len(k.tips)
        if k.uimap not in guide.floors.values():
            problems.add(path, k.line, f"UiMap {k.uimap} is not one of the declared floors "
                                       f"({sorted(guide.floors.values())})")
        for w in k.walks:
            if w.uimap not in guide.floors.values():
                problems.add(path, w.line, f"UiMap {w.uimap} is not one of the declared floors "
                                           f"({sorted(guide.floors.values())})")
    ids += len(guide.intro)
    if ids > STEPS_PER_MAP:
        problems.add(path, 1, f"{ids} step rows exceed the {STEPS_PER_MAP} ids reserved per map")
    return guide if len(problems) == start else None


def _parse_line(g, word, rest, lineno, pending, prev):
    if word == "dungeon":
        if not rest:
            raise _Bad("expected `dungeon NAME`")
        g.name = rest
        return "header"
    if word == "map":
        g.map_id = _int(rest, "map")
        if g.map_id <= 0 or g.map_id > 4_000:
            raise _Bad(f"map {g.map_id}: the reserved step ids hold maps 1..4000")
        return "header"
    if word == "floor":
        t = rest.split()
        _want(t, 2, "floor N UIMAP")
        n, ui = _int(t[0], "floor number"), _int(t[1], "UiMap id")
        if n in g.floors:
            raise _Bad(f"floor {n} is already declared on line {g.floor_lines[n]}")
        g.floors[n], g.floor_lines[n] = ui, lineno
        return "header"
    if word == "faction":
        if rest not in FACTIONS:
            raise _Bad(f"faction must be one of {', '.join(FACTIONS)}")
        g.faction = rest
        return "header"
    if word == "levels":
        t = rest.split()
        _want(t, 2, "levels MIN MAX")
        g.level_min, g.level_max = _int(t[0], "level"), _int(t[1], "level")
        return "header"
    if word == "tip":
        role, _, text = rest.partition(" ")
        text = text.strip()
        if role != "-" and role not in ROLES:
            raise _Bad(f"tip role must be one of {', '.join(ROLES)} or `-` (no role), got {role!r}")
        if not text:
            raise _Bad("expected `tip ROLE text`")
        entry = (lineno, None if role == "-" else role, text)
        if prev in ("kill", "tip") and g.kills:
            g.kills[-1].tips.append(entry)
        elif not g.kills and prev in ("header", "tip"):
            g.intro.append(entry)
        else:
            raise _Bad("a tip follows its kill line directly (or opens the guide before the first step); "
                       f"it comes after a {prev} line here")
        return "tip"
    if word == "use":
        head, comment = _split_label(rest)
        m = re.fullmatch(r"(\S+)\s+(\d+)(?:\s+gossip\s+(\d+)\s+(\d+))?\s+from\s+(\S+)\s+(\S+)\s+(\S+)\s+to\s+"
                         r"(\S+)\s+(\S+)\s+(\S+)\s+radius\s+(\S+)", head)
        if not m:
            raise _Bad("expected `use gameobject|creature ENTRY [gossip MENU OPTION] from X Y Z to X Y Z radius R "
                       "| comment`")
        if m.group(1) not in USE_TYPES:
            raise _Bad(f"use type must be gameobject or creature, got {m.group(1)!r}")
        nums = [_num(m.group(i), n) for i, n in zip(range(5, 12), ("from x", "from y", "from z", "to x", "to y",
                                                                   "to z", "radius"))]
        if pending:
            raise _Bad(f"the walk on line {pending[0].line} comes before this use; a use ends the walk "
                       "chain, put the walks after it")
        g.uses.append(Use(lineno, m.group(1), int(m.group(2)),
                          int(m.group(3)) if m.group(3) is not None else None,
                          int(m.group(4)) if m.group(4) is not None else None,
                          tuple(nums[0:3]), tuple(nums[3:6]), nums[6], comment))
        return "use"
    if word == "gate":
        t = rest.split()
        _want(t, 3, "gate BOSS_ENTRY WORLD_STATE_ID VALUE")
        g.gates.append(Gate(lineno, _int(t[0], "boss entry"), _int(t[1], "world state id"), _int(t[2], "value")))
        return "gate"
    if word == "with":
        if prev not in ("gate", "with"):
            raise _Bad("`with` belongs to the `gate` line above it")
        head, comment = _split_label(rest)
        m = re.fullmatch(r"(\S+)\s+(\d+)(?:\s+gossip\s+(\d+)\s+(\d+))?", head)
        if not m or m.group(1) not in USE_TYPES:
            raise _Bad("expected `with gameobject|creature ENTRY [gossip MENU OPTION] | comment`")
        g.gates[-1].uses.append(GateUse(lineno, m.group(1), int(m.group(2)),
                                        int(m.group(3)) if m.group(3) is not None else None,
                                        int(m.group(4)) if m.group(4) is not None else None, comment))
        return "with"
    if word == "walk":
        head, label = _split_label(rest)
        t = head.split()
        _want(t, 4, "walk X Y Z UIMAP | label")
        pending.append(Walk(lineno, _num(t[0], "x"), _num(t[1], "y"), _num(t[2], "z"), _int(t[3], "UiMap id"),
                            label))
        return "walk"
    if word == "kill":
        head, label = _split_label(rest)
        t = head.split()
        radius = None
        if len(t) == 6 and t[4] == "radius":
            radius = _num(t[5], "radius")
            t = t[:4]
        _want(t, 4, "kill ENTRY X Y UIMAP [radius R] | name")
        g.kills.append(Kill(lineno, _int(t[0], "creature entry"), _num(t[1], "x"), _num(t[2], "y"),
                            _int(t[3], "UiMap id"), radius, label, list(pending)))
        pending.clear()
        return "kill"
    raise _Bad(f"unknown line {word!r} (dungeon, map, floor, faction, levels, tip, use, gate, with, walk, kill)")


def load_guides(srcdir, problems):
    """Every `*.guide` under `srcdir` (sorted), parsed; two files claiming one instance map refuse."""
    guides, by_map = [], {}
    for name in sorted(os.listdir(srcdir)):
        if not name.endswith(GUIDE_SUFFIX):
            continue
        path = os.path.join(srcdir, name)
        with open(path, encoding="utf-8") as fh:
            guide = parse_text(fh.read(), path, problems)
        if guide is None:
            continue
        if guide.map_id in by_map:
            problems.add(path, 1, f"instance map {guide.map_id} is already claimed by {_rel(by_map[guide.map_id])}")
            continue
        by_map[guide.map_id] = path
        guides.append(guide)
    return guides


# ---------------------------------------------------------------------------
# World checks
# ---------------------------------------------------------------------------

class World:
    """The few world facts a guide is checked against; `db_cmd` is a mysql command prefix taking the SQL last."""

    def __init__(self, db_cmd):
        self.db_cmd = db_cmd
        self.db = cg.tcworld.Db(db_cmd)

    def q(self, sql):
        return self.db.query(sql)

    def creature_names(self, entries):
        if not entries:
            return {}
        rows = self.q("SELECT entry, name FROM creature_template WHERE entry IN (%s)" % ",".join(map(str, sorted(entries))))
        return {int(r[0]): r[1] for r in rows}

    def creature_spawns(self, map_id, entries):
        """entry -> [(x, y, z)] of the spawns on the map."""
        if not entries:
            return {}
        rows = self.q("SELECT id, position_x, position_y, position_z FROM creature WHERE map = %d AND id IN (%s) "
                      "ORDER BY id, guid" % (map_id, ",".join(map(str, sorted(entries)))))
        out = {}
        for r in rows:
            out.setdefault(int(r[0]), []).append((float(r[1]), float(r[2]), float(r[3])))
        return out

    def gameobject_entries(self, entries):
        if not entries:
            return set()
        rows = self.q("SELECT entry FROM gameobject_template WHERE entry IN (%s)" % ",".join(map(str, sorted(entries))))
        return {int(r[0]) for r in rows}

    def gossip_options(self, menus):
        if not menus:
            return set()
        rows = self.q("SELECT MenuID, OptionID FROM gossip_menu_option WHERE MenuID IN (%s)"
                      % ",".join(map(str, sorted(menus))))
        return {(int(r[0]), int(r[1])) for r in rows}

    def entrance(self, map_id):
        anchors = cg.load_safe_locs(self.db_cmd, [map_id])
        if anchors is None:
            raise cg.tcworld.DbError("world_safe_locs unreadable through --db")
        return anchors.get(map_id)


def _uses_of(guide):
    """[(line, type, entry, menu, option)] of every use and gate use."""
    out = [(u.line, u.type, u.entry, u.menu, u.option) for u in guide.uses]
    for gate in guide.gates:
        out += [(u.line, u.type, u.entry, u.menu, u.option) for u in gate.uses]
    return out


def check_world(guide, world, uimap_index, problems):
    """Add the world-DB and DB2 problems of `guide`; -> {entry: name}, {entry: [(x, y, z)]} for the emitter."""
    path = guide.path
    entries = {k.entry for k in guide.kills}
    names = world.creature_names(entries)
    spawns = world.creature_spawns(guide.map_id, entries)
    for k in guide.kills:
        if k.entry not in names:
            problems.add(path, k.line, f"kill entry {k.entry} is not in world.creature_template")
        elif k.entry not in spawns:
            problems.add(path, k.line, f"kill entry {k.entry} ({names[k.entry]}) has no spawn on map {guide.map_id}")
    uses = _uses_of(guide)
    creature_ids = {e for _l, t, e, _m, _o in uses if t == "creature"}
    object_ids = {e for _l, t, e, _m, _o in uses if t == "gameobject"}
    have_creatures = set(world.creature_names(creature_ids))
    have_objects = world.gameobject_entries(object_ids)
    menus = world.gossip_options({m for _l, _t, _e, m, _o in uses if m is not None})
    for line, type_, entry, menu, option in uses:
        if (entry not in have_creatures) if type_ == "creature" else (entry not in have_objects):
            problems.add(path, line, f"{type_} entry {entry} is not in world.{type_}_template")
        if menu is not None and (menu, option) not in menus:
            problems.add(path, line, f"gossip menu {menu} option {option} is not in world.gossip_menu_option")
    floors = (uimap_index or {}).get("by_map", {}).get(guide.map_id) if uimap_index else None
    if floors is None:
        problems.add(path, 1, f"no UiMap floors known for map {guide.map_id} (client DB2 unreadable: --dbc)")
    else:
        for n, ui in sorted(guide.floors.items()):
            if ui not in floors:
                problems.add(path, guide.floor_lines[n],
                             f"UiMap {ui} is not a floor of map {guide.map_id} (its UiMaps: {floors})")
    return names, spawns


def kill_spawn(kill, spawns):
    """The spawn of the kill's entry nearest its point (2D), ties by x then y."""
    here = spawns.get(kill.entry) or []
    here = sorted(here, key=lambda s: (cg.route_dist2((s[0], s[1]), (kill.x, kill.y)), s[0], s[1]))
    return here[0] if here else None


def walk_legs(guide, spawns):
    """[(line_a, line_b, point_a, point_b)]: each consecutive walk pair and last walk -> kill point.

    A point is (x, y, z or None); the kill point takes its nearest spawn's z when the spawns are known."""
    legs = []
    for k in guide.kills:
        if not k.walks:
            continue
        pts = [(w.line, (w.x, w.y, w.z)) for w in k.walks]
        spawn = kill_spawn(k, spawns) if spawns else None
        pts.append((k.line, (k.x, k.y, spawn[2] if spawn else None)))
        legs += [(a[0], b[0], a[1], b[1]) for a, b in zip(pts, pts[1:])]
    return legs


NAV_LINKS = os.path.join(_REPO, "dev-tools", "nav-links", "bin", "nav-links")


def check_legs(guide, spawns, mmaps, problems, runner=subprocess.run):
    """Every leg FOLLOWABLE under nav-links --routes ... --json; -> the number of legs checked."""
    legs = walk_legs(guide, spawns)
    if not legs:
        return 0
    with tempfile.TemporaryDirectory(prefix="dungeon-guide-") as tmp:
        routes = os.path.join(tmp, "legs.jsonl")
        with open(routes, "w", encoding="utf-8") as fh:
            for a, b, p, q in legs:
                pts = [{"x": p[0], "y": p[1], "z": p[2]}, {"x": q[0], "y": q[1], "z": q[2]}]
                fh.write(json.dumps({"route": f"leg {a}-{b}", "map": guide.map_id, "points": pts}) + "\n")
        proc = runner([sys.executable, NAV_LINKS, "--routes", routes, "--json", "--mmaps", mmaps],
                      capture_output=True, text=True)
    try:
        report = json.loads(proc.stdout)
    except ValueError:
        problems.add(guide.path, legs[0][0], f"nav-links gave no report (exit {proc.returncode}): "
                                             f"{(proc.stderr or proc.stdout).strip()[:300]}")
        return 0
    verdicts = {row["label"]: row for row in report["pairs"]}
    for a, b, _p, _q in legs:
        row = verdicts.get(f"leg {a}-{b}")
        if row is None:
            problems.add(guide.path, b, f"nav-links reported nothing for the leg from line {a}")
        elif row["rollup"] != "FOLLOWABLE":
            problems.add(guide.path, b, f"leg from line {a} is {row['rollup']} ({row['verdict']}: {row['reason']})")
    return len(legs)


# ---------------------------------------------------------------------------
# Emit
# ---------------------------------------------------------------------------

def q(v):
    return cg.sqlq(v)


def fnum(v):
    """A coordinate as a short SQL number: 6.0 -> 6, 4480.7 stays."""
    v = round(float(v), 4)
    return str(int(v)) if v == int(v) else repr(v)


def step_records(guide, names):
    """The `bot_guide_step` records of the guide, in id order (the shape `compile_guides.step_insert_sql` takes)."""
    recs = []

    def base(order, kill=None):
        r = {"source": SOURCE, "guide": guide.name, "faction": guide.faction, "level_min": guide.level_min,
             "level_max": guide.level_max, "order": order, "instance_map": guide.map_id}
        if kill is not None:
            floor = next(n for n, ui in guide.floors.items() if ui == kill.uimap)
            r.update(floor=floor, world_x=round(kill.x, 4), world_y=round(kill.y, 4), map_id=guide.map_id,
                     loc_source="zone", loc_uimap=kill.uimap)
        return r

    for _line, role, text in guide.intro:
        r = base(0)
        r.update(action="tip", role=role, tip=text, guide_text=text)
        recs.append(r)
    for order, k in enumerate(guide.kills, 1):
        r = base(order, k)
        name = k.label or names.get(k.entry) or ""
        r.update(action="kill", npc_id=k.entry, npc_name=name, arrive_radius=k.radius,
                 guide_text=f"kill {name}".strip(),
                 path_points=[{"map_id": guide.map_id, "x": w.x, "y": w.y, "loc_uimap": w.uimap} for w in k.walks])
        recs.append(r)
        for _line, role, text in k.tips:
            t = base(order, k)
            t.update(action="tip", role=role, tip=text, guide_text=text)
            recs.append(t)
    return recs


def instance_route_rows(guide, names, spawns, entrance):
    """`(ordinal, x, y, z, radius, label, source)`: the entrance, then each kill's boss spawn (build_instance_routes'
    vocabulary and boss rule: the nearest spawn of the entry to the kill's point)."""
    rows = []
    if entrance:
        rows.append((entrance[0], entrance[1], entrance[2], BOSS_RADIUS, "", "entrance"))
    for k in guide.kills:
        s = kill_spawn(k, spawns)
        if s:
            rows.append((s[0], s[1], s[2], k.radius or BOSS_RADIUS, (k.label or names.get(k.entry) or "")[:96],
                         "boss"))
    return [(i, *row) for i, row in enumerate(rows)]


def guide_sql(guide, names, spawns, entrance, offline):
    base = STEP_ID_BASE + guide.map_id * STEPS_PER_MAP
    m = guide.map_id
    out = [f"-- {guide.name} (instance map {m}): {_repo_rel(guide.path)} sha256 {guide.sha}\n"]
    if offline:
        out.append("-- OFFLINE compile: bot_instance_route rows are not emitted (they come from world.creature);"
                   " this file is a test artifact, never a migration\n")
    out.append(f"DELETE FROM bot_guide_step_path WHERE step_id >= {base} AND step_id < {base + STEPS_PER_MAP};\n")
    out.append(f"DELETE FROM bot_guide_step WHERE source = {q(SOURCE)} AND instance_map = {m};\n")
    out.append(f"DELETE FROM bot_dungeon_guide WHERE instance_map = {m};\n")
    out.append(f"DELETE FROM bot_instance_route WHERE instance_map = {m};\n")
    out.append(f"DELETE FROM bot_nav_link WHERE map_id = {m} AND kind = 'use';\n")
    out.append(f"DELETE FROM bot_dungeon_gate WHERE map_id = {m};\n")
    for i, r in enumerate(step_records(guide, names)):
        out.append(cg.step_insert_sql(base + i, r))
        for idx, p in enumerate(r.get("path_points") or ()):
            out.append("INSERT INTO bot_guide_step_path (step_id,idx,map_id,x,y,loc_uimap) VALUES (%d,%d,%d,%s,%s,%s);\n"
                       % (base + i, idx, p["map_id"], q(round(p["x"], 4)), q(round(p["y"], 4)), q(p["loc_uimap"])))
    ui = sorted(guide.floors.values())
    out.append("INSERT INTO bot_dungeon_guide (instance_map,source,guide,map_name,ui_maps,floors,faction,level_min,"
               "level_max,boss_count) VALUES (%d,%s,%s,%s,%s,%d,%s,%s,%s,%d);\n"
               % (m, q(SOURCE), q(guide.name), q(guide.name), q(",".join(map(str, ui))), len(ui), q(guide.faction),
                  q(guide.level_min), q(guide.level_max), len(guide.kills)))
    if not offline:
        for ordinal, x, y, z, radius, label, source in instance_route_rows(guide, names, spawns, entrance):
            out.append("INSERT INTO bot_instance_route (instance_map,ordinal,world_x,world_y,world_z,arrive_radius,"
                       "label,source) VALUES (%d,%d,%s,%s,%s,%s,%s,%s);\n"
                       % (m, ordinal, fnum(x), fnum(y), "NULL" if z is None else fnum(z), fnum(radius), q(label),
                          q(source)))
    tag = f"{SOURCE}:{guide.slug}"
    for u in guide.uses:
        out.append("INSERT INTO bot_nav_link (map_id,from_x,from_y,from_z,to_x,to_y,to_z,radius,bidirectional,kind,"
                   "use_type,use_entry,gossip_menu_id,gossip_option_id,comment,verified,created_by) VALUES "
                   "(%d,%s,%s,%s,%s,%s,%s,%s,0,'use',%s,%d,%s,%s,%s,1,%s);\n"
                   % (m, *(fnum(v) for v in u.frm), *(fnum(v) for v in u.to), fnum(u.radius), q(u.type), u.entry,
                      q(u.menu), q(u.option), q(u.comment[:255]), q(tag)))
    for gate in guide.gates:
        for u in gate.uses:
            out.append("INSERT INTO bot_dungeon_gate (map_id,boss_entry,use_type,use_entry,gossip_menu_id,"
                       "gossip_option_id,ws_id,ws_value,comment) VALUES (%d,%d,%s,%d,%s,%s,%d,%d,%s);\n"
                       % (m, gate.boss, q(u.type), u.entry, q(u.menu), q(u.option), gate.ws_id, gate.ws_value,
                          q(u.comment[:255])))
    return "".join(out)


def render(compiled, offline):
    head = ("-- generated by tools/dungeon-guide/compile_dungeon_guide.py from dungeon_guides/ (item 1231); do not "
            "edit.\n-- Idempotent: each guide's rows of its map are deleted and inserted again.\n")
    return head + "".join(guide_sql(g, *rest, offline) for g, *rest in compiled)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def _shared(rel):
    """`<repo>/rel`, else the main checkout's (the data/ trees are git-ignored, so a worktree has none)."""
    here = os.path.join(_REPO, rel)
    if os.path.exists(here):
        return here
    try:
        out = subprocess.run(["git", "-C", _REPO, "rev-parse", "--git-common-dir"], capture_output=True, text=True,
                             timeout=30)
        if out.returncode == 0 and out.stdout.strip():
            main_root = os.path.dirname(os.path.realpath(os.path.join(_REPO, out.stdout.strip())))
            if os.path.exists(os.path.join(main_root, rel)):
                return os.path.join(main_root, rel)
    except (OSError, subprocess.SubprocessError):
        pass
    return here


def compile_guides_dir(srcdir, args, problems, uimap_loader=cg.load_uimap_index, runner=subprocess.run):
    """-> [(guide, names, spawns, entrance)] or None; problems collects every refusal."""
    guides = load_guides(srcdir, problems)
    compiled = []
    uimap_index = None
    world = None
    if not args.offline and guides:
        world = World(args.db)
        uimap_index = uimap_loader(args.dbc)
    for guide in guides:
        names, spawns, entrance = {}, {}, None
        if world:
            try:
                names, spawns = check_world(guide, world, uimap_index, problems)
                entrance = world.entrance(guide.map_id)
                check_legs(guide, spawns, args.mmaps, problems, runner)
            except cg.tcworld.DbError as exc:
                problems.add(guide.path, 1, str(exc))
        compiled.append((guide, names, spawns, entrance))
    return None if problems else compiled


def main(argv=None):
    ap = parser(prog="compile_dungeon_guide.py", description=__doc__)
    ap.add_argument("--dir", default=os.path.join(_REPO, "dungeon_guides"),
                    help="the guide files (default: <repo>/dungeon_guides)")
    ap.add_argument("--out", default=os.path.join(_REPO, "build", "dungeon-guides", "bot_dungeon_guides.sql"),
                    help="the SQL to write/diff (default: build/dungeon-guides/bot_dungeon_guides.sql)")
    ap.add_argument("--write", action="store_true", help="write --out (default: report only)")
    ap.add_argument("--check", action="store_true", help="compile to a temp file and diff it against --out; "
                                                          "non-zero on any difference")
    ap.add_argument("--offline", action="store_true",
                    help="skip the world DB, DB2 and mmap checks (tests); never combined with --write")
    ap.add_argument("--quiet", action="store_true", help="only refusals and the summary line")
    ap.add_argument("--db", default=cg.tcsnapshot.MYSQL_CMD, help="mysql command prefix of the world DB "
                    "(SELECT-only; the SQL is its last argument)")
    ap.add_argument("--dbc", default=_shared(os.path.join("data", "dbc", "enUS")), help="client DB2 directory")
    ap.add_argument("--mmaps", default=_shared(os.path.join("data", "mmaps")), help="mmap directory")
    args = ap.parse_args(argv)

    if args.check and args.write:
        sys.exit("--check never writes --out; drop --write (or run --write, then --check)")
    if args.offline and args.write:
        sys.exit("--offline compiles without the world DB: its SQL lacks bot_instance_route rows and is never "
                 "written; drop --offline")
    srcdir = os.path.abspath(args.dir)
    if not os.path.isdir(srcdir):
        sys.exit(f"no such directory: {_rel(srcdir)} (the guide files are dungeon_guides/*.guide)")
    if not any(n.endswith(GUIDE_SUFFIX) for n in os.listdir(srcdir)):
        sys.exit(f"no {GUIDE_SUFFIX} files under {_rel(srcdir)}/ - nothing to compile")

    problems = Problems()
    compiled = compile_guides_dir(srcdir, args, problems)
    if problems:
        problems.print()
        print(f"{len(problems)} refusal(s) - nothing written")
        return 1

    sql = render(compiled, args.offline)
    out = os.path.abspath(args.out)
    if not args.quiet:
        print(f"dir   : {_rel(srcdir)}/" + ("  (OFFLINE: no world DB, DB2 or mmap checks)" if args.offline else ""))
        for guide, names, spawns, entrance in compiled:
            legs = len(walk_legs(guide, spawns))
            walks = sum(len(k.walks) for k in guide.kills)
            tips = len(guide.intro) + sum(len(k.tips) for k in guide.kills)
            print(f"  {guide.name} (map {guide.map_id}): {len(guide.kills)} kill, {walks} walk, {legs} leg"
                  f"{'' if args.offline else ' FOLLOWABLE'}, {len(guide.uses)} use, "
                  f"{sum(len(g.uses) for g in guide.gates)} gate use, {tips} tip  {_rel(guide.path)} sha {guide.sha[:12]}")
            if not args.offline:
                route = instance_route_rows(guide, names, spawns, entrance)
                print(f"    bot_instance_route: {len(route)} row(s) "
                      f"({', '.join(f'{r[6]} {fnum(r[2])},{fnum(r[3])}' for r in route)})")

    if args.check:
        handle, tmp = tempfile.mkstemp(prefix="dungeon-guide-", suffix=".sql")
        try:
            with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(sql)
            with open(tmp, "rb") as fh:
                new = fh.read()
            if os.path.exists(out):
                with open(out, "rb") as fh:
                    current = fh.read()
                if current != new:
                    diff = list(difflib.unified_diff(current.decode("utf-8", "replace").splitlines(), sql.splitlines(),
                                                     fromfile=f"{_rel(out)} (on disk)", tofile="compiled now",
                                                     lineterm=""))
                    for line in diff[:30]:
                        print(line)
                    print(f"check: {_rel(out)} is STALE ({len(current)} bytes on disk, {len(new)} compiled) - "
                          "run with --write")
                    return 1
                print(f"check: {_rel(out)} is up to date ({len(compiled)} guide(s))")
            else:
                print(f"check: {_rel(out)} does not exist yet - nothing stale; run --write to create it")
            return 0
        finally:
            os.unlink(tmp)

    if args.write:
        atomic_write(out, sql, newline="\n")
        print(f"wrote {_rel(out)} ({len(compiled)} guide(s))")
    else:
        print(f"out   : {_rel(out)} not written (report only - pass --write)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
