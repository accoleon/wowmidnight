#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["click>=8.1,<9"]
# ///
"""compile_travel -- LibRover travel data -> the `characters` migration for bot_travel_edge/bot_travel_gate.

Item 521, compiler track.  Contract: docs/librover-travel.md section 6 (tables 6.1, gate JSON 6.2, kinds 6.3).

    tools/travel-compiler/compile_travel.py --out build/travel-edges [--tdb tdb/TDB_full_world_*.sql | --db "<mysql cmd>"]

Reads data_transit.lua / data_dungeons.lua / data_items.lua from the client's LibRover-1.0 directory, converts
UiMap percentages to world coordinates with the guide compiler's code (tools/guide-compiler/compile_guides.py),
translates every `cond` to the typed JSON gate (an undeclared predicate FAILS the compile, exit 1), cross-checks
each edge against the world DB (creature/gameobject/areatrigger/spell/item), and writes

    <out>/characters_bot_travel_edges.sql   DELETE FROM both tables + INSERTs (the orchestrator lands it)
    <out>/report.md                          counts by kind/reason/zone, constants and the edges each disables
    <out>/dropped.tsv                        one row per edge not emitted: reason, kind, zone, src_line, title

The output is derived from licensed addon data: it goes to the git-ignored build/ tree, never into the repo.
"""

from __future__ import annotations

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
import travel_cond as C          # noqa: E402
import travel_data as D          # noqa: E402
import travel_db as DB           # noqa: E402
import travel_meta as M          # noqa: E402

KIND_NAMES = {1: "portal", 2: "spellclick", 3: "areatrigger", 4: "gossip", 5: "ship", 6: "zeppelin", 7: "tram",
              8: "teleport spell", 9: "item", 10: "dungeon/raid entrance", 11: "taxi"}
HINT_KIND = {"portal": 1, "ship": 5, "zeppelin": 6, "tram": 7, "spell": 8, "item": 9, "dungeon": 10, "taxi": 11}
REF_TYPE = {"creature": 1, "gameobject": 2, "spell": 3, "areatrigger": 4, "item": 5}
LIBROVER_SUB = Path("Interface/AddOns/ZygorGuidesViewer/Libs-Retail/LibRover-1.0")
TALK_WORDS = ("talk", "tell", "choose", "gossip", "speak")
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
        self.overrides = cg.load_zone_overrides()
        self.index = cg.load_uimap_index(dbc_dir)
        if not self.index:
            raise click.ClickException(f"UiMap index unavailable (DB2 dir {dbc_dir})")

    def resolve(self, node):
        """(map, x, y) or an error string."""
        ui = node.ui
        if ui is None:
            ui, _how = self.cg.resolve_zone(node.zone, node.floor, "", self.librover, self.overrides)
        if ui is None:
            return f"zone unresolved: {node.zone}/{node.floor if node.floor is not None else '-'}"
        got = self.cg.uimap_world(self.index, ui, node.x, node.y)
        if not got:
            return f"UiMap {ui} has no world rectangle ({node.zone})"
        return got


def dist(ax, ay, bx, by):
    return math.hypot(ax - bx, ay - by)


# --- DB cross-check -------------------------------------------------------------------------------------

class Radii:
    def __init__(self, src=25.0, dst=400.0, trigger_slack=15.0, dungeon_src=80.0, spell_dst=150.0,
                 item_dst=300.0, taxi_src=200.0, taxi_match=100.0):
        self.taxi_src, self.taxi_match = taxi_src, taxi_match
        self.src, self.dst, self.trigger_slack = src, dst, trigger_slack
        self.dungeon_src, self.spell_dst, self.item_dst = dungeon_src, spell_dst, item_dst


