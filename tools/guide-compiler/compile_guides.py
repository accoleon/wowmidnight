#!/usr/bin/env python3
"""
compile_guides.py -- turn RestedXP (RXPGuides) and Zygor leveling guides into a
normalized, server-usable quest route.

This is the *offline compiler* component of the bot questing strategy
(see docs/bot-questing-strategy.md). It reads the guide addons that ship inside
the game client and emits step records that a TrinityCore bot engine can walk:
which quests to accept/turn in, at whom, in what order, and where.

The guide data is proprietary (Zygor is commercial, RestedXP is paid/freemium),
so this tool is run locally and its OUTPUT MUST NOT be committed to the repo.
It writes to --out (default ./build/guide-routes, git-ignored).

Usage:
    tools/guide-compiler/compile_guides.py \
        --client client/_retail_ \
        --out build/guide-routes

    # with optional coverage cross-check against the live world DB
    tools/guide-compiler/compile_guides.py --coverage \
        --db "docker exec wowmidnight-db mysql -uroot -ptrinitycore world -N -e"

Output:
    <out>/routes.jsonl     one JSON record per normalised guide step
    <out>/routes.sql       optional import (bot_guide_step) if --sql
    <out>/coverage.txt     quest/NPC coverage report (with --coverage)
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from collections import Counter, defaultdict

# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------

RXP_ACTION_RE = re.compile(r"^\.([a-zA-Z][a-zA-Z0-9]*)\s*(.*)$")
ZYP_QID_RE = re.compile(r"##\s*(\d+)")
ZYP_QOBJ_RE = re.compile(r"\|q\s+(\d+)/(\d+)")
ZYP_GOTO_RE = re.compile(r"\|goto\s+([^|]+?)\s+(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)")
RXP_GOTO_RE = re.compile(r"^\.goto\s+(-?\d+)\s*,\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)")
RXP_ZONE_RE = re.compile(r"^\.zone\s+(-?\d+)")
RXP_MOB_RE = re.compile(r"^\.mob\s+(.+)$")

# Actions that are pure prose / client UI and carry no server meaning.
RXP_IGNORED = {
    "arrowtext", "title", "link", "tip", "skipgossip", "skipgossipid",
    "clicknext", "gossipoption", "macro", "disablecheckbox", "hidewindow",
    "hideflytext", "timer", "cooldown", "aura", "unitscan", "line",
    "ach", "achievement", "achievementcomplete", "reputation", "train",
    "buy", "vendor", "hs", "hsbatching", "home", "fly", "flyable", "noflyable",
    "xp", "xprate", "pve", "pvp", "dmf", "fresh", "veteran", "warboard",
    "itemcount", "collectpet", "questgoto", "abandon", "daily", "dailyturnin",
    "waypoint", "scenario", "isInScenario", "enterScenario", "leaveScenario",
    "convertquest", "isOnQuest", "isNotOnQuest", "isQuestAvailable",
    "isQuestComplete", "isQuestNotComplete", "isQuestTurnedIn", "requirement",
    "note", "completewith", "requires", "label", "next", "subgroup", "group",
    "name", "version", "retail", "classic", "displayname", "internal",
    "defaultfor", "chapter", "chapters", "sticky", "optional", "loop",
}

# Only these RXP actions drive server-side behaviour in milestone 1.
RXP_CORE_ACTIONS = {
    "accept", "turnin", "complete", "collect", "use", "cast", "target",
    "mob", "goto", "zone", "isQuestTurnedIn",
}


def num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def parse_level_band(text):
    """Pull a (min,max) level band out of a guide title/subgroup string."""
    if not text:
        return None, None
    m = re.search(r"\((\d+)\s*[-–]\s*(\d+)\)", text)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"\((\d+)\)", text)
    if m:
        return int(m.group(1)), int(m.group(1))
    return None, None


def guess_faction(name, text):
    n = (name + " " + text).lower()
    has_a = "alliance" in n
    has_h = "horde" in n
    if has_a and not has_h:
        return "Alliance"
    if has_h and not has_a:
        return "Horde"
    return "Both"


# ---------------------------------------------------------------------------
# RestedXP parser
# ---------------------------------------------------------------------------

def iter_rxp_guides(path):
    """Yield (header_text, steps_text) for each RegisterGuide([[...]]) in a file."""
    try:
        txt = open(path, encoding="utf-8", errors="ignore").read()
    except OSError:
        return
    # RXPGuides.RegisterGuide([[...]]) -- possibly wrapped in a line comment.
    for m in re.finditer(r"RegisterGuide\(\[\[(.*?)\]\]\)", txt, re.S):
        block = m.group(1)
        yield block


def parse_rxp_block(block, source_file):
    lines = block.splitlines()
    header_lines, step_lines = [], []
    in_steps = False
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        if not in_steps and not s.startswith("step"):
            header_lines.append(s)
        if s == "step":
            in_steps = True
            step_lines.append("")
            continue
        if in_steps:
            step_lines.append(s)

    header = "\n".join(header_lines)
    fields = {}
    for ln in header_lines:
        m = re.match(r"#(\w+)\s*(.*)", ln)
        if m:
            fields[m.group(1)] = m.group(2).strip()
        else:
            # condition lines like: << Alliance / !Hunter / >45
            fields.setdefault("_conditions", []).append(ln)

    name = fields.get("name", os.path.basename(source_file))
    group = fields.get("group", "")
    subgroup = fields.get("subgroup", "")
    level_min, level_max = parse_level_band(subgroup) or (None, None)
    if level_min is None:
        level_min, level_max = parse_level_band(name)
    faction = guess_faction(name, header)

    guide = {
        "source": "rxp",
        "guide": name,
        "guide_group": group,
        "guide_subgroup": re.sub(r"\|c[0-9A-Fa-f]{8}|\|r", "", subgroup),
        "display_name": fields.get("displayname", name),
        "next": fields.get("next"),
        "level_min": level_min,
        "level_max": level_max,
        "faction": faction,
        "file": os.path.basename(source_file),
    }
    return guide, step_lines


def parse_rxp_steps(guide, step_lines, start_order=0):
    records = []
    order = start_order
    for raw in step_lines:
        if raw == "":
            order += 1
            continue
        s = raw.strip()
        # split off trailing condition after << or >>? keep raw for context
        action_m = RXP_ACTION_RE.match(s)
        if not action_m:
            continue
        action = action_m.group(1)
        args = action_m.group(2).strip()
        if action in RXP_IGNORED:
            continue

        rec = dict(guide)
        rec.update({"order": order, "action": action, "raw": s})
        rec["quest_id"] = None
        rec["objective_index"] = None
        rec["npc_id"] = None
        rec["npc_name"] = None
        rec["coords"] = None

        if action in ("accept", "turnin", "complete", "collect", "dailyturnin"):
            m = re.match(r"(-?\d+)", args)
            if m:
                rec["quest_id"] = int(m.group(1))
            if "," in args:
                parts = args.split(",", 2)
                if len(parts) >= 2 and parts[1].strip().isdigit():
                    rec["objective_index"] = int(parts[1].strip())
        elif action == "goto":
            m = RXP_GOTO_RE.match(s)
            if m:
                rec["coords"] = {
                    "frame": "uimap",
                    "map": int(m.group(1)),
                    "x": float(m.group(2)),
                    "y": float(m.group(3)),
                }
        elif action == "zone":
            m = RXP_ZONE_RE.match(s)
            if m:
                rec["zone_map_id"] = int(m.group(1))
        elif action == "mob":
            m = RXP_MOB_RE.match(s)
            if m:
                rec["npc_name"] = m.group(1).strip()
        elif action == "target":
            if args:
                rec["npc_name"] = args.split(">>", 1)[0].strip()
        elif action in ("use", "cast"):
            rec["spell_or_item"] = args.split()[0] if args else None

        records.append(rec)
    return records


# ---------------------------------------------------------------------------
# Zygor parser
# ---------------------------------------------------------------------------

ZYP_GUIDE_RE = re.compile(
    r'RegisterGuide\(\s*"((?:[^"\\]|\\.)*)"\s*,\s*\{(.*?)\}\s*,\s*\[\[(.*?)\]\]\s*\)',
    re.S,
)


def parse_zygor_file(path):
    try:
        txt = open(path, encoding="utf-8", errors="ignore").read()
    except OSError:
        return
    for m in ZYP_GUIDE_RE.finditer(txt):
        name = m.group(1).replace("\\\\", "\\")
        meta = m.group(2)
        body = m.group(3)
        level_min, level_max = parse_level_band(name)
        faction = guess_faction(name, txt[:2000])
        # Zygor chains guides with a `next="..."` field in the RegisterGuide
        # metadata table (the same pointer the client follows when it says a
        # guide is finished). Capture it so the runtime can continue afterwards.
        next_m = re.search(r'\bnext\s*=\s*"((?:[^"\\]|\\.)*)"', meta)
        next_guide = next_m.group(1).replace("\\\\", "\\") if next_m else None
        guide = {
            "source": "zygor",
            "guide": name,
            "guide_group": name.split("\\")[0] if "\\" in name else "",
            "guide_subgroup": "\\".join(name.split("\\")[1:-1]),
            "display_name": name.split("\\")[-1],
            "next": next_guide,
            "level_min": level_min,
            "level_max": level_max,
            "faction": faction,
            "file": os.path.basename(path),
        }
        yield guide, body


def parse_zygor_goto(s):
    """The `|goto <zone>/<mapid> x,y` coordinate of a Zygor line, or None."""
    gm = ZYP_GOTO_RE.search(s)
    if not gm:
        return None
    zone = gm.group(1).strip()
    hint = re.search(r"/(\d+)", gm.group(1))
    return {
        "frame": "zone",
        "zone": zone.split("/")[0].strip(),
        "map_hint": int(hint.group(1)) if hint else None,
        "x": float(gm.group(2)),
        "y": float(gm.group(3)),
    }


def parse_zygor_block(lines):
    """The (quest_id, objective_index, coords) the lines of one `step` block share.

    A Zygor block is one objective: `click Kurzen Cage##4154` / `|tip Upstairs ...` /
    `Rescue Berrin Burnquill |q 26736/1 |goto Northern Stranglethorn/0 56.5,20.3`. The
    interaction line names *what* to interact with and the objective lines carry the
    quest, the objective index and the point - so a `click` line has none of the three
    of its own and takes them from its siblings.
    """
    quest = None
    coords = None
    for s in lines:
        if quest is None:
            om = ZYP_QOBJ_RE.search(s)
            if om:
                quest = (int(om.group(1)), int(om.group(2)))
        if coords is None:
            coords = parse_zygor_goto(s)
        if quest and coords:
            break
    qid, obj_index = quest or (None, None)
    return qid, obj_index, coords


def load_gameobject_index(db_cmd):
    """(entry ids, name -> entries) of `world.gameobject_template`, or None.

    The compiler has to know which of the ids Zygor's `click` lines name still exist:
    333 of the 2 073 distinct ids the levelling guides name do not (see
    resolve_click_object). None when the world DB cannot be queried at all - the ids
    are then carried as Zygor wrote them, and the runtime's own
    `GetGameObjectTemplate` check is the only one (a stale id is skipped there with a
    reason, not stalled on).
    """
    try:
        out = subprocess.run(shlex.split(db_cmd) + ["SELECT entry, name FROM gameobject_template;"],
                             capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None

    ids = set()
    names = defaultdict(set)
    for line in out.stdout.splitlines():
        parts = line.split("\t", 1)
        if len(parts) != 2 or not parts[0].strip().isdigit():
            continue
        entry = int(parts[0])
        ids.add(entry)
        names[parts[1]].add(entry)
    return ids, names


def resolve_click_object(go_index, name, raw_id):
    """The gameobject entry a `click <name>##<id>` line names, and how it was found.

    Zygor's own id is not a reliable key: `click Kurzen Cage##4154` means gameobject
    204828 "Kurzen Cage" (4154 is a *creature* template in this data), and 333 of the
    ids the levelling guides name exist in no `gameobject_template` row. So the id is
    used when the world has it, and when it does not the line's own *name* is the
    fallback - but only for a line that carried an id at all: a `click <name>` line
    without one is Zygor's looser form (``click Soulwell``, ``click the mailbox``),
    and turning those into steps of their own is a different, much wider change than
    the `##<id>` lines this one is about.
    """
    if go_index is None:
        # No world DB: carry the id as written and let the loader check it.
        return raw_id, "unchecked"

    ids, names = go_index
    if not raw_id:
        return None, "unknown"
    if raw_id in ids:
        return raw_id, "id"
    if name:
        entries = names.get(name)
        if entries and len(entries) == 1:
            return next(iter(entries)), "name"
    return None, "unknown"


def parse_zygor_steps(guide, body, go_index=None, stats=None):
    records = []
    stats = stats if stats is not None else Counter()
    blocks = []
    order = -1
    current = None
    for raw in body.splitlines():
        s = raw.strip()
        if s == "step":
            order += 1
            current = []
            blocks.append((order, current))
            continue
        if not s or order < 0:
            continue
        current.append(s)

    for order, lines in blocks:
        # A `click` line borrows these from the block's own objective lines.
        block_qid, block_obj_index, block_coords = parse_zygor_block(lines)

        for s in lines:
            # structured directives start with a known keyword
            m = re.match(r"(\w+)\s+(.*)", s)
            if not m:
                continue
            verb, rest = m.group(1).lower(), m.group(2)
            name = rest.split("##")[0].strip() or None
            action = None
            if verb in ("accept",):
                action = "accept"
            elif verb in ("turnin", "turn-in"):
                action = "turnin"
            elif verb in ("kill", "defeat", "slay"):
                action = "kill"
            elif verb in ("collect", "loot"):
                action = "collect"
            elif verb in ("talk", "speak", "clicknpc"):
                action = "talk"
            elif verb in ("use",):
                action = "use"
            elif verb in ("cast",):
                action = "cast"
            elif verb in ("click",):
                # Zygor's gameobject click: `click Kurzen Cage##4154`. `clicknpc`
                # above is the creature form and stays a `talk`.
                action = "click"
            else:
                # a step may still carry |q <quest>/<n> and |goto without a verb
                action = "objective"

            qm = ZYP_QID_RE.search(s)
            hash_id = int(qm.group(1)) if qm else None
            qid = None
            obj_index = None
            om = ZYP_QOBJ_RE.search(s)
            if om:
                qid = int(om.group(1))
                obj_index = int(om.group(2))
            if verb in ("accept", "turnin", "turn-in") and hash_id:
                qid = hash_id
            coords = parse_zygor_goto(s)

            gameobject_id = None
            gameobject_name = None
            if action == "click":
                gameobject_id, found = resolve_click_object(go_index, name, hash_id)
                gameobject_name = name
                if gameobject_id is None:
                    # The line names an object the world does not have (a stale id
                    # with no name match), or carries no id at all. Keep the meaning
                    # it had before the click existed - an `objective` step walking
                    # to its own point - instead of inventing a click target.
                    stats["click_stale" if hash_id else "click_no_id"] += 1
                    action = "objective"
                else:
                    stats["click_steps"] += 1
                    stats["click_by_" + found] += 1
                    # The quest/objective/point of the interaction are on the
                    # block's objective lines, not on the click line.
                    if qid is None:
                        qid = block_qid
                    if obj_index is None:
                        obj_index = block_obj_index
                    if coords is None:
                        coords = block_coords

            rec = dict(guide)
            rec.update({
                "order": order,
                "action": action,
                "raw": s,
                "quest_id": qid,
                "objective_index": obj_index,
                "npc_id": None,
                "npc_name": None,
                "item_id": None,
                # The gameobject a `click` step clicks (`click Kurzen Cage##4154` ->
                # 204828). Resolved against `gameobject_template` at compile time,
                # because Zygor's own id may be a Cata-era one the world no longer
                # has (`##4154` is a creature here); the runtime checks the entry
                # again before it walks anywhere.
                "gameobject_id": gameobject_id,
                "coords": coords,
                # Zygor's `|noway` marker: the step must not be *walked* - the guide
                # expects a flight path / portal / boat to cover it. The runtime
                # refuses the walk mode for such a step and needs an actionable one
                # (`BotTravelMgr`), so the marker has to survive compilation.
                "no_walk": 1 if "|noway" in s else 0,
            })
            if gameobject_name is not None:
                # Not a column: the name Zygor gave the object, kept in routes.jsonl
                # so a compile can be audited against the world data.
                rec["gameobject_name"] = gameobject_name
            # ##<id> means different things per verb: NPC for interaction verbs,
            # item for collect/buy, and quest for accept/turnin.
            if verb in ("talk", "speak", "clicknpc", "kill", "defeat", "slay"):
                rec["npc_id"] = hash_id
                rec["npc_name"] = name
            elif verb in ("collect", "loot", "buy", "use"):
                # `use <item>##<id>` names the item to use; `cast <spell>##<id>` names a
                # spell, which is a different column (not modelled here).
                rec["item_id"] = hash_id
            elif verb in ("accept", "turnin", "turn-in"):
                rec["npc_name"] = name
            # Drop pure-prose "objective" steps that carry no quest, target or map.
            # A `click` step is never dropped here: its object is its target.
            if action == "objective" and not (qid or coords or rec["npc_id"]):
                continue
            records.append(rec)
    return records


# ---------------------------------------------------------------------------
# Coverage
# ---------------------------------------------------------------------------

def load_ids(cmd, table_sql):
    try:
        out = subprocess.run(shlex.split(cmd) + [table_sql],
                             capture_output=True, text=True, timeout=300)
        if out.returncode != 0:
            return None
        return set(int(x.split()[0]) for x in out.stdout.splitlines() if x.strip())
    except (OSError, subprocess.SubprocessError):
        return None


def coverage_report(db_cmd, records, out_path):
    db_quests_raw = load_ids(db_cmd, "SELECT ID FROM quest_template;")
    if db_quests_raw is None:
        with open(out_path, "w") as f:
            f.write("coverage skipped: could not query the database\n")
        return "coverage skipped (db query failed)"
    db_quests = db_quests_raw
    db_starters = load_ids(db_cmd, "SELECT DISTINCT quest FROM creature_queststarter;") or set()
    db_enders = load_ids(db_cmd, "SELECT DISTINCT quest FROM creature_questender;") or set()
    db_objectives = load_ids(db_cmd, "SELECT DISTINCT QuestID FROM quest_objectives;") or set()
    db_creatures = load_ids(db_cmd, "SELECT entry FROM creature_template;") or set()

    qids = {r["quest_id"] for r in records if r.get("quest_id")}
    npc_ids = {r["npc_id"] for r in records if r.get("npc_id")}

    lines = []
    lines.append(f"steps: {len(records)}")
    lines.append(f"distinct quests: {len(qids)}")
    lines.append(f"  present in world.quest_template: {len(qids & db_quests)} "
                 f"({100 * len(qids & db_quests) / max(1, len(qids)):.1f}%)")
    lines.append(f"  have quest_objectives:           {len(qids & db_objectives)} "
                 f"({100 * len(qids & db_objectives) / max(1, len(qids)):.1f}%)")
    lines.append(f"  have creature_queststarter:      {len(qids & db_starters)} "
                 f"({100 * len(qids & db_starters) / max(1, len(qids)):.1f}%)")
    lines.append(f"  have creature_questender:        {len(qids & db_enders)} "
                 f"({100 * len(qids & db_enders) / max(1, len(qids)):.1f}%)")
    lines.append(f"distinct NPC ids: {len(npc_ids)}")
    lines.append(f"  present in creature_template:    {len(npc_ids & db_creatures)} "
                 f"({100 * len(npc_ids & db_creatures) / max(1, len(npc_ids)):.1f}%)")
    text = "\n".join(lines) + "\n"
    with open(out_path, "w") as f:
        f.write(text)
    return text


# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--client", default="client/_retail_",
                    help="path to the _retail_ client dir containing Interface/AddOns")
    ap.add_argument("--out", default="build/guide-routes",
                    help="output directory (git-ignored)")
    ap.add_argument("--coverage", action="store_true",
                    help="cross-check quest/NPC ids against the live world DB")
    ap.add_argument("--db", default="docker exec wowmidnight-db mysql -uroot -ptrinitycore world -N -e",
                    help="mysql command prefix used by --coverage")
    ap.add_argument("--sql", action="store_true", help="also emit routes.sql")
    ap.add_argument("--kind", choices=("leveling", "all"), default="leveling",
                    help="leveling = only leveling routes (default); all = every guide file")
    ap.add_argument("--source", choices=("zygor", "rxp", "all"), default="zygor",
                    help="which addon to parse (default: zygor; RestedXP guides are "
                         "speed-runner routes and are not used by the bots)")
    ap.add_argument("--limit", type=int, default=0, help="limit guides parsed (debug)")
    args = ap.parse_args()

    addons = os.path.join(args.client, "Interface", "AddOns")
    if args.kind == "leveling":
        rxp_dirs = [
            os.path.join(addons, "RXPGuides", "Guides", "Retail", "Leveling"),
            os.path.join(addons, "RXPGuides", "Guides", "Retail", "Endgame", "Midnight"),
        ]
        zygor_dirs = [
            os.path.join(addons, "ZygorGuidesViewer", "Guides-Retail", "Leveling"),
        ]
    else:
        rxp_dirs = [os.path.join(addons, "RXPGuides", "Guides", "Retail")]
        zygor_dirs = [os.path.join(addons, "ZygorGuidesViewer", "Guides-Retail")]

    def skip(path):
        return args.kind == "leveling" and os.path.basename(path).endswith("Trial.lua")

    os.makedirs(args.out, exist_ok=True)
    records = []
    guide_count = 0
    stats = Counter()

    def add(recs):
        nonlocal guide_count
        if recs:
            records.extend(recs)
            guide_count += 1

    # RXP (optional: not used by the bot runtime; Zygor is the reference).
    if args.source in ("rxp", "all"):
        for d in rxp_dirs:
            for path in sorted(glob.glob(os.path.join(d, "**", "*.lua"), recursive=True)):
                for block in iter_rxp_guides(path):
                    guide, steps = parse_rxp_block(block, path)
                    add(parse_rxp_steps(guide, steps))
                    if args.limit and guide_count >= args.limit:
                        return finish(args, records, guide_count, stats)

    # Zygor
    if args.source in ("zygor", "all"):
        # Which of Zygor's `click <name>##<id>` object ids the world still has.
        go_index = load_gameobject_index(args.db)
        print("gameobject index:",
              f"{len(go_index[0])} entries" if go_index else "unavailable (ids carried unchecked)")
        for d in zygor_dirs:
            for path in sorted(glob.glob(os.path.join(d, "**", "*.lua"), recursive=True)):
                if skip(path):
                    continue
                for guide, body in parse_zygor_file(path):
                    add(parse_zygor_steps(guide, body, go_index, stats))
                    if args.limit and guide_count >= args.limit:
                        return finish(args, records, guide_count, stats)

    return finish(args, records, guide_count, stats)


def finish(args, records, guide_count, stats=None):
    jsonl = os.path.join(args.out, "routes.jsonl")
    with open(jsonl, "w") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    by_action = Counter(r["action"] for r in records)
    by_source = Counter(r["source"] for r in records)
    summary = {
        "guides": guide_count,
        "steps": len(records),
        "by_source": dict(by_source),
        "by_action": dict(by_action.most_common(40)),
        # `click <gameobject>##<id>` lines (roadmap item 103). `click_steps` are the
        # compiled steps; `click_unresolved` counts the lines that named no object
        # this world has, which keep the meaning they had before (`objective`).
        "click": dict(stats or {}),
    }
    with open(os.path.join(args.out, "summary.json"), "w") as f:
        json.dump(summary, f, indent=2)

    print(f"parsed {guide_count} guides / {len(records)} steps -> {jsonl}")
    print("top actions:", ", ".join(f"{k}={v}" for k, v in by_action.most_common(12)))
    if stats:
        print("click lines:",
              f"{stats['click_steps']} steps"
              f" (by id {stats['click_by_id']}, by name {stats['click_by_name']},"
              f" unchecked {stats['click_by_unchecked']}),"
              f" {stats['click_stale']} stale id(s) and {stats['click_no_id']} line(s) without one"
              f" (kept as objective steps, or dropped when they carried nothing else)")

    if args.coverage:
        rep = coverage_report(args.db, records, os.path.join(args.out, "coverage.txt"))
        print(rep)

    if args.sql:
        sql_path = os.path.join(args.out, "routes.sql")
        with open(sql_path, "w") as f:
            f.write("-- generated by tools/guide-compiler/compile_guides.py\n")
            # Empty the tables first so routes.sql is safe to re-import (the
            # explicit `id` values would otherwise collide on a second run).
            f.write("TRUNCATE TABLE bot_guide_step;\n")
            f.write("TRUNCATE TABLE bot_guide_next;\n")
            seen_next = set()
            for i, r in enumerate(records):
                coords = r.get("coords") or {}
                f.write(
                    "INSERT INTO bot_guide_step (id,source,guide,faction,level_min,level_max,"
                    "step_order,action,quest_id,objective_index,item_id,gameobject_id,npc_id,npc_name,"
                    "coord_frame,coord_map,x,y,no_walk) VALUES (%d,%s,%s,%s,%s,%s,%d,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%d);\n"
                    % (
                        i,
                        sqlq(r["source"]), sqlq(r["guide"]), sqlq(r.get("faction")),
                        sqlq(r.get("level_min")), sqlq(r.get("level_max")),
                        r["order"], sqlq(r["action"]),
                        sqlq(r.get("quest_id")), sqlq(r.get("objective_index")),
                        sqlq(r.get("item_id")), sqlq(r.get("gameobject_id")),
                        sqlq(r.get("npc_id")), sqlq(r.get("npc_name")),
                        sqlq(coords.get("frame")), sqlq(coords.get("map") or coords.get("zone")),
                        sqlq(coords.get("x")), sqlq(coords.get("y")),
                        1 if r.get("no_walk") else 0,
                    )
                )
            # One guide -> next-guide row per guide (a guide name can be
            # registered more than once, e.g. Leveling vs Trial files, with the
            # same or a slightly different `next`; keep the first).
            for r in records:
                next_guide = r.get("next")
                if not next_guide or next_guide == r["guide"]:
                    continue
                key = (r["source"], r["guide"])
                if key in seen_next:
                    continue
                seen_next.add(key)
                f.write(
                    "INSERT INTO bot_guide_next (source,guide,next_guide) VALUES (%s,%s,%s);\n"
                    % (sqlq(r["source"]), sqlq(r["guide"]), sqlq(next_guide))
                )
        print(f"wrote {sql_path}")


def sqlq(v):
    if v is None:
        return "NULL"
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("\\", "\\\\").replace("'", "''") + "'"


if __name__ == "__main__":
    main()
