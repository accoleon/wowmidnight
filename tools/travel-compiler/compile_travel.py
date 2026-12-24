#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["click>=8.1,<9"]
# ///
"""compile_travel -- LibRover travel data -> the `characters` migration for bot_travel_edge + its bot_condition gates.

Contract: docs/librover-port.md, "Compiled tables".

    tools/travel-compiler/compile_travel.py --out build/travel-edges [--db "<mysql cmd>"]    # default: tc-probe's snapshot

Reads data_transit.lua / data_dungeons.lua / data_items.lua from the client's LibRover-1.0 directory, converts
UiMap percentages to world coordinates with the guide compiler's code (tools/guide-compiler/compile_guides.py),
compiles every `cond` with the guide compiler's one condition parser to `bot_condition` rows (item 745; an atom it
cannot type stays an `unparsed` row and is listed in unparsed.tsv), cross-checks each edge against the world DB
(creature/gameobject/areatrigger/spell/item), and writes

    <out>/characters_bot_travel_edges.sql   DELETE of the compiled ids (EDGE_IDS, GREENBORDER_IDS, GATE_IDS) + INSERTs
    <out>/report.md                          counts by kind/reason/zone, the unparsed gate atoms
    <out>/unparsed.tsv                       gate_id, first source line, unparsed atom
    <out>/dropped.tsv                        one row per edge not emitted: reason, kind, zone, src_line, title
    <out>/defects.tsv                        tc-probe's findings per edge (an event-only db_ref is gated, not listed)
    <out>/characters_bot_guide_step_defect.sql   the dead-target rows (owner 'travel')

The output is derived from licensed addon data: it goes to the git-ignored build/ tree, never into the repo.
"""

from __future__ import annotations

import bisect
import importlib.util
import json
import math
import re
import os
import subprocess
import sys
import zlib
from collections import Counter, defaultdict
from pathlib import Path

import click

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import travel_data as D          # noqa: E402
import travel_db as DB           # noqa: E402
import travel_meta as M          # noqa: E402
sys.path.insert(0, str(HERE.parent / "tc-probe"))
import defects as tcdefects      # noqa: E402
import snapshot as tcsnapshot    # noqa: E402
import world as tcworld          # noqa: E402

KIND_NAMES = {1: "portal", 2: "spellclick", 3: "areatrigger", 4: "gossip", 5: "ship", 6: "zeppelin", 7: "tram",
              8: "teleport spell", 9: "item", 10: "dungeon/raid entrance", 11: "taxi",
              12: "border", 13: "floorcrossing"}
HINT_KIND = {"portal": 1, "ship": 5, "zeppelin": 6, "tram": 7, "spell": 8, "item": 9, "dungeon": 10, "taxi": 11,
             "border": 12, "floorcrossing": 13}
REF_TYPE = {"creature": 1, "gameobject": 2, "spell": 3, "areatrigger": 4, "item": 5}
LIBROVER_SUB = Path("Interface/AddOns/ZygorGuidesViewer/Libs-Retail/LibRover-1.0")
TALK_WORDS = ("talk", "tell", "choose", "gossip", "speak")
# item 748: words of a title that never name the object or NPC it means
TITLE_STOP = frozenset("the a an to of and on in at inside building top tent travel teleport choose leave enter back from "
                       "into up down downstairs upstairs room tell him her it ask click talk speak use take ride walk "
                       "select gossip".split())
WALK_WORDS = ("walk",)


# --- environment ----------------------------------------------------------------------------------------

def repo_root():
    return HERE.parents[1]


def runtime_root():
    """The checkout that holds client/ and data/ (a worktree has none: use the main checkout)."""
    here = repo_root()
    if (here / "client").exists():
        return here
    common = subprocess.run(["git", "-C", str(here), "rev-parse", "--git-common-dir"], capture_output=True,
                            text=True).stdout.strip()
    return (Path(common) if os.path.isabs(common) else here / common).resolve().parent


def load_guide_compiler():
    path = repo_root() / "tools" / "guide-compiler" / "compile_guides.py"
    spec = importlib.util.spec_from_file_location("compile_guides", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["compile_guides"] = mod
    spec.loader.exec_module(mod)
    return mod


# --- geometry / zones -----------------------------------------------------------------------------------

class Resolver:
    """LibRover `Zone/floor x,y` -> (map, world x, world y) through the guide compiler's functions."""

    def __init__(self, cg, client_dir, dbc_dir):
        self.cg = cg
        self.librover = cg.load_librover(client_dir)
        if not self.librover:
            raise click.ClickException(f"LibRover data.lua zone table not found under {client_dir}")
        # the guide compiler's reader misses rows that carry extra fields (`c=`, `instance=`: Player House): add them
        own, self.map_lines = D.parse_mapids(os.path.join(client_dir, cg.LIBROVER_REL), [])
        for nm, floors in own.items():
            have = self.librover.setdefault(nm, {})
            for k, v in floors.items():
                have.setdefault(k, v)
        self.overrides = cg.load_zone_overrides()
        self.index = cg.load_uimap_index(dbc_dir)
        if not self.index:
            raise click.ClickException(f"UiMap index unavailable (DB2 dir {dbc_dir})")
        # LibRover data.FloorByID: UiMap id -> floor number (the `Name/floor` the engine keys a node by)
        self.floor_by_id = {ui: fl for floors in self.librover.values() for fl, ui in floors.items() if fl != "default"}
        self._at = {}

    def resolve_ui(self, node, lua=False):
        """(map, x, y, uimap) or an error string.  `lua=True` reads a floor-less name the way LibRover does (the
        name's `default` floor, else its lowest), as the walk-graph rows must; the default keeps the guide compiler's."""
        ui = node.ui
        if ui is None and lua:
            ui = self.zone_ui(node.zone, node.floor)
        elif ui is None:
            ui, _how = self.cg.resolve_zone(node.zone, node.floor, "", self.librover, self.overrides)
        if ui is None:
            return f"zone unresolved: {node.zone}/{node.floor if node.floor is not None else '-'}"
        got = self.cg.uimap_world(self.index, ui, node.x, node.y)
        if not got:
            return f"UiMap {ui} has no world rectangle ({node.zone})"
        return (got[0], got[1], got[2], ui)

    def resolve(self, node):
        """(map, x, y) or an error string."""
        got = self.resolve_ui(node)
        return got if isinstance(got, str) else got[:3]

    def zone_ui(self, zone, floor=None):
        """UiMap id of a LibRover `Name` / `Name/floor`, or None.  A floor-less name takes its `default` floor, else its
        lowest (the comment above data.MapIDsByName); a zone the table lacks falls to the guide compiler's rules."""
        floors = self.librover.get(zone)
        if floors is None:
            stripped = self.cg.strip_lone_capital(zone)
            floors = self.librover.get(stripped) if stripped else None
        if floors:
            real = {k: v for k, v in floors.items() if k != "default"}
            f = floor if floor is not None else floors.get("default", min(real) if real else None)
            if f in real:
                return real[f]
        ui, _how = self.cg.resolve_zone(zone, floor, "", self.librover, self.overrides)
        return ui

    def uimap_at(self, map_id, x, y):
        """The UiMap whose world rectangle holds (map, x, y): the smallest one that is a LibRover floor, else the
        smallest of any.  None when the map has no UiMap assignment there.  The guide compiler offers no reverse
        lookup, so this walks its `by_map` / `by_uid_map` index."""
        key = (map_id, round(x, 1), round(y, 1))
        if key in self._at:
            return self._at[key]
        best = None
        for ui in self.index["by_map"].get(map_id, ()):
            a = self.index["by_uid_map"].get((ui, map_id))
            if not a:
                continue
            _m, _a, _b, _c, _d, r0x, r0y, r1x, r1y = a
            if min(r0x, r1x) <= x <= max(r0x, r1x) and min(r0y, r1y) <= y <= max(r0y, r1y):
                cand = (0 if ui in self.floor_by_id else 1, abs((r1x - r0x) * (r1y - r0y)), ui)
                if best is None or cand < best:
                    best = cand
        self._at[key] = best[2] if best else None
        return self._at[key]

    def floor_of(self, ui):
        return self.floor_by_id.get(ui) if ui is not None else None


def dist(ax, ay, bx, by):
    return math.hypot(ax - bx, ay - by)


# --- DB cross-check -------------------------------------------------------------------------------------

class Radii:
    def __init__(self, src=25.0, dst=400.0, trigger_slack=15.0, dungeon_src=80.0, spell_dst=150.0,
                 item_dst=300.0, taxi_src=200.0, taxi_match=100.0, taxi_sub=10.0):
        self.taxi_src, self.taxi_match, self.taxi_sub = taxi_src, taxi_match, taxi_sub
        self.src, self.dst, self.trigger_slack = src, dst, trigger_slack
        self.dungeon_src, self.spell_dst, self.item_dst = dungeon_src, spell_dst, item_dst


class Match:
    def __init__(self, kind, ref_type, ref_id, spell=None, dst=None, basis="", gossip=None):
        self.kind, self.ref_type, self.ref_id, self.spell, self.dst, self.basis = kind, ref_type, ref_id, spell, dst, basis
        self.gossip = gossip              # kind 4: (MenuID, OptionID) the bot selects


# --- gossip option resolution (item 748) ---------------------------------------------------------------------

GOSSIP_EFFECT_ACTIONS = (62, 11, 85, 134)    # SMART_ACTION_TELEPORT, CAST, SELF_CAST, INVOKER_CAST
GOSSIP_STOP = frozenset("a an the to of and or in on at for with by from talk tell choose gossip speak ask select take "
                        "use go me i you your my".split())
COLOR_RE = re.compile(r"\|c[0-9a-fA-F]{8}|\|r|\|T[^|]*\|t|\|A[^|]*\|a", re.I)
QUEST_PREFIX_RE = re.compile(r"^\s*\((?:quest|quests|repeatable|daily|weekly|campaign)\)\s*", re.I)
QUOTE_RES = (re.compile(r'"([^"]+)"'), re.compile(r"(?<!\w)'([^']+)'(?!\w)"))


def gossip_norm(text):
    t = COLOR_RE.sub("", str(text or ""))
    t = QUEST_PREFIX_RE.sub("", t)
    return " ".join(w for w in re.sub(r"[^0-9a-z]+", " ", t.lower()).split() if w != "the")


def gossip_words(text):
    return {w for w in gossip_norm(text).split() if w not in GOSSIP_STOP}


def gossip_quote(title):
    for rx in QUOTE_RES:
        m = rx.search(title)
        if m:
            return m.group(1)
    return None


def gossip_hits(title, options):
    """options: [(OptionID, OptionText, ActionMenuID)] of one menu -> the options the title names (may be several)."""
    opts = [(o, gossip_norm(o[1])) for o in options]
    opts = [(o, t) for o, t in opts if t]
    if not opts:
        return []
    quote = gossip_quote(title)
    if quote:
        q, qw = gossip_norm(quote), gossip_words(quote)
        hit = [o for o, t in opts if t == q] or [o for o, t in opts if q in t or t in q]
        if not hit and qw:           # last tier: every content word of the quote is in the option (or the reverse)
            hit = [o for o, t in opts if qw <= gossip_words(t) or (gossip_words(t) and gossip_words(t) <= qw)]
        return hit
    if len(opts) == 1:
        return [opts[0][0]]
    tw = gossip_words(title)
    score = [(len(tw & gossip_words(t)), o) for o, t in opts]
    best = max(sc for sc, _ in score)
    return [o for sc, o in score if sc == best] if best else []


def gossip_resolve(facts, entry, title):
    """The (MenuID, OptionID) a bot selects on creature `entry` for an edge titled `title`, or a drop reason."""
    menus = facts.gossip_menus.get(entry)
    if not menus:
        return "creature has no gossip menu"
    scripted = entry in facts.script_names
    reasons = []
    found = []
    for menu in menus:
        hits = gossip_hits(title, facts.gossip_options.get(menu, ()))
        if not hits:
            # a match only in a sub-menu (<= 2 levels below the root menu) is not reachable by one select
            sub = [a for _, _, a in facts.gossip_options.get(menu, ()) if a and a != menu]
            sub += [a2 for a in list(sub) for _, _, a2 in facts.gossip_options.get(a, ()) if a2 and a2 != menu]
            reasons.append("gossip option in sub-menu" if any(gossip_hits(title, facts.gossip_options.get(a, ()))
                                                              for a in sub) else "no matching gossip option")
            continue
        good = [(menu, o[0]) for o in hits
                if scripted or facts.gossip_actions.get((entry, menu, o[0]), set()) & set(GOSSIP_EFFECT_ACTIONS)]
        if not good:
            reasons.append("gossip option has no teleport/cast action")
        found += good
    if len(found) == 1:
        return found[0]
    if found:
        return "ambiguous gossip option"
    for r in ("gossip option has no teleport/cast action", "gossip option in sub-menu"):
        if r in reasons:
            return r
    return reasons[0]


def title_words(text):
    return {w for w in re.findall(r"[a-z']+", text.lower().replace("\\n", " ")) if w not in TITLE_STOP and len(w) > 2}


ACTION_VERBS = ("click", "talk", "speak", "use", "take", "ride", "walk", "enter", "jump", "go", "fly", "step", "board")


def name_matches(title, name):
    """Item 748: an action title ('Click the Portal to X') names its object or NPC, which must share a word with it; an
    untitled edge or a title that is no action ('You must be at least 10 ...') relies on its teleport check."""
    first = (re.findall(r"[a-z]+", title.lower()) or [""])[0]
    return first not in ACTION_VERBS or bool(title_words(title) & title_words(name or ""))


def names_object(title, name):
    """Item 748: an action title that shares a word with the name - what a C++-scripted teleport needs to count."""
    first = (re.findall(r"[a-z]+", title.lower()) or [""])[0]
    return first in ACTION_VERBS and bool(title_words(title) & title_words(name or ""))


def spell_reaches(facts, spell, dmap, dx, dy, radius):
    """True if spell_target_position puts `spell` within `radius` of (dmap, dx, dy); None if it has no row."""
    rows = facts.spell_targets.get(spell)
    if not rows:
        return None
    return any(m == dmap and dist(x, y, dx, dy) <= radius for m, x, y in rows)


def zone_key(name, cg):
    return (cg.strip_lone_capital(name) or name).lower()


class Matcher:
    def __init__(self, facts, radii, cg, permissive=False):
        self.f, self.r, self.cg = facts, radii, cg
        self.permissive = permissive          # --no-db: everything matches (report-only run)

    # portals, spellclicks, areatriggers, gossip, dungeon entrances
    def portal(self, hint, title, S, Dst, dst_unknown=False):
        if self.permissive:
            return Match(1, 2, 0, None, None, "no-db")
        sm, sx, sy = S
        dm, dx, dy = Dst
        r = self.r
        radius = r.dungeon_src if hint == "dungeon" else r.src
        tl = title.lower()
        cands = {"go": [], "click": [], "gossip": [], "trig": []}
        rejected = 0                     # facts near the source whose teleport target is elsewhere
        no_teleport = 0                  # item 748: objects / clicks with no spell, or a spell with no target
        misnamed = 0                     # item 748: candidates whose name shares no word with the title
        gossip_why = {}                  # item 748: reason a gossip creature near the source was rejected -> distance
        for d, (entry, spell) in self.f.gameobjects.near(sm, sx, sy, radius):
            ok = spell_reaches(self.f, spell, dm, dx, dy, r.dst) if spell else None
            if ok is False:
                rejected += 1
                continue
            if ok is None and not (spell in self.f.spell_scripts and names_object(title, self.f.go_names.get(entry))):
                no_teleport += 1          # a C++ spell script counts only for an object the action title names
                continue
            if not name_matches(title, self.f.go_names.get(entry)):
                misnamed += 1
                continue
            cands["go"].append((d, Match(1, REF_TYPE["gameobject"], entry, spell, None, "gameobject")))
        for d, (entry, flags, spells) in self.f.creatures.near(sm, sx, sy, radius):
            if "spellclick" in flags:
                known = [s for s in spells if self.f.spell_targets.get(s)]
                chosen = next((s for s in known if spell_reaches(self.f, s, dm, dx, dy, r.dst)), None)
                if chosen is None and not known and names_object(title, self.f.npc_names.get(entry)):
                    chosen = next((s for s in spells if s in self.f.spell_scripts), None)
                if chosen is None:
                    if known:
                        rejected += 1
                    else:
                        no_teleport += 1
                    continue
                if not name_matches(title, self.f.npc_names.get(entry)):
                    misnamed += 1
                    continue
                cands["click"].append((d, Match(2, REF_TYPE["creature"], entry, chosen, None, "spellclick creature")))
            elif "gossip" in flags and any(w in tl for w in TALK_WORDS):
                g = gossip_resolve(self.f, entry, title)
                if isinstance(g, str):
                    gossip_why.setdefault(g, d)
                elif not (names_object if entry in self.f.script_names else name_matches)(title, self.f.npc_names.get(entry)):
                    misnamed += 1                 # a C++ gossip script counts only for an NPC the action title names
                else:
                    cands["gossip"].append((d, Match(4, REF_TYPE["creature"], entry, None, None, "gossip creature",
                                                     gossip=g)))
        for d, (tid, extent, tm, tx, ty) in self.f.triggers.near(sm, sx, sy, radius + 60.0):
            if d > extent + r.trigger_slack + (radius if hint == "dungeon" else 0.0):
                continue
            if (not dst_unknown and (tm != dm or dist(tx, ty, dx, dy) > r.dst)):
                if self.trigger_chain(tm, (tx, ty), S, Dst) is None:
                    rejected += 1
                    continue
                cands["trig"].append((d, Match(3, REF_TYPE["areatrigger"], tid, None, None, "areatrigger chain")))
                continue
            cands["trig"].append((d, Match(3, REF_TYPE["areatrigger"], tid, None, (tm, tx, ty), "areatrigger")))
        if any(w in tl for w in WALK_WORDS):
            order = ("trig", "go")          # a walk-in: never a click/gossip creature
        elif any(w in tl for w in TALK_WORDS):
            order = ("gossip", "click", "go", "trig")
        else:
            order = ("go", "click", "trig", "gossip")
        for key in order:
            if cands[key]:
                return min(cands[key], key=lambda t: t[0])[1]
        if dst_unknown:
            return "no areatrigger/portal near the dungeon entrance"
        if gossip_why:
            return min(gossip_why, key=gossip_why.get)
        if misnamed:
            return "no object/NPC near source whose name matches the title"
        if rejected:
            return "portal fact near source, but its teleport target is elsewhere"
        if no_teleport:
            return "object/click near source has no teleport (no spell, or a spell with no target)"
        return NO_SPAWN

    def trigger_chain(self, mid, landing, S, Dst):
        """Item 703: a trigger into an intermediate map `mid` (the Deeprun Tram's 369), landing at `landing`, that is
        crossed to another of `mid`'s exit triggers: Dst is within the dst radius of that exit's target (and the target is
        not back at the source), or Dst is on `mid` within the dst radius of the exit itself (LibRover's `Deeprun Tram/1`)
        and the exit is not at the landing.  Only a map that is not a continent is crossed (Map.db2 MapType != 1), so the
        reverse - a trigger onto Eastern Kingdoms and a walk to the tram's Ironforge trigger - is no chain.  Returns that
        exit trigger's id, or None."""
        sm, sx, sy = S
        dm, dx, dy = Dst
        if mid == sm or mid not in self.f.crossable_maps:
            return None
        r = self.r.dst
        for tid, ex, ey, tm, tx, ty in self.f.trigger_exits.get(mid, ()):
            if mid != dm and tm == dm and dist(tx, ty, dx, dy) <= r and not (tm == sm and dist(tx, ty, sx, sy) <= r):
                return tid
            if mid == dm and dist(ex, ey, dx, dy) <= r and dist(ex, ey, *landing) > r:
                return tid
        return None

    def transport(self, hint, src_zone, dst_zone):
        a, b = zone_key(src_zone, self.cg), zone_key(dst_zone, self.cg)
        for entry, name in self.f.transports:
            n = name.lower()
            if a in n and b in n:
                return Match(HINT_KIND[hint], REF_TYPE["gameobject"], entry, None, None, "transport by name")
        return Match(HINT_KIND[hint], REF_TYPE["gameobject"], 0, None, None, "transport unverified (no route name)")

    def spell(self, spell, Dst):
        if self.permissive:
            return Match(8, 3, spell, spell, None, "no-db")
        dm, dx, dy = Dst
        ok = spell_reaches(self.f, spell, dm, dx, dy, self.r.spell_dst)
        if ok is None:
            return "spell has no spell_target_position"
        if not ok:
            return "spell target position far from LibRover destination"
        return Match(8, REF_TYPE["spell"], spell, spell, None, "spell_target_position")

    def item(self, item, Dst):
        if self.permissive:
            return Match(9, 5, item, None, None, "no-db")
        dm, dx, dy = Dst
        spells = self.f.item_spells.get(item)
        if not spells:
            return "item has no use-spell in DB2 ItemEffect"
        best = None
        rows_seen = False
        for s in spells:
            ok = spell_reaches(self.f, s, dm, dx, dy, self.r.item_dst)
            if ok is None:
                best = best or s
            else:
                rows_seen = True
                if ok:
                    best = s
                    break
        else:
            if rows_seen and best is None:
                return "item spell target position far from LibRover destination"
        return Match(9, REF_TYPE["item"], item, best, None, "item use-spell")


# --- compile --------------------------------------------------------------------------------------------

class Row:
    """One emitted edge."""
    __slots__ = ("kind", "src", "dst", "two_way", "faction", "gate", "ref_type", "ref_id", "spell", "cost",
                 "title", "src_line", "gate_id", "content_key", "taxi_src", "taxi_dst", "key_text", "gate_src",
                 "src_ui", "src_floor", "dst_ui", "dst_floor", "src_z", "dst_z", "title_btoa", "src_radius",
                 "dst_radius", "src_indoors", "dst_indoors", "src_regionradius", "dst_regionradius", "walk_mode",
                 "region_tag", "walk_extra", "gossip_menu_id", "gossip_option_id", "taxi_sub")

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))