class Match:
    def __init__(self, kind, ref_type, ref_id, spell=None, dst=None, basis=""):
        self.kind, self.ref_type, self.ref_id, self.spell, self.dst, self.basis = kind, ref_type, ref_id, spell, dst, basis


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
        for d, (entry, spell) in self.f.gameobjects.near(sm, sx, sy, radius):
            if spell:
                ok = spell_reaches(self.f, spell, dm, dx, dy, r.dst)
                if ok is False:
                    rejected += 1
                    continue
            cands["go"].append((d, Match(1, REF_TYPE["gameobject"], entry, spell, None, "gameobject")))
        for d, (entry, flags, spells) in self.f.creatures.near(sm, sx, sy, radius):
            if "spellclick" in flags:
                chosen, verified = None, False
                known = [s for s in spells if self.f.spell_targets.get(s)]
                if known:
                    for s in known:
                        if spell_reaches(self.f, s, dm, dx, dy, r.dst):
                            chosen, verified = s, True
                            break
                    if not verified:
                        rejected += 1
                        continue
                else:
                    chosen = spells[0] if spells else None
                cands["click"].append((d, Match(2, REF_TYPE["creature"], entry, chosen, None,
                                                "spellclick creature" + ("" if verified else " (click spell not in DB)"))))
            elif "gossip" in flags and any(w in tl for w in TALK_WORDS):
                cands["gossip"].append((d, Match(4, REF_TYPE["creature"], entry, None, None, "gossip creature")))
        for d, (tid, extent, tm, tx, ty) in self.f.triggers.near(sm, sx, sy, radius + 60.0):
            if d > extent + r.trigger_slack + (radius if hint == "dungeon" else 0.0):
                continue
            if (not dst_unknown and (tm != dm or dist(tx, ty, dx, dy) > r.dst)):
                rejected += 1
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
        if rejected:
            return "portal fact near source, but its teleport target is elsewhere"
        return "no gameobject/creature/areatrigger near source"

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
                 "title", "src_line", "gate_id", "content_key", "taxi_src", "taxi_dst", "key_text", "gate_src")

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))


def gate_id_for(canonical, taken):
    gid = zlib.crc32(canonical.encode()) & 0x7FFFFFFF or 1
    while gid in taken and taken[gid] != canonical:
        gid = (gid + 1) & 0x7FFFFFFF
    taken[gid] = canonical
    return gid


def load_edges(libdir, overlay=None, applied=None, overlay_errors=None):
    aliases, errors, parsed = {}, [], []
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
        if op in ("drop", "replace"):
            ids = {id(h) for h in hits}
            pos = next(i for i, e in enumerate(edges) if id(e) in ids)
            edges = [e for e in edges if id(e) not in ids]
            edges[pos:pos] = new
        else:
            edges = edges + new
        applied.append((r["id"], r["op"], r["target"], r["reason"], r["ledger"]))
    return edges


def translate_all(edges, translator):
    """Translate every non-skipped edge's cond. Returns (gate by edge index, used-consts by edge index, bad)."""
    gates, used, bad = {}, {}, []
    cache = {}
    for i, e in enumerate(edges):
        if e.skip:
            continue
        cond = e.cond
        if not cond or not cond.strip():
            gates[i], used[i] = True, set()
            continue
        if cond not in cache:
            try:
                cache[cond] = translator.translate(cond)
            except C.Undeclared as exc:
                cache[cond] = exc
        got = cache[cond]
        if isinstance(got, C.Undeclared):
            bad.append((e.src_line, cond, got.items))
        else:
            gates[i], used[i] = got
    return gates, used, bad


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
            g = C.mk_and([{"p": "spell_known", "a": [e.spell or spell]}, g])
        basis[m.basis] += 1
        rows.append(Row(kind=kind, src=S, dst=dst, two_way=two_way, faction=e.faction, gate=g,
                        ref_type=m.ref_type, ref_id=m.ref_id, spell=e.spell if e.spell else spell,
                        cost=e.cost, title=e.title, src_line=e.src_line, key_text=e.text))
        stats["emitted_kind:%d" % kind] += 1
    return rows, drops, stats, const_hits, basis


TAXI_FILE = "LibTaxi/data.lua"


