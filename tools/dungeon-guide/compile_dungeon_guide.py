#!/usr/bin/env python3
"""Compile `dungeon_guides/*.guide` into one characters-DB migration (SQL): the native dungeon guides.

A native guide is one committed, line-based source file per dungeon. It replaces the Zygor
dungeon guide for its instance map: `tools/guide-compiler/compile_guides.py` skips a Zygor dungeon whose map
has a file here. The grammar is `tools/dungeon-guide/README.md`. This tool is the build step, the way
`contrib/bots/rotation-dsl/compile_dsl.py` (framework tree) is for `contrib/bots/rotations/`:

    compile_dungeon_guide.py [--dir dungeon_guides] [--out build/dungeon-guides/bot_dungeon_guides.sql]
                             [--write] [--check] [--offline] [--quiet]
                             [--db "mysql command prefix"] [--dbc DIR] [--mmaps DIR]
                             [--encounters | --corridor | --burst | --guard | --strike]

It **reports by default and writes nothing**; `--write` writes `--out` (a slice later passes
`--out <slice tree>/sql/updates/characters/<the file that owns the rows>`); `--check` compiles to a temporary file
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
import math
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "guide-compiler"))
from pycommon import atomic_write, parser, repo_root  # noqa: E402
from ways import AGGRO_YD, way_distance  # noqa: E402

import burst_spells  # noqa: E402  (the counted casts and their client data)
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

# The encounter block's vocabulary. The verbs, target selectors, roles and conditions are C++ in
# `src/server/game/Bots/BotEncounter.cpp` (`TacticName`, `TacticTargetName`, the loader's role and condition names);
# `--engine` re-reads that file and refuses a name the two sides disagree about.
UNIT_KINDS = ("boss", "priority", "intercept", "spread")
TACTIC_VERBS = ("slow", "root", "stun", "knockback", "grip")
TACTIC_TARGETS = {
    "walking_add": "the policy's walking spread add: the bot's victim when it is one, else the one in reach first expected "
                   "at the boss's home",
    "walking_add_grip": "the walking add a grip pulls away from the boss's home (BotEncounter::WalkingAddGripTarget)",
}
# Selectors that pick among the encounter's `spread` adds.
SPREAD_TARGETS = ("walking_add", "walking_add_grip")
TACTIC_ROLES = ("tank", "healer", "melee", "ranged", "damage")
TACTIC_CONDITIONS = ("not_slowed",)
STAND_KEYS = ("boss", "bearing", "ranged", "healer", "ranged_arc", "healer_arc")
STAND_ANGLES = ("bearing", "ranged_arc", "healer_arc")
CARRIED_KEYS = ("min", "dispel_min", "dispel_clear", "burst", "burst_delay_ms", "dispel_wait_left_ms")
CARRIED_INTS = ("burst", "burst_delay_ms", "dispel_wait_left_ms")
ENCOUNTER_WORDS = ("boss", "priority", "intercept", "spread", "shield", "soak", "tank_swap", "no_go", "stand", "carried",
                   "arena", "walk_out", "cover", "raid_cooldown", "tactic", "tanks", "tank_soak", "still_home", "tank_at",
                   "hazard", "swim")
SINGLE_WORDS = ("shield", "tank_swap", "no_go", "stand", "carried", "arena", "tanks")
# `tanks`: how the controller's tank lane (BotTankOrders) assigns the party's tanks to the encounter's bosses.
TANK_ASSIGNS = ("each_boss",)
# `hazard`: the bot_hazard_spell_area trigger kinds (BotHazardMgr).
HAZARD_KINDS = ("aura", "cast", "cast_spots", "cast_line")
RAID_ONLY_WORDS = ("raid", "map", "encounter", "end", "wing")
# The lines a raid file's `wing` block holds: a raid finder wing's own guide.
WING_WORDS = ("floor", "faction", "levels", "tip", "use", "gate", "with", "boon", "walk", "kill", "pull", "route")
# `route DIFFICULTY ...`: a difficulty word or a DifficultyID; `keystone` is Mythic Keystone (DifficultyID 8), the route a
# run follows while the map's challenge mode exists.
ROUTE_DIFFICULTIES = {"normal": 1, "heroic": 2, "keystone": 8, "mythic": 23}
# `named_route ... tank SPECIALIZATION`: the ChrSpecialization ids of the tank specializations (Protection Paladin,
# Protection Warrior, Guardian, Blood, Brewmaster, Vengeance).
TANK_SPECS = (66, 73, 104, 250, 268, 581)
# `bot_dungeon_burst` and `bot_dungeon_guard`: the anchor numbers and, by the word of the line, the action numbers.
WINDOW_ANCHORS = {"route": 0, "boss": 1}
WINDOW_ACTIONS = {"burst": {"potion": 1, "trinket": 2, "haste": 3},
                  "guard": {"healthpot": 1, "healthstone": 2}}
WINDOW_USAGE = {"burst": "burst route [NAME/]PULL | boss [NAME/]ENTRY  +SECONDS spec ID | ACTION@OFFSET[, ...]  # comment",
                "guard": "guard route [NAME/]PULL | boss [NAME/]ENTRY  +[-]SECONDS spec ID | ACTION@OFFSET[>SPEC][, ...]  # comment"}
STRIKE_USAGE = "strike route [NAME/]FIRST-LAST spec ID | ENTRY SECONDS[ dead][, ...]  # comment"
GUARD_BEFORE_S = 600        # a guard window begins at most this long before its anchor
ROUTE_NAME_MAX = 32  # bot_dungeon_route.name
CORRIDOR_KINDS = ("to", "drag", "stand")    # bot_dungeon_corridor.kind, in the order they are walked
CORRIDOR_STEP_YD = 30.0     # two points of a corridor further apart than this are no walk (a gate, a hole in the log)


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
class NamedRoute:
    """A `named_route ID NAME tank SPECIALIZATION [seconds N] | comment` line: another Mythic Keystone route of the dungeon, followed
    by the parties whose tank has that specialization (ChrSpecialization id). Of several routes for one specialization a party
    follows the one with the fewest seconds (N: the projected time of the key on it) whose passages it can open. `route keystone/NAME`, `pull CHAIN of NAME` and
    `lust route NAME/PULL` lines belong to it; the lines without a name belong to the guide's own route (id 0). `named_route ID NAME
    given | comment` is a route no specialization follows by itself (`tank_spec` 0): only a party that was given it by name does."""
    line: int
    id: int
    name: str
    tank_spec: int
    comment: str
    seconds: int = 0


@dataclass
class ChainStand:
    """A `stand chain CHAIN party X Y Z [tag S[,S...]] | comment` or `stand chain CHAIN tank [X Y Z] | comment` line: where a
    chained pull's gather ends. With a place the tank brings the gather there and the party goes with it."""
    line: int
    chain: int
    kind: str
    point: tuple
    tags: list
    comment: str


@dataclass
class Phase:
    """A `phase keystone[/NAME] ...` line: one phase of a route by name, in the order of the route. `gather CHAIN` (or `gather pulls
    N[,N...]` for route pulls no `pull` line holds) with the tank's stand point where the chain's `stand` line gives none, and how near it the tank is at it; `boss
    ENTRY`; `way`, what lies between the phase before and the next; `boss ENTRY "name" on cast|aura SPELL | on health PCT`, a phase
    of the boss's fight and the server event that begins it. `--phase` compiles them; offline tools (`mplus-compare`) read the lines."""
    line: int
    route: int
    kind: str           # gather | boss | way | boss_phase
    name: str
    chain: int = 0
    pulls: tuple = ()
    entry: int = 0
    point: tuple | None = None
    radius: float = 0.0        # gather: a tank this near its stand point is at it; 0: the line holds none
    on: str | None = None      # boss_phase: cast | aura | health
    value: int = 0


@dataclass
class Pull:
    """A `pull CHAIN spawn S[,S...] | label` line: the creature spawns one chained pull gathers."""
    line: int
    chain: int
    spawns: list
    label: str
    route: int = 0


@dataclass
class RoutePull:
    """A `route DIFFICULTY PULL spawn S[,S...] [into BOSS [keys MIN[-MAX]]] | label` line: one pull of the difficulty's
    pull route, in route order, bound to the `kill` line after it (`boss`, 0 after the last kill). `into` carries the
    pull into that boss's pull: the party brings the pull's creatures to the boss and pulls the boss while they live;
    `keys` limits the carry to those Mythic Keystone levels (MAX 0: no upper bound)."""
    line: int
    difficulty: int
    number: int
    spawns: list
    label: str
    boss: int = 0
    into: int = 0
    key_min: int = 0
    key_max: int = 0
    route: int = 0


@dataclass
class Passage:
    """A `passage DIFFICULTY[/NAME] ID before PULL spawn ... way ... by ... | comment` line: a stretch of the route on which the
    party passes creatures it does not fight there (`BotPassageOrders::LoadTable`)."""
    line: int
    difficulty: int
    route: int
    id: int
    before_pull: int
    spawns: list
    way: list       # (x, y, z, jump)
    means: list     # (kind, spell, hold spawn, turn spell, (turn x, y, z)), in the order they are tried
    comment: str
    calm_s: int = 0     # the seconds of the dungeon's hazard-free time left at the way's end


@dataclass
class CorridorPoint:
    """A `corridor keystone[/NAME] PULL to|drag|stand IDX X Y Z HALF_WIDTH` line: one point of the way the tank walks for a route
    pull: `to` from the end of the pull before through its creatures, `drag` from the last of them to the stand, `stand` where it is
    fought. Pulls of one gather have the same stand, and the last of them has the drag."""
    line: int
    route: int
    pull: int
    kind: str
    idx: int
    point: tuple
    half_width: float


@dataclass
class Avoid:
    """An `avoid keystone[/NAME] KEEP_YD spawn S[,S...] | label` line: a pack on no pull of the route and how far the tank stays from it."""
    line: int
    route: int
    keep: float
    spawns: list


@dataclass
class Burst:
    """A `burst route [NAME/]PULL +S spec ID | ACTION@OFFSET, ...` or `burst boss [NAME/]ENTRY +S spec ...` line: what one
    member presses in a burst window, by seconds from the window's start. The window is S seconds after the party's tank comes to
    the stand of the route pull, or after the boss's first blow. `log` (from the comment's `log N s`) is the window's start in
    the reference log.
    A `guard` line has the same form for the member's defensives and healing cooldowns: its S may be negative (`+-6`: the window
    begins 6 s before its anchor), and `ACTION@OFFSET>SPEC` names the member the spell is cast on."""
    line: int
    route: int
    anchor: str
    anchor_id: int
    anchor_s: float
    spec: int
    actions: list       # (action: a word of WINDOW_ACTIONS or a spell id, offset seconds, the target's specialization or 0)
    log: float | None = None


@dataclass
class Strike:
    """A `strike route [NAME/]FIRST-LAST spec ID | ENTRY SECONDS, ...` line: the kinds of creature one damage dealer strikes in turn at the
    gather of the route pulls FIRST to LAST, and how long it stays on each."""
    line: int
    route: int
    pull: int
    last: int
    spec: int
    steps: list         # (creature entry, seconds, whether it stays until the creature is dead)


@dataclass
class Gate:
    line: int
    boss: int
    ws_id: int
    ws_value: int
    uses: list = field(default_factory=list)


@dataclass
class Boon:
    line: int
    boss: int
    type: str
    entry: int
    aura: int
    refresh_s: int
    form: int
    comment: str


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
class Encounter:
    """An `encounter DUNGEON_ENCOUNTER_ID ... end` block: the policy the worldserver loads into `BotEncounter::Policy`."""
    line: int
    id: int
    label: str
    ordinal: int = 0
    units: dict = field(default_factory=dict)       # kind -> [(line, entry, comment)]
    shield: tuple | None = None                     # (line, spell, comment)
    soaks: list = field(default_factory=list)       # (line, caster, spell, radius, soakers, at_caster, comment,
    #                                                    areatrigger, prefer_low_aura)
    tank_swap: tuple | None = None                  # (line, aura, stacks, [hold spells], comment)
    no_go: tuple | None = None                      # (line, radius, comment)
    stand: tuple | None = None                      # (line, {key: value}, comment)
    carried: tuple | None = None                    # (line, aura, {key: value}, comment)
    arena: tuple | None = None                      # (line, x, y, radius, comment)
    walk_outs: list = field(default_factory=list)   # (line, caster, spell, yards, comment)
    covers: list = field(default_factory=list)      # (line, cover entry, caster, spell, stand yd, tank yd, half arc rad, comment)
    raid_cooldowns: list = field(default_factory=list)  # (line, spell, from_ms, to_ms, comment)
    tactics: list = field(default_factory=list)     # (line, verb, target, roles, conditions, gap_ms, comment)
    tanks: tuple | None = None                      # (line, assign, comment)
    tank_soaks: list = field(default_factory=list)  # (line, caster, spell, share, gap_ms, comment)
    still_homes: list = field(default_factory=list) # (line, boss entry, comment)
    tank_ats: list = field(default_factory=list)    # (line, boss entry, x, y, from pct, to pct, cast spell, lead ms, comment)
    stand_pair: tuple | None = None                 # (line, boss a, boss b, gap yd, comment)
    hazards: list = field(default_factory=list)     # (line, trigger spell, kind, area spell, area_yd, gather entry, comment, drop_edge)
    swims: list = field(default_factory=list)       # (line, (x, y, z), (x, y, z), radius, comment)


@dataclass
class Guide:
    path: str
    slug: str
    sha: str
    kind: str = "dungeon"                           # dungeon | raid | wing (a raid finder wing's guide in a raid file)
    name: str = ""
    lfg_dungeon: int = 0                            # a wing: its LFGDungeons id (bot_dungeon_guide.lfg_dungeon_id)
    line: int = 1                                   # a wing: its `wing` line
    map_id: int = 0
    floors: dict = field(default_factory=dict)      # floor number -> UiMap id
    floor_lines: dict = field(default_factory=dict)
    faction: str = "Both"
    level_min: int | None = None
    level_max: int | None = None
    intro: list = field(default_factory=list)       # (line, role or None, text)
    uses: list = field(default_factory=list)
    gates: list = field(default_factory=list)
    boons: list = field(default_factory=list)
    kill_first: list = field(default_factory=list)  # (line, creature entry, comment), in priority order
    focus: list = field(default_factory=list)  # (line, creature entry, comment), in priority order
    reflects: list = field(default_factory=list)  # (line, spell, still interrupted, comment)
    lusts: list = field(default_factory=list)       # (line, Mythic Keystone route pull number, comment, route id), in file order
    named_routes: list = field(default_factory=list)  # NamedRoute, in file order
    carry_kills: list = field(default_factory=list)  # (line, carry boss entry, creature entry, comment), in kill order
    chain_stands: list = field(default_factory=list)  # ChainStand, in file order
    phases: list = field(default_factory=list)      # Phase, in file order
    kills: list = field(default_factory=list)
    pulls: list = field(default_factory=list)
    pull_entries: dict = field(default_factory=dict)  # spawn id -> creature entry, read from world.creature
    routes: list = field(default_factory=list)      # RoutePull, in file order
    passages: list = field(default_factory=list)    # Passage, in file order
    corridor: list = field(default_factory=list)    # CorridorPoint, in file order
    bursts: list = field(default_factory=list)      # Burst, in file order
    guards: list = field(default_factory=list)      # Burst of a `guard` line, in file order
    strikes: list = field(default_factory=list)     # Strike, in file order
    avoids: list = field(default_factory=list)      # Avoid, in file order
    encounters: list = field(default_factory=list)
    wings: list = field(default_factory=list)       # a raid: its raid finder wing guides (Guide, kind wing)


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
    prev = "header"         # header | tip | use | gate | with | walk | kill | end
    block = None            # the open encounter block
    non_raid = []           # (line, word) of the dungeon lines, refused in a raid file outside a `wing` block
    wing = None             # the open raid finder wing guide of a raid file
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        word, _, rest = line.partition(" ")
        rest = rest.strip()
        try:
            if block is not None:
                if word == "end":
                    if rest:
                        raise _Bad("expected `end`")
                    _close_encounter(block, path, problems)
                    block = None
                    prev = "end"
                else:
                    _LINE[0] = lineno
                    _parse_encounter_line(block, word, rest)
                continue
            if word == "encounter":
                block = _open_encounter(guide, rest, lineno)
                continue
            if word == "end":
                raise _Bad("`end` closes an `encounter` block; none is open")
            if word == "wing":
                if guide.kind != "raid":
                    raise _Bad("`wing` opens a raid finder wing guide in a `raid` file")
                if wing is not None:
                    _close_wing(wing, pending, path, problems)
                wing = _open_wing(guide, rest, lineno)
                prev = "header"
                continue
            if wing is not None and word in WING_WORDS:
                prev = _parse_line(wing, word, rest, lineno, pending, prev)
                continue
            if wing is not None:
                raise _Bad(f"`{word}` is not a line of a raid finder wing guide ({', '.join(WING_WORDS)})")
            if word not in RAID_ONLY_WORDS:
                non_raid.append((lineno, word))
            prev = _parse_line(guide, word, rest, lineno, pending, prev)
        except _Bad as exc:
            problems.add(path, lineno, str(exc))
    if block is not None:
        problems.add(path, block.line, f"encounter {block.id} has no `end` line")
    if wing is not None:
        _close_wing(wing, pending, path, problems)
    for walk in pending:
        problems.add(path, walk.line, "walk has no kill after it (a walk compiles to the path of the next kill)")
        break
    if guide.kind == "raid":
        for lineno, word in non_raid[:1]:
            problems.add(path, lineno, f"a raid file holds encounter blocks only (raid, map, encounter ... end) and "
                                       f"raid finder wing guides (wing ...); `{word}` is a dungeon guide line outside a "
                                       f"`wing` block")
        if not guide.name:
            problems.add(path, 1, "no `raid NAME` line")
        if not guide.map_id:
            problems.add(path, 1, "no `map ID` line")
        if not guide.encounters and not guide.wings:
            problems.add(path, 1, "no `encounter` block or `wing` guide")
        seen = {}
        ids = 0
        for w in guide.wings:
            w.map_id = guide.map_id
            w.name = f"{guide.name}: {w.name}" if w.name else f"{guide.name}: raid finder {w.lfg_dungeon}"
            if w.lfg_dungeon in seen:
                problems.add(path, w.line, f"wing {w.lfg_dungeon} is already given on line {seen[w.lfg_dungeon]}")
            seen.setdefault(w.lfg_dungeon, w.line)
            ids += _check_body(w, path, problems, w.line)
        if ids > STEPS_PER_MAP:
            problems.add(path, 1, f"{ids} step rows exceed the {STEPS_PER_MAP} ids reserved per map")
        return guide if len(problems) == start else None
    if not guide.name:
        problems.add(path, 1, "no `dungeon NAME` line")
    if not guide.map_id:
        problems.add(path, 1, "no `map ID` line")
    ids = _check_body(guide, path, problems, 1)
    if ids > STEPS_PER_MAP:
        problems.add(path, 1, f"{ids} step rows exceed the {STEPS_PER_MAP} ids reserved per map")
    keystone = {(r.route, r.number) for r in guide.routes if r.difficulty == ROUTE_DIFFICULTIES["keystone"]}
    for lineno, number, _c, route in guide.lusts:
        if (route, number) not in keystone:
            of = next((f"/{r.name}" for r in guide.named_routes if r.id == route), "")
            problems.add(path, lineno, f"lust route {number} is not a `route keystone{of} {number}` line of the guide")
    for word in WINDOW_ACTIONS:
        _check_windows(guide, word, path, problems, keystone)
    for strike in guide.strikes:
        for pull in {strike.pull, strike.last}:
            if (strike.route, pull) not in keystone:
                problems.add(path, strike.line, f"strike route pull {pull} is not a `route {_route_text(guide, strike.route)} {pull}` line of the guide")
    pulled = {(r.difficulty, r.route, r.number) for r in guide.routes}
    for p in guide.passages:
        if (p.difficulty, p.route, p.before_pull) not in pulled:
            of = next((f"/{r.name}" for r in guide.named_routes if r.id == p.route), "")
            word = next((w for w, d in ROUTE_DIFFICULTIES.items() if d == p.difficulty), p.difficulty)
            problems.add(path, p.line, f"passage {p.id} comes before route pull {p.before_pull}, which is not a "
                                       f"`route {word}{of} {p.before_pull}` line of the guide")
    _check_corridor(guide, path, problems)
    _check_phases(guide, path, problems)
    routed = {r.route for r in guide.routes}
    for named in guide.named_routes:
        if named.id not in routed:
            problems.add(path, named.line, f"named_route {named.name} has no `route keystone/{named.name}` line")
    chains = {p.chain: p for p in guide.pulls}
    for st in guide.chain_stands:
        if st.chain not in chains:
            problems.add(path, st.line, f"stand chain {st.chain} is not a `pull {st.chain}` line of the guide")
            continue
        for spawn in st.tags:
            if spawn not in chains[st.chain].spawns:
                problems.add(path, st.line, f"tag spawn {spawn} is not a spawn of pull {st.chain}")
    return guide if len(problems) == start else None


def window_lines(guide, word):
    """The guide's `burst` or `guard` lines."""
    return guide.bursts if word == "burst" else guide.guards


def _check_windows(guide, word, path, problems, keystone):
    seen = {}
    bosses = {k.entry for k in guide.kills}
    for b in window_lines(guide, word):
        of = next((f"/{r.name}" for r in guide.named_routes if r.id == b.route), "")
        if b.anchor == "route" and (b.route, b.anchor_id) not in keystone:
            problems.add(path, b.line, f"{word} route pull {b.anchor_id} is not a `route keystone{of} {b.anchor_id}` line of the guide")
        if b.anchor == "boss" and b.anchor_id not in bosses:
            problems.add(path, b.line, f"{word} boss {b.anchor_id} is not the entry of a `kill` line")
        key = b.route, b.anchor, b.anchor_id, b.anchor_s, b.spec
        if key in seen:
            problems.add(path, b.line, f"specialization {b.spec} already has a line for this window (line {seen[key]})")
        seen.setdefault(key, b.line)


def _route_text(guide, route):
    return "keystone" + next((f"/{r.name}" for r in guide.named_routes if r.id == route), "")


def corridor_ways(guide):
    """{(route, pull): {kind: [CorridorPoint]}} in the order of idx."""
    out = {}
    for c in sorted(guide.corridor, key=lambda c: c.idx):
        out.setdefault((c.route, c.pull), {}).setdefault(c.kind, []).append(c)
    return out


def _check_corridor(guide, path, problems):
    """Every corridor pull a pull of its route, its points in steps a tank walks, every avoided spawn on no pull of the route."""
    pulled = {(r.route, r.number): r for r in guide.routes if r.difficulty == ROUTE_DIFFICULTIES["keystone"]}
    for (route, pull), kinds in corridor_ways(guide).items():
        first = min((c for points in kinds.values() for c in points), key=lambda c: c.line)
        text = _route_text(guide, route)
        if (route, pull) not in pulled:
            problems.add(path, first.line, f"corridor pull {pull} is not a `route {text} {pull}` line of the guide")
            continue
        for kind, points in kinds.items():
            for n, c in enumerate(points):
                if c.idx != n:
                    problems.add(path, c.line, f"corridor {text} {pull} {kind} has no point {n} before point {c.idx}")
                    break
        if "stand" not in kinds:
            problems.add(path, first.line, f"corridor {text} {pull} has no stand")
        walk = [c for kind in ("to", "drag") for c in kinds.get(kind, [])] + (kinds.get("stand", []) if "drag" in kinds else [])
        for a, b in zip(walk, walk[1:]):
            d = math.dist(a.point[:2], b.point[:2])
            if d > CORRIDOR_STEP_YD:
                problems.add(path, b.line, f"the point is {d:.0f} yd from the one before it (line {a.line}): a tank walks no step over "
                                           f"{CORRIDOR_STEP_YD:.0f} yd; add the points between")
    on_route = {(r.route, sp): r for r in guide.routes if r.difficulty == ROUTE_DIFFICULTIES["keystone"] for sp in r.spawns}
    for a in guide.avoids:
        for sp in a.spawns:
            if (a.route, sp) in on_route:
                problems.add(path, a.line, f"avoided spawn {sp} is on route pull {on_route[a.route, sp].number} "
                                           f"(line {on_route[a.route, sp].line})")


def sleeping_later(guide, route, pull, stands=None):
    """{spawn: route pull} of the creatures of the route that a tank on its way to or at `pull` leaves asleep: those of later pulls,
    without the pulls gathered with it (one `pull` chain, one stand, or carried into the same boss) and the creatures a passage to it leads past. `stands`
    {pull: (x, y)} stands for the guide's own `stand` lines."""
    if stands is None:
        stands = {n: kinds["stand"][0].point[:2] for (of, n), kinds in corridor_ways(guide).items() if of == route and "stand" in kinds}
    keystone = ROUTE_DIFFICULTIES["keystone"]
    here = next((r for r in guide.routes if (r.difficulty, r.route, r.number) == (keystone, route, pull)), None)
    own, into = (set(here.spawns), here.into) if here else (set(), 0)
    with_it = {sp for p in guide.pulls if p.route == route and own & set(p.spawns) for sp in p.spawns}
    passed = {sp for p in guide.passages if (p.difficulty, p.route, p.before_pull) == (keystone, route, pull) for sp in p.spawns}
    return {sp: r.number for r in guide.routes if r.difficulty == keystone and r.route == route and r.number > pull
            and not (into and r.into == into) and not (r.number in stands and stands.get(pull) == stands[r.number]) for sp in r.spawns if sp not in with_it | passed}


def check_corridor_world(guide, spots, problems):
    """No corridor through the notice of a creature the route pulls later; every avoided spawn on the map. `spots`: {spawn: (entry, x, y, z)}."""
    ways = corridor_ways(guide)
    for (route, pull), kinds in ways.items():
        later = sleeping_later(guide, route, pull)
        for kind, points in kinds.items():
            near = {}
            for sp, number in later.items():
                d = way_distance(spots[sp][1:3], [c.point for c in points]) if sp in spots else math.inf
                if d < AGGRO_YD and d < near.get(number, (math.inf,))[0]:
                    near[number] = (d, sp)
            for number, (d, sp) in sorted(near.items()):
                c = min(points, key=lambda c: math.dist(c.point[:2], spots[sp][1:3]))
                problems.add(guide.path, c.line, f"corridor {_route_text(guide, route)} {pull} {kind} passes {d:.0f} yd from spawn {sp} of the "
                                                 f"later route pull {number}, inside its aggro radius ({AGGRO_YD:.0f} yd)")
    for a in guide.avoids:
        for sp in a.spawns:
            if sp not in spots:
                problems.add(guide.path, a.line, f"avoided spawn {sp} is not a creature spawn on map {guide.map_id}")


def _open_wing(g, rest, lineno):
    """A `wing LFG_DUNGEON_ID | name` line: a raid finder wing's guide, keyed by its LFGDungeons id."""
    head, label = _split_label(rest)
    t = head.split()
    _want(t, 1, "wing LFG_DUNGEON_ID | name")
    lfg = _int(t[0], "LFGDungeons id")
    if lfg <= 0:
        raise _Bad("the LFGDungeons id must be positive")
    w = Guide(path=g.path, slug=g.slug, sha=g.sha, kind="wing", name=label, lfg_dungeon=lfg, line=lineno)
    g.wings.append(w)
    return w


def _close_wing(w, pending, path, problems):
    if pending:
        problems.add(path, pending[0].line, "walk has no kill after it in its wing (a walk compiles to the path of the "
                                            "next kill)")
        pending.clear()


def _check_body(guide, path, problems, line):
    """The floor, kill, gate and floor-UiMap checks of a dungeon guide or a wing guide; -> its step row count."""
    what = f"wing {guide.lfg_dungeon}: " if guide.kind == "wing" else ""
    if not guide.floors:
        problems.add(path, line, f"{what}no `floor N UIMAP` line")
    if not guide.kills:
        problems.add(path, line, f"{what}no `kill` line")
    kill_entries = {k.entry for k in guide.kills}
    for gate in guide.gates:
        if gate.boss not in kill_entries:
            problems.add(path, gate.line, f"gate boss {gate.boss} is not the entry of a `kill` line")
        if not gate.uses:
            problems.add(path, gate.line, "gate has no `with` line")
    for boon in guide.boons:
        if boon.boss not in kill_entries:
            problems.add(path, boon.line, f"boon boss {boon.boss} is not the entry of a `kill` line")
    route_bosses(guide)
    for r in guide.routes:
        if r.into and r.into != r.boss:
            problems.add(path, r.line, f"route pull {r.number} goes into {r.into}, not the next `kill` "
                                       f"({r.boss or 'none after it'})")
    carried_into = {r.into for r in guide.routes if r.into}
    for line, boss, _e, _c in getattr(guide, "carry_kills", []):
        if boss not in carried_into:
            problems.add(path, line, f"carry_kill boss {boss} has no `route ... into {boss}` line")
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
    return ids


def _route_id(g, name):
    """The id of the named route `name` declared above, 0 for no name (None)."""
    if name is None:
        return 0
    for r in g.named_routes:
        if r.name == name:
            return r.id
    raise _Bad(f"no `named_route ID {name} ...` line above")


def _parse_line(g, word, rest, lineno, pending, prev):
    if word in ("dungeon", "raid"):
        if not rest:
            raise _Bad(f"expected `{word} NAME`")
        if g.name:
            raise _Bad("the guide's name is already given (one `dungeon NAME` or `raid NAME` line)")
        g.name = rest
        g.kind = word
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
    if word == "boon":
        head, comment = _split_label(rest)
        m = re.fullmatch(r"(\d+)\s+(\S+)\s+(\d+)\s+aura\s+(\d+)((?:\s+(?:refresh|form)\s+\d+)*)", head)
        if not m or m.group(2) not in USE_TYPES:
            raise _Bad("expected `boon BOSS_ENTRY gameobject|creature ENTRY aura SPELL [refresh SECS] [form SPELL] | comment`")
        opts = {}
        for key, value in re.findall(r"(refresh|form)\s+(\d+)", m.group(5)):
            if key in opts:
                raise _Bad(f"`{key}` given twice")
            opts[key] = int(value)
        g.boons.append(Boon(lineno, int(m.group(1)), m.group(2), int(m.group(3)), int(m.group(4)),
                            opts.get("refresh", 0), opts.get("form", 0), comment))
        return prev
    if word == "kill_first":
        head, comment = _split_label(rest)
        t = head.split()
        if not t:
            raise _Bad("expected `kill_first ENTRY [ENTRY...] | comment`")
        for x in t:
            entry = _uint(x, "creature entry")
            for other in g.kill_first:
                if other[1] == entry:
                    raise _Bad(f"kill_first entry {entry} is already given on line {other[0]}")
            g.kill_first.append((lineno, entry, comment))
        return prev
    if word == "reflect":
        head, comment = _split_label(rest)
        t = head.split()
        kicked = t[:1] == ["kicked"]
        if not t[kicked:]:
            raise _Bad("expected `reflect [kicked] SPELL [SPELL...] | comment`")
        for x in t[kicked:]:
            spell = _uint(x, "spell")
            for other in g.reflects:
                if other[1] == spell:
                    raise _Bad(f"reflect spell {spell} is already given on line {other[0]}")
            g.reflects.append((lineno, spell, kicked, comment))
        return prev
    if word == "focus":
        head, comment = _split_label(rest)
        t = head.split()
        if not t:
            raise _Bad("expected `focus ENTRY [ENTRY...] | comment`")
        for x in t:
            entry = _uint(x, "creature entry")
            for other in g.focus:
                if other[1] == entry:
                    raise _Bad(f"focus entry {entry} is already given on line {other[0]}")
            g.focus.append((lineno, entry, comment))
        return prev
    if word == "carry_kill":
        head, comment = _split_label(rest)
        t = head.split()
        if len(t) < 2:
            raise _Bad("expected `carry_kill BOSS ENTRY [ENTRY...] | comment`")
        boss = _uint(t[0], "carry boss entry")
        for x in t[1:]:
            entry = _uint(x, "creature entry")
            for other in g.carry_kills:
                if other[1] == boss and other[2] == entry:
                    raise _Bad(f"carry_kill entry {entry} of boss {boss} is already given on line {other[0]}")
            g.carry_kills.append((lineno, boss, entry, comment))
        return prev
    if word == "stand":
        head, comment = _split_label(rest)
        m = re.fullmatch(r"chain\s+(\S+)\s+(?:(tank)(?:\s+(\S+)\s+(\S+)\s+(\S+))?|party\s+(\S+)\s+(\S+)\s+(\S+)(?:\s+tag\s+(\S+))?)", head)
        if not m:
            raise _Bad("expected `stand chain CHAIN party X Y Z [tag SPAWN[,SPAWN...]] | comment` or `stand chain CHAIN tank [X Y Z] | comment`")
        chain = _uint(m.group(1), "chain id")
        for other in g.chain_stands:
            if other.chain == chain:
                raise _Bad(f"stand chain {chain} is already given on line {other.line}")
        if m.group(2):
            g.chain_stands.append(ChainStand(lineno, chain, "tank", tuple(_num(m.group(i), axis) if m.group(i) else 0.0 for i, axis in ((3, "x"), (4, "y"), (5, "z"))), [], comment))
        else:
            tags = [_uint(x, "tag spawn id", 0xFFFFFFFFFFFFFFFF) for x in (m.group(9) or "").split(",") if x]
            if len(set(tags)) != len(tags):
                raise _Bad("a tag spawn is listed twice")
            g.chain_stands.append(ChainStand(lineno, chain, "party", (_num(m.group(6), "x"), _num(m.group(7), "y"),
                                                                     _num(m.group(8), "z")), tags, comment))
        return prev
    if word == "phase":
        g.phases.append(_parse_phase(g, rest, lineno))
        return prev
    if word == "named_route":
        head, comment = _split_label(rest)
        m = re.fullmatch(r"(\d+)\s+([a-z][a-z0-9-]*)\s+(?:given|tank\s+(\d+)(?:\s+seconds\s+(\d+))?)", head)
        if not m or int(m.group(1)) == 0 or m.group(2) in ("default", "auto"):
            raise _Bad("expected `named_route ID NAME tank SPECIALIZATION_ID [seconds N] | comment` or `named_route ID NAME given | comment` (ID from 1; not default or auto)")
        if len(m.group(2)) > ROUTE_NAME_MAX:
            raise _Bad(f"a route name is at most {ROUTE_NAME_MAX} characters")
        spec = int(m.group(3) or 0)
        if spec and spec not in TANK_SPECS or m.group(3) and not spec:
            raise _Bad(f"{m.group(3)} is not a tank specialization id ({', '.join(map(str, TANK_SPECS))})")
        for other in g.named_routes:
            if other.id == int(m.group(1)) or other.name == m.group(2):
                raise _Bad(f"its id or name is already given on line {other.line}")
            if spec and other.tank_spec == spec and not (other.seconds and m.group(4)):
                raise _Bad(f"its tank specialization is already given on line {other.line}: each of the two lines needs `seconds N`")
        g.named_routes.append(NamedRoute(lineno, int(m.group(1)), m.group(2), spec, comment, int(m.group(4) or 0)))
        return prev
    if word == "lust":
        head, comment = _split_label(rest)
        t = head.split()
        if len(t) != 2 or t[0] != "route":
            raise _Bad("expected `lust route [NAME/]PULL | comment`")
        name, sep, num = t[1].rpartition("/")
        route = _route_id(g, name if sep else None)
        number = _uint(num, "route pull number")
        for other in g.lusts:
            if other[1] == number and other[3] == route:
                raise _Bad(f"lust route {number} is already given on line {other[0]}")
        g.lusts.append((lineno, number, comment, route))
        return prev
    if word in WINDOW_ACTIONS:
        window_lines(g, word).append(_parse_window(g, word, rest, lineno))
        return prev
    if word == "strike":
        g.strikes.append(_parse_strike(g, rest, lineno))
        return prev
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
    if word == "pull":
        head, label = _split_label(rest)
        m = re.fullmatch(r"(\S+)\s+of\s+(\S+)\s+(spawn\s.*)", head)
        route = _route_id(g, m.group(2)) if m else 0
        t = (f"{m.group(1)} {m.group(3)}" if m else head).split(None, 2)
        if len(t) != 3 or t[1] != "spawn":
            raise _Bad("expected `pull CHAIN [of NAME] spawn SPAWN[,SPAWN...] | label`")
        chain = _uint(t[0], "chain id")
        spawns = [_uint(x, "spawn id", 0xFFFFFFFFFFFFFFFF) for x in t[2].replace(" ", "").split(",")]
        if len(set(spawns)) != len(spawns):
            raise _Bad("a spawn is listed twice in the pull")
        for other in g.pulls:
            if other.chain == chain:
                raise _Bad(f"chain {chain} is already given on line {other.line}")
            if other.route == route and set(other.spawns) & set(spawns):
                raise _Bad(f"spawn {sorted(set(other.spawns) & set(spawns))[0]} already belongs to chain "
                           f"{other.chain} (line {other.line})")
        g.pulls.append(Pull(lineno, chain, spawns, label, route))
        return prev
    if word == "route":
        head, label = _split_label(rest)
        t = head.split(None, 3)
        if len(t) != 4 or t[2] != "spawn":
            raise _Bad("expected `route DIFFICULTY PULL spawn SPAWN[,SPAWN...] [into BOSS [keys MIN[-MAX]]] | label`")
        word0, sep, name = t[0].partition("/")
        route = _route_id(g, name if sep else None)
        difficulty = ROUTE_DIFFICULTIES.get(word0.lower()) or _uint(word0, "difficulty (keystone, mythic, heroic, normal or a DifficultyID)")
        if route and difficulty != ROUTE_DIFFICULTIES["keystone"]:
            raise _Bad("a named route is a keystone route")
        number = _uint(t[1], "route pull number")
        if number == 0:
            raise _Bad("a route pull number starts at 1")
        m = re.match(r"(.*?)\s+(into\b.*)$", t[3])
        spawn_text, carry = (m.group(1), m.group(2)) if m else (t[3], "")
        into, key_min, key_max = 0, 0, 0
        if carry:
            c = carry.split()
            if len(c) not in (2, 4) or c[0] != "into" or (len(c) == 4 and c[2] != "keys"):
                raise _Bad("expected `into BOSS [keys MIN[-MAX]]` after the spawns")
            into = _uint(c[1], "into boss entry")
            if len(c) == 4:
                m = re.fullmatch(r"(\d+)(?:-(\d+))?", c[3])
                if not m:
                    raise _Bad("expected `keys MIN` or `keys MIN-MAX` (keystone levels)")
                key_min, key_max = int(m.group(1)), int(m.group(2) or 0)
                if key_min == 0 or (key_max and key_max < key_min):
                    raise _Bad("a keys range starts at 1 and does not end below its start")
            if difficulty != ROUTE_DIFFICULTIES["keystone"] and len(c) == 4:
                raise _Bad("`keys` is for a keystone route")
        spawns = [_uint(x, "spawn id", 0xFFFFFFFFFFFFFFFF) for x in spawn_text.replace(" ", "").split(",")]
        if len(set(spawns)) != len(spawns):
            raise _Bad("a spawn is listed twice in the route pull")
        for other in g.routes:
            if other.difficulty != difficulty or other.route != route:
                continue
            if other.number >= number:
                raise _Bad(f"route pull {number} does not follow route pull {other.number} (line {other.line}): numbers rise in file order")
            if set(other.spawns) & set(spawns):
                raise _Bad(f"spawn {sorted(set(other.spawns) & set(spawns))[0]} is already on route pull {other.number} "
                           f"(line {other.line})")
        g.routes.append(RoutePull(lineno, difficulty, number, spawns, label, 0, into, key_min, key_max, route))
        return prev
    if word == "passage":
        g.passages.append(_parse_passage(g, rest, lineno))
        return prev
    if word == "corridor":
        t = _split_label(rest)[0].split()
        _want(t, 8, "corridor keystone[/NAME] PULL to|drag|stand IDX X Y Z HALF_WIDTH")
        route, pull, kind, idx = _keystone_route(g, t[0]), _uint(t[1], "route pull number"), t[2], _uint(t[3], "point index")
        if kind not in CORRIDOR_KINDS:
            raise _Bad(f"a corridor point is one of {', '.join(CORRIDOR_KINDS)}, got {kind!r}")
        if kind == "stand" and idx:
            raise _Bad("a pull has one stand: its index is 0")
        for other in g.corridor:
            if (other.route, other.pull, other.kind, other.idx) == (route, pull, kind, idx):
                raise _Bad(f"point {idx} of {kind} is already given on line {other.line}")
        half = _num(t[7], "half width")
        if not half > 0:
            raise _Bad("the half width is over 0")
        g.corridor.append(CorridorPoint(lineno, route, pull, kind, idx, tuple(_num(v, a) for v, a in zip(t[4:7], "xyz")), half))
        return prev
    if word == "avoid":
        t = _split_label(rest)[0].split(None, 3)
        if len(t) != 4 or t[2] != "spawn":
            raise _Bad("expected `avoid keystone[/NAME] KEEP_YD spawn SPAWN[,SPAWN...] | label`")
        route, keep = _keystone_route(g, t[0]), _num(t[1], "distance to keep")
        if not keep > 0:
            raise _Bad("the distance to keep is over 0")
        spawns = [_uint(x, "spawn id", 0xFFFFFFFFFFFFFFFF) for x in t[3].replace(" ", "").split(",")]
        if len(set(spawns)) != len(spawns):
            raise _Bad("a spawn is listed twice in the pack")
        for other in g.avoids:
            if other.route == route and set(other.spawns) & set(spawns):
                raise _Bad(f"spawn {min(set(other.spawns) & set(spawns))} is already avoided on line {other.line}")
        g.avoids.append(Avoid(lineno, route, keep, spawns))
        return prev
    raise _Bad(f"unknown line {word!r} (dungeon, raid, map, floor, faction, levels, tip, use, gate, with, boon, kill_first, focus, reflect, carry_kill, named_route, lust, stand, phase, walk, "
               "kill, pull, route, passage, corridor, avoid, burst, guard, strike, wing, encounter)")


def _parse_strike(g, rest, lineno):
    m = re.fullmatch(r"\s*route\s+(\S+)-(\d+)\s+spec\s+(\S+)\s*\|(.*)", rest.partition("#")[0])
    if not m:
        raise _Bad(f"expected `{STRIKE_USAGE}`")
    name, sep, num = m.group(1).rpartition("/")
    route, pull, last = _route_id(g, name if sep else None), _uint(num, "route pull number"), int(m.group(2))
    spec = _uint(m.group(3), "specialization id")
    if last < pull:
        raise _Bad(f"the gather's last pull {last} comes before its first {pull}")
    if spec not in burst_spells.SPECS.values():
        raise _Bad(f"unknown specialization id {spec}")
    steps = []
    for item in m.group(4).split(","):
        t = item.split()
        dead = t[2:] == ["dead"]
        if len(t) != 2 + dead:
            raise _Bad(f"a step is ENTRY SECONDS[ dead], got {item.strip()!r}")
        entry, lasts = _uint(t[0], "creature entry"), _num(t[1], "seconds")
        if not entry or not 0 < lasts < 600:
            raise _Bad(f"a step is a creature entry and 0..600 s, got {item.strip()!r}")
        if steps and steps[-1][0] == entry:
            raise _Bad(f"two steps in a row on {entry} are one")
        steps.append((entry, lasts, dead))
    for s in g.strikes:
        if (s.route, s.spec) == (route, spec) and s.pull <= last and pull <= s.last:
            raise _Bad(f"spec {spec} already has a strike line for a pull of {pull}-{last} (line {s.line})")
    return Strike(lineno, route, pull, last, spec, steps)


def _parse_window(g, word, rest, lineno):
    words, signed = WINDOW_ACTIONS[word], word == "guard"
    body, _, comment = rest.partition("#")
    m = re.fullmatch(r"\s*(route|boss)\s+(\S+)\s+\+(\S+)\s+spec\s+(\S+)\s*\|(.*)", body)
    if not m:
        raise _Bad(f"expected `{WINDOW_USAGE[word]}`")
    anchor = m.group(1)
    name, sep, num = m.group(2).rpartition("/")
    route = _route_id(g, name if sep else None)
    anchor_id = _uint(num, "route pull number" if anchor == "route" else "boss entry")
    anchor_s = _num(m.group(3), "seconds after the anchor")
    spec = _uint(m.group(4), "specialization id")
    if spec not in burst_spells.SPECS.values():
        raise _Bad(f"unknown specialization id {spec}")
    first = -GUARD_BEFORE_S if signed else 0
    if not first <= anchor_s < 3600:
        raise _Bad(f"the seconds after the anchor are {first}..3600")
    actions = []
    for item in m.group(5).split(","):
        action, sep, offset = item.strip().partition("@")
        if not sep or not (action in words or action.isdigit() and int(action)):
            raise _Bad(f"an action is {', '.join(f'{w}@S' for w in words)} or SPELL@S, got {item.strip()!r}")
        target = 0
        if signed:
            offset, sep, on = offset.partition(">")
            target = _uint(on, "target specialization id") if sep else 0
            if sep and (target not in burst_spells.SPECS.values() or action in words):
                raise _Bad(f"a spell is cast on a member's specialization id, got {item.strip()!r}")
        at = _num(offset, "offset")
        if not 0 <= at < 600 or actions and at < actions[-1][1]:
            raise _Bad("offsets are 0..600 s and in the order of the casts")
        actions.append((action if action in words else int(action), at, target))
    log = re.search(r"\blog (-?\d+(?:\.\d+)?) s\b", comment)
    return Burst(lineno, route, anchor, anchor_id, anchor_s, spec, actions, float(log.group(1)) if log else None)


PHASE_USAGE = ('phase keystone[/NAME] gather CHAIN|pulls N[,N...] "name" [tank X Y Z] [radius YD] | boss ENTRY "name" [on cast|aura SPELL | on health PCT] '
               '| way "name"')


def _parse_phase(g, rest, lineno):
    head = _split_label(rest)[0]
    m = re.fullmatch(r'(\S+)\s+(?:gather\s+(?:(\d+)|pulls\s+([\d,]+))\s+"([^"]+)"(?:\s+tank\s+(\S+)\s+(\S+)\s+(\S+))?(?:\s+radius\s+(\S+))?'
                     r'|boss\s+(\d+)\s+"([^"]+)"(?:\s+on\s+(cast|aura|health)\s+(\d+))?|way\s+"([^"]+)")', head)
    if not m:
        raise _Bad(f"expected `{PHASE_USAGE}`")
    route = _keystone_route(g, m[1])
    if m[4] is not None:
        radius = _num(m[8], "radius") if m[8] else 0.0
        if m[8] and not 0 < radius < math.inf:
            raise _Bad("the radius is above 0 yards")
        pulls = tuple(int(x) for x in m[3].split(",") if x) if m[3] else ()
        point = tuple(_num(v, a) for v, a in zip(m.group(5, 6, 7), "xyz")) if m[5] else None
        return Phase(lineno, route, "gather", m[4], chain=int(m[2] or 0), pulls=pulls, point=point, radius=radius)
    if m[10] is not None:
        if m[11] == "health" and not 0 < int(m[12]) < 100:
            raise _Bad("the health share is 1 to 99 percent")
        return Phase(lineno, route, "boss_phase" if m[11] else "boss", m[10], entry=int(m[9]), on=m[11], value=int(m[12] or 0))
    return Phase(lineno, route, "way", m[13])


def gather_point(guide, phase):
    """Where the tank stops and fights a gather: the phase line's point, else the place of its chain's `stand` line; None without one."""
    if phase.point:
        return phase.point
    return next((s.point for s in guide.chain_stands if s.chain == phase.chain and any(s.point)), None)


def _check_phases(guide, path, problems):
    keystone = ROUTE_DIFFICULTIES["keystone"]
    bosses = {k.entry for k in guide.kills}
    for route in sorted({p.route for p in guide.phases}):
        of = _route_text(guide, route)
        mine = [p for p in guide.phases if p.route == route]
        pulls = {r.number: set(r.spawns) for r in guide.routes if r.difficulty == keystone and r.route == route}
        spawns = set().union(*pulls.values()) if pulls else set()
        chains = {p.chain: p for p in guide.pulls if p.route == route}
        names, gathered, fought = set(), set(), set()
        for i, p in enumerate(mine):
            key = (p.entry if p.kind == "boss_phase" else 0, p.name)
            if key in names:
                problems.add(path, p.line, f"phase {p.name!r} is already named for {of}")
            names.add(key)
            if p.kind == "way" and not i:
                problems.add(path, p.line, f"way {p.name!r} has no phase before it")
            if p.kind in ("boss", "boss_phase") and p.entry not in bosses:
                problems.add(path, p.line, f"boss {p.entry} has no `kill` line")
            if p.kind == "boss_phase" and p.entry not in fought:
                problems.add(path, p.line, f"phase {p.name!r} of boss {p.entry} stands before the boss's own `phase` line")
            if p.kind == "boss":
                fought.add(p.entry)
            if p.kind != "gather":
                continue
            if p.chain:
                if p.chain not in chains or not set(chains[p.chain].spawns) & spawns:
                    problems.add(path, p.line, f"phase {p.name!r} names no pull: {of} has no `pull {p.chain}` with a creature of its pulls")
                    continue
                if p.chain in gathered:
                    problems.add(path, p.line, f"chain {p.chain} is already named for {of}")
                gathered.add(p.chain)
            elif missing := [n for n in p.pulls if n not in pulls]:
                problems.add(path, p.line, f"phase {p.name!r} names no pull: {of} has no route pull {missing[0]}")
            if gather_point(guide, p) is None:
                problems.add(path, p.line, f"gather {p.name!r} has no stand point (`tank X Y Z`, or a `stand chain` line with one)")
        for chain, pull in chains.items():
            if chain not in gathered and set(pull.spawns) & spawns:
                problems.add(path, pull.line, f"pull {chain} of {of} is named by no `phase` line")


def _keystone_route(g, token):
    """The route id of `keystone` or `keystone/NAME`."""
    word, sep, name = token.partition("/")
    if word.lower() != "keystone":
        raise _Bad(f"expected `keystone` or `keystone/NAME`, got {token!r}")
    return _route_id(g, name if sep else None)


PASSAGE_USAGE = ("passage DIFFICULTY[/NAME] ID before PULL spawn SPAWN[,SPAWN...] way X Y Z way|jump X Y Z "
                 "[way|jump X Y Z ...] [calm SECONDS] [by walk | by conceal SPELL [turn SPELL at X Y Z] | by hold SPAWN | by lure SPAWN drop SPELL [guard SPELL] [at X Y Z] ...] | comment")


def _parse_passage(g, rest, lineno):
    head, comment = _split_label(rest)
    t = head.split()
    usage = f"expected `{PASSAGE_USAGE}`"
    if len(t) < 6 or t[2] != "before" or t[4] != "spawn":
        raise _Bad(usage)
    word, sep, name = t[0].partition("/")
    route = _route_id(g, name if sep else None)
    difficulty = ROUTE_DIFFICULTIES.get(word.lower()) or _uint(word, "difficulty (keystone, mythic, heroic, normal or a DifficultyID)")
    if route and difficulty != ROUTE_DIFFICULTIES["keystone"]:
        raise _Bad("a named route is a keystone route")
    number = _uint(t[1], "passage id")
    if number == 0:
        raise _Bad("a passage id starts at 1")
    before = _uint(t[3], "route pull number")
    if before == 0:
        raise _Bad("a passage comes before a route pull: its number starts at 1")
    i = 5
    while i < len(t) and t[i] not in ("way", "jump", "calm", "by"):
        i += 1
    spawn_text = "".join(t[5:i])
    if not spawn_text:
        raise _Bad("a passage names the spawns the party passes")
    spawns = [_uint(x, "spawn id", 0xFFFFFFFFFFFFFFFF) for x in spawn_text.split(",")]
    if len(set(spawns)) != len(spawns):
        raise _Bad("a spawn is listed twice in the passage")
    way = []
    while i < len(t) and t[i] in ("way", "jump"):
        if len(t) - i < 4:
            raise _Bad(f"`{t[i]}` needs X Y Z")
        way.append((*(_num(v, a) for v, a in zip(t[i + 1:i + 4], "xyz")), int(t[i] == "jump")))
        i += 4
    if len(way) < 2:
        raise _Bad("the way of a passage has at least two points")
    calm_s = 0
    if i < len(t) and t[i] == "calm":
        calm_s = _uint(t[i + 1], "calm seconds") if i + 1 < len(t) else 0
        if not calm_s:
            raise _Bad("`calm` needs the seconds left at the way's end")
        i += 2
    means = []
    while i < len(t):
        if t[i] != "by" or i + 1 >= len(t):
            raise _Bad(usage)
        kind, i = t[i + 1], i + 2
        spell, hold, turn_spell, turn = 0, 0, 0, (0.0, 0.0, 0.0)
        if kind not in ("walk", "conceal", "hold", "lure"):
            raise _Bad(f"unknown means {kind!r} (walk, conceal, hold, lure)")
        if kind == "conceal":
            spell = _uint(t[i], "conceal spell") if i < len(t) else 0
            if not spell:
                raise _Bad("`by conceal` needs the spell a member casts")
            i += 1
            if i < len(t) and t[i] == "turn":
                if len(t) - i < 6 or t[i + 2] != "at":
                    raise _Bad("expected `turn SPELL at X Y Z`")
                turn_spell = _uint(t[i + 1], "turn spell")
                if not turn_spell:
                    raise _Bad("`turn` needs a spell")
                turn = tuple(_num(v, a) for v, a in zip(t[i + 3:i + 6], ("turn x", "turn y", "turn z")))
                i += 6
        elif kind == "hold":
            hold = _uint(t[i], "hold spawn", 0xFFFFFFFFFFFFFFFF) if i < len(t) else 0
            if not hold:
                raise _Bad("`by hold` needs the spawn a member holds")
            if hold not in spawns:
                raise _Bad(f"hold spawn {hold} is not a spawn of the passage")
            i += 1
        elif kind == "lure":
            hold = _uint(t[i], "lure spawn", 0xFFFFFFFFFFFFFFFF) if i < len(t) else 0
            if hold not in spawns:
                raise _Bad(f"`by lure` needs a spawn of the passage, not {hold}")
            if len(t) - i < 3 or t[i + 1] != "drop":
                raise _Bad("expected `by lure SPAWN drop SPELL [guard SPELL] [at X Y Z]`")
            spell = _uint(t[i + 2], "drop spell")
            if not spell:
                raise _Bad("`drop` needs the spell that takes the member out of the creature's sight")
            i += 3
            if i < len(t) and t[i] == "guard":
                turn_spell = _uint(t[i + 1], "guard spell") if i + 1 < len(t) else 0
                if not turn_spell:
                    raise _Bad("`guard` needs a spell")
                i += 2
            if i < len(t) and t[i] == "at":
                if len(t) - i < 4:
                    raise _Bad("`at` needs X Y Z")
                turn = tuple(_num(v, a) for v, a in zip(t[i + 1:i + 4], ("lure x", "lure y", "lure z")))
                i += 4
        means.append((kind, spell, hold, turn_spell, turn))
    for other in g.passages:
        if (other.difficulty, other.route, other.id) == (difficulty, route, number):
            raise _Bad(f"passage {number} of the route is already given on line {other.line}")
    return Passage(lineno, difficulty, route, number, before, spawns, way, means, comment, calm_s)


# ---------------------------------------------------------------------------
# Encounter blocks
# ---------------------------------------------------------------------------

def _open_encounter(g, rest, lineno):
    head, label = _split_label(rest)
    t = head.split()
    _want(t, 1, "encounter DUNGEON_ENCOUNTER_ID | name")
    enc = Encounter(lineno, _int(t[0], "DungeonEncounter id"), label, ordinal=len(g.encounters))
    if enc.id <= 0:
        raise _Bad("the DungeonEncounter id must be positive")
    g.encounters.append(enc)
    return enc


def _uint(token, what, hi=0xFFFFFFFF):
    v = _int(token, what)
    if v < 0 or v > hi:
        raise _Bad(f"{what} must be 0..{hi}, got {v}")
    return v


def _yards(token, what):
    v = _num(token, what)
    if v < 0:
        raise _Bad(f"{what} must not be negative, got {v}")
    return v


def _angle(token, what):
    """`Ndeg` or `Nrad` -> radians; the unit is required."""
    if token.endswith("deg"):
        import math
        return math.radians(_num(token[:-3], what))
    if token.endswith("rad"):
        return _num(token[:-3], what)
    raise _Bad(f"{what} needs its unit: `{token}deg` or `{token}rad`")


def _pairs(tokens, keys, usage):
    """`key value key value ...` -> {key: value-token}; unknown or repeated keys refuse."""
    if len(tokens) % 2:
        raise _Bad(f"expected `{usage}`")
    out = {}
    for k, v in zip(tokens[0::2], tokens[1::2]):
        if k not in keys:
            raise _Bad(f"unknown field {k!r} (one of {', '.join(keys)})")
        if k in out:
            raise _Bad(f"field {k!r} is given twice")
        out[k] = v
    return out


def _parse_encounter_line(enc, word, rest):
    head, comment = _split_label(rest)
    t = head.split()
    if word not in ENCOUNTER_WORDS:
        raise _Bad(f"unknown encounter line {word!r} ({', '.join(ENCOUNTER_WORDS)}, end)")
    if word in SINGLE_WORDS and getattr(enc, word) is not None:
        raise _Bad(f"`{word}` is already given on line {getattr(enc, word)[0]} (one per encounter)")
    line = _LINE[0]
    if word in UNIT_KINDS:
        _want(t, 1, f"{word} CREATURE_ENTRY | name")
        entry = _uint(t[0], "creature entry")
        units = enc.units.setdefault(word, [])
        if any(u[1] == entry for u in units):
            raise _Bad(f"{word} {entry} is listed twice")
        units.append((line, entry, comment))
    elif word == "shield":
        _want(t, 1, "shield AURA_SPELL | name")
        enc.shield = (line, _uint(t[0], "aura spell"), comment)
    elif word == "soak":
        usage = "soak CASTER_ENTRY SPELL radius R soakers N [prefer_low AURA] [at_caster|areatrigger] | name"
        flags = []
        while t and t[-1] in ("at_caster", "areatrigger"):
            if t[-1] in flags:
                raise _Bad(f"`{t[-1]}` is given twice")
            flags.append(t[-1])
            t = t[:-1]
        if len(flags) > 1:
            raise _Bad("a soak is `at_caster` or `areatrigger`, not both")
        if len(t) < 2:
            raise _Bad(f"expected `{usage}`")
        f = _pairs(t[2:], ("radius", "soakers", "prefer_low"), usage)
        if not {"radius", "soakers"} <= set(f):
            raise _Bad(f"expected `{usage}`")
        soakers = _uint(f["soakers"], "soakers", 40)
        if not soakers:
            raise _Bad("soakers must be at least 1")
        prefer_low = _uint(f["prefer_low"], "prefer_low aura") if "prefer_low" in f else 0
        if "prefer_low" in f and not prefer_low:
            raise _Bad("prefer_low needs an aura spell id")
        enc.soaks.append((line, _uint(t[0], "caster entry"), _uint(t[1], "cast spell"), _yards(f["radius"], "radius"),
                          soakers, "at_caster" in flags, comment, "areatrigger" in flags, prefer_low))
    elif word == "tank_swap":
        usage = "tank_swap AURA stacks N [hold SPELL[,SPELL]] [per_boss] [close YD] | name"
        if len(t) < 1:
            raise _Bad(f"expected `{usage}`")
        per_boss = "per_boss" in t[1:]
        f = _pairs([x for x in t[1:] if x != "per_boss"], ("stacks", "hold", "close"), usage)
        if "stacks" not in f:
            raise _Bad(f"expected `{usage}`")
        stacks = _uint(f["stacks"], "stacks", 255)
        if not stacks:
            raise _Bad("stacks must be at least 1")
        holds = [_uint(x, "hold spell") for x in f["hold"].split(",")] if "hold" in f else []
        close = _yards(f["close"], "close") if "close" in f else 0.0
        enc.tank_swap = (line, _uint(t[0], "aura spell"), stacks, holds, comment, per_boss, close)
    elif word == "no_go":
        _want(t, 1, "no_go RADIUS | name")
        radius = _yards(t[0], "no_go radius")
        if radius <= 0:
            raise _Bad("no_go radius must be positive")
        enc.no_go = (line, radius, comment)
    elif word == "arena":
        usage = "arena X Y radius YD | name"
        if len(t) != 4 or t[2] != "radius":
            raise _Bad(f"expected `{usage}`")
        radius = _yards(t[3], "arena radius")
        if radius <= 0:
            raise _Bad("arena radius must be positive")
        enc.arena = (line, _num(t[0], "arena x"), _num(t[1], "arena y"), radius, comment)
    elif word == "stand" and t and t[0] == "between":
        usage = "stand between BOSS_ENTRY BOSS_ENTRY gap YD | name"
        if enc.stand_pair is not None:
            raise _Bad(f"`stand between` is already given on line {enc.stand_pair[0]} (one per encounter)")
        if len(t) != 5 or t[3] != "gap":
            raise _Bad(f"expected `{usage}`")
        a, b = _uint(t[1], "boss entry"), _uint(t[2], "boss entry")
        if a == b:
            raise _Bad("`stand between` names two different bosses")
        enc.stand_pair = (line, a, b, _yards(t[4], "gap"), comment)
    elif word == "stand":
        usage = "stand boss YD bearing ANGLE ranged YD healer YD ranged_arc ANGLE healer_arc ANGLE"
        f = _pairs(t, STAND_KEYS, usage)
        if "boss" not in f or "bearing" not in f:
            raise _Bad("a stand needs at least `boss YD bearing ANGLE`")
        enc.stand = (line, {k: (_angle(v, k) if k in STAND_ANGLES else _yards(v, k)) for k, v in f.items()}, comment)
    elif word == "carried":
        usage = "carried AURA min YD dispel_min YD dispel_clear YD [burst SPELL burst_delay_ms MS] [dispel_wait_left_ms MS]"
        if len(t) < 1:
            raise _Bad(f"expected `{usage}`")
        f = _pairs(t[1:], CARRIED_KEYS, usage)
        if ("burst" in f) != ("burst_delay_ms" in f):
            raise _Bad("`burst` and `burst_delay_ms` go together")
        enc.carried = (line, _uint(t[0], "aura spell"),
                       {k: (_uint(v, k) if k in CARRIED_INTS else _yards(v, k)) for k, v in f.items()}, comment)
    elif word == "walk_out":
        _want(t, 4, "walk_out CASTER_ENTRY SPELL yards YD | name")
        if t[2] != "yards":
            raise _Bad("expected `walk_out CASTER_ENTRY SPELL yards YD | name`")
        enc.walk_outs.append((line, _uint(t[0], "caster entry"), _uint(t[1], "cast spell"), _yards(t[3], "yards"), comment))
    elif word == "raid_cooldown":
        usage = "raid_cooldown SPELL from MS to MS | name"
        _want(t, 5, usage)
        f = _pairs(t[1:], ("from", "to"), usage)
        lo, hi = _uint(f["from"], "from"), _uint(f["to"], "to")
        if hi < lo:
            raise _Bad(f"the window ends ({hi} ms) before it starts ({lo} ms)")
        enc.raid_cooldowns.append((line, _uint(t[0], "cast spell"), lo, hi, comment))
    elif word == "cover":
        usage = "cover COVER_ENTRY from CASTER_ENTRY during SPELL stand YD [tank YD] arc ANGLE | name"
        if len(t) < 5 or t[1] != "from" or t[3] != "during":
            raise _Bad(f"expected `{usage}`")
        f = _pairs(t[5:], ("stand", "tank", "arc"), usage)
        if "stand" not in f or "arc" not in f:
            raise _Bad(f"expected `{usage}`: a cover names the members' stand and arc")
        stand = _num(f["stand"], "stand")
        tank = _num(f["tank"], "tank") if "tank" in f else stand
        arc = _angle(f["arc"], "arc")
        if not 0.0 < arc < 1.5707963:
            raise _Bad("arc is the half arc each side of the line behind the cover: above 0, below 90deg")
        if not (-5.0 < stand and stand != 0.0 and -5.0 < tank and tank != 0.0):
            raise _Bad("stand and tank are yards behind the cover, or before it when negative: above -5, not 0")
        enc.covers.append((line, _uint(t[0], "cover entry"), _uint(t[2], "caster entry"), _uint(t[4], "cast spell"), stand, tank,
                           arc, comment))
    elif word == "tanks":
        _want(t, 1, "tanks ASSIGN | name")
        if t[0] not in TANK_ASSIGNS:
            raise _Bad(f"unknown tank assignment {t[0]!r} (one of {', '.join(TANK_ASSIGNS)})")
        enc.tanks = (line, t[0], comment)
    elif word == "tank_soak":
        usage = "tank_soak CASTER_ENTRY SPELL [share F] [gap MS] | name"
        if len(t) < 2:
            raise _Bad(f"expected `{usage}`")
        f = _pairs(t[2:], ("share", "gap"), usage)
        share = _num(f["share"], "share") if "share" in f else 0.5
        if not 0.0 < share <= 1.0:
            raise _Bad("share is the part of the impact's radius the tank stands within: above 0, at most 1")
        gap = _uint(f["gap"], "gap") if "gap" in f else 2500
        enc.tank_soaks.append((line, _uint(t[0], "caster entry"), _uint(t[1], "cast spell"), share, gap, comment))
    elif word == "still_home":
        _want(t, 1, "still_home BOSS_ENTRY | name")
        entry = _uint(t[0], "boss entry")
        if any(r[1] == entry for r in enc.still_homes):
            raise _Bad(f"still_home {entry} is listed twice")
        enc.still_homes.append((line, entry, comment))
    elif word == "tank_at":
        usage = "tank_at BOSS_ENTRY X Y from PCT to PCT [before CAST_SPELL lead MS] | name"
        if len(t) < 3:
            raise _Bad(f"expected `{usage}`")
        f = _pairs(t[3:], ("from", "to", "before", "lead"), usage)
        if "from" not in f or "to" not in f or ("before" in f) != ("lead" in f):
            raise _Bad(f"expected `{usage}`")
        hi, lo = _num(f["from"], "from"), _num(f["to"], "to")
        if not 0.0 <= lo < hi <= 100.0:
            raise _Bad("the health band is `from` above `to`, both within 0-100")
        entry = _uint(t[0], "boss entry")
        spell = _uint(f["before"], "cast spell") if "before" in f else 0
        if "before" in f and not spell:
            raise _Bad("`before` needs a cast spell id")
        lead = _uint(f["lead"], "lead") if "lead" in f else 0
        for r in enc.tank_ats:
            if r[1] != entry or lo >= r[4] or r[5] >= hi:
                continue
            if not r[6]:
                raise _Bad(f"tank_at {entry}: line {r[0]} already holds the band {_fexact(hi)}-{_fexact(lo)}" if spell else
                           f"tank_at {entry}: the band {_fexact(hi)}-{_fexact(lo)} overlaps the band of line {r[0]}")
            if r[6] == spell and r[2:4] == (_num(t[1], "x"), _num(t[2], "y")):
                raise _Bad(f"tank_at {entry}: `before {spell}` is listed twice for one health band and place (line {r[0]})")
        enc.tank_ats.append((line, entry, _num(t[1], "x"), _num(t[2], "y"), hi, lo, spell, lead, comment))
    elif word == "hazard":
        usage = "hazard TRIGGER_SPELL KIND AREA_SPELL [area_yd YD] [gather ENTRY] [drop_edge] | comment"
        drop_edge = bool(t) and t[-1] == "drop_edge"
        if drop_edge:
            t = t[:-1]
        if len(t) < 3:
            raise _Bad(f"expected `{usage}`")
        if t[1] not in HAZARD_KINDS:
            raise _Bad(f"unknown hazard kind {t[1]!r} (one of {', '.join(HAZARD_KINDS)})")
        if drop_edge and t[1] != "aura":
            raise _Bad("`drop_edge` is for an `aura` hazard: the bearer carries the aura's area to the floor's edge")
        f = _pairs(t[3:], ("area_yd", "gather"), usage)
        trigger = _uint(t[0], "trigger spell")
        if any(r[1] == trigger for r in enc.hazards):
            raise _Bad(f"hazard {trigger} is listed twice")
        enc.hazards.append((line, trigger, t[1], _uint(t[2], "area spell"),
                            _yards(f["area_yd"], "area_yd") if "area_yd" in f else 0.0,
                            _uint(f["gather"], "gather entry") if "gather" in f else 0, comment,
                            drop_edge))
    elif word == "swim":
        usage = "swim X Y Z to X Y Z radius R | comment"
        if len(t) != 9 or t[3] != "to" or t[7] != "radius":
            raise _Bad(f"expected `{usage}`")
        src = tuple(_num(v, "from") for v in t[0:3])
        dst = tuple(_num(v, "to") for v in t[4:7])
        if src == dst:
            raise _Bad("a swim link's two mouths are the same point")
        enc.swims.append((line, src, dst, _yards(t[8], "radius"), comment))
    elif word == "tactic":
        usage = "tactic VERB TARGET roles ROLE[,ROLE] [if CONDITION[,CONDITION]] [gap MS] | comment"
        if len(t) < 2:
            raise _Bad(f"expected `{usage}`")
        verb, target = t[0], t[1]
        if verb not in TACTIC_VERBS:
            raise _Bad(f"unknown tactic verb {verb!r} (one of {', '.join(TACTIC_VERBS)})")
        if target not in TACTIC_TARGETS:
            raise _Bad(f"unknown tactic target selector {target!r} (one of {', '.join(TACTIC_TARGETS)})")
        f = _pairs(t[2:], ("roles", "if", "gap"), usage)
        if "roles" not in f:
            raise _Bad(f"expected `{usage}`: a tactic names the roles that answer it")
        roles = f["roles"].split(",")
        for r in roles:
            if r not in TACTIC_ROLES:
                raise _Bad(f"unknown role {r!r} (one of {', '.join(TACTIC_ROLES)})")
        conds = f["if"].split(",") if "if" in f else []
        for c in conds:
            if c not in TACTIC_CONDITIONS:
                raise _Bad(f"unknown tactic condition {c!r} (one of {', '.join(TACTIC_CONDITIONS)})")
        gap = _uint(f["gap"], "gap") if "gap" in f else 0
        enc.tactics.append((line, verb, target, roles, conds, gap, comment))


# The line number `_parse_encounter_line` records (set by `parse_text` before each call).
_LINE = [0]


def _close_encounter(enc, path, problems):
    """The checks of a whole block: what one line cannot see."""
    if not enc.units.get("boss"):
        problems.add(path, enc.line, f"encounter {enc.id} has no `boss` line")
    if enc.stand is not None and enc.no_go is None:
        problems.add(path, enc.stand[0], "a `stand` is measured from the no-go disk's centre: the encounter needs `no_go`")
    if enc.carried is not None and enc.no_go is None and any(
            enc.carried[2].get(k) for k in ("min", "dispel_min", "dispel_clear")):
        problems.add(path, enc.carried[0], "the carried aura's distances are from the no-go disk's centre: the encounter "
                                           "needs `no_go`")
    bosses = {u[1] for u in enc.units.get("boss", [])}
    lane_lines = [(r[0], "tank_soak") for r in enc.tank_soaks] + [(r[0], "still_home") for r in enc.still_homes] \
        + [(r[0], "tank_at") for r in enc.tank_ats]
    if enc.tank_swap is not None and (enc.tank_swap[5] or enc.tank_swap[6]):
        lane_lines.append((enc.tank_swap[0], "tank_swap per_boss/close"))
    if enc.tanks is None:
        for line, what in lane_lines:
            problems.add(path, line, f"`{what}` is carried out by the controller's tank lane: the encounter needs `tanks`")
    else:
        for rule, what in ((enc.carried, "carried"), (enc.walk_outs[0] if enc.walk_outs else None, "walk_out")):
            if rule is not None:
                problems.add(path, enc.tanks[0], f"the tank lane takes no `{what}` taunt: `tanks` and `{what}` do not go "
                                                 "together")
    for line, _cover, caster, *_rest in enc.covers:
        if caster not in bosses:
            problems.add(path, line, f"cover caster {caster} is not a `boss` of the encounter")
    for line, caster, *_rest in enc.tank_soaks:
        if caster not in bosses:
            problems.add(path, line, f"tank_soak caster {caster} is not a `boss` of the encounter (the soak goes to its tank)")
    for line, entry, _c in enc.still_homes:
        if entry not in bosses:
            problems.add(path, line, f"still_home {entry} is not a `boss` of the encounter")
    for line, entry, *_rest in enc.tank_ats:
        if entry not in bosses:
            problems.add(path, line, f"tank_at {entry} is not a `boss` of the encounter")
    if enc.stand_pair is not None:
        for entry in enc.stand_pair[1:3]:
            if entry not in bosses:
                problems.add(path, enc.stand_pair[0], f"stand between {entry}: not a `boss` of the encounter")
    for line, verb, target, *_rest in enc.tactics:
        if target in SPREAD_TARGETS and not enc.units.get("spread"):
            problems.add(path, line, f"tactic target {target} picks among the encounter's walking adds: it needs a "
                                     "`spread` line")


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

    def creature_spawn_entries(self, map_id, spawn_ids):
        """spawn id (creature.guid) -> creature entry, of the spawns on the map."""
        if not spawn_ids:
            return {}
        rows = self.q("SELECT guid, id FROM creature WHERE map = %d AND guid IN (%s)"
                      % (map_id, ",".join(map(str, sorted(spawn_ids)))))
        return {int(r[0]): int(r[1]) for r in rows}

    def creature_spots(self, map_id, spawn_ids):
        """spawn id (creature.guid) -> (entry, x, y, z), of the spawns on the map; every spawn a keystone run has when `spawn_ids` is None."""
        if spawn_ids is not None and not spawn_ids:
            return {}
        which = "FIND_IN_SET('8', spawnDifficulties)" if spawn_ids is None else "guid IN (%s)" % ",".join(map(str, sorted(spawn_ids)))
        rows = self.q("SELECT guid, id, position_x, position_y, position_z FROM creature WHERE map = %d AND %s ORDER BY guid" % (map_id, which))
        return {int(r[0]): (int(r[1]), float(r[2]), float(r[3]), float(r[4])) for r in rows}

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
    out += [(b.line, b.type, b.entry, None, None) for b in guide.boons]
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
    have = world.creature_spawn_entries(guide.map_id, {sp for p in guide.pulls for sp in p.spawns})
    guide.pull_entries = have
    for p in guide.pulls:
        for sp in p.spawns:
            if sp not in have:
                problems.add(path, p.line, f"pull spawn {sp} is not a creature spawn on map {guide.map_id}")
    first = {e for _l, e, _c in guide.kill_first}
    known = world.creature_names(first) if first else {}
    for line, entry, _c in guide.kill_first:
        if entry not in known:
            problems.add(path, line, f"kill_first entry {entry} is not in world.creature_template")
    named = {e for _l, e, _c in guide.focus}
    known = world.creature_names(named) if named else {}
    for line, entry, _c in guide.focus:
        if entry not in known:
            problems.add(path, line, f"focus entry {entry} is not in world.creature_template")
        if entry in first:
            problems.add(path, line, f"focus entry {entry} is a kill_first entry, which is struck before it")
    carried = {e for _l, _b, e, _c in guide.carry_kills}
    known = world.creature_names(carried) if carried else {}
    for line, _boss, entry, _c in guide.carry_kills:
        if entry not in known:
            problems.add(path, line, f"carry_kill entry {entry} is not in world.creature_template")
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
    vocabulary and boss rule: the nearest spawn of the entry to the kill's point); a raid's wing guides in file order."""
    rows = []
    if entrance:
        rows.append((entrance[0], entrance[1], entrance[2], BOSS_RADIUS, "", "entrance"))
    for body in _bodies(guide):
        for k in body.kills:
            s = kill_spawn(k, spawns)
            if s:
                rows.append((s[0], s[1], s[2], k.radius or BOSS_RADIUS, (k.label or names.get(k.entry) or "")[:96],
                             "boss"))
    return [(i, *row) for i, row in enumerate(rows)]


def _bodies(guide):
    """The guides a file compiles to: a dungeon file itself, a raid file its raid finder wing guides."""
    return guide.wings if guide.kind == "raid" else [guide]


# `bot_dungeon_guide.lfg_dungeon_id`: the raid finder wing (LFGDungeons id) a guide is for, 0 for the map's own guide.
# Added only when missing, so the migration re-runs.
WING_COLUMN_SQL = (
    "SET @c := (SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
    "AND TABLE_NAME = 'bot_dungeon_guide' AND COLUMN_NAME = 'lfg_dungeon_id');\n"
    "SET @s := IF(@c = 0, 'ALTER TABLE `bot_dungeon_guide` ADD COLUMN `lfg_dungeon_id` int unsigned NOT NULL DEFAULT 0 "
    "COMMENT ''the raid finder wing (LFGDungeons id) of the guide, 0 for the map guide'' AFTER `instance_map`', "
    "'DO 0');\n"
    "PREPARE stmt FROM @s;\nEXECUTE stmt;\nDEALLOCATE PREPARE stmt;\n")


# `bot_dungeon_kill_first`: the trash the damage dealers switch to while it fights the party (BotInstanceController's target
# lane, BotAI::PlanTargetOrders).
KILL_FIRST_SQL = (
    "CREATE TABLE IF NOT EXISTS `bot_dungeon_kill_first` (\n"
    "  `map_id` INT UNSIGNED NOT NULL,\n"
    "  `idx` INT UNSIGNED NOT NULL COMMENT 'the priority: the lowest first',\n"
    "  `entry` INT UNSIGNED NOT NULL COMMENT 'the creature the damage dealers kill first while it fights the party',\n"
    "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
    "  PRIMARY KEY (`map_id`, `entry`)\n"
    ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bots: trash the damage dealers kill first (dungeon guide)';\n")

# `bot_dungeon_reflect`: the spells a Spell Reflection turns back (BotInstanceController::ReflectOf, the rotation gate `reflectable`).
REFLECT_SQL = (
    "CREATE TABLE IF NOT EXISTS `bot_dungeon_reflect` (\n"
    "  `map_id` INT UNSIGNED NOT NULL,\n"
    "  `spell` INT UNSIGNED NOT NULL COMMENT 'the enemy spell Spell Reflection turns back or deflects',\n"
    "  `kicked` TINYINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '1 = the party still interrupts it',\n"
    "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
    "  PRIMARY KEY (`map_id`, `spell`)\n"
    ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bots: the spells of a dungeon that can be reflected (dungeon guide)';\n")

# `bot_dungeon_focus`: the creatures of a pack the damage dealers stay on until they are dead (BotInstanceController::FocusRank,
# BotPriorityEnemy::Pick).
FOCUS_SQL = (
    "CREATE TABLE IF NOT EXISTS `bot_dungeon_focus` (\n"
    "  `map_id` INT UNSIGNED NOT NULL,\n"
    "  `idx` INT UNSIGNED NOT NULL COMMENT 'the priority: the lowest first',\n"
    "  `entry` INT UNSIGNED NOT NULL COMMENT 'the creature the damage dealers stay on until it is dead while it stands in the pack they fight',\n"
    "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
    "  PRIMARY KEY (`map_id`, `entry`)\n"
    ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bots: the creatures of a pack the damage dealers stay on (dungeon guide)';\n")

# `bot_dungeon_carry_kill`: the order the damage dealers kill the creatures carried into a boss's pull in
# (`route ... into BOSS`; BotInstanceController's target lane, BotAI::PlanTargetOrders).
CARRY_KILL_SQL = (
    "CREATE TABLE IF NOT EXISTS `bot_dungeon_carry_kill` (\n"
    "  `map_id` INT UNSIGNED NOT NULL,\n"
    "  `boss_entry` INT UNSIGNED NOT NULL COMMENT 'the boss the creatures are carried into',\n"
    "  `idx` INT UNSIGNED NOT NULL COMMENT 'the kill order: the lowest first',\n"
    "  `entry` INT UNSIGNED NOT NULL COMMENT 'a carried creature entry',\n"
    "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
    "  PRIMARY KEY (`map_id`, `boss_entry`, `entry`)\n"
    ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bots: the kill order of the creatures carried into a boss pull (dungeon guide)';\n")

# `bot_dungeon_lust`: the Mythic Keystone route pulls the party lusts on (BotRotationMgr::PlanLustOrders, its spawns
# from `bot_dungeon_route_pull`).
LUST_SQL = (
    "CREATE TABLE IF NOT EXISTS `bot_dungeon_lust` (\n"
    "  `map_id` INT UNSIGNED NOT NULL,\n"
    "  `difficulty_id` INT UNSIGNED NOT NULL DEFAULT 8 COMMENT 'the route''s DifficultyID; 8 = Mythic Keystone',\n"
    "  `pull` INT UNSIGNED NOT NULL COMMENT 'the route pull number the party lusts on',\n"
    "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
    "  PRIMARY KEY (`map_id`, `difficulty_id`, `pull`)\n"
    ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bots: the keystone route pulls a party lusts on (dungeon guide)';\n")

# `bot_dungeon_chain_stand`: where a chained pull's gather ends (BotPullApproachOrders::Advance, BotPullChainOrders::PartyWait).
CHAIN_STAND_SQL = (
    "CREATE TABLE IF NOT EXISTS `bot_dungeon_chain_stand` (\n"
    "  `map_id` INT UNSIGNED NOT NULL,\n"
    "  `chain` INT UNSIGNED NOT NULL COMMENT 'the pull chain',\n"
    "  `kind` TINYINT UNSIGNED NOT NULL COMMENT '1 party: the members wait at x,y,z and the puller brings the pack there; 2 tank: the members go with the puller to its last pack, and to x,y,z when they are set',\n"
    "  `x` FLOAT NOT NULL DEFAULT 0,\n"
    "  `y` FLOAT NOT NULL DEFAULT 0,\n"
    "  `z` FLOAT NOT NULL DEFAULT 0,\n"
    "  `tags` VARCHAR(255) NOT NULL DEFAULT '' COMMENT 'party: spawns (comma-separated) a member other than the tank tags and brings to the stand',\n"
    "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
    "  PRIMARY KEY (`map_id`, `chain`)\n"
    ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bots: the stand of a chained pull (dungeon guide)';\n")

# `bot_dungeon_boon`: an object a member uses for a party aura while a boss's step is current (BotBoonOrders::Plan).
BOON_SQL = (
    "CREATE TABLE IF NOT EXISTS `bot_dungeon_boon` (\n"
    "  `map_id` INT UNSIGNED NOT NULL,\n"
    "  `boss_entry` INT UNSIGNED NOT NULL COMMENT 'the kill step the use belongs to',\n"
    "  `use_type` ENUM('gameobject','creature') NOT NULL,\n"
    "  `use_entry` INT UNSIGNED NOT NULL,\n"
    "  `aura` INT UNSIGNED NOT NULL COMMENT 'the aura the use gives the party',\n"
    "  `refresh_s` INT UNSIGNED NOT NULL DEFAULT 0 COMMENT 'used while a member has under this many seconds of the aura (0: none of it)',\n"
    "  `form_spell` INT UNSIGNED NOT NULL DEFAULT 0 COMMENT 'a spell the user casts on itself first when no member meets the use''s conditions',\n"
    "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
    "  PRIMARY KEY (`map_id`, `boss_entry`, `use_type`, `use_entry`)\n"
    ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bots: objects a member uses for a party aura (dungeon guide)';\n")


# `bot_dungeon_pull_chain`: the spawns one chained pull gathers (BotPullChainOrders::PullChainSpawns).
PULL_CHAIN_SQL = (
    "CREATE TABLE IF NOT EXISTS `bot_dungeon_pull_chain` (\n"
    "  `map_id` INT UNSIGNED NOT NULL,\n"
    "  `chain` INT UNSIGNED NOT NULL,\n"
    "  `ordinal` INT UNSIGNED NOT NULL,\n"
    "  `spawn_id` BIGINT UNSIGNED NOT NULL,\n"
    "  `entry` INT UNSIGNED NOT NULL DEFAULT 0,\n"
    "  PRIMARY KEY (`map_id`, `chain`, `ordinal`),\n"
    "  UNIQUE KEY `spawn` (`map_id`, `spawn_id`)\n"
    ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bots: the spawns one chained pull gathers (dungeon guide)';\n")


# `bot_dungeon_route_pull`: the pull route of a map and difficulty (BotPullerOrders::PickRoutePull, RouteWalksPast).
ROUTE_PULL_SQL = (
    "CREATE TABLE IF NOT EXISTS `bot_dungeon_route_pull` (\n"
    "  `map_id` INT UNSIGNED NOT NULL,\n"
    "  `difficulty_id` INT UNSIGNED NOT NULL COMMENT 'DifficultyID; 8 = Mythic Keystone (the map''s challenge mode runs)',\n"
    "  `pull` INT UNSIGNED NOT NULL COMMENT 'route order',\n"
    "  `ordinal` INT UNSIGNED NOT NULL,\n"
    "  `spawn_id` BIGINT UNSIGNED NOT NULL,\n"
    "  `entry` INT UNSIGNED NOT NULL DEFAULT 0,\n"
    "  `boss_entry` INT UNSIGNED NOT NULL DEFAULT 0 COMMENT 'the guide kill the pull precedes, 0 = after the last',\n"
    "  PRIMARY KEY (`map_id`, `difficulty_id`, `pull`, `ordinal`),\n"
    "  UNIQUE KEY `spawn` (`map_id`, `difficulty_id`, `spawn_id`)\n"
    ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bots: the pull route of a dungeon difficulty (dungeon guide)';\n")
# The carry columns `into_boss`, `key_min`, `key_max` (`route ... into BOSS [keys MIN[-MAX]]`) are added by `route_sql`
# when missing, so the migration re-runs.


# The `route` column of the route, chain and lust tables: the id of the named route the row belongs to (0: the guide's own route).
_ROUTE_COLUMN = ("INT UNSIGNED NOT NULL DEFAULT 0 COMMENT ''the named route the row belongs to (bot_dungeon_route), "
                 "0 = the route with no name'' AFTER `%s`, DROP PRIMARY KEY, ADD PRIMARY KEY (%s)")
_SPAWN_KEY = ", DROP INDEX `spawn`, ADD UNIQUE KEY `spawn` (%s)"


def pull_chain_route_sql():
    return _add_column_sql("bot_dungeon_pull_chain", "route", _ROUTE_COLUMN % ("map_id", "`map_id`, `chain`, `ordinal`")
                           + _SPAWN_KEY % "`map_id`, `route`, `spawn_id`")


def lust_route_sql():
    return _add_column_sql("bot_dungeon_lust", "route", _ROUTE_COLUMN % ("difficulty_id", "`map_id`, `difficulty_id`, `route`, `pull`"))


def route_pull_route_sql():
    return _add_column_sql("bot_dungeon_route_pull", "route",
                           _ROUTE_COLUMN % ("difficulty_id", "`map_id`, `difficulty_id`, `route`, `pull`, `ordinal`")
                           + _SPAWN_KEY % "`map_id`, `difficulty_id`, `route`, `spawn_id`")


# `bot_dungeon_route`: a map's named keystone routes and whose parties follow them (BotInstanceController::LoadNamedRoutes).
NAMED_ROUTE_SQL = (
    "CREATE TABLE IF NOT EXISTS `bot_dungeon_route` (\n"
    "  `map_id` INT UNSIGNED NOT NULL,\n"
    "  `difficulty_id` INT UNSIGNED NOT NULL COMMENT 'DifficultyID; 8 = Mythic Keystone',\n"
    "  `route` INT UNSIGNED NOT NULL COMMENT 'the id in the route column of the route, chain and lust tables; from 1',\n"
    "  `name` VARCHAR(32) NOT NULL,\n"
    "  `tank_spec` INT UNSIGNED NOT NULL COMMENT 'the parties with a tank of this specialization (ChrSpecialization) follow it; 0 = only a party given it by name',\n"
    "  `seconds` INT UNSIGNED NOT NULL DEFAULT 0 COMMENT 'the projected time of the key on the route; the lowest of a specialization is followed',\n"
    "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
    "  PRIMARY KEY (`map_id`, `difficulty_id`, `route`),\n"
    "  UNIQUE KEY `name` (`map_id`, `difficulty_id`, `name`)\n"
    ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bots: the named keystone routes of a dungeon (dungeon guide)';\n")


def named_route_columns_sql():
    """A table made before a specialization could have more than one route."""
    return (_add_column_sql("bot_dungeon_route", "seconds", "INT UNSIGNED NOT NULL DEFAULT 0 COMMENT ''the projected time of the key on "
                            "the route; the lowest of a specialization is followed'' AFTER `tank_spec`")
            + "SET @c := (SELECT COUNT(*) FROM information_schema.STATISTICS WHERE TABLE_SCHEMA = DATABASE() "
              "AND TABLE_NAME = 'bot_dungeon_route' AND INDEX_NAME = 'tank_spec');\n"
              "SET @s := IF(@c > 0, 'ALTER TABLE `bot_dungeon_route` DROP INDEX `tank_spec`', 'DO 0');\n"
              "PREPARE stmt FROM @s;\nEXECUTE stmt;\nDEALLOCATE PREPARE stmt;\n")


def named_route_rows(guide):
    return [f"({guide.map_id}, {ROUTE_DIFFICULTIES['keystone']}, {r.id}, {q(r.name)}, {r.tank_spec}, {r.seconds}, {q(r.comment[:255])})"
            for r in guide.named_routes]


def route_bosses(body):
    """Each route pull's boss: the entry of the first `kill` line after it, 0 after the last."""
    for r in body.routes:
        r.boss = next((k.entry for k in sorted(body.kills, key=lambda k: k.line) if k.line > r.line), 0)


def check_routes_world(guides, world, problems):
    """Every route spawn a creature spawn of its guide's map; its entry goes in `pull_entries`."""
    for g in guides:
        for body in _bodies(g):
            if not body.routes:
                continue
            have = world.creature_spawn_entries(g.map_id, {sp for r in body.routes for sp in r.spawns})
            body.pull_entries = {**body.pull_entries, **have}
            for r in body.routes:
                for sp in r.spawns:
                    if sp not in have:
                        problems.add(g.path, r.line, f"route spawn {sp} is not a creature spawn on map {g.map_id}")
            passed = world.creature_spawn_entries(g.map_id, {sp for p in body.passages for sp in p.spawns})
            for p in body.passages:
                for sp in p.spawns:
                    if sp not in passed:
                        problems.add(g.path, p.line, f"passage spawn {sp} is not a creature spawn on map {g.map_id}")


def route_sql(guides):
    """`bot_dungeon_route_pull` holds only guide rows: every row is deleted and each guide's route inserted again."""
    out = [ROUTE_PULL_SQL,
           _add_column_sql("bot_dungeon_route_pull", "into_boss", "INT UNSIGNED NOT NULL DEFAULT 0 COMMENT "
                           "''the boss pull the route pull is carried into (route ... into), 0 = fought where it is pulled''"),
           _add_column_sql("bot_dungeon_route_pull", "key_min", "INT UNSIGNED NOT NULL DEFAULT 0 COMMENT "
                           "''the lowest keystone level the carry holds at, 0 = every level''"),
           _add_column_sql("bot_dungeon_route_pull", "key_max", "INT UNSIGNED NOT NULL DEFAULT 0 COMMENT "
                           "''the highest keystone level the carry holds at, 0 = no upper bound''"),
           route_pull_route_sql(), NAMED_ROUTE_SQL, named_route_columns_sql(),
           "DELETE FROM `bot_dungeon_route`;\nDELETE FROM `bot_dungeon_route_pull`;\n"]
    rows = []
    for g in guides:
        for body in _bodies(g):
            route_bosses(body)
            rows += [f"({g.map_id}, {r.difficulty}, {r.number}, {n}, {sp}, {body.pull_entries.get(sp, 0)}, {r.boss}, "
                     f"{r.into}, {r.key_min}, {r.key_max}, {r.route})"
                     for r in body.routes for n, sp in enumerate(r.spawns)]
    if rows:
        out.append("INSERT INTO `bot_dungeon_route_pull` (`map_id`, `difficulty_id`, `pull`, `ordinal`, `spawn_id`, `entry`, "
                   "`boss_entry`, `into_boss`, `key_min`, `key_max`, `route`) VALUES\n" + ",\n".join(rows) + ";\n")
    named = [row for g in guides for row in named_route_rows(g)]
    if named:
        out.append("INSERT INTO `bot_dungeon_route` (`map_id`, `difficulty_id`, `route`, `name`, `tank_spec`, `seconds`, `comment`) VALUES\n"
                   + ",\n".join(named) + ";\n")
    return "".join(out)


# The passage tables (BotPassageOrders::LoadTable).
_PASSAGE_KEY = ("  `map_id` INT UNSIGNED NOT NULL,\n"
                "  `difficulty_id` INT UNSIGNED NOT NULL COMMENT 'DifficultyID; 8 = Mythic Keystone',\n"
                "  `route` INT UNSIGNED NOT NULL DEFAULT 0 COMMENT 'the named route (bot_dungeon_route), 0 = the route with no name',\n"
                "  `passage` INT UNSIGNED NOT NULL,\n")
PASSAGE_TABLES = (
    ("bot_dungeon_passage",
     "  `before_pull` INT UNSIGNED NOT NULL COMMENT 'the route pull the passage leads to',\n"
     "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
     "  PRIMARY KEY (`map_id`, `difficulty_id`, `route`, `passage`)\n",
     "Bots: the passages of a keystone route (dungeon guide)"),
    ("bot_dungeon_passage_point",
     "  `ordinal` INT UNSIGNED NOT NULL COMMENT 'the first point is where the party gathers, the last where the passage ends',\n"
     "  `x` FLOAT NOT NULL,\n"
     "  `y` FLOAT NOT NULL,\n"
     "  `z` FLOAT NOT NULL,\n"
     "  `jump` TINYINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '1 = reached by a jump from the point before it',\n"
     "  PRIMARY KEY (`map_id`, `difficulty_id`, `route`, `passage`, `ordinal`)\n",
     "Bots: the way of a passage"),
    ("bot_dungeon_passage_spawn",
     "  `spawn_id` BIGINT UNSIGNED NOT NULL,\n"
     "  PRIMARY KEY (`map_id`, `difficulty_id`, `route`, `passage`, `spawn_id`)\n",
     "Bots: the creatures a passage leads past"),
    ("bot_dungeon_passage_means",
     "  `ordinal` INT UNSIGNED NOT NULL COMMENT 'the order the means are tried in',\n"
     "  `means` ENUM('walk','conceal','hold','lure') NOT NULL COMMENT 'walk = the way is clear of every creature; conceal = a member casts spell_id over the party; hold = a member holds hold_spawn under a crowd control; lure = hold_spawn notices a member, which casts spell_id when the others are past, turn_spell guards it',\n"
     "  `spell_id` INT UNSIGNED NOT NULL DEFAULT 0,\n"
     "  `hold_spawn` BIGINT UNSIGNED NOT NULL DEFAULT 0,\n"
     "  PRIMARY KEY (`map_id`, `difficulty_id`, `route`, `passage`, `ordinal`)\n",
     "Bots: the means of a passage in order of preference"),
)
# Added when missing, so the migration re-runs on a table created without them.
PASSAGE_MEANS_COLUMNS = (
    ("turn_spell", "INT UNSIGNED NOT NULL DEFAULT 0 COMMENT ''cast on the walk by the concealing member at turn_x, turn_y, "
                   "turn_z, 0 = none''"),
    ("turn_x", "FLOAT NOT NULL DEFAULT 0"),
    ("turn_y", "FLOAT NOT NULL DEFAULT 0"),
    ("turn_z", "FLOAT NOT NULL DEFAULT 0"),
)
PASSAGE_CALM_COLUMN = ("calm_s", "INT UNSIGNED NOT NULL DEFAULT 0 COMMENT ''the seconds without the dungeon hazard left where the way ends, "
                                 "0 = the walk to the nearest shelter''")


def passage_sql(guides):
    """The passage tables hold only guide rows: every row is deleted and each guide's passages inserted again."""
    out = [f"CREATE TABLE IF NOT EXISTS `{t}` (\n{_PASSAGE_KEY}{body}) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='{c}';\n"
           for t, body, c in PASSAGE_TABLES]
    out += [_add_column_sql("bot_dungeon_passage_means", c, d) for c, d in PASSAGE_MEANS_COLUMNS]
    out.append(_add_column_sql("bot_dungeon_passage", *PASSAGE_CALM_COLUMN))
    out.append("ALTER TABLE `bot_dungeon_passage_means` MODIFY COLUMN `means` ENUM('walk','conceal','hold','lure') NOT NULL COMMENT 'walk = the way is clear of every creature; conceal = a member casts spell_id over the party; hold = a member holds hold_spawn under a crowd control; lure = hold_spawn notices a member, which casts spell_id when the others are past, turn_spell guards it';\n")
    out += [f"DELETE FROM `{t}`;\n" for t, _body, _c in PASSAGE_TABLES]
    passages, points, spawns, means = [], [], [], []
    for g in guides:
        for body in _bodies(g):
            for p in body.passages:
                key = f"{g.map_id}, {p.difficulty}, {p.route}, {p.id}"
                passages.append(f"({key}, {p.before_pull}, {q(p.comment[:255])}, {p.calm_s})")
                points += [f"({key}, {n}, {fnum(x)}, {fnum(y)}, {fnum(z)}, {jump})" for n, (x, y, z, jump) in enumerate(p.way)]
                spawns += [f"({key}, {sp})" for sp in p.spawns]
                means += [f"({key}, {n}, {q(kind)}, {spell}, {hold}, {turn_spell}, {', '.join(map(fnum, turn))})"
                          for n, (kind, spell, hold, turn_spell, turn) in enumerate(p.means)]
    for table, columns, rows in (
            ("bot_dungeon_passage", "`before_pull`, `comment`, `calm_s`", passages),
            ("bot_dungeon_passage_point", "`ordinal`, `x`, `y`, `z`, `jump`", points),
            ("bot_dungeon_passage_spawn", "`spawn_id`", spawns),
            ("bot_dungeon_passage_means", "`ordinal`, `means`, `spell_id`, `hold_spawn`, `turn_spell`, `turn_x`, `turn_y`, "
                                          "`turn_z`", means)):
        if rows:
            out.append(f"INSERT INTO `{table}` (`map_id`, `difficulty_id`, `route`, `passage`, {columns}) VALUES\n"
                       + ",\n".join(rows) + ";\n")
    return "".join(out)


def corridor_sql(guides):
    """The rows of `bot_dungeon_corridor` and `bot_dungeon_avoid` (their definitions are in the bots_1_schema files)."""
    out = []
    for g in guides:
        out += [f"-- {g.name} (map {g.map_id}): {_repo_rel(g.path)}\n",
                f"DELETE FROM `bot_dungeon_corridor` WHERE `map_id` = {g.map_id};\n", f"DELETE FROM `bot_dungeon_avoid` WHERE `map_id` = {g.map_id};\n"]
        order = {k: n for n, k in enumerate(CORRIDOR_KINDS)}
        points = [f"({g.map_id}, {c.route}, {c.pull}, {q(c.kind)}, {c.idx}, {', '.join(map(fnum, c.point))}, {fnum(c.half_width)})"
                  for c in sorted(g.corridor, key=lambda c: (c.route, c.pull, order[c.kind], c.idx))]
        packs = [f"({g.map_id}, {route}, {sp}, {fnum(keep)})" for route, sp, keep in sorted((a.route, sp, a.keep) for a in g.avoids for sp in a.spawns)]
        if points:
            out.append("INSERT INTO `bot_dungeon_corridor` (`map_id`, `route_id`, `pull`, `kind`, `idx`, `x`, `y`, `z`, `half_width`) VALUES\n"
                       + ",\n".join(points) + ";\n")
        if packs:
            out.append("INSERT INTO `bot_dungeon_avoid` (`map_id`, `route_id`, `spawn_id`, `keep_yd`) VALUES\n" + ",\n".join(packs) + ";\n")
    return "-- Generated by tools/dungeon-guide/compile_dungeon_guide.py --corridor. Do not edit: edit the guide's corridor and avoid lines.\n" + "".join(out)


def burst_windows(guide, word="burst"):
    """{(route, anchor, anchor id, seconds): [Burst]} in the order of the windows' first lines, the order they are numbered in."""
    out = {}
    for b in window_lines(guide, word):
        out.setdefault((b.route, b.anchor, b.anchor_id, b.anchor_s), []).append(b)
    return out


def burst_sql(guides, word="burst"):
    """The rows of `bot_dungeon_burst` or `bot_dungeon_guard` (their definitions are in the bots_1_schema files); `window` counts
    from 1 per route."""
    out, table, words = [], f"bot_dungeon_{word}", WINDOW_ACTIONS[word]
    for g in guides:
        out += [f"-- {g.name} (map {g.map_id}): {_repo_rel(g.path)}\n",
                f"DELETE FROM `{table}` WHERE `map_id` = {g.map_id};\n"]
        rows, numbers = [], {}
        for (route, anchor, anchor_id, anchor_s), lines in burst_windows(g, word).items():
            window = numbers[route] = numbers.get(route, 0) + 1
            for b in lines:
                seconds = fnum(anchor_s) if word == "burst" else round(anchor_s * 1000)
                rows += [f"({g.map_id}, {route}, {window}, {WINDOW_ANCHORS[anchor]}, {anchor_id}, {seconds}, {b.spec}, {step}, "
                         f"{words.get(action, 0)}, {action if isinstance(action, int) else 0}, "
                         + (f"{target}, " if word == "guard" else "") + f"{round(at * 1000)})"
                         for step, (action, at, target) in enumerate(b.actions, 1)]
        if rows:
            seconds, target = ("anchor_s", "") if word == "burst" else ("anchor_ms", "`target_spec`, ")
            out.append(f"INSERT INTO `{table}` (`map_id`, `route`, `window`, `anchor`, `anchor_id`, `{seconds}`, `spec`, "
                       f"`step`, `action`, `spell`, {target}`offset_ms`) VALUES\n" + ",\n".join(rows) + ";\n")
    return (f"-- Generated by tools/dungeon-guide/compile_dungeon_guide.py --{word}. Do not edit: edit the guide's {word} lines.\n"
            + "".join(out))


def strike_sql(guides):
    """The rows of `bot_dungeon_strike` (its definition is in the bots_1_schema file)."""
    out = ["-- Generated by tools/dungeon-guide/compile_dungeon_guide.py --strike. Do not edit: edit the guide's strike lines.\n"]
    for g in guides:
        out += [f"-- {g.name} (map {g.map_id}): {_repo_rel(g.path)}\n",
                f"DELETE FROM `bot_dungeon_strike` WHERE `map_id` = {g.map_id};\n"]
        rows = [f"({g.map_id}, {s.route}, {s.pull}, {s.last}, {s.spec}, {step}, {entry}, {round(lasts * 1000)}, {int(dead)})"
                for s in g.strikes for step, (entry, lasts, dead) in enumerate(s.steps, 1)]
        if rows:
            out.append("INSERT INTO `bot_dungeon_strike` (`map_id`, `route`, `pull`, `last_pull`, `spec`, `step`, `entry`, `lasts_ms`, `to_death`) VALUES\n"
                       + ",\n".join(rows) + ";\n")
    return "".join(out)


PHASE_KINDS = {"gather": 0, "boss": 1, "way": 2, "boss_phase": 3}      # `bot_dungeon_phase.kind`
PHASE_BEGINS = {None: 0, "cast": 1, "aura": 2, "health": 3}             # `bot_dungeon_phase.begins_on`


def phase_sql(guides):
    """The rows of `bot_dungeon_phase` (its definition is in the bots_1_schema file); `ordinal` counts from 1 per route."""
    out = ["-- Generated by tools/dungeon-guide/compile_dungeon_guide.py --phase. Do not edit: edit the guide's phase lines.\n"]
    for g in guides:
        out += [f"-- {g.name} (map {g.map_id}): {_repo_rel(g.path)}\n",
                f"DELETE FROM `bot_dungeon_phase` WHERE `map_id` = {g.map_id};\n"]
        rows, numbers = [], {}
        for p in g.phases:
            ordinal = numbers[p.route] = numbers.get(p.route, 0) + 1
            x, y, z = (gather_point(g, p) if p.kind == "gather" else None) or (0, 0, 0)
            rows.append(f"({g.map_id}, {p.route}, {ordinal}, {PHASE_KINDS[p.kind]}, {q(p.name)}, {p.chain}, {q(','.join(map(str, p.pulls)))}, "
                        f"{p.entry}, {fnum(x)}, {fnum(y)}, {fnum(z)}, {fnum(p.radius)}, {PHASE_BEGINS[p.on]}, {p.value})")
        if rows:
            out.append("INSERT INTO `bot_dungeon_phase` (`map_id`, `route`, `ordinal`, `kind`, `name`, `chain`, `pulls`, `entry`, `x`, `y`, `z`, "
                       "`radius`, `begins_on`, `begins_value`) VALUES\n" + ",\n".join(rows) + ";\n")
    return "".join(out)


def _finish_phase(args, srcdir, problems):
    guides = [g for g in load_guides(srcdir, problems) if g.kind == "dungeon"]
    if problems:
        problems.print()
        print(f"{len(problems)} refusal(s) - nothing written")
        return 1
    if not args.quiet:
        for g in guides:
            for route in sorted({p.route for p in g.phases}):
                print(f"  {g.name} (map {g.map_id}) {_route_text(g, route)}: {sum(p.route == route for p in g.phases)} phases  {_rel(g.path)}")
    return _write_or_check(args, phase_sql(guides), os.path.abspath(args.out), sum(bool(g.phases) for g in guides))


def _finish_strike(args, srcdir, problems):
    guides = [g for g in load_guides(srcdir, problems) if g.kind == "dungeon"]
    if problems:
        problems.print()
        print(f"{len(problems)} refusal(s) - nothing written")
        return 1
    if not args.quiet:
        for g in guides:
            for route in sorted({s.route for s in g.strikes}):
                mine = [s for s in g.strikes if s.route == route]
                print(f"  {g.name} (map {g.map_id}) {_route_text(g, route)}: {len({s.pull for s in mine})} gathers, {len(mine)} lines  {_rel(g.path)}")
    return _write_or_check(args, strike_sql(guides), os.path.abspath(args.out), sum(bool(g.strikes) for g in guides))


def check_burst_spells(guide, spells, problems, word="burst"):
    """Refuses a spell the client data does not know; -> [(path, line, warning)] of a spell pressed again in the reference log
    sooner than its cooldown gives back a charge."""
    warnings, presses = [], {}
    for b in window_lines(guide, word):
        for action, at, _ in b.actions:
            if not isinstance(action, int):
                continue
            if action not in spells:
                problems.add(guide.path, b.line, f"spell {action} is not in the client data")
            elif b.log is not None:
                presses.setdefault((b.route, b.spec, action), []).append((b.log + at, b.line))
    for (_, spec, spell), times in presses.items():
        times.sort()
        charges, cooldown = spells[spell].charges, spells[spell].cooldown
        for (before, _), (t, line) in zip(times, times[charges:]):
            if t - before < cooldown - 1:
                warnings.append((guide.path, line, f"spec {spec} presses {spell} {spells[spell].name} at log {t:.0f} s, "
                                 f"{t - before:.0f} s after {before:.0f} s: its cooldown is {cooldown:.0f} s"))
    return warnings


def guide_sql(guide, names, spawns, entrance, offline):
    base = STEP_ID_BASE + guide.map_id * STEPS_PER_MAP
    m = guide.map_id
    out = [f"-- {guide.name} (instance map {m}): {_repo_rel(guide.path)} sha256 {guide.sha}\n"]
    if offline:
        out.append("-- OFFLINE compile: bot_instance_route rows are not emitted (they come from world.creature);"
                   " this file is a test artifact, never a migration\n")
    out.append(f"DELETE FROM bot_guide_step_path WHERE step_id >= {base} AND step_id < {base + STEPS_PER_MAP};\n")
    out.append(f"DELETE FROM bot_guide_step WHERE id >= {base} AND id < {base + STEPS_PER_MAP};\n")
    if guide.wings:
        # A raid with wing guides is walked from its native guides only: another source's steps of the map and their
        # paths go too.
        out.append(f"DELETE p FROM bot_guide_step_path p JOIN bot_guide_step s ON s.id = p.step_id "
                   f"WHERE s.instance_map = {m} AND s.source <> {q(SOURCE)};\n")
        out.append(f"DELETE FROM bot_guide_step WHERE instance_map = {m} AND source <> {q(SOURCE)};\n")
    out.append(f"DELETE FROM bot_dungeon_guide WHERE instance_map = {m};\n")
    out.append(f"DELETE FROM bot_instance_route WHERE instance_map = {m};\n")
    out.append(f"DELETE FROM bot_nav_link WHERE map_id = {m} AND kind = 'use';\n")
    out.append(f"DELETE FROM bot_dungeon_gate WHERE map_id = {m};\n")
    out.append(f"DELETE FROM bot_dungeon_boon WHERE map_id = {m};\n")
    out.append(f"DELETE FROM bot_dungeon_kill_first WHERE map_id = {m};\n")
    out.append(f"DELETE FROM bot_dungeon_focus WHERE map_id = {m};\n")
    out.append(f"DELETE FROM bot_dungeon_reflect WHERE map_id = {m};\n")
    out.append(f"DELETE FROM bot_dungeon_lust WHERE map_id = {m};\n")
    out.append(f"DELETE FROM bot_dungeon_carry_kill WHERE map_id = {m};\n")
    out.append(f"DELETE FROM bot_dungeon_chain_stand WHERE map_id = {m};\n")
    i = 0
    for body in _bodies(guide):
        for r in step_records(body, names):
            out.append(cg.step_insert_sql(base + i, r))
            for idx, p in enumerate(r.get("path_points") or ()):
                out.append("INSERT INTO bot_guide_step_path (step_id,idx,map_id,x,y,loc_uimap) VALUES (%d,%d,%d,%s,%s,%s);\n"
                           % (base + i, idx, p["map_id"], q(round(p["x"], 4)), q(round(p["y"], 4)), q(p["loc_uimap"])))
            i += 1
        ui = sorted(body.floors.values())
        if body.kind == "wing":
            out.append("INSERT INTO bot_dungeon_guide (instance_map,lfg_dungeon_id,source,guide,map_name,ui_maps,floors,"
                       "faction,level_min,level_max,boss_count) VALUES (%d,%d,%s,%s,%s,%s,%d,%s,%s,%s,%d);\n"
                       % (m, body.lfg_dungeon, q(SOURCE), q(body.name), q(guide.name), q(",".join(map(str, ui))),
                          len(ui), q(body.faction), q(body.level_min), q(body.level_max), len(body.kills)))
        else:
            out.append("INSERT INTO bot_dungeon_guide (instance_map,source,guide,map_name,ui_maps,floors,faction,level_min,"
                       "level_max,boss_count) VALUES (%d,%s,%s,%s,%s,%d,%s,%s,%s,%d);\n"
                       % (m, q(SOURCE), q(body.name), q(body.name), q(",".join(map(str, ui))), len(ui), q(body.faction),
                          q(body.level_min), q(body.level_max), len(body.kills)))
    if not offline:
        for ordinal, x, y, z, radius, label, source in instance_route_rows(guide, names, spawns, entrance):
            out.append("INSERT INTO bot_instance_route (instance_map,ordinal,world_x,world_y,world_z,arrive_radius,"
                       "label,source) VALUES (%d,%d,%s,%s,%s,%s,%s,%s);\n"
                       % (m, ordinal, fnum(x), fnum(y), "NULL" if z is None else fnum(z), fnum(radius), q(label),
                          q(source)))
    tag = f"{SOURCE}:{guide.slug}"
    for body in _bodies(guide):
        for u in body.uses:
            out.append("INSERT INTO bot_nav_link (map_id,from_x,from_y,from_z,to_x,to_y,to_z,radius,bidirectional,kind,"
                       "use_type,use_entry,gossip_menu_id,gossip_option_id,comment,verified,created_by) VALUES "
                       "(%d,%s,%s,%s,%s,%s,%s,%s,0,'use',%s,%d,%s,%s,%s,1,%s);\n"
                       % (m, *(fnum(v) for v in u.frm), *(fnum(v) for v in u.to), fnum(u.radius), q(u.type), u.entry,
                          q(u.menu), q(u.option), q(u.comment[:255]), q(tag)))
        for gate in body.gates:
            for u in gate.uses:
                out.append("INSERT INTO bot_dungeon_gate (map_id,boss_entry,use_type,use_entry,gossip_menu_id,"
                           "gossip_option_id,ws_id,ws_value,comment) VALUES (%d,%d,%s,%d,%s,%s,%d,%d,%s);\n"
                           % (m, gate.boss, q(u.type), u.entry, q(u.menu), q(u.option), gate.ws_id, gate.ws_value,
                              q(u.comment[:255])))
        for b in body.boons:
            out.append("INSERT INTO bot_dungeon_boon (map_id,boss_entry,use_type,use_entry,aura,refresh_s,form_spell,"
                       "comment) VALUES (%d,%d,%s,%d,%d,%d,%d,%s);\n"
                       % (m, b.boss, q(b.type), b.entry, b.aura, b.refresh_s, b.form, q(b.comment[:255])))
    for idx, (_line, entry, comment) in enumerate(guide.kill_first):
        out.append("INSERT INTO bot_dungeon_kill_first (map_id,idx,entry,comment) VALUES (%d,%d,%d,%s);\n"
                   % (m, idx, entry, q(comment[:255])))
    for _line, spell, kicked, comment in guide.reflects:
        out.append("INSERT INTO bot_dungeon_reflect (map_id,spell,kicked,comment) VALUES (%d,%d,%d,%s);\n"
                   % (m, spell, kicked, q(comment[:255])))
    for idx, (_line, entry, comment) in enumerate(guide.focus):
        out.append("INSERT INTO bot_dungeon_focus (map_id,idx,entry,comment) VALUES (%d,%d,%d,%s);\n"
                   % (m, idx, entry, q(comment[:255])))
    idx = {}
    for _line, boss, entry, comment in guide.carry_kills:
        idx[boss] = idx.get(boss, -1) + 1
        out.append("INSERT INTO bot_dungeon_carry_kill (map_id,boss_entry,idx,entry,comment) VALUES (%d,%d,%d,%d,%s);\n"
                   % (m, boss, idx[boss], entry, q(comment[:255])))
    for st in guide.chain_stands:
        out.append("INSERT INTO bot_dungeon_chain_stand (map_id,chain,kind,x,y,z,tags,comment) VALUES (%d,%d,%d,%s,%s,%s,%s,%s);\n"
                   % (m, st.chain, 1 if st.kind == "party" else 2, fnum(st.point[0]), fnum(st.point[1]), fnum(st.point[2]),
                      q(",".join(map(str, st.tags))), q(st.comment[:255])))
    for _line, number, comment, route in guide.lusts:
        out.append("INSERT INTO bot_dungeon_lust (map_id,difficulty_id,route,pull,comment) VALUES (%d,%d,%d,%d,%s);\n"
                   % (m, ROUTE_DIFFICULTIES["keystone"], route, number, q(comment[:255])))
    if not offline:
        rows = [f"({m}, {p.route}, {p.chain}, {n}, {sp}, {body.pull_entries[sp]})" for body in _bodies(guide) for p in body.pulls
                for n, sp in enumerate(p.spawns)]
        if any(b.pulls for b in _bodies(guide)):
            out.append(f"DELETE FROM `bot_dungeon_pull_chain` WHERE `map_id` = {m};\n")
            out.append("INSERT INTO `bot_dungeon_pull_chain` (`map_id`, `route`, `chain`, `ordinal`, `spawn_id`, `entry`) VALUES\n"
                       + ",\n".join(rows) + ";\n")
    return "".join(out)


def render(compiled, offline):
    head = ("-- generated by tools/dungeon-guide/compile_dungeon_guide.py from dungeon_guides/; do not "
            "edit.\n-- Idempotent: each guide's rows of its map are deleted and inserted again.\n")
    if any(g.wings for g, *_rest in compiled):
        head += WING_COLUMN_SQL
    head += BOON_SQL
    head += KILL_FIRST_SQL
    head += REFLECT_SQL
    head += FOCUS_SQL
    head += CARRY_KILL_SQL
    head += LUST_SQL + lust_route_sql()
    head += CHAIN_STAND_SQL
    if not offline and any(b.pulls for g, *_rest in compiled for b in _bodies(g)):
        head += PULL_CHAIN_SQL + pull_chain_route_sql()
    return head + "".join(guide_sql(g, *rest, offline) for g, *rest in compiled)


# ---------------------------------------------------------------------------
# Encounter blocks: checks and emit
# ---------------------------------------------------------------------------

ENCOUNTER_TABLES = (
    ("bot_encounter",
     "CREATE TABLE IF NOT EXISTS `bot_encounter` (\n"
     "  `dungeon_encounter_id` INT UNSIGNED NOT NULL COMMENT 'DungeonEncounter.ID',\n"
     "  `map_id` INT UNSIGNED NOT NULL,\n"
     "  `ordinal` INT UNSIGNED NOT NULL DEFAULT 0 COMMENT 'the block''s place in its guide file: the order the policies are tried in',\n"
     "  `name` VARCHAR(96) NOT NULL DEFAULT '',\n"
     "  `source` VARCHAR(128) NOT NULL DEFAULT '' COMMENT 'the guide file',\n"
     "  `boss_shield_aura` INT UNSIGNED NOT NULL DEFAULT 0,\n"
     "  `no_go_radius` FLOAT NOT NULL DEFAULT 0,\n"
     "  `stand_boss_yd` FLOAT NOT NULL DEFAULT 0,\n"
     "  `stand_bearing` FLOAT NOT NULL DEFAULT 0 COMMENT 'radians',\n"
     "  `stand_ranged_yd` FLOAT NOT NULL DEFAULT 0,\n"
     "  `stand_healer_yd` FLOAT NOT NULL DEFAULT 0,\n"
     "  `stand_ranged_arc` FLOAT NOT NULL DEFAULT 0 COMMENT 'half arc, radians',\n"
     "  `stand_healer_arc` FLOAT NOT NULL DEFAULT 0 COMMENT 'half arc, radians',\n"
     "  `carried_aura` INT UNSIGNED NOT NULL DEFAULT 0,\n"
     "  `carried_min_yd` FLOAT NOT NULL DEFAULT 0,\n"
     "  `carried_dispel_min_yd` FLOAT NOT NULL DEFAULT 0,\n"
     "  `carried_dispel_clear_yd` FLOAT NOT NULL DEFAULT 0,\n"
     "  `carried_burst_spell` INT UNSIGNED NOT NULL DEFAULT 0,\n"
     "  `carried_burst_delay_ms` INT UNSIGNED NOT NULL DEFAULT 0,\n"
     "  `carried_dispel_wait_left_ms` INT UNSIGNED NOT NULL DEFAULT 0,\n"
     "  `tank_swap_aura` INT UNSIGNED NOT NULL DEFAULT 0,\n"
     "  `tank_swap_stacks` TINYINT UNSIGNED NOT NULL DEFAULT 0,\n"
     "  PRIMARY KEY (`dungeon_encounter_id`)\n"
     ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bot encounter policies: the encounter blocks of dungeon_guides/*.guide';\n"),
    ("bot_encounter_unit",
     "CREATE TABLE IF NOT EXISTS `bot_encounter_unit` (\n"
     "  `dungeon_encounter_id` INT UNSIGNED NOT NULL,\n"
     "  `kind` VARCHAR(16) NOT NULL COMMENT 'boss | priority | intercept | spread',\n"
     "  `idx` INT UNSIGNED NOT NULL,\n"
     "  `entry` INT UNSIGNED NOT NULL COMMENT 'creature_template.entry',\n"
     "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
     "  PRIMARY KEY (`dungeon_encounter_id`, `kind`, `idx`)\n"
     ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bot encounter policies: boss entries and add lists';\n"),
    ("bot_encounter_soak",
     "CREATE TABLE IF NOT EXISTS `bot_encounter_soak` (\n"
     "  `dungeon_encounter_id` INT UNSIGNED NOT NULL,\n"
     "  `idx` INT UNSIGNED NOT NULL,\n"
     "  `caster_entry` INT UNSIGNED NOT NULL,\n"
     "  `cast_spell` INT UNSIGNED NOT NULL,\n"
     "  `radius` FLOAT NOT NULL,\n"
     "  `soakers` TINYINT UNSIGNED NOT NULL,\n"
     "  `at_caster` TINYINT UNSIGNED NOT NULL DEFAULT 0,\n"
     "  `areatrigger` TINYINT UNSIGNED NOT NULL DEFAULT 0 COMMENT 'the circles are the areatriggers cast_spell created',\n"
     "  `prefer_low_aura` INT UNSIGNED NOT NULL DEFAULT 0 COMMENT 'the soakers with the fewest stacks of this aura first',\n"
     "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
     "  PRIMARY KEY (`dungeon_encounter_id`, `idx`)\n"
     ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bot encounter policies: soaks';\n"),
    ("bot_encounter_hold_cast",
     "CREATE TABLE IF NOT EXISTS `bot_encounter_hold_cast` (\n"
     "  `dungeon_encounter_id` INT UNSIGNED NOT NULL,\n"
     "  `idx` INT UNSIGNED NOT NULL,\n"
     "  `cast_spell` INT UNSIGNED NOT NULL COMMENT 'a boss cast the tank swap waits out',\n"
     "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
     "  PRIMARY KEY (`dungeon_encounter_id`, `idx`)\n"
     ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bot encounter policies: tank swap hold casts';\n"),
    ("bot_encounter_walk_out",
     "CREATE TABLE IF NOT EXISTS `bot_encounter_walk_out` (\n"
     "  `dungeon_encounter_id` INT UNSIGNED NOT NULL,\n"
     "  `idx` INT UNSIGNED NOT NULL,\n"
     "  `caster_entry` INT UNSIGNED NOT NULL,\n"
     "  `cast_spell` INT UNSIGNED NOT NULL,\n"
     "  `yards` FLOAT NOT NULL,\n"
     "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
     "  PRIMARY KEY (`dungeon_encounter_id`, `idx`)\n"
     ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bot encounter policies: walk-outs';\n"),
    ("bot_encounter_raid_cooldown",
     "CREATE TABLE IF NOT EXISTS `bot_encounter_raid_cooldown` (\n"
     "  `dungeon_encounter_id` INT UNSIGNED NOT NULL,\n"
     "  `idx` INT UNSIGNED NOT NULL,\n"
     "  `cast_spell` INT UNSIGNED NOT NULL,\n"
     "  `from_ms` INT UNSIGNED NOT NULL,\n"
     "  `to_ms` INT UNSIGNED NOT NULL,\n"
     "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
     "  PRIMARY KEY (`dungeon_encounter_id`, `idx`)\n"
     ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bot encounter policies: raid cooldown windows';\n"),
    ("bot_encounter_arena",
     "CREATE TABLE IF NOT EXISTS `bot_encounter_arena` (\n"
     "  `dungeon_encounter_id` INT UNSIGNED NOT NULL,\n"
     "  `x` FLOAT NOT NULL,\n"
     "  `y` FLOAT NOT NULL,\n"
     "  `radius` FLOAT NOT NULL,\n"
     "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
     "  PRIMARY KEY (`dungeon_encounter_id`)\n"
     ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bot encounter policies: the floor the fight stays on';\n"),
    ("bot_encounter_tactic",
     "CREATE TABLE IF NOT EXISTS `bot_encounter_tactic` (\n"
     "  `dungeon_encounter_id` INT UNSIGNED NOT NULL,\n"
     "  `idx` INT UNSIGNED NOT NULL,\n"
     "  `verb` VARCHAR(16) NOT NULL,\n"
     "  `target` VARCHAR(32) NOT NULL COMMENT 'a target selector of BotEncounter.cpp',\n"
     "  `roles` VARCHAR(64) NOT NULL,\n"
     "  `conditions` VARCHAR(64) NOT NULL DEFAULT '',\n"
     "  `bot_gap_ms` INT UNSIGNED NOT NULL DEFAULT 0,\n"
     "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
     "  PRIMARY KEY (`dungeon_encounter_id`, `idx`)\n"
     ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bot encounter policies: tactic rules';\n"),
)


ENCOUNTER_TABLES += (
    ("bot_encounter_tanks",
     "CREATE TABLE IF NOT EXISTS `bot_encounter_tanks` (\n"
     "  `dungeon_encounter_id` INT UNSIGNED NOT NULL,\n"
     "  `assign` VARCHAR(16) NOT NULL COMMENT 'each_boss',\n"
     "  `swap_per_boss` TINYINT UNSIGNED NOT NULL DEFAULT 0 COMMENT 'the tank swap stacks count per boss that applied them',\n"
     "  `swap_close_yd` FLOAT NOT NULL DEFAULT 0 COMMENT 'a boss that holds its ground is taunted from inside its melee reach less this',\n"
     "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
     "  PRIMARY KEY (`dungeon_encounter_id`)\n"
     ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bot encounter policies: the controller tank lane';\n"),
    ("bot_encounter_tank_soak",
     "CREATE TABLE IF NOT EXISTS `bot_encounter_tank_soak` (\n"
     "  `dungeon_encounter_id` INT UNSIGNED NOT NULL,\n"
     "  `idx` INT UNSIGNED NOT NULL,\n"
     "  `caster_entry` INT UNSIGNED NOT NULL,\n"
     "  `cast_spell` INT UNSIGNED NOT NULL COMMENT 'the spell of the impacts the script announces for the tank',\n"
     "  `share` FLOAT NOT NULL DEFAULT 0.5 COMMENT 'the part of the impact radius the tank stands within',\n"
     "  `gap_ms` INT UNSIGNED NOT NULL DEFAULT 2500 COMMENT 'the impacts of one set land this far apart at most',\n"
     "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
     "  PRIMARY KEY (`dungeon_encounter_id`, `idx`)\n"
     ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bot encounter policies: tank soaks';\n"),
    ("bot_encounter_still_home",
     "CREATE TABLE IF NOT EXISTS `bot_encounter_still_home` (\n"
     "  `dungeon_encounter_id` INT UNSIGNED NOT NULL,\n"
     "  `idx` INT UNSIGNED NOT NULL,\n"
     "  `boss_entry` INT UNSIGNED NOT NULL,\n"
     "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
     "  PRIMARY KEY (`dungeon_encounter_id`, `idx`)\n"
     ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bot encounter policies: bosses whose tank waits at their home';\n"),
    ("bot_encounter_tank_at",
     "CREATE TABLE IF NOT EXISTS `bot_encounter_tank_at` (\n"
     "  `dungeon_encounter_id` INT UNSIGNED NOT NULL,\n"
     "  `idx` INT UNSIGNED NOT NULL,\n"
     "  `boss_entry` INT UNSIGNED NOT NULL,\n"
     "  `x` FLOAT NOT NULL,\n"
     "  `y` FLOAT NOT NULL,\n"
     "  `from_pct` FLOAT NOT NULL COMMENT 'the band holds while the boss health is at most this',\n"
     "  `to_pct` FLOAT NOT NULL COMMENT 'and above this',\n"
     "  `cast_spell` INT UNSIGNED NOT NULL DEFAULT 0 COMMENT 'the spot holds round this cast of the boss; 0 = at any time',\n"
     "  `lead_ms` INT UNSIGNED NOT NULL DEFAULT 0 COMMENT 'from this long before the cast begins until it ends',\n"
     "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
     "  PRIMARY KEY (`dungeon_encounter_id`, `idx`)\n"
     ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bot encounter policies: where the tank holds a boss, the first row that holds';\n"),
    ("bot_encounter_cover",
     "CREATE TABLE IF NOT EXISTS `bot_encounter_cover` (\n"
     "  `dungeon_encounter_id` INT UNSIGNED NOT NULL,\n"
     "  `idx` INT UNSIGNED NOT NULL,\n"
     "  `cover_entry` INT UNSIGNED NOT NULL COMMENT 'the creature the members stand behind',\n"
     "  `caster_entry` INT UNSIGNED NOT NULL COMMENT 'the creature casting cast_spell at it: behind is away from it',\n"
     "  `cast_spell` INT UNSIGNED NOT NULL COMMENT 'the cast and the aura on the cover the members stand behind it for',\n"
     "  `stand_yd` FLOAT NOT NULL COMMENT 'the members stand this far behind the cover',\n"
     "  `tank_yd` FLOAT NOT NULL COMMENT 'the tanks stand this far behind the cover, on the line',\n"
     "  `half_arc` FLOAT NOT NULL COMMENT 'radians each side of the line the members spread over',\n"
     "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
     "  PRIMARY KEY (`dungeon_encounter_id`, `idx`)\n"
     ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bot encounter policies: stand behind a cover during a cast';\n"),
    ("bot_encounter_stand_pair",
     "CREATE TABLE IF NOT EXISTS `bot_encounter_stand_pair` (\n"
     "  `dungeon_encounter_id` INT UNSIGNED NOT NULL,\n"
     "  `boss_a` INT UNSIGNED NOT NULL,\n"
     "  `boss_b` INT UNSIGNED NOT NULL,\n"
     "  `gap_yd` FLOAT NOT NULL COMMENT 'the bosses bodies lie within this of each other',\n"
     "  `comment` VARCHAR(255) NOT NULL DEFAULT '',\n"
     "  PRIMARY KEY (`dungeon_encounter_id`)\n"
     ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bot encounter policies: the melee stand that reaches two bosses';\n"),
)


def encounter_entries(enc):
    """[(line, entry, what)] of every creature entry the block names."""
    out = [(u[0], u[1], kind) for kind, units in enc.units.items() for u in units]
    out += [(r[0], r[1], "soak caster") for r in enc.soaks]
    out += [(r[0], r[1], "walk_out caster") for r in enc.walk_outs]
    out += [(r[0], r[1], "tank_soak caster") for r in enc.tank_soaks]
    out += [(r[0], r[1], "cover entry") for r in enc.covers]
    out += [(r[0], r[2], "cover caster") for r in enc.covers]
    out += [(r[0], r[5], "hazard gather") for r in enc.hazards if r[5]]
    return out


def encounter_spells(enc):
    """[(line, spell, what)] of every spell id the block names."""
    out = []
    if enc.shield:
        out.append((enc.shield[0], enc.shield[1], "shield"))
    out += [(r[0], r[2], "soak spell") for r in enc.soaks]
    out += [(r[0], r[8], "soak prefer_low aura") for r in enc.soaks if r[8]]
    if enc.tank_swap:
        out.append((enc.tank_swap[0], enc.tank_swap[1], "tank_swap aura"))
        out += [(enc.tank_swap[0], h, "tank_swap hold") for h in enc.tank_swap[3]]
    if enc.carried:
        out.append((enc.carried[0], enc.carried[1], "carried aura"))
        if enc.carried[2].get("burst"):
            out.append((enc.carried[0], enc.carried[2]["burst"], "carried burst"))
    out += [(r[0], r[2], "walk_out spell") for r in enc.walk_outs]
    out += [(r[0], r[1], "raid_cooldown spell") for r in enc.raid_cooldowns]
    out += [(r[0], r[2], "tank_soak spell") for r in enc.tank_soaks]
    out += [(r[0], r[3], "cover spell") for r in enc.covers]
    out += [(r[0], r[6], "tank_at cast") for r in enc.tank_ats if r[6]]
    out += [(r[0], r[1], "hazard trigger spell") for r in enc.hazards]
    out += [(r[0], r[3], "hazard area spell") for r in enc.hazards]
    return out


def check_encounter_ids(guides, problems):
    seen = {}
    for g in guides:
        for enc in g.encounters:
            if enc.id in seen:
                problems.add(g.path, enc.line, f"encounter {enc.id} is already given at {_rel(seen[enc.id][0])}:{seen[enc.id][1]}")
            else:
                seen[enc.id] = (g.path, enc.line)


def load_db2_tables():
    """-> (DungeonEncounter by id, SpellName by id) through dev-tools/wowdb2, or None when unreadable."""
    reader = os.path.join(_REPO, "dev-tools", "wowdb2")
    if reader not in sys.path:
        sys.path.insert(0, reader)
    try:
        import wowdb2
        return wowdb2.open_table("DungeonEncounter").by_id, wowdb2.open_table("SpellName").by_id
    except (ImportError, OSError, KeyError):
        return None


def check_encounters_world(guides, world, db2, problems):
    """Every creature entry in world.creature_template, every spell id in the client SpellName, every encounter id a
    DungeonEncounter of the file's map."""
    entries = {e for g in guides for enc in g.encounters for _l, e, _w in encounter_entries(enc)}
    names = world.creature_names(entries) if world else {}
    for g in guides:
        for enc in g.encounters:
            for line, entry, what in encounter_entries(enc):
                if world and entry not in names:
                    problems.add(g.path, line, f"{what} entry {entry} is not in world.creature_template")
            if db2 is None:
                continue
            encounters, spells = db2
            row = encounters.get(enc.id)
            if row is None:
                problems.add(g.path, enc.line, f"encounter {enc.id} is not a DungeonEncounter of the client data")
            elif int(row.get("MapID") or 0) != g.map_id:
                problems.add(g.path, enc.line, f"encounter {enc.id} ({row.get('Name')}) is on map {row.get('MapID')}, "
                                               f"not this file's map {g.map_id}")
            for line, spell, what in encounter_spells(enc):
                if spell not in spells:
                    problems.add(g.path, line, f"{what} {spell} is not a spell of the client data (SpellName)")
        for body in _bodies(g) if db2 is not None else ():
            for p in body.passages:
                for _kind, spell, _hold, turn_spell, _turn in p.means:
                    for what, value in (("conceal spell", spell), ("turn spell", turn_spell)):
                        if value and value not in db2[1]:
                            problems.add(g.path, p.line, f"{what} {value} is not a spell of the client data (SpellName)")
    if db2 is None:
        problems.add(guides[0].path if guides else "-", 1, "client DB2 unreadable (dev-tools/wowdb2): no DungeonEncounter "
                                                           "or spell check")
    return names


ENGINE_DEFAULT = os.path.join(_REPO, "trinitycore", "src", "server", "game", "Bots", "BotEncounter.cpp")


def check_engine(path, problems):
    """The verb, selector, role and condition names of the engine's `BotEncounter.cpp` against this vocabulary."""
    try:
        with open(path, encoding="utf-8") as fh:
            src = fh.read()
    except OSError as exc:
        problems.add(path, 1, f"engine source unreadable: {exc}")
        return

    def body(fn):
        m = re.search(r"char const\* " + fn + r"\([^)]*\)\s*\{(.*?)\n\}", src, re.S)
        return m.group(1) if m else ""

    engine = {
        "verb": set(re.findall(r'case Tactic::\w+:\s*return "(\w+)"', body("TacticName"))),
        "target selector": set(re.findall(r'case TacticTarget::\w+:\s*return "(\w+)"', body("TacticTargetName"))),
        "role": set(re.findall(r'\{ "(\w+)", TACTIC_ROLE_\w+ \}', src)),
        "condition": set(re.findall(r'\{ "(\w+)", TACTIC_IF_\w+ \}', src)),
    }
    ours = {"verb": set(TACTIC_VERBS), "target selector": set(TACTIC_TARGETS), "role": set(TACTIC_ROLES),
            "condition": set(TACTIC_CONDITIONS)}
    for what, names in ours.items():
        for name in sorted(names - engine[what]):
            problems.add(path, 1, f"the {what} {name!r} of the guide vocabulary is not in the engine")
        for name in sorted(engine[what] - names):
            problems.add(path, 1, f"the engine's {what} {name!r} is not in the guide vocabulary (compile_dungeon_guide.py)")


# Columns added to an encounter table after it was first created: CREATE TABLE IF NOT EXISTS keeps an older table as it
# is, so each is added only when missing and the migration re-runs.
ENCOUNTER_ADDED_COLUMNS = (
    ("bot_encounter_soak", "areatrigger",
     "TINYINT UNSIGNED NOT NULL DEFAULT 0 COMMENT ''the circles are the areatriggers cast_spell created'' AFTER `at_caster`"),
    ("bot_encounter_soak", "prefer_low_aura",
     "INT UNSIGNED NOT NULL DEFAULT 0 COMMENT ''the soakers with the fewest stacks of this aura first'' AFTER `areatrigger`"),
    ("bot_hazard_spell_area", "drop_edge",
     "TINYINT UNSIGNED NOT NULL DEFAULT 0 COMMENT ''the bearer carries the aura to the outer edge of the floor, away from earlier drops'' AFTER `area_yd`"),
)


def _add_column_sql(table, column, definition):
    return ("SET @c := (SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
            f"AND TABLE_NAME = '{table}' AND COLUMN_NAME = '{column}');\n"
            f"SET @s := IF(@c = 0, 'ALTER TABLE `{table}` ADD COLUMN `{column}` {definition}', 'DO 0');\n"
            "PREPARE stmt FROM @s;\nEXECUTE stmt;\nDEALLOCATE PREPARE stmt;\n")


def _uint_list(values):
    return ",".join(map(str, values))


def encounter_sql(guides):
    out = ["-- generated by tools/dungeon-guide/compile_dungeon_guide.py --encounters from dungeon_guides/; do not edit.\n"
           "-- Idempotent: the tables hold only guide rows; every row is deleted and inserted again.\n"]
    for g in guides:
        out.append(f"-- {g.name} (map {g.map_id}): dungeon_guides/{os.path.basename(g.path)} sha256 {g.sha}\n")
    out += [ddl for _t, ddl in ENCOUNTER_TABLES]
    out += [_add_column_sql(t, c, d) for t, c, d in ENCOUNTER_ADDED_COLUMNS]
    out += [f"DELETE FROM `{t}`;\n" for t, _ddl in reversed(ENCOUNTER_TABLES)]
    # The guide's hazard and swim rows live in tables other sources write too: the rows of a guide carry its file, and
    # each run deletes those and the ids the guides name again.
    hazard_ids = sorted({r[1] for g in guides for enc in g.encounters for r in enc.hazards})
    out.append("DELETE FROM `bot_hazard_spell_area` WHERE `comment` LIKE 'dungeon\\_guides/%'"
               + (f" OR `trigger_spell_id` IN ({_uint_list(hazard_ids)})" if hazard_ids else "") + ";\n")
    out.append("DELETE FROM `bot_nav_link` WHERE `kind` = 'swim' AND `created_by` LIKE 'dungeon\\_guides/%';\n")
    for g in guides:
        for enc in g.encounters:
            stand = enc.stand[1] if enc.stand else {}
            carried = enc.carried[2] if enc.carried else {}
            vals = [enc.id, g.map_id, enc.ordinal, q(enc.label[:96]), q(("dungeon_guides/" + os.path.basename(g.path))[:128]),
                    enc.shield[1] if enc.shield else 0, _fexact(enc.no_go[1]) if enc.no_go else 0]
            vals += [_fexact(stand.get(k, 0.0)) for k in STAND_KEYS]
            vals += [enc.carried[1] if enc.carried else 0]
            vals += [_fexact(carried.get(k, 0.0)) for k in ("min", "dispel_min", "dispel_clear")]
            vals += [carried.get(k, 0) for k in CARRIED_INTS]
            vals += [enc.tank_swap[1] if enc.tank_swap else 0, enc.tank_swap[2] if enc.tank_swap else 0]
            out.append("INSERT INTO `bot_encounter` (dungeon_encounter_id,map_id,ordinal,name,source,boss_shield_aura,"
                       "no_go_radius,stand_boss_yd,stand_bearing,stand_ranged_yd,stand_healer_yd,stand_ranged_arc,"
                       "stand_healer_arc,carried_aura,carried_min_yd,carried_dispel_min_yd,carried_dispel_clear_yd,"
                       "carried_burst_spell,carried_burst_delay_ms,carried_dispel_wait_left_ms,tank_swap_aura,"
                       "tank_swap_stacks) VALUES (%s);\n" % ",".join(map(str, vals)))
            for kind in UNIT_KINDS:
                for i, (_l, entry, comment) in enumerate(enc.units.get(kind, [])):
                    out.append("INSERT INTO `bot_encounter_unit` (dungeon_encounter_id,kind,idx,entry,comment) VALUES "
                               "(%d,%s,%d,%d,%s);\n" % (enc.id, q(kind), i, entry, q(comment[:255])))
            for i, (_l, caster, spell, radius, soakers, at_caster, comment, areatrigger, prefer_low) in enumerate(enc.soaks):
                out.append("INSERT INTO `bot_encounter_soak` (dungeon_encounter_id,idx,caster_entry,cast_spell,radius,"
                           "soakers,at_caster,areatrigger,prefer_low_aura,comment) VALUES (%d,%d,%d,%d,%s,%d,%d,%d,%d,%s);\n"
                           % (enc.id, i, caster, spell, _fexact(radius), soakers, int(at_caster), int(areatrigger), prefer_low,
                              q(comment[:255])))
            if enc.tank_swap:
                for i, spell in enumerate(enc.tank_swap[3]):
                    out.append("INSERT INTO `bot_encounter_hold_cast` (dungeon_encounter_id,idx,cast_spell,comment) VALUES "
                               "(%d,%d,%d,%s);\n" % (enc.id, i, spell, q(enc.tank_swap[4][:255])))
            for i, (_l, caster, spell, yards, comment) in enumerate(enc.walk_outs):
                out.append("INSERT INTO `bot_encounter_walk_out` (dungeon_encounter_id,idx,caster_entry,cast_spell,yards,"
                           "comment) VALUES (%d,%d,%d,%d,%s,%s);\n" % (enc.id, i, caster, spell, _fexact(yards),
                                                                         q(comment[:255])))
            for i, (_l, cover, caster, spell, stand, tank, arc, comment) in enumerate(enc.covers):
                out.append("INSERT INTO `bot_encounter_cover` (dungeon_encounter_id,idx,cover_entry,caster_entry,cast_spell,"
                           "stand_yd,tank_yd,half_arc,comment) VALUES (%d,%d,%d,%d,%d,%s,%s,%s,%s);\n"
                           % (enc.id, i, cover, caster, spell, _fexact(stand), _fexact(tank), _fexact(arc), q(comment[:255])))
            for i, (_l, spell, lo, hi, comment) in enumerate(enc.raid_cooldowns):
                out.append("INSERT INTO `bot_encounter_raid_cooldown` (dungeon_encounter_id,idx,cast_spell,from_ms,to_ms,"
                           "comment) VALUES (%d,%d,%d,%d,%d,%s);\n" % (enc.id, i, spell, lo, hi, q(comment[:255])))
            if enc.arena:
                _l, ax, ay, radius, comment = enc.arena
                out.append("INSERT INTO `bot_encounter_arena` (dungeon_encounter_id,x,y,radius,comment) VALUES "
                           "(%d,%s,%s,%s,%s);\n" % (enc.id, _fexact(ax), _fexact(ay), _fexact(radius), q(comment[:255])))
            if enc.tanks:
                swap = enc.tank_swap
                out.append("INSERT INTO `bot_encounter_tanks` (dungeon_encounter_id,assign,swap_per_boss,swap_close_yd,"
                           "comment) VALUES (%d,%s,%d,%s,%s);\n" % (enc.id, q(enc.tanks[1]), int(bool(swap and swap[5])),
                                                                    _fexact(swap[6] if swap else 0.0), q(enc.tanks[2][:255])))
            for i, (_l, caster, spell, share, gap, comment) in enumerate(enc.tank_soaks):
                out.append("INSERT INTO `bot_encounter_tank_soak` (dungeon_encounter_id,idx,caster_entry,cast_spell,share,"
                           "gap_ms,comment) VALUES (%d,%d,%d,%d,%s,%d,%s);\n"
                           % (enc.id, i, caster, spell, _fexact(share), gap, q(comment[:255])))
            for i, (_l, entry, comment) in enumerate(enc.still_homes):
                out.append("INSERT INTO `bot_encounter_still_home` (dungeon_encounter_id,idx,boss_entry,comment) VALUES "
                           "(%d,%d,%d,%s);\n" % (enc.id, i, entry, q(comment[:255])))
            for i, (_l, entry, x, y, hi, lo, spell, lead, comment) in enumerate(enc.tank_ats):
                out.append("INSERT INTO `bot_encounter_tank_at` (dungeon_encounter_id,idx,boss_entry,x,y,from_pct,to_pct,"
                           "cast_spell,lead_ms,comment) VALUES (%d,%d,%d,%s,%s,%s,%s,%d,%d,%s);\n"
                           % (enc.id, i, entry, _fexact(x), _fexact(y), _fexact(hi), _fexact(lo), spell, lead, q(comment[:255])))
            if enc.stand_pair:
                _l, a, b, gap, comment = enc.stand_pair
                out.append("INSERT INTO `bot_encounter_stand_pair` (dungeon_encounter_id,boss_a,boss_b,gap_yd,comment) "
                           "VALUES (%d,%d,%d,%s,%s);\n" % (enc.id, a, b, _fexact(gap), q(comment[:255])))
            source = "dungeon_guides/" + os.path.basename(g.path)
            for _l, trigger, kind, area, area_yd, gather, comment, drop_edge in enc.hazards:
                out.append("INSERT INTO `bot_hazard_spell_area` (trigger_spell_id,trigger_kind,area_spell_id,gather_entry,"
                           "area_yd,drop_edge,comment) VALUES (%d,%s,%d,%d,%s,%d,%s);\n"
                           % (trigger, q(kind), area, gather, _fexact(area_yd), int(drop_edge), q(f"{source}: {comment}"[:255])))
            if enc.swims:
                rows = [f"({g.map_id},{_fexact(a[0])},{_fexact(a[1])},{_fexact(a[2])},{_fexact(b[0])},{_fexact(b[1])},"
                        f"{_fexact(b[2])},{_fexact(radius)},0,'swim',{q(comment[:255])},1,{q(source[:64])})"
                        for _l, a, b, radius, comment in enc.swims]
                out.append("INSERT INTO `bot_nav_link` (map_id,from_x,from_y,from_z,to_x,to_y,to_z,radius,bidirectional,kind,"
                           "comment,verified,created_by) VALUES\n  " + ",\n  ".join(rows) + "\nAS `new` ON DUPLICATE KEY UPDATE "
                           "`radius` = `new`.`radius`, `bidirectional` = `new`.`bidirectional`, `kind` = `new`.`kind`, "
                           "`comment` = `new`.`comment`, `verified` = `new`.`verified`, `created_by` = `new`.`created_by`;\n")
            for i, (_l, verb, target, roles, conds, gap, comment) in enumerate(enc.tactics):
                out.append("INSERT INTO `bot_encounter_tactic` (dungeon_encounter_id,idx,verb,target,roles,conditions,"
                           "bot_gap_ms,comment) VALUES (%d,%d,%s,%s,%s,%s,%d,%s);\n"
                           % (enc.id, i, q(verb), q(target), q(",".join(roles)), q(",".join(conds)), gap,
                              q(comment[:255])))
    out.append(route_sql(guides))
    out.append(passage_sql(guides))
    return "".join(out)


def _fexact(v):
    """A float column's value: the shortest text that reads back as the same double (a FLOAT column then rounds it
    to the float a C++ `float` literal of the same text is)."""
    v = float(v)
    return str(int(v)) if v == int(v) else repr(v)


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


def compile_bursts(srcdir, args, problems, spell_loader=burst_spells.load, word="burst"):
    """-> (the dungeon guides, sql or None, warnings) of the `word` lines; a guide without them still deletes its map's rows."""
    guides = [g for g in load_guides(srcdir, problems) if g.kind == "dungeon"]
    warnings = []
    if not args.offline:
        spells = spell_loader(args.dbc, {a for g in guides for b in window_lines(g, word) for a, *_ in b.actions if isinstance(a, int)})
        for g in guides:
            warnings += check_burst_spells(g, spells, problems, word)
    return guides, None if problems else burst_sql(guides, word), warnings


def _finish_burst(args, srcdir, guides, sql, warnings, problems, word="burst"):
    for path, line, message in warnings:
        print(f"warning: {_rel(path)}:{line}: {message}")
    if problems:
        problems.print()
        print(f"{len(problems)} refusal(s) - nothing written")
        return 1
    if not args.quiet:
        print(f"dir   : {_rel(srcdir)}/" + ("  (OFFLINE: no DB2 checks)" if args.offline else ""))
        for g in guides:
            for route in sorted({b.route for b in window_lines(g, word)}):
                mine = {k: v for k, v in burst_windows(g, word).items() if k[0] == route}
                print(f"  {g.name} (map {g.map_id}) {_route_text(g, route)}: {len(mine)} windows, {sum(map(len, mine.values()))} "
                      f"lines  {_rel(g.path)}")
    return _write_or_check(args, sql, os.path.abspath(args.out), sum(bool(window_lines(g, word)) for g in guides))


def compile_guides_dir(srcdir, args, problems, uimap_loader=cg.load_uimap_index, runner=subprocess.run):
    """-> [(guide, names, spawns, entrance)] or None; problems collects every refusal."""
    guides = load_guides(srcdir, problems)
    compiled = []
    uimap_index = None
    world = None
    if not args.offline and any(g.kind == "dungeon" or g.wings for g in guides):
        world = World(args.db)
        uimap_index = uimap_loader(args.dbc)
    for guide in guides:
        names, spawns, entrance = {}, {}, None
        if guide.kind == "raid" and not guide.wings:
            continue        # encounter blocks only: `--encounters` compiles them
        if world:
            try:
                for body in _bodies(guide):
                    body_names, body_spawns = check_world(body, world, uimap_index, problems)
                    names.update(body_names)
                    for entry, points in body_spawns.items():
                        spawns.setdefault(entry, points)
                    check_legs(body, body_spawns, args.mmaps, problems, runner)
                entrance = world.entrance(guide.map_id)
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
    ap.add_argument("--encounters", action="store_true",
                    help="compile the encounter blocks into the bot_encounter tables and the route lines into "
                         "bot_dungeon_route_pull and the passage lines into the bot_dungeon_passage tables instead of the guide steps "
                         "(--out default: build/dungeon-guides/bot_encounters.sql)")
    ap.add_argument("--corridor", action="store_true",
                    help="compile the corridor and avoid lines into bot_dungeon_corridor and bot_dungeon_avoid instead of the guide steps "
                         "(--out default: build/dungeon-guides/bots_2_data_bot_dungeon_corridor.sql)")
    ap.add_argument("--burst", action="store_true",
                    help="compile the burst lines into bot_dungeon_burst instead of the guide steps "
                         "(--out default: build/dungeon-guides/bots_2_data_bot_dungeon_burst.sql)")
    ap.add_argument("--guard", action="store_true",
                    help="compile the guard lines into bot_dungeon_guard instead of the guide steps "
                         "(--out default: build/dungeon-guides/bots_2_data_bot_dungeon_guard.sql)")
    ap.add_argument("--strike", action="store_true",
                    help="compile the strike lines into bot_dungeon_strike instead of the guide steps "
                         "(--out default: build/dungeon-guides/bots_2_data_bot_dungeon_strike.sql)")
    ap.add_argument("--phase", action="store_true",
                    help="compile the phase lines into bot_dungeon_phase instead of the guide steps "
                         "(--out default: build/dungeon-guides/bots_2_data_bot_dungeon_phase.sql)")
    ap.add_argument("--engine", default=None,
                    help="the engine's BotEncounter.cpp whose verb, selector, role and condition names the encounter "
                         "vocabulary is checked against (default: trinitycore/src/server/game/Bots/BotEncounter.cpp when "
                         "present)")
    args = ap.parse_args(argv)
    if args.encounters and args.out == ap.get_default("out"):
        args.out = os.path.join(_REPO, "build", "dungeon-guides", "bot_encounters.sql")

    if args.corridor and args.encounters:
        sys.exit("--corridor and --encounters write different files: run them apart")
    if args.corridor and args.out == ap.get_default("out"):
        args.out = os.path.join(_REPO, "build", "dungeon-guides", "bots_2_data_bot_dungeon_corridor.sql")

    window_word = "burst" if args.burst else "guard" if args.guard else None
    own_file = window_word or ("strike" if args.strike else "phase" if args.phase else None)
    if args.burst + args.guard + args.strike + args.phase + args.corridor + args.encounters > 1:
        sys.exit("--burst, --guard, --strike, --phase, --corridor and --encounters write different files: run them apart")
    if own_file and args.out == ap.get_default("out"):
        args.out = os.path.join(_REPO, "build", "dungeon-guides", f"bots_2_data_bot_dungeon_{own_file}.sql")

    if args.check and args.write:
        sys.exit("--check never writes --out; drop --write (or run --write, then --check)")
    if args.offline and args.write and not own_file:
        sys.exit("--offline compiles without the world DB: its SQL lacks bot_instance_route rows and is never "
                 "written; drop --offline")
    srcdir = os.path.abspath(args.dir)
    if not os.path.isdir(srcdir):
        sys.exit(f"no such directory: {_rel(srcdir)} (the guide files are dungeon_guides/*.guide)")
    if not any(n.endswith(GUIDE_SUFFIX) for n in os.listdir(srcdir)):
        sys.exit(f"no {GUIDE_SUFFIX} files under {_rel(srcdir)}/ - nothing to compile")

    problems = Problems()
    if args.encounters:
        return _finish(args, srcdir, *compile_encounters(srcdir, args, problems), problems)
    if window_word:
        return _finish_burst(args, srcdir, *compile_bursts(srcdir, args, problems, word=window_word), problems, window_word)
    if args.strike:
        return _finish_strike(args, srcdir, problems)
    if args.phase:
        return _finish_phase(args, srcdir, problems)
    if args.corridor:
        guides, sql = compile_corridors(srcdir, args, problems)
        return _finish_corridor(args, srcdir, guides, sql, problems)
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
            for body in _bodies(guide):
                legs = len(walk_legs(body, spawns))
                walks = sum(len(k.walks) for k in body.kills)
                tips = len(body.intro) + sum(len(k.tips) for k in body.kills)
                wing = f", raid finder wing {body.lfg_dungeon}" if body.kind == "wing" else ""
                print(f"  {body.name} (map {guide.map_id}{wing}): {len(body.kills)} kill, {walks} walk, {legs} leg"
                      f"{'' if args.offline else ' FOLLOWABLE'}, {len(body.uses)} use, "
                      f"{sum(len(g.uses) for g in body.gates)} gate use, {tips} tip  {_rel(guide.path)} "
                      f"sha {guide.sha[:12]}")
            if not args.offline:
                route = instance_route_rows(guide, names, spawns, entrance)
                print(f"    bot_instance_route: {len(route)} row(s) "
                      f"({', '.join(f'{r[6]} {fnum(r[1])},{fnum(r[2])}' for r in route)})")

    return _write_or_check(args, sql, out, len(compiled))


def compile_encounters(srcdir, args, problems, db2_loader=None):
    """-> (guides with encounter blocks, sql or None); problems collects every refusal."""
    guides = [g for g in load_guides(srcdir, problems) if g.encounters or any(b.routes for b in _bodies(g))]
    check_encounter_ids(guides, problems)
    if not args.offline and guides:
        try:
            world = World(args.db)
            check_encounters_world(guides, world, (db2_loader or load_db2_tables)(), problems)
            check_routes_world(guides, world, problems)
        except cg.tcworld.DbError as exc:
            problems.add(guides[0].path, 1, str(exc))
    engine = args.engine or (ENGINE_DEFAULT if os.path.exists(ENGINE_DEFAULT) else None)
    if engine:
        check_engine(engine, problems)
    elif not args.offline:
        problems.add(srcdir, 1, "no engine BotEncounter.cpp to check the tactic vocabulary against (--engine)")
    return guides, None if problems else encounter_sql(guides)


def compile_corridors(srcdir, args, problems):
    """-> (the dungeon guides, sql or None); a guide without corridor lines still deletes its map's rows."""
    guides = [g for g in load_guides(srcdir, problems) if g.kind == "dungeon"]
    if not args.offline:
        world = World(args.db)
        for g in guides:
            if not g.corridor and not g.avoids:
                continue
            wanted = {sp for r in g.routes for sp in r.spawns} | {sp for a in g.avoids for sp in a.spawns}
            try:
                check_corridor_world(g, world.creature_spots(g.map_id, wanted), problems)
            except cg.tcworld.DbError as exc:
                problems.add(g.path, 1, str(exc))
    return guides, None if problems else corridor_sql(guides)


def _finish_corridor(args, srcdir, guides, sql, problems):
    if problems:
        problems.print()
        print(f"{len(problems)} refusal(s) - nothing written")
        return 1
    if not args.quiet:
        print(f"dir   : {_rel(srcdir)}/" + ("  (OFFLINE: no world DB checks)" if args.offline else ""))
        for g in guides:
            for route in sorted({c.route for c in g.corridor} | {a.route for a in g.avoids}):
                points = [c for c in g.corridor if c.route == route]
                print(f"  {g.name} (map {g.map_id}) {_route_text(g, route)}: {len({c.pull for c in points})} pulls, {len(points)} points, "
                      f"{sum(len(a.spawns) for a in g.avoids if a.route == route)} avoided spawns  {_rel(g.path)}")
    return _write_or_check(args, sql, os.path.abspath(args.out), sum(bool(g.corridor or g.avoids) for g in guides))


def _finish(args, srcdir, guides, sql, problems):
    if problems:
        problems.print()
        print(f"{len(problems)} refusal(s) - nothing written")
        return 1
    out = os.path.abspath(args.out)
    if not args.quiet:
        print(f"dir   : {_rel(srcdir)}/" + ("  (OFFLINE: no world DB or DB2 checks)" if args.offline else ""))
        for g in guides:
            for enc in g.encounters:
                units = ", ".join(f"{len(v)} {k}" for k, v in enc.units.items())
                print(f"  encounter {enc.id} {enc.label} (map {g.map_id}, {_rel(g.path)}): {units}; {len(enc.soaks)} soak, "
                      f"{len(enc.walk_outs)} walk_out, {len(enc.raid_cooldowns)} raid_cooldown, {len(enc.tactics)} tactic"
                      f"{', arena' if enc.arena else ''}{', no_go' if enc.no_go else ''}{', stand' if enc.stand else ''}{', carried' if enc.carried else ''}"
                      f"{', tank_swap' if enc.tank_swap else ''}{', shield' if enc.shield else ''}"
                      f"{', tanks ' + enc.tanks[1] if enc.tanks else ''}"
                      f"{f', {len(enc.tank_soaks)} tank_soak' if enc.tank_soaks else ''}"
                      f"{f', {len(enc.covers)} cover' if enc.covers else ''}"
                      f"{f', {len(enc.still_homes)} still_home' if enc.still_homes else ''}"
                      f"{f', {len(enc.tank_ats)} tank_at' if enc.tank_ats else ''}"
                      f"{', stand between' if enc.stand_pair else ''}"
                      f"{f', {len(enc.hazards)} hazard' if enc.hazards else ''}{f', {len(enc.swims)} swim' if enc.swims else ''}")
    return _write_or_check(args, sql, out, sum(len(g.encounters) for g in guides))


def _write_or_check(args, sql, out, count):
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
                print(f"check: {_rel(out)} is up to date ({count} guide(s) or encounter(s))")
            else:
                print(f"check: {_rel(out)} does not exist yet - nothing stale; run --write to create it")
            return 0
        finally:
            os.unlink(tmp)

    if args.write:
        atomic_write(out, sql, newline="\n")
        print(f"wrote {_rel(out)} ({count} guide(s) or encounter(s))")
    else:
        print(f"out   : {_rel(out)} not written (report only - pass --write)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