# Item 745: a gate is True (ungated), False (dead: the edge is dropped) or `bot_condition` rows - the guide
# compiler's one condition parser (compile_guides.compile_condition) reads LibRover's `cond`, so a travel gate
# and a guide step's `|only if` are the same rows, evaluated by the same C++. An `unparsed` row keeps the gate
# closed at runtime and is listed in unparsed.tsv with its source line.
COND_COLS = ("alt", "kind", "arg1", "arg2", "arg3", "op", "negate", "raw")


def cond_row(kind, arg1=None):
    return {"alt": 0, "kind": kind, "arg1": arg1, "arg2": None, "arg3": None, "op": None, "negate": 0, "raw": None}


def gate_and(parts):
    """AND of gates: each alt of one ANDed with each alt of the next."""
    alts = [[]]
    for g in parts:
        if g is False:
            return False
        if g is True:
            continue
        by = defaultdict(list)
        for r in g:
            by[r["alt"]].append(r)
        alts = [a + b for a in alts for b in by.values()]
    if alts == [[]]:
        return True
    out = []
    for i, alt in enumerate(alts):
        seen = set()
        for r in alt:
            k = tuple(r[c] for c in COND_COLS[1:])
            if k not in seen:
                seen.add(k)
                out.append(dict(r, alt=i))
    return out


def gate_key(gate):
    """A gate's canonical text (dedupe; its id is compile_guides.condition_id of the same text)."""
    if isinstance(gate, bool):
        return str(gate)
    return "[" + ",".join(sorted(json.dumps([r[c] for c in COND_COLS], separators=(",", ":")) for r in gate)) + "]"


def gate_unparsed(gate):
    return [] if isinstance(gate, bool) else [r["raw"] for r in gate if r["kind"] == "unparsed"]


class CondCompiler:
    """A LibRover cond -> (gate, used) through compile_guides.compile_condition (`used` stays for the report's
    constants table; constants now fold inside the parser)."""

    def __init__(self, cg):
        self.cg = cg

    def translate(self, lua):
        return self.cg.compile_condition(lua), set()


def load_edges(libdir, overlay=None, applied=None, overlay_errors=None, aliases=None):
    aliases, errors, parsed = ({} if aliases is None else aliases), [], []
    hold_t, hold_d = {}, {}
    for fname, hold in (("data_transit.lua", hold_t), ("data_dungeons.lua", hold_d)):
        parsed.append((fname, D.parse_dsl_file(str(libdir / fname), None, aliases, hold, errors)))
    edges = []
    for fname, rows in parsed:
        edges += D.build_edges(rows, fname, aliases)
    edges += D.item_edges(D.parse_items(str(libdir / "data_items.lua"), errors), "data_items.lua", aliases)
    if overlay:
        edges = apply_overlay(edges, aliases, overlay, applied if applied is not None else [],
                              overlay_errors if overlay_errors is not None else [])
    return edges, errors


def apply_overlay(edges, aliases, overlay, applied, errors):
    """Overlay rows (travel_meta.load_overlay) applied after parse, before match/emit.  `expect` guards drop/replace."""
    for n, r in enumerate(overlay, 1):
        where = r.get("_where", r["id"])
        fname, _, ln = r["target"].rpartition(":")
        line = int(ln)
        hits = [e for e in edges if e.file == fname and e.line == line]
        op = r["op"]
        if op in ("drop", "replace"):
            if not hits:
                errors.append(f"{where}: {r['target']} is not a compiled row in the pinned data (stale overlay)")
                continue
            if M.text_hash(hits[0].text) != r["expect"]:
                errors.append(f"{where}: {r['target']} text no longer equals the row `{r['id']}` expects "
                              f"(sha256 {M.text_hash(hits[0].text)[:12]}, expected {r['expect'][:12]}); stale overlay")
                continue
        if op in ("replace", "add") and fname == "data_items.lua":
            errors.append(f"{where}: replace/add supports DSL files only (data_transit/data_dungeons), not {fname}")
            continue
        new = []
        if op in ("replace", "add"):
            try:
                nodes, dop, opts = D.parse_row(r["row"])
            except ValueError as exc:
                errors.append(f"{where}: row does not parse: {exc}")
                continue
            efile, eline = (fname, line) if op == "replace" else ("overlay", n)
            new = D.build_edges([(eline, r["row"], nodes, dop, opts)], efile, aliases)
            if not new:
                errors.append(f"{where}: row yields no edge")
                continue
            for e in new:                   # item 1150: the floor heights an overlay row pins (NULL = unknown)
                e.src_z, e.dst_z = r.get("src_z"), r.get("dst_z")
        if op in ("drop", "replace"):
            ids = {id(h) for h in hits}
            pos = next(i for i, e in enumerate(edges) if id(e) in ids)
            edges = [e for e in edges if id(e) not in ids]
            edges[pos:pos] = new
        else:
            edges = edges + new
        applied.append((r["id"], r["op"], r["target"], r["reason"]))
    return edges