def taxi_cond_gate(tp, translator):
    """The taxipoints row's gate: quest=/questKnown= -> quest_done, a cond_fun literal through the translator.
    Returns (gate, why-dropped|None)."""
    parts = []
    for key in ("quest", "questKnown"):
        q = tp.num(key)
        if q:
            parts.append({"p": "quest_done", "a": [q]})
    cf = tp.f.get("cond_fun")
    if cf:
        m = re.fullmatch(r"function\(\)\s*(.*?)\s*end", cf, re.S)
        if not m:
            return None, "taxi cond_fun is not a function literal"
        try:
            g, _used = translator.translate(m.group(1))
        except C.Undeclared as exc:
            return None, "taxi cond_fun not translatable: " + ", ".join(exc.items)[:80]
        except Exception as exc:                       # a Lua shape the cond parser does not know
            return None, f"taxi cond_fun not translatable: {str(exc)[:60]}"
        if g is False:
            return None, "gate is constant false: taxi cond_fun"
        parts.append(g)
    return C.mk_and(parts), None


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

        def drop(reason, S=None, tp=None):
            zone = tp.zone if tp is not None else ""
            drops.append((reason, "taxi", zone, sline, title, S, M.gap_class(title, zone, "", None)))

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
            if npc is None:
                drop("flight master row has no npcid", S, tp)
                continue
            if not permissive:
                spawns = facts.taxi_spawns.get(npc)
                if not spawns:
                    drop("flight master has no spawn in the world DB", S, tp)
                    continue
                if not any(m == S[0] and dist(x, y, S[1], S[2]) <= radii.taxi_src for m, x, y in spawns):
                    drop("flight master spawn far from the taxi node", S, tp)
                    continue
            ktext = f"flightcost {fe.src} -> {fe.dst}|{M.normalize(tp.text)}"
            rows.append(Row(kind=11, src=S, dst=D2, two_way=False, faction=tp.faction, gate=gate, ref_type=1,
                            ref_id=npc, spell=None, cost=fe.cost, title=title, src_line=sline,
                            taxi_src=fe.src, taxi_dst=fe.dst, key_text=ktext,
                            gate_src=(f"{TAXI_FILE}:{tp.line} (taxipoints gate)" if gate is not True else "")))
            stats["emitted_kind:11"] += 1
    return rows, drops, stats


def dedupe(rows):
    seen, out, dup = set(), [], 0
    for r in rows:
        key = (r.kind, r.src, r.dst, r.two_way, r.faction, C.canonical_json(r.gate), r.ref_type, r.ref_id, r.spell,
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


def emit_sql(rows, gate_texts, path):
    """gate_texts: {canonical json: (id, src_text)}"""
    lines = [
        "-- GENERATED by tools/travel-compiler/compile_travel.py (item 521): do not edit; regenerate.",
        "-- Source: Zygor LibRover travel data cross-checked against the world DB. Contract: docs/librover-travel.md 6.",
        "DELETE FROM `bot_travel_edge`;",
        "DELETE FROM `bot_travel_gate`;",
        "",
    ]
    gates = sorted(gate_texts.items(), key=lambda kv: kv[1][0])
    for i in range(0, len(gates), 100):
        vals = ",\n".join("(%d,%s,%s)" % (gid, sql_value(js), sql_value(src)) for js, (gid, src) in gates[i:i + 100])
        lines.append("INSERT INTO `bot_travel_gate` (`id`,`expr`,`src_text`) VALUES\n" + vals + ";")
    cols = ("`id`,`kind`,`src_map`,`src_x`,`src_y`,`src_z`,`dst_map`,`dst_x`,`dst_y`,`dst_z`,`two_way`,`faction`,"
            "`gate_id`,`db_ref_type`,`db_ref_id`,`spell_id`,`cost_s`,`title`,`src_line`,`content_key`,`taxi_src_node`,"
            "`taxi_dst_node`")
    for i in range(0, len(rows), 100):
        chunk = []
        for n, r in enumerate(rows[i:i + 100], i + 1):
            s = r.src
            chunk.append("(%d,%d,%s,%s,%s,NULL,%d,%s,%s,NULL,%d,%d,%s,%d,%d,%s,%s,%s,%s,%s,%s,%s)" % (
                n, r.kind,
                sql_value(s[0]) if s else "NULL", sql_value(s[1]) if s else "NULL", sql_value(s[2]) if s else "NULL",
                r.dst[0], sql_value(r.dst[1]), sql_value(r.dst[2]), int(r.two_way), r.faction,
                sql_value(r.gate_id), r.ref_type, r.ref_id, sql_value(r.spell), sql_value(r.cost),
                sql_value(r.title), sql_value(r.src_line), sql_value(r.content_key), sql_value(r.taxi_src),
                sql_value(r.taxi_dst)))
        lines.append("INSERT INTO `bot_travel_edge` (%s) VALUES\n%s;" % (cols, ",\n".join(chunk)))
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


SCHEMA_SQL = """-- GENERATED by tools/travel-compiler/compile_travel.py (item 685): the columns the data SQL's INSERT needs.
-- The consuming slice (688) turns this into a migration; apply it before characters_bot_travel_edges.sql.
ALTER TABLE `bot_travel_edge`
  ADD COLUMN `content_key` CHAR(16) NOT NULL DEFAULT '',
  ADD COLUMN `taxi_src_node` INT NULL,
  ADD COLUMN `taxi_dst_node` INT NULL,
  ADD KEY `idx_content_key` (`content_key`);
"""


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
    for k in range(1, 12):
        out.append(f"| {k} {KIND_NAMES[k]} | {s['parsed_by_kind'].get(k, 0)} | {s['emitted_by_kind'].get(k, 0)} |")
    out.append("")
    out.append("## Match basis (emitted)")
    for b, n in s["basis"].most_common():
        out.append(f"- {b}: {n}")
    out.append("")
    out.append("## Dropped / skipped, by reason")
    for r, n in s["drop_reasons"].most_common():
        out.append(f"- {n}  {r}")
    out.append("")
    out.append("## World-DB gaps by class")
    out.append("| class | dropped |")
    out.append("|---|---|")
    for cls, n in sorted(s["gap_classes"].items()):
        out.append(f"| {cls} | {n} |")
    out.append("")
    out.append("## Overlay rows applied")
    out += [f"- `{i}` {op} {tgt}: {why} (ledger {led})" for i, op, tgt, why, led in s["overlay_applied"]] or ["- none"]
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
    out.append("## Constants (declared in travel_vocab.CONSTANTS / CONSTANT_PHASES)")
    out.append("| constant | edges touched | edges disabled | why |")
    out.append("|---|---|---|---|")
    for name, c in sorted(s["const_hits"].items(), key=lambda kv: -kv[1]["killed"]):
        out.append(f"| `{name}` | {c['touched']} | {c['killed']} | {s['const_why'].get(name, '')} |")
    out.append("")
    out.append("## Parse errors")
    out += [f"- {e}" for e in s["parse_errors"]] or ["- none"]
    out.append("")
    return "\n".join(out)


def const_why(name):
    import travel_vocab as V
    if name.startswith("InPhase:"):
        return V.CONSTANT_PHASES.get(name[8:], "")
    return V.CONSTANTS.get(name, (None, ""))[1]


def nearest_text(grids, S, limit=600.0):
    """'go 252248 Instance Portal type 5 @57yd | cr ... | at ...' - the nearest fact of each kind, any filter."""
    if not S or S[0] is None:
        return ""
    out = []
    for g in grids:
        hit = g.near(S[0], S[1], S[2], limit)[:1]
        out.append("; ".join(f"{p[0]} {p[1]} {p[2]} {p[3]} @{d:.0f}yd" for d, p in hit) or "-")
    return "\t".join(out)


def run_compile(libdir, client_dir, dbc_dir, source, out, radii, no_db, keep_log=print, diag_grid=None,
                pin_path=M.PIN_FILE, repin=False, overlay_path=M.OVERLAY_FILE, ledger_path=None):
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
    if ledger_path is None:
        ledger_path = repo_root() / "tools" / "librover-harness" / "ledger.jsonl"
    overlay, ov_errors = M.load_overlay(overlay_path, ledger_path) if overlay_path else ([], [])
    if ov_errors:
        click.echo("compile_travel: overlay.jsonl invalid:", err=True)
        for e in ov_errors:
            click.echo("  " + e, err=True)
        return 1
    os.environ["WOWDB2_DATA_DIR"] = str(dbc_dir)      # compile_guides' UiMap reader resolves its dir this way
    cg = load_guide_compiler()
    applied = []
    edges, parse_errors = load_edges(libdir, overlay, applied, ov_errors)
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
    translator = C.Translator(mapart=db2.mapart)
    gates, used, bad = translate_all(edges, translator)
    if bad:
        click.echo(f"compile_travel: {len(bad)} edge(s) use undeclared predicates/identifiers "
                   f"(declare them in travel_vocab.py):", err=True)
        names = Counter()
        for line, cond, items in bad:
            click.echo(f"  {line}: {', '.join(items)}   <- {cond[:120]}", err=True)
            names.update(items)
        click.echo("undeclared: " + "; ".join(f"{k} x{v}" for k, v in names.most_common()), err=True)
        return 1
    resolver = Resolver(cg, client_dir, dbc_dir)
    if no_db:
        facts = DB.Facts()
    else:
        tables = source.load(taxi_ids={tp.num("npcid") for tp in taxi_points if tp.num("npcid")})
        facts = DB.build_facts(tables, db2)
        _check_events(facts)
    matcher = Matcher(facts, radii, cg, permissive=no_db)
    rows, drops, stats, const_hits, basis = compile_edges(edges, gates, used, resolver, matcher, cg)
    taxi_rows, taxi_drops, taxi_stats = compile_taxi(taxi_points, taxi_flights, db2.taxi_nodes(), resolver, facts,
                                                     radii, no_db, translator)
    rows += taxi_rows
    drops += taxi_drops
    stats.update(taxi_stats)
    rows, dup = dedupe(rows)
    by_key = defaultdict(list)
    for r in rows:
        r.content_key = M.content_key(r.key_text, r.ref_type, r.ref_id)
        by_key[r.content_key].append(r.src_line)
    # A key is the SOURCE ROW's identity (a source-row change changes it): the faction variants of one row
    # (destA/destH of a data_items row) share it by design; two different src_lines with one key are a collision.
    collisions = {k: sorted(set(v)) for k, v in by_key.items() if len(set(v)) > 1}
    shared = {k: v[0] for k, v in by_key.items() if len(v) > 1 and len(set(v)) == 1}
    gate_texts, taken, taxi_src_text = {}, {}, {}
    for r in rows:
        if r.gate is True:
            r.gate_id = None
            continue
        js = C.canonical_json(r.gate)
        if js not in gate_texts:
            gate_texts[js] = (gate_id_for(js, taken), "")
        r.gate_id = gate_texts[js][0]
        if r.gate_src:
            taxi_src_text.setdefault(js, r.gate_src)
    # src_text: the first edge's Lua cond per canonical gate
    src_for = {}
    for js in gate_texts:
        if '"spell_known"' in js:
            src_for[js] = "(implicit) the spell must be known"
    for i, e in enumerate(edges):
        g = gates.get(i)
        if g not in (None, True, False) and e.cond:
            src_for[C.canonical_json(g)] = e.cond.strip()
    src_for = {**taxi_src_text, **src_for}
    gate_texts = {js: (gid, src_for.get(js, "")) for js, (gid, _) in gate_texts.items()}
    outdir = Path(out)
    outdir.mkdir(parents=True, exist_ok=True)
    if not no_db:
        emit_sql(rows, gate_texts, outdir / "characters_bot_travel_edges.sql")
        (outdir / "characters_bot_travel_schema.sql").write_text(SCHEMA_SQL, encoding="utf-8")
        with open(outdir / "content_keys.tsv", "w", encoding="utf-8") as fh:
            fh.write("src_line\tkind\tcontent_key\tdb_ref_type\tdb_ref_id\n")
            for r in rows:
                fh.write(f"{r.src_line}\t{r.kind}\t{r.content_key}\t{r.ref_type}\t{r.ref_id}\n")
    drop_reasons = Counter(re_group(d[0]) for d in drops)
    summary = {
        "parsed": sum(v for k, v in stats.items() if k.startswith("parsed:")),
        "skipped": sum(1 for d in drops if d[0].startswith("skipped")),
        "parse_errors": parse_errors, "emitted": len(rows), "dup": dup,
        "gate_refs": sum(1 for r in rows if r.gate_id), "gates_distinct": len(gate_texts),
        "demoted": stats["two_way demoted (no reverse DB fact)"],
        "parsed_by_kind": Counter({HINT_KIND[k[7:]]: v for k, v in stats.items() if k.startswith("parsed:")}),
        "emitted_by_kind": Counter(r.kind for r in rows), "basis": basis, "drop_reasons": drop_reasons,
        "drop_kz": Counter((d[1], d[2]) for d in drops if not d[0].startswith("skipped")),
        "gap_classes": Counter(d[6] for d in drops), "overlay_applied": applied,
        "pin_line": pin_line, "collisions": collisions, "shared_keys": shared,
        "const_hits": const_hits, "const_why": {n: const_why(n) for n in const_hits},
    }
    (outdir / "report.md").write_text(report_text(summary), encoding="utf-8")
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
    if collisions:
        click.echo(f"compile_travel: {len(collisions)} content_key collision(s) (a contract change, not a suffix):",
                   err=True)
        for k, v in collisions.items():
            click.echo(f"  {k}: {', '.join(v)}", err=True)
        return 1
    return 0


def re_group(reason):
    """Group per-zone reasons (`zone unresolved: X/1`) under one heading."""
    reason = re.sub(r"(for node|TaxiNodes|custom taxi node|taxi node) -?\d+", r"\1 N", reason)
    return reason.split(":")[0] + (":" + reason.split(":", 1)[1] if reason.startswith(("skipped", "gate is constant")) else "")


def _check_events(facts):
    import travel_vocab as V
    for name, eid in V.EVENTS.items():
        have = facts.events.get(name)
        if have is not None and have != eid:
            click.echo(f"warning: EVENTS['{name}']={eid} but world.game_event has {have}", err=True)


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.option("--client", type=click.Path(), default=None, help="client _retail_ dir (default: <checkout>/client/_retail_)")
@click.option("--librover-dir", type=click.Path(), default=None, help="dir holding data_transit/dungeons/items.lua")
@click.option("--dbc", type=click.Path(), default=None, help="DB2 dir (default: <checkout>/data/dbc/enUS)")
@click.option("--out", type=click.Path(), default="build/travel-edges", show_default=True)
@click.option("--tdb", type=click.Path(exists=True), default=None, help="read the world facts from a TDB world SQL dump")
@click.option("--db", default="docker exec wowmidnight-db mysql -uroot -ptrinitycore world -N -e", show_default=True,
              help="mysql command prefix (SELECT only); used when --tdb is not given")
@click.option("--diagnose", is_flag=True, help="with --tdb: add the nearest spawn of ANY kind/filter and the nearest "
              "areatrigger to dropped.tsv (why a 'no fact near source' drop is a gap or a filter)")
@click.option("--no-db", is_flag=True, help="skip the DB cross-check: report-only run (undeclared-predicate gate, "
              "counts); writes NO sql")
@click.option("--repin", is_flag=True, help="rewrite zygor-pin.json from the current Zygor data (a deliberate refresh)")
@click.option("--no-pin", is_flag=True, help="skip the Zygor pin check (fixtures/tests only)")
@click.option("--pin", "pin_file", type=click.Path(), default=str(M.PIN_FILE), show_default=True)
@click.option("--overlay", "overlay_file", type=click.Path(), default=str(M.OVERLAY_FILE), show_default=True)
@click.option("--radius-src", default=25.0, show_default=True, help="yards: gameobject/creature near the source point")
@click.option("--radius-dst", default=400.0, show_default=True, help="yards: DB teleport target vs LibRover destination")
@click.option("--radius-dungeon", default=80.0, show_default=True, help="yards: entrance fact near a dungeon source")
@click.option("--radius-spell", default=150.0, show_default=True, help="yards: spell_target_position vs destination")
@click.option("--radius-item", default=300.0, show_default=True, help="yards: item use-spell target vs destination")
def main(client, librover_dir, dbc, out, tdb, db, diagnose, no_db, repin, no_pin, pin_file, overlay_file, radius_src, radius_dst, radius_dungeon, radius_spell,
         radius_item):
    """Compile LibRover travel data to the bot_travel_edge / bot_travel_gate migration."""
    root = runtime_root()
    client_dir = Path(client) if client else root / "client" / "_retail_"
    libdir = Path(librover_dir) if librover_dir else client_dir / LIBROVER_SUB
    dbc_dir = Path(dbc) if dbc else root / "data" / "dbc" / "enUS"
    if not (libdir / "data_transit.lua").exists():
        raise click.ClickException(f"{libdir}/data_transit.lua not found (use --client/--librover-dir)")
    radii = Radii(src=radius_src, dst=radius_dst, dungeon_src=radius_dungeon, spell_dst=radius_spell,
                  item_dst=radius_item)
    source = None if no_db else (DB.DumpSource(tdb) if tdb else DB.MysqlSource(db))
    # LibRover lives in the _retail_ dir the guide compiler wants
    diag = DB.load_diag(tdb) if (diagnose and tdb) else None
    rc = run_compile(libdir, str(client_dir), str(dbc_dir), source, out, radii, no_db, diag_grid=diag, pin_path=None if no_pin else pin_file, repin=repin,
                     overlay_path=overlay_file)
    sys.exit(rc)


if __name__ == "__main__":
    main()