def translate_all(edges, translator):
    """Translate every non-skipped edge's cond. Returns (gate by edge index, used-consts by edge index,
    unparsed: [(src_line, cond, [unparsed atom texts])])."""
    gates, used, unparsed = {}, {}, []
    cache = {}
    for i, e in enumerate(edges):
        if e.skip:
            continue
        cond = e.cond
        if not cond or not cond.strip():
            gates[i], used[i] = True, set()
            continue
        if cond not in cache:
            cache[cond] = translator.translate(cond)
        gates[i], used[i] = cache[cond]
        if gate_unparsed(gates[i]):
            unparsed.append((e.src_line, cond, gate_unparsed(gates[i])))
    return gates, used, unparsed


def annotate_ends(r, resolver, src_node=None, dst_node=None):
    """src_ui/src_floor/dst_ui/dst_floor of an emitted row (item 701): the UiMap the source row names, else the one
    that holds the world point (Resolver.uimap_at).  Left None when neither gives one."""
    for side, node, pt in (("src", src_node, r.src), ("dst", dst_node, r.dst)):
        if pt is None or pt[0] is None:
            continue
        ui = None
        if node is not None and hasattr(resolver, "resolve_ui"):
            got = resolver.resolve_ui(node)
            ui = None if isinstance(got, str) else got[3]
        if ui is None and hasattr(resolver, "uimap_at"):
            ui = resolver.uimap_at(pt[0], pt[1], pt[2])
        setattr(r, side + "_ui", ui)
        setattr(r, side + "_floor", resolver.floor_of(ui) if hasattr(resolver, "floor_of") else None)


def compile_edges(edges, gates, used, resolver, matcher, cg):
    rows, drops = [], []         # drops: (reason, kind_hint, zone, src_line, title)
    stats = Counter()
    const_hits = defaultdict(lambda: Counter())   # name -> {'killed': n, 'touched': n}
    basis = Counter()

    def gap_of(e):
        zones = " ".join(n.zone for n in (e.src, e.dst) if n is not None)
        return M.gap_class(e.title, zones, e.text, e.spell)

    def drop(reason, e, zone="", S=None):
        drops.append((reason, e.kind_hint, zone, e.src_line, e.title, S, gap_of(e)))

    for i, e in enumerate(edges):
        if e.skip:
            drops.append(("skipped: " + e.skip, e.kind_hint, "", e.src_line, e.title, None, gap_of(e)))
            continue
        stats["parsed:" + e.kind_hint] += 1
        gate = gates[i]
        for name in used[i]:
            const_hits[name]["touched"] += 1
        if gate is False:
            for name in used[i]:
                const_hits[name]["killed"] += 1
            drop("gate is constant false: " + (",".join(sorted(used[i])) or "condition"), e,
                 (e.dst.zone if e.dst else ""))
            continue
        # coordinates
        S = None
        if e.src is not None:
            S = resolver.resolve(e.src)
            if isinstance(S, str):
                drop(S, e, e.src.zone)
                continue
        dst_unknown = bool(e.kind_hint == "dungeon" and e.dst.x == 0.0 and e.dst.y == 0.0)
        Dst = resolver.resolve(e.dst)
        if isinstance(Dst, str):
            if not dst_unknown:
                drop(Dst, e, e.dst.zone)
                continue
            Dst = (None, 0.0, 0.0)           # a dungeon (0,0) destination comes from the areatrigger target
        elif dst_unknown:
            Dst = (None, 0.0, 0.0)
        zone = (e.src or e.dst).zone
        # DB cross-check
        if e.kind_hint in ("portal", "dungeon"):
            m = matcher.portal(e.kind_hint, e.title, S, Dst, dst_unknown)
        elif e.kind_hint in ("ship", "zeppelin", "tram"):
            m = matcher.transport(e.kind_hint, e.src.zone, e.dst.zone)
        elif e.kind_hint == "spell":
            m = matcher.spell(e.spell, Dst)
        elif e.spell and not e.item:
            m = matcher.spell(e.spell, Dst)
        else:
            m = matcher.item(e.item, Dst)
        if isinstance(m, str):
            drop(m, e, zone, S)
            continue
        kind = 10 if e.kind_hint == "dungeon" else m.kind
        if e.kind_hint == "item" and e.spell and not e.item:
            kind = 8
        dst = m.dst if (m.dst and dst_unknown) else Dst
        if dst_unknown and not m.dst:
            drop("dungeon destination unresolved (0,0 and no areatrigger target)", e, zone)
            continue
        two_way = e.two_way
        if two_way and e.kind_hint in ("portal", "dungeon"):
            back = matcher.portal(e.kind_hint, e.title, dst, S)
            if isinstance(back, str):
                two_way = False
                stats["two_way demoted (no reverse DB fact)"] += 1
        g = gate
        spell = m.spell
        if kind == 8 and (e.spell or spell):
            g = gate_and([[cond_row("spell_known", e.spell or spell)], g])
        basis[m.basis] += 1
        row = Row(kind=kind, src=S, dst=dst, two_way=two_way, faction=e.faction, gate=g,
                  ref_type=m.ref_type, ref_id=m.ref_id, spell=e.spell if e.spell else spell,
                  cost=e.cost, title=e.title, src_line=e.src_line, key_text=e.text, src_z=e.src_z, dst_z=e.dst_z)
        if m.gossip:
            row.gossip_menu_id, row.gossip_option_id = m.gossip
        annotate_ends(row, resolver, e.src, None if (dst_unknown or m.dst) else e.dst)
        rows.append(row)
        stats["emitted_kind:%d" % kind] += 1
    return rows, drops, stats, const_hits, basis


TAXI_FILE = "LibTaxi/data.lua"


def taxi_cond_gate(tp, translator):
    """The taxipoints row's gate: quest=/questKnown= -> quest_completed, a cond_fun literal through the translator.
    Returns (gate, why-dropped|None)."""
    parts = []
    for key in ("quest", "questKnown"):
        q = tp.num(key)
        if q:
            parts.append([cond_row("quest_completed", q)])
    cf = tp.f.get("cond_fun")
    if cf:
        m = re.fullmatch(r"function\(\)\s*(.*?)\s*end", cf, re.S)
        if not m:
            return None, "taxi cond_fun is not a function literal"
        g, _used = translator.translate(m.group(1))
        if g is False:
            return None, "gate is constant false: taxi cond_fun"
        parts.append(g)
    return gate_and(parts), None


# item 699: a map with fewer creature spawns than this is content the world DB does not have (Nazjatar,
# The Emerald Dream: 0; Zereth Mortis, Voidstorm: single digits); a partly spawned zone (Harandar) has 150+.
MIN_MAP_SPAWNS = 100


def taxi_gap_class(facts, npc, S):
    """The gap class of a LibTaxi flight master with no spawn (item 699): the map has no content, the row names
    no npc and none is spawned at the node (item 700), the npc's template is not a flight master (a spawn alone
    would not make one), or only the spawn is missing."""
    if facts.map_creatures.get(S[0], 0) < MIN_MAP_SPAWNS:
        return "zone-unspawned"
    if npc is None:
        return "npc-unknown"
    if not facts.taxi_npcflag.get(npc, 0) & DB.NPCFLAG_FLIGHTMASTER:
        return "template-not-flightmaster"
    return "spawn-missing"


def compile_taxi(points, flights, nodes, resolver, facts, radii, permissive, translator):
    """LibTaxi flightcost -> kind 11 rows.  Returns (rows, drops, stats)."""
    rows, drops, stats = [], [], Counter()
    by_id = {tp.node_id: tp for tp in points if tp.node_id is not None}
    grid, tp_pos = DB.Grid(), {}
    for tp in points:
        try:
            x, y = float(tp.f["x"]), float(tp.f["y"])
        except (KeyError, ValueError):
            tp_pos[id(tp)] = f"taxipoints row has no x/y: {tp.name}"
            continue
        S = resolver.resolve(D.Node(tp.zone, None, None, x, y))
        tp_pos[id(tp)] = S
        if not isinstance(S, str) and tp.node_id is None:
            grid.add(S[0], S[1], S[2], tp)
    sources_cache = {}

    def node_pos(nid):
        if nid < 0:
            tp = by_id.get(nid)
            return tp_pos.get(id(tp)) if tp is not None else f"custom taxi node {nid} has no taxipoints row"
        n = nodes.get(nid)
        return (n[0], n[1], n[2]) if n else f"TaxiNodes {nid} not in DB2"

    def zone_ui_of(tp):
        """UiMap of a taxipoints row's zone key, as LibTaxi's InitializeTaxis sets node.m
        (`LibRover:GetMapByNameFloor(z)`): a floor-less name takes its default floor, `Name/f` that floor."""
        zone, floor = tp.zone, None
        m = re.fullmatch(r"(.+?)/(-?\d+)", zone)
        if m:
            zone, floor = m.group(1), int(m.group(2))
        return resolver.zone_ui(zone, floor) if hasattr(resolver, "zone_ui") else None

    def ui_of(nid, tp=None):
        """UiMap of a taxi node: the UiMap of the taxipoints zone it is listed under (LibRover's own placement,
        which the router's walk links follow); the taxipoints row matched to the node, else the world point's
        rectangle when no row matched (item 701, item 1308)."""
        if tp is None:
            srcs = sources(nid)
            if not isinstance(srcs, str) and srcs:
                tp = srcs[0][0]
        if tp is not None:
            ui = zone_ui_of(tp)
            if ui is not None:
                stats["taxi_ui_zone"] += 1
                return ui
        stats["taxi_ui_rect"] += 1
        if nid < 0:
            t = by_id.get(nid)
            if t is None or not hasattr(resolver, "resolve_ui"):
                return None
            try:
                got = resolver.resolve_ui(D.Node(t.zone, None, None, float(t.f["x"]), float(t.f["y"])))
            except (KeyError, ValueError):
                return None
            return None if isinstance(got, str) else got[3]
        p = node_pos(nid)
        if isinstance(p, str) or not hasattr(resolver, "uimap_at"):
            return None
        return resolver.uimap_at(*p)

    def z_of(nid):
        """DB2 TaxiNodes PosZ of a positive node; None for a negative (taxioperator=) node."""
        n = nodes.get(nid) if nid > 0 else None
        return round(float(n[3]), 3) if n is not None and len(n) > 3 else None

    def sources(nid):
        """[(taxipoints row, position)] for a source node, or a reason string."""
        if nid in sources_cache:
            return sources_cache[nid]
        out = f"no LibTaxi flight-master row for node {nid}"
        if nid < 0:
            tp = by_id.get(nid)
            pos = node_pos(nid)
            out = pos if isinstance(pos, str) else [(tp, pos)]
        else:
            pos = node_pos(nid)
            if not isinstance(pos, str):
                name = nodes[nid][4].lower()
                cands = [(d, tp) for d, tp in grid.near(pos[0], pos[1], pos[2], radii.taxi_match)]
                named = [(d, tp) for d, tp in cands if tp.name.lower() and tp.name.lower() in name]
                pool = named or [(d, tp) for d, tp in cands if d <= 40.0]
                best = {}
                for d, tp in pool:
                    if tp.faction not in best:
                        best[tp.faction] = tp
                out = [(tp, pos) for tp in best.values()] or out
            else:
                out = pos
        sources_cache[nid] = out
        return out

    for fe in flights:
        stats["parsed:taxi"] += 1
        sline = f"{TAXI_FILE}:{fe.line}"
        title = f"{fe.src_name} -> {fe.dst}"
        src_nodes = sources(fe.src)

        def drop(reason, S=None, tp=None, cls=None):
            zone = tp.zone if tp is not None else ""
            gap = M.gap_class(title, zone, "", None)
            drops.append((reason, "taxi", zone, sline, title, S, cls if cls and gap == "unclassified" else gap))

        if isinstance(src_nodes, str):
            drop(src_nodes)
            continue
        D2 = node_pos(fe.dst)
        for tp, S in src_nodes:
            if isinstance(D2, str):
                drop(D2, S, tp)
                continue
            gate, why = taxi_cond_gate(tp, translator)
            if why:
                drop(why, S, tp)
                continue
            npc = tp.num("npcid")
            if npc is None and permissive:
                drop("flight master row has no npcid", S, tp)
                continue
            sub = None
            if not permissive:
                # item 700: a row with no npcid (Argus' taxioperator="argusportal" beacons) takes the flight
                # master spawned at the node, exactly as an npc with no spawn does
                spawns = facts.taxi_spawns.get(npc) if npc is not None else None
                near = [] if spawns else facts.flightmasters.near(S[0], S[1], S[2], radii.taxi_sub)
                if near:
                    # item 699: the world DB spawns a different flight master entry at this node (a phased
                    # variant, a reused one): the node is served; the edge names the spawned entry.
                    sub = (npc, round(near[0][0], 1))
                    npc, spawns = near[0][1], [(S[0], S[1], S[2])]
                    stats["taxi_substitute"] += 1
                if not spawns:
                    drop("flight master has no spawn in the world DB" if npc is not None
                         else "flight master row has no npcid", S, tp, taxi_gap_class(facts, npc, S))
                    continue
                if not any(m == S[0] and dist(x, y, S[1], S[2]) <= radii.taxi_src for m, x, y in spawns):
                    drop("flight master spawn far from the taxi node", S, tp)
                    continue
            ktext = f"flightcost {fe.src} -> {fe.dst}|{M.normalize(tp.text)}"
            rows.append(Row(kind=11, src=S, dst=D2, two_way=False, faction=tp.faction, gate=gate, ref_type=1,
                            ref_id=npc, spell=None, cost=fe.cost, title=title, src_line=sline,
                            taxi_src=fe.src, taxi_dst=fe.dst, key_text=ktext,
                            gate_src=(f"{TAXI_FILE}:{tp.line} (taxipoints gate)" if gate is not True else ""),
                            src_z=z_of(fe.src), dst_z=z_of(fe.dst)))
            trow = rows[-1]
            trow.taxi_sub = sub
            trow.src_ui, trow.dst_ui = ui_of(fe.src, tp), ui_of(fe.dst)
            if hasattr(resolver, "floor_of"):
                trow.src_floor, trow.dst_floor = resolver.floor_of(trow.src_ui), resolver.floor_of(trow.dst_ui)
            stats["emitted_kind:11"] += 1
    return rows, drops, stats


# --- item 701: the walk graph ---------------------------------------------------------------------------------

class CondItem:
    """A cond-bearing source row outside the edge list (green border / wall): what `translate_all` reads."""

    def __init__(self, src_line, cond):
        self.src_line, self.cond, self.skip = src_line, cond, None


def _flag(v):
    if v is None:
        return None
    return 1 if (v is True or v == 1) else 0


def _node_radius(node, key):
    v = D.to_num(node.opts.get(key)) if node is not None else None
    return v


def compile_walk(pairs, gates, used, base, resolver, const_hits):
    """data_borders / data_floorcrossings / data_indoors / data_advanced `-x-` pairs -> kind 12/13 rows.
    `gates`/`used` are translate_all's maps, this list starting at index `base`.  Returns (rows, drops, stats)."""
    rows, drops, stats = [], [], Counter()
    for i, p in enumerate(pairs):
        hint = "border" if p.kind == 12 else "floorcrossing"
        stats["parsed:" + hint] += 1
        stats["walk_parsed:" + ("indoorzones" if p.file == "data_indoors.lua" else hint)] += 1
        zone = p.src.zone if p.src is not None else ""

        def drop(reason, gap, S=None):
            drops.append((reason, hint, zone, p.src_line, p.title, S, gap))
            stats["walk_dropped:" + ("indoorzones" if p.file == "data_indoors.lua" else hint)] += 1

        if p.skip:
            drop("skipped: " + p.skip, "walk-alias")
            continue
        gate = gates[base + i]
        for name in used[base + i]:
            const_hits[name]["touched"] += 1
        if gate is False:
            for name in used[base + i]:
                const_hits[name]["killed"] += 1
            drop("gate is constant false: " + (",".join(sorted(used[base + i])) or "condition"), "walk-gate")
            continue
        S = resolver.resolve_ui(p.src, lua=True)
        if isinstance(S, str):
            drop(S, "walk-zone")
            continue
        Dd = resolver.resolve_ui(p.dst, lua=True)
        if isinstance(Dd, str):
            drop(Dd, "walk-zone", S[:3])
            continue
        key_text = f"walk{p.kind} {p.text}"                 # the same row text in borders and floor crossings is two rows
        if "@" in p.text:                                  # an alias row: the resolved ends make the key unique
            key_text += f"|{p.src.key()}->{p.dst.key()}"
        row = Row(kind=p.kind, src=S[:3], dst=Dd[:3], two_way=p.two_way, faction=p.faction, gate=gate, ref_type=0,
                  ref_id=0, spell=None, cost=p.cost, title=p.title, src_line=p.src_line, key_text=key_text,
                  src_ui=S[3], dst_ui=Dd[3], src_floor=resolver.floor_of(S[3]), dst_floor=resolver.floor_of(Dd[3]),
                  title_btoa=p.title_btoa, src_radius=_node_radius(p.src, "radius"),
                  dst_radius=_node_radius(p.dst, "radius"),
                  src_indoors=_flag(D.to_num(p.src.opts.get("indoors"))), dst_indoors=_flag(D.to_num(p.dst.opts.get("indoors"))),
                  src_regionradius=_node_radius(p.src, "regionradius"),
                  dst_regionradius=_node_radius(p.dst, "regionradius"), walk_mode=p.mode, region_tag=p.region_tag,
                  walk_extra=json.dumps(p.extra, sort_keys=True) if p.extra else None)
        rows.append(row)
        stats["emitted_kind:%d" % p.kind] += 1
        stats["walk_emitted:" + ("indoorzones" if p.file == "data_indoors.lua" else hint)] += 1
    return rows, drops, stats


def zone_name_floor(text):
    """`Dazar'alor/1` -> ("Dazar'alor", 1); `Dalaran` -> ("Dalaran", None)."""
    m = re.fullmatch(r"(.+?)/(-?\d+)", text.strip())
    return (m.group(1), int(m.group(2))) if m else (text.strip(), None)


def compile_side_tables(libdir, addon_libdir, resolver, green_rows, wall_rows, gate_of, radii, facts, no_db,
                        parse_errors):
    """The six side tables.  Returns ({table: [row dict]}, drops, stats, zone_meta_errors).  A row dict carries
    `src_line`, `key_text`, `ref` (db ref type, id) and the table's columns."""
    from collections import OrderedDict
    T = OrderedDict((t, []) for t in ("bot_travel_region", "bot_travel_greenborder", "bot_travel_wall",
                                      "bot_travel_zone_meta", "bot_travel_floor", "bot_travel_inn"))
    drops, stats, zm_errors = [], Counter(), []
    data_lua = str(addon_libdir / "data.lua")

    def drop(cls, reason, gap, line, title="", zone=""):
        drops.append((reason, cls, zone, line, title, None, gap))
        stats["side_dropped:" + cls] += 1

    # --- regions (data_advanced.lua + data_dungeons.lua)
    for fname in ("data_advanced.lua", "data_dungeons.lua"):
        for rr in D.parse_regions(str(libdir / fname), parse_errors):
            stats["side_parsed:region"] += 1
            f = dict(rr.fields)
            name = f.pop("name", None)
            if not isinstance(name, str) or not name:
                drop("region", "REGION row has no name", "walk-region", rr.src_line)
                continue
            row = dict(src_line=rr.src_line, key_text=rr.text, ref=(0, 0), name=name, center_uimap=None,
                       center_floor=None, center_map=None, center_x=None, center_y=None, mapzone_uimap=None)
            c = f.pop("center", None)
            if c is not None:
                m = D.NODE_RE.match(str(c))
                if not m:
                    drop("region", f"center unreadable: {c!r}", "walk-region", rr.src_line, name)
                    continue
                node = D.Node(m.group("zone").strip(), int(m.group("floor")) if m.group("floor") else None, None,
                              float(m.group("x")), float(m.group("y")))
                got = resolver.resolve_ui(node, lua=True)
                if isinstance(got, str):
                    drop("region", got, "walk-zone", rr.src_line, name, node.zone)
                    continue
                row.update(center_map=got[0], center_x=round(got[1], 3), center_y=round(got[2], 3),
                           center_uimap=got[3], center_floor=resolver.floor_of(got[3]))
            mz = f.pop("mapzone", None)
            if mz is not None:
                if isinstance(mz, (int, float)):
                    row["mapzone_uimap"] = int(mz)
                else:
                    zn, zf = zone_name_floor(str(mz))
                    ui = resolver.zone_ui(zn, zf)
                    if ui is None:
                        drop("region", f"mapzone unresolved: {mz}", "walk-zone", rr.src_line, name, str(mz))
                        continue
                    row["mapzone_uimap"] = ui
            r = f.pop("radius", None)
            row["radius"] = float(r) if isinstance(r, (int, float)) else None
            row["zonematch"] = f.pop("zonematch", None)
            row["minimapzone"] = f.pop("minimapzone", None)
            poly = f.pop("polygon", None)
            row["polygon"] = json.dumps(D.lua_json(poly)) if poly is not None else None
            for flag in ("nofly", "dark", "in_flight", "indoors"):
                row[flag] = _flag(f.pop(flag, None))
            gb = f.pop("greenborders", None)
            ids = None
            if gb is not None:
                ids = []
                for g in (gb.pos if isinstance(gb, D.LuaTable) else [gb]):
                    nm, fl = (g.pos[0], g.pos[1]) if isinstance(g, D.LuaTable) else (g, None)
                    z, zf = zone_name_floor(str(nm))
                    ui = resolver.zone_ui(z, zf)
                    if ui is None:
                        drop("region", f"greenborders zone unresolved: {nm}", "walk-zone", rr.src_line, name, str(nm))
                        ids = None
                        break
                    ids.append(ui)
                if ids is None:
                    continue
            row["greenborders"] = json.dumps(ids) if ids is not None else None
            if gb is not None and any(isinstance(g, D.LuaTable) for g in gb.pos):
                f["greenborders_raw"] = gb            # a `{"Dalaran",2}` entry: keep the written form
            row["extra"] = json.dumps({k: D.lua_json(v) for k, v in sorted(f.items())}) if f else None
            T["bot_travel_region"].append(row)
            stats["side_emitted:region"] += 1

    # --- green borders
    seen_pairs = set()
    for gr in green_rows:
        stats["side_parsed:greenborder"] += 1
        line = f"data.lua:{gr.line}"
        gate = gate_of(line) if gr.cond else True
        if gate is False:
            drop("greenborder", "gate is constant false", "walk-gate", line, " / ".join(gr.names))
            continue
        uis = []
        for nm in gr.names:
            z, zf = zone_name_floor(nm)
            ui = resolver.zone_ui(z, zf)
            if ui is None:
                break
            uis.append(ui)
        else:
            for a in range(len(uis) - 1):
                for b in range(a + 1, len(uis)):
                    k = (uis[a], uis[b], not gr.oneway, str(gate))
                    if k in seen_pairs:
                        stats["side_dup:greenborder"] += 1
                        continue
                    seen_pairs.add(k)
                    T["bot_travel_greenborder"].append(dict(
                        src_line=line, key_text=f"{gr.text}|{uis[a]}>{uis[b]}", ref=(0, 0), uimap_a=uis[a],
                        uimap_b=uis[b], two_way=0 if gr.oneway else 1, gate=gate))
                    stats["side_emitted:greenborder"] += 1
            continue
        drop("greenborder", f"zone unresolved: {gr.names}", "walk-zone", line, " / ".join(gr.names))

    # --- walls
    for wr in wall_rows:
        stats["side_parsed:wall"] += 1
        line = f"data.lua:{wr.line}"
        gate = gate_of(line) if wr.cond else True
        if gate is False:
            drop("wall", "gate is constant false", "walk-gate", line, wr.zone)
            continue
        ui = resolver.zone_ui(wr.zone, None)
        if ui is None:
            drop("wall", f"zone unresolved: {wr.zone}", "walk-zone", line, wr.zone, wr.zone)
            continue
        pts, mapid = [], None
        for x, y in wr.points:
            got = resolver.cg.uimap_world(resolver.index, ui, x, y)
            if not got:
                pts = None
                break
            mapid = got[0]
            pts.append([x, y, round(got[1], 3), round(got[2], 3)])
        if pts is None:
            drop("wall", f"UiMap {ui} has no world rectangle ({wr.zone})", "walk-zone", line, wr.zone, wr.zone)
            continue
        T["bot_travel_wall"].append(dict(src_line=line, key_text=f"{wr.zone}|{wr.text}", ref=(0, 0), uimap=ui,
                                         map=mapid, points=json.dumps(pts), is_loop=int(wr.loop), gate=gate))
        stats["side_emitted:wall"] += 1

    # --- zone meta
    for zr in D.parse_zonemeta(data_lua, parse_errors):
        stats["side_parsed:zone_meta"] += 1
        line = f"data.lua:{zr.line}"
        f = dict(zr.fields)
        row = dict(src_line=line, key_text=zr.text, ref=(0, 0), scope="zone", uimap=None)
        if zr.key == "ALL_MICROS":
            row.update(scope="all_micros", uimap=0)
        elif isinstance(zr.key, int):
            row["uimap"] = zr.key
        else:
            zn, zf = zone_name_floor(zr.key)
            ui = resolver.zone_ui(zn, zf)
            if ui is None and "/" not in zr.key:
                # LibRover only converts `Name/floor` keys (LibRover-1.0.lua:1370); a plain name it cannot place is inert
                drop("zone_meta", f"plain name is not a map: {zr.key}", "walk-zone", line, zr.key, zr.key)
                continue
            if ui is None:
                zm_errors.append(f"{line}: Wrong zone name in LibRover.data.ZoneMeta: {zr.key}")
                continue
            row["uimap"] = ui
        row["dark"], row["flyable"], row["hostile"] = (_flag(f.pop(k, None)) for k in ("dark", "flyable", "hostile"))
        ms = f.pop("ms", None)
        if ms is not None:
            ids = []
            for v in (ms.pos if isinstance(ms, D.LuaTable) else [ms]):
                if isinstance(v, (int, float)):
                    ids.append(int(v))
                else:
                    zn, zf = zone_name_floor(str(v))
                    ui = resolver.zone_ui(zn, zf)
                    if ui is None:
                        zm_errors.append(f"{line}: Wrong zone name in LibRover.data.ZoneMeta ms: {v}")
                        break
                    ids.append(ui)
            row["ms"] = json.dumps(ids)
        else:
            row["ms"] = None
        row["runspeed"] = f.pop("runspeed", None)
        row["flyspeed"] = f.pop("flyspeed", None)
        row["raw"] = json.dumps({k: D.lua_json(v) for k, v in sorted(f.items())}) if f else None
        T["bot_travel_zone_meta"].append(row)
        stats["side_emitted:zone_meta"] += 1

    # --- floors (data.MapIDsByName / FloorByID)
    names = {nm: (ln, "") for nm, ln in resolver.map_lines.items()}
    for nm, floors in resolver.librover.items():
        real = {fl: ui for fl, ui in floors.items() if fl != "default"}
        default = floors.get("default", min(real) if real else None)
        for fl, ui in sorted(real.items()):
            stats["side_parsed:floor"] += 1
            ln, txt = names.get(nm, (0, ""))
            T["bot_travel_floor"].append(dict(src_line=f"data.lua:{ln}", key_text=f"{nm}/{fl}={ui}|{txt}", ref=(0, 0),
                                              uimap=ui, name=nm, floor=fl, is_default=int(fl == default)))
            stats["side_emitted:floor"] += 1

    # --- inns
    for ir in D.parse_inns(str(libdir / "data_inns.lua"), parse_errors):
        stats["side_parsed:inn"] += 1
        line = f"data_inns.lua:{ir.line}"
        f = ir.fields
        zn, zf = zone_name_floor(ir.zone)
        try:
            node = D.Node(zn, zf, None, float(f["x"]), float(f["y"]))
        except (KeyError, TypeError, ValueError):
            drop("inn", "inn row lacks x/y", "walk-inn", line, str(f.get("name", "")), ir.zone)
            continue
        npcid = f.get("npcid") if isinstance(f.get("npcid"), int) else 0       # 0 = "no innkeeper npc" in the source
        got = resolver.resolve_ui(node, lua=True)
        if isinstance(got, str):
            drop("inn", got, "walk-zone", line, str(f.get("name", "")), ir.zone)
            continue
        wx, wy = round(got[1], 3), round(got[2], 3)
        spawn = None
        if not no_db:
            spawn = int(npcid > 0 and any(m == got[0] and dist(x, y, got[1], got[2]) <= radii.src
                            for m, x, y in facts.taxi_spawns.get(npcid, ())))
        T["bot_travel_inn"].append(dict(
            src_line=line, key_text=f"{ir.text}|{ir.zone}", ref=(0, 0), uimap=got[3],
            floor=resolver.floor_of(got[3]), map=got[0], x=wx, y=wy, faction=D.FAC.get(str(f.get("faction", "B"))[:1], 0),
            npcid=npcid, name=str(f.get("name", ""))[:128], npc=str(f.get("npc", ""))[:128], spawn_found=spawn))
        stats["side_emitted:inn"] += 1
    return T, drops, stats, zm_errors


def dedupe(rows):
    seen, out, dup = set(), [], 0
    for r in rows:
        key = (r.kind, r.src, r.dst, r.two_way, r.faction, gate_key(r.gate), r.ref_type, r.ref_id, r.spell,
               r.taxi_src, r.taxi_dst)
        if key in seen:
            dup += 1
            continue
        seen.add(key)
        out.append(r)
    return out, dup


def sql_value(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        t = f"{round(v, 3):.3f}".rstrip("0").rstrip(".")
        return "0" if t in ("-0", "") else t
    return "'" + str(v).replace("\\", "\\\\").replace("'", "''") + "'"


SIDE_COLS = {
    "bot_travel_region": ("name", "center_uimap", "center_floor", "center_map", "center_x", "center_y", "radius",
                          "minimapzone", "mapzone_uimap", "zonematch", "polygon", "nofly", "dark", "in_flight", "indoors",
                          "greenborders", "extra"),
    "bot_travel_greenborder": ("uimap_a", "uimap_b", "two_way", "gate_id"),
    "bot_travel_wall": ("uimap", "map", "points", "is_loop", "gate_id"),
    "bot_travel_zone_meta": ("scope", "uimap", "dark", "flyable", "hostile", "ms", "runspeed", "flyspeed", "raw"),
    "bot_travel_floor": ("uimap", "name", "floor", "is_default"),
    "bot_travel_inn": ("uimap", "floor", "map", "x", "y", "faction", "npcid", "name", "npc", "spawn_found"),
}
WALK_EDGE_COLS = ("src_uimap", "src_floor", "dst_uimap", "dst_floor", "title_btoa", "src_radius", "dst_radius",
                  "src_indoors", "dst_indoors", "src_regionradius", "dst_regionradius", "walk_mode", "region_tag",
                  "walk_extra", "gossip_menu_id", "gossip_option_id")


# The ids of the compiled rows. A row written by hand has an id outside its table's range, so a subject file can add a
# travel edge, a zone border or a gate and a new compilation leaves it in place.
EDGE_IDS = (1, 8999999)
GREENBORDER_IDS = (1, 99999)
GATE_IDS = (1000000, 2147483647)
# Portals whose gate LibRover does not have: (src_map, db_ref_type, db_ref_id) -> a `bot_condition` written by hand.
REF_GATES = {
    # The Sanctum of the Sages in Boralus: bots_2_data_travel_midnight.sql
    (1643, 2, 293552): 3000047186,
    (1643, 2, 325967): 3000047186,
    (1643, 2, 325968): 3000047186,
}


def emit_sql(rows, gate_rows, path, side=None):
    """gate_rows: {gate key: (id, condition rows)} -> `bot_condition` (owner 'travel', item 745);
    side: {table: [row dict]} (item 701)."""
    side = side or {}
    lines = [
        "-- GENERATED by tools/travel-compiler/compile_travel.py (item 521): do not edit; regenerate.",
        "-- Source: Zygor LibRover travel data cross-checked against the world DB. Contract: docs/librover-port.md (Compiled tables).",
    ]
    for t in reversed(list(SIDE_COLS)):
        where = " WHERE `id` BETWEEN %d AND %d" % GREENBORDER_IDS if t == "bot_travel_greenborder" else ""
        lines.append("DELETE FROM `%s`%s;" % (t, where))
    lines += [
        "DELETE FROM `bot_travel_edge` WHERE `id` BETWEEN %d AND %d;" % EDGE_IDS,
        "DELETE FROM `bot_condition` WHERE `owner` = 'travel' AND `cond_id` BETWEEN %d AND %d;" % GATE_IDS,
        "",
    ]
    conds = [(gid, r) for gid, g in sorted(gate_rows.values(), key=lambda v: v[0]) for r in g]
    for i in range(0, len(conds), 200):
        vals = ",\n".join("('travel',%d,%s)" % (gid, ",".join(sql_value(r[c]) for c in COND_COLS))
                          for gid, r in conds[i:i + 200])
        lines.append("INSERT INTO `bot_condition` (`owner`,`cond_id`,`alt`,`kind`,`arg1`,`arg2`,`arg3`,`op`,`negate`,`raw`) VALUES\n"
                     + vals + ";")
    cols = ("`id`,`kind`,`src_map`,`src_x`,`src_y`,`src_z`,`dst_map`,`dst_x`,`dst_y`,`dst_z`,`two_way`,`faction`,"
            "`gate_id`,`db_ref_type`,`db_ref_id`,`spell_id`,`cost_s`,`title`,`src_line`,`content_key`,`taxi_src_node`,"
            "`taxi_dst_node`," + ",".join("`%s`" % c for c in WALK_EDGE_COLS))
    for i in range(0, len(rows), 100):
        chunk = []
        for n, r in enumerate(rows[i:i + 100], i + 1):
            s = r.src
            extra = (r.src_ui, r.src_floor, r.dst_ui, r.dst_floor, r.title_btoa, r.src_radius, r.dst_radius,
                     r.src_indoors, r.dst_indoors, r.src_regionradius, r.dst_regionradius, r.walk_mode, r.region_tag,
                     r.walk_extra, r.gossip_menu_id, r.gossip_option_id)
            chunk.append("(%d,%d,%s,%s,%s,%s,%d,%s,%s,%s,%d,%d,%s,%d,%d,%s,%s,%s,%s,%s,%s,%s,%s)" % (
                n, r.kind,
                sql_value(s[0]) if s else "NULL", sql_value(s[1]) if s else "NULL", sql_value(s[2]) if s else "NULL",
                sql_value(r.src_z),
                r.dst[0], sql_value(r.dst[1]), sql_value(r.dst[2]), sql_value(r.dst_z), int(r.two_way), r.faction,
                sql_value(r.gate_id), r.ref_type, r.ref_id, sql_value(r.spell), sql_value(r.cost),
                sql_value(r.title), sql_value(r.src_line), sql_value(r.content_key), sql_value(r.taxi_src),
                sql_value(r.taxi_dst), ",".join(sql_value(v) for v in extra)))
        lines.append("INSERT INTO `bot_travel_edge` (%s) VALUES\n%s;" % (cols, ",\n".join(chunk)))
    for table, tcols in SIDE_COLS.items():
        trows = side.get(table, [])
        allc = ("`id`," + ",".join("`%s`" % c for c in tcols) + ",`content_key`,`src_line`")
        for i in range(0, len(trows), 100):
            chunk = []
            for n, r in enumerate(trows[i:i + 100], i + 1):
                vals = [sql_value(r.get(c)) for c in tcols] + [sql_value(r["content_key"]), sql_value(r["src_line"])]
                chunk.append("(%d,%s)" % (n, ",".join(vals)))
            lines.append("INSERT INTO `%s` (%s) VALUES\n%s;" % (table, allc, ",\n".join(chunk)))
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def compile_uimap_continents(addon_dir, libdir, db2):
    """Item 746: every UiMap's continent as ZGV.GetMapContinent computes it (MapCoords.lua's corrections over
    UiMap.db2) - LibRover's node.c, which Node.lua:151-156 links walk nodes by.  Returns ([row dict], errors)."""
    errors = []
    types, parents = D.parse_mapcoords(str(addon_dir / "MapCoords.lua"), errors)
    instance_maps = D.parse_instance_maps(str(libdir / "data.lua"), errors)
    uimaps = {int(ui): (int(r.get("Type") or 0), int(r.get("ParentUiMapID") or 0))
              for ui, r in db2.table("UiMap").by_id.items()}
    lines = {**{ui: ln for ui, (_, ln) in types.items()}, **{ui: ln for ui, (_, ln) in parents.items()}}
    rows = []
    for ui, (cont, typ, parent, fixes) in D.uimap_continents(uimaps, instance_maps, types, parents).items():
        src = (f"MapCoords.lua:{lines[ui]}" if ui in lines
               else f"data.lua:{instance_maps[ui][1]}" if ui in instance_maps else "UiMap.db2")
        rows.append(dict(uimap=ui, continent=cont, map_type=typ, parent=parent, fix=",".join(fixes) or None,
                         src_line=src))
    return rows, errors


def emit_uimap_sql(rows, path):
    """`bot_travel_uimap` as one self-contained, re-runnable file (DDL + data)."""
    lines = [
        "-- GENERATED by tools/travel-compiler/compile_travel.py (item 746): do not edit; regenerate.",
        "-- Every UiMap's continent as ZGV.GetMapContinent computes it (MapCoords.lua corrections over UiMap.db2).",
        "CREATE TABLE IF NOT EXISTS `bot_travel_uimap` (",
        "  `uimap` INT NOT NULL,",
        "  `continent` INT NOT NULL COMMENT 'LibRover node.c: first Dungeon/Orphan/Continent ancestor, else uimap',",
        "  `map_type` TINYINT NOT NULL COMMENT 'Enum.UIMapType after the corrections',",
        "  `parent` INT NOT NULL COMMENT 'ParentUiMapID after the corrections',",
        "  `fix` VARCHAR(32) NULL COMMENT 'corrections applied: instance, maptype, parent',",
        "  `src_line` VARCHAR(64) NOT NULL,",
        "  PRIMARY KEY (`uimap`)",
        ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",
        "DELETE FROM `bot_travel_uimap`;",
    ]
    for i in range(0, len(rows), 200):
        vals = ",\n".join("(%d,%d,%d,%d,%s,%s)" % (r["uimap"], r["continent"], r["map_type"], r["parent"],
                                                   sql_value(r["fix"]), sql_value(r["src_line"]))
                          for r in rows[i:i + 200])
        lines.append("INSERT INTO `bot_travel_uimap` (`uimap`,`continent`,`map_type`,`parent`,`fix`,`src_line`) "
                     "VALUES\n" + vals + ";")
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


SCHEMA_SQL = """-- GENERATED by tools/travel-compiler/compile_travel.py (items 685, 701): the columns and tables the data SQL's INSERTs need.
-- The consuming slice (688) turns this into a migration; apply it before characters_bot_travel_edges.sql.
ALTER TABLE `bot_travel_edge`
  ADD COLUMN `content_key` CHAR(16) NOT NULL DEFAULT '',
  ADD COLUMN `taxi_src_node` INT NULL,
  ADD COLUMN `taxi_dst_node` INT NULL,
  ADD KEY `idx_content_key` (`content_key`);

-- item 701: UiMap id + LibRover floor of every emitted endpoint (NULL = no zone and no UiMap holds the point),
-- the second walk title, per-endpoint radius / indoors / regionradius, and the raw leftovers of the source row.
-- kinds 12 (border) and 13 (floorcrossing) have db_ref_type 0 / db_ref_id 0 (no world-DB fact backs a walk pair).
ALTER TABLE `bot_travel_edge`
  ADD COLUMN `src_uimap` INT NULL,
  ADD COLUMN `src_floor` TINYINT NULL,
  ADD COLUMN `dst_uimap` INT NULL,
  ADD COLUMN `dst_floor` TINYINT NULL,
  ADD COLUMN `title_btoa` VARCHAR(255) NULL,
  ADD COLUMN `src_radius` FLOAT NULL,
  ADD COLUMN `dst_radius` FLOAT NULL,
  ADD COLUMN `src_indoors` TINYINT NULL,
  ADD COLUMN `dst_indoors` TINYINT NULL,
  ADD COLUMN `src_regionradius` FLOAT NULL,
  ADD COLUMN `dst_regionradius` FLOAT NULL,
  ADD COLUMN `walk_mode` VARCHAR(16) NULL,
  ADD COLUMN `region_tag` VARCHAR(64) NULL,
  ADD COLUMN `walk_extra` TEXT NULL;

-- item 748: kind 4 (gossip) edges carry the (MenuID, OptionID) the bot selects on the NPC, resolved at compile time
-- from creature_template_gossip + gossip_menu_option (NULL on every other kind).
ALTER TABLE `bot_travel_edge`
  ADD COLUMN `gossip_menu_id` INT UNSIGNED NULL AFTER `walk_extra`,
  ADD COLUMN `gossip_option_id` INT UNSIGNED NULL AFTER `gossip_menu_id`;

-- LibRover basenodes.advanced REGION rows (Region.lua New/Contains/HasGreenBorder); polygon/greenborders/extra are JSON text.
CREATE TABLE IF NOT EXISTS `bot_travel_region` (
  `id` INT NOT NULL, `name` VARCHAR(64) NOT NULL,
  `center_uimap` INT NULL, `center_floor` TINYINT NULL, `center_map` INT NULL, `center_x` FLOAT NULL, `center_y` FLOAT NULL,
  `radius` FLOAT NULL, `minimapzone` VARCHAR(128) NULL, `mapzone_uimap` INT NULL, `zonematch` VARCHAR(255) NULL,
  `polygon` TEXT NULL, `nofly` TINYINT NULL, `dark` TINYINT NULL, `in_flight` TINYINT NULL, `indoors` TINYINT NULL,
  `greenborders` TEXT NULL, `extra` TEXT NULL, `content_key` CHAR(16) NOT NULL, `src_line` VARCHAR(64) NOT NULL,
  PRIMARY KEY (`id`), KEY `idx_content_key` (`content_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
-- data.greenborders pairs: uimap_a -> uimap_b always crosses (when gate_id passes); b -> a only when two_way = 1.
CREATE TABLE IF NOT EXISTS `bot_travel_greenborder` (
  `id` INT NOT NULL, `uimap_a` INT NOT NULL, `uimap_b` INT NOT NULL, `two_way` TINYINT NOT NULL, `gate_id` INT NULL,
  `content_key` CHAR(16) NOT NULL, `src_line` VARCHAR(64) NOT NULL,
  PRIMARY KEY (`id`), KEY `idx_content_key` (`content_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
-- data.walls: one polyline per row, points = JSON [[zone% x, zone% y, world x, world y], ...]; the wall blocks a
-- segment only while gate_id passes (NULL = always) - LibRover IsSegmentWalled.
CREATE TABLE IF NOT EXISTS `bot_travel_wall` (
  `id` INT NOT NULL, `uimap` INT NOT NULL, `map` INT NOT NULL, `points` TEXT NOT NULL, `is_loop` TINYINT NOT NULL,
  `gate_id` INT NULL, `content_key` CHAR(16) NOT NULL, `src_line` VARCHAR(64) NOT NULL,
  PRIMARY KEY (`id`), KEY `idx_content_key` (`content_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
-- data.ZoneMeta: scope 'zone' (uimap) or 'all_micros' (the ALL_MICROS pseudo-key, uimap 0); ms = JSON uimap ids.
CREATE TABLE IF NOT EXISTS `bot_travel_zone_meta` (
  `id` INT NOT NULL, `scope` VARCHAR(16) NOT NULL, `uimap` INT NOT NULL, `dark` TINYINT NULL, `flyable` TINYINT NULL,
  `hostile` TINYINT NULL, `ms` TEXT NULL, `runspeed` FLOAT NULL, `flyspeed` FLOAT NULL, `raw` TEXT NULL,
  `content_key` CHAR(16) NOT NULL, `src_line` VARCHAR(64) NOT NULL,
  PRIMARY KEY (`id`), KEY `idx_content_key` (`content_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
-- data.FloorByID / MapIDsByName: UiMap id -> LibRover `name/floor`; is_default = the name's default floor.
CREATE TABLE IF NOT EXISTS `bot_travel_floor` (
  `id` INT NOT NULL, `uimap` INT NOT NULL, `name` VARCHAR(128) NOT NULL, `floor` SMALLINT NOT NULL, `is_default` TINYINT NOT NULL,
  `content_key` CHAR(16) NOT NULL, `src_line` VARCHAR(64) NOT NULL,
  PRIMARY KEY (`id`), KEY `idx_uimap` (`uimap`), KEY `idx_content_key` (`content_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
-- data_inns.lua: spawn_found = an innkeeper `creature` spawn of npcid within the source radius of the world point.
CREATE TABLE IF NOT EXISTS `bot_travel_inn` (
  `id` INT NOT NULL, `uimap` INT NOT NULL, `floor` SMALLINT NULL, `map` INT NOT NULL, `x` FLOAT NOT NULL, `y` FLOAT NOT NULL,
  `faction` TINYINT NOT NULL, `npcid` INT NOT NULL, `name` VARCHAR(128) NOT NULL, `npc` VARCHAR(128) NOT NULL,
  `spawn_found` TINYINT NULL, `content_key` CHAR(16) NOT NULL, `src_line` VARCHAR(64) NOT NULL,
  PRIMARY KEY (`id`), KEY `idx_uimap` (`uimap`), KEY `idx_content_key` (`content_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
-- Item 745: every compiled condition (travel gates and guide steps' only/complete), one table; a gate_id is a cond_id.
-- Each compiler replaces only its own `owner` rows ('travel' / 'guide'). Replaces bot_travel_gate and bot_guide_step_condition.
CREATE TABLE IF NOT EXISTS `bot_condition` (
  `owner`   VARCHAR(8) NOT NULL,
  `cond_id` INT UNSIGNED NOT NULL,
  `alt`     SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  `kind`    VARCHAR(32) NOT NULL,
  `arg1`    INT NULL,
  `arg2`    INT NULL,
  `arg3`    INT NULL,
  `op`      VARCHAR(2) NULL,
  `negate`  TINYINT(1) NOT NULL DEFAULT 0,
  `raw`     VARCHAR(1024) NULL,
  KEY `idx_bot_condition_id` (`owner`, `cond_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
"""


WALK_CLASSES = ("border", "floorcrossing", "indoorzones", "region", "greenborder", "wall", "zone_meta", "floor", "inn")


def walk_summary(stats, rows, side, no_db):
    """Counts for the report's `## Walk graph` section."""
    cls = {}
    for c in WALK_CLASSES:
        if c in ("border", "floorcrossing", "indoorzones"):
            parsed, emitted, dropped = (stats["walk_parsed:" + c], stats["walk_emitted:" + c],
                                        stats["walk_dropped:" + c])
        else:
            parsed, emitted, dropped = (stats["side_parsed:" + c], stats["side_emitted:" + c],
                                        stats["side_dropped:" + c])
        cls[c] = (parsed, emitted, dropped)
    taxi = [r for r in rows if r.kind == 11]
    pos = [r for r in taxi if r.taxi_src is not None and r.taxi_src > 0]
    return {
        "classes": cls,
        "null_endpoints": sum((r.src is not None and r.src[0] is not None and r.src_ui is None) +
                              (r.dst is not None and r.dst[0] is not None and r.dst_ui is None) for r in rows),
        "endpoints": sum((r.src is not None and r.src[0] is not None) + (r.dst is not None and r.dst[0] is not None)
                         for r in rows),
        "taxi": len(taxi), "taxi_pos": len(pos), "taxi_src_z": sum(1 for r in taxi if r.src_z is not None),
        "taxi_pos_src_z": sum(1 for r in pos if r.src_z is not None),
        "taxi_neg_null": sum(1 for r in taxi if r.taxi_src is not None and r.taxi_src < 0),
        "inn_no_spawn": sum(1 for r in side["bot_travel_inn"] if r.get("spawn_found") == 0),
        "inn_checked": (not no_db),
        "greenborder_dup": stats["side_dup:greenborder"],
    }


def report_text(summary):
    s = summary
    out = ["# travel compile report (item 521)", ""]
    out.append(f"- source rows parsed (non-skipped): {s['parsed']}; skipped rows: {s['skipped']}; "
               f"parse errors: {len(s['parse_errors'])}")
    out.append(f"- emitted edges: {s['emitted']} (after dedupe, {s['dup']} duplicates removed); "
               f"gates: {s['gate_refs']} edge references, {s['gates_distinct']} distinct")
    out.append(f"- two_way demoted because the reverse direction has no DB fact: {s['demoted']}")
    out.append("")
    out.append("## By kind (parsed hint -> emitted kind)")
    out.append("| kind | parsed (by LibRover mode) | emitted |")
    out.append("|---|---|---|")
    for k in range(1, 14):
        out.append(f"| {k} {KIND_NAMES[k]} | {s['parsed_by_kind'].get(k, 0)} | {s['emitted_by_kind'].get(k, 0)} |")
    out.append("")
    w = s["walk"]
    out.append("## Walk graph")
    out.append("| class | parsed | emitted | dropped |")
    out.append("|---|---|---|---|")
    for c in WALK_CLASSES:
        p_, e_, d_ = w["classes"][c]
        out.append(f"| {c} | {p_} | {e_} | {d_} |")
    out.append(f"- greenborder: parsed = source rows, emitted = uimap pairs ({w['greenborder_dup']} duplicate pairs merged)")
    out.append(f"- edge endpoints with NULL uimap: {w['null_endpoints']} of {w['endpoints']}")
    out.append(f"- taxi rows with src_z set: {w['taxi_src_z']} of {w['taxi']} (positive-node taxi rows: "
               f"{w['taxi_pos']}, of which src_z set: {w['taxi_pos_src_z']}; negative-node rows keeping NULL: "
               f"{w['taxi_neg_null']})")
    out.append("- inns without an innkeeper spawn in the world DB: " +
               (str(w["inn_no_spawn"]) if w["inn_checked"] else "n/a (--no-db)"))
    out.append("")
    out.append("## Match basis (emitted)")
    for b, n in s["basis"].most_common():
        out.append(f"- {b}: {n}")
    out.append("")
    out.append("## Dropped / skipped, by reason")
    for r, n in s["drop_reasons"].most_common():
        out.append(f"- {n}  {r}")
    out.append("")
    out.append("## Transit lines with no spawn near the source, by expansion")
    out.append("| section | dropped |")
    out.append("|---|---|")
    out += [f"| {name} | {n} |" for name, n in s.get("no_spawn_sections", ())]
    out.append("")
    out.append("## Taxi flight-master substitutes")
    out.append("A LibTaxi npc with no spawn, or a row with no npcid, served by a flight-master entry spawned at the node.")
    out.append("")
    out.append("| taxi node | LibTaxi npc | spawned entry | yd |")
    out.append("|---|---|---|---|")
    out += [f"| {n} | {'(no npcid)' if a is None else a} | {b} | {d} |" for n, a, b, d in s.get("taxi_subs", ())]
    out.append("")
    out.append("## World-DB gaps by class")
    out.append("| class | dropped |")
    out.append("|---|---|")
    for cls, n in sorted(s["gap_classes"].items()):
        out.append(f"| {cls} | {n} |")
    out.append("")
    out.append("## Overlay rows applied")
    out += [f"- `{i}` {op} {tgt}: {why}" for i, op, tgt, why in s["overlay_applied"]] or ["- none"]
    out.append("")
    out.append("## Zygor pin")
    out.append(f"- {s['pin_line']}")
    out.append("")
    out.append("## Content keys")
    out.append(f"- content_key collisions: {len(s['collisions'])}")
    for key, lines in s["collisions"].items():
        out.append(f"  - {key}: {', '.join(lines)}")
    out.append(f"- keys shared by the faction variants of ONE source row (same src_line, not a collision): "
               f"{len(s['shared_keys'])}")
    for key, line in s["shared_keys"].items():
        out.append(f"  - {key}: {line}")
    out.append("")
    out.append("## Dropped by kind and zone (top 40)")
    for (k, z), n in s["drop_kz"].most_common(40):
        out.append(f"- {n}  {k} / {z or '(anywhere)'}")
    out.append("")
    out.append(f"## Unparsed gate atoms ({s['gates_unparsed']} emitted gates; the gate stays closed at runtime)")
    out.append("One row per atom in unparsed.tsv (gate_id, first source line, the atom's text); conds of every source row: "
               f"{s['conds_unparsed']} carry one.")
    out.append("")
    out.append("## Parse errors")
    out += [f"- {e}" for e in s["parse_errors"]] or ["- none"]
    out.append("")
    return "\n".join(out)


def nearest_text(grids, S, limit=600.0):
    """'go 252248 Instance Portal type 5 @57yd | cr ... | at ...' - the nearest fact of each kind, any filter."""
    if not S or S[0] is None:
        return ""
    out = []
    for g in grids:
        hit = g.near(S[0], S[1], S[2], limit)[:1]
        out.append("; ".join(f"{p[0]} {p[1]} {p[2]} {p[3]} @{d:.0f}yd" for d, p in hit) or "-")
    return "\t".join(out)


REF_KINDS = {REF_TYPE["creature"]: "creature", REF_TYPE["gameobject"]: "gameobject"}


def probe_edges(rows, world):
    """tc-probe's checks on the emitted edges -> (defects, number of event-gated edges).

    An edge's id is its 1-based position (emit_sql numbers them so). A creature/gameobject db_ref that is
    event-only gets its `game_event` gate (an OR of the events) ANDed into the edge's gate by `gate_and`; an
    all-phased db_ref no `phase_area` row reaches is a report-only finding.
    """
    found, gated = [], 0
    for n, r in enumerate(rows, 1):
        kind = REF_KINDS.get(r.ref_type)
        if kind is None or r.gate is False:
            continue
        events = world.event_only(kind, r.ref_id)
        if events:
            r.gate = gate_and([r.gate, [dict(cond_row("game_event", e), alt=i) for i, e in enumerate(sorted(events))]])
            gated += 1
        reach = world.phase_reach(kind, r.ref_id)
        if reach and not reach.areas:
            found.append(tcdefects.Defect("phase_unreached", n, None, r.ref_id, r.src_line,
                                          f"{kind} phases {list(reach.phase_ids)} groups {list(reach.phase_groups)}: "
                                          "no phase_area row"))
    return found, gated


def run_compile(libdir, client_dir, dbc_dir, db, out, radii, no_db, keep_log=print, diag_grid=None,
                pin_path=M.PIN_FILE, repin=False, overlay_path=M.OVERLAY_FILE, check_routes_dir=None):
    """The whole pipeline. Returns the exit code."""
    addon_dir = Path(client_dir) / M.ADDON_SUB
    pin_line = "pin check skipped"
    if pin_path is not None:
        explicit_lib = None if Path(libdir) == addon_dir / "Libs-Retail" / "LibRover-1.0" else libdir
        if repin:
            pin = M.write_pin(pin_path, addon_dir, explicit_lib)
            click.echo(f"compile_travel: --repin rewrote {pin_path} (toc {pin['toc_version']}, nodes_version "
                       f"{pin['nodes_version']}, {len(pin['files'])} files)", err=True)
        bad = M.check_pin(pin_path, addon_dir, explicit_lib)
        if bad:
            click.echo("compile_travel: Zygor data does not match the pin (zygor-pin.json); review the data change, "
                       "then rerun with --repin:", err=True)
            for b in bad:
                click.echo("  " + b, err=True)
            return 1
        pinned = json.loads(Path(pin_path).read_text(encoding="utf-8"))
        pin_line = f"pinned: Zygor toc {pinned['toc_version']}, nodes_version {pinned['nodes_version']}, {len(pinned['files'])} files match"
    overlay, ov_errors = M.load_overlay(overlay_path) if overlay_path else ([], [])
    if ov_errors:
        click.echo("compile_travel: overlay.jsonl invalid:", err=True)
        for e in ov_errors:
            click.echo("  " + e, err=True)
        return 1
    os.environ["WOWDB2_DATA_DIR"] = str(dbc_dir)      # compile_guides' UiMap reader resolves its dir this way
    cg = load_guide_compiler()
    applied = []
    shared_aliases = {}
    edges, parse_errors = load_edges(libdir, overlay, applied, ov_errors, shared_aliases)
    if ov_errors:
        click.echo("compile_travel: overlay does not apply to the pinned data:", err=True)
        for e in ov_errors:
            click.echo("  " + e, err=True)
        return 1
    taxi_file = addon_dir / "Libs-Retail" / "LibTaxi-1.0" / "data.lua"
    taxi_points, taxi_flights = D.parse_taxipoints(str(taxi_file)), D.parse_flightcost(str(taxi_file))
    resolver_error = None
    db2 = None
    try:
        db2 = DB.Db2(dbc_dir, str(repo_root() / "dev-tools" / "wowdb2"))
    except Exception as exc:             # DB2 reader is mandatory for map-art phases and triggers
        raise click.ClickException(f"cannot open DB2 ({dbc_dir}): {exc}")
    # item 745: LibRover's conds go through the guide compiler's one condition parser; its resolver gives the
    # names (zone/skill/faction) and the map-art phases (UiMapXMapArt) their ids before runtime
    cg.set_cond_resolver(cg.load_cond_resolver(str(dbc_dir)))
    translator = CondCompiler(cg)
    # item 701: the walk graph sources (their conds go through the same translator)
    walk_pairs, walk_aliases = [], dict(shared_aliases)
    for wname in D.WALK_FILES:
        if (Path(libdir) / wname).exists():
            got, _seen = D.parse_walk_file(str(Path(libdir) / wname), walk_aliases, parse_errors)
            walk_pairs += got
    data_lua = Path(libdir) / "data.lua"
    green_rows = D.parse_greenborders(str(data_lua), parse_errors) if data_lua.exists() else []
    wall_rows = D.parse_walls(str(data_lua), parse_errors) if data_lua.exists() else []
    cond_items = [CondItem(f"data.lua:{g.line}", g.cond) for g in green_rows] + \
                 [CondItem(f"data.lua:{w.line}", w.cond) for w in wall_rows]
    gates, used, unparsed = translate_all(edges + walk_pairs + cond_items, translator)
    resolver = Resolver(cg, client_dir, dbc_dir)
    world = None
    if no_db:
        facts = DB.Facts()
    else:
        inn_path = Path(libdir) / "data_inns.lua"
        inn_ids = {int(r.fields["npcid"]) for r in D.parse_inns(str(inn_path), []) if isinstance(r.fields.get("npcid"), int)} \
            if inn_path.exists() else set()
        tables = DB.load_tables(db, taxi_ids={tp.num("npcid") for tp in taxi_points if tp.num("npcid")} | inn_ids)
        facts = DB.build_facts(tables, db2)
        world = tcworld.World.load(db, tcworld.Db2Facts(tcworld.load_group_phases(dbc_dir)))
        _check_events(facts, cg)
    matcher = Matcher(facts, radii, cg, permissive=no_db)
    rows, drops, stats, const_hits, basis = compile_edges(edges, gates, used, resolver, matcher, cg)
    base = len(edges)
    walk_rows, walk_drops, walk_stats = compile_walk(walk_pairs, gates, used, base, resolver, const_hits)
    side_gate = {it.src_line: gates[base + len(walk_pairs) + k] for k, it in enumerate(cond_items)}
    side, side_drops, side_stats, zm_errors = compile_side_tables(
        Path(libdir), Path(libdir), resolver, green_rows, wall_rows, lambda line: side_gate[line], radii, facts, no_db,
        parse_errors)
    if zm_errors:
        click.echo(f"compile_travel: {len(zm_errors)} wrong zone name(s) in LibRover data.ZoneMeta:", err=True)
        for e in zm_errors:
            click.echo("  " + e, err=True)
        return 1
    uimap_rows, uimap_errors = compile_uimap_continents(addon_dir, Path(libdir), db2)
    if uimap_errors:
        click.echo(f"compile_travel: {len(uimap_errors)} MapCoords.lua correction(s) not compiled:", err=True)
        for e in uimap_errors:
            click.echo("  " + e, err=True)
        return 1
    taxi_rows, taxi_drops, taxi_stats = compile_taxi(taxi_points, taxi_flights, db2.taxi_nodes(), resolver, facts,
                                                     radii, no_db, translator)
    rows += taxi_rows
    rows += walk_rows
    drops += taxi_drops + walk_drops + side_drops
    stats.update(taxi_stats)
    stats.update(walk_stats)
    stats.update(side_stats)
    rows, dup = dedupe(rows)
    probe_found, probe_gated = probe_edges(rows, world) if world else ([], 0)
    by_key = defaultdict(list)
    key_rows = []                                   # (src_line, table, kind, key, ref_type, ref_id)
    for r in rows:
        r.content_key = M.content_key(r.key_text, r.ref_type, r.ref_id)
        by_key[r.content_key].append(r.src_line)
        key_rows.append((r.src_line, "bot_travel_edge", r.kind, r.content_key, r.ref_type, r.ref_id))
    for table, trows in side.items():
        for tr in trows:
            tr["content_key"] = M.content_key(tr["key_text"], *tr["ref"])
            by_key[tr["content_key"]].append(tr["src_line"])
            key_rows.append((tr["src_line"], table, 0, tr["content_key"], *tr["ref"]))
    # A key is the SOURCE ROW's identity (a source-row change changes it): the faction variants of one row
    # (destA/destH of a data_items row) share it by design; two different src_lines with one key are a collision.
    collisions = {k: sorted(set(v)) for k, v in by_key.items() if len(set(v)) > 1}
    shared = {k: v[0] for k, v in by_key.items() if len(v) > 1 and len(set(v)) == 1}
    gate_rows, taken, gate_src = {}, {}, {}        # gate key -> (id, rows); id -> first source of that gate

    def gate_id(g, src):
        if g is True:
            return None
        key = cg.condition_key(g)
        if key not in gate_rows:
            gate_rows[key] = (cg.condition_id(key, taken), g)
        gid = gate_rows[key][0]
        if gid < GATE_IDS[0]:
            raise click.ClickException(f"gate id {gid} of {src} is below {GATE_IDS[0]}, where the hand-written gates are")
        if src:
            gate_src.setdefault(gid, src)
        return gid
    for r in rows:
        ref = (r.src[0] if r.src else None, r.ref_type, r.ref_id)
        r.gate_id = REF_GATES.get(ref) or gate_id(r.gate, r.gate_src or r.src_line)
    for trows in (side["bot_travel_greenborder"], side["bot_travel_wall"]):
        for tr in trows:
            tr["gate_id"] = gate_id(tr.pop("gate"), tr.get("src_line"))
    unparsed_gates = [(gid, gate_src.get(gid, ""), raw) for gid, g in sorted(gate_rows.values(), key=lambda v: v[0])
                      for raw in gate_unparsed(g)]
    outdir = Path(out)
    outdir.mkdir(parents=True, exist_ok=True)
    if not no_db:
        emit_sql(rows, gate_rows, outdir / "characters_bot_travel_edges.sql", side)
        (outdir / "characters_bot_travel_schema.sql").write_text(SCHEMA_SQL, encoding="utf-8")
        emit_uimap_sql(uimap_rows, outdir / "characters_bot_travel_uimap.sql")
        with open(outdir / "content_keys.tsv", "w", encoding="utf-8") as fh:
            # one file for every table; `table` is the last column (side-table rows have kind 0)
            fh.write("src_line\tkind\tcontent_key\tdb_ref_type\tdb_ref_id\ttable\n")
            for line, table, kind, key, rt, rid in key_rows:
                fh.write(f"{line}\t{kind}\t{key}\t{rt}\t{rid}\t{table}\n")
    with open(outdir / "unparsed.tsv", "w", encoding="utf-8") as fh:
        # item 745: every emitted gate atom the condition table cannot type (the gate stays closed at runtime)
        fh.write("gate_id\tsrc_line\tunparsed\n")
        for gid, src, raw in unparsed_gates:
            fh.write(f"{gid}\t{src}\t{raw}\n")
    drop_reasons = Counter(re_group(d[0]) for d in drops)
    summary = {
        "parsed": sum(v for k, v in stats.items() if k.startswith("parsed:")),
        "skipped": sum(1 for d in drops if d[0].startswith("skipped")),
        "parse_errors": parse_errors, "emitted": len(rows), "dup": dup,
        "gate_refs": sum(1 for r in rows if r.gate_id), "gates_distinct": len(gate_rows),
        "gates_unparsed": len({g for g, _s, _r in unparsed_gates}), "conds_unparsed": len(unparsed),
        "demoted": stats["two_way demoted (no reverse DB fact)"],
        "parsed_by_kind": Counter({HINT_KIND[k[7:]]: v for k, v in stats.items() if k.startswith("parsed:")}),
        "emitted_by_kind": Counter(r.kind for r in rows), "basis": basis, "drop_reasons": drop_reasons,
        "drop_kz": Counter((d[1], d[2]) for d in drops if not d[0].startswith("skipped")),
        "gap_classes": Counter(d[6] for d in drops), "overlay_applied": applied,
        "pin_line": pin_line, "collisions": collisions, "shared_keys": shared,
        "const_hits": const_hits,
        "walk": walk_summary(stats, rows, side, no_db),
        "taxi_subs": sorted({(r.taxi_src, r.taxi_sub[0], r.ref_id, r.taxi_sub[1]) for r in rows
                             if r.kind == 11 and r.taxi_sub}, key=lambda t: (t[0], t[1] or 0, t[2])),
        "no_spawn_sections": no_spawn_by_section(drops, transit_sections(Path(libdir) / "data_transit.lua")),
    }
    report = report_text(summary)
    if world:
        tcdefects.write_all(outdir, "travel", probe_found)
        report += "\n" + "\n".join(tcdefects.report_section(probe_found, probe_gated))
    (outdir / "report.md").write_text(report, encoding="utf-8")
    with open(outdir / "dropped.tsv", "w", encoding="utf-8") as fh:
        fh.write("reason\tgap_class\tkind\tzone\tsrc_line\ttitle\tsrc_map\tsrc_x\tsrc_y\tnearest_spawn_any_kind\tnearest_areatrigger\n")
        trig_grid = db2.all_triggers() if diag_grid is not None else None
        for d in drops:
            S = d[5]
            pos = f"{S[0]}\t{S[1]:.1f}\t{S[2]:.1f}" if S else "\t\t"
            near = nearest_text([diag_grid, trig_grid], S) if diag_grid is not None and S else "\t"
            cols = (d[0], d[6], d[1], d[2], d[3], d[4])
            fh.write("\t".join(str(x).replace("\t", " ") for x in cols) + "\t" + pos + "\t" + near + "\n")
    keep_log(report_text(summary).split("## Dropped by kind")[0])
    click.echo(f"wrote {outdir}/" + ("" if no_db else "characters_bot_travel_edges.sql, content_keys.tsv, ") +
               "report.md, dropped.tsv")
    if check_routes_dir:
        ok, known, total, lines = check_routes(check_routes_dir, rows, side, drops)
        click.echo(f"check-routes: {ok}/{total} walk endpoints within {ROUTE_RADIUS:.0f} yd"
                   + (f", {known} at a classified world-DB gap" if known else ""))
        for ln in lines:
            click.echo(ln)
        if ok + known != total:
            if collisions:
                click.echo(f"compile_travel: {len(collisions)} content_key collision(s)", err=True)
            return 1
    if collisions:
        click.echo(f"compile_travel: {len(collisions)} content_key collision(s) (a contract change, not a suffix):",
                   err=True)
        for k, v in collisions.items():
            click.echo(f"  {k}: {', '.join(v)}", err=True)
        return 1
    return 0


ROUTE_WALK_KINDS = ("walk", "fly")
ROUTE_RADIUS = 25.0


def check_routes(route_dir, rows, side, drops=(), radius=ROUTE_RADIUS):
    """--check-routes (item 701): every `*.json` harness route in `route_dir`; each walk/fly hop endpoint that is not the
    case's own start (first hop src) or end (last hop dst) must lie within `radius` yd of an emitted node on its map (any
    emitted edge endpoint of kinds 1-13 and every inn; region centers are not nodes).  A miss within `radius` of a dropped
    edge's source whose gap class is not `unclassified` is a known gap (item 703: filed as its own item), not a failure.
    Returns (resolved, known, total, lines)."""
    gaps = defaultdict(list)
    for d in drops:
        if d[5] and d[6] != "unclassified":
            gaps[d[5][0]].append((d[5][1], d[5][2], d[6], d[3]))
    by_map = defaultdict(list)
    for r in rows:
        for pt in (r.src, r.dst):
            if pt is not None and pt[0] is not None:
                by_map[pt[0]].append((pt[1], pt[2]))
    for inn in side.get("bot_travel_inn", ()):
        by_map[inn["map"]].append((inn["x"], inn["y"]))
    resolved, known, total, lines = 0, 0, 0, []
    for path in sorted(Path(route_dir).glob("*.json")):
        try:
            route = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            lines.append(f"UNREADABLE {path.name} {exc}")
            total += 1
            continue
        hops = route.get("hops") or []
        case_id = route.get("case_id") or path.stem
        for i, hop in enumerate(hops):
            if hop.get("kind") not in ROUTE_WALK_KINDS:
                continue
            for side_name in ("src", "dst"):
                if (i == 0 and side_name == "src") or (i == len(hops) - 1 and side_name == "dst"):
                    continue
                pt = hop.get(side_name) or {}
                try:
                    m, x, y = int(pt["map"]), float(pt["x"]), float(pt["y"])
                except (KeyError, TypeError, ValueError):
                    continue
                total += 1
                best = min((dist(x, y, nx, ny) for nx, ny in by_map.get(m, ())), default=None)
                gap = next((g for g in gaps.get(m, ()) if dist(x, y, g[0], g[1]) <= radius), None)
                if best is not None and best <= radius:
                    resolved += 1
                elif gap:
                    known += 1
                    lines.append(f"KNOWN-GAP {case_id} hop{i} {side_name} {m} {x:.1f} {y:.1f} {gap[2]} {gap[3]}")
                else:
                    lines.append(f"UNRESOLVED {case_id} hop{i} {side_name} {m} {x:.1f} {y:.1f} nearest="
                                 + ("none" if best is None else f"{best:.0f}") + "yd")
    return resolved, known, total, lines


# item 748: data_transit.lua's expansion headers ('-----     MIDNIGHT     -----', '-- KALIMDOR --'); sub-zone headers use
# the same shapes, so a section is a header with one of these names; a column-0 one (BOATS AND ZEPPELINS) is not split
# by the expansion names under it.  A name Zygor adds later counts under the section before it.
SECTION_RE = re.compile(r"^(\t?)-{2,}\s+([A-Z][A-Z0-9 ,'&/().:-]*?)\s+-{2,}\s*$")
SECTIONS = frozenset((
    "PORTALS", "TEMPORARY EVENT PORTALS", "MIDNIGHT", "LEGION REMIX", "THE WAR WITHIN", "DRAGONFLIGHT", "SHADOWLANDS",
    "KALIMDOR", "EASTERN KINGDOMS", "OUTLAND", "NORTHREND", "PANDARIA", "DRAENOR", "THE MAELSTROM", "BROKEN ISLES",
    "ORDER HALLS", "KUL TIRAS", "ZANDALAR", "BFA WARFRONTS", "ALLIED RACES", "BOATS AND ZEPPELINS", "TELEPORT TARGETS"))
NO_SPAWN = "no gameobject/creature/areatrigger near source"


def transit_sections(path):
    """[(first line, section name)] of data_transit.lua, in file order."""
    out, top = [(1, "PORTALS")], False
    for n, line in enumerate(Path(path).read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        m = SECTION_RE.match(line)
        if not m or m.group(2) not in SECTIONS or (top and m.group(1)) or m.group(2) == out[-1][1]:
            continue
        top = not m.group(1)
        out.append((n, m.group(2)))
    return out


def no_spawn_by_section(drops, sections):
    """Item 748: the transit lines dropped for no spawn near the source, per expansion section."""
    starts = [a for a, _ in sections]
    c = Counter()
    for d in drops:
        m = re.match(r"data_transit\.lua:(\d+)", d[3] or "")
        if m and d[0] == NO_SPAWN:
            c[sections[max(0, bisect.bisect_right(starts, int(m.group(1))) - 1)][1]] += 1
    return [(name, c[name]) for _, name in sections if c[name]]


def re_group(reason):
    """Group per-zone reasons (`zone unresolved: X/1`) under one heading."""
    reason = re.sub(r"(for node|TaxiNodes|custom taxi node|taxi node) -?\d+", r"\1 N", reason)
    return reason.split(":")[0] + (":" + reason.split(":", 1)[1] if reason.startswith(("skipped", "gate is constant")) else "")


def _check_events(facts, cg):
    """compile_guides.COND_EVENTS (calendar name -> game_event id) against the world DB it was read from."""
    for name, eid in cg.COND_EVENTS.items():
        have = facts.events.get(name)
        if have is not None and have != eid:
            click.echo(f"warning: COND_EVENTS['{name}']={eid} but world.game_event has {have}", err=True)


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.option("--client", type=click.Path(), default=None, help="client _retail_ dir (default: <checkout>/client/_retail_)")
@click.option("--librover-dir", type=click.Path(), default=None, help="dir holding data_transit/dungeons/items.lua")
@click.option("--dbc", type=click.Path(), default=None, help="DB2 dir (default: <checkout>/data/dbc/enUS)")
@click.option("--out", type=click.Path(), default="build/travel-edges", show_default=True)
@click.option("--db", default=tcsnapshot.MYSQL_CMD, show_default=True,
              help="mysql command prefix of the world DB (SELECT only; default: tc-probe's snapshot)")
@click.option("--diagnose", is_flag=True, help="add the nearest spawn of ANY kind/filter and the nearest "
              "areatrigger to dropped.tsv (why a 'no fact near source' drop is a gap or a filter)")
@click.option("--no-db", is_flag=True, help="skip the DB cross-check: report-only run (undeclared-predicate gate, "
              "counts); writes NO sql")
@click.option("--repin", is_flag=True, help="rewrite zygor-pin.json from the current Zygor data (a deliberate refresh)")
@click.option("--no-pin", is_flag=True, help="skip the Zygor pin check (fixtures/tests only)")
@click.option("--pin", "pin_file", type=click.Path(), default=str(M.PIN_FILE), show_default=True)
@click.option("--overlay", "overlay_file", type=click.Path(), default=str(M.OVERLAY_FILE), show_default=True)
@click.option("--check-routes", "check_routes_dir", type=click.Path(exists=True, file_okay=False), default=None,
              help="dir of harness route JSONs: every walk/fly hop endpoint (not the case's own start/end) must be within "
              "25 yd of an emitted node; prints `check-routes: N/M ...`, exit 1 on a miss")
@click.option("--radius-src", default=25.0, show_default=True, help="yards: gameobject/creature near the source point")
@click.option("--radius-dst", default=400.0, show_default=True, help="yards: DB teleport target vs LibRover destination")
@click.option("--radius-dungeon", default=80.0, show_default=True, help="yards: entrance fact near a dungeon source")
@click.option("--radius-spell", default=150.0, show_default=True, help="yards: spell_target_position vs destination")
@click.option("--radius-item", default=300.0, show_default=True, help="yards: item use-spell target vs destination")
def main(client, librover_dir, dbc, out, db, diagnose, no_db, repin, no_pin, pin_file, overlay_file, check_routes_dir, radius_src, radius_dst, radius_dungeon, radius_spell,
         radius_item):
    """Compile LibRover travel data to the bot_travel_edge / bot_condition migration."""
    root = runtime_root()
    client_dir = Path(client) if client else root / "client" / "_retail_"
    libdir = Path(librover_dir) if librover_dir else client_dir / LIBROVER_SUB
    dbc_dir = Path(dbc) if dbc else root / "data" / "dbc" / "enUS"
    if not (libdir / "data_transit.lua").exists():
        raise click.ClickException(f"{libdir}/data_transit.lua not found (use --client/--librover-dir)")
    radii = Radii(src=radius_src, dst=radius_dst, dungeon_src=radius_dungeon, spell_dst=radius_spell,
                  item_dst=radius_item)
    source = None if no_db else tcworld.Db(db)
    # LibRover lives in the _retail_ dir the guide compiler wants
    try:
        diag = DB.load_diag(source) if (diagnose and source) else None
        rc = run_compile(libdir, str(client_dir), str(dbc_dir), source, out, radii, no_db, diag_grid=diag,
                         pin_path=None if no_pin else pin_file, repin=repin, overlay_path=overlay_file,
                         check_routes_dir=check_routes_dir)
    except tcworld.DbError as exc:
        raise click.ClickException(f"{exc} (build the snapshot: tools/tc-probe/tc-probe snapshot build)")
    sys.exit(rc)


if __name__ == "__main__":
    main()
