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
It writes to --out (default <repo>/build/guide-routes, git-ignored).

Usage:
    tools/guide-compiler/compile_guides.py \
        --client client/_retail_ \
        --out build/guide-routes

    # with the world-DB passes (tc-probe's snapshot: tools/tc-probe/README.md) and the coverage report
    tools/guide-compiler/compile_guides.py --coverage \
        --db "docker exec tc-probe-db mysql --default-character-set=utf8mb4 -uroot -ptcprobe world -N -e"

Output:
    <out>/routes.jsonl     one JSON record per normalised guide step
    <out>/targets.jsonl    what the leveling rows need from the world, one JSON record per target (with --db)
    <out>/floor_unproven.jsonl  the leveling points whose floor nothing proves (with --db and a navmesh directory)
    <out>/routes.sql       optional import (bot_guide_step) if --sql
    <out>/routes_points.sql  with --sql: bot_guide_step_point (hunt points), imported only where the table exists
    <out>/routes_paths.sql   with --sql: bot_guide_step_path (Zygor dungeon `path` waypoints), imported only where the table exists
    <out>/routes_jumps.sql   with --sql: bot_guide_step_jump (|next jumps) + the accept_or marks, imported only where the table exists
    <out>/coverage.txt     quest/NPC coverage report (with --coverage)
    <out>/report.md        tc-probe's Defects section (with --db): event gates, dead targets, phase findings
    <out>/defects.tsv      one row per probe finding (with --db)
    <out>/characters_bot_guide_step_defect.sql   the dead-target rows (with --db)
"""

from __future__ import annotations

import copy
import dataclasses
import glob
import fnmatch
import json
import math
import os
import re
import shlex
import shutil
import statistics
import subprocess
import zlib
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from pycommon import atomic_write, parser, repo_root, sql_literal  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guide_heights  # noqa: E402
import guide_targets  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tc-probe"))
import defects as tcdefects  # noqa: E402
import snapshot as tcsnapshot  # noqa: E402
import world as tcworld  # noqa: E402

# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------

ZYP_QID_RE = re.compile(r"##\s*(\d+)")
# `|  gossip 107110`: the addon trims a tag, so blanks between the bar and the tag's word are not part of it.
ZYP_TAG_GAP_RE = re.compile(r"\|[ \t]+(?=[a-z])")
ZYP_QOBJ_RE = re.compile(r"\|q\s+(\d+)/(\d+)")
# Item 1103: Zygor's `|count K` on a quest-objective goal line (Goal.lua `GOALTYPES.q` iscomplete: done at `num >= count`).
ZYP_COUNT_RE = re.compile(r"\|count\s+(\d+)")
# `|cast Runeforging##53428` / `|cast 310143`: the spell a line casts, whatever the line's first word.
ZYP_CAST_TAG_RE = re.compile(r"\|cast\s+(?:[^|#]*##\s*)?(\d+)")
# Item 761: Zygor's `Select _"I'm ready."_ |gossip 122851` - the GossipOptionID of the option the step picks.
ZYP_GOSSIP_RE = re.compile(r"\|gossip\s+(\d+)\b")
# Item 1167: the option's text, `Select _"I challenge you, death knight!"_` (with or without a `|gossip`): the hint that
# matches this core's world data, whose gossip_menu_option ids are placeholders. Group 1 is the words, up to the
# closing `"_` that ends the line or is followed by a `|` tag.
ZYP_SELECT_TEXT_RE = re.compile(r'\bSelect\s+_"(.+?)"_(?=\s*(?:\||$))')
ZYP_COLOR_RE = re.compile(r"\|c[0-9a-fA-F]{8}|\|r")


def gossip_option_text(line):
    """The words of a line's `Select _"..."_` option (Zygor colour codes stripped, the rest verbatim), or None."""
    m = ZYP_SELECT_TEXT_RE.search(line)
    if not m:
        return None
    text = ZYP_COLOR_RE.sub("", m.group(1)).strip()
    return text[:255] or None
# Group 4 is the optional `< N` arrival radius (yards) after the coordinates.
ZYP_WALK_RE = re.compile(r"\|walk(?=\s|\||$)")
ZYP_GOTO_RE = re.compile(r"\|goto\s+([^|]+?)\s+(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)(?:\s*<\s*(\d+(?:\.\d+)?))?")
# Item 777: Zygor's level gate - `Reach Level 86 |ding 86`, or a line that is `ding 50` alone.
ZYP_DING_RE = re.compile(r"\|ding\s+(\d+)\b|^ding\s+(\d+)\s*(?:\||$)")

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
# RestedXP front end
# ---------------------------------------------------------------------------
#
# The RXPReloaded addon registers a guide as `RXPGuides.RegisterGuide([[...]])` text (GuideLoader.lua
# `ParseGuide`). This front end reads that text the way the addon's loader does and lowers every step to the text
# `parse_zygor_steps` reads, so a RestedXP guide and a Zygor guide become the same intermediate record and share
# every pass after it (location, binding, conditions, kill / talk ids, the SQL writer). The bot runtime therefore
# sees only the verb set the Zygor leveling parser emits.
#
# Lowering (the semantics are the addon's own: functions.lua, one function per `.verb`):
#   .accept Q                          -> `accept <name>##Q`            .turnin / .dailyturnin Q -> `turnin`
#   .complete Q,N[,K] (+ .mob)         -> `kill <name>` bound to `|q Q/N [|count K]`
#   .complete Q,N (+ .target, no .mob) -> `talk <name>` bound to the pair
#   .complete Q,N (+ .use / .cast)     -> `use` / `cast` bound to the pair
#   .complete Q,N alone                -> `Complete |q Q/N`; `resolve_rxp_rows` types it from quest_objectives
#   .collect ITEM,N[,Q,flags]          -> `collect N <item>##ITEM [|q Q/O]`
#   .fp / .home / .buy / .xp           -> `fpath` / `home` / `buy` / `Reach Level L |ding L`
#   .goto UiMapID,x,y[,radius]         -> `|goto @uimap:<id> x,y [<radius]` on the step's rows
#   .skipgossipid / .gossipoption ID   -> `|gossip ID`
#   `<< tag`                           -> `|only if <tag as a Zygor expression>` (step line: the whole block)
#   .isOnQuest / .isQuestTurnedIn ...  -> a standalone `|only if haveq(..)` / `completedq(..)` ... (the step shows only then)
#   #completewith                      -> `|sticky` on the step; the steps it covers list it in `sticky_orders`

RXP_REGISTER_RE = re.compile(r"RegisterGuide\(\[\[(.*?)\]\]\)", re.S)
RXP_COMMENT_RE = re.compile(r"--[^\r\n]*")
RXP_COLOR_RE = re.compile(r"\|c(?:[0-9a-fA-F]{8}|RXP_[A-Za-z]+_)|\|r|\|T[^|]*?\|t|\|n")
RXP_TAG_RE = re.compile(r"^#(\S+)\s*(=?)\s*(.*)$")
RXP_COMMAND_RE = re.compile(r"^\.(\S+)\s*(.*)$")
RXP_INCLUDE_RE = re.compile(r"(.*?)\s*\\\\?\s*([^\\]+)")
RXP_INCLUDE_RANGE_RE = re.compile(r"(.*?)@([^@\-]+)-?([^@\-]*)$")
RXP_ADDONS_DIR = ("Interface", "AddOns")
RXP_ADDON_NAME = "RXPReloaded Retail"    # compared with runs of spaces collapsed: the shipped folder name has had one or two
RXP_SNIPPETS = ("Interface", "AddOns", "RXPGuides", "Guides", "Retail", "Snippits.lua")
# `#name` / `#subgroup` level band and the faction suffix of a guide name.
RXP_FACTION_SUFFIX_RE = re.compile(r"\(\s*([AH])\s*\)\s*\d*\s*$")

# Coverage: (RXP command or directive, outcome) -> count. Outcomes: `row <verb>` (lowered to a row line),
# `condition` (a `|only if`), `step` (a step-level mark the record carries), `ignored: <why>`, `dropped: <why>`.
RXP_FALLBACK_STEPS = 12          # how far ahead a point-less `#completewith` step looks for the point it runs at
RXP_COVERAGE = Counter()
RXP_EMITTED = Counter()          # the lowered line kinds `parse_zygor_steps` was given
RXP_GUIDE_STATS = Counter()      # guide-level facts (guides, steps, includes, duplicates ...)
RXP_INCLUDE_MISSING = Counter()
RXP_NEXT_KEYS = set()            # the keys of the guides this compile lowers: the targets a `#next` can name
RXP_NEXT_LOG = []                # (guide key, resolved `#next` key, names a compiled guide)


def rxp_cov(name, outcome):
    RXP_COVERAGE[(name, outcome)] += 1


def rxp_clean(text):
    """A display text with the addon's colour / texture escapes removed."""
    return re.sub(r"\s+", " ", RXP_COLOR_RE.sub("", text or "")).replace("|", "").strip()


def rxp_split_cond(line):
    """`(code, cond)`: the loader cuts a line at its first `<<` (`line:gsub("%s*<<%s*(.+)")`)."""
    m = re.search(r"\s*<<\s*(.+)$", line)
    return (line[:m.start()].rstrip(), m.group(1).strip()) if m else (line, None)


# --- `<<` tags -> a Zygor condition expression --------------------------------------------------------------

RXP_TAG_WORD_ALIASES = {"dk": "DeathKnight", "harronir": "Haranir", "undead": "Undead", "scourge": "Undead"}
RXP_TRUE_WORDS = {"retail", "df", "mists", "tww", "midnight"}


def _rxp_entry_expr(entry, stats):
    """One `!?word` entry of a `<<` tag as a Zygor expression, or None when the word is no condition at all."""
    neg = entry.startswith("!")
    word = entry[1:] if neg else entry
    low = word.lower()
    if word.isdigit():
        expr = "level >= %d" % int(word)
    elif low in RXP_TAG_WORD_ALIASES:
        expr = RXP_TAG_WORD_ALIASES[low]
    elif low in CLASS_BY_SEGMENT_LOWER or low in COND_RACES or low in ("alliance", "horde"):
        expr = word
    elif low in RXP_TRUE_WORDS:
        expr = "true"
    elif low in ("male", "female"):
        expr = "unitsex() == %d" % (2 if low == "male" else 3)
    else:
        # applies(): a word that is neither class, race, faction, level, game nor locale never matches the player
        stats["unknown_tag_word"] += 1
        RXP_COVERAGE[("<<", "dropped: unknown tag word -> never (%s)" % word)] += 1
        expr = "false"
    return ("not (%s)" % expr) if neg else expr


def rxp_cond_expr(text, stats=None):
    """The Zygor expression of a `<<` tag (`applies()` in GuideLoader.lua): `/` separates alternatives, spaces
    AND the entries of one, `!` negates an entry, `( ... )` groups."""
    stats = stats if stats is not None else Counter()
    groups = []

    def hold(m):
        groups.append(("not " if m.group(1) else "") + "(" + _rxp_alts(m.group(2)) + ")")
        return " \x00%d " % (len(groups) - 1)

    def _rxp_alts(t):
        alts = []
        for part in t.split("/"):
            entries = []
            for e in part.split():
                m = re.fullmatch(r"\x00(\d+)", e)
                entries.append(groups[int(m.group(1))] if m else _rxp_entry_expr(e, stats))
            if entries:
                alts.append(" and ".join(entries))
        if not alts:
            return "true"
        return alts[0] if len(alts) == 1 else " or ".join("(%s)" % a for a in alts)

    text = re.sub(r"\s+", " ", text.strip())
    prev = None
    while prev != text:
        prev = text
        text = re.sub(r"(!?)\(\s*([^()]*?)\s*\)", hold, text, count=1)
    return _rxp_alts(text)


def rxp_cond_wrap(expr):
    """The expression as a `|only if` text whose first word is a class only when it is a single class lock."""
    return expr if " or " not in expr else "(%s)" % expr


# --- guide text -> structure --------------------------------------------------------------------------------

def rxp_parse_block(block):
    """`(header lines, steps)` of one RegisterGuide text; a step is `{cond, lines}` (GuideLoader.lua:1090)."""
    header, steps, cur = [], [], None
    for raw in RXP_COMMENT_RE.sub("", block).splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("step"):
            cur = {"cond": rxp_split_cond(line)[1], "lines": []}
            steps.append(cur)
        elif cur is None:
            header.append(line)
        else:
            cur["lines"].append(line)
    return header, steps


def rxp_split_args(cmd, rest):
    """`(args, text)` of a `.cmd args >>text` line: `.mob` / `.target` / `.unitscan` split on `;`, the rest on `,`."""
    text = None
    m = re.search(r"\s*>>\s*(.*)$", rest)
    if m:
        text = m.group(1) or None
        rest = rest[:m.start()]
    rest = rest.strip()
    if cmd in ("mob", "target", "unitscan"):
        args = [a for a in re.split(r"\s*;\s*", rest) if a]
    else:
        args = [a for a in re.sub(r"\s*,\s*", ",", rest).split(",") if a]
    return args, text


def rxp_parse_step(raw):
    """A step as the viewer sees it: `tags` (first wins, with their `<<`), `elements` (`.cmd` lines and text lines)."""
    tags, elements = {}, []
    for line in raw["lines"]:
        code, cond = rxp_split_cond(line)
        if code.startswith("#"):
            m = RXP_TAG_RE.match(code)
            if m and m.group(1) not in tags:
                tags[m.group(1)] = (m.group(3).strip(), cond)
            continue
        m = RXP_COMMAND_RE.match(code)
        if m:
            args, text = rxp_split_args(m.group(1), m.group(2))
            elements.append({"cmd": m.group(1), "args": args, "text": text, "cond": cond, "raw": line})
        elif code:
            elements.append({"cmd": None, "args": [], "text": code, "cond": cond, "raw": line})
    return {"cond": raw["cond"], "tags": tags, "elements": elements}


def rxp_resolve_next(value, group, keys):
    """The guide key a `#next` value names (functions.lua `next`): alternatives are separated by `;`, each is
    `Group\\Name` (the group of an earlier alternative carries on to a later one that names none) or a bare name in
    the guide's own group; the first that names a compiled guide wins, the last stays when none does."""
    value = RXP_COLOR_RE.sub("", value).strip()
    current, key = group, None
    for alt in (a.strip() for a in value.split(";")):
        if not alt:
            continue
        if "\\" in alt:
            current, alt = (part.strip() for part in alt.rsplit("\\", 1))
        key = "%s\\%s" % (current, alt)
        if key in keys:
            return key
    return key or value


def rxp_pick(entries, faction):
    """The value of the first header entry `(value, cond)` that applies to `faction` (loader: first wins)."""
    for value, cond in entries:
        if cond is None or cond.strip().lower() == (faction or "").lower():
            return value
    return entries[0][0] if entries else None


def rxp_parse_guide(block, source_file):
    """A parsed guide dict, or None when the text has no `#group` / `#name` (the loader skips it)."""
    header, raw_steps = rxp_parse_block(block)
    fields, enabled = defaultdict(list), []
    for line in header:
        code, cond = rxp_split_cond(line)
        if not code and cond:
            enabled.append(cond)
            continue
        m = RXP_TAG_RE.match(code)
        if m:
            fields[m.group(1)].append((m.group(3).strip(), cond))
    if not fields.get("name") or not fields.get("group"):
        return None
    faction = None
    for tag in enabled:
        low = tag.strip().lower()
        if low in ("alliance", "horde"):
            faction = low.capitalize()
    name = rxp_pick(fields["name"], faction)
    group = rxp_pick(fields["group"], faction)
    subgroup = RXP_COLOR_RE.sub("", rxp_pick(fields.get("subgroup", []), faction) or "")
    if faction is None:
        for value, cond in fields["name"]:
            if cond and cond.strip().lower() in ("alliance", "horde"):
                faction = cond.strip().capitalize()
                break
    if faction is None:
        sm = RXP_FACTION_SUFFIX_RE.search(name)
        faction = {"A": "Alliance", "H": "Horde"}.get(sm.group(1)) if sm else None
    guide_class = None
    for tag in enabled:
        low = tag.strip().lower()
        words = [w for w in re.split(r"[\s/]+", tag.strip()) if w]
        if len(words) == 1 and RXP_TAG_WORD_ALIASES.get(low, words[0]).lower() in CLASS_BY_SEGMENT_LOWER:
            guide_class = next(c for c in CLASS_IDS if c.lower() == RXP_TAG_WORD_ALIASES.get(low, words[0]).lower())
    return {
        "group": group, "name": name, "subgroup": subgroup, "key": "%s\\%s" % (group, name),
        "fields": fields, "enabled": enabled, "faction": faction or "Both", "class": guide_class,
        "displayname": rxp_clean(rxp_pick(fields.get("displayname", []), faction) or name),
        "steps": [rxp_parse_step(s) for s in raw_steps], "file": os.path.basename(source_file),
    }


def rxp_read_guides(path):
    """Every guide of one file, in file order."""
    try:
        txt = open(path, encoding="utf-8", errors="ignore").read()
    except OSError:
        return []
    out = []
    for m in RXP_REGISTER_RE.finditer(txt):
        g = rxp_parse_guide(m.group(1), path)
        if g is not None:
            out.append(g)
    return out


def rxp_step_shown(step, stats):
    """The addon's `stepLogic` for a new account at xp rate 1: `#disabled`, `#xprate`, `#veteran` hide a step."""
    tags = step["tags"]
    if "disabled" in tags:
        stats["steps_hidden_disabled"] += 1
        return False
    if "xprate" in tags:
        m = re.match(r"^([<>]?)\s*(\d+\.?\d*)-?(\d*\.?\d*)", tags["xprate"][0])
        if m:
            op, a, b = m.group(1), m.group(2), m.group(3)
            lo, hi = 1.0, 4095.0
            if op == "<":
                lo, hi = 0.0, float(a) - 1e-4
            elif op == ">":
                lo, hi = float(a) + 1e-4, 4095.0
            else:
                lo, hi = float(a), float(b) if b else 4095.0
            if not lo <= 1.0 <= hi:
                stats["steps_hidden_xprate"] += 1
                return False
    if "veteran" in tags and "fresh" not in tags:
        stats["steps_hidden_veteran"] += 1
        return False
    return True


def rxp_resolve_include(value, top_group, index):
    """`(guide, start label, stop label, key)` of an `#include` value; `guide` is None when nothing defines it.

    `Group\\Name[@start-stop]` names a guide of another group; a bare name is in the including guide's group."""
    value = value.strip()
    m = RXP_INCLUDE_RE.match(value)
    group, name = (m.group(1), m.group(2)) if m else (top_group, value)
    start = stop = None
    mr = RXP_INCLUDE_RANGE_RE.match(name)
    if mr:
        name, start, stop = mr.group(1), mr.group(2), mr.group(3)
    key = "%s\\%s" % (group, name.strip())
    return index.get(key), (start or None), (stop or None), key


def rxp_expand(guide, index, stats):
    """The guide's steps with every `#include` expanded the way `addon.ProcessGuideTable` does.

    Returns `[(step, extra conditions, origin)]`: `origin` is the included guide's key (None: the guide's own step)."""
    out = []
    group = guide["group"]

    def process(g, start, stop, conds, origin, active):
        begun = start is None
        for step in g["steps"]:
            if not rxp_step_shown(step, stats):
                continue
            label = step["tags"].get("label", (None,))[0]
            if not begun:
                if label == start:
                    begun = True
                else:
                    continue
            inc = step["tags"].get("include")
            only_include = bool(inc) and not step["elements"] and "requires" not in step["tags"] and "label" not in step["tags"]
            if not only_include:
                out.append((step, list(conds), origin))
            if inc and not inc[0].startswith("*"):
                include(inc[0], conds + ([inc[1]] if inc[1] else []) + ([step["cond"]] if step["cond"] else []), active)
            if stop and label == stop:
                return
        if not begun:
            stats["include_label_missing"] += 1

    def include(value, conds, active):
        target, start, stop, key = rxp_resolve_include(value, group, index)
        if target is None:
            RXP_INCLUDE_MISSING[key] += 1
            rxp_cov("#include", "dropped: no guide of that name in the Reloaded file or the base snippets")
            return
        if target is guide or id(target) in active:
            rxp_cov("#include", "dropped: the guide includes itself")
            return
        rxp_cov("#include", "step: expanded")
        stats["includes_expanded"] += 1
        process(target, start, stop, conds, key, active | {id(target)})

    head = guide["fields"].get("include")
    if head:
        value = rxp_pick(head, guide["faction"])
        include(value, [], {id(guide)})
    process(guide, None, None, [], None, {id(guide)})
    return out


# --- step -> Zygor text -------------------------------------------------------------------------------------

def rxp_parse_goto(args, ctx):
    """`{ui, x, y, radius}` of a `.goto zone,x,y[,radius]`, or None when the zone is not a UiMapID."""
    if len(args) < 3:
        return None
    zone = args[0]
    if not re.fullmatch(r"\d+", zone):
        return None
    try:
        x, y = float(args[1]), float(args[2])
    except ValueError:
        return None
    radius = None
    if len(args) > 3:
        try:
            radius = float(args[3])
        except ValueError:
            radius = None
    return {"ui": int(zone), "x": args[1], "y": args[2], "radius": radius if radius and radius > 0 else None}


def rxp_goto_text(g):
    if g is None:
        return ""
    return " |goto @uimap:%d %s,%s%s" % (g["ui"], g["x"], g["y"], " < %g" % g["radius"] if g["radius"] else "")


def rxp_quest_names(text, drop):
    """The quest / item name an RXP `>>Accept X` text carries."""
    name = rxp_clean(text)
    name = re.sub(r"^(?:%s)\s+" % drop, "", name, flags=re.I)
    return name.replace("#", "").strip()


# Chromie's creature entry and the gossip option of her "Select a timeline" menu: the row `.chromietime N` lowers to
# is the one the Zygor Chromie Time guide's dispatch step carries.
RXP_CHROMIE_NPC = 167032
RXP_CHROMIE_GOSSIP = 51901
RXP_CHROMIE_GOSSIP_TEXT = "(Recommended) Select a timeline."
# the rows of a step a path point can attach to (a bound row of any action does too)
RXP_HUNT_ACTIONS = ("kill", "collect", "objective")
RXP_OBJECTIVE_ACTIONS = ("kill", "talk", "use", "cast")   # the action rows of a step that act for its `.complete` lines
RXP_STICKY_METAS = {}            # guide key -> its steps' metas, for `rxp_extend_sticky`

# commands whose line is display or addon state only
RXP_DISPLAY_ONLY = {
    "arrowtext": "an on-screen arrow caption", "title": "a window title", "link": "a web link", "tip": "a tip window",
    "timer": "a countdown the window shows", "macro": "a macro the player pastes", "disablecheckbox": "a window checkbox",
    "hidewindow": "a window flag", "line": "a map line", "waypoint": "a map marker", "unitscan": "a nameplate scan list",
    "hideflytext": "a window flag", "cooldown": "a spell cooldown shown on the step", "wpradius": "a map marker radius",
    "clicknext": "a window button to the next guide", "emote": "a /emote the player types", "logout": "a window prompt",
    "pve": "a pvp/pve toggle hint", "pvp": "a pvp/pve toggle hint", "dmf": "a Darkmoon Faire hint", "skipgossip": "a gossip hint with no option id",
    "leavescenario": "a scenario hint", "xprate": "an xp-rate hint",
}
# commands the bot's runtime has no row for
RXP_UNMAPPED = {
    "vendor": "a vendor stop has no verb", "fly": "a flight is the runtime's own travel",
    "noflyable": "a flying hint", "flyable": "a flying hint", "hs": "a hearthstone use is the runtime's own travel",
    "hsbatching": "a hearthstone hint", "abandon": "abandoning a quest has no verb", "daily": "a daily-quest hint",
    "acceptmap": "a map hint for accepting",
    "reputation": "a reputation goal has no verb",
    "collectpet": "a pet goal has no verb", "collectcurrency": "a currency goal has no verb", "skill": "a skill goal has no verb",
    "questgoto": "a quest-log point", "deathskip": "a death skip", "group": "a group-quest hint",
    "isworldquestavailable": "a world quest skip has no condition", "subzone": "a subzone goal has no verb",
}


def _rxp_ids(args):
    out = []
    for a in args:
        m = re.match(r"-?(\d+)", a)
        if m:
            out.append(int(m.group(1)))
    return out


def rxp_goto_applies(el, faction):
    """False for a `.goto` whose `<<` tag never holds for the guide's faction (`.goto 84,... << Alliance` in a Horde
    guide): the loader drops such a line. A tag that also names a class, race or level is left to the player."""
    if not el["cond"] or faction not in FACTIONS:
        return True
    expr = rxp_cond_expr(el["cond"], Counter())
    words = set(re.findall(r"[A-Za-z]\w*", expr)) - {"and", "or", "not", "true", "false"}
    if not words or not {w.lower() for w in words} <= {"alliance", "horde"}:
        return True
    env = {w: w.lower() == faction.lower() for w in words}
    return bool(eval(expr, {"__builtins__": {}, "true": True, "false": False}, env))   # only and / or / not over the two


def rxp_step_first_goto(step, faction=None):
    """The first `.goto` of a step that names a UiMapID and applies to the faction, or None."""
    for el in step["elements"]:
        if el["cmd"] == "goto" and rxp_goto_applies(el, faction):
            g = rxp_parse_goto(el["args"], None)
            if g is not None:
                return g
    return None


_DBC_TABLES = {}         # (table, directory) -> the open wowdb2 table


def dbc_table(name, directory):
    """The client DB2 `name` under `directory`, opened once per run (several passes read the same large tables).
    Raises what `wowdb2.open_table` raises, and ImportError without the reader."""
    if (name, directory) not in _DBC_TABLES:
        reader = os.path.join(str(repo_root()), "dev-tools", "wowdb2")
        if reader not in sys.path:
            sys.path.insert(0, reader)
        import wowdb2
        _DBC_TABLES[(name, directory)] = wowdb2.open_table(name, directory=directory)
    return _DBC_TABLES[(name, directory)]


_RXP_EQUIPPABLE = None


def rxp_equippable_items():
    """The item ids ItemSparse gives an InventoryType (gear, bags): an RXP `.use` of one equips it. Empty when the
    DB2s cannot be read."""
    global _RXP_EQUIPPABLE
    if _RXP_EQUIPPABLE is None:
        _RXP_EQUIPPABLE = frozenset()
        reader = os.path.join(str(repo_root()), "dev-tools", "wowdb2")
        if WORLD_DBC and os.path.isdir(reader) and os.path.isdir(WORLD_DBC):
            try:
                sparse = dbc_table("ItemSparse", WORLD_DBC)
                _RXP_EQUIPPABLE = frozenset(r.id for r in sparse.records if int(r["InventoryType"] or 0) != 0)
            except (ImportError, OSError, KeyError):
                pass
    return _RXP_EQUIPPABLE


_RXP_SCENARIO = None


def rxp_scenario_tables():
    """`(steps, children, scenarios)` of the client's scenario DB2s: `steps` {ScenarioStep id: Criteriatreeid},
    `children` {CriteriaTree id: [(OrderIndex, id, CriteriaID)]}, `scenarios` {ScenarioStep id: ScenarioID}. All
    empty when the DB2s cannot be read."""
    global _RXP_SCENARIO
    if _RXP_SCENARIO is None:
        _RXP_SCENARIO = ({}, {}, {})
        reader = os.path.join(str(repo_root()), "dev-tools", "wowdb2")
        if WORLD_DBC and os.path.isdir(reader) and os.path.isdir(WORLD_DBC):
            if reader not in sys.path:
                sys.path.insert(0, reader)
            try:
                import wowdb2
                step_rows = wowdb2.open_table("ScenarioStep", directory=WORLD_DBC).records
                steps = {r.id: int(r["Criteriatreeid"] or 0) for r in step_rows}
                scenarios = {r.id: int(r["ScenarioID"] or 0) for r in step_rows}
                kids = defaultdict(list)
                for r in wowdb2.open_table("CriteriaTree", directory=WORLD_DBC).records:
                    if int(r["Parent"] or 0):
                        kids[int(r["Parent"])].append((int(r["OrderIndex"] or 0), r.id, int(r["CriteriaID"] or 0)))
                _RXP_SCENARIO = (steps, {k: sorted(v) for k, v in kids.items()}, scenarios)
            except (ImportError, OSError, KeyError):
                pass
    return _RXP_SCENARIO


def rxp_scenario_criterion(stage, index):
    """`(CriteriaTree id, why)` of the `index`-th (1-based) criterion of ScenarioStep `stage`: the tree's children
    by OrderIndex then id, a child that has children of its own replaced by them. The id is 0 and `why` names the
    reason when the DB2s do not give one."""
    steps, kids, _scenarios = rxp_scenario_tables()
    if stage not in steps:
        return 0, "ScenarioStep %d is not in the DB2s" % stage if steps else "the DB2s are not readable"
    flat = []

    def walk(tree, depth):
        for _order, tid, _crit in kids.get(tree, ()):
            if kids.get(tid) and depth < 8:
                walk(tid, depth + 1)
            else:
                flat.append(tid)

    walk(steps[stage], 0)
    if not 1 <= index <= len(flat):
        return 0, "criterion %d is past the step's %d" % (index, len(flat))
    return flat[index - 1], None


def rxp_and_cond(a, b):
    """The `<<` text of A and B (either may be None)."""
    return b if not a else a if not b else "(%s) (%s)" % (a, b)


def rxp_convert_elements(elements, conv, ids_of=None):
    """The step's elements with the guide's `.convertquest` table applied to the quest ids of its `.accept`,
    `.turnin`, `.dailyturnin` and `.complete` lines: a line of a converted quest becomes one line per conversion
    (the new id, under the conversion's `<<` tag) and, when every conversion is conditional, the original under
    the tag that none of them applies."""
    if not conv:
        return elements
    out = []
    for el in elements:
        cmd = (el["cmd"] or "").lower()
        ids = _rxp_ids(el["args"][:1]) if cmd in ("accept", "turnin", "dailyturnin", "complete") else []
        entries = conv.get(ids[0]) if ids else None
        if not entries:
            out.append(el)
            continue
        unconditional = False
        none_of = None
        own = re.fullmatch(r"\s*(alliance|horde)\s*", el["cond"] or "", re.I)
        for dst, cond in entries:
            tag = re.fullmatch(r"\s*(alliance|horde)\s*", cond or "", re.I)
            if cond is None:
                unconditional = True
            else:
                none_of = rxp_and_cond(none_of, "!(%s)" % cond)
            if own and tag and own.group(1).lower() != tag.group(1).lower():
                rxp_cov("convertquest applied", "ignored: the line's faction tag excludes the conversion's")
                continue
            out.append(dict(el, args=[str(dst)] + el["args"][1:], cond=rxp_and_cond(el["cond"], cond)))
            rxp_cov("convertquest applied", "row %s: the quest id is the guide's converted id%s" % (cmd, " (under its tag)" if cond else ""))
        if not unconditional:
            if own and none_of and all(re.fullmatch(r"\s*%s\s*" % own.group(1), c or "", re.I) for _d, c in entries):
                continue
            out.append(dict(el, cond=rxp_and_cond(el["cond"], none_of)))
    return out


def rxp_quest_call(fn, ids, conv, stats):
    """`fn(ids)` of a quest test (`haveq`, `completedq`, `readyq`) with the guide's `.convertquest` table applied: a
    converted id is the new id where its tag holds and the old id where no conversion's tag does."""
    if not any(i in conv for i in ids):
        return "%s(%s)" % (fn, ",".join(str(i) for i in ids))
    parts = []
    for i in ids:
        entries = conv.get(i)
        if not entries:
            parts.append("%s(%d)" % (fn, i))
            continue
        unconditional = False
        none_of = []
        for dst, cond in entries:
            if cond is None:
                unconditional = True
                parts.append("%s(%d)" % (fn, dst))
            else:
                tag = rxp_cond_expr(cond, stats)
                none_of.append("not (%s)" % tag)
                parts.append("((%s) and %s(%d))" % (tag, fn, dst))
        if not unconditional:
            parts.append("(%s and %s(%d))" % (" and ".join(none_of), fn, i))
        rxp_cov("convertquest applied", "condition %s: the quest id is the guide's converted id" % fn)
    return " or ".join(parts)


def rxp_gate(el, expr, stats):
    """The `|only if` text that skips a step on the condition `expr` of a skip line `el` carrying its own `<<`:
    a line the tag does not apply to is not loaded, so the step is gated only where the tag holds."""
    if not el["cond"]:
        return expr
    tag = rxp_cond_expr(el["cond"], stats)
    return "(not (%s)) or (%s)" % (tag, expr) if tag != "true" else expr


def rxp_goal_text(prefix, text, fallback):
    """One row's text: the verb-first-word `prefix` and the element's own text (colours, `|` and `#` removed)."""
    body = rxp_clean(text).replace("#", "").strip() or fallback
    return "%s %s" % (prefix, body)


def rxp_requires_outcome(label, ctx):
    """The coverage outcome of one `#requires` label. The addon holds a step while the labelled step is active (a
    sticky step stays active beside the steps after it); the runtime finishes or skips a step before it starts the
    next and loads `sticky` without acting on it, so a labelled step that comes first is never active when the
    step starts."""
    at = ctx.get("labels", {}).get(label)
    here = ctx.get("order")
    if at is None:
        return "dropped: the label names no step of the guide, so the addon does not hold the step"
    sticky = "a sticky step" if at in ctx.get("sticky_orders", ()) else "a plain step"
    if here is None or at < here:
        return "dropped: the labelled step (%s) comes first; the runtime finishes a step before the next" % sticky
    if at == here:
        return "dropped: the step names its own label"
    return ("dropped: the labelled step (%s) comes later; the addon holds the step only while another sticky step is "
            "active, and the runtime has none active between steps" % sticky)


def rxp_lower_step(step, extra_conds, ctx, fallback_goto=None):
    """`(lines, meta)`: the Zygor text of one step (without its `step` line) and what the guide pass keeps."""
    lines = []
    meta = {"sticky": False, "completewith": None, "label": None, "kills": False, "hunt_gotos": [], "pair_groups": []}
    tags = step["tags"]
    stats = ctx["stats"]
    if ctx.get("conv"):
        step = dict(step, elements=rxp_convert_elements(step["elements"], ctx["conv"]))
    for tag in tags:
        if tag == "requires":
            for label in re.findall(r"[^;]+", tags["requires"][0]):
                rxp_cov("#requires", rxp_requires_outcome(label.strip(), ctx))
        elif tag in ("optional", "loop", "next", "chapter", "hidewindow", "title", "arrowtext", "subgroup", "df", "dmf",
                     "chapters", "internal", "hideflytext", "subweight"):
            rxp_cov("#" + tag, "ignored: display only")
        elif tag in ("xprate", "veteran", "fresh", "disabled"):
            rxp_cov("#" + tag, "step: shown or hidden once, by the new-account rule")
        elif tag in ("completewith", "label", "include", "sticky"):
            rxp_cov("#" + tag, "step: kept on the record")
        else:
            rxp_cov("#" + tag, "ignored: not a step directive the bot uses")
    cw = tags.get("completewith")
    if cw:
        meta["sticky"] = True
        meta["completewith"] = cw[0].strip()
        lines.append("|sticky")
    if "sticky" in tags:
        meta["sticky"] = True
        if not cw:
            lines.append("|sticky")
    if "label" in tags:
        meta["label"] = tags["label"][0].strip()

    # block conditions: the step line's own `<<` and the include chain's
    block_conds = list(extra_conds) + ([step["cond"]] if step["cond"] else [])
    for c in block_conds:
        ex = rxp_cond_expr(c, stats)
        rxp_cov("<<", "condition: step line")
        if ex != "true":
            lines.append("|only if " + rxp_cond_wrap(ex))
    # the step's gotos, in order; each action row takes the nearest goto before it, else the first
    gotos = []
    faction = ctx.get("faction")
    for el in step["elements"]:
        if el["cmd"] == "goto":
            if not rxp_goto_applies(el, faction):
                rxp_cov("goto", "dropped: the line's faction tag excludes the guide's")
                continue
            g = rxp_parse_goto(el["args"], ctx)
            if g is None:
                rxp_cov("goto", "dropped: the zone is not a UiMapID")
                continue
            gotos.append(g)
    used_gotos = set()
    first_goto = gotos[0] if gotos else fallback_goto

    completes = []
    if any(el["cmd"] == "complete" for el in step["elements"]) and any(
            el["cmd"] == "use" and set(_rxp_ids(el["args"])[:1]) & ctx.get("optional_items", set()) for el in step["elements"]):
        rxp_cov("use", "dropped: a travel toy the guide shows only to a player who carries it")
        step = dict(step, elements=[el for el in step["elements"] if not (
            el["cmd"] == "use" and set(_rxp_ids(el["args"])[:1]) & ctx["optional_items"])])
    for el in step["elements"]:
        if el["cmd"] == "complete":
            ids = _rxp_ids(el["args"])
            if len(ids) >= 2:
                completes.append((ids[0], ids[1], ids[2] if len(ids) > 2 else None, el))
    # One `.complete` per class / race variant (`.complete 28757,1 << Human Mage` ...): each variant is its own quest
    # with its own objective, so the step's action rows are written once per variant, each with its own `|q` and
    # `|only if`, instead of one row bound to the first variant's quest and every variant's objective.
    variants = []
    if any(c[3]["cond"] for c in completes):
        for c in completes:
            for v in variants:
                if v[0] == c[3]["cond"]:
                    break
            else:
                variants.append((c[3]["cond"], c))
    # the `Q/N` pairs that are done together: every `.complete` of the step, or of one variant's tag
    for tag in ([v[0] for v in variants] or [None]):
        meta["pair_groups"].append(tuple(dict.fromkeys((c[0], c[1]) for c in completes if not variants or c[3]["cond"] == tag)))
    has = {c: any(el["cmd"] == c for el in step["elements"]) for c in
           ("mob", "target", "use", "usespell", "cast", "accept", "turnin", "dailyturnin", "skipgossipid", "gossipoption")}
    gossips = []
    for el in step["elements"]:
        if el["cmd"] in ("skipgossipid", "gossipoption"):
            gossips += _rxp_ids(el["args"][:1] if el["cmd"] == "gossipoption" else el["args"])
    if gossips:
        lines.append("Select |gossip %d" % gossips[0])
        RXP_EMITTED["gossip"] += 1
    action_lines = 0
    chromie = []                 # `.chromietime N`: (UIChromieTimeExpansionInfo id, element)
    first_action = {"at": None}  # where the step's first action row sits in `lines`
    cur = first_goto
    goto_i = 0
    complete_lines_done = False

    def line_cond(el):
        if not el["cond"]:
            return ""
        ex = rxp_cond_expr(el["cond"], stats)
        rxp_cov("<<", "condition: row line")
        return "" if ex == "true" else " |only if " + rxp_cond_wrap(ex)

    variant_rows = bool(variants) and any(has[c] for c in ("mob", "target", "use", "usespell", "cast"))
    variant_named = set()        # the (tag, quest, objective) the variants' action rows were written for

    def emit(kind, text, goto, el=None, own_cond=True):
        nonlocal action_lines
        if variant_rows and kind in ("kill", "talk", "use", "cast"):
            for tag, (q, n, _k, vel) in variants:
                variant_named.add((tag, q, n))
                emit_one(kind, "%s |q %d/%d" % (text, q, n), goto, el, own_cond, vel)
            return
        emit_one(kind, text, goto, el, own_cond)

    def emit_one(kind, text, goto, el, own_cond, vel=None):
        nonlocal action_lines
        RXP_EMITTED[kind] += 1
        action_lines += 1
        if first_action["at"] is None:
            first_action["at"] = len(lines)
        if goto is not None:
            used_gotos.add(id(goto))
        lines.append(text + rxp_goto_text(goto) + (line_cond(el) if el is not None and own_cond else "")
                     + (line_cond(vel) if vel is not None else ""))

    def emit_completes(goto, el=None):
        nonlocal complete_lines_done
        if complete_lines_done:
            return
        complete_lines_done = True
        if variant_rows:
            if first_goto is not None:
                used_gotos.add(id(first_goto))
            return
        if completes and first_action["at"] is None:
            first_action["at"] = len(lines)
        for q, n, k, cel in completes:
            text = "Complete |q %d/%d" % (q, n) + (" |count %d" % k if k else "")
            RXP_EMITTED["complete"] += 1
            if first_goto is not None:
                used_gotos.add(id(first_goto))
            lines.append(text + rxp_goto_text(first_goto) + (line_cond(cel) if variants else ""))

    for el in step["elements"]:
        cmd, args = el["cmd"], el["args"]
        if cmd is None:
            rxp_cov("text line", "ignored: display text")
            continue
        low = cmd.lower()
        if cmd == "goto":
            if not rxp_goto_applies(el, faction):
                continue
            g = rxp_parse_goto(args, ctx)
            if g is not None:
                cur = gotos[goto_i]
                goto_i += 1
            continue
        if cmd in ("accept", "turnin", "dailyturnin"):
            ids = _rxp_ids(args)
            if not ids:
                rxp_cov(cmd, "dropped: no quest id")
                continue
            verb = "accept" if cmd == "accept" else "turnin"
            name = rxp_quest_names(el["text"], "Accept|Turn in|Turnin|Turn-in|Complete|Deliver|Hand in") if el["text"] else ""
            emit(verb, "%s %s##%d" % (verb, name, ids[0]), cur, el)
            rxp_cov(cmd, "row " + verb)
        elif cmd == "complete":
            ids = _rxp_ids(args)
            if len(ids) < 2:
                rxp_cov(cmd, "dropped: no objective index")
                continue
            if not (has["mob"] or has["target"] or has["use"] or has["usespell"] or has["cast"]):
                rxp_cov(cmd, "row Complete (typed by the quest's objective)")
            else:
                rxp_cov(cmd, "row Complete (bound to the step's action row)")
            emit_completes(first_goto, el)
        elif cmd == "mob":
            if meta["completewith"] and not completes:
                # a `#completewith` step's quest-less `.mob` is a kill on the way to the label's step: no objective
                # ends it, and the addon hides it when the label's step completes
                rxp_cov(cmd, "dropped: an on-the-way kill of a #completewith step (no objective)")
                continue
            names = [re.sub(r"^\+", "", a).strip() for a in args]
            ids = [int(a) for a in names if a.isdigit()]
            labels = ";".join(a for a in names if not a.isdigit()) or "Creature"
            emit("kill", "kill %s%s" % (labels, ("##%d" % ids[0]) if ids else ""), first_goto if completes else cur, el)
            meta["kills"] = True
            rxp_cov(cmd, "row kill")
        elif cmd == "target":
            names = [re.sub(r"^\+", "", a).strip() for a in args]
            talk = bool(completes and not has["mob"] and not (has["use"] or has["usespell"] or has["cast"])) or bool(
                gossips and not (has["accept"] or has["turnin"] or has["dailyturnin"]) and not has["mob"])
            if talk and names:
                ids = [int(a) for a in names if a.isdigit()]
                labels = ";".join(a for a in names if not a.isdigit()) or "Creature"
                emit("talk", "talk %s%s" % (labels, ("##%d" % ids[0]) if ids else ""), first_goto if completes else cur, el)
                rxp_cov(cmd, "row talk")
            else:
                rxp_cov(cmd, "ignored: names the quest giver / target of another row")
        elif cmd in ("use", "usespell", "cast"):
            ids = _rxp_ids(args)
            if not ids:
                rxp_cov(cmd, "dropped: no id (a unit token)")
                continue
            if cmd == "use" and not completes and ids[0] in rxp_equippable_items():
                # `.use` of a piece of gear or a bag equips it: the bot's own gear logic does that
                rxp_cov(cmd, "dropped: equips gear or a bag (the bot's gear logic)")
                continue
            if cmd == "use":
                emit("use", "use Item##%d" % ids[0], first_goto if completes else cur, el)
                rxp_cov(cmd, "row use")
            else:
                emit("cast", "cast Spell##%d" % ids[0], first_goto if completes else cur, el)
                rxp_cov(cmd, "row cast")
        elif cmd == "collect":
            ids = _rxp_ids(args)
            if not ids:
                rxp_cov(cmd, "dropped: no item id")
                continue
            qty = ids[1] if len(ids) > 1 and ids[1] else 1
            pair = ""
            if len(ids) > 2 and ids[2]:
                flags = ids[3] if len(ids) > 3 else 0
                if flags and flags & (flags - 1) == 0:
                    pair = " |q %d/%d" % (ids[2], flags.bit_length())
                else:
                    pair = " |q %d" % ids[2]
            emit("collect", "collect %d Item##%d%s" % (qty, ids[0], pair), cur, el)
            rxp_cov(cmd, "row collect")
        elif cmd == "fp":
            name = " ".join(args) or rxp_quest_names(el["text"], "Get the|Get") or "Flight Path"
            emit("fpath", "fpath %s" % re.sub(r"\s+flight path$", "", name, flags=re.I), cur, el)
            rxp_cov(cmd, "row fpath")
        elif cmd == "home":
            inn = " ".join(args)
            emit("home", "home %s" % (inn if inn and not inn.isdigit() else "Inn"), cur, el)
            rxp_cov(cmd, "row home")
        elif cmd == "buy":
            ids = _rxp_ids(args)
            if not ids:
                rxp_cov(cmd, "dropped: no item id")
                continue
            qty = ids[1] if len(ids) > 1 and ids[1] else 1
            pair = " |q %d/%d" % (ids[2], ids[3]) if len(ids) > 3 and ids[2] and ids[3] else ""
            emit("buy", "buy %d Item##%d%s" % (qty, ids[0], pair), cur, el)
            rxp_cov(cmd, "row buy")
        elif cmd == "xp":
            # functions.lua `xp`: the first `[<]level[+-.]xp` found in the argument (a `>` is ignored); the second
            # argument is the skip flag (non-zero: the step is skipped, a negative one reverses the test)
            m = re.search(r"(<?)\s*(\d+)([+.\-]?\d*)", (args[0] if args else "").replace(" ", ""))
            skipstep = int(args[1]) if len(args) > 1 and re.fullmatch(r"-?\d+", args[1]) else 0
            if not m:
                rxp_cov(cmd, "dropped: no level")
                continue
            lvl = int(m.group(2))
            try:
                xp = float(m.group(3)) if m.group(3) not in ("", "+", "-", ".") else 0.0
            except ValueError:
                xp = 0.0
            reverse = m.group(1) == "<" or skipstep < 0
            if not skipstep:
                if reverse:
                    rxp_cov(cmd, "dropped: a reversed level goal has no row")
                else:
                    emit("ding", "Reach Level %d |ding %d" % (lvl, lvl), first_goto, el)
                    rxp_cov(cmd, "row ding")
            else:
                # C = the player has reached the level (the xp part is not modelled); skip when C holds, reversed: when it does not
                reached = ("level >= %d" if xp <= 0 else "level > %d") % lvl
                lines.append("|only if " + (reached if reverse else ("level < %d" if xp <= 0 else "level <= %d") % lvl))
                rxp_cov(cmd, "condition: skip-when-level")
        elif cmd == "maxlevel":
            m = re.match(r"(\d+)", args[0] if args else "")
            if m:
                lines.append("|only if level <= %d" % int(m.group(1)))
                rxp_cov(cmd, "condition: level")
            else:
                rxp_cov(cmd, "dropped: no level")
        elif cmd in ("vehicle", "exitvehicle"):
            if cmd == "vehicle":
                emit("vehicle", "Enter the vehicle |invehicle", cur, el)
            else:
                emit("exitvehicle", "Leave the vehicle |outvehicle", cur, el)
            rxp_cov(cmd, "row objective (%s)" % ("in_vehicle" if cmd == "vehicle" else "out_vehicle"))
        elif cmd in ("skipgossipid", "gossipoption"):
            rxp_cov(cmd, "step: gossip_option_id on the step's rows")
        elif low in ("isonquest", "isnotonquest", "isquestturnedin", "isquestavailable", "isquestcomplete", "isquestnotcomplete"):
            ids = _rxp_ids(args)
            if not ids:
                rxp_cov(cmd, "dropped: no quest id")
                continue
            fn, negated = {"isonquest": ("haveq", False), "isnotonquest": ("haveq", True),
                           "isquestturnedin": ("completedq", False), "isquestavailable": ("completedq", True),
                           "isquestcomplete": ("readyq", False), "isquestnotcomplete": ("readyq", True)}[low]
            call = rxp_quest_call(fn, ids, ctx.get("conv") or {}, stats)
            expr = "not " + (call if " or " not in call else "(%s)" % call) if negated else call
            lines.append("|only if " + rxp_cond_wrap(expr))
            rxp_cov(cmd, "condition: step shows only when %s%s" % ("not " if negated else "", fn))
        elif low == "itemcount":
            m = re.match(r"([<>]?)(=?)\s*(\d+)", "".join(args[1:2]))
            ids = _rxp_ids(args[:1]) if args else []
            ids = [int(i) for i in re.findall(r"\d+", args[0])] if args else []
            if m and ids:
                op = m.group(1) or ""
                eq = m.group(2)
                cmp_ = {("<", ""): "<", ("<", "="): "<=", (">", ""): ">", (">", "="): ">=", ("", "="): "==", ("", ""): ">="}[(op, eq)]
                expr = "itemcount(%s) %s %s" % (ids[0], cmp_, m.group(3))
                lines.append("|only if " + expr)
                rxp_cov(cmd, "condition: itemcount")
            else:
                rxp_cov(cmd, "dropped: no count")
        elif low == "aura":
            ids = _rxp_ids(args[:1])
            if ids and not el["text"]:
                reverse = bool(args and args[0].startswith("-"))
                lines.append("|only if " + ("hasbuff(%d)" if reverse else "not hasbuff(%d)") % ids[0])
                rxp_cov(cmd, "condition: aura")
            else:
                rxp_cov(cmd, "dropped: an aura goal with text completes a row, not a step")
        elif low == "chromietime":
            ids = _rxp_ids(args[:1])
            if ids:
                chromie.append((ids[0], el))
            else:
                rxp_cov(cmd, "dropped: no timeline id")
        elif low == "isinscenario":
            # the step is skipped while the player is not in the scenario (functions.lua isInScenario); the label
            # of the long form moves the viewer to that step, which the steps between do as well when each is
            # skipped outside the same scenario
            nums = _rxp_ids(args[:1])
            label = args[1].strip() if len(args) > 1 else None
            expr = "inscenario(%d)" % nums[0] if nums else "inscenario"
            lines.append("|only if " + rxp_cond_wrap(rxp_gate(el, expr, stats)))
            note = ""
            if label:
                at = ctx.get("labels", {}).get(label)
                here = ctx.get("order")
                if at is None:
                    note = " (the label names no step: no jump)"
                elif here is not None and at > here and all(
                        nums and nums[0] in ctx.get("scenario_gates", {}).get(o, ()) for o in range(here + 1, at)):
                    note = " (the steps up to the label are skipped outside the same scenario: the jump is the same walk)"
                else:
                    note = " (the jump to the label is not compiled: steps between are not gated by the scenario)"
            rxp_cov(cmd, "condition: skipped outside %s%s" % ("the scenario" if nums else "any scenario", note))
        elif low == "enterscenario":
            nums = _rxp_ids(args)
            if not nums:
                rxp_cov(cmd, "dropped: no scenario id")
                continue
            expr = "not (%s)" % " or ".join("inscenario(%d)" % n for n in nums)
            lines.append("|only if " + rxp_cond_wrap(rxp_gate(el, expr, stats)))
            rxp_cov(cmd, "condition: skipped inside the scenario")
        elif low == "scenario":
            stage_text = args[0].strip() if args else ""
            if stage_text.startswith("+"):
                rxp_cov(cmd, "dropped: a +stage goal is complete at once (ignoreProgress)")
                continue
            nums = _rxp_ids(args[:2])
            if len(nums) < 2 or not stage_text.isdigit() or not args[1].strip().isdigit():
                rxp_cov(cmd, "dropped: no stage or criterion index")
                continue
            stage, index = nums
            if cur is None:
                rxp_cov(cmd, "dropped: the step has no .goto, and a row with no point is dropped as prose")
                continue
            maxq = int(args[2]) if len(args) > 2 and args[2].strip().isdigit() else None
            scenario_id = rxp_scenario_tables()[2].get(stage)
            if not scenario_id:
                rxp_cov(cmd, "dropped: the ScenarioStep is not in the DB2s, so the runtime reads the goal as unknown")
                continue
            tree, why = rxp_scenario_criterion(stage, index)
            expr = "scenariocriteria(%d, %d%s)" % (stage, tree, ", %d" % maxq if maxq is not None else "")
            # the goal is readable only inside the step's scenario (false outside it), so the row is skipped
            # outside that scenario instead of waiting there for the step timeout
            gate = "inscenario(%d)" % scenario_id
            tag = rxp_cond_expr(el["cond"], stats) if el["cond"] else "true"
            if tag != "true":
                rxp_cov("<<", "condition: row line")
                gate = "(%s) and %s" % (tag, gate)
            emit("scenario", rxp_goal_text("Scenario", el["text"], "objective") + " |complete " + expr
                 + " |only if " + rxp_cond_wrap(gate), cur, el, own_cond=False)
            rxp_cov(cmd, "row scenario (scenario_criteria%s)" % ("" if tree else ", whole step: " + why))
        elif low == "zone":
            nums = _rxp_ids(args[:1])
            if not nums or not args[0].strip().isdigit():
                rxp_cov(cmd, "dropped: the zone is not a UiMapID")
                continue
            if cur is None:
                rxp_cov(cmd, "dropped: the step has no .goto, and a row with no point is dropped as prose")
                continue
            emit("zone", rxp_goal_text("Arrive", el["text"], "in the zone") + " |complete currentmapid == %d" % nums[0], cur, el)
            rxp_cov(cmd, "row zone (ui_map arrival)")
        elif low == "zoneskip":
            ids = [int(i) for i in re.findall(r"\d+", args[0])] if args and re.fullmatch(r"[\d+/]+", args[0].strip()) else []
            if not ids:
                rxp_cov(cmd, "dropped: the zone is not a UiMapID")
                continue
            flags = int(args[1]) if len(args) > 1 and args[1].strip().isdigit() else 0
            inside = " or ".join("currentmapid == %d" % i for i in ids)
            expr = inside if flags & 1 else "not (%s)" % inside
            lines.append("|only if " + rxp_cond_wrap(rxp_gate(el, expr, stats)))
            rxp_cov(cmd, "condition: skipped %s UiMap" % ("outside" if flags & 1 else "inside"))
        elif low == "subzoneskip":
            ids = _rxp_ids(args[:1])
            flags = int(args[1]) if len(args) > 1 and args[1].strip().isdigit() else 0
            if not ids:
                rxp_cov(cmd, "dropped: no area id")
                continue
            if flags & 2:
                rxp_cov(cmd, "dropped: flag 2 applies only where the player has no UiMap")
                continue
            inside = "areazone(%d) or areasub(%d)" % (ids[0], ids[0])
            expr = inside if flags & 1 else "not (%s)" % inside
            lines.append("|only if " + rxp_cond_wrap(rxp_gate(el, expr, stats)))
            rxp_cov(cmd, "condition: skipped %s the area" % ("outside" if flags & 1 else "inside"))
        elif low in ("achievementcomplete", "achievementincomplete", "achievement"):
            ids = _rxp_ids(args)
            criterion = ids[1] if len(ids) > 1 else 0
            if not ids:
                rxp_cov(cmd, "dropped: no achievement id")
                continue
            if criterion > 0:
                rxp_cov(cmd, "dropped: a criterion of the achievement (the runtime reads whole achievements only)")
                continue
            if low == "achievement":
                rxp_cov(cmd, "dropped: the runtime has no verb that earns an achievement, so a goal row would wait "
                             "at its point until the step timeout")
            else:
                # skipStep with reverse for `Complete`: the step is skipped unless the achievement is earned
                have = "achieved(%d)" % ids[0]
                lines.append("|only if " + rxp_gate(el, have if low == "achievementcomplete" else "not " + have, stats))
                rxp_cov(cmd, "condition: step shown only when the achievement is %s"
                        % ("earned" if low == "achievementcomplete" else "not earned"))
        elif low == "train":
            ids = _rxp_ids(args[:1])
            flags = int(args[1]) if len(args) > 1 and args[1].strip().isdigit() else 0
            if not ids:
                rxp_cov(cmd, "dropped: no spell id")
                continue
            known = "isspellknown(%d)" % ids[0]
            if flags & 1:
                # text only: the step is skipped once the spell is known (reversed: while it is not)
                lines.append("|only if " + rxp_gate(el, known if flags & 2 else "not " + known, stats))
                rxp_cov(cmd, "condition: step skipped %s" % ("while the spell is unknown" if flags & 2 else "once the spell is known"))
            else:
                rxp_cov(cmd, "dropped: bots learn class spells at level-up (Player::GiveLevel) and the runtime has no "
                             "trainer verb, so a goal row is done at once or waits until the step timeout")
        elif low == "convertquest":
            rxp_cov(cmd, "step: applied to the quest ids of the guide's rows (%s)" % (
                "conditional" if el["cond"] else "unconditional"))
        elif low in RXP_DISPLAY_ONLY:
            rxp_cov(cmd, "ignored: " + RXP_DISPLAY_ONLY[low])
        elif low in RXP_UNMAPPED:
            rxp_cov(cmd, "dropped: " + RXP_UNMAPPED[low])
        else:
            rxp_cov(cmd, "dropped: no row for this command")
    if completes and not complete_lines_done:
        emit_completes(first_goto)
    if variant_rows:
        # the action rows carry each variant's first objective; its others keep a row of their own
        for q, n, k, cel in completes:
            if (cel["cond"], q, n) not in variant_named:
                variant_named.add((cel["cond"], q, n))
                RXP_EMITTED["complete"] += 1
                lines.append("Complete |q %d/%d" % (q, n) + (" |count %d" % k if k else "") + rxp_goto_text(first_goto) + line_cond(cel))
    if not action_lines and not completes and gotos:
        # a travel step: every goto is a walk row, as a Zygor block of verb-less `|goto` lines is
        for g in gotos:
            RXP_EMITTED["walk"] += 1
            lines.append("Go there" + rxp_goto_text(g))
            rxp_cov("goto", "row walk (a step with no action line)")
    else:
        for g in gotos:
            if id(g) in used_gotos:
                rxp_cov("goto", "row point (the |goto of the step's rows)")
            else:
                meta["hunt_gotos"].append(g)
    if chromie:
        # The timeline choice runs before the step's other action rows: the quest it offers is taken after it. A step
        # with one `.chromietime` is that timeline's step: the gate is the step's, so its intro accept is skipped with
        # the choice when Bot.ChromieTime.Expansion names another timeline.
        step_gate = len(chromie) == 1
        if step_gate:
            lines.append("|only if chromiepolicy(%d)" % chromie[0][0])
        for expansion, el in chromie:
            gate = "" if step_gate else " |only if chromiepolicy(%d)" % expansion
            row = "talk Chromie##%d |gossip %d%s" % (RXP_CHROMIE_NPC, RXP_CHROMIE_GOSSIP, rxp_goto_text(first_goto))
            cond = line_cond(el)
            if gate and cond:
                cond = " and " + cond[len(" |only if "):]
            lines.insert(first_action["at"] if first_action["at"] is not None else len(lines), row + gate + cond)
            RXP_EMITTED["talk"] += 1
            rxp_cov("chromietime", "row talk (the Chromie timeline choice, gated by chromie_policy)")
    return lines, meta


GOTO_OVERRIDES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "goto-overrides.tsv")
_GOTO_OVERRIDES = None
RXP_GOTO_OVERRIDES_USED = Counter()      # index of a goto-overrides.tsv row -> `.goto` lines it rewrote


def load_goto_overrides(path=GOTO_OVERRIDES_FILE):
    """`[(guide_glob, target, (uimap, x, y), [new uimap, new x, new y])]` of the manual file."""
    rows = []
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            if not line.strip() or line.startswith("#"):
                continue
            cols = [c.strip() for c in line.rstrip("\n").split("\t")]
            try:
                if len(cols) != 9:
                    raise ValueError
                old = (int(cols[2]), float(cols[3]), float(cols[4]))
                int(cols[5]), float(cols[6]), float(cols[7])
            except ValueError:
                raise SystemExit(f"{path}:{n}: want guide_glob<TAB>target<TAB>uimap<TAB>x<TAB>y<TAB>new_uimap<TAB>new_x"
                                 "<TAB>new_y<TAB>reason") from None
            rows.append((cols[0], cols[1], old, cols[5:8]))
    return rows


def rxp_correct_gotos(step, guide_key, overrides):
    """The step with every `.goto` a goto-overrides.tsv row names moved to the row's point (a copy: an included
    step is shared between guides), or the step itself."""
    targets = {rxp_clean(a).lstrip("+").strip() for el in step["elements"] if el["cmd"] == "target" for a in el["args"]}
    out = None
    for i, (glob_, target, old, new) in enumerate(overrides):
        if target not in targets or not fnmatch.fnmatchcase(guide_key, glob_):
            continue
        for at, el in enumerate(step["elements"]):
            g = rxp_parse_goto(el["args"], None) if el["cmd"] == "goto" else None
            if g is None or (g["ui"], float(g["x"]), float(g["y"])) != old:
                continue
            out = out or dict(step, elements=list(step["elements"]))
            out["elements"][at] = dict(el, args=new + el["args"][3:])
            RXP_GOTO_OVERRIDES_USED[i] += 1
    return out or step


def report_goto_overrides():
    print(f"RestedXP points corrected by goto-overrides.tsv: {sum(RXP_GOTO_OVERRIDES_USED.values())}")
    for i, (glob_, target, old, _new) in enumerate(_GOTO_OVERRIDES or ()):
        if not RXP_GOTO_OVERRIDES_USED[i]:
            print(f"STALE goto override (matched no step): {glob_}\t{target}\t{old}")


def rxp_compile_guide(guide, index):
    """`(guide record dict, zygor text, origins, metas)` of one parsed RXP guide."""
    stats = RXP_GUIDE_STATS
    global _GOTO_OVERRIDES
    if _GOTO_OVERRIDES is None:
        _GOTO_OVERRIDES = load_goto_overrides()
    expanded = [(rxp_correct_gotos(step, guide["key"], _GOTO_OVERRIDES), extra, origin)
                for step, extra, origin in rxp_expand(guide, index, stats)]
    # the items a `#completewith` step shows only to a player who carries them (`.itemcount N,1`): travel toys
    ctx = {"stats": stats, "optional_items": {
               ids[0] for step, _e, _o in expanded if "completewith" in step["tags"] for el in step["elements"]
               if (el["cmd"] or "").lower() == "itemcount" for ids in [_rxp_ids(el["args"])] if ids[1:] == [1]},
           "labels": {}, "scenario_gates": {}, "sticky_orders": set(), "conv": {},
           "faction": guide["faction"]}
    for at, (step, extra, _o) in enumerate(expanded):
        if "label" in step["tags"]:
            ctx["labels"][step["tags"]["label"][0].strip()] = at          # the viewer keeps the last step of a label
        if "completewith" in step["tags"] or "sticky" in step["tags"]:
            ctx["sticky_orders"].add(at)
        gates = {n for el in step["elements"] if (el["cmd"] or "").lower() == "isinscenario" for n in _rxp_ids(el["args"][:1])}
        if gates:
            ctx["scenario_gates"][at] = gates
        # `.convertquest src,dst`: the guide's quest id table (functions.lua convertquest), read as the viewer
        # does at the end of the load, so it holds for every row of the guide
        for el in step["elements"]:
            if (el["cmd"] or "").lower() == "convertquest":
                ids = _rxp_ids(el["args"])
                if len(ids) >= 2:
                    cond = None
                    for c in list(extra) + [step["cond"], el["cond"]]:
                        cond = rxp_and_cond(cond, c)
                    entry = (ids[1], cond)
                    if entry not in ctx["conv"].setdefault(ids[0], []):
                        ctx["conv"][ids[0]].append(entry)
    body, origins, metas = [], [], []
    own = [rxp_step_first_goto(step, guide["faction"]) for step, _e, _o in expanded]
    for order, (step, extra, origin) in enumerate(expanded):
        ctx["order"] = order
        fallback = None
        if own[order] is None and "completewith" in step["tags"]:
            # a `#completewith` step with no point is done wherever the steps it runs beside are: the next point
            for later in range(order + 1, min(order + RXP_FALLBACK_STEPS, len(expanded)) + 1):
                if later < len(expanded) and own[later] is not None:
                    fallback = own[later]
                    break
                if later < len(expanded) and "completewith" not in expanded[later][0]["tags"]:
                    break
        lines, meta = rxp_lower_step(step, extra, ctx, fallback)
        note_step_text("rxp", guide["key"], order, [rxp_clean(el["text"]) for el in step["elements"]])
        body.append("step")
        origins.append(origin)
        for ln in lines:
            body.append(ln)
            origins.append(origin)
        meta["order"] = order
        meta["own_point"] = own[order] is not None
        metas.append(meta)
    subgroup = guide["subgroup"]
    lo, hi = parse_level_band(subgroup)
    if lo is None:
        lo, hi = parse_level_band(guide["name"])
    nxt = rxp_pick(guide["fields"].get("next", []), guide["faction"])
    if nxt:
        nxt = rxp_resolve_next(nxt, guide["group"], RXP_NEXT_KEYS)
        RXP_NEXT_LOG.append((guide["key"], nxt, nxt in RXP_NEXT_KEYS))
    rec = {
        "source": "rxp",
        "guide": guide["key"],
        "guide_group": guide["group"],
        "guide_subgroup": subgroup,
        "display_name": guide["displayname"],
        "next": nxt,
        "ui_map": None,
        "lfg_id": None,
        "level_min": lo,
        "level_max": hi,
        "faction": guide["faction"],
        "file": guide["file"],
        "file_faction": None,
        "hideif": None,
    }
    return rec, "\n".join(body), origins, metas


def rxp_drop_reminder_talks(records, metas):
    """Remove the talk rows of a `#completewith` step that has no `.goto` when a later step holds the objective.

    The addon shows such a step beside the steps after it and never waits on it: its `.complete` + `.target` names
    the npc the bot is on its way to. As a row it would hold the bot at a borrowed point away from that npc. The later
    row has to be a step's own (no `#completewith`) and shown whenever the reminder is: its `only` conditions are
    among the reminder's. The reminder's accept and turn-in rows go the same way when a later step's own row takes or
    turns in the same quest; a step that keeps one keeps its other rows too, which act in its order. A reminder's
    quest-less talk is marked: without a creature of that name (`drop_unplaced_reminder_talks`) it has no place."""
    borrowed = {m["order"] for m in metas if m["completewith"] and not m["own_point"]}
    talk_only = {r["order"] for r in records if r["action"] == "talk"} - {
        r["order"] for r in records if r["action"] in ("kill", "use", "cast")}
    beside = {m["order"] for m in metas if m["completewith"]}

    def shown_when(r):
        return {tuple(sorted((k, str(v)) for k, v in c.items())) for c in r.get("conditions") or () if c.get("role") == "only"}

    later = defaultdict(list)
    later_quest = defaultdict(list)
    for r in records:
        if r["order"] not in beside and r["action"] in ("accept", "turnin") and r.get("quest_id"):
            later_quest[(r["action"], r["quest_id"])].append((r["order"], shown_when(r)))
    held = {id(r) for r in records
            if r["order"] in borrowed and r["action"] in ("accept", "turnin")
            and any(order > r["order"] and cond <= shown_when(r) for order, cond in later_quest[(r["action"], r.get("quest_id"))])}
    if held:
        RXP_GUIDE_STATS["reminder_quest_rows_dropped"] += len(held)
        records[:] = [r for r in records if id(r) not in held]
    reminder = borrowed - {r["order"] for r in records if r["action"] in ("accept", "turnin")}
    for r in records:
        if r["order"] in borrowed and r["action"] == "talk" and not r.get("quest_id"):
            r["borrowed_point"] = True
    for r in records:
        if r["order"] not in beside and r.get("quest_id") and r.get("objective_index"):
            later[(r["quest_id"], r["objective_index"])].append((r["order"], shown_when(r)))
    drop = {id(r) for r in records
            if r["order"] in reminder and r.get("quest_id") and r.get("objective_index")
            and (r["action"] == "talk" or (r["order"] in talk_only and rxp_is_complete_row(r)))
            and any(order > r["order"] and cond <= shown_when(r) for order, cond in later[(r["quest_id"], r["objective_index"])])}
    if drop:
        RXP_GUIDE_STATS["reminder_talks_dropped"] += sum(1 for r in records if id(r) in drop and r["action"] == "talk")
        records[:] = [r for r in records if id(r) not in drop]


def rxp_is_complete_row(r):
    """Whether the record is a lowered `Complete |q Q/N` line that no pass has given a target yet."""
    return r["action"] == "objective" and r["raw"].startswith("Complete |q")


def rxp_finish_guide(records, metas):
    """What the records of one lowered guide need after `parse_zygor_steps`: its sticky windows, and the mark on
    a `.complete` that nothing bound (the world pass types it from the quest's objective)."""
    rxp_drop_reminder_talks(records, metas)
    rxp_apply_sticky(records, metas)
    groups = {m["order"]: m["pair_groups"] for m in metas}
    for r in records:
        if rxp_is_complete_row(r):
            r["rxp_complete"] = True
        if r["action"] in RXP_OBJECTIVE_ACTIONS and r.get("quest_id") and r.get("objective_index"):
            pair = (r["quest_id"], r["objective_index"])
            group = next((g for g in groups[r["order"]] if pair in g), groups[r["order"]][0] if r.get("bound") else ())
            if len(group) > 1:
                r["rxp_pairs"] = group      # `rxp_assign_objectives` gives the row the ones its creature credits
        if r["action"] == "talk" and r["raw"].startswith("talk Chromie##%d |gossip %d" % (RXP_CHROMIE_NPC, RXP_CHROMIE_GOSSIP)):
            r["gossip_option_text"] = RXP_CHROMIE_GOSSIP_TEXT
            # the timeline choice is not the step's `.complete` objective: the runtime picks the timeline only on an
            # unbound Chromie row with no quest (Zygor's Chromie Time dispatch row), so a binding to it is undone
            if r.get("bound") or r.get("quest_id"):
                r["bound"] = None
                r["quest_id"] = None
                r["objective_index"] = None
                r["conditions"] = [c for c in r.get("conditions") or () if c.get("role") != "complete"]
                RXP_GUIDE_STATS["chromie_rows_unbound"] += 1
    rxp_attach_hunt_points(records, metas)


def rxp_attach_hunt_points(records, metas):
    """A step's `.goto` points no row starts at are the points its kill / collect / objective rows are found around
    (the Zygor "find more around" points): `hunt_raw` on those rows, which `apply_hunt_points` locates. A step with
    no such row (accept / turnin / talk only) keeps no point."""
    rows = defaultdict(list)
    for r in records:
        if r["action"] in RXP_HUNT_ACTIONS or r.get("bound"):
            rows[r["order"]].append(r)
    for m in metas:
        points = m.get("hunt_gotos") or ()
        if not points:
            continue
        targets = rows.get(m["order"])
        if not targets:
            for _ in points:
                rxp_cov("goto", "dropped: a path point of a step with no kill / collect / objective row")
            continue
        raw = [{"zone": "@uimap:%d" % g["ui"], "floor": None, "x": float(g["x"]), "y": float(g["y"])} for g in points]
        for r in targets:
            r["hunt_raw"] = [dict(h) for h in raw]
        for _ in points:
            rxp_cov("goto", "row hunt point (a path point of the step's kill / collect / objective rows)")
        RXP_GUIDE_STATS["hunt_points_steps"] += 1
        RXP_GUIDE_STATS["hunt_points_rows"] += len(targets)


def rxp_apply_sticky(records, metas, kill_orders=None):
    """`#completewith L`: the steps from the sticky step up to label L's step show it beside them (`sticky_orders`).

    The runtime works a sticky step on the way by its kill rows only (`BotQuestMgr::CollectStickyEntries`,
    `StickyKillsGoAlong`), so a step without one opens no window. `kill_orders` None: the steps with a `.mob` row.
    Else the steps whose `.complete` the world data typed as a kill, added to the windows already there."""
    labels = {}
    for m in metas:
        if m["label"]:
            labels[m["label"]] = m["order"]       # the viewer keeps the last step carrying a label
    covered = defaultdict(set)
    for m in metas:
        if not m["completewith"] or (not m["kills"] if kill_orders is None else m["kills"] or m["order"] not in kill_orders):
            continue
        target = m["order"] + 1 if m["completewith"] == "next" else labels.get(m["completewith"])
        if target is None or target <= m["order"]:
            RXP_GUIDE_STATS["completewith_unresolved"] += 1
            continue
        for o in range(m["order"] + 1, target + 1):
            covered[o].add(m["order"])
    for rec in records:
        if rec["order"] in covered:
            have = {int(o) for o in (rec.get("sticky_orders") or "").split(",") if o}
            rec["sticky_orders"] = ",".join(str(o) for o in sorted(have | covered[rec["order"]]))
    RXP_GUIDE_STATS["sticky_window_steps"] += len(covered)


def rxp_extend_sticky(records):
    """The sticky windows of the `#completewith` steps that name no `.mob` and whose `.complete` is a kill objective
    (known once `resolve_rxp_rows` has typed the rows). Returns the number of windows opened."""
    by_guide = defaultdict(list)
    for r in records:
        if r.get("source") == "rxp":
            by_guide[r["guide"]].append(r)
    opened = 0
    for guide, metas in RXP_STICKY_METAS.items():
        kills = {r["order"] for r in by_guide[guide] if r["action"] == "kill" and r.get("quest_id") and r.get("objective_index")}
        kills &= {m["order"] for m in metas if m["completewith"] and not m["kills"]}
        if kills:
            rxp_apply_sticky(by_guide[guide], metas, kills)
            opened += len(kills)
    return opened


def rxp_source_dir(client_root):
    """The `Retail` guide folder of the RXPReloaded addon, or None when the client has no such addon folder."""
    root = os.path.join(client_root, *RXP_ADDONS_DIR)
    for name in sorted(os.listdir(root)) if os.path.isdir(root) else ():
        if " ".join(name.split()) == RXP_ADDON_NAME:
            return os.path.join(root, name, "Retail")
    return None


def rxp_all_guides(client_root):
    """`(guides in file order, include index)`: the Reloaded file's guides; the index also holds the base addon's
    `Snippits.lua` guides, read only to resolve `#include` targets the Reloaded file does not define."""
    main_dir = rxp_source_dir(client_root)
    guides = []
    for path in sorted(glob.glob(os.path.join(glob.escape(main_dir), "*.lua"))) if main_dir else ():
        guides.extend(rxp_read_guides(path))
    index = {}
    for g in guides:
        index.setdefault(g["key"], g)
    snippets = os.path.join(client_root, *RXP_SNIPPETS)
    for g in rxp_read_guides(snippets):
        index.setdefault(g["key"], g)
    return guides, index


# ---------------------------------------------------------------------------
# Zygor parser
# ---------------------------------------------------------------------------

ZYP_GUIDE_RE = re.compile(
    r'RegisterGuide\(\s*"((?:[^"\\]|\\.)*)"\s*,\s*\{(.*?)\}\s*,\s*\[\[(.*?)\]\]\s*\)',
    re.S,
)


# Item 777: Zygor's `#include "<name>", param="value", ...`. The viewer (`Parser.lua`, `do_include`)
# replaces the directive with the text `ZygorGuidesViewer:RegisterInclude("<name>",[[...]])` registered,
# `%param%` substituted (an absent param is ""), and repeats for nested includes. An include file opening
# with `if UnitFactionGroup("player")~="Horde" then return end` registers only for that faction.
ZYP_INCLUDE_DEF_RE = re.compile(r'RegisterInclude\(\s*"((?:[^"\\]|\\.)*)"\s*,\s*\[\[(.*?)\]\]\s*\)', re.S)
ZYP_INCLUDE_USE_RE = re.compile(r'#include\s*(.*?)\s*(?:\||$)')
ZYP_FACTION_GUARD_RE = re.compile(r'UnitFactionGroup\("player"\)\s*~=\s*"(\w+)"')
ZYP_INCLUDE_DEPTH = 20  # the viewer's own safety depth
INCLUDE_MISSING = Counter()  # include name -> uses with no definition (the compile report lists them)


def zygor_file_faction(txt):
    """The faction a Zygor file's `UnitFactionGroup` guard restricts it to, or None (every faction)."""
    m = ZYP_FACTION_GUARD_RE.search(txt[:400])
    return m.group(1) if m else None


def load_zygor_includes(root):
    """{faction or None: {name: text}} over every `RegisterInclude` under `root` (a later file wins, as in the viewer)."""
    includes = {}
    for path in sorted(glob.glob(os.path.join(root, "**", "*.lua"), recursive=True)):
        try:
            txt = open(path, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        if "RegisterInclude" not in txt:
            continue
        table = includes.setdefault(zygor_file_faction(txt), {})
        for m in ZYP_INCLUDE_DEF_RE.finditer(txt):
            table[m.group(1)] = m.group(2)
    return includes


def zygor_include_call(arg):
    """`"Name", action="talk X##1", building="Inn"` -> ("Name", {"action": ..., "building": ...}) (viewer rules)."""
    arg = arg.replace("\\,", "##COMMA##").replace('\\"', "##QUOTE##")
    arg = re.sub(r"\s*//.*$", "", arg)
    arg = re.sub(r"\s*--.*$", "", arg)
    words = arg.split(",")
    title = re.sub(r'^"(.*?)"', r"\1", words[0].strip())
    params = {}
    for w in words[1:]:
        m = re.search(r'\s*(.*?)\s*=\s*"(.*?)"', w)
        if m:
            params[m.group(1)] = m.group(2).replace("##COMMA##", ",").replace("##QUOTE##", '"')
    return title, params


def expand_zygor_includes(body, includes, faction, stats=None, _depth=0, _origin=None):
    """Item 777: `body` with every defined `#include` expanded in place, as (lines, origins).

    `origins[i]` is the include name line `i` came from (the outermost one), None for the guide's own
    lines. An include is looked up in the guide file's faction table, then the faction-free one; an
    undefined name leaves its line as it was (the parser drops it, as before) and is counted in
    INCLUDE_MISSING.
    """
    lines, origins = [], []
    for raw in body.splitlines():
        m = ZYP_INCLUDE_USE_RE.search(raw) if "#include" in raw else None
        if m is None or _depth >= ZYP_INCLUDE_DEPTH:
            lines.append(raw)
            origins.append(_origin)
            continue
        name, params = zygor_include_call(m.group(1))
        text = includes.get(faction, {}).get(name)
        if text is None:
            text = includes.get(None, {}).get(name)
        if text is None:
            INCLUDE_MISSING[name] += 1
            lines.append(raw)
            origins.append(_origin)
            continue
        if stats is not None and _depth == 0:
            stats["include_lines_expanded"] += 1
        text = re.sub(r"%(\w+)%", lambda p: params.get(p.group(1), ""), text)
        # The viewer keeps what precedes the directive and what follows its `|` terminator.
        text = raw[:m.start()] + text + raw[m.end():]
        sub_lines, sub_origins = expand_zygor_includes(text, includes, faction, stats, _depth + 1,
                                                       _origin or name)
        lines += sub_lines
        origins += sub_origins
    return lines, origins


# A guide header's `hideif=function() return <expr> end`: the viewer hides the guide from a player the
# expression holds for. Same-titled copies in one faction are told apart by it (race or class variants).
ZYP_META_HIDEIF_RE = re.compile(r"\bhideif\s*=\s*function\s*\(\s*\)\s*return\s+(.*?)\s*\bend\b", re.S)
ZYP_VARIANT_LABEL_SUFFIX = "~variant%d"
ZYP_VARIANT_START = "~variant%d"
FACTIONS = ("Alliance", "Horde")
GUIDE_COPIES_DROPPED = []   # (guide, faction kept, file, why) of every registered copy no route compiles


def zygor_variant_body(body, index, skip_if, skip_to):
    """One variant copy's body for a merged route. Its first step gets the entry jump
    `|complete <skip_if> |or |next "<skip_to>"`, so a bot the variant's `hideif` hides it from jumps past
    it on entry (the runtime checks a step's entry jumps before playing it, and chains them); every later
    variant's first step carries the `~variant<i>` start label the previous one jumps to. After the first
    variant every label the copy defines is renamed, so its `|next`, `label` and
    `stickystart`/`stickystop` lines stay inside the variant instead of reaching another one's label."""
    labels = set()
    for raw in body.splitlines():
        m = ZYP_LABEL_LINE_RE.match(raw.strip())
        if m:
            labels.add(m.group(1).strip().strip('"').strip())

    def rename(label):
        sign = label[:1] if label[:1] in ("+", "-") and label[1:] in labels else ""
        bare = label[1:] if sign else label
        return sign + bare + ZYP_VARIANT_LABEL_SUFFIX % index if bare in labels else label

    def next_sub(m):
        target = m.group(1) if m.group(1) is not None else m.group(2)
        renamed = rename(target.strip())
        return m.group(0) if renamed == target.strip() else '|next "%s"' % renamed

    out = []
    first = True
    for raw in body.splitlines():
        s = raw.strip()
        if index and labels:
            lm = ZYP_LABEL_LINE_RE.match(s)
            sm = ZYP_STICKY_SPAN_RE.match(s)
            if lm:
                raw = 'label "%s"' % rename(lm.group(1).strip().strip('"').strip())
            elif sm and sm.group(2).strip():
                raw = 'sticky%s "%s"' % (sm.group(1), rename(sm.group(2).strip().strip('"').strip()))
            raw = ZYP_NEXT_RE.sub(next_sub, raw)
        out.append(raw)
        if s == "step" and first:
            first = False
            if index:
                out.append('label "%s"' % (ZYP_VARIANT_START % index))
            out.append('|complete %s |or |next "%s"' % (skip_if, skip_to))
    return "\n".join(out)


def zygor_load_order(root):
    """{guide file basename: its position in the viewer's `Autoload.xml`}: the order the client registers
    the guide files in, so the first copy of a title here is the one the viewer's GetGuideByTitle finds."""
    try:
        txt = open(os.path.join(root, "Autoload.xml"), encoding="utf-8", errors="ignore").read()
    except OSError:
        return {}
    rank = {}
    for m in re.finditer(r'<Script\s+file="([^"]+\.lua)"', txt):
        rank.setdefault(m.group(1).replace("\\", "/").rsplit("/", 1)[-1], len(rank))
    return rank


def resolve_zygor_copies(copies, stats=None):
    """The routes one guide title compiles to, as [(guide, body)]: one per faction, each holding every
    Zygor step once (the runtime merges a guide's `Both` rows with the bot's own faction's).

    `copies` are the title's (guide, body) registrations in file order. A faction-guarded file's copy is
    that faction's; an unguarded (`Both`) copy serves the factions with no copy of their own - under that
    faction's name when the other faction has one, else as `Both`. Two or more copies for one faction are
    the viewer's race/class variants: when each carries a `hideif`, they compile to one route of the
    variants in file order, each skipped on entry by a bot its `hideif` hides it from (the tests are
    disjoint, so a bot plays at most one); otherwise the first registered copy is kept, as the viewer's
    GetGuideByTitle does."""
    stats = stats if stats is not None else Counter()
    by_faction = {}
    for guide, body in copies:
        by_faction.setdefault(guide["faction"], []).append((guide, body))
    if "Both" in by_faction and any(f in by_faction for f in FACTIONS):
        shared = by_faction.pop("Both")
        missing = [f for f in FACTIONS if f not in by_faction]
        for f in missing:
            by_faction[f] = [(dict(g, faction=f), b) for g, b in shared]
            stats["guide_copy_both_as_faction"] += 1
        if not missing:
            for g, _b in shared:
                GUIDE_COPIES_DROPPED.append((g["guide"], "Both", g.get("file"), "a copy for each faction"))
                stats["guide_copy_dropped"] += 1
    out = []
    for faction in [f for f in ("Both",) + FACTIONS if f in by_faction]:
        group = by_faction[faction]
        if len(group) == 1:
            out.append(group[0])
            continue
        if all(g.get("hideif") for g, _b in group):
            guide = dict(group[0][0], hideif=None)
            body = "\n".join(zygor_variant_body(
                b, i, g["hideif"], ZYP_VARIANT_START % (i + 1) if i + 1 < len(group) else JUMP_END)
                for i, (g, b) in enumerate(group))
            stats["guide_variants_merged"] += len(group)
            out.append((guide, body))
            continue
        out.append(group[0])
        for g, _b in group[1:]:
            GUIDE_COPIES_DROPPED.append((g["guide"], faction, g.get("file"), "a second copy with no hideif"))
            stats["guide_copy_dropped"] += 1
    return out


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
        # A *dungeon* guide names its instance as a client UiMap id (`mapid=226`
        # is Gnomeregan's first floor) and, for a finder dungeon, its LFG entry
        # (`lfgid=1945`); the level the guide is meant for is a
        # `condition_suggested=function() return level>=10 and level<=30 end`.
        # Item 250's `meta` marker: the class this guide's own condition_valid names, positive form only.
        for _cls in ZYP_RACECLASS_POS_RE.findall(meta):
            if _cls in CLASS_IDS:
                GUIDE_META_CLASS[name] = _cls
                break
        # Item 743: the guide's own `condition_valid` (the Zygor viewer hides a guide whose test fails).
        # A title registered by more than one faction-guarded file carries one test per faction;
        # `meta_valid_text` combines them.
        valid_m = ZYP_META_VALID_RE.search(meta)
        GUIDE_META_VALID_BY_FILE.setdefault(name, {}).setdefault(
            zygor_file_faction(txt), valid_m.group(1).strip() if valid_m else None)
        GUIDE_META_VALID[name] = meta_valid_text(GUIDE_META_VALID_BY_FILE[name])
        mapid_m = re.search(r"\bmapid\s*=\s*(\d+)", meta)
        lfgid_m = re.search(r"\blfgid\s*=\s*(\d+)", meta)
        cond_m = re.search(r"level\s*>=\s*(\d+)\s+and\s+level\s*<=\s*(\d+)", meta)

        # A *dungeon* guide is registered once per faction file - the MOP
        # Alliance and Horde files both carry `Dungeon Guides\Classic
        # Dungeons\Gnomeregan`, with identical bodies - so its faction comes from
        # its own name (the Classic dungeon set is faction-neutral) rather than
        # from the file it happened to be read from; and only a dungeon guide's
        # `condition_suggested` band is used (a leveling guide's own band is its
        # name's, and reading the condition there would change route selection).
        is_dungeon = name.startswith(DUNGEON_PREFIX)
        # A leveling guide's faction is its file's `UnitFactionGroup` guard when the file has one (the viewer
        # registers the file for that faction only); the guessed one only for an unguarded file.
        file_faction = zygor_file_faction(txt)
        faction = guess_faction(name, "") if is_dungeon else (file_faction or guess_faction(name, txt[:2000]))
        hideif_m = ZYP_META_HIDEIF_RE.search(meta)
        if not (is_dungeon and cond_m):
            cond_m = None

        guide = {
            "source": "zygor",
            "guide": name,
            "guide_group": name.split("\\")[0] if "\\" in name else "",
            "guide_subgroup": "\\".join(name.split("\\")[1:-1]),
            "display_name": name.split("\\")[-1],
            "next": next_guide,
            "ui_map": int(mapid_m.group(1)) if mapid_m else None,
            "lfg_id": int(lfgid_m.group(1)) if lfgid_m else None,
            "level_min": int(cond_m.group(1)) if cond_m else level_min,
            "level_max": int(cond_m.group(2)) if cond_m else level_max,
            "faction": faction,
            "file": os.path.basename(path),
            "file_faction": file_faction,
            "hideif": hideif_m.group(1).strip() if hideif_m else None,
        }
        yield guide, body


RXP_UIMAP_ZONE_RE = re.compile(r"@uimap:(\d+)")


def parse_zygor_goto(s):
    """The `|goto <zone>/<mapid> x,y` coordinate of a Zygor line, or None."""
    gm = ZYP_GOTO_RE.search(s)
    if not gm:
        return None
    zone = gm.group(1).strip()
    um = RXP_UIMAP_ZONE_RE.fullmatch(zone)
    if um:
        # A RestedXP `.goto <UiMapID>,x,y` (the front end writes the id as `@uimap:<id>`): no zone name to look up.
        return {"frame": "uimap", "map": int(um.group(1)), "zone": zone, "map_hint": None,
                "x": float(gm.group(2)), "y": float(gm.group(3))}
    hint = re.search(r"/(\d+)", gm.group(1))
    return {
        "frame": "zone",
        "zone": zone.split("/")[0].strip(),
        "map_hint": int(hint.group(1)) if hint else None,
        "x": float(gm.group(2)),
        "y": float(gm.group(3)),
    }


# Item 1069: a goto that names a map and no coordinate (`|goto The Deadmines`, `|goto Westfall/17`) on a
# transition line (`|noway` or `|c`: the guide expects a portal / teleport to carry the bot).
ZYP_GOTO_MAP_ONLY_RE = re.compile(r"\|goto\s+([^|<]+?)\s*(?:<\s*\d+(?:\.\d+)?\s*)?(?=\||$)")
ZYP_TRANSITION_TAG_RE = re.compile(r"\|(?:noway|c)(?=\s|\||$)")
# normalised instance name (`_norm_lfg_name`) -> instance map id; `set_map_goto_instances` fills it from the
# client's finder table, so a parse with no index (the tests) keeps every map-only goto dropped.
MAP_GOTO_INSTANCES = {}


def set_map_goto_instances(uimap_index):
    MAP_GOTO_INSTANCES.clear()
    MAP_GOTO_INSTANCES.update((uimap_index or {}).get("lfg_by_name") or {})


def parse_zygor_goto_map_only(s):
    """`{zone, map_hint}` of a transition line's `|goto <map>[/<floor>]` that carries no x,y, or None."""
    if ZYP_GOTO_RE.search(s) or not ZYP_TRANSITION_TAG_RE.search(s):
        return None
    gm = ZYP_GOTO_MAP_ONLY_RE.search(s)
    if not gm:
        return None
    name = gm.group(1).strip()
    hint = re.search(r"/(\d+)\s*$", name)
    return {"zone": name.split("/")[0].strip(), "map_hint": int(hint.group(1)) if hint else None}


def parse_zygor_block(lines):
    """`(pairs, first_goto, q_goto)`: what the lines of one `step` block share.

    A Zygor block is one objective: `use the Milly's Fire Extinguisher##58362` / `|tip Use it
    on Fires around the area.` / `Extinguish #8# Vineyard Fires |q 26391/1 |goto Northshire/0
    54.4,78.6`. The interaction lines name *what* to do and the objective line carries the
    quest, the objective index and the point - so an interaction line without a `|q` of its own
    takes them from the block.

    `pairs` is every `|q <quest>/<objective>` of the block in line order (duplicates kept once),
    `first_goto` the first `|goto` of any line, `q_goto` the `|goto` of the first `|q` line that
    has one (the point the objective is at), or None.
    """
    pairs = []
    first_goto = None
    q_goto = None
    for s in lines:
        goto = parse_zygor_goto(s)
        if first_goto is None:
            first_goto = goto
        om = ZYP_QOBJ_RE.search(s)
        if om:
            pair = (int(om.group(1)), int(om.group(2)))
            if pair not in pairs:
                pairs.append(pair)
            if q_goto is None:
                q_goto = goto
    return pairs, first_goto, q_goto


# --- Roadmap item 796: hunt points ("find more around ...") -----------------------------------------

_HP_NUM = r"(-?\d+(?:\.\d+)?)"
# `find more around [x,y]` / `[Zone/0 x,y]` / `[Zone x,y]` / bare `x,y`, an optional trailing `.` or `|notinsticky`.
HUNT_POINT_RE = re.compile(
    r"find more around\s*(\[)?\s*(?:([^\[\]|:\d][^\[\]|]*?)(?:/(\d+))?\s+(?=-?\d))?" + _HP_NUM + r"\s*,\s*" + _HP_NUM
    + r"\s*\]?", re.I)
# The multi-line header: `You can find more around:` / `... around |notinsticky` / bare `... around`.
HUNT_HEADER_RE = re.compile(r"find more around\s*:?\s*(?:\|notinsticky)?\s*$", re.I)
HUNT_LINE_RE = re.compile(r"^\[\s*(?:([^\[\]|\d][^\[\]|]*?)(?:/(\d+))?\s+(?=-?\d))?" + _HP_NUM + r"\s*,\s*" + _HP_NUM + r"\s*\]$")


def parse_hunt_points(lines):
    """Every "find more around" point of one step block: `[{zone, floor, x, y}, ...]` in line order.

    `zone`/`floor` are None when the bracket names none (the caller takes the block's `|goto` zone). The
    multi-line form takes one `[x,y]` per following line until the first line that is not a coordinate.
    """
    out = []
    i = 0
    while i < len(lines):
        s = lines[i]
        i += 1
        if HUNT_HEADER_RE.search(s):
            while i < len(lines):
                m = HUNT_LINE_RE.match(lines[i])
                if not m:
                    break
                out.append({"zone": m.group(1).strip() if m.group(1) else None,
                            "floor": int(m.group(2)) if m.group(2) else None,
                            "x": float(m.group(3)), "y": float(m.group(4))})
                i += 1
            continue
        m = HUNT_POINT_RE.search(s)
        if m:
            out.append({"zone": m.group(2).strip() if m.group(2) else None,
                        "floor": int(m.group(3)) if m.group(3) else None,
                        "x": float(m.group(4)), "y": float(m.group(5))})
    return out


# The Zygor verbs whose line is bound to the block's `|q` objective when it has none of its own.
ZYP_BIND_VERBS = ("use", "cast", "kill", "defeat", "slay", "talk", "speak", "clicknpc", "target", "click")
# The verbs whose `##<id>` names the creature / object a bound row's respawn is read from.
ZYP_TARGET_VERBS = ("kill", "defeat", "slay", "clicknpc", "click")


ZYP_TALK_VERBS = ("talk", "speak", "clicknpc")
# The words a talk line's prose and an NPC name are compared on: `Speak with Elder Shiao`
# against `Elder Tsulan` / `Elder Shiao` shares one word with the first and two with the second.
TALK_NAME_STOPWORDS = {"the", "and", "with", "for", "your", "you", "from", "into", "at", "to", "of", "in", "on"}


def _name_words(text):
    return {w for w in re.findall(r"[a-z0-9'\-]+", (text or "").lower())
            if len(w) > 1 and w not in TALK_NAME_STOPWORDS}


def block_talk_npcs(lines):
    """`npc_id -> name` of the block's `talk <name>##<id>` lines, in block order."""
    found = {}
    for s in lines:
        m = re.match(r"(\w+)\s+(.*)", s)
        if not m or m.group(1).lower() not in ZYP_TALK_VERBS:
            continue
        qm = ZYP_QID_RE.search(s)
        if qm:
            found.setdefault(int(qm.group(1)), split_zygor_name(m.group(2).split("##")[0].strip())[0] or "")
    return found


def pick_block_talk_npc(text, talk_npcs):
    """`(npc_id, how)` an id-less talk line binds to among its block's `talk ...##<id>` lines.

    Zygor writes the interaction twice: `talk Baros Alexston##79243` names the NPC and
    `Speak with Baros to Build your Garrison |q 34586/1 |goto ...` carries the objective and
    the point, with no id. The only id in the block is the one (`block`); among several, the
    one whose whole name the prose contains, else the one sharing the most name words with it
    (`block_name`). A tie or no shared word is (None, `block_ambiguous`): two same-named entries
    (`Archmage Khadgar##78558` / `##78423`) or faction alternatives (`Speak With Your Allies`
    beside `Exarch Yrel` / `Farseer Drek'Thar`) are not guessed at.
    """
    if not talk_npcs:
        return None, None
    if len(talk_npcs) == 1:
        return next(iter(talk_npcs)), "block"
    low = text.lower()
    whole = [i for i, n in talk_npcs.items() if n and n.lower() in low]
    if len(whole) == 1:
        return whole[0], "block_name"
    words = _name_words(text)
    scored = sorted(((len(_name_words(n) & words), i) for i, n in talk_npcs.items()), reverse=True)
    if scored[0][0] > 0 and (len(scored) == 1 or scored[1][0] < scored[0][0]):
        return scored[0][1], "block_name"
    return None, "block_ambiguous"


def load_gameobject_index(db_cmd):
    """(entry ids, name -> entries, entry -> name, displayId -> entries, spawned entries) of
    `world.gameobject_template` / `world.gameobject`, or None.

    The compiler has to know which of the ids Zygor's `click` lines name still exist, and what
    kind of id each is (see resolve_click_object). None when the world DB cannot be queried at
    all - the ids are then carried as Zygor wrote them, and the runtime's own
    `GetGameObjectTemplate` check is the only one (a stale id is skipped there with a reason,
    not stalled on).
    """
    def query(sql):
        try:
            out = subprocess.run(shlex.split(db_cmd) + [sql], capture_output=True, text=True, timeout=300)
        except (OSError, subprocess.SubprocessError):
            return None
        return out.stdout.splitlines() if out.returncode == 0 else None

    templates = query("SELECT entry, displayId, name FROM gameobject_template;")
    spawn_rows = query("SELECT DISTINCT id FROM gameobject;")
    if templates is None or spawn_rows is None:
        return None

    ids = set()
    names = defaultdict(set)
    entry_name = {}
    by_display = defaultdict(set)
    for line in templates:
        parts = line.split("\t", 2)
        if len(parts) != 3 or not parts[0].strip().isdigit():
            continue
        entry = int(parts[0])
        ids.add(entry)
        names[parts[2]].add(entry)
        entry_name[entry] = parts[2]
        if parts[1].strip().isdigit() and int(parts[1]):
            by_display[int(parts[1])].add(entry)
    spawned = {int(row) for row in (r.strip() for r in spawn_rows) if row.isdigit()}
    return ids, names, entry_name, by_display, spawned


def load_chest_loot(db_cmd):
    """{chest entry: item ids its `chestLoot` / `chestPersonalLoot` tables hold}, or None.

    A `click <chest>` line followed in its block by `collect <item> |q Q/O` is the collect's
    source, not an objective of its own: the compiler leaves such a click unbound (see
    parse_zygor_steps) when the chest's loot holds the collected item.
    """
    try:
        out = subprocess.run(shlex.split(db_cmd) + [
            "SELECT DISTINCT g.entry, l.Item FROM gameobject_template g JOIN gameobject_loot_template l"
            " ON l.Entry IN (g.Data1, g.Data30) AND l.Entry > 0 WHERE g.type = 3;"],
            capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    loot = defaultdict(set)
    for line in out.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) == 2 and parts[0].strip().isdigit() and parts[1].strip().isdigit():
            loot[int(parts[0])].add(int(parts[1]))
    return dict(loot)


ZYP_OUTVEHICLE_RE = re.compile(r"\|\s*outvehicle(?=\s|\||$)")


SPELL_AURA_CONTROL_VEHICLE = 236
SPELL_EFFECT_SUMMON = 28


def spell_is_ride(spell, effects, vehicle_entries, depth=0):
    """Why a spellclick `spell` puts the clicker on a vehicle, or None. `effects` is `{spell: [(Effect, EffectAura,
    EffectMiscValue1, EffectTriggerSpell)]}` (SpellEffect); the reasons are `aura_236` (SPELL_AURA_CONTROL_VEHICLE),
    `summons_vehicle` (an effect 28 whose creature has a `VehicleId`) and `via_trigger` (a spell one level down)."""
    for eff, aura, misc, trig in effects.get(spell, ()):
        if aura == SPELL_AURA_CONTROL_VEHICLE:
            return "aura_236"
        if eff == SPELL_EFFECT_SUMMON and misc in vehicle_entries:
            return "summons_vehicle"
    if depth < 1:
        for _eff, _aura, _misc, trig in effects.get(spell, ()):
            if trig and spell_is_ride(trig, effects, vehicle_entries, depth + 1):
                return "via_trigger"
    return None


def load_spell_ride_effects(dbc_dir):
    """`{spell: [(Effect, EffectAura, EffectMiscValue1, EffectTriggerSpell)]}` from SpellEffect, or None."""
    reader = os.path.join(str(repo_root()), "dev-tools", "wowdb2")
    if not os.path.isdir(reader) or not os.path.isdir(dbc_dir or ""):
        return None
    try:
        table = dbc_table("SpellEffect", dbc_dir)
    except (ImportError, OSError, KeyError):
        return None
    out = defaultdict(list)
    for r in table.records:
        if r["EffectAura"] == SPELL_AURA_CONTROL_VEHICLE or r["Effect"] == SPELL_EFFECT_SUMMON or r["EffectTriggerSpell"]:
            out[r["SpellID"]].append((r["Effect"], r["EffectAura"], r["EffectMiscValue1"], r["EffectTriggerSpell"]))
    return dict(out)


def vehicle_npc_reasons(vehicle_entries, clicks, effects):
    """`{creature entry: reason}` of the creatures a click boards: `VehicleId` (creature_template), or the first
    `spellclick:<spell>:<ride reason>` of its `clicks` (`[(npc_entry, spell_id)]`) that is a ride. `effects` None
    (SpellEffect unreadable): every spellclick row counts, as `spellclick_unchecked`."""
    out = {e: "VehicleId" for e in vehicle_entries}
    for npc, spell in sorted(clicks):
        if npc in out:
            continue
        why = "unchecked" if effects is None else spell_is_ride(spell, effects, vehicle_entries)
        if why:
            out[npc] = "spellclick:%d:%s" % (spell, why)
    return out


def load_vehicle_npcs(db_cmd, dbc_dir=None):
    """Creature entries a click boards (`vehicle_npc_reasons`): `creature_template.VehicleId` set, or an
    `npc_spellclick_spells` spell that is a ride. None when the world DB cannot be queried."""
    veh = _db_rows(db_cmd, "SELECT entry FROM creature_template WHERE VehicleId <> 0;", 1)
    clicks = _db_rows(db_cmd, "SELECT npc_entry, spell_id FROM npc_spellclick_spells;", 2)
    if veh is None or clicks is None:
        return None
    effects = load_spell_ride_effects(dbc_dir)
    if effects is None:
        print("vehicle npcs: SpellEffect unreadable; every spellclick creature counts as a vehicle", file=sys.stderr)
    return vehicle_npc_reasons({int(r[0]) for r in veh if r[0].strip().isdigit()},
                               [(int(r[0]), int(r[1])) for r in clicks if r[0].strip().isdigit() and r[1].strip().isdigit()],
                               effects)


def clicknpc_boards_vehicle(npc_id, vehicle_npcs):
    """True when a `clicknpc <name>##<id>` line clicks a vehicle: the creature has a `VehicleId` or a ride
    spell in its `npc_spellclick_spells` rows (`vehicle_npcs`; a heal or buff spellclick is a talk). The step block's own text never decides it: a creature with
    neither is a talk the runtime credits, which a vehicle leg that finds nothing to board would skip."""
    return bool(vehicle_npcs and npc_id in vehicle_npcs)


def block_collect_items(lines):
    """{(quest, objective): item ids} of the block's `collect|loot <item>##<id> |q Q/O` lines."""
    out = defaultdict(set)
    for s in lines:
        m = re.match(r"(\w+)\s", s)
        if not m or m.group(1).lower() not in ("collect", "loot"):
            continue
        qm, om = ZYP_QID_RE.search(s), ZYP_QOBJ_RE.search(s)
        if qm and om:
            out[(int(om.group(1)), int(om.group(2)))].add(int(qm.group(1)))
    return out


QUEST_OBJECTIVE_ITEM = 1     # quest_objectives.Type
COLLECT_ITEM_SWAPS = {}      # (quest, objective, line item) -> (objective item, reason): the distinct swaps
COLLECT_LINE_ORIGINAL = {}   # a rewritten collect line -> Zygor's own line, kept as the row's `raw`


def load_collect_item_fix(db_cmd, dbc_dir):
    """`({quest: [(Type, ObjectID)] in the core's objective order}, {item: ItemSparse name}, {known item ids})`
    for `collect_objective_item`, or None when the world DB or the DB2s cannot be read."""
    rows = _db_rows(db_cmd, "SELECT QuestID, Type, ObjectID FROM quest_objectives "
                            "ORDER BY QuestID, `Order`, StorageIndex;", 3)
    if not rows:
        return None
    objectives = defaultdict(list)
    for a, b, c in rows:
        try:
            objectives[int(a)].append((int(b), int(c)))
        except ValueError:
            continue
    reader = os.path.join(str(repo_root()), "dev-tools", "wowdb2")
    if not os.path.isdir(reader) or not os.path.isdir(dbc_dir or ""):
        return None
    try:
        sparse = dbc_table("ItemSparse", dbc_dir)
        item = dbc_table("Item", dbc_dir)
    except (ImportError, OSError, KeyError):
        return None
    names = {r.id: r["Display"] for r in sparse.records}
    known = set(names) | {r.id for r in item.records}
    return dict(objectives), names, known


def _item_name_key(name):
    """An item name compared across ids: case and punctuation do not count
    (`Ragged Wolf Hide Cloak` names `Ragged Wolf-Hide Cloak`)."""
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def collect_objective_item(item, quest, objective, fix):
    """`(item, reason)`: the item a `collect <name>##<item> |q <quest>/<objective>` line gathers.

    Zygor sometimes names the objective's item under another item's id (`collect Ragged Wolf-Hide
    Cloak##57541 |q 24492/2`: objective 2 is 49755 'Ragged Wolf-Hide Cloak', 57541 'Ragged Wolf Hide Cloak'
    drops nowhere). The objective's item replaces the line's when `objective` (1-based, the core's order)
    is an ITEM objective of another id, the line's item is no ITEM objective of the quest, and either the
    two ItemSparse names match (`same_name`) or the line's id is no item at all (`not_an_item`). A
    differently named item is the objective's source (a raw item a later step turns into it) and stays;
    `reason` is None whenever the line's item stays.
    """
    if not fix or not item or not quest or not objective:
        return item, None
    objectives, names, known = fix
    objs = objectives.get(quest) or []
    if not 1 <= objective <= len(objs):
        return item, None
    kind, target = objs[objective - 1]
    if kind != QUEST_OBJECTIVE_ITEM or target <= 0 or target == item:
        return item, None
    if any(k == QUEST_OBJECTIVE_ITEM and t == item for k, t in objs):
        return item, None
    if item not in known:
        return target, "not_an_item"
    a, b = names.get(item), names.get(target)
    if a and b and _item_name_key(a) == _item_name_key(b):
        return target, "same_name"
    return item, None


def fix_collect_line(s, fix, stats):
    """A `collect|loot <name>##<id> |q Q/O` line with its id replaced by `collect_objective_item`'s answer."""
    m = re.match(r"(\w+)\s", s)
    if not fix or not m or m.group(1).lower() not in ("collect", "loot"):
        return s
    im, om = ZYP_QID_RE.search(s), ZYP_QOBJ_RE.search(s)
    if not im or not om or im.start() > om.start():
        return s
    item, quest, objective = int(im.group(1)), int(om.group(1)), int(om.group(2))
    new, reason = collect_objective_item(item, quest, objective, fix)
    if reason is None:
        return s
    stats["collect_item_swapped"] += 1
    COLLECT_ITEM_SWAPS[(quest, objective, item)] = (new, reason)
    fixed = s[:im.start(1)] + str(new) + s[im.end(1):]
    COLLECT_LINE_ORIGINAL[fixed] = s
    return fixed


def _object_name_key(name):
    """A gameobject name compared the way a guide line names it: case, punctuation, a leading
    `the` and a plural `s` do not count (`Melithar's Stolen Bag` names `Melithar's Stolen Bags`)."""
    key = re.sub(r"[^a-z0-9 ]", "", (name or "").lower()).strip()
    key = re.sub(r"^the ", "", key)
    return " ".join(w[:-1] if len(w) > 3 and w.endswith("s") else w for w in key.split())


ZYP_KILL_CONTINUATION_RE = re.compile(r"^'\|(?:kill|defeat|slay)\b\s*", re.IGNORECASE)


def bind_kill_continuation_ids(lines, kill_rows, block_rows, stats):
    """The ids of a step's `'|kill A##id, B##id` continuation lines go to its kill rows.

    `kill_rows` is [(line index, row)] of the step's kill rows. Every kill row whose own line names no id
    takes them (npc_id = the first, npc_ids = all when there are several); when every kill row names an id,
    the ids not yet there are appended to the npc_ids of the nearest kill row before the continuation line.
    A step with no kill row is unchanged. In a step with a bound row, a text-goal row (`Slay #10# Foes |q 1/1`)
    is dropped later and takes no ids.
    """
    if any(r.get("bound") for r in block_rows):
        kill_rows = [(i, r) for i, r in kill_rows if not r.get("_droptext")]
    if not kill_rows:
        return
    conts = []
    for i, line in enumerate(lines):
        m = ZYP_KILL_CONTINUATION_RE.match(line)
        if m:
            ids = [x for _n, x in line_target_ids("kill " + line[m.end():])]
            if ids:
                conts.append((i, ids))
    if not conts:
        return
    all_ids = list(dict.fromkeys(x for _i, ids in conts for x in ids))
    idless = [r for _i, r in kill_rows if r.get("npc_id") is None]
    if idless:
        for r in idless:
            r["npc_id"] = all_ids[0]
            if len(all_ids) > 1:
                r["npc_ids"] = list(all_ids)
            stats["kill_continuation_ids"] += 1
        return
    for i, ids in conts:
        before = [r for j, r in kill_rows if j < i]
        if not before:
            continue
        r = before[-1]
        have = list(r.get("npc_ids") or [r["npc_id"]])
        add = [x for x in ids if x not in have]
        if add:
            r["npc_ids"] = have + add
            stats["kill_continuation_ids"] += 1


def line_target_ids(s, tag=None):
    """Every `Name##id` of a target line's own text (before its first `|`): [(name, id)] in line order, ids unique.

    `kill Unworthy Initiate##29565, Unworthy Initiate##29567 |q 12848/1` -> two pairs. The first name is
    the line's name; a later one is the text between the previous id and its own `##`.
    With `tag`, a line whose own text names no id takes its first `|<tag> ...##id` segment instead: the
    prose kill line `Kill Deeps enemies around this area |kill Deeps Larva##215733,Deeps Spitter##215735`
    names both creatures there.
    """
    head = s.partition("|")[0]
    if tag and not ZYP_QID_RE.search(head):
        for seg in s.split("|")[1:]:
            if re.match(r"\s*%s\s" % re.escape(tag), seg, re.IGNORECASE) and ZYP_QID_RE.search(seg):
                head = seg.strip()
                break
    pairs, seen = [], set()
    parts = re.split(r"##\s*(\d+)", head)
    for i in range(1, len(parts), 2):
        ident = int(parts[i])
        if ident in seen:
            continue
        seen.add(ident)
        seg = parts[i - 1]
        if i == 1:
            seg = seg.split(None, 1)[1] if len(seg.split(None, 1)) > 1 else ""
        pairs.append((seg.lstrip("+-,; \t").strip() or None, ident))
    return pairs


def repoint_first_id(r, new):
    """Set a row's `npc_id` and the first slot of its `npc_ids` (the id a repoint rewrites)."""
    r["npc_id"] = new
    ids = r.get("npc_ids")
    if ids:
        r["npc_ids"] = [new] + [i for i in ids[1:] if i != new]


def resolve_click_object(go_index, name, raw_id):
    """The gameobject entry a `click <name>##<id>` line names, and how it was found.

    Zygor's id is not always an entry: in the older lines it is the object's *displayId*.
    `click Kurzen Cage##4154` means gameobject 204828 "Kurzen Cage" (displayId 4154), and
    `click Melithar's Stolen Bag##323+` means 195074 "Melithar's Stolen Bags" (displayId 323)
    while entry 323 is "Arcanite Lode", an unrelated object with no spawn. So, in order:
    the id is the entry when that entry carries the line's name ("id"); else the object whose
    displayId is the id and whose name is the line's, the lowest spawned one first ("display"); else
    the id when the world has it at all ("id"); else the line's own *name* when exactly one
    gameobject carries it ("name"). Names compare by `_object_name_key`. Only a line that
    carried an id is resolved: a `click <name>` line without one is Zygor's looser form
    (``click Soulwell``, ``click the mailbox``) and stays prose.
    """
    if go_index is None:
        # No world DB: carry the id as written and let the loader check it.
        return raw_id, "unchecked"

    ids, names, entry_name, by_display, spawned = go_index
    if not raw_id:
        return None, "unknown"
    key = _object_name_key(name)
    if raw_id in ids and (not key or _object_name_key(entry_name.get(raw_id)) == key):
        return raw_id, "id"
    if key:
        shown = sorted(e for e in by_display.get(raw_id, ()) if _object_name_key(entry_name.get(e)) == key)
        if shown:
            # Same-named entries are told apart only by place, and DoClick clicks whichever of the
            # name is in reach, so the lowest spawned entry stands for them all.
            return ([e for e in shown if e in spawned] or shown)[0], "display"
    if raw_id in ids:
        return raw_id, "id"
    if name:
        entries = names.get(name)
        if entries and len(entries) == 1:
            return next(iter(entries)), "name"
    return None, "unknown"
    if raw_id in ids:
        return raw_id, "id"
    if name:
        entries = names.get(name)
        if entries and len(entries) == 1:
            return next(iter(entries)), "name"
    return None, "unknown"


_GO_NAME_INDEX = {}      # id(entry -> name dict) -> (that dict, {name key: sorted entries})
CLICK_NAME_AMBIGUOUS = []    # (guide, step order, name, candidate count): id-less click lines left unresolved


def _go_entries_by_name_key(go_index):
    """{`_object_name_key` of a gameobject name: its entries, ascending}, built once per index."""
    entry_name = go_index[2]
    cached = _GO_NAME_INDEX.get(id(entry_name))
    if cached is None or cached[0] is not entry_name:
        by_key = defaultdict(list)
        for entry in sorted(entry_name):
            by_key[_object_name_key(entry_name[entry])].append(entry)
        cached = _GO_NAME_INDEX[id(entry_name)] = (entry_name, dict(by_key))
    return cached[1]


def resolve_click_by_name(go_index, name, objectives):
    """`(entry, found, same_name_entries, candidates)` for an id-less `click <name>` line, or entry None.

    Zygor writes an object it expects the player to find by sight with no `##id` (`click Sun-Blessed
    Ballista+`, a trailing `+` meaning "every one of them"). In order: the one gameobject_template that
    carries the name ("name"); else, when the quest the line serves (`objectives`: its
    `quest_objectives` rows as `(Type, ObjectID)`) names gameobjects (Type 2) among the candidates,
    that one ("objective") - several of the same name that all are the quest's objects (the ballistas
    of 86780) resolve to the lowest spawned one with `same_name_entries` listing them all, as
    `resolve_click_object` does for one display id. The one object of a name stands only when it is
    spawned in the world or is one of the quest's objects: an unspawned one that no objective names stays
    unresolved ("unspawned"). A name carried by several unrelated entries stays unresolved ("ambiguous"):
    the entry is never guessed. The objective rule needs no spawn, so it holds for a map whose spawns are
    not in the world DB yet.
    """
    key = _object_name_key((name or "").rstrip("+ "))
    if go_index is None or not key:
        return None, "unknown", [], []
    cands = _go_entries_by_name_key(go_index).get(key, [])
    if not cands:
        return None, "unknown", [], []
    objects = {oid for typ, oid in (objectives or ()) if typ == 2}
    if len(cands) == 1:
        # The one object of that name stands only when the world has it spawned or the quest names it.
        if cands[0] in go_index[4] or cands[0] in objects:
            return cands[0], "name", [], cands
        return None, "unspawned", [], cands
    hits = [e for e in cands if e in objects]
    if hits:
        first = ([e for e in hits if e in go_index[4]] or hits)[0]
        return first, "objective", hits if len(hits) > 1 else [], cands
    return None, "ambiguous", [], cands


# How far a name-only row's spawn may sit from the row's own guide point and
# still be taken as its target. Zygor's `|goto` is a spot to *stand* in, not the
# creature's spawn: Viscous Fallout's static spawn (-471.4, 48.5) is 37 yd from
# the step point the guide names (-434.4, 46.1).
GUIDE_NPC_SPAWN_MATCH_RADIUS = 60.0


_TABLE_READS = {}        # (db command, what) -> the rows one whole-table read gave, indexed; a failed read is not kept


def table_read(db_cmd, what, load):
    """`load()`'s answer for `what`, read once per run and database; None (not kept) when the read failed."""
    key = (db_cmd, what)
    if key not in _TABLE_READS:
        got = load()
        if got is None:
            return None
        _TABLE_READS[key] = got
    return _TABLE_READS[key]


def load_creature_names(db_cmd, names):
    """`{case-folded name: entries}` of the `names` that `world.creature_template` carries, or None.

    `LOWER(name)` has no index, so a query per set of names scans the table every time: the first call reads
    every name and the later ones are lookups. The comparison with TRIM leaves out a name with leading blanks,
    which `LOWER(name) = '<name>'` does not match either.
    """
    if not names:
        return {}

    def load():
        rows = _db_rows(db_cmd, "SELECT entry, LOWER(name) FROM creature_template "
                                "WHERE LOWER(name) = TRIM(LOWER(name));", 2)
        if rows is None:
            return None
        by_name = defaultdict(set)
        for entry, name in rows:
            if entry.strip().isdigit():
                by_name[name.strip()].add(int(entry))
        return by_name
    by_name = table_read(db_cmd, "creature names", load)
    return None if by_name is None else {n: set(by_name[n]) for n in names if n in by_name}


_WORLDS = {}
WORLD_DBC = None         # main() sets it to --dbc: the DB2 dir tc-probe reads its Db2Facts from


def tc_world(db_cmd):
    """tc-probe's World for `db_cmd`, loaded once per run; None when the world DB cannot be read."""
    if db_cmd not in _WORLDS:
        try:
            db2 = tcworld.load_db2(WORLD_DBC, dbc_table) if WORLD_DBC else None
            _WORLDS[db_cmd] = tcworld.World.load(tcworld.Db(db_cmd), db2)
        except (tcworld.DbError, OSError, ValueError) as exc:
            print(f"world DB unreadable through --db: {exc}", file=sys.stderr)
            _WORLDS[db_cmd] = None
    return _WORLDS[db_cmd]


def world_points(db_cmd, kind, entries):
    """`entry -> [(map, x, y), ...]` of `kind` ('creature' / 'gameobject') spawns from tc-probe, or None.

    The spawn evidence is what tells two same-named creatures apart: `Hogger` is
    entry 448 in the open world and 46254 in The Stockade, and only the second
    one lies on the instance map.
    """
    if not entries:
        return {}
    w = tc_world(db_cmd)
    return None if w is None else w.spawn_points(kind, entries)


def world_points_z(db_cmd, kind, entries):
    """`world_points` with the spawn's z: `entry -> [(map, x, y, z), ...]`, or None."""
    if not entries:
        return {}
    w = tc_world(db_cmd)
    return None if w is None else w.spawn_points_z(kind, entries)


def creature_givers(db_cmd, quests):
    """`{quest: {'S': {creature ids}, 'E': {creature ids}}}` (creature starters / enders) from tc-probe, or None."""
    if not quests:
        return {}
    w = tc_world(db_cmd)
    if w is None:
        return None
    out = {}
    for q in quests:
        g = w.quest_givers(q)
        sides = {"S": {x.entry for x in g.starters if x.kind == "creature"},
                 "E": {x.entry for x in g.enders if x.kind == "creature"}}
        if sides["S"] or sides["E"]:
            out[q] = sides
    return out


def load_encounter_flags(db_cmd, entries):
    """`entry -> (ScriptName, carries_loot)` from `world.creature_template`, or None.

    The spawn evidence tells two same-named creatures apart only while they stand
    on *different* maps. Two same-named spawns on the same map need a different
    answer, and the encounter's own template has it: `ScriptName` binds the entry
    to a boss script and `creature_template_difficulty.LootID` says it carries the
    encounter's loot, while the decoy beside it is scenery - 2515's 199614 Telash
    Greywing (no script, `unit_flags` `IMMUNE_TO_PC|IMMUNE_TO_NPC`, the boss's
    display model, ~50 yd above the arena) next to 186737
    (`boss_telash_greywing`, `LootID` 186737).

    One query for every template, joined on the entry; each call takes its entries from it.
    """
    if not entries:
        return {}

    def load():
        rows = _db_rows(db_cmd, "SELECT t.entry, t.ScriptName, COALESCE(MAX(d.LootID), 0) "
                                "FROM creature_template t "
                                "LEFT JOIN creature_template_difficulty d ON d.entry = t.entry "
                                "GROUP BY t.entry, t.ScriptName;", 3)
        return None if rows is None else {int(e): (script.strip(), loot.strip() not in ("", "0"))
                                          for e, script, loot in rows if e.strip().isdigit()}
    flags = table_read(db_cmd, "encounter markers", load)
    return None if flags is None else {e: flags[e] for e in entries if e in flags}


def resolve_dungeon_npc_ids(recs, instance_map, db_cmd, stats, cache):
    """Fill in the `npc_id` of the dungeon rows Zygor writes without one.

    A dungeon body names a boss twice: `kill 1 Viscous Fallout##7079` (the `##`
    is the creature entry, taken verbatim by the parser) and the outcome line
    Zygor writes after it, `Defeat Viscous Fallout |scenariogoal 24959`, which
    carries no id at all. For an event boss the id-bearing line does not exist
    either: Gnomeregan's `Grubbis` (entry 7361) is summon-only, has no
    `world.creature` row, and appears only as `Defeat Grubbis |scenariogoal
    24958`.

    A NULL `npc_id` makes the row un-killable: `BotGuideWalkOrders::GuideStepDone`
    kill-gates a step only through `run.GuideKilled` and `step.NpcId`, so the
    row is retired by the 25 s arrive-hold instead of by the boss dying. Resolve
    the name the way `resolve_click_object` resolves a gameobject:

      1. a name exactly one `creature_template` entry carries -> that entry;
      2. a name several entries carry -> the one with a spawn on this instance
         map nearest the row's own point (within GUIDE_NPC_SPAWN_MATCH_RADIUS);
      3. otherwise left NULL and counted, so the gap stays visible in the
         coverage report rather than being guessed at.

    Resolved rows collapse into their id-bearing twin in the caller's dedup
    (which keys on `npc_id`), so a boss ends up with one kill row per order.
    """
    pending = [r for r in recs
               if r.get("action") == "kill" and not r.get("npc_id") and r.get("npc_name")]
    if not pending:
        return

    folds = {r["npc_name"].strip().lower() for r in pending}
    missing = sorted(n for n in folds if n not in cache["names"])
    if missing:
        found = load_creature_names(db_cmd, missing)
        if found is None:
            stats["dungeon_npc_no_db"] += len(pending)
            return
        for n in missing:
            cache["names"][n] = sorted(found.get(n, ()))

    wanted = {e for n in folds for e in cache["names"].get(n, ())}
    unknown = sorted(e for e in wanted if e not in cache["spawns"])
    if unknown:
        got = world_points(db_cmd, "creature", unknown) or {}
        for e in unknown:
            cache["spawns"][e] = got.get(e, ())

    for r in pending:
        entries = cache["names"].get(r["npc_name"].strip().lower(), ())
        if len(entries) == 1:
            r["npc_id"] = entries[0]
            stats["dungeon_npc_by_unique_name"] += 1
            continue

        best_entry = None
        best_d2 = 0.0
        for entry in entries:
            for spawn_map, sx, sy in cache["spawns"].get(entry, ()):
                if instance_map is not None and spawn_map != instance_map:
                    continue
                if r.get("world_x") is None or r.get("world_y") is None:
                    d2 = 0.0
                else:
                    d2 = (sx - r["world_x"]) ** 2 + (sy - r["world_y"]) ** 2
                    if d2 > GUIDE_NPC_SPAWN_MATCH_RADIUS ** 2:
                        continue
                if best_entry is None or d2 < best_d2:
                    best_entry, best_d2 = entry, d2

        if best_entry is not None:
            r["npc_id"] = best_entry
            stats["dungeon_npc_by_spawn"] += 1
        else:
            stats["dungeon_npc_ambiguous"] += 1


def resolve_dungeon_kill_ids(recs, instance_map, db_cmd, stats, cache):
    """Repoint a kill row whose `##<entry>` this world does not spawn.

    Zygor writes a kill line against the entry the guide was authored on -
    `kill 1 Ol' Waxbeard##210149` - and that entry is not always the one this
    world spawns. 210149 is a `creature_template` row with **no `creature` row
    on any map**, while 210153 is the Ol' Waxbeard standing in Darkflame Cleft
    (601.8, 30.6, 59 yd from the row's own point); eight imported rows
    (2651/2652/2661/2830) carried such a phantom and `resolve_dungeon_npc_ids`
    never looked at them: it fills a *missing* `npc_id`, and these rows have one.
    A phantom id is worse than a NULL one - `BotGuideWalkOrders::GuideStepDone`
    kill-gates through `run.GuideKilled`, so the step is retired by the 25 s
    arrive-hold instead of by the boss dying, and the whole point of the fill
    above is lost.

    A *spawned* entry defeats the same gate the other way: the name's spawn on
    the row's own map can be a decoy standing next to the encounter. 2515 step 2
    kills 199614 Telash Greywing - spawned on 2515, but scenery: no `ScriptName`,
    `unit_flags` `IMMUNE_TO_PC|IMMUNE_TO_NPC` (832), the boss's own display model,
    ~50 yd above the arena
    (`trinitycore/src/server/scripts/.../azure_vault.h:45-54`). The encounter is
    186737 (`ScriptName = boss_telash_greywing`, `LootID` 186737). Both spawn on
    2515, so only the templates tell them apart.

    The same evidence order decides them, restricted to the entries *this
    instance map* spawns (plus the row's own entry when it spawns here):

      1. the row's own entry spawned this map -> kept, untouched, unless rule 6
         names a *different* same-named entry this map spawns as the encounter;
      2. its entry spawned on another map only -> kept: a shared or scripted spawn
         is a real creature and 170 rows are in that shape, so only a phantom (no
         `creature` row at all) is treated as stale - unless a same-named entry
         this map spawns carries a rule-6 marker (a unique marked one: Zygor's
         `kill Nalorakk##23576` is the Zul'Aman boss on map 568, the Den's own is
         246404 with a `ScriptName`), when the row moves to it, is flagged
         `npc_id_offmap` and keeps Zygor's id as `npc_id_zygor`. With no marked
         same-named entry here the row is kept as before;
      3. exactly one same-named entry spawned this map -> that entry;
      4. several -> the one whose spawn is nearest the row's own point. The point
         is the disambiguator, and no radius gate applies to a *repoint* the way
         it does to a fill: a `|goto` is a spot to stand in, and Krosus's 6 yd
         and Soul-Scribe's 486 yd are the same evidence - the row's own id is a
         phantom either way. With no point to compare, the row is left alone and
         counted, because guessing between two same-named spawns is worse than
         the stale id;
      5. none -> kept and flagged `npc_id_unspawned` (a map-wide spawn gap, like
         Dawnbreaker's three kill rows, or a summon-only boss whose name no spawn
         carries) - never guessed at, and named in `coverage.txt`;
      6. the markers are consulted before the distance decides anything: of the
         candidates (the same-named entries this map spawns, plus the row's own
         entry when it spawns here) an entry with a non-empty
         `creature_template.ScriptName` wins - the script binds it to the
         encounter - then an entry with a `creature_template_difficulty.LootID`;
         only when the markers tie or mark nothing does rule 4's nearest spawn
         decide. This is what lifts rule 1's short-circuit: 199614 is spawned
         here and unmarked, 186737 is spawned here and scripted, so the row moves
         and is flagged `npc_id_decoy`. Several marked candidates, or none while
         the name has several spawns on this map, leave the row where it was -
         flagged `npc_id_marker_ambiguous` and named in `coverage.txt` - because
         guessing between two scripted twins is worse than the decoy.

    The replaced id is kept on the row as `npc_id_zygor` for the report. Like the
    fill above, this runs before the caller's dedup (which keys on `npc_id`), so
    a repointed row collapses into a twin that already carried the right entry.
    """
    if instance_map is None:
        return
    rows = [r for r in recs
            if r.get("action") == "kill" and r.get("npc_id") and r.get("npc_name")]
    if not rows:
        return

    # The rows' own entries: a phantom has no spawn on any map.
    ids = sorted({r["npc_id"] for r in rows})
    unknown = [e for e in ids if e not in cache["spawns"]]
    if unknown:
        got = world_points(db_cmd, "creature", unknown)
        if got is None:
            stats["dungeon_kill_no_db"] += len(rows)
            return
        for e in unknown:
            cache["spawns"][e] = got.get(e, ())

    # A phantom (no `creature` row on any map) is the rule's original subject. A
    # row whose own entry *is* spawned on this map is normally left alone (a
    # duplicate-id shape) - unless the name's same-map spawns mark a different
    # entry as the encounter, which is the Telash Greywing decoy above.
    suspects = [r for r in rows if not cache["spawns"].get(r["npc_id"])]
    own_here = [r for r in rows
                if cache["spawns"].get(r["npc_id"])
                and any(m == instance_map for m, _x, _y in cache["spawns"][r["npc_id"]])]
    # An entry spawned only on other maps: kept unless the markers name a same-named
    # entry this map spawns (rule 2).
    offmap = [r for r in rows
              if cache["spawns"].get(r["npc_id"])
              and not any(m == instance_map for m, _x, _y in cache["spawns"][r["npc_id"]])]
    scoped = suspects + own_here + offmap
    if not scoped:
        return

    # The same-named entries, for the scoped rows' names only (cached across guides).
    folds = {r["npc_name"].strip().lower() for r in scoped}
    missing = sorted(n for n in folds if n not in cache["names"])
    if missing:
        found = load_creature_names(db_cmd, missing)
        if found is None:
            stats["dungeon_kill_no_db"] += len(scoped)
            return
        for n in missing:
            cache["names"][n] = sorted(found.get(n, ()))

    wanted = {e for n in folds for e in cache["names"].get(n, ())}
    unknown = sorted(e for e in wanted if e not in cache["spawns"])
    if unknown:
        got = world_points(db_cmd, "creature", unknown) or {}
        for e in unknown:
            cache["spawns"][e] = got.get(e, ())

    # The encounter markers for every candidate: `ScriptName` (the script binds
    # the entry to its encounter) and `LootID` (it carries the encounter's loot).
    # A failed query leaves every entry unmarked rather than aborting the pass -
    # the spawn evidence below still decides the phantom rows.
    unknown = sorted({e for e in wanted if e not in cache["encounter"]}
                     | {r["npc_id"] for r in scoped if r["npc_id"] not in cache["encounter"]})
    if unknown:
        got = load_encounter_flags(db_cmd, unknown)
        if got is None:
            stats["dungeon_kill_marker_no_db"] += len(scoped)
        else:
            for e in unknown:
                cache["encounter"][e] = got.get(e, ("", False))

    def marker_key(entry):
        """`(scripted, carries_loot)` - rule 6's two keys, in preference order."""
        script, loot = cache["encounter"].get(entry, ("", False))
        return (1 if script else 0, 1 if loot else 0)

    def marker_pick(candidates):
        """The entry the markers name, or None when they mark nothing or tie."""
        if not candidates:
            return None
        keys = {e: marker_key(e) for e in candidates}
        best = max(keys.values())
        if best == (0, 0):
            return None
        marked = [e for e in candidates if keys[e] == best]
        return marked[0] if len(marked) == 1 else None

    # Rule 1's short-circuit, lifted only by the markers: the row keeps its own
    # entry unless a different same-named entry this map spawns is what the
    # encounter names; several marked entries leave it alone and are reported.
    for r in own_here:
        own = r["npc_id"]
        entries = cache["names"].get(r["npc_name"].strip().lower(), ())
        candidates = sorted({e for e in entries
                             if any(m == instance_map for m, _x, _y in cache["spawns"].get(e, ()))}
                            | {own})
        pick = marker_pick(candidates)
        if pick is not None and pick != own:
            r["npc_id_zygor"] = own
            repoint_first_id(r, pick)
            r["npc_id_decoy"] = True
            stats["dungeon_kill_marker_repointed"] += 1
        elif pick is None and len(candidates) > 1:
            r["npc_id_marker_ambiguous"] = True
            stats["dungeon_kill_marker_ambiguous"] += 1

    for r in offmap:
        entries = cache["names"].get(r["npc_name"].strip().lower(), ())
        spawned_here = [e for e in entries
                        if any(m == instance_map for m, _x, _y in cache["spawns"].get(e, ()))]
        pick = marker_pick(spawned_here)
        if pick is not None and pick != r["npc_id"]:
            r["npc_id_zygor"] = r["npc_id"]
            repoint_first_id(r, pick)
            r["npc_id_offmap"] = True
            stats["dungeon_kill_offmap_repointed"] += 1

    for r in suspects:
        entries = cache["names"].get(r["npc_name"].strip().lower(), ())
        spawned_here = [e for e in entries
                        if any(m == instance_map for m, _x, _y in cache["spawns"].get(e, ()))]
        if not spawned_here:
            stats["dungeon_kill_unspawned"] += 1
            r["npc_id_unspawned"] = True
            continue
        pick = marker_pick(spawned_here)
        if pick is not None:
            best = pick
        elif len(spawned_here) == 1:
            best = spawned_here[0]
        elif r.get("world_x") is None or r.get("world_y") is None:
            stats["dungeon_kill_ambiguous"] += 1
            r["npc_id_unspawned"] = True
            continue
        else:
            best, best_d2 = None, None
            for entry in spawned_here:
                for spawn_map, sx, sy in cache["spawns"].get(entry, ()):
                    if spawn_map != instance_map:
                        continue
                    d2 = (sx - r["world_x"]) ** 2 + (sy - r["world_y"]) ** 2
                    if best_d2 is None or d2 < best_d2:
                        best, best_d2 = entry, d2
            if best_d2 is not None and best_d2 > GUIDE_NPC_SPAWN_MATCH_RADIUS ** 2:
                stats["dungeon_kill_far"] += 1
        r["npc_id_zygor"] = r["npc_id"]
        repoint_first_id(r, best)
        stats["dungeon_kill_repointed"] += 1
        if pick is not None:
            stats["dungeon_kill_marker_repointed"] += 1


FLOOR_EVIDENCE = []     # item 1219: (guide, zone, floor, librover sum, id-order sum, rows) of floors the spawns overrode


def choose_dungeon_floors(recs, instance_map, cache, stats):
    """Pick each `(zone, floor)`'s UiMap from where the guide's kill rows sit against their spawns.

    Zygor's `/N` is LibRover's floor in most guides and the UiMap id order's in some older raids. Every row of
    a block carries both candidates (`_floor_cands`); for a `(zone, floor)` with kill rows whose `npc_id`
    spawns on this instance map, the candidate whose kill rows sit nearer their nearest spawn (sum of
    distances) is applied to every row and `path` point of that floor. A floor with no measurable kill row,
    or a tie, keeps LibRover's (the addon's own runtime mapping); no spawn data (no DB) keeps it everywhere.
    The private `_floor_cands` keys are removed. Returns the number of floors changed.
    """
    sums = {}
    for r in recs:
        c = r.get("_floor_cands")
        if not c or r.get("action") != "kill" or not r.get("npc_id"):
            continue
        zone, floor, cands = c
        spawns = [(x, y) for m, x, y in cache["spawns"].get(r["npc_id"], ()) if m == instance_map]
        if not spawns or len(cands) < 2:
            continue
        lw, iw = cands["librover"][1], cands["idorder"][1]
        if not lw or not iw:
            continue
        d = {name: min(math.hypot(x - cands[name][1][1], y - cands[name][1][2]) for x, y in spawns)
             for name in ("librover", "idorder")}
        entry = sums.setdefault((zone, floor), [0.0, 0.0, 0])
        entry[0] += d["librover"]
        entry[1] += d["idorder"]
        entry[2] += 1
    choice = {}
    seen = set()
    for r in recs:
        c = r.get("_floor_cands")
        if c and len(c[2]) > 1:
            seen.add((c[0], c[1]))
    for key in seen:
        if key not in sums:
            stats["dungeon_floor_no_evidence"] += 1
        elif sums[key][1] < sums[key][0]:
            choice[key] = "idorder"
            stats["dungeon_floor_evidence_idorder"] += 1
            guide = next(r["guide"] for r in recs if r.get("guide"))
            FLOOR_EVIDENCE.append((guide, key[0], key[1], round(sums[key][0], 1), round(sums[key][1], 1), sums[key][2]))
        else:
            stats["dungeon_floor_evidence_librover"] += 1

    def swap(holder, c, x_key, y_key, ui_key):
        name = choice.get((c[0], c[1]))
        if name and name in c[2] and c[2][name][1]:
            ui, world = c[2][name]
            holder[ui_key], holder[x_key], holder[y_key] = ui, world[1], world[2]

    changed = 0
    for r in recs:
        c = r.pop("_floor_cands", None)
        if c and choice:
            swap(r, c, "world_x", "world_y", "loc_uimap")
        for pt in r.get("path_points") or ():
            pc = pt.pop("_floor_cands", None)
            if pc and choice:
                swap(pt, pc, "x", "y", "loc_uimap")
    changed = len(choice)
    return changed


def _respawn_target(rec):
    """`[kind, entry]` of the creature or object a row names, or None."""
    if rec.get("npc_id"):
        return ["creature", rec["npc_id"]]
    if rec.get("gameobject_id"):
        return ["object", rec["gameobject_id"]]
    return None


def rxp_keep_objective_rows(block_recs, lines, line_only, block_only, block_pairs, block_counts):
    """The rows of a RestedXP step with a bound row, its `Complete |q Q/N` lines of the objectives no other row names
    bound as well and placed after the last bound row, so the step's row loop works on every objective. (A Zygor step
    names its objectives in progress text, which the bound rows stand for.)"""
    named = {(r["quest_id"], r["objective_index"]) for r in block_recs if not r.get("_dropq")}
    own = []
    for r in block_recs:
        pair = (r["quest_id"], r["objective_index"])
        if not r.get("_dropq") or not rxp_is_complete_row(r) or pair in named:
            continue
        named.add(pair)
        del r["_dropq"]
        r["bound"] = True
        r["conditions"] = line_conditions(r["raw"], block_only, {"quest_id": pair[0]}, line_only[lines.index(r["raw"])],
                                          ["countremains(%d,%d) == 0" % p for p in block_pairs])
        goals = [(q, n, block_counts[(q, n)]) for q, n in block_pairs if (q, n) in block_counts]
        if goals:
            r["count_goals"] = goals
        own.append(r)
    if not own:
        return block_recs
    rest = [r for r in block_recs if all(r is not o for o in own)]
    at = 1 + max(i for i, r in enumerate(rest) if r.get("bound"))
    return rest[:at] + own + rest[at:]


def parse_zygor_steps(guide, body, go_index=None, stats=None, origins=None, chest_loot=None, collect_fix=None,
                      vehicle_npcs=None):
    """`origins` (item 777): per line of `body`, the `#include` it was expanded from (None: the guide's own).
    `collect_fix` (item 901): `load_collect_item_fix`'s data; a collect line's wrong item id is replaced
    before the block is read (`fix_collect_line`), so its chest click pairs with the corrected item.
    `vehicle_npcs` (item 1089): `load_vehicle_npcs`'s creature entries a click boards (None: unknown)."""
    records = []
    stats = stats if stats is not None else Counter()
    blocks = []
    order = -1
    current = None
    current_src = None
    # Item 798: Zygor's sticky windows (Parser.lua:2028-2085, :1763-1781). `stickystart "L"` opens L, a
    # `step` records the labels open at its start, the step whose `label "L"` it carries closes L (and
    # `stickystop "L"` does too). The step a window names is shown beside every step the window covers.
    open_sticky = []
    block_sticky_labels = {}
    label_order = {}
    label_steps = {}     # label -> every step order carrying it, ascending (Zygor's Guide.lua steplabels)
    block_jumps, block_rows = {}, {}     # item 861: per step order, its `|next` jumps and its compiled rows
    inside = None        # item 1069: the instance map a map-only `|goto <instance>` line entered, until the leave line
    for line_i, raw in enumerate(body.splitlines()):
        raw = ZYP_TAG_GAP_RE.sub("|", raw)
        s = raw.strip()
        if s == "step":
            order += 1
            current = []
            current_src = []
            blocks.append((order, current, current_src))
            block_sticky_labels[order] = list(open_sticky)
            continue
        sm = ZYP_STICKY_SPAN_RE.match(s)
        if sm:
            label = sm.group(2).strip().strip('"').strip()
            if sm.group(1) == "start" and label and label not in open_sticky:
                open_sticky.append(label)
            elif sm.group(1) == "stop" and label in open_sticky:
                open_sticky.remove(label)
        lm = ZYP_LABEL_LINE_RE.match(s)
        if lm and order >= 0:
            label = lm.group(1).strip().strip('"').strip()
            label_order.setdefault(label, order)
            label_steps.setdefault(label, []).append(order)
            if label in open_sticky:
                open_sticky.remove(label)
        if not s or order < 0:
            continue
        current.append(fix_collect_line(s, collect_fix, stats) if collect_fix else s)
        current_src.append(origins[line_i] if origins and line_i < len(origins) else None)
        for _cls in step_class_words(s):
            GUIDE_STEP_BLOCKS.setdefault((guide["source"], guide["guide"]), {}) \
                .setdefault(order, set()).add(_cls)

    _k = (guide["source"], guide["guide"])
    GUIDE_STEP_TOTAL[_k] = max(GUIDE_STEP_TOTAL.get(_k, 0), len(blocks))

    for order, lines, line_src in blocks:
        # An interaction line with no `|q` of its own is bound to the block's objective.
        block_pairs, block_coords, block_q_goto = parse_zygor_block(lines)
        block_start = len(records)
        # Item 1103: the `|count K` of each `|q Q/N` goal line of the block (the first line of a pair wins).
        block_counts = {}
        for _cl in lines:
            _qm, _km = ZYP_QOBJ_RE.search(_cl), ZYP_COUNT_RE.search(_cl)
            if _qm and _km:
                block_counts.setdefault((int(_qm.group(1)), int(_qm.group(2))), int(_km.group(1)))
        # Item 508: a line that is only `only if <expr>` gates the whole step block.
        block_only = [m.group(1).strip() for m in map(ZYP_STANDALONE_ONLY_RE.match, lines) if m]
        block_only += [bare_only_expr(m.group(1)) for m in map(ZYP_STANDALONE_BARE_ONLY_RE.match, lines) if m]
        # Item 508: `ditto`/`default` expanded per line, and the `|sticky` flag (a standalone `|sticky` line
        # marks every record of its block).
        line_only = effective_only(lines)
        block_sticky = any(l.startswith("|") and ZYP_STICKY_RE.match(l) for l in lines)
        if guide["source"] == "zygor":
            note_step_text("zygor", guide["guide"], order, [re.sub(r"##\S+|\|goto [^|]*", "", l) for l in lines])
        # Item 757: a `home <inn>` line binds at the innkeeper the block's `talk ...##<id>`
        # line names (`talk Trader Yula##85968` / `home Highpass |goto ...`).
        block_talk_npc = None
        # Item 780: every `talk <name>##<id>` of the block, for its id-less `Speak with ...` lines.
        talk_npcs = block_talk_npcs(lines)
        travelcfg = block_travelcfg(lines)
        # Item 1054: the step's own `|havebuff` goals (and their `|q`), for its `use <item>` row.
        step_buffs, step_buff_q = step_havebuffs(lines)
        stats["notravel_lines"] += sum(1 for l in lines if ZYP_NOTRAVEL_RE.search(l))
        collect_items = block_collect_items(lines) if chest_loot else {}
        # Item 761: the step's `|gossip <GossipOptionID>` (its first, when a step names several), carried on every row
        # the step emits; the line that carries the tag (`Select _"..."_ |gossip N`) is prose and emits none.
        block_gossips = [int(g) for l in lines for g in ZYP_GOSSIP_RE.findall(l)]
        block_gossip = block_gossips[0] if block_gossips else None
        stats["gossip_tags"] += len(block_gossips)
        # Item 1167: the step's first `Select _"..."_` text, carried like the option id (also on a step with no `|gossip`).
        block_texts = [t for t in (gossip_option_text(l) for l in lines) if t]
        block_gossip_text = block_texts[0] if block_texts else None
        if len(set(block_gossips)) > 1:
            stats["gossip_multi_steps"] += 1

        # Item 861: the step's `|next` jumps (resolved against the guide's labels after the last block).
        block_jumps[order] = block_jump_lines(guide, lines, block_only, line_only, stats)
        # Item 861: an accept line that is one alternative of the step's `|or` group (`accept A |or` +
        # `'|accept B |or`); the group is marked only when it has two or more accept lines.
        or_accepts = sum(1 for l in lines if ZYP_OR_ACCEPT_RE.match(l))

        kill_rows = []
        for line_no, s in enumerate(lines):
            # Item 861: `'|accept B |or` (Horde copies: `|accept B |or`) is a further alternative of an `|or`
            # accept group; the line compiles as the accept it names.
            or_accept = or_accepts >= 2 and ZYP_OR_ACCEPT_RE.match(s) is not None
            if ZYP_ALT_ACCEPT_RE.match(s):
                s = s.lstrip("'")[1:]
            # structured directives start with a known keyword
            m = re.match(r"(\w+)\s+(.*)", s)
            if not m:
                continue
            verb, rest = m.group(1).lower(), m.group(2)
            name = rest.split("##")[0].strip() or None
            action = None
            verbless = False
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
            elif verb in ("fpath",):
                # Zygor's flight-path discovery: `fpath Thelsamar |goto Loch Modan/0 33.9,50.9`
                # (item 684, the LibRover port's "fpath steps compiled"): talk to the flight
                # master at the point and learn the node. Before this it compiled as a plain
                # `objective` walk and the runtime never learned the node.
                action = "fpath"
            elif verb in ("home",):
                # Zygor's hearthstone bind: `home Highpass |goto Gorgrond/0 53.23,59.79`
                # (item 757): bind at the block's innkeeper. Before this it compiled as a
                # plain `objective` walk and the bot kept its creation homebind.
                action = "home"
            elif verb == "buy" and ZYP_QID_RE.search(s) and ZYP_QOBJ_RE.search(s):
                # Zygor's quest purchase: `talk Innkeeper Belm##1247` / `buy Rhapsody Malt##2894
                # |q 384/2` (item 890): buy the item from the block's vendor until the objective
                # credits. A `buy` with no `|q Q/N` (garrison contracts, `|complete itemcount(...)`)
                # stays an `objective` walk, and so does a prose `Buy a Round |q 86903/2` with no
                # `##<item>` (a gossip purchase, bound to the block's talk).
                action = "buy"
            else:
                # a step may still carry |q <quest>/<n> and |goto without a verb
                action = "objective"
                verbless = verb != "target"

            qm = ZYP_QID_RE.search(s)
            hash_id = int(qm.group(1)) if qm else None
            # A line that casts a spell is a `cast` step carrying the spell id: the `cast <spell>##<id>`
            # verb, and a prose line with a `|cast` tag (`Use the Runeforging ability near the Runeforge
            # |cast Runeforging##53428`, `Fish in the water here |cast Fishing##131474`), whose `##` id is
            # the tag's spell, never an item to use.
            spell_id = None
            cm = ZYP_CAST_TAG_RE.search(s)
            if verb == "cast" and (hash_id or cm):
                spell_id = hash_id or int(cm.group(1))
            elif cm and action in ("use", "objective"):
                action = "cast"
                spell_id = int(cm.group(1))
                verbless = False
                if hash_id == spell_id:
                    hash_id = None
            if spell_id is not None:
                stats["cast_spell_steps"] += 1
            qid = None
            obj_index = None
            om = ZYP_QOBJ_RE.search(s)
            if om:
                qid = int(om.group(1))
                obj_index = int(om.group(2))
            if verb in ("accept", "turnin", "turn-in") and hash_id:
                qid = hash_id
            coords = parse_zygor_goto(s)
            # Item 1069: a transition line naming only a map. Entering an instance by name (`Enter the Deadmines
            # |goto The Deadmines |noway |c`) or, inside one, any such line (`Leave the Deadmines |goto Westfall/17
            # |noway |c`) is kept as a row; locate_instance_transitions gives it the entrance / exit point.
            map_goto = None
            if coords is None and action == "objective":
                mg = parse_zygor_goto_map_only(s)
                if mg:
                    inst = MAP_GOTO_INSTANCES.get(_norm_lfg_name(mg["zone"]))
                    if inside is None and inst is not None:
                        map_goto = dict(mg, kind="enter", instance_map=inst)
                    elif inside is not None and inst != inside:
                        map_goto = dict(mg, kind="leave", instance_map=inside)

            gameobject_id = None
            gameobject_name = None
            gameobject_ids = None
            click_cands = None
            click_name = None
            if action == "click":
                gameobject_id, found = resolve_click_object(go_index, name, hash_id)
                gameobject_name = name
                same_name = []
                if gameobject_id is None and not hash_id and go_index is not None:
                    # Item 1089: an id-less click that serves a quest objective (the block binds a `|q Q/N`, or the
                    # line has its own) names its object by name, then by the quest's gameobject objectives.
                    # Item 1150: so does an id-less `click <name>` line with no `|q` pair (a lowercase verb: a
                    # capitalised `Click Here ...` is prose), by its name alone.
                    pair = (qid, obj_index) if qid else (block_pairs[0] if block_pairs else None)
                    if pair or not m.group(1)[:1].isupper():
                        by_name = (name or "") if pair else rest.split("|")[0].split("##")[0].strip()
                        gameobject_id, found, same_name, cands = resolve_click_by_name(
                            go_index, by_name, collect_fix[0].get(pair[0]) if (pair and collect_fix) else None)
                        if gameobject_id is not None or pair:
                            gameobject_name = (name or "").rstrip("+ ") if pair else by_name.rstrip("+ ")
                        click_name = (by_name.rstrip("+ "), cands)
                        if gameobject_id is None and found == "unspawned":
                            stats["click_name_unspawned"] += 1
                        elif gameobject_id is None and cands:
                            stats["click_name_ambiguous"] += 1
                            CLICK_NAME_AMBIGUOUS.append((guide["guide"], order, by_name.rstrip("+ "), len(cands)))
                            # Item 1150: the spawn nearest the row's point decides (resolve_click_name_spawns).
                            click_cands = (by_name.rstrip("+ "), cands)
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
                    extra = [gameobject_id] + [e for e in same_name if e != gameobject_id]
                    for n2, h2 in line_target_ids(s)[1:]:
                        g2, _f2 = resolve_click_object(go_index, n2 or name, h2)
                        if g2 is not None and g2 not in extra:
                            extra.append(g2)
                    if len(extra) > 1:
                        gameobject_ids = extra
                    # The object's point is on the block's lines when the click line has
                    # none (its quest/objective come from the binding below).
                    if coords is None and not block_pairs:
                        coords = block_coords

            # A use/cast/kill/talk/click line with no `|q` of its own acts for the block's
            # objective: it takes the first `|q` pair, the objective's point when it has no
            # `|goto`, and completes when every objective of the step is done.
            bound = bool(block_pairs and qid is None and (
                (action in ("kill", "talk", "use", "cast", "click") and verb in ZYP_BIND_VERBS)
                or verb == "target"))
            # A click on a chest whose loot holds the item a `collect ... |q Q/O` line of the
            # block gathers is that collect's source: the row stays unbound (a bound row loops on
            # itself until the objective is full, so the collect row would never run) and
            # carries the collect's quest/objective, so the runtime can loot the chest for it.
            chest_pair = None
            if bound and action == "click" and gameobject_id in (chest_loot or {}):
                chest_pair = next((p for p in block_pairs
                                   if collect_items.get(p, set()) & chest_loot[gameobject_id]), None)
            if chest_pair:
                bound = False
                qid, obj_index = chest_pair
                stats["click_chest_unbound"] += 1
                if coords is None:
                    coords = block_q_goto or block_coords
            if bound:
                qid, obj_index = block_pairs[0]
                if coords is None:
                    coords = block_q_goto or block_coords

            rec = dict(guide)
            rec.update({
                "order": order,
                "action": action,
                "raw": COLLECT_LINE_ORIGINAL.get(s, s),
                "quest_id": qid,
                "objective_index": obj_index,
                "npc_id": None,
                "npc_name": None,
                "item_id": None,
                "spell_id": spell_id,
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
                # Zygor's `|walk` goal option (item 1059): `force_walk`, "don't skip this just because
                # you can fly"; the line's own marker, not the step's.
                "force_walk": 1 if ZYP_WALK_RE.search(s) else 0,
                # Zygor's `|invehicle` marker (roadmap item 84): the guide expects a
                # vehicle or a client scene to carry the bot (`Begin the Mind Vision
                # |invehicle`, `Begin Flying to Suramar |invehicle`). The framework
                # drives no vehicle and runs no scene, so the controller *skips* such
                # a step instead of walking its point; the marker must survive
                # compilation for the controller to tell the two apart.
                "in_vehicle": 1 if "|invehicle" in s else 0,
            })
            if verb == "clicknpc" and hash_id and not rec["in_vehicle"]:
                # Item 1089: the creature a `clicknpc` line clicks is a vehicle the bot boards: the runtime's vehicle
                # leg (`DriveVehicleLeg`) runs only for `in_vehicle`, else the step is a plain talk.
                if clicknpc_boards_vehicle(hash_id, vehicle_npcs):
                    rec["in_vehicle"] = 1
                    stats["clicknpc_vehicle_rows"] += 1
            ability = vehicle_ability_line(s) if action == "use" and spell_id is None else None
            if ability:
                # Item 1176: `Use the "Deliver Stolen Horse" ability next to Salanar the Horseman` names a spell of the
                # vehicle the bot sits on and the creature it works on; not columns, `resolve_vehicle_ability_rows`
                # reads them once the world data is loaded.
                rec["ability_name"], rec["ability_npc_name"] = ability
                stats["vehicle_ability_lines"] += 1
            if ZYP_OUTVEHICLE_RE.search(s):
                # Item 1089: Zygor's `|outvehicle`: leave the vehicle at the line's point. Not a column (the runtime has
                # no exit action): the step compiles as the plain walk it was, `in_vehicle` 0, which is the shape
                # `DriveControlledVehicle` drives to the point and leaves a charmed vehicle at.
                rec["out_vehicle"] = 1
                stats["outvehicle_rows"] += 1
            if gameobject_ids:
                # Not a column (item 916): every object a multi-id click line names, in line order.
                rec["gameobject_ids"] = gameobject_ids
            # Item 761: the line's own `|gossip N`, else the step's.
            own_gossip = ZYP_GOSSIP_RE.search(s)
            rec["gossip_option_id"] = int(own_gossip.group(1)) if own_gossip else block_gossip
            # Item 1167: the line's own `Select _"..."_` text, else the step's.
            rec["gossip_option_text"] = gossip_option_text(s) or block_gossip_text
            if action == "fpath":
                # Not a column: the flight-path node Zygor names (`Thelsamar`), kept in
                # routes.jsonl so a compile can be audited against TaxiNodes; the step
                # point is the flight master's.
                rec["fpath_name"] = split_zygor_name(name)[0] if name else None
                stats["fpath_steps"] += 1
                if coords is None:
                    stats["fpath_no_coords"] += 1
            if gameobject_name is not None:
                # Not a column: the name Zygor gave the object, kept in routes.jsonl
                # so a compile can be audited against the world data.
                rec["gameobject_name"] = gameobject_name
            if verb in ("talk", "speak", "clicknpc") and hash_id:
                block_talk_npc = hash_id
            if action == "home":
                # Not a column: the inn Zygor names (`Highpass`), kept in routes.jsonl for
                # audits; `npc_id` is the innkeeper (None: the runtime finds one at the point).
                rec["home_name"] = split_zygor_name(name)[0] if name else None
                rec["npc_id"] = block_talk_npc
                stats["home_steps"] += 1
                if block_talk_npc is None:
                    stats["home_no_npc"] += 1
                if coords is None:
                    stats["home_no_coords"] += 1
            # ##<id> means different things per verb: NPC for interaction verbs,
            # item for collect/buy, and quest for accept/turnin.
            if verb in ("talk", "speak", "clicknpc", "kill", "defeat", "slay") or (verb == "target" and bound):
                rec["npc_id"] = hash_id
                rec["npc_name"] = name
                line_ids = [i for _n, i in line_target_ids(s, "kill" if action == "kill" else None)]
                if hash_id and len(line_ids) > 1 and line_ids[0] == hash_id:
                    rec["npc_ids"] = line_ids
            elif verb in ("collect", "loot", "buy", "use") and action != "cast":
                # `use <item>##<id>` names the item to use; a `cast` step's id is `spell_id`.
                rec["item_id"] = hash_id
            elif verb in ("accept", "turnin", "turn-in"):
                rec["npc_name"] = name
            if action == "buy":
                # The vendor is the block's `talk <vendor>##<id>` (the line before, or any talk
                # line of the block); None when the block names none - the runtime then has no
                # vendor to buy from and skips the step.
                rec["npc_id"] = block_talk_npc or next(iter(talk_npcs), None)
                stats["buy_steps"] += 1
                if rec["npc_id"] is None:
                    stats["buy_no_vendor"] += 1
            if rec["npc_name"] is not None:
                # Item 505: the directives Zygor writes into the name never reach `npc_name`;
                # what no column keeps stays in `guide_text`.
                rec["npc_name"], leftover = split_zygor_name(rec["npc_name"])
                if leftover:
                    rec["guide_text"] = leftover
            if action == "talk" and rec["npc_id"] is None:
                # Item 780: `Speak with Baros to Build your Garrison |q 34586/1` carries no id; it
                # binds to the block's `talk Baros Alexston##79243`. `talk_bound` (not a column)
                # says how, for audits; a row still unbound gets the world-data name pass.
                npc, how = pick_block_talk_npc(rest.partition("|")[0], talk_npcs)
                if npc is not None:
                    rec["npc_id"] = npc
                    rec["npc_name"] = talk_npcs[npc] or rec["npc_name"]
                rec["talk_bound"] = how
                stats["talk_by_" + (how or "none")] += 1
            # Item 777: a level gate (`Reach Level 86 |ding 86`, bare `ding 50`) is its own `ding`
            # step - the bot grinds to `ding_level` before the next step. It keeps the step's
            # `|goto` when the block has one; with none the runtime grinds where the bot is.
            dm = ZYP_DING_RE.search(s) if action == "objective" else None
            if dm:
                action = rec["action"] = "ding"
                rec["ding_level"] = int(dm.group(1) or dm.group(2))
                if rec["coords"] is None:
                    rec["coords"] = coords = block_coords
                stats["ding_steps"] += 1
            # Item 1150: Zygor's `|confirm` goal is done only when the player clicks it. In a dungeon guide or
            # inside an instance it compiles no row (the bot cannot click it, and the row would be an
            # object-less `click`); a questing one is kept and completes `always` (confirm_row_conditions).
            confirm = ZYP_CONFIRM_RE.search(s) is not None
            if confirm and (guide["guide"].startswith(DUNGEON_PREFIX) or (
                    inside is not None and map_goto is None and not (
                        rec.get("coords") and MAP_GOTO_INSTANCES.get(_norm_lfg_name(rec["coords"]["zone"])) != inside))):
                stats["confirm_instance_dropped"] += 1
                continue
            # Drop pure-prose "objective" steps that carry no quest, target or map.
            # A `click` step is never dropped here: its object is its target.
            would_drop = action == "objective" and not (qid or coords or rec["npc_id"] or map_goto)
            if click_cands and action == "objective" and (coords or block_coords):
                # Item 1150: an id-less click whose name several objects carry waits for the world points
                # (resolve_click_name_spawns): it is kept only when a spawn near its point names it.
                rec["_click_pending"] = {"name": click_cands[0], "cands": click_cands[1],
                                         "point": coords or block_coords, "drops": would_drop}
                if block_pairs and qid is None and verb in ZYP_BIND_VERBS:
                    # Item 1317: the row would have bound the block's `|q` had its object been known; the
                    # binding is applied when resolve_click_name_spawns names the object. A candidate chest
                    # whose loot holds a collect objective's item keeps the row unbound (the rule above).
                    rec["_click_pending"]["bind"] = {
                        "pairs": list(block_pairs), "counts": dict(block_counts),
                        "coords": block_q_goto or block_coords,
                        "chest": {c: next((p for p in block_pairs if collect_items.get(p, set()) & chest_loot[c]), None)
                                  for c in click_cands[1] if c in (chest_loot or {})}}
            elif would_drop and not (click_name and (block_coords or block_q_goto)):
                continue
            if click_name and action in ("click", "objective") and (coords or block_coords or block_q_goto):
                # Item 1163: an id-less click by name may mean a spellclick creature of that name
                # (resolve_click_spellclick_creatures, once the world points exist). A row that names no object
                # and carries no quest or point of its own waits there too (`drops`): it is dropped unless a
                # creature takes it, and then it binds the block's `|q` as a click with a known object does.
                rec["_click_name"] = {"name": click_name[0].split("|")[0].strip().rstrip("+ "), "cands": list(click_name[1]), "point": coords or block_coords or block_q_goto,
                                      "drops": would_drop and "_click_pending" not in rec}
                if (block_pairs and qid is None and verb in ZYP_BIND_VERBS and action == "objective"
                        and "_click_pending" not in rec):
                    rec["_click_name"]["bind"] = {"pairs": list(block_pairs), "counts": dict(block_counts),
                                                  "coords": block_q_goto or block_coords}
            elif (action == "click" and hash_id and gameobject_id is not None and name
                  and (coords or block_coords or block_q_goto)):
                # Item 1321: an id-bearing click whose object has no spawn near its point may mean the
                # spellclick creature of that name (`click Scarlet Cannon##176216` is a Stratholme object; the
                # Death Knight starter's cannon is creature 28833): resolve_click_spellclick_creatures decides.
                rec["_click_name"] = {"name": name.split("|")[0].strip().rstrip("+ "),
                                      "cands": list(dict.fromkeys([gameobject_id] + list(gameobject_ids or ()))),
                                      "point": coords or block_coords or block_q_goto, "drops": False, "by_id": True}
            if qid is None and verb not in ("accept", "turnin", "turn-in") and not bound:
                # Item 505: `|q 60917` with no objective index still names the quest. Filled
                # only on a row that is kept anyway, so no row appears or disappears.
                bq = ZYP_BARE_Q_RE.search(s)
                if bq:
                    rec["quest_id"] = int(bq.group(1))
            # Item 508: the line's own `|only if` / `|complete` / `|future` (plus the block's).
            extra_complete = ["countremains(%d,%d) == 0" % p for p in block_pairs] if bound else []
            # Item 1103: the `|count K` goals the row's done rule takes (`apply_objective_counts` turns them into
            # `countremains(Q,N) <= Amount-K` once the objective's Amount is known).
            own_count = ZYP_COUNT_RE.search(s)
            if bound:
                count_goals = [(q, n, block_counts[(q, n)]) for q, n in block_pairs if (q, n) in block_counts]
            elif om and own_count:
                count_goals = [(int(om.group(1)), int(om.group(2)), int(own_count.group(1)))]
            else:
                count_goals = []
            # Item 934: a `|havebuff <name>##<spell>` goal completes the row when the bot has the aura
            # (`Take Control of the Eye of Acherus |havebuff The Eye of Acherus##51852 |q 12641`).
            havebuff = havebuff_conditions(s)
            if (not havebuff and step_buffs and verb == "use" and action != "cast" and rec.get("item_id")):
                # Item 1054: Zygor's `use` goal has no completion of its own; the step is done by its
                # `|havebuff` goal. The row completes on any of the step's auras (alternatives, OR), ANDed
                # with the row's own `|complete`; it takes the havebuff goal's quest when it has none.
                extra_complete = list(extra_complete) + [
                    step_buffs[0] if len(step_buffs) == 1 else " or ".join("(%s)" % b for b in step_buffs)]
                if rec["quest_id"] is None and step_buff_q is not None:
                    rec["quest_id"] = step_buff_q
                stats["use_havebuff_linked"] += 1
            elif havebuff:
                extra_complete = list(extra_complete) + havebuff
                stats["havebuff_rows"] += 1
            item_count = item_count_slot(s) if rec.get("item_id") else None
            if item_count is not None:
                rec["item_count"] = item_count
                stats["item_count_rows"] += 1
            pet_action = pet_action_slot(s)
            if pet_action is not None:
                rec["pet_action"] = pet_action
                stats["pet_action_rows"] += 1
            rec["conditions"] = line_conditions(s, block_only, {"quest_id": rec["quest_id"]}, line_only[line_no],
                                                extra_complete)
            bind = rec.get("_click_pending", {}).get("bind") or rec.get("_click_name", {}).get("bind")
            if bind:
                bind["conditions"] = line_conditions(
                    s, block_only, {"quest_id": block_pairs[0][0]}, line_only[line_no],
                    ["countremains(%d,%d) == 0" % p for p in block_pairs] + extra_complete)
            if confirm:
                confirm_row_conditions(guide, s, lines, rec, stats)
            rec["respawn_s"] = None
            if count_goals:
                rec["count_goals"] = count_goals
            if bound:
                rec["bound"] = True
                stats["bound_rows"] += 1
            elif verbless and om and action == "objective":
                rec["_dropq"] = True
            elif om and action != "objective" and m.group(1)[:1].isupper():
                # Zygor looks a line's first word up in GOALTYPES case-sensitively (Parser.lua), and
                # every goal type is lowercase: `Slay #8# Prowlers |q 52/1` is the step's progress
                # text, not a `kill`. Target-less and covered by a bound action line, it emits no row
                # (a text line bound to the block's `talk` NPC, item 780, stays).
                rec["_droptext"] = True
            rec["sticky"] = 1 if (block_sticky or ZYP_STICKY_RE.search(s)) else 0
            rec["notravel"] = 1 if ZYP_NOTRAVEL_RE.search(s) else 0
            rec["travelcfg"] = travelcfg
            if line_src[line_no]:
                # Not a column: the `#include` this line was expanded from (item 777), for audits.
                rec["include"] = line_src[line_no]
                stats["include_rows"] += 1
            stats["notravel_kept"] += rec["notravel"]
            if or_accept and action == "accept":
                rec["accept_or"] = 1
                stats["accept_or_rows"] += 1
            # Item 1069: the instance context. A row with a zone point of its own (outside the instance's name)
            # ends it; every other row inside it carries `inside_map` (a field, not a column).
            if (inside is not None and rec.get("coords") and map_goto is None
                    and MAP_GOTO_INSTANCES.get(_norm_lfg_name(rec["coords"]["zone"])) != inside):
                inside = None
            if map_goto is not None:
                rec["map_goto"] = map_goto
                stats["map_goto_" + map_goto["kind"]] += 1
                rec["inside_map"] = map_goto["instance_map"]
                inside = map_goto["instance_map"] if map_goto["kind"] == "enter" else None
            elif inside is not None and action not in ("accept", "turnin"):
                # (a quest giver / ender keeps the npc fallback of its own spawns)
                rec["inside_map"] = inside
            if action == "kill":
                kill_rows.append((line_no, rec))
            records.append(rec)
        bind_kill_continuation_ids(lines, kill_rows, records[block_start:], stats)
        block_recs = records[block_start:]
        # Item 890: the `talk <vendor>` line of a buy block only opens the vendor window, which the
        # `buy` step does itself; bound to the purchase's objective it would gossip with the vendor
        # until the step budget ran out, so it is dropped.
        buy_vendors = {r["npc_id"] for r in block_recs if r["action"] == "buy" and r["npc_id"]}
        if buy_vendors:
            kept = [r for r in block_recs
                    if not (r["action"] == "talk" and r.get("bound") and r["npc_id"] in buy_vendors)]
            stats["buy_vendor_talk_dropped"] += len(block_recs) - len(kept)
            records[block_start:] = block_recs = kept
        if any(r.get("bound") for r in block_recs):
            if guide["source"] == "rxp":
                block_recs = rxp_keep_objective_rows(block_recs, lines, line_only, block_only, block_pairs, block_counts)
            kept = [r for r in block_recs if not r.pop("_dropq", False)]
            stats["dropped_q_rows"] += len(block_recs) - len(kept)
            text = [r for r in kept if r.pop("_droptext", False) and not _respawn_target(r)
                    and not r.get("item_id") and not r.get("spell_id")]
            stats["dropped_text_goal_rows"] += len(text)
            kept = [r for r in kept if all(r is not x for x in text)]
            records[block_start:] = kept
            # The creature / object the bound rows' respawn is read from: the row's own, else
            # the first one a `kill` / `clicknpc` / `click` line of the step names.
            named = None
            for r in kept:
                if r["raw"].split(None, 1)[0].lower() in ZYP_TARGET_VERBS:
                    named = _respawn_target(r)
                    if named:
                        break
            for r in kept:
                if r.get("bound"):
                    r["respawn_target"] = _respawn_target(r) or named
            hunt = parse_hunt_points(lines)
            if hunt:
                gz = block_q_goto or block_coords
                for h in hunt:
                    if h["zone"] is None and gz:
                        h["zone"], h["floor"] = gz["zone"], gz.get("map_hint")
                for r in kept:
                    if r.get("bound"):
                        r["hunt_raw"] = [dict(h) for h in hunt]
                stats["hunt_blocks"] += 1
        else:
            pend_bind = any("bind" in r.get("_click_pending", ()) or "bind" in r.get("_click_name", ())
                            for r in block_recs)
            for r in block_recs:
                # Item 1317: a block whose id-less click may still bind keeps the flags for the resolution.
                if pend_bind and r.get("_dropq"):
                    r["_pend_dropq"] = True
                if pend_bind and r.get("_droptext"):
                    r["_pend_droptext"] = True
                r.pop("_dropq", None)
                r.pop("_droptext", None)
        # Item 798: the later steps this step's open sticky windows name (Guide.lua:543-556 drops the
        # step's own label; ZygorGuidesViewer.lua:2569 shows only steps after the current one).
        sticky_orders = sorted({label_order[l] for l in block_sticky_labels.get(order, ())
                                if l in label_order and label_order[l] > order})
        if sticky_orders:
            stats["sticky_window_steps"] += 1
            for r in records[block_start:]:
                r["sticky_orders"] = ",".join(str(o) for o in sticky_orders)
        block_rows[order] = records[block_start:]
    resolve_block_jumps(guide, block_jumps, block_rows, label_steps, stats)
    return records


# ---------------------------------------------------------------------------
# Zygor *dungeon* guides
# ---------------------------------------------------------------------------
#
# A dungeon guide answers a different question than a leveling guide: not "where
# do I level next" but "which instance is this, in what order are its bosses,
# where do I stand for each, and what does my role have to watch out for". The
# body mixes four things the leveling parser either drops or flattens:
#
#   * boss/objective lines: `kill 1 Viscous Fallout##7079` (the leading count is
#     Zygor's, the `##` is the creature entry) and the outcome line Zygor writes
#     after them, `Defeat Viscous Fallout |scenariogoal 24959 |goto Gnomeregan/2
#     83.90,45.50`;
#   * floor changes: `map Gnomeregan/3` and `|goto Gnomeregan/4 ...` - the floors
#     are *separate client maps* (`UiMap` 226..229 all named "Gnomeregan") that
#     all resolve onto the one instance map (90), so a coordinate is only
#     meaningful together with its floor;
#   * role-tagged tactics: `_TANK/DAMAGE:_ |grouprole TANK or DAMAGE` followed by
#     `|tip Interrupt Megavolt and Chain Bolt whenever possible |grouprole TANK or
#     DAMAGE`, and plain `|tip ...` lines with no role;
#   * path hints (`path follow loose;loop off;ants curved` + tab-separated `path`
#     rows), which are client ant-trail data and carry no server meaning.
#
# The compiled row keeps the floor, the role and the tip text verbatim, and the
# `|goto` percentage is converted to *world* coordinates on the instance map
# here, once, from the client's `UiMapAssignment` rows (dev-tools/wowdb2) - the
# conversion the client itself does, and the reason the floor must be kept: the
# four floors' assignment rectangles are different.

# Item 1231: a dungeon with a native guide file (`dungeon_guides/*.guide`, compiled by
# tools/dungeon-guide/compile_dungeon_guide.py) is not compiled from Zygor. The native step ids are
# NATIVE_STEP_ID_BASE + map * 1000 + n; a Zygor id (the row's index in routes.sql) stays below the base.
NATIVE_STEP_ID_BASE = 1_000_000_000
NATIVE_GUIDES_DIR = os.path.join(str(repo_root()), "dungeon_guides")
NATIVE_MAP_RE = re.compile(r"^\s*map\s+(\d+)\s*$", re.M)
NATIVE_DUNGEON_MAPS = {}        # instance map -> its guide file's name; main() fills it before the routes are written


def native_dungeon_maps(directory=NATIVE_GUIDES_DIR):
    """`{instance map: file name}` of every native dungeon guide file (its `map N` line); {} without the directory."""
    found = {}
    try:
        names = sorted(n for n in os.listdir(directory) if n.endswith(".guide"))
    except OSError:
        return found
    for name in names:
        with open(os.path.join(directory, name), encoding="utf-8") as fh:
            m = NATIVE_MAP_RE.search(fh.read())
        if m:
            found.setdefault(int(m.group(1)), name)
    return found


DUNGEON_PREFIX = "Dungeon Guides\\"

# `|goto Gnomeregan/2 83.30,46.40 < 200`: zone, Zygor's floor index, the 0..100
# percentages and the optional arrival tolerance.
ZYP_DUNGEON_GOTO_RE = re.compile(
    r"\|goto\s+([^|]+?)(?:/(\d+))?\s+(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)"
    r"(?:\s*<\s*(\d+(?:\.\d+)?))?")
# `map Gnomeregan/3` - the floor a block's coordinates are on.
ZYP_MAP_LINE_RE = re.compile(r"^map\s+(.+?)/(\d+)\s*$")
# Item 1162: a `path` line's waypoints, tab-separated, each `x,y` or `Zone/N x,y` (the point's own floor).
ZYP_PATH_LINE_RE = re.compile(r"^path(?=\s)")
ZYP_PATH_HINT_RE = re.compile(r"^path\s+(?:follow|loop|ants|dist)\b")
ZYP_PATH_POINT_RE = re.compile(
    r"(?:(?P<zone>[^\t,]*?[A-Za-z][^\t,]*?)/(?P<floor>\d+)\s+)?"
    r"(?P<x>-?\d+(?:\.\d+)?)\s*,\s*(?P<y>-?\d+(?:\.\d+)?)")
# `Defeat Grubbis |scenariogoal 24958` / `... |scenariostage 1`.
ZYP_OUTCOME_RE = re.compile(r"\|scenario(goal|stage)\s+(\d+)")
# `|tip <text>` - the tactic text, up to the next pipe directive.
ZYP_TIP_TEXT_RE = re.compile(r"\|tip\s+([^|]+)")
# `|grouprole TANK or DAMAGE` / `|grouprole EVERYONE`.
ZYP_GROUPRULE_RE = re.compile(r"\|grouprole\s+([^|]+)")
# `_TANK/_`, `_TANK/DAMAGE:_`, `_HEALER_`, `_EVERYONE_`.
ZYP_ROLE_MARKER_RE = re.compile(r"_(TANK|HEALER|DPS|DAMAGE|EVERYONE)_", re.I)

# The roles a line can be addressed to, normalized to the one vocabulary the
# runtime and `bot_guide_step.role` use (Zygor's `DPS` and `DAMAGE` are the same
# role, and `EVERYONE` is explicit rather than "no role").
ROLE_NAMES = {"TANK": "TANK", "HEALER": "HEALER", "DPS": "DAMAGE", "DAMAGE": "DAMAGE", "EVERYONE": "EVERYONE"}


def normalize_roles(text):
    """`TANK or DAMAGE` / `TANK/DAMAGE` -> `TANK,DAMAGE`; '' when none."""
    roles = []
    for word in re.split(r"[^A-Za-z]+", text or ""):
        role = ROLE_NAMES.get(word.upper())
        if role and role not in roles:
            roles.append(role)
    return ",".join(roles)


def line_roles(line):
    """The role set one guide line addresses: `|grouprole ...` first, else the
    `_MARKER_` Zygor puts in front of the tips it belongs to."""
    m = ZYP_GROUPRULE_RE.search(line)
    roles = normalize_roles(m.group(1)) if m else ""
    if roles:
        return roles
    m = ZYP_ROLE_MARKER_RE.search(line)
    return normalize_roles(m.group(1)) if m else ""


def line_tip(line):
    """The `|tip <text>` payload of a line, or None when it carries no text."""
    m = ZYP_TIP_TEXT_RE.search(line)
    return m.group(1).strip() if m else None


def line_prose(line):
    """The guide's own words on a line, with its directives removed.

    A dungeon body is written for a human reading the viewer: the prose the run
    can echo to party chat (`Press _I_ and queue for The Stockade`, `Click here to
    skip Bael'Gar |confirm`) sits in front of the directives (`|q`, `|goto`,
    `|only if`, `|scenariogoal`, `|grouprole`, the colour codes), and a `kill`
    line's prose carries Zygor's leading count and its `##<entry>` suffix. Both
    are dropped here; a tactic line's prose is its `|tip` payload, which
    `line_tip` already extracts.
    """
    tip = line_tip(line)
    if tip:
        return tip
    head = line.split("|", 1)[0]
    head = re.sub(r"##\d+", "", head)
    # `kill 1 Viscous Fallout` / `collect 5 Soul Ash`: Zygor's count sits between
    # the verb and the name. Only the counting verbs are touched - `Phase 2 will
    # start` and `WAVE 3 spawns` are prose the line means to say.
    head = re.sub(r"^((?:kill|slay|defeat|collect|loot|buy)\s+)\d+\s+", r"\1", head.strip(), flags=re.IGNORECASE)
    return head.strip()


def _norm_lfg_name(name):
    """A dungeon name in a form the two spellings agree on.

    The guide and the client's finder punctuate differently ("Maraudon: Foulspore
    Cavern" against "Maraudon - Foulspore Cavern"), and a guide often carries a
    leading article the finder's own row drops ("The Violet Hold" against "Violet
    Hold" - roadmap item 219), so the lookup keeps only the letters, digits and
    single spaces and strips a leading `the`/`a`/`an`. When a name then maps onto
    two maps, the caller keeps the row with the lowest `DifficultyID` below, which
    is the original instance over its Timewalking clone (608 over 1494).
    """
    if not name:
        return ""
    key = " ".join(re.sub(r"[^0-9a-z]+", " ", str(name).strip().lower()).split())
    return re.sub(r"^(?:the|a|an) ", "", key)


def load_uimap_index(dbc_dir):
    """(name -> [UiMap ids, floor order], {UiMap id -> assignment}), or None.

    The client's `UiMap`/`UiMapAssignment` tables are the only place that answers
    both halves of a dungeon coordinate: which floors a dungeon has (`UiMap.Name`
    is "Gnomeregan" for 226, 227, 228 and 229, in floor order by id) and where a
    floor's 0..100 percentage is in the world (`UiMapAssignment`'s Region
    rectangle, which is what `DB2Manager::GetUiMapPosition` converts with).
    Read through the project's own reader (dev-tools/wowdb2), never a new one.
    """
    repo = str(repo_root())
    reader = os.path.join(repo, "dev-tools", "wowdb2")
    if not os.path.isdir(reader) or not os.path.isdir(dbc_dir):
        return None
    if reader not in sys.path:
        sys.path.insert(0, reader)
    try:
        import wowdb2
    except ImportError:
        return None

    try:
        ui_map = wowdb2.open_table("UiMap")
        assignment = wowdb2.open_table("UiMapAssignment")
    except (OSError, KeyError):
        return None
    try:
        lfg = wowdb2.open_table("LFGDungeons")
    except (OSError, KeyError):
        lfg = None

    by_name = defaultdict(list)
    for uid, row in ui_map.by_id.items():
        name = row.get("Name")
        if name:
            by_name[name].append(uid)
    for name in by_name:
        by_name[name].sort()

    by_id = {}
    # (UiMap id, MapID) -> assignment, and MapID -> the UiMaps assigned to it.
    #
    # The first-row-wins key alone is not enough, and the assumption behind it
    # ("one UiMap has many rows, one per WMO group, all sharing a rectangle") is
    # false in the case that matters: a name the client uses on two maps has one
    # row set per map, and *different UiMaps* carry them. Measured in the client
    # data 2026-09-30: "Wailing Caverns" is UiMap 11 on Kalimdor (Type 5, the
    # Barrens cave-mouth sub-map, rows ID 39309.. on MapID 1) and UiMap 279 on
    # the instance (Type 4, rows ID 41145.. on MapID 43, 2400 yd away); UiMap 825
    # names it a third time. The Stockade's UiMap 225 has only MapID 34 rows,
    # which is why it compiled right by accident.
    by_uid_map = {}
    by_map = defaultdict(set)
    # Item 505: the assignment's `AreaID` (0 = a whole-map box), first row wins like the
    # rectangle above. Kept beside `by_id`, not inside its tuple, so the dungeon path's
    # unpacking is untouched.
    area_by_id = {}
    area_by_uid_map = {}
    for row in assignment.records:
        uid = int(row.get("UiMapID") or 0)
        if not uid:
            continue
        a = (
            int(row.get("MapID") or 0),
            float(row.get("UiMinX") or 0.0), float(row.get("UiMinY") or 0.0),
            float(row.get("UiMaxX") or 0.0), float(row.get("UiMaxY") or 0.0),
            float(row.get("Region1X") or 0.0), float(row.get("Region1Y") or 0.0),
            float(row.get("Region2X") or 0.0), float(row.get("Region2Y") or 0.0),
        )
        # Within one MapID the rows are the WMO groups of that map and do share
        # the rectangle, so the first one is as good as any - `Zone2MapCoordinates`
        # takes the first match too. Across MapIDs they do not.
        by_id.setdefault(uid, a)
        by_uid_map.setdefault((uid, a[0]), a)
        area_by_id.setdefault(uid, int(row.get("AreaID") or 0))
        area_by_uid_map.setdefault((uid, a[0]), int(row.get("AreaID") or 0))
        by_map[a[0]].add(uid)

    # The *instance* map of a dungeon, by the name the guide calls it: the client's
    # own finder table is the authority (`LFGDungeons.Name` -> `MapID`). A place is
    # a dungeon (`TypeID = 1`) **or a raid (`TypeID = 2`)** - a random category
    # carries `MapID = -1` and is already dropped by the mapid guard. The raid half
    # is not optional (roadmap item 219): `Icecrown Citadel`'s only finder rows are
    # TypeID 2 on 631, so excluding them left every raid guide keyed to a continent,
    # and `The Eye of Eternity`'s only TypeID 1 row is the mage class-mount scenario
    # on 1729 - 103 yd outside the raid's own rectangle on 616. The UI-map path
    # below answers "which world map does this coordinate live on", which for a
    # dungeon whose UI map hangs off a continent is the *continent*: measured live
    # 2026-09-29, Wailing Caverns compiled to map 1 and several MoP dungeons to map
    # 870, and a guide keyed to a continent can never drive a run.
    lfg_by_name = {}
    lfg_by_id = {}
    if lfg is not None:
        for row_id, row in lfg.by_id.items():
            name = row.get("Name")
            mapid = int(row.get("MapID") or 0)
            if mapid <= 0:
                continue
            if int(row.get("TypeID") or 0) not in (1, 2):
                continue
            difficulty = int(row.get("DifficultyID") or 0)
            if name:
                key = _norm_lfg_name(name)
                current = lfg_by_name.get(key)
                if current is None or difficulty < current[1]:
                    lfg_by_name[key] = (mapid, difficulty)
            current = lfg_by_id.get(int(row_id))
            if current is None or difficulty < current[1]:
                lfg_by_id[int(row_id)] = (mapid, difficulty)

    # Item 1069: where each client AreaTrigger stands, `id -> (ContinentID, x, y)`: the source map of a
    # world `areatrigger_teleport` row (the world table keeps only its target).
    at_pos = {}
    try:
        for row in wowdb2.open_table("AreaTrigger").records:
            at_pos[int(row["ID"])] = (int(row["ContinentID"]), float(row["PosX"]), float(row["PosY"]))
    except (OSError, KeyError):
        at_pos = {}

    return {"by_name": dict(by_name), "by_id": by_id, "at_pos": at_pos,
            # Item 798: the UiMap's Type (5 = Micro: a cave / building floor such as Jangolode Mine).
            "type_by_id": {uid: int(row.get("Type") or 0) for uid, row in ui_map.by_id.items()},
            "by_uid_map": by_uid_map,
            "area_by_id": area_by_id, "area_by_uid_map": area_by_uid_map,
            "by_map": {map_id: sorted(uids) for map_id, uids in by_map.items()},
            "lfg_by_name": {name: value[0] for name, value in lfg_by_name.items()},
            "lfg_by_id": {row_id: value[0] for row_id, value in lfg_by_id.items()}}


def uimap_world(uimap_index, uimap_id, xpct, ypct, map_id=None):
    """A floor's 0..100 percentage -> (instance map, world x, world y).

    The inverse of `DB2Manager::GetUiMapPosition` with a `UiMapAssignment` row's
    own UiMin/UiMax (the client shows the map x,y as percentages, x eastward and
    y southward, which is why both are flipped against the Region rectangle).

    `map_id` names the map the point has to land on - a dungeon guide's instance
    map. A name the client uses on several maps (and so several UiMaps) has one
    rectangle per map, and reading the percentage against the wrong one puts the
    step where the runtime can never walk: Wailing Caverns' guide is keyed to
    instance 43, but the first same-named UiMap is the Barrens sub-map 11, whose
    rectangle is 2400 yd away. When `map_id` is given the row for that map is
    used; without a match (or without `map_id`) the first row for the UiMap is,
    as the client's `Zone2MapCoordinates` does.
    """
    if not uimap_index:
        return None
    a = uimap_index["by_uid_map"].get((uimap_id, map_id)) if map_id is not None else None
    if not a:
        a = uimap_index["by_id"].get(uimap_id)
    if not a:
        return None

    map_id, ui_min_x, ui_min_y, ui_max_x, ui_max_y, r0x, r0y, r1x, r1y = a
    ui_x = xpct / 100.0
    ui_y = ypct / 100.0

    denom_y = ui_min_y - ui_max_y
    rel_x = (ui_y - ui_max_y) / denom_y if denom_y else 0.5
    denom_x = ui_min_x - ui_max_x
    rel_y = (ui_x - ui_max_x) / denom_x if denom_x else 0.5

    return map_id, r0x + rel_x * (r1x - r0x), r0y + rel_y * (r1y - r0y)


# A UiMap's assignment on a map can carry a whole-map placeholder rectangle (Region +-1,000,000 yd,
# e.g. The Necrotic Wake's floors 1667 and 1668): a percentage read against it lands out of reach.
UIMAP_PLACEHOLDER_SPAN = 20000.0


def uimap_placeholder_box(uimap_index, uimap_id, map_id):
    """True when the UiMap's assignment on `map_id` is absent, empty or a placeholder-sized rectangle."""
    a = (uimap_index or {}).get("by_uid_map", {}).get((uimap_id, map_id))
    if not a:
        return True
    span_x, span_y = abs(a[7] - a[5]), abs(a[8] - a[6])
    return not span_x or not span_y or max(span_x, span_y) > UIMAP_PLACEHOLDER_SPAN


# A dungeon guide opens with a *descriptive* step, not a place to walk:
#   `Press _I_ and Queue for Freehold or Enter the Dungeon with your Group
#    |goto Freehold/0 0.00,0.00 < 1000`                     (BfA shape)
#   `Press _I_ and queue for Gnomeregan or enter the dungeon with your group
#    |goto Gnomeregan/1 64.40,28.80 |c`                     (classic shape)
#   `Enter the dungeon with your group |goto Karazhan L/6 63.90,61.30`
# A bot reaches a dungeon guide only when it is already inside the instance, so
# it can do none of these; the BfA shape's `0,0` is not even a place - it
# converts to a corner of the map's own assignment rectangle (item 242 measured
# 11 guides whose only positional row is exactly that). Both shapes are dropped
# from the routing rows (user, 2026-09-30: "press I, open dungeon finder, queue.
# Steps like that should not be part of the bot routing guide for dungeons,
# since the bots must already be in a dungeon").
DUNGEON_LEAD_IN_RE = re.compile(
    r"(?i)(press\s+_?i_?\s+and\s+(queue|wait)"
    r"|or\s+enter\s+the\s+(dungeon|raid|instance)\s+with\s+your\s+group"
    r"|^enter\s+the\s+(dungeon|raid|instance)\s+with\s+your\s+group)")


def dungeon_lead_in(lines, xpct, ypct):
    """Is this step block the guide's pre-instance `queue / enter` instruction?

    True for the boilerplate above and for the `|goto <Zone>/<floor> 0,0`
    placeholder that stands in for a coordinate the guide does not have. Such a
    block carries no reachable point for a bot already inside the instance.
    """
    if xpct == 0.0 and ypct == 0.0:
        return True
    return any(DUNGEON_LEAD_IN_RE.search(line_prose(s) or "") for s in lines)


# --- Roadmap item 252: the guide's human-facing sentences --------------------
#
# A dungeon run says its guide rows out loud (`BotGuideWalkOrders::GuideChat`, gated by
# `Bot.Dungeon.GuideChat`): the step's own `guide_text` in the puller's voice, and
# every `tip` row in the voice of the member holding its role. Some of those rows
# are not written for the game at all - they tell the *reader* to look at a
# surface only a person has (the guide addon's own map overlay or its window, the
# client's world map/minimap, the finder's queue UI), or they are the bare
# "follow the path" navigation sentence the addon's on-screen arrow carries. A bot
# - and a party hearing a bot read them - can do nothing with them (user, live
# 2026-09-30: "conjurus, the tank, ... is chatting 'Opening the world map will
# display an ant trail guiding you through the current floor', which is not
# applicable to anyone with [the bot's situation]").
#
# The Zygor ant trail is the addon's own feature: it is drawn *by the reader's
# Zygor install* on the world map, so the sentence is addressed to that install,
# not to the game. The rule below is the compile-time fix the user decided on (the
# data is what should not exist - not a runtime chat filter and not a switch).
#
# What happens to a matched row: it loses its *sentence*.
#
#   * a `tip` row is only that sentence (`action = 'tip'` carries no target, and
#     `IsActionableGuideStep` (`BotGuideWalkOrders.cpp`) returns false for `Tip`, so it is
#     never the run's cursor or a walk target): the row is dropped;
#   * a row the run *acts on* - an `objective` waypoint with coordinates, or a
#     `kill` - keeps its row, its target and its point, and only loses the
#     `guide_text` the chat voice would have read. Routing is untouched: the
#     guide walk is item 253's surface, not this one.
#
# Each pattern is named, and `finish()` prints what each one caught, wording by
# wording, so the blast radius is checkable and a wording that is really a tactic
# is visible immediately.
HUMAN_FACING_TIP_RULES = (
    # The addon's own overlay: "Opening the world map will display an ant trail
    # guiding you through the current floor." (a Zygor feature - the trail is
    # drawn by the reader's own Zygor install).
    ("ant-trail", re.compile(r"\bant\s+trail\b", re.I)),
    # The world map as somewhere to *look for markers* rather than a place in the
    # game ("...you can look on your world map for white dialogue icons").
    ("world-map", re.compile(r"\bworld\s+map\b", re.I)),
    # The minimap, the same surface one size down ("On your minimap.").
    ("mini-map", re.compile(r"\bmini\s?map\b", re.I)),
    # A map pointer: "Refer to your map to locate them.", "The Portal spawns show
    # up as a yellow dot on your map".
    ("map-look", re.compile(r"\bon your map\b|\brefer to your map\b|\byour map to locate\b", re.I)),
    # The finder's queue/group UI - item 248's lead-in family, whose *routing* half
    # that item dropped; the tips that carry the same instruction are caught here
    # (DUNGEON_LEAD_IN_RE covers the "Press _I_ and queue" / "enter the dungeon with
    # your group" spellings). The corpus spells the remainder "Form a group or queue
    # for it through the Group Finder tool.", "...look for one to join in the
    # Premade Groups tab", "Click the Group Finder icon ..." and "your leader must
    # talk to Vormu to queue the raid for this instance" - every one an instruction
    # to the person at the finder, never a game action a bot can take.
    ("queue-ui", re.compile(r"\bgroup finder\b|\bpremade groups?\b|\bjoin a group\b"
                            r"|\bqueue (?:for|the)\b", re.I)),
    # The addon's own guide window or its linked video, not the game.
    ("guide-link", re.compile(r"\bvideo guide\b|\buse the (?:dungeon )?guide\b|\{o\}[^{}]*\{\}\s*guide\b", re.I)),
    # The bare navigation sentence the addon's arrow carries. Names no creature,
    # spell or mechanic: it is the instruction to follow the on-screen path.
    ("path-prose", re.compile(r"\bfollow\s+(?:the|this|that)\s+path\b", re.I)),
)

# The wordings each rule removed, for the table `finish()` prints:
# {(rule, wording): rows} for the dropped `tip` rows, {wording: rows} for the
# sentences cleared off rows that stayed.
TIP_DROPS = Counter()
PROSE_CLEARED = Counter()


def human_facing_rule(text):
    """Which item-252 rule a row's spoken sentence trips, or None."""
    if not text:
        return None
    for name, rx in HUMAN_FACING_TIP_RULES:
        if rx.search(text):
            return name
    if DUNGEON_LEAD_IN_RE.search(text):
        return "queue-ui"
    return None


def dungeon_block_context(lines):
    """The facts the lines of one dungeon step block share: the zone, the floor,
    the coordinate and its arrival tolerance, and the outcome the guide names."""
    zone = None
    floor = None
    x = y = radius = None
    outcome = None

    for s in lines:
        m = ZYP_MAP_LINE_RE.match(s)
        if m:
            zone, floor = m.group(1), int(m.group(2))

        g = ZYP_DUNGEON_GOTO_RE.search(s)
        if g:
            zone = g.group(1).strip()
            floor = int(g.group(2)) if g.group(2) else 1     # item 1162: a goto with no floor is floor 1
            x, y = float(g.group(3)), float(g.group(4))
            radius = float(g.group(5)) if g.group(5) else None

        o = ZYP_OUTCOME_RE.search(s)
        if o:
            outcome = int(o.group(2))

    return zone, floor, x, y, radius, outcome


def dungeon_only_conditions(line, block_only, ctx, only):
    """Item 1162: the `only` condition rows of a dungeon line (the block's standalone `|only if` and the
    line's own), the same rows a leveling row carries. A dungeon row uses no other condition role."""
    return [c for c in line_conditions(line, block_only, ctx, only) if c["role"] == "only"]


def dungeon_copy_plan(copies, stats):
    """Item 1162: which copies of one dungeon title are compiled, as [(guide, body)] (the first is the main one).

    Zygor registers a dungeon guide once per faction file. Identical bodies compile once, `Both` (as ever).
    Bodies that differ (the Alliance and the Horde quest NPC of one dungeon) compile as two copies, each
    with its file's faction.
    """
    if len(copies) < 2:
        return copies
    (g1, b1), (g2, b2) = copies[0], copies[1]

    def norm(body):
        return "\n".join(l.strip() for l in body.splitlines() if l.strip())

    f1, f2 = g1.get("file_faction"), g2.get("file_faction")
    if norm(b1) == norm(b2) or not f1 or not f2 or f1 == f2:
        GUIDE_COPIES_DROPPED.append((g2["guide"], g2["faction"], g2.get("file"), "a later dungeon copy"))
        stats["dungeon_copy_dropped"] += 1
        return copies[:1]
    stats["dungeon_faction_copies"] += 1
    DUNGEON_FACTION_COPIES.append((g1["guide"], f1, f2))
    return [(dict(g1, faction=f1), b1), (dict(g2, faction=f2), b2)]


PATH_UNRESOLVED = Counter()     # item 1162: (guide, zone, floor) -> `path` points no UiMap assignment placed
DUNGEON_FACTION_COPIES = []   # item 1162: (guide, first faction, second faction) of every guide kept as two copies


def dungeon_block_paths(lines, zone, floor):
    """Item 1162: the waypoints of a dungeon step block's `path` lines, in walk order.

    Returns [(zone, floor, xpct, ypct)]. A point's floor is the block's `map Zone/N` line in force, or the
    point's own `Zone/N` (which stays in force for the points after it); `zone`/`floor` are the block's
    fallback when neither is written. A `path follow loose; loop off; ...` line is the addon's drawing hint
    and holds no point.
    """
    out = []
    cur_zone, cur_floor = zone, floor
    for s in lines:
        m = ZYP_MAP_LINE_RE.match(s)
        if m:
            cur_zone, cur_floor = m.group(1).strip(), int(m.group(2))
            continue
        if not ZYP_PATH_LINE_RE.match(s) or ZYP_PATH_HINT_RE.match(s):
            continue
        for token in s[4:].split("\t"):
            for pm in ZYP_PATH_POINT_RE.finditer(token.strip()):
                if pm.group("zone"):
                    cur_zone, cur_floor = pm.group("zone").strip(), int(pm.group("floor"))
                out.append((cur_zone, cur_floor, float(pm.group("x")), float(pm.group("y"))))
    return out


# The verb -> action map Zygor's interaction lines use. Kept at module level
# because the dungeon parser shares it with the leveling one.
ZYGOR_VERB_ACTIONS = {
    "accept": "accept",
    "turnin": "turnin",
    "turn-in": "turnin",
    "kill": "kill",
    "defeat": "kill",
    "slay": "kill",
    "collect": "collect",
    "loot": "collect",
    "talk": "talk",
    "speak": "talk",
    "clicknpc": "talk",
    "use": "use",
    "cast": "cast",
    "click": "click",
}


def parse_zygor_dungeon_steps(guide, body, uimap_index, go_index=None, stats=None, librover=None, zone_overrides=()):
    """The steps of one Zygor *dungeon* guide body, under its instance map.

    Returns (records, guide_row): the step rows (interaction lines with the
    floor/world coordinate attached, plus one `tip` row per role-annotated or
    plain tactic line) and the `bot_dungeon_guide` row naming the instance map the
    guide is for.
    """
    stats = stats if stats is not None else Counter()
    records = []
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
        for _cls in step_class_words(s):
            GUIDE_STEP_BLOCKS.setdefault((guide["source"], guide["guide"]), {}) \
                .setdefault(order, set()).add(_cls)

    # Pass 1: the guide's own facts - its zone, its floors and the instance map
    # they resolve onto - so every step of the guide carries the map, whatever
    # block it came from.
    floors = set()
    zone_name = None
    for _order, lines in blocks:
        zone, floor, _x, _y, _r, _o = dungeon_block_context(lines)
        if zone:
            zone_name = zone_name or zone
            if floor:
                floors.add(floor)

    ui_ids = (uimap_index or {}).get("by_name", {}).get(zone_name) or []
    instance_map = None
    # The **finder's** map for this dungeon, in order of authority: the guide's own
    # `lfgid=` when it carries one, then the name the client's finder spells (the
    # guide's own, then the zone its `|goto` lines name). A guide keyed to a
    # continent (live 2026-09-29: Wailing Caverns -> map 1, several MoP dungeons ->
    # map 870) can never drive a run, which is why this comes before the UI-map
    # path below.
    if uimap_index:
        lfg_by_id = uimap_index.get("lfg_by_id") or {}
        lfg_by_name = uimap_index.get("lfg_by_name") or {}
        if guide.get("lfg_id"):
            instance_map = lfg_by_id.get(int(guide["lfg_id"]))
        for candidate in (guide.get("display_name"), zone_name):
            if instance_map:
                break
            if candidate:
                instance_map = lfg_by_name.get(_norm_lfg_name(candidate))

    if not instance_map and uimap_index:
        # The world map the dungeon's UI map is assigned to: right for a dungeon
        # whose own map is the instance, the fallback for one the finder does not
        # list (and the historic source of the continent keys).
        for candidate in (ui_ids[0] if ui_ids else None, guide.get("ui_map")):
            if candidate is None:
                continue
            a = uimap_index["by_id"].get(candidate)
            if a:
                instance_map = a[0]
                break

    if not instance_map:
        # No client data: the guide is a dungeon guide with no map to key it to,
        # and nothing the runtime can select it by. Say so rather than emitting
        # rows the runtime would drop.
        stats["dungeon_no_map"] += 1
        return [], None

    boss_count = 0
    carried_path = []       # item 1162: waypoints of a block that emitted no row, walked before the next row

    def place_on_floor(zone, floor, xpct, ypct, count=True):
        """(UiMap id of the floor, `uimap_world` result or None, floor candidates) of a Zygor `Zone/floor x,y`.

        The candidates are `(zone, floor, {"librover": (UiMap, world), "idorder": (UiMap, world)})`: the
        returned floor is LibRover's when it is usable, and `choose_dungeon_floors` may swap it for the id-order
        one once the kill rows' spawns say which one the guide was authored on."""
        ids = (uimap_index or {}).get("by_name", {}).get(zone) or ui_ids
        # A name the client uses on both a world sub-map and the instance
        # itself (Wailing Caverns is UiMap 11 on Kalimdor *and* 279 on map 43)
        # has to resolve through the guide's own instance map, or the
        # percentage is read against the wrong rectangle and the step lands
        # thousands of yards outside the instance the row is keyed to. The
        # floors of a dungeon are the same-named UiMaps assigned to it, in id
        # order - the world map sorts first and used to win every time.
        on_instance = [u for u in ids
                       if u in (uimap_index or {}).get("by_map", {}).get(instance_map, ())]
        pool = on_instance or ids
        if count and ids and not on_instance:
            stats["dungeon_zone_off_instance"] += 1
        # Zygor's floor numbers are LibRover's (`["Den of Nalorakk"] = {[0]=2564, [1]=2514, [2]=2513}`),
        # not the UiMap id order: resolve through that table (and the manual rows) first and keep the
        # UiMap only when it is assigned to this instance map with a real rectangle (some floors carry
        # a +-1,000,000 yd placeholder box, which puts every point millions of yards out); else the
        # id-order pool decides.
        by_map = (uimap_index or {}).get("by_map", {}).get(instance_map, ())
        lr_ui, _how = resolve_zone(zone, floor, guide["guide"], librover, zone_overrides)
        id_ui = pool[min(floor or 1, len(pool)) - 1] if pool else guide.get("ui_map")
        cands = {"idorder": (id_ui, uimap_world(uimap_index, id_ui, xpct, ypct, instance_map))}
        if lr_ui is not None and lr_ui in by_map and not uimap_placeholder_box(uimap_index, lr_ui, instance_map):
            uimap_id = lr_ui
            cands["librover"] = (lr_ui, uimap_world(uimap_index, lr_ui, xpct, ypct, instance_map))
            if count:
                stats["dungeon_floor_librover"] += 1
        else:
            uimap_id = id_ui
            if count:
                stats["dungeon_floor_id_order"] += 1
        return uimap_id, cands[("librover" if "librover" in cands else "idorder")][1], (zone, floor, cands)

    for order, lines in blocks:
        zone, floor, xpct, ypct, radius, outcome = dungeon_block_context(lines)
        world_x = world_y = None

        # The guide's own "queue / enter the dungeon" instruction is not a
        # routing step: a bot loads a dungeon guide already inside the instance.
        if dungeon_lead_in(lines, xpct, ypct):
            stats["dungeon_lead_in_dropped"] += 1
            continue

        uimap_id = None
        block_cands = None
        if zone and xpct is not None:
            uimap_id, world, block_cands = place_on_floor(zone, floor, xpct, ypct)
            if world:
                world_x, world_y = world[1], world[2]

        # Item 1162: the block's `path` waypoints, each on its own floor, in world coordinates.
        block_path = []
        for p_zone, p_floor, p_x, p_y in dungeon_block_paths(lines, zone or zone_name, floor or 1):
            p_uimap, p_world, p_cands = (place_on_floor(p_zone, p_floor, p_x, p_y, False) if p_zone
                                         else (None, None, None))
            if not p_world:
                stats["dungeon_path_points_unresolved"] += 1
                PATH_UNRESOLVED[(guide["guide"], p_zone, p_floor)] += 1
                continue
            block_path.append({"map_id": p_world[0], "x": p_world[1], "y": p_world[2], "loc_uimap": p_uimap,
                               "_floor_cands": p_cands})
            stats["dungeon_path_points"] += 1
        if block_path:
            stats["dungeon_path_steps"] += 1
        block_start = len(records)

        # The quest/objective ids the block's own objective lines carry.
        _pairs, block_coords, _q_goto = parse_zygor_block(lines)
        block_qid, block_obj_index = _pairs[0] if _pairs else (None, None)

        shared = {
            "instance_map": instance_map,
            "floor": floor,
            "world_x": world_x,
            "world_y": world_y,
            "arrive_radius": radius,
            "outcome_id": outcome,
            "ui_map": guide.get("ui_map"),
            "map_name": zone_name,
            # Item 1162: a row with a point carries the floor the point is on (the runtime's `HasCoordinate()`
            # needs a map, a world point and a loc_source that names a place). A row with no point stays
            # NULL, which the runtime acts on where the bot stands (a 'stand' source is the leveling
            # resolver's own claim for a row it examined, so a dungeon row does not borrow it).
            "map_id": instance_map if world_x is not None else None,
            "loc_uimap": uimap_id if world_x is not None else None,
            "loc_source": "zone" if world_x is not None else None,
            "_floor_cands": block_cands if world_x is not None else None,
        }
        # Item 508's `|only if`: the block's standalone lines and each line's own (`ditto`/`default` expanded).
        block_only = [m.group(1).strip() for m in map(ZYP_STANDALONE_ONLY_RE.match, lines) if m]
        line_only = effective_only(lines)

        for line_no, s in enumerate(lines):
            # 1. A tactic line: the tip text is the step, and the role it is
            #    addressed to is data (a general tip keeps no role).
            tip = line_tip(s)
            if tip:
                # Roadmap item 252: a tip whose sentence is written for a person
                # looking at the addon's own UI (or is its bare `follow the path`
                # navigation prose) is not a step the run can use, and a `tip` row
                # is nothing *but* that sentence - so the row goes.
                rule = human_facing_rule(tip)
                if rule:
                    stats["dungeon_tip_dropped"] += 1
                    stats["dungeon_tip_dropped_" + rule] += 1
                    TIP_DROPS[(rule, tip)] += 1
                    tip = None

            if tip:
                rec = dict(guide)
                rec.update({
                    "order": order,
                    "action": "tip",
                    "raw": s,
                    "quest_id": None,
                    "objective_index": None,
                    "npc_id": None,
                    "npc_name": None,
                    "item_id": None,
                    "gameobject_id": None,
                    "coords": None,
                    "no_walk": 0,
                    "force_walk": 0,
                    "in_vehicle": 0,
                    "role": line_roles(s) or None,
                    "tip": tip,
                    "guide_text": tip,
                })
                rec.update(shared)
                rec["conditions"] = dungeon_only_conditions(s, block_only, {}, line_only[line_no])
                records.append(rec)
                stats["dungeon_tips"] += 1
                stats["dungeon_tip_role_" + (line_roles(s) or "general")] += 1

            # 2. An interaction line (`kill 1 Viscous Fallout##7079`,
            #    `Defeat Viscous Fallout |scenariogoal 24959`, `talk ...`).
            if ZYP_CONFIRM_RE.search(s):
                # Item 1150: a `|confirm` goal is done by the player's click (`Click Here After Defeating the
                # Boss |confirm`); it was an object-less `click` row the run skips as an unresolved object.
                stats["confirm_instance_dropped"] += 1
                continue
            m = re.match(r"(\w+)\s+(.*)", s)
            if not m:
                continue

            verb = m.group(1).lower()
            rest = m.group(2)
            action = ZYGOR_VERB_ACTIONS.get(verb)
            if action is None:
                # A `Defeat <name> |scenario...` outcome line has no verb of its
                # own in the map (`Defeat` is not a Zygor verb: the *outcome* is
                # `|scenariogoal`), so it is an objective step.
                action = "objective"

            # `kill 1 Viscous Fallout##7079` - Zygor's leading count is not part
            # of the name; `Defeat Viscous Fallout |scenariogoal 24959` - the
            # outcome line's name ends where its directives start.
            name = rest.split("##")[0].split("|")[0].strip() or None
            if name:
                name = re.sub(r"^\d+\s+", "", name)

            qm = ZYP_QID_RE.search(s)
            hash_id = int(qm.group(1)) if qm else None
            qid = None
            obj_index = None
            om = ZYP_QOBJ_RE.search(s)
            if om:
                qid, obj_index = int(om.group(1)), int(om.group(2))
            if verb in ("accept", "turnin", "turn-in") and hash_id:
                qid = hash_id
            coords = parse_zygor_goto(s)

            gameobject_id = None
            if action == "click":
                gameobject_id, _found = resolve_click_object(go_index, name, hash_id)

            # The guide's own words on the row, directives stripped: what the run's
            # chat voice can say to the party (`BotGuideWalkOrders::GuideChat`). Roadmap
            # item 252: a sentence written for a person looking at the addon's own
            # UI is cleared here - the row keeps its action, its target and its
            # point (it is a walk target or a kill), only the sentence goes.
            spoken_text = line_prose(s)
            human_rule = human_facing_rule(spoken_text)
            if human_rule:
                stats["dungeon_prose_cleared"] += 1
                PROSE_CLEARED[spoken_text] += 1
                spoken_text = None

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
                "gameobject_id": gameobject_id,
                "coords": coords,
                "no_walk": 1 if "|noway" in s else 0,
                "force_walk": 1 if ZYP_WALK_RE.search(s) else 0,
                "in_vehicle": 1 if "|invehicle" in s else 0,
                "role": None,
                "tip": None,
                "guide_text": spoken_text,
            })
            rec.update(shared)
            rec["conditions"] = dungeon_only_conditions(s, block_only, {"quest_id": qid}, line_only[line_no])

            if verb in ("talk", "speak", "clicknpc", "kill", "defeat", "slay"):
                rec["npc_id"] = hash_id
                rec["npc_name"] = name
                if action == "kill":
                    boss_count += 1
            elif verb in ("collect", "loot", "buy", "use"):
                rec["item_id"] = hash_id
            elif verb in ("accept", "turnin", "turn-in"):
                rec["npc_name"] = name

            if action == "objective" and not (qid or coords or rec["npc_id"] or outcome):
                continue
            records.append(rec)
            stats["dungeon_" + action] += 1

        # Item 1162: the block's path belongs to the step it is written in: it goes on the step's first
        # located row (the walk comes before the step's goto), else its first row. A block that emitted no row
        # hands its points to the next row the guide emits, which is the walk toward it.
        if block_path or carried_path:
            mine = records[block_start:]
            if mine:
                holder = (next((r for r in mine if r.get("world_x") is not None and r["action"] != "tip"), None)
                          or next((r for r in mine if r["action"] != "tip"), mine[0]))
                holder["path_points"] = carried_path + block_path
                if carried_path:
                    stats["dungeon_path_points_carried"] += len(carried_path)
                carried_path = []
            elif block_path:
                carried_path = carried_path + block_path
    if carried_path:
        stats["dungeon_path_points_dropped"] += len(carried_path)

    # Zygor registers a dungeon guide once per faction file (the MOP Alliance
    # and Horde files both carry `Dungeon Guides\Classic Dungeons\Gnomeregan`,
    # and both bodies are identical), and the runtime loads every `Both`-faction
    # row of a key - so identical rows are collapsed here, or every step, boss
    # and tip would be loaded twice.
    deduped = []
    seen = {}
    for rec in records:
        key = (rec["order"], rec["action"], rec.get("npc_id"), rec.get("world_x"), rec.get("world_y"),
               rec.get("role"), rec.get("tip"))
        if key in seen:
            stats["dungeon_duplicate_steps"] += 1
            if rec.get("path_points") and not seen[key].get("path_points"):
                seen[key]["path_points"] = rec["path_points"]       # item 1162: the path is not lost with the twin
            continue
        seen[key] = rec
        deduped.append(rec)
    records = deduped

    guide_row = {
        "source": guide["source"],
        "guide": guide["guide"],
        "instance_map": instance_map,
        "map_name": zone_name or "",
        # Only the floors the body actually uses: a dungeon's UiMap name can be
        # shared by later reworks of the same instance (Gnomeregan has 226..229
        # *and* 840..842 named "Gnomeregan"), and the guide's floor indices are
        # 1-based over the *first* set.
        "ui_maps": ",".join(str(u) for u in ui_ids[: len(floors) or len(ui_ids)]),
        "floors": len(floors),
        "faction": guide.get("faction") or "Both",
        "level_min": guide.get("level_min"),
        "level_max": guide.get("level_max"),
        "boss_count": boss_count,
    }
    stats["dungeon_guides"] += 1
    return records, guide_row


# ---------------------------------------------------------------------------
# Coverage
# ---------------------------------------------------------------------------

def coverage_report(db_cmd, records, out_path):
    w = tc_world(db_cmd)
    if w is None:
        atomic_write(out_path, "coverage skipped: could not query the database\n"
                     + "".join(line + "\n" for line in rxp_coverage_lines(records)))
        return "coverage skipped (db query failed)"
    db_quests = w.ids("quest_template")
    db_starters = w.quests_with("starter")
    db_enders = w.quests_with("ender")
    db_objectives = w.ids("quest_objectives")
    db_creatures = w.ids("creature_template")

    qids = {r["quest_id"] for r in records if r.get("quest_id")}
    npc_ids = {r["npc_id"] for r in records if r.get("npc_id")}

    lines = []
    lines.append(f"steps: {len(records)}")
    lines.append(f"distinct quests: {len(qids)}")
    lines.append(f"  present in world.quest_template: {len(qids & db_quests)} "
                 f"({100 * len(qids & db_quests) / max(1, len(qids)):.1f}%)")
    lines.append(f"  have quest_objectives:           {len(qids & db_objectives)} "
                 f"({100 * len(qids & db_objectives) / max(1, len(qids)):.1f}%)")
    lines.append(f"  have a quest starter row:        {len(qids & db_starters)} "
                 f"({100 * len(qids & db_starters) / max(1, len(qids)):.1f}%)")
    lines.append(f"  have a quest ender row:          {len(qids & db_enders)} "
                 f"({100 * len(qids & db_enders) / max(1, len(qids)):.1f}%)")
    lines.append(f"distinct NPC ids: {len(npc_ids)}")
    lines.append(f"  present in creature_template:    {len(npc_ids & db_creatures)} "
                 f"({100 * len(npc_ids & db_creatures) / max(1, len(npc_ids)):.1f}%)")

    # The dungeon kill rows that still name no entry: the runtime cannot
    # kill-gate one (`BotGuideWalkOrders::GuideStepDone`), so it is retired by the
    # arrive-hold. Named here, because the fix is a name in this list.
    unnamed = [r for r in records if r.get("action") == "kill" and not r.get("npc_id") and r.get("npc_name")]
    names = sorted({r["npc_name"] for r in unnamed})
    lines.append(f"kill steps with no npc id: {len(unnamed)} step(s), "
                 f"{len(names)} distinct name(s)"
                 + (": " + ", ".join(names[:20]) + (" …" if len(names) > 20 else "") if names else ""))

    # The other half of the same defect (`resolve_dungeon_kill_ids`): a kill row
    # whose `##<entry>` this world does not spawn. Named here because the fix is
    # a name in this list too.
    repointed = [r for r in records if r.get("npc_id_zygor") and not r.get("npc_id_decoy")
                 and not r.get("npc_id_offmap")]
    repoint_names = sorted({r["npc_name"] or "" for r in repointed})
    lines.append(f"kill steps repointed off an entry no map spawns: {len(repointed)} step(s), "
                 f"{len(repoint_names)} distinct name(s)"
                 + (": " + ", ".join(repoint_names[:20]) + (" …" if len(repoint_names) > 20 else "")
                    if repoint_names else ""))

    # The decoys: the row's own entry is spawned on the row's own map but is
    # scenery next to the encounter, so the markers moved the row. Named here for
    # the same reason as the line above - the id decides a kill gate either way.
    decoys = [r for r in records if r.get("npc_id_decoy")]
    decoy_names = sorted({r["npc_name"] or "" for r in decoys})
    lines.append(f"kill steps repointed off a same-named unscripted decoy: {len(decoys)} step(s), "
                 f"{len(decoy_names)} distinct name(s)"
                 + (": " + ", ".join(decoy_names[:20]) + (" …" if len(decoy_names) > 20 else "")
                    if decoy_names else ""))
    # An entry spawned only on another map, repointed to the same-named marked entry this instance map spawns.
    offmap = [r for r in records if r.get("npc_id_offmap")]
    offmap_names = sorted({f"{r['npc_name']} (map {r.get('instance_map')})" for r in offmap})
    lines.append(f"kill steps repointed off an entry spawned only on another map (npc_id_offmap): {len(offmap)} step(s), "
                 f"{len(offmap_names)} distinct (name, map)"
                 + (": " + ", ".join(offmap_names[:20]) + (" …" if len(offmap_names) > 20 else "")
                    if offmap_names else ""))
    lines.append(f"dungeon floors where the kill rows' spawns chose the UiMap id order over LibRover's floor: "
                 f"{len(FLOOR_EVIDENCE)} floor(s)")
    for guide_, zone_, floor_, lr_sum, id_sum, n_ in FLOOR_EVIDENCE:
        lines.append(f"floor_evidence_idorder\t{guide_}\t{zone_}/{floor_}\tlibrover {lr_sum} yd\tid order {id_sum} yd"
                     f"\t{n_} kill row(s)")
    tied = [r for r in records if r.get("npc_id_marker_ambiguous")]
    tied_names = sorted({f"{r['npc_name']} (map {r.get('instance_map')})" for r in tied})
    lines.append(f"kill steps left on their own entry (same-named spawns on their map, no unique "
                 f"ScriptName/LootID marker): {len(tied)} step(s), {len(tied_names)} distinct (name, map)"
                 + (": " + ", ".join(tied_names[:20]) + (" …" if len(tied_names) > 20 else "")
                    if tied_names else ""))
    # Item 924: the leveling kill rows `resolve_unspawned_kill_ids` left on an npc this world never spawns. A row
    # whose objective a spawned creature does credit, out of reach of the 300 yd test, is named; the rest (no
    # spawned creditor at all: a creature only a script summons, or a spawn this world lacks) are counted.
    left = [r for r in records if r.get("kill_credit_unresolved")]
    by_reason = Counter(r["kill_credit_unresolved"] for r in left
                        if r["kill_credit_unresolved"] in KILL_CREDIT_COUNTED_ONLY)
    lines.append("kill rows left on an npc no map spawns, counted (reason=rows): "
                 + (", ".join(f"{k}={n}" for k, n in sorted(by_reason.items())) or "none"))
    for r in left:
        if r["kill_credit_unresolved"] not in KILL_CREDIT_COUNTED_ONLY:
            lines.append(f"kill_credit_unresolved:{r['kill_credit_unresolved']}\t{r['guide']}\t"
                         f"{r.get('quest_id')}/{r.get('objective_index')}\t{r['npc_id']}\t{r.get('npc_name') or ''}")
    left = [r for r in records if r.get("credit_giver_unresolved")]
    by_reason = Counter(r["credit_giver_unresolved"] for r in left)
    lines.append("kill rows left on a credit entry, by what is known of its giver (reason=rows): "
                 + (", ".join(f"{k}={n}" for k, n in sorted(by_reason.items())) or "none"))
    # One line per quest objective and creature: the same objective recurs in many guides.
    seen = Counter((r["credit_giver_unresolved"], r["quest_id"], r["objective_index"], r["npc_id"], r.get("npc_name") or "")
                   for r in left if r["credit_giver_unresolved"] not in ("runtime", "step_item", "creature_dies"))
    for (why, quest, index, npc, name), n in sorted(seen.items()):
        lines.append(f"credit_giver_unresolved:{why}\t{quest}/{index}\t{npc}\t{name}\t{n} row(s)")
    flagged = [r for r in records if r.get("npc_id_unspawned")]
    flag_names = sorted({f"{r['npc_name']} (map {r.get('instance_map')})" for r in flagged})
    lines.append(f"kill steps kept on an unspawned entry (flagged, not guessed): {len(flagged)} step(s), "
                 f"{len(flag_names)} distinct (name, map)"
                 + (": " + ", ".join(flag_names[:20]) + (" …" if len(flag_names) > 20 else "")
                    if flag_names else ""))
    # Item 1176: the `Use the <Ability> ability next to <NPC>` rows the world data could not bind.
    loose = [r for r in records if r.get("ability_unresolved") or r.get("ability_npc_unresolved")]
    lines.append(f"vehicle ability rows left unbound: {len(loose)} row(s)")
    for r in loose:
        lines.append(f"vehicle_ability_unresolved:{r.get('ability_unresolved') or '-'}/"
                     f"{r.get('ability_npc_unresolved') or '-'}\t{r['guide']}\t{r.get('quest_id')}/"
                     f"{r.get('objective_index')}\t{r['ability_name']}\t{r.get('ability_npc_name') or ''}")
    # Item 1069: the instance entrance / exit rows and the rows inside, as the compiler placed them.
    lines.append("instance transitions (guide | step | kind | instance map | how | map x y): "
                 f"{len(INSTANCE_TRANSITIONS)} row(s)")
    for t in INSTANCE_TRANSITIONS:
        lines.append("instance_transition:%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s" % t)
    lines += rxp_coverage_lines(records)
    text = "\n".join(lines) + "\n"
    atomic_write(out_path, text)
    return text


# the lowered line's first word -> the RestedXP lowering kind `RXP_EMITTED` counts it under
RXP_RAW_KINDS = {"accept": "accept", "turnin": "turnin", "kill": "kill", "talk": "talk", "use": "use", "cast": "cast",
                 "collect": "collect", "fpath": "fpath", "home": "home", "buy": "buy", "complete": "complete",
                 "reach": "ding", "go": "walk", "enter": "vehicle", "leave": "exitvehicle", "scenario": "scenario",
                 "arrive": "zone", "earn": "achievement", "learn": "train"}


def rxp_next_lines():
    """The `#next` links of the compiled RestedXP guides: how many name a compiled guide and, for each that does
    not, the target and why (the addon resolves a link by an exact group and name, so a renamed or misspelt target
    is dead in the addon as well)."""
    links = list(RXP_NEXT_LOG)
    if not links:
        return []
    by_name = defaultdict(list)
    for key in RXP_NEXT_KEYS:
        by_name[key.rsplit("\\", 1)[-1].strip()].append(key.rsplit("\\", 1)[0])
    bad = [(g, t) for g, t, ok in links if not ok]
    out = ["rxp #next: %d link(s); %d name a compiled guide, %d do not"
           % (len(links), len(links) - len(bad), len(bad))]
    why = Counter()
    for guide, target in sorted(set(bad)):
        group, _, name = target.rpartition("\\")
        elsewhere = sorted(g for g in by_name.get(name.strip(), ()) if g != group)
        reason = ("the guide of that name is in group %s, the addon looks the name up in group %s only"
                  % (", ".join(elsewhere), group) if elsewhere else
                  "no compiled guide has that name in any group (a renamed or misspelt target)")
        why["named group" if elsewhere else "no such name"] += 1
        out.append("rxp_next_unresolved\t%s\t%s\t%s" % (guide, target, reason))
    out.append("rxp #next unresolved by reason: " + ", ".join("%s=%d" % kv for kv in sorted(why.items())))
    return out


def rxp_coverage_lines(records):
    """The RestedXP section of coverage.txt: per RXP command, what became a row and what was dropped and why;
    the lowered lines against the rows that survived the step-unit binding; the located and id shares."""
    rxp = [r for r in records if r.get("source") == "rxp"]
    if not rxp and not RXP_COVERAGE:
        return []
    out = ["", "== RestedXP (source rxp) =="]
    g = RXP_GUIDE_STATS
    out.append("guides compiled: %d (%d steps after #include expansion); duplicate keys skipped: %d; without steps: %d"
               % (g["guides"], g["steps"], g["guides_duplicate_key"], g["guides_without_steps"]))
    out.append("steps hidden by the new-account rule: disabled=%d xprate=%d veteran=%d; #include expansions=%d, label "
               "ranges not found=%d; #completewith unresolved=%d, steps covered by a sticky window=%d"
               % (g["steps_hidden_disabled"], g["steps_hidden_xprate"], g["steps_hidden_veteran"],
                  g["includes_expanded"], g["include_label_missing"], g["completewith_unresolved"],
                  g["sticky_window_steps"]))
    out.append("#include targets with no definition: %d use(s) of %d name(s)"
               % (sum(RXP_INCLUDE_MISSING.values()), len(RXP_INCLUDE_MISSING)))
    per = defaultdict(Counter)
    for (name, outcome), n in RXP_COVERAGE.items():
        per[name][outcome] += n
    out.append("rxp_command\tcommand\toccurrences\tmapped\tdropped\tignored")
    for name in sorted(per, key=lambda k: (-sum(per[k].values()), k)):
        c = per[name]
        mapped = sum(n for o, n in c.items() if o.startswith(("row", "condition", "step")))
        dropped = sum(n for o, n in c.items() if o.startswith("dropped"))
        ignored = sum(n for o, n in c.items() if o.startswith("ignored"))
        out.append("rxp_command\t%s\t%d\t%d\t%d\t%d" % (name, sum(c.values()), mapped, dropped, ignored))
        for outcome, n in sorted(c.items(), key=lambda kv: (-kv[1], kv[0])):
            out.append("rxp_outcome\t%s\t%s\t%d" % (name, outcome, n))
    kept = Counter()
    for r in rxp:
        kind = RXP_RAW_KINDS.get((r["raw"].split(None, 1) or [""])[0].lower())
        if kind and not r.get("rxp_added"):
            kept[kind] += 1
    out.append("rxp_rows\tkind\tlowered\tkept\tfolded_into_a_bound_row_or_dropped")
    for kind in sorted(set(RXP_EMITTED) | set(kept)):
        out.append("rxp_rows\t%s\t%d\t%d\t%d" % (kind, RXP_EMITTED[kind], kept[kind], RXP_EMITTED[kind] - kept[kind]))
    out.append("rxp rows added for a further objective of their step: %d" % sum(1 for r in rxp if r.get("rxp_added")))
    out.append("rxp rows by action: " + ", ".join("%s=%d" % kv for kv in sorted(Counter(r["action"] for r in rxp).items())))
    placed = sum(1 for r in rxp if r.get("loc_source") not in (None, "unresolved"))
    targets = [r for r in rxp if r["action"] in ("kill", "talk")]
    quest_rows = [r for r in rxp if r["action"] in ("accept", "turnin")]
    rows, ms = rxp_map_rows(records)
    out.append("rxp bot_guide_map rows: %d = starters %d (%d races, %d guides, chain hops %d) + bands %d; "
               "skipped #internal=%d #disabled=%d #veteran=%d, band rows left to the race rows (#defaultfor)=%d"
               % (len(rows), ms["starter_rows"], ms["starter_races"], ms["starter_guides"], ms["starter_chain_hops"],
                  ms["band_rows"], ms["skipped_internal"], ms["skipped_disabled"], ms["skipped_veteran"],
                  ms["skipped_defaultfor"]))
    starters = defaultdict(list)
    for race, cls, faction, lo, hi, guide, prio in rows:
        if prio == RXP_STARTER_PRIORITY:
            starters[(race, faction, lo, hi, guide)].append(cls)
    for (race, faction, lo, hi, guide), classes in sorted(starters.items()):
        out.append("rxp starter row\trace %d\tfaction %d\tlevels %d-%d\t%s\tclasses %s"
                   % (race, faction, lo, hi, guide, ",".join(str(c) for c in classes)))
    out += rxp_next_lines()
    out.append("rxp hunt points: %d step(s) attach path points to %d row(s)"
               % (g["hunt_points_steps"], g["hunt_points_rows"]))
    out.append("rxp rows: %d; with a world position %d; kill/talk rows %d, with npc_id %d; accept/turnin rows %d"
               % (len(rxp), placed, len(targets), sum(1 for r in targets if r.get("npc_id")), len(quest_rows)))
    return out


# ---------------------------------------------------------------------------

def main():
    ap = parser(__doc__)
    ap.add_argument("--client", default=str(repo_root() / "client" / "_retail_"),
                    help="path to the _retail_ client dir containing Interface/AddOns")
    ap.add_argument("--out", default=str(repo_root() / "build" / "guide-routes"),
                    help="output directory (git-ignored)")
    ap.add_argument("--coverage", action="store_true",
                    help="cross-check quest/NPC ids against the world DB")
    ap.add_argument("--db", default=tcsnapshot.MYSQL_CMD,
                    help="mysql command prefix of the world DB (default: tc-probe's snapshot); given on the "
                         "command line it also runs the world passes: location fallback, respawn, scripted "
                         "events and tc-probe's checks (event gates, dead targets, phase findings)")
    ap.add_argument("--sql", action="store_true", help="also emit routes.sql")
    ap.add_argument("--item-count-column", action="store_true",
                    help="routes.sql also writes bot_guide_step.item_count (item 1021; needs the column's migration)")
    ap.add_argument("--world-z-column", action="store_true",
                    help="routes.sql also writes bot_guide_step.world_z, the height of the row's point (needs the column: "
                         "world_z FLOAT DEFAULT NULL)")
    ap.add_argument("--mmaps", help="navmesh directory world_z is read from (default: mmaps beside --dbc's parent)")
    ap.add_argument("--pet-action-column", action="store_true",
                    help="routes.sql also writes bot_guide_step.pet_action (item 934; needs the column's migration)")
    ap.add_argument("--gossip-option-column", action="store_true",
                    help="routes.sql also writes bot_guide_step.gossip_option_id (item 761; needs the column's migration)")
    ap.add_argument("--gossip-option-text-column", action="store_true",
                    help="routes.sql also writes bot_guide_step.gossip_option_text (item 1167; needs the column's migration)")
    ap.add_argument("--npc-ids-column", action="store_true",
                    help="routes.sql also writes bot_guide_step.npc_ids (needs the column's migration; default off)")
    ap.add_argument("--kind", choices=("leveling", "dungeons", "routes", "all"), default="leveling",
                    help="leveling = only leveling routes (default); dungeons = only the "
                         "`Dungeon Guides\\...` bodies (every guide file is scanned for them, "
                         "because they live in per-expansion files, not in a `Dungeons`-only "
                         "one); routes = the guides the bot runtime consumes - the leveling "
                         "routes and every dungeon body - which is what import-routes.sh "
                         "imports; all = every guide file, parsed the way its kind needs")
    ap.add_argument("--dbc", default=str(repo_root() / "data" / "dbc" / "enUS"),
                    help="client DB2 directory, read through dev-tools/wowdb2 for the dungeon "
                         "guides' UiMap floors and their world coordinates")
    ap.add_argument("--source", choices=("zygor", "rxp", "all"), default="zygor",
                    help="which addon to compile: zygor (default), rxp (the RXPReloaded guides, lowered to "
                         "the same records and the same verb set) or all; routes.sql empties every "
                         "non-native bot_guide_step row, so import --source all to keep both")
    ap.add_argument("--limit", type=int, default=0, help="limit guides parsed (debug)")
    ap.add_argument("--allow-unresolved", action="store_true",
                    help="keep going when a leveling step's zone/floor resolves to no UiMap: those "
                         "rows are emitted unlocated with loc_source='unresolved' (default: list "
                         "them per guide and exit non-zero)")
    ap.add_argument("--check-report", action="store_true",
                    help="cross-check the converted positions against the world DB's spawns "
                         "(SELECT-only through --db) and print/write the report")
    ap.add_argument("--scripted-events-report", action="store_true",
                    help="item 799: find the steps whose quest credit is a scripted event (a trigger to start, a "
                         "scene to hold through), carry event_trigger/event_hold_ms/event_hold_src/event_end on "
                         "their routes.jsonl records and write <out>/scripted-events.txt (SELECT-only through "
                         "--db; reads the DB2s and the C++ scripts under --tc-src)")
    ap.add_argument("--tc-src", default=tc_src_default(),
                    help="TrinityCore src dir the scripted-event hold times are read from (default: the main "
                         "checkout's trinitycore/src, found through git so a worktree works)")
    args = ap.parse_args()
    global WORLD_DBC
    WORLD_DBC = args.dbc
    NATIVE_DUNGEON_MAPS.clear()
    NATIVE_DUNGEON_MAPS.update(native_dungeon_maps())
    # Item 508: the location fallback queries the world DB only when --db was given on the command line.
    args.db_given = any(a == "--db" or a.startswith("--db=") for a in sys.argv[1:])

    addons = os.path.join(args.client, "Interface", "AddOns")
    # `dungeons` has to scan *every* guide file: the dungeon bodies live in the
    # per-expansion files (`ZygorDungeonAllianceMOP.lua` carries the Classic
    # dungeons, `ZygorDungeonCommonTWW.lua` the War Within ones), not in a
    # file-per-dungeon layout.
    leveling_zygor_dirs = [
        os.path.join(addons, "ZygorGuidesViewer", "Guides-Retail", "Leveling"),
    ]
    # Item 486: the first max-level kind (daily). A max-level bot's `Daily Guides\...`
    # routes join the runtime corpus; the other Zygor categories are item 604.
    maxlevel_zygor_dirs = [
        os.path.join(addons, "ZygorGuidesViewer", "Guides-Retail", "Dailies"),
    ]
    all_zygor_dir = os.path.join(addons, "ZygorGuidesViewer", "Guides-Retail")

    # `(directory, parse its non-dungeon guides)` - a directory is scanned for
    # dungeon bodies in every kind but `leveling`, because the dungeon bodies live
    # in the per-expansion files (`ZygorDungeonAllianceMOP.lua` carries the
    # Classic dungeons, `ZygorDungeonCommonTWW.lua` the War Within ones), not in
    # a file-per-dungeon layout.
    if args.kind == "leveling":
        zygor_scan = [(d, True) for d in leveling_zygor_dirs]
    elif args.kind == "dungeons":
        zygor_scan = [(all_zygor_dir, False)]
    elif args.kind == "routes":
        # The bot runtime's own corpus: the leveling routes it has always had,
        # the max-level daily routes, plus every dungeon body.
        zygor_scan = ([(d, True) for d in leveling_zygor_dirs + maxlevel_zygor_dirs]
                      + [(all_zygor_dir, False)])
    else:
        zygor_scan = [(all_zygor_dir, True)]

    dungeon_enabled = args.kind in ("dungeons", "routes", "all")

    def skip(path, parse_leveling):
        """A `*Trial.lua` file is the trial-account copy of a leveling route: it
        was always skipped for leveling routes, and stays skipped there (the
        dungeon half is deduplicated against the full files instead)."""
        return parse_leveling and os.path.basename(path).endswith("Trial.lua")

    os.makedirs(args.out, exist_ok=True)
    records = []
    guide_count = 0
    dungeon_guides = {}
    stats = Counter()
    # The item-252 rule's blast radius: what each pattern removed (module-level so
    # `finish()` can print the wording table).
    TIP_DROPS.clear()
    JUMP_UNRESOLVED.clear()
    GUIDE_COPIES_DROPPED.clear()
    PROSE_CLEARED.clear()

    # The client's UiMap floors and their world rectangles: what turns a dungeon
    # guide's `|goto Gnomeregan/2 83.90,45.50` into a point the runtime can walk
    # to. Only the dungeon half needs it.
    # Item 505: the leveling steps need it too (zone/floor -> UiMap -> world position).
    uimap_index = load_uimap_index(args.dbc)
    set_map_goto_instances(uimap_index)
    print("uimap index:", f"{len(uimap_index['by_id'])} UiMap assignment(s), "
          f"{len(uimap_index['by_name'])} named map(s)" if uimap_index
          else "unavailable (steps cannot be located, dungeon guides cannot be keyed to an instance map)")

    # Item 508 (typings): condition names (zone, faction, skill, spec ...) resolve to ids from the same tables.
    DEFAULT_TEXTS.clear()
    DEFAULT_OVER_CAP.clear()
    set_cond_resolver(None)
    resolver = load_cond_resolver(args.dbc, uimap_index, load_librover(args.client))
    set_cond_resolver(resolver)
    print("condition name resolver:", "AreaTable/Faction/SkillLine/ChrSpecialization + %d manual row(s)"
          % len(resolver.overrides) if resolver else "unavailable (name tests stay unparsed)")

    def add(recs):
        nonlocal guide_count
        if recs:
            records.extend(recs)
            guide_count += 1

    # A dungeon guide is registered once per faction file with an identical
    # body, so the second copy is dropped here (the runtime loads every
    # `Both`-faction row of a key, so keeping both would double every step).
    dungeon_seen = set()

    # The world-data answers the two dungeon resolvers need, kept across guides:
    # a name that is ambiguous in one dungeon carries the same entries in the
    # next, and the spawn and encounter-marker queries are the expensive ones.
    npc_cache = {"names": {}, "spawns": {}, "encounter": {}}
    dungeon_librover = load_librover(args.client) if args.source != "rxp" else None
    dungeon_zone_overrides = load_zone_overrides()

    def add_dungeon(recs, guide_row, register=True):
        nonlocal guide_count
        if guide_row:
            # Zygor's `Defeat <name> |scenariogoal <id>` outcome lines carry no
            # `##<entry>`: fill the entry from the world data *before* the dedup
            # below (which keys on it), so a boss's id-less twin collapses into
            # its id-bearing row and the kill step is kill-gated by its death
            # instead of retired by the arrive-hold. A guide's second faction
            # copy needs it as much as the first.
            resolve_dungeon_npc_ids(recs, guide_row["instance_map"], args.db, stats, npc_cache)
            # Then the rows that carry an entry this world does not spawn at all:
            # a phantom `##<entry>` makes the step un-killable just as a NULL one
            # does. Both run before the dedup below, which keys on `npc_id`.
            resolve_dungeon_kill_ids(recs, guide_row["instance_map"], args.db, stats, npc_cache)
            # Item 1219: the floor each `Zone/N` means, from the kill rows' spawns; a floor that changes
            # moves its rows, so the id fills (which read the row's point) run again.
            if choose_dungeon_floors(recs, guide_row["instance_map"], npc_cache, stats):
                resolve_dungeon_npc_ids(recs, guide_row["instance_map"], args.db, stats, npc_cache)
                resolve_dungeon_kill_ids(recs, guide_row["instance_map"], args.db, stats, npc_cache)
        else:
            choose_dungeon_floors(recs, None, npc_cache, stats)
        if guide_row and register:
            dungeon_guides[(guide_row["instance_map"], guide_row["source"], guide_row["guide"])] = guide_row
        kept = []
        for rec in recs:
            key = (rec["guide"], rec.get("faction"), rec["order"], rec["action"], rec.get("npc_id"),
                   rec.get("world_x"), rec.get("world_y"), rec.get("role"), rec.get("tip"))
            if key in dungeon_seen:
                stats["dungeon_duplicate_steps"] += 1
                continue
            dungeon_seen.add(key)
            kept.append(rec)
        if kept:
            records.extend(kept)
            guide_count += 1

    # RestedXP: the RXPReloaded guides, lowered to the text the Zygor leveling parser reads (it has no dungeon bodies).
    RXP_COVERAGE.clear()
    RXP_EMITTED.clear()
    RXP_GUIDE_STATS.clear()
    RXP_INCLUDE_MISSING.clear()
    RXP_MAP_META.clear()
    RXP_NEXT_LOG.clear()
    RXP_NEXT_KEYS.clear()
    RXP_STICKY_METAS.clear()
    if args.source in ("rxp", "all") and args.kind != "dungeons":
        rxp_guides, rxp_index = rxp_all_guides(args.client)
        if not rxp_guides:
            # routes.sql deletes every imported row of both sources, so a compile without them would drop them all
            sys.exit("no RestedXP guide found under %s (addon folder '%s'); compile with --source zygor to leave them out"
                     % (os.path.join(args.client, *RXP_ADDONS_DIR), RXP_ADDON_NAME))
        RXP_NEXT_KEYS.update(g["key"] for g in rxp_guides if g["steps"])
        rxp_seen = set()
        for rxp_guide in rxp_guides:
            if rxp_guide["key"] in rxp_seen:
                RXP_GUIDE_STATS["guides_duplicate_key"] += 1      # the loader keeps the first registration
                continue
            rxp_seen.add(rxp_guide["key"])
            if not rxp_guide["steps"]:
                RXP_GUIDE_STATS["guides_without_steps"] += 1
                continue
            if rxp_guide["class"]:
                GUIDE_META_CLASS[rxp_guide["key"]] = rxp_guide["class"]
            RXP_MAP_META[rxp_guide["key"]] = {
                "group": rxp_guide["group"], "subgroup": rxp_guide["subgroup"], "faction": rxp_guide["faction"],
                "defaultfor": rxp_guide["fields"].get("defaultfor", []), "next": rxp_guide["fields"].get("next", []),
                "flags": {f for f in ("disabled", "internal", "veteran") if f in rxp_guide["fields"]}}
            rxp_rec, rxp_body, rxp_origins, rxp_metas = rxp_compile_guide(rxp_guide, rxp_index)
            rxp_recs = parse_zygor_steps(rxp_rec, rxp_body, None, stats, rxp_origins)
            rxp_finish_guide(rxp_recs, rxp_metas)
            RXP_STICKY_METAS[rxp_guide["key"]] = rxp_metas
            RXP_GUIDE_STATS["guides"] += 1
            RXP_GUIDE_STATS["steps"] += len(rxp_metas)
            add(rxp_recs)
            if args.limit and guide_count >= args.limit:
                return finish(args, records, guide_count, stats, uimap_index=uimap_index)

    # Zygor
    if args.source in ("zygor", "all"):
        # Which of Zygor's `click <name>##<id>` object ids the world still has.
        go_index = load_gameobject_index(args.db)
        print("gameobject index:",
              f"{len(go_index[0])} entries" if go_index else "unavailable (ids carried unchecked)")
        # Which chests' loot holds which items: a chest click a block's `collect` line names stays unbound.
        chest_loot = load_chest_loot(args.db) if go_index else None
        print("chest loot index:", f"{len(chest_loot)} chests" if chest_loot else "unavailable (chest clicks stay bound)")
        # Item 1089: the creatures a `clicknpc` line boards (VehicleId / npc_spellclick_spells).
        vehicle_npcs = load_vehicle_npcs(args.db, args.dbc)
        print("vehicle npcs:", f"{len(vehicle_npcs)} creatures" if vehicle_npcs is not None else "unavailable (clicknpc boards by block text only)")
        # Item 901: a collect line naming its objective's item under a wrong id takes the objective's item.
        collect_fix = load_collect_item_fix(args.db, args.dbc)
        print("collect item check:", f"{len(collect_fix[0])} quests' objectives, {len(collect_fix[1])} item names"
              if collect_fix else "unavailable (collect item ids carried unchecked)")
        seen_paths = set()
        # Item 777: the `#include` bodies a leveling route expands before it is parsed.
        includes = load_zygor_includes(all_zygor_dir)
        print("zygor includes:", ", ".join(f"{k or 'any'}={len(v)}" for k, v in sorted(
            includes.items(), key=lambda kv: kv[0] or "")))
        # A leveling title's registrations, in file order, resolved to one route per faction after the scan
        # (`resolve_zygor_copies`): the same title is registered by both factions' files, by a common file
        # beside them, or more than once in one file as race/class variants.
        leveling_copies = {}
        dungeon_copies = {}      # item 1162: dungeon title -> [(guide, body)], one per faction file, in scan order
        load_rank = zygor_load_order(all_zygor_dir)
        for d, parse_leveling in zygor_scan:
            for path in sorted(glob.glob(os.path.join(d, "**", "*.lua"), recursive=True),
                               key=lambda p: (load_rank.get(os.path.basename(p), len(load_rank)), p)):
                if path in seen_paths or skip(path, parse_leveling):
                    continue
                seen_paths.add(path)
                for guide, body in parse_zygor_file(path):
                    is_dungeon = guide["guide"].startswith(DUNGEON_PREFIX)
                    if is_dungeon and dungeon_enabled:
                        # A dungeon title is registered by both factions' files (and their trial
                        # copies). The first copy of each faction file is kept; compiled after the
                        # scan, where the two are compared (`dungeon_copy_plan`).
                        copies = dungeon_copies.setdefault(guide["guide"], [])
                        if any(g.get("file_faction") == guide.get("file_faction") for g, _b in copies):
                            GUIDE_COPIES_DROPPED.append((guide["guide"], guide["faction"], guide.get("file"),
                                                         "a later dungeon copy"))
                            stats["dungeon_copy_dropped"] += 1
                            continue
                        copies.append((guide, body))
                    elif parse_leveling and (not is_dungeon or args.kind == "leveling"):
                        # A leveling route - and, under `--kind leveling`, a
                        # dungeon body found in a leveling file keeps the meaning
                        # it had before the dungeon parser existed.
                        leveling_copies.setdefault(guide["guide"], []).append((guide, body))
                    if args.limit and guide_count >= args.limit:
                        return finish(args, records, guide_count, stats, dungeon_guides, uimap_index)
        # A dungeon body is parsed by the dungeon parser: the floors, the role-tagged tactics and the
        # instance map are exactly what the leveling parser drops.
        second_dungeon_copies = []
        skipped_native = []
        for title, copies in dungeon_copies.items():
            plan = dungeon_copy_plan(copies, stats)
            recs, guide_row = parse_zygor_dungeon_steps(plan[0][0], plan[0][1], uimap_index, go_index, stats,
                                                       dungeon_librover, dungeon_zone_overrides)
            if guide_row and guide_row["instance_map"] in NATIVE_DUNGEON_MAPS:
                # Item 1231: the native guide replaces this one; no step, key, path or route row of the map.
                skipped_native.append((title, guide_row["instance_map"]))
                continue
            if len(plan) > 1 and guide_row:
                guide_row["faction"] = "Both"       # one bot_dungeon_guide row (its key has no faction)
            add_dungeon(recs, guide_row)
            second_dungeon_copies.extend(plan[1:])
            if args.limit and guide_count >= args.limit:
                return finish(args, records, guide_count, stats, dungeon_guides, uimap_index)
        for title, native_map in skipped_native:
            print(f"native dungeon guide: skipped the Zygor guide {title} (map {native_map}, "
                  f"dungeon_guides/{NATIVE_DUNGEON_MAPS[native_map]})")
        print(f"native dungeon guides: {len(NATIVE_DUNGEON_MAPS)} map(s) "
              f"({', '.join(str(m) for m in sorted(NATIVE_DUNGEON_MAPS)) or 'none'}); "
              f"{len(skipped_native)} Zygor dungeon guide(s) skipped")
        for copies in leveling_copies.values():
            for guide, body in resolve_zygor_copies(copies, stats):
                lines, origins = expand_zygor_includes(body, includes, guide.get("file_faction"), stats)
                add(parse_zygor_steps(guide, "\n".join(lines), go_index, stats, origins, chest_loot, collect_fix,
                                      vehicle_npcs))
                if args.limit and guide_count >= args.limit:
                    return finish(args, records, guide_count, stats, dungeon_guides, uimap_index)
        # Item 1162: the faction copies that differ are compiled last, so every other row keeps its id.
        for guide, body in second_dungeon_copies:
            recs, guide_row = parse_zygor_dungeon_steps(guide, body, uimap_index, go_index, stats,
                                                       dungeon_librover, dungeon_zone_overrides)
            if guide_row and guide_row["instance_map"] in NATIVE_DUNGEON_MAPS:
                continue
            for rec in recs:
                rec["second_faction_copy"] = True
            add_dungeon(recs, guide_row, register=False)

    return finish(args, records, guide_count, stats, dungeon_guides, uimap_index)


# ---------------------------------------------------------------------------
# Roadmap item 250: the CLASS a compiled guide is locked to, if any.
#
# The live table was populated by hand when the item shipped
# (`trinitycore/sql/updates/characters/bots/bots_2_data_bot_guide_class.sql`); this is the same rule at compile time, so a new guide no longer needs its class derived by
# hand and `import-routes.sh` stops silently dropping the fact. Three markers, in this order:
#
#   key-segment - a path segment of the guide key is exactly a class name
#                 (`Leveling Guides\Legion (10-70)\Warlock\...`); Zygor files a class-only guide in a
#                 folder named after the class, and no non-class guide has such a segment.
#   meta        - the guide's own RegisterGuide metadata gates it on a class
#                 (`condition_valid=function() return raceclass('DeathKnight') end`), positive form only
#                 (`not raceclass('X')` means "everyone else", which is not a class signal) and only when
#                 it names a class - `raceclass('Human')` is the starter rows' business.
#   steps       - every `|only if` condition on the guide's own step blocks names the same class and at
#                 least half of its blocks carry one (`Rogue Pickipocketing Quest Line`: 21 of 22).
#
# A guide none of the three names keeps NO row and stays available to every class. That is deliberate: the
# key text alone is not a class signal - `...\Garrisons\...\Mage Tower`, `...\The Warlock`,
# `...\Follower Shadow Hunter Rala` and `...\The Crimson Rogue` only mention a class, and
# `...\Non-Evoker Dracthyr Starter` inverts it.
CLASS_IDS = {
    "Warrior": 1, "Paladin": 2, "Hunter": 3, "Rogue": 4, "Priest": 5, "DeathKnight": 6,
    "Shaman": 7, "Mage": 8, "Warlock": 9, "Monk": 10, "Druid": 11, "DemonHunter": 12, "Evoker": 13,
}
RACE_NAMES = {
    "Human", "Orc", "Dwarf", "NightElf", "Undead", "Tauren", "Gnome", "Troll", "BloodElf", "Draenei",
    "Worgen", "Goblin", "Pandaren", "VoidElf", "LightforgedDraenei", "Nightborne", "HighmountainTauren",
    "MagharOrc", "ZandalariTroll", "KulTiran", "DarkIronDwarf", "Mechagnome", "Dracthyr", "Earthen",
}
# Item 743: `condition_valid=function() return <expr> end,` of a guide header.
ZYP_META_VALID_RE = re.compile(r"\bcondition_valid\s*=\s*function\s*\(\s*\)\s*(.*?)\bend\s*,", re.S)
GUIDE_META_VALID = {}   # guide key -> its `condition_valid` text
GUIDE_META_VALID_BY_FILE = {}   # guide key -> {file faction guard or None: `condition_valid` text or None}
ZYP_RETURN_EXPR_RE = re.compile(r"^return\s+(.*)$", re.S)


def meta_valid_text(by_faction):
    """One `condition_valid` text for a guide title from its per-file-faction texts.

    A file guarded by `UnitFactionGroup` registers its copy for that faction only, so the title is
    valid for a bot when its own faction's copy is: `return (alliance and (A)) or (horde and (B))`.
    A copy with no `condition_valid` is always valid for its faction. One copy, a copy with no faction
    guard, or a text that is not a single `return <expr>` keeps the first copy's text."""
    texts = list(by_faction.values())
    if len(by_faction) == 1 or None in by_faction or len(set(texts)) == 1:
        return texts[0]
    alts = []
    for faction, text in sorted(by_faction.items()):
        if text is None:
            alts.append(faction.lower())
            continue
        m = ZYP_RETURN_EXPR_RE.match(text)
        if not m or "return" in m.group(1):
            return texts[0]
        alts.append("(%s and (%s))" % (faction.lower(), m.group(1).strip()))
    return "return " + " or ".join(alts)
GUIDE_META_CLASS = {}   # guide key -> the class its own `condition_valid` names (the `meta` marker)
# The key's folders use the DISPLAY spelling (`...\Death Knight\...`) while `raceclass()` uses the token
# (`DeathKnight`), so the segment test compares without spaces. That was four of the five oracle misses.
CLASS_BY_SEGMENT = {name.replace(" ", ""): cid for name, cid in CLASS_IDS.items()}
# The `steps` marker, collected where the blocks are BUILT rather than from `records`: the record loop below
# only keeps lines with a known verb, so a bare `|only if Rogue` never reaches a record and three of the five
# oracle misses came from exactly that.
GUIDE_STEP_BLOCKS = {}   # (source, guide) -> {step order: {class names on that block's lines}}
GUIDE_STEP_TOTAL = {}    # (source, guide) -> the guide's block count
ZYP_ONLY_IF_RE = re.compile(r"\|only if\s+([A-Za-z]+)")
# Item 895: the bare race/class form `|only Gnome, Rogue` (no `if`; Parser.lua:2351, `params:match("^if%s+")` fails).
ZYP_BARE_ONLY_RE = re.compile(r"(?:^|\|)\s*only\s+(?!if\s)([^|]*)")
ZYP_TIP_LINE_RE = re.compile(r"^\|?\s*tip\b")
CLASS_NAME_BY_UPPER = {name.upper(): name for name in CLASS_IDS}


def step_class_words(line):
    """The class names a line locks its step block to: `|only if <Class>` (first word, as always) and a bare
    `|only <Class>[, <Class>...]` whose entries are all one class word (a race, faction, pair or negation locks no
    class). A bare `|only` on a `|tip` line is not counted: the addon drops only the tip for the other classes."""
    out = [c for c in ZYP_ONLY_IF_RE.findall(line) if c in CLASS_IDS]
    if not ZYP_TIP_LINE_RE.match(line):
        for text in ZYP_BARE_ONLY_RE.findall(line):
            names = {CLASS_NAME_BY_UPPER.get(e.upper()) for e in re.split(r"\s*,\s*", text.strip())}
            if len(names) == 1 and None not in names:
                out.append(names.pop())
    return out


ZYP_RACECLASS_POS_RE = re.compile(r"(?<!not )raceclass\(\s*'([A-Za-z]+)'\s*\)")


def derive_guide_classes(records):
    """[(guide, class_id, marker)] for every guide the three markers lock to a class."""
    keys = {(r["source"], r["guide"]) for r in records} | set(GUIDE_STEP_BLOCKS)
    rows = {}
    for key in keys:
        _source, guide = key
        cls, marker = None, None
        for seg in guide.split("\\"):
            cid = CLASS_BY_SEGMENT.get(seg.replace(" ", ""))
            if cid:
                cls, marker = cid, "key-segment"
                break
        if not cls and GUIDE_META_CLASS.get(guide):
            cls, marker = CLASS_IDS[GUIDE_META_CLASS[guide]], "meta"
        if not cls:
            per_block = GUIDE_STEP_BLOCKS.get(key) or {}
            total = GUIDE_STEP_TOTAL.get(key, 0)
            named = {next(iter(v)) for v in per_block.values() if len(v) == 1}
            if total > 0 and len(named) == 1 and len(per_block) * 2 >= total:
                cls, marker = CLASS_IDS[next(iter(named))], "steps"
        if cls:
            rows[key] = (cls, marker)
    return [(guide, cls, marker) for (_source, guide), (cls, marker) in sorted(rows.items())]



# ---------------------------------------------------------------------------
# Roadmap item 49: the authored instance route skeleton (`bot_instance_route`).
#
# The compiled guide gives a run a boss order and the points its own blocks name.
# A run that has walked them all - or a map with no compiled guide at all - had
# nothing left but a 60 yd search around the party and froze. This is the fallback
# the runtime walks instead: one ordered waypoint list per instance map, emitted
# here from the guide's own positioned steps, each named boss's spawn on the map
# (`world.creature`) and the map's entrance (`world_safe_locs`), so the rows leave
# the licensed guide and enter the table the run reads
# (`trinitycore/sql/updates/characters/bots/bots_1_schema_bot_instance_route.sql`).
#
# `source` is that DDL's own vocabulary: `compiled` for the guide's own steps,
# `boss` for a boss spawn, `entrance` for the leading safe-loc anchor.
# ---------------------------------------------------------------------------

# Two points within this many yards are the same place: a guide names one spot
# twice per boss (its `kill <name>##<entry>` line and the `Defeat <name>` outcome
# line share the block's `|goto`), and a wing seam repeats the wing's last point.
INSTANCE_ROUTE_DEDUP_YARDS = 5.0
# The DDL's own default, for a point the guide gave no `|goto` tolerance for.
INSTANCE_ROUTE_DEFAULT_RADIUS = 6.0
# A compiled row takes a named creature's z only when a spawn lies within its arrive radius, at least this many yards.
INSTANCE_ROUTE_Z_MIN_YARDS = 8.0


def route_coord(v):
    """A parsed coordinate: `float(v)`, or None for a blank/NaN/inf one."""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def route_dist2(a, b):
    """Squared distance - the dedup test needs no square root."""
    dx = a[0] - b[0]
    dy = a[1] - b[1]
    return dx * dx + dy * dy


def load_safe_locs(db_cmd, maps):
    """`map -> (x, y, z)` from `world_safe_locs` (z None when blank), or None when the DB is unreachable.

    The map's entrance is the row whose `Comment` says so - the table also holds
    graveyards, teleport targets and event transfers - and the lowest ID wins when
    it holds more than one (`Gnomeregan Entrance Target` before `Gnomeregan
    Entrance 02 Target`; Gundrak's row spells it `Entrace`).
    """
    maps = sorted({int(m) for m in maps})
    if not maps:
        return {}
    listing = ",".join(str(m) for m in maps)
    sql = ("SELECT MapID, LocX, LocY, LocZ FROM world_safe_locs "
           f"WHERE MapID IN ({listing}) "
           "AND (LOWER(Comment) LIKE '%entrance%' OR LOWER(Comment) LIKE '%entrace%') "
           "ORDER BY MapID, ID;")
    try:
        out = subprocess.run(shlex.split(db_cmd) + [sql], capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    anchors = {}
    for line in out.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) not in (3, 4) or not parts[0].strip().isdigit():
            continue
        x, y = route_coord(parts[1]), route_coord(parts[2])
        if x is None or y is None:
            continue
        z = route_coord(parts[3]) if len(parts) == 4 else None
        # ORDER BY ID: the first row for a map is the lowest ID.
        anchors.setdefault(int(parts[0]), (x, y, z))
    return anchors


def route_step_entries(r):
    """The creature entries a guide step names: `npc_id` and every `npc_ids` entry."""
    out = set()
    for e in [r.get("npc_id"), *(r.get("npc_ids") or ())]:
        try:
            if e and int(e) > 0:
                out.add(int(e))
        except (TypeError, ValueError):
            pass
    return out


def route_step_z(spawns, mp, r, x, y, radius):
    """The z of the step's named creature's spawn on `mp` nearest (x, y), or None.

    Used only when that spawn lies within `max(radius, INSTANCE_ROUTE_Z_MIN_YARDS)` of (x, y) in 2D: a spawn
    farther off may stand on another floor.
    """
    best = None
    for e in route_step_entries(r):
        for s in spawns.get(e, ()):
            if s[0] != mp:
                continue
            d2 = route_dist2((s[1], s[2]), (x, y))
            if best is None or (d2, s[3]) < (best[0], best[1]):
                best = (d2, s[3])
    if best is None or best[0] > max(radius, INSTANCE_ROUTE_Z_MIN_YARDS) ** 2:
        return None
    return best[1]


def route_z_coverage(route_rows):
    """`source -> (rows with z, rows with NULL z)` and the printable coverage line."""
    cov = {}
    for row in route_rows:
        have, none = cov.get(row[7], (0, 0))
        cov[row[7]] = (have + (row[4] is not None), none + (row[4] is None))
    line = "instance route world_z: " + ", ".join(
        f"{src} {h} z / {n} NULL" for src, (h, n) in sorted(cov.items()))
    return cov, line


def build_instance_routes(records, dungeon_guides, db_cmd):
    """The `bot_instance_route` rows: `(map, ordinal, x, y, z, radius, label, source)`.

    `z` is the floor the point lies on, None when unknown: a boss row's spawn z; a compiled row's nearest spawn
    of the creature its step names, only within the row's arrive radius (at least `INSTANCE_ROUTE_Z_MIN_YARDS`)
    in 2D; the entrance's `world_safe_locs.LocZ`. The dedup keeps the z of the row it keeps.

    One list per instance map, in map order, ordinals 0-based and contiguous. A map
    several guides share - Maraudon's 349 carries three wings - keeps all of them
    in guide order, so the list is their union rather than one wing picked by
    accident, and the seam dedup folds a point the next wing repeats.

    Deterministic and cheap: two world queries in total (`world.creature` once for
    every entry the guides name, `world_safe_locs` once for every map), then one
    in-order pass per guide. A guide step's point is dropped when it lands within
    `INSTANCE_ROUTE_DEDUP_YARDS` of the point before it; a boss point is never
    dropped (the boss is what the list is for) and is skipped only when the map has
    no spawn of its entry.
    """
    if not dungeon_guides:
        return []
    guides = sorted(dungeon_guides.values(),
                    key=lambda r: (r["instance_map"], r["source"], r["guide"]))
    maps = sorted({int(g["instance_map"]) for g in guides})

    # The guide's own rows, in the guide's own order, keyed back to their guide.
    steps = defaultdict(list)
    boss_entries = set()
    step_entries = set()
    for r in records:
        if r.get("instance_map") is None:
            continue
        if r.get("second_faction_copy"):
            continue        # item 1162: a guide's second faction copy repeats the first's route points
        steps[(int(r["instance_map"]), r["source"], r["guide"])].append(r)
        # A `kill` row is the guide naming a boss (`defeat`/`slay` parse to it too).
        if r.get("action") == "kill" and r.get("npc_id"):
            boss_entries.add(int(r["npc_id"]))
        if not r.get("no_walk") and r.get("action") != "tip":
            step_entries.update(route_step_entries(r))
    spawns = world_points_z(db_cmd, "creature", boss_entries | step_entries) or {}
    anchors = load_safe_locs(db_cmd, maps) or {}

    rows = []
    for mp in maps:
        pts = []      # (x, y, z, radius, label, source) for this map
        last = None   # the previously emitted point, for the dedup

        def push(x, y, z, radius, label, source, dedup):
            nonlocal last
            if dedup and last is not None and route_dist2((x, y), last) <= INSTANCE_ROUTE_DEDUP_YARDS ** 2:
                return
            # `label` is the DDL's `VARCHAR(96) NOT NULL`; a guide line's name is
            # always shorter, but the column is not the place to find that out.
            pts.append((x, y, z, radius, (label or "")[:96], source))
            last = (x, y)

        anchor = anchors.get(mp)
        if anchor:
            push(anchor[0], anchor[1], anchor[2], INSTANCE_ROUTE_DEFAULT_RADIUS, "", "entrance", False)

        seen_boss = set()
        for g in guides:
            if int(g["instance_map"]) != mp:
                continue
            for r in steps.get((mp, g["source"], g["guide"]), ()):
                if r.get("action") == "tip" or r.get("no_walk"):
                    continue
                x, y = route_coord(r.get("world_x")), route_coord(r.get("world_y"))
                radius = route_coord(r.get("arrive_radius")) or INSTANCE_ROUTE_DEFAULT_RADIUS
                if x is not None and y is not None:
                    push(x, y, route_step_z(spawns, mp, r, x, y, radius), radius,
                         r.get("npc_name") or "", "compiled", True)
                entry, name = r.get("npc_id"), r.get("npc_name")
                if not entry or not name or int(entry) in seen_boss:
                    continue
                here = [s for s in spawns.get(int(entry), ()) if s[0] == mp]
                if not here:
                    continue
                if x is not None and y is not None:
                    # Several spawns of the same entry: the guide's own point picks.
                    here.sort(key=lambda s: (route_dist2((s[1], s[2]), (x, y)), s[1], s[2]))
                else:
                    here.sort(key=lambda s: (s[1], s[2]))
                seen_boss.add(int(entry))
                push(here[0][1], here[0][2], here[0][3], radius, name, "boss", False)

        for ordinal, (x, y, z, radius, label, source) in enumerate(pts):
            rows.append((mp, ordinal, x, y, z, radius, label, source))
    return rows


# ---------------------------------------------------------------------------
# Roadmap item 505: resolve every leveling step's place ahead of time.
#
# A Zygor `|goto <zone>/<floor> x,y` is a zone *name* and a map percentage. The server used to look
# the name up in AreaTable at runtime, which is wrong for ambiguous names and cannot convert a
# whole-map box. The compiler does it once: Zygor's own LibRover table turns `(zone, floor)` into a
# UiMapID, `UiMapAssignment` turns the UiMapID + percentage into `(map, world x, world y)`, and the
# runtime reads the answer. `loc_source` says how a row got its place:
#
#   zone        LibRover (exact key, or the key with one lone trailing capital stripped)
#   manual      a row of zone-map-overrides.tsv
#   inherited   no point of its own; the located row of the SAME step's point
#   unresolved  a point whose zone/floor nothing resolved (only with --allow-unresolved)
#   npc         a spawn of the row's npc, or of the quest's giver/ender (the location fallback below)
#   poi         the centroid of the quest's POI blob (the location fallback below)
#   stand       no point: the bot acts where it stands (the location fallback below); also an accept row
#               whose quest givers are summons only (no spawn of any creature starter, no gameobject starter)
#
# NULL loc_source = a row with no point of its own in a step that has none at all.
# ---------------------------------------------------------------------------

# `["Zone"] = {[0]=1, [1]=2, },` - also `['Zone']`, a trailing `-- comment`, and the one
# `default=10` field (`Dalaran L`) that names the floor a goto without one means.
LIBROVER_ZONE_RE = re.compile(r"""^\s*\[(["'])(.+?)\1\]\s*=\s*\{(.*)\}\s*,?\s*(?:--.*)?$""")
LIBROVER_PAIR_RE = re.compile(r"\[(\d+)\]\s*=\s*(\d+)|\bdefault\s*=\s*(\d+)")
LIBROVER_REL = os.path.join("Interface", "AddOns", "ZygorGuidesViewer", "Libs-Retail",
                            "LibRover-1.0", "data.lua")
ZONE_OVERRIDES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "zone-map-overrides.tsv")
LONE_CAPITAL_RE = re.compile(r"^(.*\S) [A-Z]$")


def parse_librover_line(line):
    """`(zone, {floor: UiMapID})` for a `["Zone"] = {[0]=1, [1]=2, },` line, else None.

    The file holds other tables of different shapes; a line counts only when its body is
    nothing but `[n]=digits` pairs.
    """
    m = LIBROVER_ZONE_RE.match(line)
    if not m:
        return None
    body = m.group(3)
    found = list(LIBROVER_PAIR_RE.finditer(body))
    if not found or LIBROVER_PAIR_RE.sub("", body).replace(",", "").strip():
        return None
    floors = {int(f.group(1)): int(f.group(2)) for f in found if f.group(1) is not None}
    if not floors:
        return None
    for f in found:
        if f.group(3) is not None:
            floors["default"] = int(f.group(3))
    return m.group(2), floors


def parse_librover(lines):
    """`{zone: {floor: UiMapID}}`; the first line of a repeated zone wins."""
    zones = {}
    for line in lines:
        got = parse_librover_line(line)
        if got:
            zones.setdefault(got[0], got[1])
    return zones


def load_librover(client_dir):
    """The client's LibRover zone table, or None when the file is not there."""
    path = os.path.join(client_dir, LIBROVER_REL)
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return parse_librover(fh)
    except OSError:
        return None


def load_zone_overrides(path=ZONE_OVERRIDES_FILE):
    """`[(guide_glob, zone, floor|None, uimap_id, reason)]` from the manual file (floor `*` = None)."""
    rows = []
    try:
        fh = open(path, encoding="utf-8")
    except OSError:
        return rows
    with fh:
        for n, line in enumerate(fh, 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            cols = line.rstrip("\n").split("\t")
            if len(cols) < 4:
                raise SystemExit(f"{path}:{n}: want guide_glob<TAB>zone<TAB>floor<TAB>uimap_id<TAB>reason")
            floor = None if cols[2].strip() == "*" else int(cols[2])
            rows.append((cols[0].strip(), cols[1].strip(), floor, int(cols[3]),
                         cols[4].strip() if len(cols) > 4 else ""))
    return rows


KILL_OVERRIDES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kill-id-overrides.tsv")


def load_kill_overrides(path=KILL_OVERRIDES_FILE):
    """`[(guide_glob, quest, objective, zygor_npc, our_npc, reason)]`: the hand-checked lines; `#` lines are comments."""
    rows = []
    try:
        fh = open(path, encoding="utf-8")
    except OSError:
        return rows
    with fh:
        for n, line in enumerate(fh, 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            cols = line.rstrip("\n").split("\t")
            if len(cols) < 5:
                raise SystemExit(f"{path}:{n}: want guide_glob<TAB>quest<TAB>objective<TAB>zygor_npc<TAB>our_npc<TAB>reason")
            rows.append((cols[0].strip(), int(cols[1]), int(cols[2]), int(cols[3]), int(cols[4]),
                         cols[5].strip() if len(cols) > 5 else ""))
    return rows


def apply_kill_overrides(records, overrides):
    """Repoint kill/mob rows by the override lines; keep the old id as `npc_id_zygor`.

    A line rewrites one row: the next matching row no line has rewritten yet (a step compiled to two rows
    takes two lines). A row matches on guide glob, quest, objective index and the Zygor npc.
    -> (rewritten row count, the lines that rewrote no row).
    """
    used = set()
    done = 0
    for r in records:
        if r.get("action") not in ("kill", "mob") or not r.get("npc_id") or r.get("quest_id") is None:
            continue
        for i, (glob_, quest, obj, zygor, ours, _why) in enumerate(overrides):
            if (i not in used and r["quest_id"] == quest and r.get("objective_index") == obj
                    and r["npc_id"] == zygor and fnmatch.fnmatchcase(r["guide"], glob_)):
                r["npc_id_zygor"] = zygor
                repoint_first_id(r, ours)
                used.add(i)
                done += 1
                break
    return done, [o for i, o in enumerate(overrides) if i not in used]


def report_kill_overrides(records):
    overrides = load_kill_overrides()
    done, stale = apply_kill_overrides(records, overrides)
    print(f"kill ids repointed by kill-id-overrides.tsv: {done}")
    for row in stale:
        print("STALE kill-id override (matched no step): " + "\t".join(map(str, row[:5])))


STEP_PATH_OVERRIDES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "step-path-overrides.tsv")


def load_step_path_overrides(path=STEP_PATH_OVERRIDES_FILE):
    """Item 1219: `[(guide_glob, kill_ids_text, kill_ids, idx, x, y, uimap_id, source)]`; `#` lines are comments."""
    rows = []
    try:
        fh = open(path, encoding="utf-8")
    except OSError:
        return rows
    with fh:
        for n, line in enumerate(fh, 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            cols = line.rstrip("\n").split("\t")
            if len(cols) < 6:
                raise SystemExit(f"{path}:{n}: want guide_glob<TAB>kill_ids<TAB>idx<TAB>x<TAB>y<TAB>uimap_id<TAB>source")
            try:
                ids = tuple(int(i) for i in cols[1].split(","))
                rows.append((cols[0].strip(), cols[1].strip(), ids, int(cols[2]), float(cols[3]), float(cols[4]),
                             int(cols[5]), cols[6].strip() if len(cols) > 6 else ""))
            except ValueError as e:
                raise SystemExit(f"{path}:{n}: {e}")
    return rows


def apply_step_path_overrides(records, overrides, uimap_index=None):
    """Replace a dungeon step's `path_points` by the override block that names it.

    A block is the rows sharing (guide_glob, kill_ids); it matches every kill row of a matching guide whose
    `npc_id` is one of its ids, and its points (in `idx` order, on the row's instance map, each on its own
    floor) replace the row's Zygor path. A floor that is not a UiMap of the row's instance map is an error:
    the runtime could not resolve it. -> (rows replaced, the blocks that matched no row).
    """
    blocks = {}
    for glob_, text, ids, idx, x, y, ui, _src in overrides:
        blocks.setdefault((glob_, text, ids), []).append((idx, x, y, ui))
    used = set()
    done = 0
    by_map = (uimap_index or {}).get("by_map") or {}
    for r in records:
        if r.get("action") != "kill" or not r.get("npc_id") or not r.get("instance_map"):
            continue
        for key, pts in blocks.items():
            glob_, _text, ids = key
            if r["npc_id"] not in ids or not fnmatch.fnmatchcase(r["guide"], glob_):
                continue
            m = r.get("map_id") or r["instance_map"]
            pts = sorted(pts)
            for _idx, _x, _y, ui in pts:
                if ui and by_map and ui not in by_map.get(m, ()):
                    raise SystemExit(f"step-path-overrides.tsv: UiMap {ui} is not a floor of map {m} "
                                     f"({r['guide']}, kill {r['npc_id']})")
            r["path_points"] = [{"map_id": m, "x": x, "y": y, "loc_uimap": ui or None} for _i, x, y, ui in pts]
            used.add(key)
            done += 1
    return done, [k for k in blocks if k not in used]


def report_step_path_overrides(records, uimap_index=None):
    done, stale = apply_step_path_overrides(records, load_step_path_overrides(), uimap_index)
    print(f"dungeon step paths replaced by step-path-overrides.tsv: {done} step(s)")
    for glob_, text, _ids in stale:
        print(f"STALE step-path override (matched no step): {glob_}\t{text}")


# A kill/mob row whose `npc_id` the world never spawns: Zygor names the retail creature, and this world's
# spawns of it can be missing while the line's other `##ids`, or the other creatures whose death credits
# the row's objective, do spawn. `resolve_unspawned_kill_ids` points the row at one of those.
KILL_CREDIT_RADIUS = 300.0               # yd from the row's point a crediting creature's spawn must lie within
QUEST_OBJECTIVE_MONSTER = 0              # quest_objectives.Type
QUEST_OBJECTIVE_PROGRESS_BAR = 15
PROGRESS_BAR_FULL = 100                  # a bar objective's progress is a percent
QUEST_OBJECTIVE_FLAG_HIDDEN = 0x08
QUEST_OBJECTIVE_FLAG_PART_OF_PROGRESS_BAR = 0x40
# Unresolved reasons coverage.txt only counts: no spawned creature credits the row at all.
KILL_CREDIT_COUNTED_ONLY = ("no_spawned_creditor", "not_a_kill_objective", "no_objective", "event_step",
                            "noncrediting_no_creditor")


def objective_credit_entries(objectives, index):
    """The creature entries whose kill credits a row's objective `index` (Zygor's 1-based `|q Q/N`), or None.

    `objectives` is the quest's `[(Type, ObjectID, Flags)]` in the core's order (`Order`, `StorageIndex`);
    the index counts the objectives that are not HIDDEN, as `GetGuideQuestObjective` does. A MONSTER
    objective is its ObjectID; a PROGRESS_BAR objective is the ObjectIDs of the quest's PART_OF_PROGRESS_BAR
    MONSTER objectives, whose credit the core adds up into the bar. Any other objective type: None.
    """
    shown = [o for o in objectives if not o[2] & QUEST_OBJECTIVE_FLAG_HIDDEN]
    if not index or index < 1 or index > len(shown):
        return None
    typ, object_id, _flags = shown[index - 1]
    if typ == QUEST_OBJECTIVE_MONSTER:
        return {object_id}
    if typ == QUEST_OBJECTIVE_PROGRESS_BAR:
        parts = {o[1] for o in objectives
                 if o[0] == QUEST_OBJECTIVE_MONSTER and o[2] & QUEST_OBJECTIVE_FLAG_PART_OF_PROGRESS_BAR}
        return parts or None
    return None


def _nearest_spawn(points, map_id, x, y):
    """Yards from `(x, y)` to the nearest of `points` `[(map, x, y)]` on `map_id`, or None."""
    d = [math.hypot(px - x, py - y) for m, px, py in points if m == map_id]
    return min(d) if d else None


def _repoint_noncrediting(r, objectives, crediting, spawn_points, names, templates, triggers, counts):
    """Step 4 of `resolve_unspawned_kill_ids`: row `r` names a spawned npc that cannot credit its objective."""
    if (r.get("source"), r["guide"], r.get("order"), r.get("quest_id")) in triggers:
        return
    if not r.get("quest_id") or not r.get("objective_index"):
        return
    credit = objective_credit_entries(objectives.get(r["quest_id"], ()), r["objective_index"])
    tpl = templates.get(r["npc_id"])
    if not credit or tpl is None:
        return
    ai, script, k1, k2 = tpl
    if r["npc_id"] in credit or k1 in credit or k2 in credit or ai or script:
        return
    m, x, y = r.get("map_id"), r.get("world_x"), r.get("world_y")
    own = (names.get(r["npc_id"]) or "").casefold()
    creditors = {c for e in credit for c in crediting.get(e, ()) if spawn_points.get(c)
                 and own and (names.get(c) or "").casefold() == own}
    if not creditors:
        r["kill_credit_unresolved"] = "noncrediting_no_creditor"
        counts["noncrediting_no_creditor"] += 1
        return
    if m is None or x is None or y is None:
        r["kill_credit_unresolved"] = "no_point"
        counts["no_point"] += 1
        return
    dist = {c: d for c in creditors if (d := _nearest_spawn(spawn_points[c], m, x, y)) is not None}
    near = sorted((d, c) for c, d in dist.items() if d <= KILL_CREDIT_RADIUS)
    if not near:
        far = min(dist.values()) if dist else None
        r["kill_credit_unresolved"] = ("nearest_creditor_%d_yd" % far) if far is not None else "creditor_off_map"
        counts["creditor_far"] += 1
        return
    r["npc_id_zygor"] = r["npc_id"]
    r["kill_id_how"] = "name_creditor"
    r["npc_ids"] = [c for _d, c in near]
    r["npc_id"] = near[0][1]
    counts["name_creditor"] += 1


def resolve_unspawned_kill_ids(records, objectives, crediting, spawn_points, names=None, templates=None):
    """Point a leveling kill/mob row whose `npc_id` has no spawn at a creature that spawns (item 924).

    1. The line's own other `##ids` (`npc_ids`): the one spawning nearest the row's point (line order when
       the row has no point or none of them spawns on its map) becomes `npc_id`, first in `npc_ids`.
    2. Else the creatures whose death credits the row's objective (`objective_credit_entries`) that spawn on
       the row's map within KILL_CREDIT_RADIUS yd of its point, nearest first, become `npc_ids`: those naming
       a credit entry in KillCredit1/2 (`crediting`: credit entry -> those creatures), and the credit entry
       itself only when its `names` name is the row's npc's (a spawned objective entry of another name is a
       friendly NPC or a credit stalker the script credits, not a creature to fight).
    3. Else the row keeps its id and carries `kill_credit_unresolved` (the reason), listed in coverage.txt.
    A row whose Zygor step has a click/talk/use row bound to the same quest is left alone (`event_step`): that
    row starts a scripted event (the Telemancy Orb that makes 44815's Loyalist Sycophants attackable), which the
    scripted-event pass finds from the named creature not crediting the objective.
    4. A row whose `npc_id` spawns but cannot credit its objective (item 1336) is repointed by `name_creditor`:
       the objective is a MONSTER / PROGRESS_BAR one, the npc and its KillCredit1/2 are not credit entries, and
       it has no AIName and no ScriptName (a scripted creature may credit through its script). The crediting
       creatures with the row npc's name that spawn on the row's map within KILL_CREDIT_RADIUS yd, nearest first,
       become `npc_ids`. Needs `templates`: entry -> (AIName, ScriptName, KillCredit1, KillCredit2).
    A repointed row keeps Zygor's id as `npc_id_zygor` and says how in `kill_id_how`.
    `objectives`: quest -> [(Type, ObjectID, Flags)]; `spawn_points`: entry -> [(map, x, y)] (spawned only).
    Returns a Counter of the outcomes.
    """
    counts = Counter()
    triggers = {(t.get("source"), t["guide"], t.get("order"), t["quest_id"]) for t in records
                if t.get("action") in ("click", "talk", "use") and t.get("quest_id")
                and (t.get("gameobject_id") or t.get("npc_id") or t.get("item_id"))}
    for r in records:
        if r.get("action") not in ("kill", "mob") or not r.get("npc_id") or not is_leveling_step(r):
            continue
        if spawn_points.get(r["npc_id"]):
            if templates is not None and not r.get("kill_id_how"):
                _repoint_noncrediting(r, objectives, crediting, spawn_points, names or {}, templates, triggers, counts)
            continue
        if (r.get("source"), r["guide"], r.get("order"), r.get("quest_id")) in triggers:
            r["kill_credit_unresolved"] = "event_step"
            counts["event_step"] += 1
            continue
        ids = list(r.get("npc_ids") or [r["npc_id"]])
        m, x, y = r.get("map_id"), r.get("world_x"), r.get("world_y")
        located = m is not None and x is not None and y is not None
        spawned = [i for i in ids if spawn_points.get(i)]
        if spawned:
            if located:
                near = [(d, n, i) for n, i in enumerate(spawned)
                        if (d := _nearest_spawn(spawn_points[i], m, x, y)) is not None]
                best = min(near)[2] if near else spawned[0]
            else:
                best = spawned[0]
            r["npc_id_zygor"] = r["npc_id"]
            r["kill_id_how"] = "line_id"
            if r.get("npc_ids"):
                r["npc_ids"] = [best] + [i for i in r["npc_ids"] if i != best]
            r["npc_id"] = best
            counts["line_id"] += 1
            continue
        if not r.get("quest_id") or not r.get("objective_index"):
            r["kill_credit_unresolved"] = "no_objective"
            counts["no_objective"] += 1
            continue
        credit = objective_credit_entries(objectives.get(r["quest_id"], ()), r["objective_index"])
        if credit is None:
            r["kill_credit_unresolved"] = "not_a_kill_objective"
            counts["not_a_kill_objective"] += 1
            continue
        names = names or {}
        own = (names.get(r["npc_id"]) or "").casefold()
        same = {e for e in credit if own and (names.get(e) or "").casefold() == own}
        creditors = sorted({c for e in credit for c in crediting.get(e, ()) if spawn_points.get(c)}
                           | {e for e in same if spawn_points.get(e)})
        if not creditors:
            r["kill_credit_unresolved"] = "no_spawned_creditor"
            counts["no_spawned_creditor"] += 1
            continue
        if not located:
            r["kill_credit_unresolved"] = "no_point"
            counts["no_point"] += 1
            continue
        dist = {c: d for c in creditors if (d := _nearest_spawn(spawn_points[c], m, x, y)) is not None}
        near = sorted((d, c) for c, d in dist.items() if d <= KILL_CREDIT_RADIUS)
        if not near:
            far = min(dist.values()) if dist else None
            r["kill_credit_unresolved"] = ("nearest_creditor_%d_yd" % far) if far is not None else "creditor_off_map"
            counts["creditor_far"] += 1
            continue
        r["npc_id_zygor"] = r["npc_id"]
        r["kill_id_how"] = "objective_credit"
        r["npc_ids"] = [c for _d, c in near]
        r["npc_id"] = near[0][1]
        counts["objective_credit"] += 1
    return counts


# A kill/mob row of a step that also talks to an npc of the same name for the same quest: when that npc's own script
# casts the spell whose KILL_CREDIT / KILL_CREDIT2 effect credits the row's MONSTER objective, the talked-to npc is
# the opponent (a duel: `Death Knight Initiate##28406` is the one the player fights and the one that casts the
# victory credit; Zygor's `kill Death Knight Initiate##28392` names the Acherus copy that never fights).
CREDIT_EFFECTS = (90, 134)               # SpellEffect.Effect KILL_CREDIT, KILL_CREDIT2
SMART_CAST_ACTIONS = (11, 85, 86, 134)   # CAST, SELF_CAST, CROSS_CAST, INVOKER_CAST: action_param1 is the spell
CPP_CAST_RE = re.compile(r"\b(?:CastSpell|CastSpellExtraArgs|DoCast\w*|CastCustomSpell)\s*\(")


def smart_cast_spells(entry, fetch):
    """The spell ids the SmartAI rows of creature `entry` cast: cast actions of its source_type 0 rows and of the
    source_type 9 action lists they start (actions 80, 87, 88). `fetch(entryorguid, source_type)` returns
    `[(action_type, p1, p2, p3, p4, p5, p6)]` as ints."""
    spells, lists = set(), []
    for act, *p in fetch(entry, 0):
        if act in SMART_CAST_ACTIONS:
            spells.add(p[0])
        elif act == 80:
            lists.append(p[0])
        elif act == 87:
            lists += p[:6]
        elif act == 88 and p[1] >= p[0]:
            lists += range(p[0], min(p[1], p[0] + 50) + 1)
    for lst in {i for i in lists if i}:
        for act, *p in fetch(lst, 9):
            if act in SMART_CAST_ACTIONS:
                spells.add(p[0])
    return spells


def cpp_cast_spells(index, script_name, spell_ids):
    """`file:line` of the first cast of one of `spell_ids` in the C++ struct `script_name` names (the class itself,
    or its `<name>AI`; enum constants resolved from the file), or None."""
    found = index.find_struct(script_name) or index.find_struct(script_name + "AI")
    if not found:
        return None
    rel, text, span = found
    for m in CPP_CAST_RE.finditer(text, span[0], span[1]):
        j, depth = m.end(), 1
        while j < len(text) and depth:
            depth += {"(": 1, ")": -1}.get(text[j], 0)
            j += 1
        if any(cpp_enum_value(text, a) in spell_ids for a in cpp_split_args(text[m.end():j - 1]) if a):
            return "%s:%d" % (rel, cpp_line(text, m.start()))
    return None


def resolve_credit_caster_kill_ids(records, data):
    """Point a kill/mob row at the talk row's npc of its step when that npc is the opponent (item 1167).

    The row's step has a talk row bound to the same quest, the row's objective is a MONSTER objective, the talk
    npc's own script (SmartAI, else the C++ struct its ScriptName names) casts a spell with a KILL_CREDIT or
    KILL_CREDIT2 effect whose MiscValue1 is the objective's ObjectID, and the talk npc's creature_template name is
    the row's npc's. The row keeps Zygor's id as `npc_id_zygor`, `kill_id_how = "credit_caster"`.
    `data` answers `quest_objectives(quests)`, `creatures(ids)`, `spell_table()`, `smart_fetch(entry, source_type)`
    and has `cpp`. Returns the number of rows repointed."""
    talks = {}
    for t in records:
        if t.get("action") == "talk" and t.get("quest_id") and t.get("npc_id"):
            talks.setdefault((t.get("source"), t["guide"], t.get("order"), t["quest_id"]), []).append(t["npc_id"])

    def key(r):
        return (r.get("source"), r["guide"], r.get("order"), r["quest_id"])
    rows = [r for r in records if r.get("action") in ("kill", "mob") and r.get("npc_id") and r.get("quest_id")
            and r.get("objective_index") and is_leveling_step(r) and key(r) in talks]
    if not rows:
        return 0
    objectives = data.quest_objectives(sorted({r["quest_id"] for r in rows}))
    names = data.creatures({r["npc_id"] for r in rows} | {n for r in rows for n in talks[key(r)]})
    credit = defaultdict(set)        # kill credit creature -> the spells that give it
    for sp, effs in data.spell_table().items():
        for e in effs:
            if e[0] in CREDIT_EFFECTS:
                credit[e[2]].add(sp)
    done, cache = 0, {}
    for r in rows:
        shown = [o for o in objectives.get(r["quest_id"], ()) if not o[2] & QUEST_OBJECTIVE_FLAG_HIDDEN]
        if r["objective_index"] > len(shown) or shown[r["objective_index"] - 1][0] != QUEST_OBJECTIVE_MONSTER:
            continue
        oid = shown[r["objective_index"] - 1][1]
        spells = credit.get(oid, set())
        own = ((names.get(r["npc_id"]) or {}).get("name") or "").casefold()
        for npc in talks[key(r)]:
            info = names.get(npc) or {}
            if npc == r["npc_id"] or not own or (info.get("name") or "").casefold() != own or not spells:
                continue
            ck = (npc, oid)
            if ck not in cache:
                cache[ck] = bool(smart_cast_spells(npc, data.smart_fetch) & spells) or bool(
                    info.get("script") and cpp_cast_spells(data.cpp, info["script"], spells))
            if not cache[ck]:
                continue
            r["npc_id_zygor"] = r["npc_id"]
            r["kill_id_how"] = "credit_caster"
            if r.get("npc_ids"):
                r["npc_ids"] = [npc] + [i for i in r["npc_ids"] if i != npc]
            r["npc_id"] = npc
            done += 1
            break
    return done


# A kill/mob row on a kill-credit entry that stands nowhere near its point, when the server data names what gives the
# credit: an npc that is talked to or clicked, an object that is used, a creature that dies, a place that is entered.
# `resolve_credit_givers` turns the row into that action, unless the runtime finds the giver of a kill row by itself.
CREDIT_CHAIN_EFFECTS = (64, 140, 142, 151, 160)      # trigger spell and force cast effects: the spell they cast counts too
CREDIT_CHAIN_DEPTH = 2
CREDIT_CREATURE_REACH = 120.0            # yd: a kill row's own creature is looked for this far (BOT_CREATURE_SEARCH_RANGE)
CREDIT_UNNAMED_REACH = 60.0              # yd: a giver the row does not name is sure this near, farther only as the one giver
CREDIT_KIND_MARGIN = 10.0                # yd: another kind of giver this close behind the nearest one is ambiguous
CREDIT_ARRIVE_RADIUS = 4.0               # yd a walk ends from its point when the row has no radius of its own
CREATURE_FLAG_EXTRA_TRIGGER = 0x80
UNIT_FLAG_UNINTERACTIBLE = 0x2000000
UNIT_FLAGS_NOT_FOUGHT = 0x2 | 0x100      # NON_ATTACKABLE, IMMUNE_TO_PC: until a script takes them off
FACTION_FRIENDLY = 35                    # creature_template.faction no player can fight
UNIT_NPC_FLAG_GOSSIP = 0x1
SMART_CREATURE, SMART_GAMEOBJECT, SMART_AREATRIGGER, SMART_ACTION_LIST = 0, 1, 2, 9
SMART_SPAWNED_AREATRIGGERS = (11, 12)
SMART_KILL_CREDIT_ACTION = 33
SMART_LINK_EVENT = 61
SMART_PLAYER_TARGETS = (7, 16, 17, 18, 21)           # the invoker, its party, players in range, the closest player
SMART_NEAR_PLAYER_TARGETS = (17, 18, 21)
SMART_CREATURE_EVENTS = {62: ("talk", "smart_gossip"), 64: ("talk", "smart_hello"), 73: ("talk", "spellclick"),
                         6: ("kill", "smart_death"), 2: ("kill", "smart_health"), 10: ("objective", "smart_sight"),
                         1: ("objective", "smart_timer"), 60: ("objective", "smart_timer")}
SMART_GAMEOBJECT_EVENTS = {62: ("click", "object_gossip"), 64: ("click", "object_script"), 70: ("click", "object_script")}
CPP_CREATURE_HOOKS = {"OnGossipSelect": ("talk", "cpp_gossip"), "OnGossipHello": ("talk", "cpp_hello"),
                      "OnSpellClick": ("talk", "cpp_spellclick"), "JustDied": ("kill", "cpp_death")}
CPP_GAMEOBJECT_HOOKS = {"OnGossipSelect": ("click", "cpp_object"), "OnGossipHello": ("click", "cpp_object"),
                        "OnReportUse": ("click", "cpp_object"), "OnLootStateChanged": ("click", "cpp_object")}
CPP_CREDIT_RE = re.compile(r"\b(?:KilledMonsterCredit|RewardPlayerAndGroupAtEvent)\s*\(")
# Why a row on a credit entry is left, in the order the compile prints them (`resolve_credit_givers`).
CREDIT_GIVER_REASONS = ("runtime", "step_item", "creature_dies", "giver_ambiguous", "giver_far", "giver_unspawned", "no_giver", "no_point")
# The givers the runtime uses for a kill row even when the credit entry itself has a spawn somewhere: what the walk to the
# point sets off, and a spell click.
CREDIT_REACH_ANY_ENTRY = ("spellclick", "smart_sight", "smart_timer", "areatrigger_2", "areatrigger_11", "areatrigger_12",
                          "smart_death")
# The givers a kill row's runtime looks for around its point: an npc's gossip option and an object that is used. It keeps at them until
# the objective is full, which a talk or click row does not. Scripted objects that count once each are clicked one after the other instead.
CREDIT_OFFERED_REACH = 60.0
CREDIT_OFFERED = ("smart_gossip", "cpp_gossip", "object_gossip", "object_spell", "cpp_object")
GO_USE_SPELL_COLUMN = {10: 0, 22: 1, 3: 2}           # goober Data10, spellcaster Data0, chest Data26


# What a giver has the player do -> the action of the row that does it.
CREDIT_GIVER_ACTIONS = {"talk": "talk", "click": "click", "kill": "kill", "objective": "objective"}


@dataclasses.dataclass(frozen=True)
class CreditGiver:
    """What gives the credit of one entry: a `kind` (creature / gameobject / areatrigger) of `entry`, the spawn `guid`
    when its script is one spawn's own, and the row `action` that makes it do so. `how` names the source, `reach` the
    yards from a kill row's point within which the runtime uses the giver by itself (0: never), `menu` the SmartAI gossip
    `(menu, option index)` and `options` the option constants a C++ gossip hook names before the credit, last first."""
    kind: str
    entry: int
    action: str
    how: str
    reach: float = 0.0
    guid: int = 0
    menu: tuple = ()
    options: tuple = ()


def credit_spell_map(effects):
    """spell -> the entries it credits, itself or through the spells it triggers. `effects`: spell -> [(effect,
    MiscValue1, trigger spell)]."""
    out = {}

    def entries(spell, depth):
        found = set()
        for eff, misc, trigger in effects.get(spell, ()):
            if eff in CREDIT_EFFECTS and misc > 0:
                found.add(misc)
            elif eff in CREDIT_CHAIN_EFFECTS and trigger and trigger != spell and depth < CREDIT_CHAIN_DEPTH:
                found |= entries(trigger, depth + 1)
        return found
    for spell in effects:
        if got := entries(spell, 0):
            out[spell] = got
    return out


def smart_credit_givers(rows, credit_spells, guid_entry, templates, ats):
    """`(credit entry, CreditGiver)` pairs of the SmartAI scripts.

    `rows`: (owner, source type) -> [(id, link, event, p1, p2, action, a1..a6, target, target p1, target p2)]; a negative owner is
    the script of one spawn, `guid_entry[(kind, guid)]` its entry. The row that credits is followed back over its links
    and over the action lists that run it to the event that starts them. `templates[kind][entry]` has `ai`, and a
    creature's `npcflag` and `menus`; `ats`: (source type, id) of an areatrigger that has a
    place -> the yards from its centre that lie inside it."""
    starters = defaultdict(list)
    for (owner, stype), own in rows.items():
        for row in own:
            act, args = row[5], row[6:12]
            lists = ([args[0]] if act == 80 else [a for a in args if a] if act == 87 else
                     range(args[0], min(args[1], args[0] + 50) + 1) if act == 88 else ())
            for lst in lists:
                starters[lst].append((owner, stype, row))

    def heads(owner, stype, row, seen):
        """The `(owner, source type, row)` whose events start `row`."""
        key = (owner, stype, row[0])
        if key in seen:
            return []
        seen = seen | {key}
        if stype == SMART_ACTION_LIST:
            return [h for o, t, r in starters.get(owner, ()) for h in heads(o, t, r, seen)]
        if row[2] == SMART_LINK_EVENT:
            return [h for r in rows[(owner, stype)] if r[1] == row[0] and r[0] != row[0] for h in heads(owner, stype, r, seen)]
        return [(owner, stype, row)]

    for (owner, stype), own in rows.items():
        for row in own:
            act, target = row[5], row[12]
            if target not in SMART_PLAYER_TARGETS:
                continue
            direct = act == SMART_KILL_CREDIT_ACTION
            credits = {row[6]} if direct else credit_spells.get(row[6], ()) if act in SMART_CAST_ACTIONS else ()
            if not credits:
                continue
            for howner, htype, head in heads(owner, stype, row, frozenset()):
                event, p1, p2 = head[2:5]
                if htype == SMART_AREATRIGGER or htype in SMART_SPAWNED_AREATRIGGERS:
                    if (htype, howner) in ats:
                        for c in credits:
                            yield c, CreditGiver("areatrigger", howner, "objective", "areatrigger_%d" % htype, ats[(htype, howner)])
                    continue
                kind = {SMART_CREATURE: "creature", SMART_GAMEOBJECT: "gameobject"}.get(htype)
                action, how = (SMART_CREATURE_EVENTS if kind == "creature" else SMART_GAMEOBJECT_EVENTS).get(event, (None, None))
                entry = howner if howner > 0 else guid_entry.get((kind, -howner))
                info = templates.get(kind, {}).get(entry)
                if action is None or info is None or info["ai"] != {"creature": "SmartAI", "gameobject": "SmartGameObjectAI"}[kind]:
                    continue
                if how == "smart_timer" and target not in SMART_NEAR_PLAYER_TARGETS:
                    continue
                keyed, listed = howner > 0, stype == SMART_ACTION_LIST
                reach = 0.0
                if how == "smart_timer":
                    reach = float(row[14] if target == 17 else row[13])
                elif how == "smart_hello" and direct and keyed and not listed and info["npcflag"] & UNIT_NPC_FLAG_GOSSIP:
                    reach = 40.0
                elif how == "spellclick" and not listed:
                    reach = 400.0
                elif how in ("smart_death", "smart_health"):
                    reach = CREDIT_CREATURE_REACH
                elif how == "smart_sight":
                    reach = float(p2)
                menu = (p1, p2) if event == 62 else ()
                for c in credits:
                    yield c, CreditGiver(kind, entry, action, how, reach, max(-howner, 0), menu)


CPP_SCOPE_NAME_RE = re.compile(r"\b(?:namespace|class|struct|enum(?:\s+(?:class|struct))?)\s+(\w+)")
CPP_FUNCTION_RE = re.compile(r"(\w+)\s*\(")
CPP_NOT_FUNCTIONS = {"if", "for", "while", "switch", "catch", "return", "sizeof", "static_assert"}


class CppCreditFile:
    """One script source read as nested `{}` scopes: its classes, its functions and its named constants."""

    def __init__(self, text):
        self.text = text
        self.scopes = []                 # [start, end, scope name, function name, parameter names, whether an enum]
        self._constants = {}
        self._using = [(m.start(), m.group(1)) for m in re.finditer(r"\busing\s+namespace\s+(?:\w+::)*(\w+)\s*;", text)]
        self.structs, self.functions = {}, defaultdict(list)
        stack, last = [], 0
        for m in re.finditer(r"[{};]", text):
            c, pos = m.group(0), m.start()
            if c == "{":
                head = text[last:pos]
                name = CPP_SCOPE_NAME_RE.search(head)
                fn = None if name and "(" not in head[:name.start()] else CPP_FUNCTION_RE.search(head)
                func = fn.group(1) if fn and fn.group(1) not in CPP_NOT_FUNCTIONS else None
                params = []
                if func:
                    j = self._close(head, fn.end())
                    params = [w[-1] if (w := re.findall(r"\w+", a.split("=")[0])) else "" for a in cpp_split_args(head[fn.end():j])]
                stack.append(len(self.scopes))
                self.scopes.append([pos, len(text), name.group(1) if name and not func else None, func, params,
                                    not func and re.search(r"\benum\b[^()]*$", head) is not None])
                if name and not func:
                    self.structs.setdefault(name.group(1), stack[-1])
                elif func:
                    self.functions[func].append(stack[-1])
            elif c == "}" and stack:
                self.scopes[stack.pop()][1] = pos + 1
            last = pos + 1

    @staticmethod
    def _close(text, pos):
        """The offset of the `)` that closes the `(` before `pos`."""
        depth = 1
        for m in re.compile(r"[()]").finditer(text, pos):
            depth += 1 if m.group(0) == "(" else -1
            if not depth:
                return m.start()
        return len(text)

    def _scope_at(self, pos):
        """The scopes that hold `pos`, innermost first."""
        return sorted((i for i, s in enumerate(self.scopes) if s[0] < pos < s[1]), key=lambda i: -self.scopes[i][0])

    def _encloses(self, at, pos):
        """Whether the innermost scope of offset `at` also holds `pos`."""
        scope = next(iter(self._scope_at(at)), None)
        return scope is None or self.scopes[scope][0] <= pos <= self.scopes[scope][1]

    def constant(self, name, pos):
        """The value of `[A::]NAME` as the code at `pos` sees it, or None (no numeric constant, or two that fit)."""
        *quals, ident = name.split("::")
        if ident not in self._constants:
            self._constants[ident] = [
                ([i for i in self._scope_at(m.start()) if self.scopes[i][3] is None], int(m.group(1)))
                for m in re.finditer(r"\b%s\s*(?:=\s*|\{\s*)(-?\d+)\b" % re.escape(ident), self.text)]
        found = []
        imported = {n for at, n in self._using if at < pos and self._encloses(at, pos)}
        for chain, value in self._constants[ident]:
            if quals:
                at = next((n for n, i in enumerate(chain) if self.scopes[i][2] == quals[-1]), None)
                if at is None or any(at + k >= len(chain) or self.scopes[chain[at + k]][2] != q
                                     for k, q in enumerate(reversed(quals))):
                    continue
                chain = chain[at + len(quals):]
            elif chain and self.scopes[chain[0]][5]:
                chain = chain[1:]        # an enum's names are seen in the scope around it
            while chain and self.scopes[chain[0]][2] in imported:
                chain = chain[1:]
            outer = self.scopes[chain[0]] if chain else [0, len(self.text)]
            if outer[0] <= pos <= outer[1]:
                found.append((outer[0], value))
        best = {v for at, v in found if at == max(found)[0]}
        return best.pop() if len(best) == 1 else None

    def methods(self, struct, name):
        """The bodies `(start, end, parameter names)` of the functions `name` inside `struct`."""
        top = self.structs[struct]
        a, b = self.scopes[top][:2]
        return [(self.scopes[i][0], self.scopes[i][1], self.scopes[i][4]) for i in self.functions.get(name, ())
                if a < self.scopes[i][0] < b]

    def _values(self, expr, body, args, owner):
        """The numbers an argument stands for: a literal, a constant, the script's own entry, a parameter of the helper
        that holds it (`args`), or a local variable's assignments."""
        expr = expr.strip()
        if re.fullmatch(r"-?\d+u?", expr):
            return {int(expr.rstrip("u"))}
        if re.fullmatch(r"(?:\w+(?:->|\.))?GetEntry\(\)", expr):
            return {owner}
        if not re.fullmatch(r"\w+(?:::\w+)*", expr):
            return set()
        if expr in args:
            return args[expr]
        value = self.constant(expr, body[1] - 1)
        if value is not None:
            return {value}
        out = set()
        for m in re.finditer(r"\b%s\s*=(?!=)([^;]+);" % re.escape(expr), self.text[body[0]:body[1]]):
            for tok in re.findall(r"\b[A-Za-z_]\w*(?:::\w+)+|\b[A-Z]\w+", m.group(1)):
                if (value := self.constant(tok, body[1] - 1)) is not None:
                    out.add(value)
        return out

    def _calls(self, regex, body):
        for m in regex.finditer(self.text, body[0], body[1]):
            yield m, cpp_split_args(self.text[m.end():self._close(self.text, m.end())])

    def _for_owner(self, body, at, owner):
        """Whether the code at `at` runs for the entry `owner` in a body that asks which entry it is: it stands under the
        owner's `case` of a switch over the entry. Any other test of the entry is not read."""
        for m in re.finditer(r"\bswitch\s*\([^;{}]*GetEntry\(\)\s*\)\s*\{", self.text[body[0]:body[1]]):
            lo = body[0] + m.end()
            if lo <= at < cpp_match_brace(self.text, lo - 1):
                labels = re.search(r"((?:\b(?:case\s+[\w:]+?|default)\s*:(?!:)\s*)+)(?:(?!\bcase\b|\bdefault\b).)*$",
                                   self.text[lo:at], re.S)
                return bool(labels) and any(owner in self._values(v, body, {}, owner)
                                            for v in re.findall(r"case\s+([\w:]+?)\s*:(?!:)", labels.group(1)))
        return False

    def credits(self, body, credit_spells, owner, shared, args=None):
        """`{credit entry: offset}` of what the body gives the player, one level of the file's own helpers included.
        `shared`: other entries use the script too, so a body that asks for the entry counts only where it answers."""
        out, blk = {}, self.text[body[0]:body[1]]
        asks = shared and re.search(r"GetEntry\(\)\s*[=!]=|[=!]=\s*[\w>.-]*GetEntry\(\)|\bswitch\s*\([^;{}]*GetEntry\(\)", blk)

        def give(entry, at):
            if not asks or self._for_owner(body, at, owner):
                out.setdefault(entry, at)
        for m, call in self._calls(CPP_CREDIT_RE, body):
            values = self._values(call[0], body, args or {}, owner)
            if len(values) == 1 or not shared:
                for v in values:
                    give(v, m.start())
        for m, call in self._calls(CPP_CAST_RE, body):
            for a in call:
                for v in self._values(a, body, args or {}, owner):
                    for c in credit_spells.get(v, ()):
                        give(c, m.start())
        if args is None:
            for m, call in self._calls(CPP_FUNCTION_RE, body):
                for i in self.functions.get(m.group(1), ()):
                    s = self.scopes[i]
                    if body[0] <= s[0] < body[1] or len(call) > len(s[4]):
                        continue
                    given = {p: self._values(a, body, {}, owner) for p, a in zip(s[4], call)}
                    for c in self.credits((s[0], s[1]), credit_spells, owner, shared, given):
                        give(c, m.start())
        return out

    def option_constants(self, body, end):
        """The constants the body names before offset `end`, the last first."""
        out = []
        for m in re.finditer(r"\b[A-Za-z_]\w*(?:::\w+)+|\b[A-Z]\w+|(?<===\s)-?\d+", self.text[body[0]:end]):
            tok = m.group(0)
            value = int(tok) if re.fullmatch(r"-?\d+", tok) else self.constant(tok, body[1] - 1)
            if value is not None:
                out.append(value)
        return tuple(dict.fromkeys(reversed(out)))


def cpp_credit_givers(files, scripts, credit_spells):
    """`(credit entry, CreditGiver)` pairs of the C++ scripts. `files`: path -> text without comments; `scripts`:
    (kind, ScriptName) -> [entries]."""
    wanted = {name for _kind, name in scripts}
    for _path, text in sorted(files.items()):
        if not (CPP_CREDIT_RE.search(text) or CPP_CAST_RE.search(text)):
            continue
        if not wanted & set(CPP_SCOPE_NAME_RE.findall(text)):
            continue
        src = CppCreditFile(text)
        for (kind, name), entries in scripts.items():
            struct = name if name in src.structs else name + "AI"
            if struct not in src.structs:
                continue
            for hook, (action, how) in (CPP_CREATURE_HOOKS if kind == "creature" else CPP_GAMEOBJECT_HOOKS).items():
                for lo, hi, _params in src.methods(struct, hook):
                    for entry in entries:
                        for c, at in src.credits((lo, hi), credit_spells, entry, len(entries) > 1).items():
                            options = src.option_constants((lo, hi), at) if hook == "OnGossipSelect" else ()
                            yield c, CreditGiver(kind, entry, action, how, options=options)


def load_credit_givers(db_cmd, data):
    """The tables `resolve_credit_givers` reads, or None when one cannot be read: `givers` (credit entry ->
    [CreditGiver]), `places` (`(kind, entry)` -> [(map, x, y, guid)]), `templates`, `options` (menu -> {index:
    GossipOptionID}), `submenus` (menu -> the menus its options open) and `item_credits` (item -> the entries its spells credit)."""
    w = tc_world(db_cmd)
    if w is None:
        return None
    smart = data.q("SELECT entryorguid, source_type, id, link, event_type, event_param1, event_param2, action_type, action_param1, "
                   "action_param2, action_param3, action_param4, action_param5, action_param6, target_type, target_param1, target_param2 "
                   "FROM smart_scripts WHERE source_type IN (0, 1, 2, 9, 11, 12)", 17)
    rows = defaultdict(list)
    for owner, stype, *row in smart:
        rows[(int(owner), int(stype))].append(tuple(int(v) if v not in ("NULL", "") else 0 for v in row))
    menus, options, submenus = defaultdict(set), defaultdict(dict), defaultdict(set)
    for c, m in data.q("SELECT CreatureID, MenuID FROM creature_template_gossip", 2):
        menus[int(c)].add(int(m))
    for m, o, i, sub in data.q("SELECT MenuID, GossipOptionID, OptionID, ActionMenuID FROM gossip_menu_option", 4):
        options[int(m)][int(i)] = int(o)
        if int(sub):
            submenus[int(m)].add(int(sub))
    creatures = {}
    for e, name, flag, uflag, extra, faction, ai, script, k1, k2 in data.q(
            "SELECT entry, name, npcflag, unit_flags, flags_extra, faction, AIName, ScriptName, KillCredit1, KillCredit2 "
            "FROM creature_template", 10):
        creatures[int(e)] = {"name": name, "npcflag": int(flag), "ai": ai, "script": script if script != "NULL" else "",
                             "marker": bool(int(uflag) & UNIT_FLAG_UNINTERACTIBLE or int(extra) & CREATURE_FLAG_EXTRA_TRIGGER
                                            or (int(faction) == FACTION_FRIENDLY or int(uflag) & UNIT_FLAGS_NOT_FOUGHT) and ai in ("", "NULL") and script in ("", "NULL")),
                             "kc": {int(k1), int(k2)} - {0}, "menus": menus.get(int(e), set())}
    objects = {}
    for e, name, typ, d10, d0, d26, ai, script in data.q(
            "SELECT entry, name, type, Data10, Data0, Data26, AIName, ScriptName FROM gameobject_template", 8):
        column = GO_USE_SPELL_COLUMN.get(int(typ))
        objects[int(e)] = {"name": name, "ai": ai, "script": script if script != "NULL" else "", "menus": set(),
                           "spell": int((d10, d0, d26)[column]) if column is not None else 0}
    clicks = data.q("SELECT npc_entry, spell_id FROM npc_spellclick_spells", 2)
    if data.failed:
        return None
    templates = {"creature": creatures, "gameobject": objects}
    places, guid_entry = defaultdict(list), {}
    for kind, table in templates.items():
        for e in table:
            for s in w.spawns(kind, e):
                places[(kind, e)].append((s.map, s.x, s.y, s.guid))
                guid_entry[(kind, s.guid)] = e
    effects = defaultdict(list)
    for r in data.table("SpellEffect").records:
        if r["Effect"] in CREDIT_EFFECTS + CREDIT_CHAIN_EFFECTS:
            effects[r["SpellID"]].append((r["Effect"], r["EffectMiscValue1"], r["EffectTriggerSpell"]))
    spells = credit_spell_map(effects)
    ats, at_ids = {}, {(t, o) for o, t in rows if t == SMART_AREATRIGGER or t in SMART_SPAWNED_AREATRIGGERS}
    for r in data.table("AreaTrigger").records:
        if (key := (SMART_AREATRIGGER, r.id)) in at_ids:
            places[("areatrigger_%d" % key[0], key[1])].append((r["ContinentID"], r["PosX"], r["PosY"], 0))
            ats[key] = r["Radius"] or min(r["BoxLength"], r["BoxWidth"]) / 2
    for m in sorted({s[0] for v in places.values() for s in v}):
        for sp in data.spawned_ats(m):
            if (key := (sp["smart_type"], sp["at_id"])) in at_ids:
                places[("areatrigger_%d" % key[0], key[1])].append((m, sp["x"], sp["y"], sp["spawn"]))
                inside = sp["sd0"] if sp["shape"] == 0 else min(sp["sd0"], sp["sd1"]) if sp["shape"] == 1 else 0.0
                ats[key] = min(inside, ats.get(key, inside))
    givers = defaultdict(set)
    for c, g in smart_credit_givers(rows, spells, guid_entry, templates, ats):
        givers[c].add(g)
    for npc, spell in clicks:
        for c in spells.get(int(spell), ()):
            givers[c].add(CreditGiver("creature", int(npc), "talk", "spellclick", 400.0))
    for e, info in objects.items():
        for c in spells.get(info["spell"], ()):
            givers[c].add(CreditGiver("gameobject", e, "click", "object_spell"))
    for e, info in creatures.items():
        for c in info["kc"]:
            givers[c].add(CreditGiver("creature", e, "kill", "kill_credit", CREDIT_CREATURE_REACH))
    scripts = defaultdict(list)
    for kind, table in templates.items():
        for e, info in table.items():
            if info["script"] and (kind, e) in places:
                scripts[(kind, info["script"])].append(e)
    for c, g in cpp_credit_givers(data.cpp.files(), scripts, spells):
        givers[c].add(g)
    item_credits = {}

    def item(i):
        if i not in item_credits:
            item_credits[i] = {c for s in data.item_spells(i) for c in spells.get(s, ())}
        return item_credits[i]
    return {"givers": {c: sorted(g, key=dataclasses.astuple) for c, g in givers.items()}, "places": dict(places),
            "templates": templates, "options": dict(options), "submenus": dict(submenus),
            "item_credits": item}


def reachable_gossip_options(menus, options, submenus):
    """The positive GossipOptionIDs of `menus` and of the menus their options open (`submenus`: menu -> {menus})."""
    seen, todo = set(), list(menus)
    while todo:
        if (m := todo.pop()) not in seen:
            seen.add(m)
            todo.extend(submenus.get(m, ()))
    return {o for m in seen for o in options.get(m, {}).values() if o > 0}


def credit_giver_option(same, info, data, given):
    """The gossip option of a row that talks to or clicks a giver: the addon's own `given`, or the GossipOptionID the
    server data shows (None: neither). `same` are the givers of the credit that are this npc or object.

    SmartAI names its menu and option index. When that menu is one the npc opens with, its option replaces any other
    one; else only an addon's option that no menu of the npc leads to. A C++ hook gives the last option constant before
    the credit that a menu of the npc offers, or for a row without an option the only one there is."""
    offered = reachable_gossip_options(info["menus"], data["options"], data["submenus"])
    known = [(g.menu[0], o) for g in same if g.menu and (o := data["options"].get(g.menu[0], {}).get(g.menu[1], 0)) > 0]
    if known:
        if given and (given in {o for _m, o in known} or given in offered and any(m not in info["menus"] for m, _o in known)):
            return given
        return known[0][1]
    named = [o for g in same if g.how == "cpp_gossip" for o in g.options if o in offered]
    if named and given not in offered:
        return named[0]
    if not given and len(offered) == 1 and any(g.how == "cpp_gossip" for g in same):
        return next(iter(offered))
    return given


def fix_talk_options(records, objectives, data):
    """Give the leveling talk rows of a MONSTER objective the gossip option that credits it (`credit_giver_option`).

    A row whose option is the npc's option for another open objective of the quest belongs to that objective when no other
    row of its guide has it: the row's number and its `complete` test follow the option. Returns a Counter."""
    counts, templates, options = Counter(), data["templates"]["creature"], data["options"]
    rows = [r for r in records if r.get("action") == "talk" and is_leveling_step(r) and r.get("npc_id") and r.get("quest_id")
            and r.get("objective_index")]
    have = {(r["source"], r["guide"], r["quest_id"], r["objective_index"]) for r in records
            if r.get("quest_id") and r.get("objective_index")}

    def own(credit, npc):
        return [g for g in data["givers"].get(credit, ()) if (g.kind, g.entry, g.action) == ("creature", npc, "talk")]
    for r in rows:
        shown = shown_objectives(objectives.get(r["quest_id"], ()))
        given, n = r.get("gossip_option_id"), r["objective_index"]
        if not given or n > len(shown) or shown[n - 1][0] != QUEST_OBJECTIVE_MONSTER or r["npc_id"] not in templates:
            continue
        gives = [i for i, o in enumerate(shown, 1) if o[0] == QUEST_OBJECTIVE_MONSTER and any(
            g.menu and options.get(g.menu[0], {}).get(g.menu[1]) == given for g in own(o[1], r["npc_id"]))]
        if gives and n not in gives and not any((r["source"], r["guide"], r["quest_id"], i) in have for i in gives):
            for c in r.get("conditions") or ():
                if c["role"] == "complete" and c["kind"] == "objective_remaining" and (c["arg1"], c["arg2"]) == (r["quest_id"], n):
                    c["arg2"] = gives[0]
            r["objective_index"] = gives[0]
            counts["objective"] += 1
            continue
        if not (same := own(shown[n - 1][1], r["npc_id"])):
            continue
        option = credit_giver_option(same, templates[r["npc_id"]], data, given)
        if option != given:
            r["gossip_option_id"] = option
            counts["option"] += 1
    return counts


def shown_objectives(objectives):
    """The `[(Type, ObjectID, Flags)]` a guide's 1-based objective number counts: the ones that are not HIDDEN."""
    return [o for o in objectives if not o[2] & QUEST_OBJECTIVE_FLAG_HIDDEN]


def fix_objective_numbers(records, objectives):
    """Settle the leveling rows whose `|q Q/N` the quest's present objectives do not have or number otherwise.

    A row past the last objective takes the number of the one objective its own creature, object or item is (the
    addon counts an objective that is gone); a `collect` row also when N is another item's objective. The other bound
    rows of its step for the same `|q Q/N` go with it. Any other row past the last objective can never be done: it is
    marked `objective_gone` (`drop_gone_objective_rows`) when its guide has a row for an objective the quest does have; a
    `use` or `cast` row stays, since what it does can serve another objective. The `complete` tests of the step's rows
    follow. Returns a Counter."""
    counts, moved, gone = Counter(), {}, set()

    def guide(r):
        return r.get("source"), r["guide"], r.get("faction")
    rows = [r for r in records if is_leveling_step(r) and r.get("quest_id") and r.get("objective_index")]
    shown = {q: shown_objectives(objectives.get(q, ())) for q in {r["quest_id"] for r in rows}}

    def hits(r):
        """The numbers of the objectives the row's own targets are."""
        targets = {(QUEST_OBJECTIVE_ITEM, r.get("item_id")), (QUEST_OBJECTIVE_GAMEOBJECT, r.get("gameobject_id")),
                   (QUEST_OBJECTIVE_MONSTER, r.get("npc_id")), (QUEST_OBJECTIVE_TALKTO, r.get("npc_id"))}
        return [i for i, o in enumerate(shown[r["quest_id"]], 1) if o[1] and (o[0], o[1]) in targets
                and (r["action"] != "collect" or o[0] == QUEST_OBJECTIVE_ITEM)]
    for r in rows:
        q, n = r["quest_id"], r["objective_index"]
        past = n > len(shown[q])
        if not shown[q] or not past and (r["action"] != "collect" or shown[q][n - 1][0] != QUEST_OBJECTIVE_ITEM):
            continue
        own, key = hits(r), (guide(r), r.get("order"), q, n)
        if len(own) == 1 and own[0] != n:
            r["objective_index"] = moved[key] = own[0]
            counts["renumbered"] += 1
    served = {(guide(r), r["quest_id"]) for r in rows if r["objective_index"] <= len(shown[r["quest_id"]])}
    for r in rows:
        q, n = r["quest_id"], r["objective_index"]
        if not shown[q] or n <= len(shown[q]):
            continue
        if r["action"] not in ("use", "cast") and (guide(r), q) in served:
            r["objective_gone"] = True
            gone.add((guide(r), r.get("order"), q, n))
            counts["dropped"] += 1
        else:
            counts["kept"] += 1
    for r in rows:
        key = (guide(r), r.get("order"), r["quest_id"], r["objective_index"])
        if r.get("bound") and key in moved and r["action"] != "collect" and r["objective_index"] not in hits(r):
            r["objective_index"] = moved[key]
            counts["renumbered"] += 1
    for r in records:
        for c in list(r.get("conditions") or ()):
            if c["role"] != "complete" or c["kind"] != "objective_remaining":
                continue
            key = (guide(r), r.get("order"), c["arg1"], c["arg2"])
            if key in moved:
                c["arg2"] = moved[key]
            elif key in gone:
                r["conditions"].remove(c)
    return counts


def drop_gone_objective_rows(records):
    """Remove the rows `fix_objective_numbers` marked. It runs after the rows without a point took their place from the
    located rows around them, which these still are."""
    if any(r.get("objective_gone") for r in records):
        records[:] = [r for r in records if not r.get("objective_gone")]


def fix_click_item_objects(records, objectives, objects, holders, spawns):
    """Point a click row of an ITEM objective at the object that holds the item.

    The addon's name can stand on several objects. When the row's own object neither holds the item nor has a spell or a
    script that could give it, the holder of the same name that spawns nearest the row's point, within
    KILL_CREDIT_RADIUS yd, takes its place. `objects`: entry -> (name, whether a spell or script may give items);
    `holders`: item -> {entries}; `spawns(entry)` -> [(map, x, y)]. Returns the number of rows changed."""
    by_name, done = defaultdict(set), 0
    for e, (name, _acts) in objects.items():
        by_name[name.casefold()].add(e)
    for r in records:
        if r.get("action") != "click" or not is_leveling_step(r) or r.get("gameobject_id") not in objects or r.get("world_x") is None:
            continue
        shown, n = shown_objectives(objectives.get(r.get("quest_id"), ())), r.get("objective_index")
        if not n or n > len(shown) or shown[n - 1][0] != QUEST_OBJECTIVE_ITEM:
            continue
        holding, (name, acts) = holders.get(shown[n - 1][1], set()), objects[r["gameobject_id"]]
        if acts or holding & {r["gameobject_id"], *(r.get("gameobject_ids") or ())}:
            continue
        near = sorted((d, e) for e in holding & by_name[name.casefold()]
                      if (d := _nearest_spawn(spawns(e), r["map_id"], r["world_x"], r["world_y"])) is not None
                      and d <= KILL_CREDIT_RADIUS)
        if near:
            r["gameobject_id"] = near[0][1]
            r.pop("gameobject_ids", None)
            if len(near) > 1:
                r["gameobject_ids"] = [e for _d, e in near]
            done += 1
    return done


def load_click_item_data(db_cmd, data):
    """`(objects, holders, spawns)` for `fix_click_item_objects`, or None when a table cannot be read."""
    w = tc_world(db_cmd)
    if w is None:
        return None
    holders, by_loot, objects = defaultdict(set), defaultdict(set), {}
    for e, item in data.q("SELECT GameObjectEntry, ItemId FROM gameobject_questitem", 2):
        holders[int(item)].add(int(e))
    rows = data.q("SELECT entry, name, type, Data1, Data30, Data33, Data10, AIName, ScriptName FROM gameobject_template", 9)
    for e, name, typ, l1, l2, l3, spell, ai, script in rows:
        objects[int(e)] = (name, bool(ai or script or typ == "10" and spell != "0"))
        if typ == "3":
            for loot in {l1, l2, l3} - {"0"}:
                by_loot[loot].add(int(e))
    for loot, item in data.q("SELECT Entry, Item FROM gameobject_loot_template", 2):
        holders[int(item)] |= by_loot.get(loot, set())
    if data.failed:
        return None
    return objects, holders, lambda e: [(s.map, s.x, s.y) for s in w.spawns("gameobject", e)]


def resolve_credit_givers(records, objectives, data):
    """Turn a leveling kill/mob row on a kill-credit entry into the action that gives the credit.

    A row qualifies when its objective is a MONSTER one, `resolve_unspawned_kill_ids` did not repoint it, no creature of
    its entry that can be fought (no trigger, no friendly
    or immune creature without a script) spawns within CREDIT_CREATURE_REACH yd of its point, and its step has no use row of an
    item that credits the entry. The givers of the credit (`data["givers"]`) that spawn within KILL_CREDIT_RADIUS yd
    decide it: the ones with the row's own creature name before the others, unless only another one stands at the point
    itself, then the nearest. The row stays as it is
      `runtime`         the runtime reaches a giver from the kill row by itself (`reach`),
      `creature_dies`   the nearest giver is a creature that names the entry in KillCredit1/2: the row is a hunt already,
      `giver_ambiguous` a giver of another kind of action stands within CREDIT_KIND_MARGIN yd of the nearest one, or
                        the nearest is beyond CREDIT_UNNAMED_REACH yd, not named by the row and one of several,
      `giver_far` / `giver_unspawned` / `no_giver`  none is near, spawned or known.
    A changed row names the giver (same-named givers of the same action in `npc_ids`), keeps the credit entry as
    `npc_id_zygor` and the source as `credit_giver`, and moves to the giver's spawn when that lies farther from its
    point than a walk to the point ends (a hunt: than its creatures are looked for). A hunt takes every creature near that
    credits a spawned entry nobody can fight; a script of that entry itself makes the row an `objective` at its place. The rows left are marked `credit_giver_unresolved`. Returns a Counter."""
    counts, givers, places, templates = Counter(), data["givers"], data["places"], data["templates"]

    def step(r):
        return r.get("source"), r["guide"], r.get("order"), r.get("quest_id")
    used = defaultdict(set)
    for r in records:
        if r.get("action") == "use" and r.get("item_id") and r.get("quest_id"):
            used[step(r)].add(r["item_id"])

    rows_of = Counter((*step(r)[:2], r["quest_id"], r["objective_index"]) for r in records
                      if r.get("quest_id") and r.get("objective_index"))

    def spots(g):
        """The giver's spawns as `(map, x, y)`."""
        own = places.get((g.how if g.kind == "areatrigger" else g.kind, g.entry), ())
        return [p[:3] for p in own if not g.guid or p[3] == g.guid]

    for r in records:
        if r.get("action") not in ("kill", "mob") or not r.get("npc_id") or not is_leveling_step(r) or r.get("kill_id_how"):
            continue
        shown = shown_objectives(objectives.get(r.get("quest_id"), ()))
        index = r.get("objective_index")
        if not index or index > len(shown) or shown[index - 1][0] != QUEST_OBJECTIVE_MONSTER:
            continue
        credit = shown[index - 1][1]
        m, x, y = r.get("map_id"), r.get("world_x"), r.get("world_y")
        located = m is not None and x is not None and y is not None
        own = [p[:3] for e in {r["npc_id"], *(r.get("npc_ids") or ())} for p in places.get(("creature", e), ())
               if not templates["creature"][e]["marker"]]
        if own and (not located or ((d := _nearest_spawn(own, m, x, y)) is not None and d <= CREDIT_CREATURE_REACH)):
            continue

        def leave(why):
            r["credit_giver_unresolved"] = why
            counts[why] += 1
        if any(credit in data["item_credits"](i) for i in used.get(step(r), ())):
            leave("step_item")
            continue
        known = givers.get(credit, ())
        if not known:
            leave("no_giver")
            continue
        if not located:
            leave("no_point")
            continue
        at = {g: spots(g) for g in known}
        near = sorted((d, dataclasses.astuple(g), g) for g in known
                      if not (g.action == "kill" and templates["creature"][g.entry]["marker"]) and (d := _nearest_spawn(at[g], m, x, y)) is not None and d <= KILL_CREDIT_RADIUS)
        if not near:
            leave("giver_far" if any(at.values()) else "giver_unspawned")
            continue

        def info(g):
            return templates[g.kind][g.entry] if g.kind != "areatrigger" else {"name": "", "menus": set()}
        label = (r.get("npc_name") or "").casefold()
        named = [n for n in near if label and info(n[2])["name"].casefold() == label]
        # A credit entry that stands in the world and cannot be fought: the bot would wait for it, not for what credits it.
        marker = bool(places.get(("creature", credit))) and templates["creature"][credit]["marker"]
        # The runtime looks for the giver of an entry with neither a spawn nor a creature that dies for it.
        alone = not places.get(("creature", credit)) and not any(g.action == "kill" and at[g] for g in known)
        found = [g for d, _k, g in near
                 if d <= max(g.reach, CREDIT_OFFERED_REACH if g.how in CREDIT_OFFERED else 0)
                 and (alone or g.how in CREDIT_REACH_ANY_ENTRY) and not (marker and (g.action == "kill" or g.entry == credit))]
        if found:
            leave("runtime")
            r["credit_giver_offered"] = any(g.how in CREDIT_OFFERED for g in found)
            continue
        # A giver at the point is the row's own, whatever name the addon gives its creature.
        pool = named if named and (named[0][0] <= CREDIT_KIND_MARGIN or near[0][0] > CREDIT_KIND_MARGIN) else near
        dist, _key, best = pool[0]
        if (best.how == "kill_credit" or best.action == "kill" and best.entry == credit) and not marker:
            leave("creature_dies")
            continue
        same_name = {info(g)["name"] for g in known if at[g]}
        if any(g.action != best.action and d <= dist + CREDIT_KIND_MARGIN for d, _k, g in pool) or (
                not named and best.entry != credit and dist > CREDIT_UNNAMED_REACH and len(same_name) > 1):
            leave("giver_ambiguous")
            continue
        name = info(best)["name"]
        ids = list(dict.fromkeys(g.entry for _d, _k, g in pool if (g.kind, g.action) == (best.kind, best.action)
                                 and (best.action == "kill" or info(g)["name"] == name)))
        r["npc_id_zygor"], r["credit_giver"] = r["npc_id"], best.how
        r["action"] = CREDIT_GIVER_ACTIONS.get(best.action)
        r.pop("npc_ids", None)
        r.pop("kill_credit_unresolved", None)
        if best.kind == "creature" and best.action != "objective":
            r["npc_id"], r["npc_name"] = best.entry, name
            if len(ids) > 1:
                r["npc_ids"] = ids
        else:
            r["npc_id"] = r["npc_name"] = None
            if best.kind == "gameobject":
                r["gameobject_id"] = best.entry
                if len(ids) > 1:
                    r["gameobject_ids"] = ids
        # An unbound talk row is passed after its first try: the only row of its objective stays until that is full.
        if best.action == "talk" and rows_of[(*step(r)[:2], r["quest_id"], index)] == 1:
            r["bound"] = True
        if best.action in ("talk", "click"):
            option = credit_giver_option([g for g in known if (g.kind, g.entry) == (best.kind, best.entry)], info(best),
                                         data, r.get("gossip_option_id"))
            if option != r.get("gossip_option_id"):
                r["gossip_option_id"] = option
                counts["options"] += 1
        if dist > (CREDIT_CREATURE_REACH if best.action == "kill" else max(r.get("arrive_radius") or 0, CREDIT_ARRIVE_RADIUS)):
            _m, gx, gy = min((p for p in at[best] if p[0] == m), key=lambda p: (math.hypot(p[1] - x, p[2] - y), p))
            r.update({"world_x": round(gx, 3), "world_y": round(gy, 3), "area_id": None, "floor": 0, "loc_source": "npc"})
            counts["moved"] += 1
        counts[best.action] += 1
    return counts


def load_unspawned_kill_data(db_cmd, records):
    """`(objectives, crediting, spawn_points, names, templates)` for `resolve_unspawned_kill_ids`, or None when --db is
    unreadable. Reads only the quests of leveling kill/mob rows, `creature_template`'s KillCredit links, and
    the spawns and names of every entry involved."""
    w = tc_world(db_cmd)
    if w is None:
        return None
    rows = [r for r in records if r.get("action") in ("kill", "mob") and r.get("npc_id") and is_leveling_step(r)]
    quests = sorted({r["quest_id"] for r in rows if r.get("quest_id")})
    objectives = defaultdict(list)
    for i in range(0, len(quests), 2000):
        chunk = ",".join(map(str, quests[i:i + 2000]))
        got = _db_rows(db_cmd, "SELECT QuestID, Type, ObjectID, Flags FROM quest_objectives WHERE QuestID IN (%s) "
                               "ORDER BY QuestID, `Order`, StorageIndex;" % chunk, 4)
        if got is None:
            return None
        for q, t, o, f in got:
            objectives[int(q)].append((int(t), int(o), int(f)))
    links = _db_rows(db_cmd, "SELECT entry, KillCredit1, KillCredit2 FROM creature_template "
                             "WHERE KillCredit1 <> 0 OR KillCredit2 <> 0;", 3)
    if links is None:
        return None
    crediting = defaultdict(set)
    for e, k1, k2 in links:
        for k in (int(k1), int(k2)):
            if k:
                crediting[k].add(int(e))
    entries = {i for r in rows for i in [r["npc_id"]] + list(r.get("npc_ids") or ())}
    for qobj in objectives.values():
        for t, o, _f in qobj:
            if t == QUEST_OBJECTIVE_MONSTER and o > 0:
                entries |= {o} | crediting.get(o, set())
    names = {}
    ids = sorted(entries)
    for i in range(0, len(ids), 5000):
        got = _db_rows(db_cmd, "SELECT entry, name FROM creature_template WHERE entry IN (%s);"
                       % ",".join(map(str, ids[i:i + 5000])), 2)
        if got is None:
            return None
        names.update({int(e): n for e, n in got})
    templates = {}
    row_ids = sorted({r["npc_id"] for r in rows})
    for i in range(0, len(row_ids), 5000):
        got = _db_rows(db_cmd, "SELECT entry, AIName, ScriptName, KillCredit1, KillCredit2 FROM creature_template "
                               "WHERE entry IN (%s);" % ",".join(map(str, row_ids[i:i + 5000])), 5)
        if got is None:
            return None
        templates.update({int(e): (ai or "", sn or "", int(k1), int(k2)) for e, ai, sn, k1, k2 in got})
    return dict(objectives), dict(crediting), w.spawn_points("creature", entries), names, templates


def strip_lone_capital(zone):
    """`Dalaran L` -> `Dalaran` (one lone trailing capital), else None. `ARA` / `Foo Bar` stay."""
    m = LONE_CAPITAL_RE.match(zone)
    return m.group(1) if m else None


def pick_floor(floors, floor):
    """The UiMapID for a floor, or None. A missing floor falls back only for a one-floor zone."""
    if floor is None:
        floor = floors.get("default", 0)
    if floor in floors:
        return floors[floor]
    real = [v for k, v in floors.items() if k != "default"]
    return real[0] if len(real) == 1 else None


def resolve_zone(zone, floor, guide, librover, overrides, used=None):
    """`(UiMapID, 'zone'|'manual')` for a step's zone/floor, or `(None, None)`.

    Order: exact LibRover key; the key with one lone trailing capital stripped; the manual
    rows. The first key that *exists* decides the zone's floors - a floor it cannot give goes on
    to the manual rows rather than to a lesser key. `used` collects the override indexes hit.
    """
    floors = (librover or {}).get(zone)
    if floors is None:
        stripped = strip_lone_capital(zone)
        floors = (librover or {}).get(stripped) if stripped else None
    if floors is not None:
        ui = pick_floor(floors, floor)
        if ui is not None:
            return ui, "zone"
    want = 0 if floor is None else floor
    for i, (glob_, ozone, ofloor, ui, _reason) in enumerate(overrides):
        if ozone == zone and (ofloor is None or ofloor == want) and fnmatch.fnmatchcase(guide, glob_):
            if used is not None:
                used.add(i)
            return ui, "manual"
    return None, None


def uimap_area(uimap_index, uimap_id, map_id):
    """The assignment's AreaID for a UiMap on a map, or None when it is 0 (a whole-map box).

    This is NOT the area at the point: a continent map assigns AreaID 0 and the true area of a
    coordinate needs terrain data the compiler does not read.
    """
    area = uimap_index.get("area_by_uid_map", {}).get((uimap_id, map_id))
    if area is None:
        area = uimap_index.get("area_by_id", {}).get(uimap_id)
    return area or None


def is_leveling_step(rec):
    return rec.get("instance_map") is None


UIMAP_TYPE_MICRO = 5


def locate_records(records, uimap_index, librover, overrides):
    """Give every leveling row that has a zone-frame point its map and world position.

    Sets `map_id, area_id, world_x, world_y, floor, loc_source, loc_uimap` on a resolved row and
    `loc_source='unresolved'` on one nothing resolved. Dungeon rows (they carry `instance_map`) are
    left exactly as the dungeon parser made them. Returns `(counts, unresolved, used_overrides)`
    where `unresolved` maps `(guide, zone, floor)` to the number of rows.
    """
    counts = Counter()
    unresolved = Counter()
    used = set()
    for rec in records:
        coords = rec.get("coords")
        if not is_leveling_step(rec) or not coords or coords.get("frame") not in ("zone", "uimap"):
            continue
        if coords["frame"] == "uimap":
            # A RestedXP point names its UiMap: the percentage converts through UiMapAssignment as a zone's does.
            ui, how, floor, zone = coords["map"], "zone", None, "uimap %d" % coords["map"]
        else:
            zone, floor = coords["zone"], coords.get("map_hint")
            ui, how = resolve_zone(zone, floor, rec["guide"], librover, overrides, used)
        world = uimap_world(uimap_index, ui, coords["x"], coords["y"]) if ui is not None else None
        if world is None:
            rec["loc_source"] = "unresolved"
            unresolved[(rec["guide"], zone, floor)] += 1
            counts["unresolved"] += 1
            continue
        map_id, wx, wy = world
        rec.update({"map_id": map_id, "area_id": uimap_area(uimap_index, ui, map_id),
                    "world_x": round(wx, 3), "world_y": round(wy, 3),
                    "floor": 0 if floor is None else floor,
                    "loc_source": how, "loc_uimap": ui})
        counts[how] += 1
        # Item 798: a goal on a cave floor (`|goto Westfall/5` - UiMap 54 Jangolode Mine, Type 5 Micro) is
        # walked in from the mouth; Zygor leaves out the `|notravel` that says so, and a flight over the
        # hill the cave is under never reaches it.
        if uimap_index.get("type_by_id", {}).get(ui) == UIMAP_TYPE_MICRO and not rec.get("notravel"):
            rec["notravel"] = 1
            counts["micro_notravel"] += 1
    return counts, unresolved, used


# --- Roadmap item 1069: instance entrance / exit by areatrigger_teleport ---------------------------------
#
# A guide enters an instance with a map-only goto (`Enter the Deadmines |goto The Deadmines |noway |c`) and
# leaves with one (`Leave the Deadmines |goto Westfall/17 |noway |c`). The parser keeps both as rows
# (`map_goto`) and every row between them as `inside_map`; this pass places them:
#   enter  the `world_safe_locs` target of the areatrigger_teleport whose target map is the instance; several
#          -> the one whose source trigger (client AreaTrigger) is on the map the previous located row stands
#          on, nearest to that row
#   leave  the target of the instance's own exit trigger (source map = the instance) onto the destination map
#          the goto names, so arriving on that map is the completion
#   inside a row with no point of its own takes the entrance
# loc_source reuses the schema's enum: 'manual' for the entrance / exit (a rule-placed point, no LibRover
# zone), 'inherited' for the rows inside; a row nothing resolves is 'unresolved' and the fallback keeps it on
# the instance map.

ENTRANCE_PORTAL_YARDS = 40.0     # an Enter row stays only when the guide walked to the entrance trigger (2D)
INSTANCE_TRANSITIONS = []        # (guide, order, kind, instance map, how, map, x, y) of every row the pass placed


def load_teleport_targets(db_cmd):
    """`[(areatrigger id, target map, x, y)]` of every areatrigger_teleport, or None when the DB is unreadable."""
    rows = _db_rows(db_cmd, "SELECT t.ID, s.MapID, s.LocX, s.LocY FROM areatrigger_teleport t "
                            "JOIN world_safe_locs s ON s.ID = t.PortLocID ORDER BY t.ID;", 4)
    if rows is None:
        return None
    out = []
    for a, m, x, y in rows:
        try:
            out.append((int(a), int(m), float(x), float(y)))
        except ValueError:
            continue
    return out


def _nearest(cands, ref, pos):
    """The candidate `(id, map, x, y)` nearest `ref` `(x, y)` by `pos(c)`, else the lowest id."""
    if ref is None:
        return min(cands)
    return min(cands, key=lambda c: (math.hypot(pos(c)[0] - ref[0], pos(c)[1] - ref[1]), c))


def pick_entrance(targets, at_pos, instance_map, prev):
    """`(trigger, how)` entering `instance_map` from `prev` `(map, x, y)` (the previous located row) or `(None, why)`."""
    cands = [t for t in targets if t[1] == instance_map and (at_pos.get(t[0]) or (None,))[0] != instance_map]
    if not cands:
        return None, "no_entrance_trigger"
    on_prev = [t for t in cands if prev and (at_pos.get(t[0]) or (None,))[0] == prev[0]]
    if on_prev:
        return _nearest(on_prev, (prev[1], prev[2]), lambda c: at_pos[c[0]][1:]), "source_map" if len(cands) > 1 else "only"
    return min(cands), "lowest_id" if len(cands) > 1 else "only"


def pick_exit(targets, at_pos, instance_map, dest_map, prev):
    """`(trigger, how)` leaving `instance_map` for `dest_map` (None: any) near `prev` `(map, x, y)`, or `(None, why)`."""
    cands = [t for t in targets if (at_pos.get(t[0]) or (None,))[0] == instance_map and t[1] != instance_map
             and (dest_map is None or t[1] == dest_map)]
    if not cands:
        return None, "no_exit_trigger"
    near = (prev[1], prev[2]) if prev and (dest_map is None or prev[0] == dest_map) else None
    return _nearest(cands, near, lambda c: c[2:]), ("nearest" if near and len(cands) > 1 else "only" if len(cands) == 1 else "lowest_id")


def locate_instance_transitions(records, uimap_index, librover, overrides, targets):
    """Place the rows `parse_zygor_steps` marked `map_goto` / `inside_map` (module note above); returns a Counter.

    Runs before `inherit_locations` so the entrance row is not given the portal row's point. `targets` is
    `load_teleport_targets`' list, or None (then these rows are 'unresolved' and nothing is placed)."""
    counts = Counter()
    del INSTANCE_TRANSITIONS[:]
    at_pos = (uimap_index or {}).get("at_pos") or {}
    prev = {}               # (source, guide, faction) -> (map, x, y) of the last ordinary located row
    entrance = {}           # same key -> (instance map, x, y)
    rejected = {}           # key -> the instance whose enter row was dropped (its context is cleared)
    drop = set()

    def put(rec, map_id, x, y, how_src):
        rec.update({"map_id": map_id, "area_id": None, "world_x": round(x, 3), "world_y": round(y, 3),
                    "floor": 0, "loc_source": how_src, "loc_uimap": None})

    for rec in records:
        if not is_leveling_step(rec):
            continue
        key = (rec["source"], rec["guide"], rec.get("faction"))
        mg, inst = rec.get("map_goto"), rec.get("inside_map")
        if key in rejected:
            if inst == rejected[key]:
                # the rest of a dropped enter's context compiles as it did before the context existed
                rec.pop("inside_map", None)
                if mg is not None:
                    rec.pop("map_goto", None)
                    drop.add(id(rec))
                    del rejected[key]
                    counts["dropped_leave"] += 1
                continue
            del rejected[key]
        if mg is not None and mg["kind"] == "enter":
            trig, how = pick_entrance(targets, at_pos, inst, prev.get(key)) if targets is not None else (None, "nodb")
            dist = None
            if trig is not None:
                src, pv = at_pos.get(trig[0]), prev.get(key)
                if src and pv and src[0] == pv[0]:
                    dist = math.hypot(src[1] - pv[1], src[2] - pv[2])
            if dist is None or dist > ENTRANCE_PORTAL_YARDS:
                # the guide did not walk to the instance's portal (a Group Finder queue): no row, no context
                drop.add(id(rec))
                rejected[key] = inst
                counts["enter_dropped"] += 1
                continue
            how = "%s, %.1f yd from the previous row" % (how, dist)
        if mg is None and (inst is None or rec.get("loc_source") is not None or rec.get("coords")):
            if rec.get("map_id") is not None and rec.get("world_x") is not None and rec.get("loc_source") in ("zone", "manual"):
                prev[key] = (rec["map_id"], rec["world_x"], rec["world_y"])
            continue
        if mg is None:         # inside the instance, no point of its own: the entrance
            ent = entrance.get(key)
            if ent is not None and ent[0] == inst and (rec.get("npc_id") or rec.get("gameobject_id")):
                # a row with a target keeps the npc fallback (its spawn on the instance map); the entrance
                # is what the fallback uses when that finds nothing on the map
                rec["inside_entrance"] = list(ent)
                counts["inside_target"] += 1
            elif ent is not None and ent[0] == inst:
                put(rec, ent[0], ent[1], ent[2], "inherited")
                counts["inside"] += 1
                INSTANCE_TRANSITIONS.append((rec["guide"], rec["order"], "inside", inst, "entrance", *ent))
            else:
                rec["loc_source"] = "unresolved"
                counts["inside_unresolved"] += 1
            continue
        if targets is None:
            rec["loc_source"] = "unresolved"
            counts["nodb"] += 1
            continue
        if mg["kind"] != "enter":
            ui, _how = resolve_zone(mg["zone"], mg["map_hint"], rec["guide"], librover, overrides)
            dest = (uimap_index or {}).get("by_id", {}).get(ui, (None,))[0] if ui is not None else None
            trig, how = pick_exit(targets, at_pos, inst, dest, prev.get(key))
        if trig is None:
            rec["loc_source"] = "unresolved"
            rec["instance_transition_unresolved"] = how
            counts[mg["kind"] + "_unresolved"] += 1
            INSTANCE_TRANSITIONS.append((rec["guide"], rec["order"], mg["kind"], inst, "UNRESOLVED " + how, None, None, None))
            continue
        put(rec, trig[1], trig[2], trig[3], "manual")
        rec["instance_transition"] = {"kind": mg["kind"], "instance_map": inst, "trigger": trig[0], "how": how}
        counts[mg["kind"]] += 1
        INSTANCE_TRANSITIONS.append((rec["guide"], rec["order"], mg["kind"], inst, "areatrigger %d (%s)" % (trig[0], how),
                                    trig[1], trig[2], trig[3]))
        if mg["kind"] == "enter":
            entrance[key] = (trig[1], trig[2], trig[3])
        else:
            entrance.pop(key, None)
    if drop:
        records[:] = [r for r in records if id(r) not in drop]
    return counts


HUNT_DEDUPE_YARDS = 30.0
HUNT_SPAWN_RADIUS = 150.0
HUNT_SPAWN_LINK = 40.0
HUNT_SPAWN_MAX = 6


def _near(points, map_id, x, y, yards):
    return any(m == map_id and math.hypot(px - x, py - y) < yards for m, px, py in points)


def hunt_spawn_points(db_cmd, entries):
    """`entry -> [(map, x, y, z)]` of this server's creature spawns, or None when the world DB is unreadable."""
    w = tc_world(db_cmd)
    if w is None:
        return None
    return {e: [(s.map, s.x, s.y, s.z) for s in w.spawns("creature", e)] for e in entries}


def cluster_spawn_points(spawns, map_id, ox, oy):
    """Item 796: the hunt points of one entry's `spawns` `(map, x, y, z)` around the row's own point `(ox, oy)`.

    Spawns on the map within HUNT_SPAWN_RADIUS yd of the point, greedily linked at HUNT_SPAWN_LINK yd
    (nearest first), one `(x, y, z)` centroid per cluster; the cluster the row's own point joins is skipped.
    Nearest-first, a centroid within HUNT_DEDUPE_YARDS of the row or an earlier point dropped, at most HUNT_SPAWN_MAX.
    """
    near = sorted(((math.hypot(x - ox, y - oy), x, y, z) for m, x, y, z in spawns
                   if m == map_id and math.hypot(x - ox, y - oy) <= HUNT_SPAWN_RADIUS))
    clusters = [[(ox, oy, None)]]            # cluster 0 is the row's own point
    for _d, x, y, z in near:
        for c in clusters:
            if any(math.hypot(x - cx, y - cy) <= HUNT_SPAWN_LINK for cx, cy, _cz in c):
                c.append((x, y, z))
                break
        else:
            clusters.append([(x, y, z)])
    cents = []
    for c in clusters[1:]:
        cents.append((sum(p[0] for p in c) / len(c), sum(p[1] for p in c) / len(c), sum(p[2] for p in c) / len(c)))
    cents.sort(key=lambda p: math.hypot(p[0] - ox, p[1] - oy))
    out = []
    for x, y, z in cents:
        if math.hypot(x - ox, y - oy) < HUNT_DEDUPE_YARDS or any(math.hypot(x - a, y - b) < HUNT_DEDUPE_YARDS for a, b, _c in out):
            continue
        out.append((x, y, z))
        if len(out) >= HUNT_SPAWN_MAX:
            break
    return out


def apply_hunt_points(records, uimap_index, librover, overrides, db_cmd=None, used=None, spawn_loader=None):
    """Item 796: give every bound row `hunt_points` `[{idx, map_id, x, y, z, source}]` (zygor, else spawns).

    A zygor point is located like `locate_records` does a row (`resolve_zone` + `uimap_world`) and dropped when
    it does not resolve or lies within HUNT_DEDUPE_YARDS of the row's own point or an earlier point of the row.
    A bound row with an `npc_id` and no zygor point falls back to the creature's own spawns (needs `db_cmd`).
    Returns a Counter: zygor, spawns, unresolved, rows, nodb (rows that wanted the fallback and had no --db).
    """
    counts = Counter()
    wants = []
    for rec in records:
        if not (rec.get("bound") or rec.get("hunt_raw")) or not is_leveling_step(rec):
            continue
        own = []
        if rec.get("map_id") is not None and rec.get("world_x") is not None:
            own = [(rec["map_id"], rec["world_x"], rec["world_y"])]
        pts, seen = [], list(own)
        for h in rec.get("hunt_raw") or ():
            um = RXP_UIMAP_ZONE_RE.fullmatch(h["zone"] or "")
            if um:
                ui = int(um.group(1))       # a RestedXP point names its UiMap
            else:
                ui, _how = resolve_zone(h["zone"], h["floor"], rec["guide"], librover, overrides, used) if h["zone"] else (None, None)
            world = uimap_world(uimap_index, ui, h["x"], h["y"]) if ui is not None else None
            if world is None:
                counts["unresolved"] += 1
                continue
            m, wx, wy = world
            if _near(seen, m, wx, wy, HUNT_DEDUPE_YARDS):
                counts["deduped"] += 1
                continue
            seen.append((m, wx, wy))
            pts.append({"idx": len(pts), "map_id": m, "x": round(wx, 3), "y": round(wy, 3), "z": None, "source": "zygor"})
        rec["hunt_points"] = pts
        counts["zygor"] += len(pts)
        if not pts and rec.get("npc_id") and own:
            wants.append(rec)
    if wants:
        if db_cmd is None:
            counts["nodb"] += len(wants)
        else:
            loader = spawn_loader or hunt_spawn_points
            spawns = loader(db_cmd, {r["npc_id"] for r in wants})
            if spawns is None:
                counts["nodb"] += len(wants)
            else:
                for rec in wants:
                    cl = cluster_spawn_points(spawns.get(rec["npc_id"]) or (), rec["map_id"], rec["world_x"], rec["world_y"])
                    rec["hunt_points"] = [{"idx": i, "map_id": rec["map_id"], "x": round(x, 3), "y": round(y, 3),
                                           "z": round(z, 3), "source": "spawns"} for i, (x, y, z) in enumerate(cl)]
                    counts["spawns"] += len(cl)
    counts["rows"] = sum(1 for r in records if r.get("hunt_points"))
    return counts


def stale_overrides(overrides, used):
    """The override rows no step used - the file can shrink by these."""
    return [row for i, row in enumerate(overrides) if i not in used]


def inherit_locations(records):
    """A row without a point takes the place of the same step's first located row.

    A step is `(source, guide, faction, step order)`; nothing crosses a step. Deterministic (the
    first located row in record order) and idempotent (an inherited row is never a donor).
    Returns `(rows still unlocated, rows that inherited, distinct steps still unlocated)`.
    """
    donors = {}
    for rec in records:
        # (item 1069: an instance entrance / exit row is nobody's donor - its step-mates are not at the instance)
        if (is_leveling_step(rec) and rec.get("loc_source") in ("zone", "manual", "npc")
                and not rec.get("instance_transition")):
            donors.setdefault((rec["source"], rec["guide"], rec.get("faction"), rec["order"]), rec)
    inherited = unlocated = 0
    open_steps = set()
    for rec in records:
        if not is_leveling_step(rec) or rec.get("loc_source") is not None:
            continue
        donor = donors.get((rec["source"], rec["guide"], rec.get("faction"), rec["order"]))
        if donor is None:
            unlocated += 1
            open_steps.add((rec["source"], rec["guide"], rec.get("faction"), rec["order"]))
            continue
        rec.update({"map_id": donor["map_id"], "area_id": donor["area_id"],
                    "world_x": donor["world_x"], "world_y": donor["world_y"],
                    "floor": donor["floor"], "loc_source": "inherited",
                    "loc_uimap": donor.get("loc_uimap")})
        inherited += 1
    return unlocated, inherited, len(open_steps)


def unresolved_report(unresolved):
    """Printable lines: per guide, each unresolved (zone, floor) and its row count."""
    by_guide = defaultdict(list)
    for (guide, zone, floor), n in sorted(unresolved.items(), key=lambda kv: (kv[0][0], kv[0][1], -1 if kv[0][2] is None else kv[0][2])):
        by_guide[guide].append(f"{zone}/{'-' if floor is None else floor} x{n}")
    return [f"  {guide}: {', '.join(items)}" for guide, items in sorted(by_guide.items())]


# --- Roadmap item 505: Zygor markup in a name -------------------------------------------------

ZYP_NAME_COUNT_RE = re.compile(r"\s*#\d+#\s*")
# What the `|q` and `|goto` directives already carry in their own columns.
ZYP_NAME_COVERED_RE = re.compile(r"\|q\s+\d+(?:/\d+)?|\|goto\s+[^|]*")
ZYP_BARE_Q_RE = re.compile(r"\|q\s+(\d+)(?!\s*/)")


def split_zygor_name(raw):
    """`(name, leftover)` for a name field that may carry Zygor markup.

    `name` is the text before the first directive with its `#N#` counts removed (`the #4# Demons` -> `the Demons`) (None if
    nothing real remains). `leftover` is the original text when it holds a datum no column
    keeps - `|scenariogoal`, `|scenariostage`, `|complete`, `|only`, `|count`, `#N#`, ... (the
    caller files it in `guide_text`); None when `|q`/`|goto` were all that was cut, because
    the quest, objective and point have columns of their own.
    """
    if raw is None:
        return None, None
    head, sep, tail = raw.partition("|")
    counted = ZYP_NAME_COUNT_RE.search(head) is not None
    name = ZYP_NAME_COUNT_RE.sub(" ", head).strip()
    uncovered = bool(sep) and ZYP_NAME_COVERED_RE.sub("", sep + tail).strip() != ""
    return (name or None), (raw if (uncovered or counted) else None)


# --- Roadmap items 508, 745: step conditions (the shared table bot_condition) -------------------
#
# A Zygor line carries `|only if <expr>`, `|complete <expr>` and `|future`. The expression is Lua
# (Parser.lua:1513 MakeCondition); the server has no Lua, so it is compiled here to a tiny typed
# predicate: an OR of ANDs. Rows with the same (step_id, role, alt) are ANDed, the alts of one
# (step_id, role) are ORed. A test the server cannot evaluate is kept as kind='unparsed' with its
# text in `raw` - never dropped, never a compile failure.

COND_MAX_ALTS = 16
# A plain OR (a list of quests `haveq(a,b,...)`, a quoted range `'a-b'`) keeps every alternative up to this many; only an
# AND's product (the alternatives multiplied out) is held to COND_MAX_ALTS.
COND_MAX_OR_ALTS = 128
COND_TOKEN_RE = re.compile(
    r"""\s*(?:(?P<cmp>>=|<=|==|~=|>|<)|(?P<range>\d+-\d+)|(?P<num>\d+(?:\.\d+)?)"""
    r"""|(?P<str>"[^"]*"|'[^']*')|(?P<word>[A-Za-z_][A-Za-z0-9_.:]*)|(?P<p>[(),/]))""")
# A line that is only `only if <expr>` (Zygor writes it `|only if <expr>` - Parser.lua:2335-2343, a chunk with no
# goal before it, chunkcount==1, gates the STEP; the pipe-less spelling is accepted too). Item 508 shipped the
# pipe-less form only, which matched 1 of the 5128 such lines in the leveling guides.
ZYP_STANDALONE_ONLY_RE = re.compile(r"^\|?\s*only if\s+([^|]+?)\s*$")
ZYP_INLINE_COND_RE = re.compile(r"\|\s*(only if|complete)\s+([^|]*)")
# Item 895: a line that is only `|only <race/class list>` gates the step (step.requirement); the same chunk after a
# goal drops the goal line for a player the list does not match (Parser.lua:2366). `(?!if\s)` keeps `only if <expr>`
# out, and `only ifnot ...` / `only of ...` / `only not ...` (no `if` + whitespace) stay bare, which never match.
ZYP_STANDALONE_BARE_ONLY_RE = re.compile(r"^\|?\s*only\s+(?!if\s)([^|]+?)\s*$")
# ZGV:RaceClassMatch (ZygorGuidesViewer.lua:3108) compares an upper-cased entry with the player's race token
# (UnitRace's second return), class token, faction group or `RACE CLASS`; these are the race tokens (not the `if`
# expression's aliases, so `Earthen` or `DIDwarf` never match a bare entry).
BARE_RACE_TOKENS = {
    "HUMAN": (1,), "ORC": (2,), "DWARF": (3,), "NIGHTELF": (4,), "SCOURGE": (5,), "TAUREN": (6,), "GNOME": (7,),
    "TROLL": (8,), "GOBLIN": (9,), "BLOODELF": (10,), "DRAENEI": (11,), "WORGEN": (22,), "PANDAREN": (24, 25, 26),
    "NIGHTBORNE": (27,), "HIGHMOUNTAINTAUREN": (28,), "VOIDELF": (29,), "LIGHTFORGEDDRAENEI": (30,),
    "ZANDALARITROLL": (31,), "KULTIRAN": (32,), "DARKIRONDWARF": (34,), "VULPERA": (35,), "MAGHARORC": (36,),
    "MECHAGNOME": (37,), "DRACTHYR": (52, 70), "EARTHENDWARF": (84, 85), "HARANIR": (86, 91),
}


def bare_only_expr(text):
    """The condition text standing for a bare `|only <list>`: a `bareonly('<list>')` call, which COND_CALLS
    resolves with ZGV:RaceClassMatch's meaning (so it ANDs with any other `only` text)."""
    text = text.strip()
    q = '"' if "'" in text else "'"
    return "bareonly(%s%s%s)" % (q, text.replace(q, ""), q)


def _bare_only(tr, args):
    """ZGV:RaceClassMatchList of the list: comma entries OR; an entry is a race token, a class token, a faction
    (ALLIANCE/HORDE; NEUTRAL = the unchosen Pandaren) or `RACE CLASS`, a leading `!` negating it; anything else never
    matches (a negated one always does)."""
    nodes = []
    for entry in re.split(r"\s*,\s*", tr.string(args).strip()):
        fit = entry.upper()
        neg = fit.startswith("!")
        fit = fit[1:] if neg else fit
        for a, b in (("UNDEAD", "SCOURGE"), ("LFDRAENEI", "LIGHTFORGEDDRAENEI"),
                     ("HMTAUREN", "HIGHMOUNTAINTAUREN"), ("ZTROLL", "ZANDALARITROLL")):
            fit = fit.replace(a, b)
        parts = fit.split(" ")
        if fit in BARE_RACE_TOKENS:
            node = _or([_leaf("race", r) for r in BARE_RACE_TOKENS[fit]])
        elif fit in CLASS_NAME_BY_UPPER:
            node = _leaf("class", CLASS_IDS[CLASS_NAME_BY_UPPER[fit]])
        elif fit in ("ALLIANCE", "HORDE"):
            node = _leaf("faction", COND_FACTIONS[fit.lower()])
        elif fit == "NEUTRAL":
            node = _leaf("race", 24)
        elif len(parts) == 2 and parts[0] in BARE_RACE_TOKENS and parts[1] in CLASS_NAME_BY_UPPER:
            node = _and([_or([_leaf("race", r) for r in BARE_RACE_TOKENS[parts[0]]]),
                         _leaf("class", CLASS_IDS[CLASS_NAME_BY_UPPER[parts[1]]])])
        else:
            node = False
        nodes.append(_not(node) if neg else node)
    return _or(nodes)

ZYP_FUTURE_RE = re.compile(r"\|\s*future\b")
# Item 934: Zygor's `|havebuff [count ]name##spell` goal (Goal.lua GOALTYPES.havebuff: done when the player has the
# aura, with `count` applications) and `|petaction N` (fire pet-bar slot N of the unit the player controls; the named
# form `|petaction Tag Troll` carries no slot and is kept out of the column).
ZYP_HAVEBUFF_RE = re.compile(r"\|\s*havebuff\s+(?:(\d+)\s+)?[^|#]*##\s*(\d+)")
ZYP_PETACTION_RE = re.compile(r"\|\s*petaction\s+([^|]*?)\s*(?=\||$)")


def havebuff_conditions(line):
    """The `|complete` texts of a line's `|havebuff ...##spell` goals (`havebuff(51852)`, `havebuff(62552,3)`)."""
    out = []
    for count, spell in ZYP_HAVEBUFF_RE.findall(line):
        out.append("havebuff(%s,%s)" % (spell, count) if count and int(count) > 1 else "havebuff(%s)" % spell)
    return out


def step_havebuffs(lines):
    """`(conditions, quest)` of a step block: the `havebuff(spell[,count])` texts of its `|havebuff` goals
    (item 1054) and the first `|q N` / `|q N/M` of a line carrying one (None when there is none)."""
    conds, quest = [], None
    for ln in lines:
        got = havebuff_conditions(ln)
        if got:
            conds += [g for g in got if g not in conds]
            if quest is None:
                m = ZYP_QOBJ_RE.search(ln) or ZYP_BARE_Q_RE.search(ln)
                quest = int(m.group(1)) if m else None
    return conds, quest


ITEM_COUNT_RE = re.compile(r"^(?:collect|loot|buy)\s+(\d+)\s+[^|]*?##\d+", re.IGNORECASE)


def item_count_slot(line):
    """Zygor's leading count on a `collect|loot|buy N <name>##<item>` line, or None (no count).

    The count belongs to the line's first `##<item>`, which is the row's item (a swapped id keeps the
    count: `fix_collect_line` replaces only the id)."""
    m = ITEM_COUNT_RE.match(line.strip())
    return int(m.group(1)) if m and int(m.group(1)) > 0 else None


ZYP_ABILITY_RE = re.compile(r'^Use\s+the\s+(?:"([^"|]+)"|([^"|]+?))\s+ability(?:\s+next\s+to\s+([^|]+?))?\s*(?=\||$)', re.I)


def vehicle_ability_line(line):
    """Item 1176: `(ability name, npc name or None)` of a `Use the "<Ability>" ability [next to <NPC>]` line, else None."""
    m = ZYP_ABILITY_RE.match(line.strip())
    if not m:
        return None
    return (m.group(1) or m.group(2)).strip(" _"), (m.group(3) or "").strip() or None


def pet_action_slot(line):
    """Zygor's `|petaction N` slot (1-based) or None (no token, or the named form)."""
    m = ZYP_PETACTION_RE.search(line)
    if m and m.group(1).isdigit() and 1 <= int(m.group(1)) <= 10:
        return int(m.group(1))
    return None
# Alliance=0 / Horde=1 is ChrRaces.Alliance (checked in ChrRaces.db2) and TeamId.
COND_FACTIONS = {"alliance": 0, "horde": 1}
# word -> ChrRaces ids (ChrRaces.db2 via wowdb2; a race with a faction variant lists both, which
# parse_condition expands to an OR). Ids: 24/25/26 Pandaren, 52/70 Dracthyr, 84/85 Earthen,
# 86/91 Haranir.
COND_RACES = {
    "human": (1,), "orc": (2,), "dwarf": (3,), "nightelf": (4,), "undead": (5,), "scourge": (5,),
    "tauren": (6,), "gnome": (7,), "troll": (8,), "goblin": (9,), "bloodelf": (10,),
    "draenei": (11,), "worgen": (22,), "pandaren": (24, 25, 26), "nightborne": (27,),
    "highmountaintauren": (28,), "voidelf": (29,), "lightforgeddraenei": (30,),
    "zandalaritroll": (31,), "kultiran": (32,), "darkirondwarf": (34,), "vulpera": (35,),
    "magharorc": (36,), "mechagnome": (37,), "dracthyr": (52, 70), "earthen": (84, 85),
    "haranir": (86, 91),
    # Parser.lua:433 race_aliases (the addon's short spellings)
    "lfdraenei": (30,), "hmtauren": (28,), "ztroll": (31,), "didwarf": (34,), "mhorc": (36,),
    "kthuman": (32,), "mgnome": (37,), "mechagnome": (37,), "earthendwarf": (84, 85),
}
# Parser.lua:593 completedq / :664 haveq / :647 readyq: several arguments are an OR of each id.
COND_QUEST_FNS = {"completedq": "quest_completed", "haveq": "quest_active", "readyq": "quest_ready"}
# Parser.lua:798 curcount(currencyId) and :776 itemcount(...itemIds) (summed; one id only here).
COND_COUNT_FNS = {"curcount": "currency", "itemcount": "item"}

# --- Roadmap item 508 (typings): the names and numbers the new condition kinds need --------------
#
# Parser.lua:429 Faction.lua:422-430 standingnums: the standard reputation standings (the addon's own
# table is per reputation type and the names collide - Faction.lua:428 "too many conflicts" - so the
# standard 8 standings win: Neutral=4, Friendly=5, ...; a friendship faction's own 5 ranks
# is not modelled).
COND_STANDING = {"hated": 1, "hostile": 2, "unfriendly": 3, "neutral": 4, "friendly": 5,
                 "honored": 6, "revered": 7, "exalted": 8}
# Parser.lua:386 ChromieTime: UnitChromieTimeID -> the literal the guides compare with.
COND_CHROMIE = {"cata": 5, "tbc": 6, "wotlk": 7, "mop": 8, "wod": 9, "leg": 10, "sha": 14,
                "bfa": 15, "df": 16}
# Words that are never true for a bot: no covenant, garrison, follower or torghast state exists on the
# server (user 2026-10-13). Parser.lua:1203 covenantfeature, :1276 torghast, :862-876 hasbuilding/
# hasfollower/hasblueprint/garrisonlvl; Parser.lua:458-470 the covenant textureKit literals.
COND_NEVER_FNS = {"covenantfeature", "hasfollower", "torghast", "garrisonlvl", "hasbuilding", "hasblueprint"}
COND_NEVER_WORDS = {"nightfae", "kyrian", "venthyr", "necrolord", "false"}
class CondError(Exception):
    pass


# --- Roadmap item 745: one Lua parser for every Zygor condition ------------------------------------
#
# Zygor runs a guide `|only if` (Parser.lua:1513 MakeCondition) and a LibRover travel `cond`
# (Libs/LibRover-1.0/LibRover-1.0.lua:756 ParseDataCond) the same way: loadstring + setfenv. Only the
# name environment differs - ConditionEnv (Parser.lua:414; a miss falls through to _G, :1507) and
# LibRover's cond_env (LibRover-1.0.lua:745, __index=_G). So one Lua expression parser reads both, and
# one spelling table (COND_CALLS / _ident) maps every name of either environment to the same typed
# tests. Everything static is resolved HERE, before runtime (names -> ids, map-art -> PhaseIDs, event
# names -> game_event ids, named phases -> quest tests, server-less features -> constants), the way
# mmaps are generated offline: the server evaluates only live facts of the real Player.

COND_LUA_TOKEN_RE = re.compile(r"""\s*(?:
    (?P<num>\d+(?:\.\d+)?)
  | (?P<str>'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")
  | (?P<id>[A-Za-z_][A-Za-z_0-9]*(?:[.:][A-Za-z_][A-Za-z_0-9]*)*)
  | (?P<op>==|~=|!=|<=|>=|<|>|\(|\)|,|-)
)""", re.X)
COND_KEYWORDS = {"and", "or", "not"}


def tokenize_condition(text):
    """`[(kind, text)]` (Lua tokens, race/spec/class word runs grouped) or None outside the grammar. Never raises."""
    toks, pos, text = [], 0, text.strip()
    while pos < len(text):
        m = COND_LUA_TOKEN_RE.match(text, pos)
        if not m or m.end() == pos:
            return None
        pos = m.end()
        toks.append((m.lastgroup, m.group(m.lastgroup)))
    return _group_words(toks)


def _group_words(toks):
    """Parser.lua:1536-1551: `Troll Monk` / `Frost Mage` (adjacent bare words) -> `(Troll and Monk)`."""
    def bare(j):    # only race / spec / class words, as the addon's gsub patterns
        if j >= len(toks) or toks[j][0] != "id" or (j + 1 < len(toks) and toks[j + 1] == ("op", "(")):
            return False
        w = toks[j][1].lower()
        return w in COND_RACES or w in CLASS_BY_SEGMENT_LOWER or bool(COND_RESOLVER and COND_RESOLVER.spec(w))
    out, i = [], 0
    while i < len(toks):
        j = i
        while bare(j):
            j += 1
        if j - i < 2:
            out.append(toks[i])
            i += 1
            continue
        out.append(("op", "("))
        for k in range(i, j):
            if k > i:
                out.append(("id", "and"))
            out.append(toks[k])
        out.append(("op", ")"))
        i = j
    return out


class _CondParser:
    """Lua tokens -> AST: ('or', [..]) ('and', [..]) ('not', x) ('cmp', op, l, r) ('call', name, [args])
    ('id', name) ('num', n) ('str', s)."""

    def __init__(self, toks):
        self.t, self.i = toks, 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None)

    def take(self):
        tok = self.peek()
        self.i += 1
        return tok

    def parse(self):
        node = self.or_expr()
        if self.i != len(self.t):
            raise CondError("trailing tokens")
        return node

    def or_expr(self):
        parts = [self.and_expr()]
        while self.peek() == ("id", "or"):
            self.take()
            parts.append(self.and_expr())
        return parts[0] if len(parts) == 1 else ("or", parts)

    def and_expr(self):
        parts = [self.not_expr()]
        while self.peek() == ("id", "and"):
            self.take()
            parts.append(self.not_expr())
        return parts[0] if len(parts) == 1 else ("and", parts)

    def not_expr(self):
        if self.peek() == ("id", "not"):
            self.take()
            return ("not", self.not_expr())
        left = self.atom()
        kind, val = self.peek()
        if kind == "op" and val in ("==", "~=", "!=", "<", "<=", ">", ">="):
            self.take()
            return ("cmp", "~=" if val == "!=" else val, left, self.atom())
        return left

    def atom(self):
        kind, val = self.take()
        if kind == "op" and val == "(":
            node = self.or_expr()
            if self.take() != ("op", ")"):
                raise CondError("unbalanced parenthesis")
            return node
        if kind == "op" and val == "-" and self.peek()[0] == "num":
            v = self.take()[1]
            return ("num", -float(v) if "." in v else -int(v))
        if kind == "num":
            return ("num", float(val) if "." in val else int(val))
        if kind == "str":
            return ("str", re.sub(r"\\(.)", r"\1", val[1:-1]))
        if kind == "id" and val.lower() not in COND_KEYWORDS:
            if self.peek() != ("op", "("):
                return ("id", val)
            self.take()
            args = []
            if self.peek() != ("op", ")"):
                args.append(self.or_expr())
                while self.peek() == ("op", ","):
                    self.take()
                    args.append(self.or_expr())
            if self.take() != ("op", ")"):
                raise CondError("unbalanced call")
            return ("call", val, args)
        raise CondError("unexpected token")


def _test(kind, arg1=None, arg2=None, op=None, raw=None, arg3=None):
    return {"kind": kind, "arg1": arg1, "arg2": arg2, "arg3": arg3, "op": op, "negate": 0, "raw": raw}


# --- name resolution (item 508 typings) -----------------------------------------------------------
#
# A name in a condition (`zone("Dalaran L")`, `rep('The Aldor')`, `skill("Fishing")`) is resolved to an id
# HERE, from the client's DB2 tables, so the server never matches text. A name that does not resolve is
# reported and (without --allow-unresolved) fails the compile, like an unresolved zone; the manual rows
# for such a name live in condition-name-overrides.tsv beside this file.

NAME_OVERRIDES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "condition-name-overrides.tsv")
COND_NAME_KINDS = ("zone", "subzone", "faction", "skill")


def norm_name(name):
    """Case/space/apostrophe-insensitive key for a DB2 or guide name."""
    return re.sub(r"\s+", " ", (name or "").replace("’", "'")).strip().lower()


def norm_word(name):
    """The spec spelling the addon registers as a literal (Parser.lua:441 strips space . , - ')."""
    return re.sub(r"[ .,\-']", "", name or "").lower()


def load_name_overrides(path=NAME_OVERRIDES_FILE):
    """`[(kind, name, [ids], reason)]` from the manual file."""
    rows = []
    try:
        fh = open(path, encoding="utf-8")
    except OSError:
        return rows
    with fh:
        for n, line in enumerate(fh, 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            cols = line.rstrip("\n").split("\t")
            if len(cols) < 3 or cols[0] not in COND_NAME_KINDS or not re.fullmatch(r"(\d+(,\d+)*|none)", cols[2].strip()):
                raise SystemExit(f"{path}:{n}: want kind({'|'.join(COND_NAME_KINDS)})<TAB>name<TAB>id[,id..]|none<TAB>reason")
            rows.append((cols[0], cols[1].strip(), [] if cols[2].strip() == "none" else [int(x) for x in cols[2].split(",")],
                         cols[3].strip() if len(cols) > 3 else ""))
    return rows


class CondResolver:
    """Names -> ids for the condition parser. Built from plain dicts so a test needs no client data.

    * `zones` / `subzones`: normalised name -> [AreaTable ids]; `zone_fn(name)` may answer first (the
      LibRover/UiMap path that already places `|goto` zones). A zone or subzone name matches every area of
      that name, exactly the addon's text compare (Parser.lua:1340 `GetMinimapZoneText() == name`, :1345 the
      UiMap name), so it is an OR of them. A name with no area at all is unresolved unless a manual row
      says an id or `none` (= stays an `unparsed` row, on purpose).
    * `wmo_areas`: normalised name -> [WMOAreaTable ids]. The minimap text inside a building is its WMO area's
      name, so a `subzone` name no AreaTable row has is looked up here (`wmo_area`, the lowest id of that name;
      the server compares the names, so one row stands for every room of the name).
    * `factions` / `skills`: normalised name -> [ids]; ambiguous = unresolved (manual row decides).
    * `specs`: normalised word -> [(ChrSpecialization id, class id)]; `Frost` is the OR of every Frost
      spec, which is the addon's own meaning (the literal is true for the player's one spec of that name,
      Parser.lua:494-496), and `<Spec> <Class>` is narrowed by the class.
    """

    def __init__(self, zones=None, subzones=None, factions=None, skills=None, specs=None,
                 overrides=(), zone_fn=None, mapart=None, pois=None, wmo_areas=None):
        self.zones, self.subzones = zones or {}, subzones or {}
        self.wmo_areas = wmo_areas or {}
        self.mapart_rows = mapart or {}     # UiMapID -> [(PhaseID, UiMapArtID)] (UiMapXMapArt.db2)
        self.poi_rows = pois or {}          # AreaPOI id -> (PlayerConditionID, WorldStateExpressionID)
        self.factions, self.skills, self.specs = factions or {}, skills or {}, specs or {}
        self.zone_fn = zone_fn
        self.overrides = list(overrides)
        self.used = set()
        self.missing = Counter()   # (kind, name) -> uses that did not resolve

    def _override(self, kind, name):
        key = norm_name(name)
        for i, (k, n, ids, _r) in enumerate(self.overrides):
            if k == kind and norm_name(n) == key:
                self.used.add(i)
                return list(ids)
        return None

    def _miss(self, kind, name):
        self.missing[(kind, name)] += 1
        return None

    def _unique(self, kind, table, name):
        ov = self._override(kind, name)
        if ov is not None:
            return ov
        ids = sorted(set(table.get(norm_name(name), ())))
        return ids if len(ids) == 1 else self._miss(kind, name)

    def zone(self, name):
        """AreaTable ids for `zone("X")`: the addon compares the player's UiMap name (Parser.lua:1345), so
        every top-level area of that name counts (an OR); LibRover's own UiMap path narrows it first."""
        ov = self._override("zone", name)
        if ov is not None:
            return ov
        fn = sorted(set(self.zone_fn(name) or ())) if self.zone_fn else []
        if len(fn) == 1:
            return fn
        cands = sorted(set(self.zones.get(norm_name(name), ())))
        if cands:
            both = [c for c in cands if c in fn]
            return both if len(both) == 1 else cands
        stripped = strip_lone_capital(name)     # `Dalaran L`: a lone capital marks the expansion, not the area
        cands = sorted(set(self.zones.get(norm_name(stripped), ()))) if stripped else []
        return cands if len(cands) == 1 else self._miss("zone", name)

    def subzone(self, name):
        ov = self._override("subzone", name)
        if ov is not None:
            return ov
        ids = sorted(set(self.subzones.get(norm_name(name), ())))
        if ids or norm_name(name) in self.wmo_areas:
            return ids or None
        return self._miss("subzone", name)

    def wmo_area(self, name):
        """The lowest WMOAreaTable id named `name` (a room's minimap text), or None."""
        ids = self.wmo_areas.get(norm_name(name))
        return min(ids) if ids else None

    def faction(self, name):
        return self._unique("faction", self.factions, name)

    def skill(self, name):
        return self._unique("skill", self.skills, name)

    def spec(self, word, class_id=None):
        """`[ChrSpecialization id]` for a spec word (never a miss: an unknown word is just not a spec)."""
        return sorted({sid for sid, cid in self.specs.get(norm_word(word), ()) if class_id in (None, cid)})

    def mapart(self, uimap):
        """`[(PhaseID, UiMapArtID)]` of a UiMap: which phase shows which map art (item 745: a map-art phase)."""
        return self.mapart_rows.get(uimap, [])

    def poi(self, poi_id):
        """`(PlayerConditionID, WorldStateExpressionID)` that decide whether an AreaPOI is shown, or None."""
        return self.poi_rows.get(poi_id)

    def stale(self):
        return [row for i, row in enumerate(self.overrides) if i not in self.used]


COND_RESOLVER = None      # set by main() for a real compile; tests pass a CondResolver in
DEFAULT_OVER_CAP = Counter()   # `default` expansions that overflowed COND_MAX_ALTS (reported)


def set_cond_resolver(resolver):
    global COND_RESOLVER
    COND_RESOLVER = resolver


def load_cond_resolver(dbc_dir, uimap_index=None, librover=None, zone_overrides=()):
    """A CondResolver over the client DB2 tables (dev-tools/wowdb2), or None when they cannot be read."""
    repo = str(repo_root())
    reader = os.path.join(repo, "dev-tools", "wowdb2")
    if not os.path.isdir(reader) or not os.path.isdir(dbc_dir):
        return None
    if reader not in sys.path:
        sys.path.insert(0, reader)
    try:
        import wowdb2
        area = wowdb2.open_table("AreaTable")
        faction = wowdb2.open_table("Faction")
        spec = wowdb2.open_table("ChrSpecialization")
        skill = wowdb2.open_table("SkillLine")
        xart = wowdb2.open_table("UiMapXMapArt")
        areapoi = wowdb2.open_table("AreaPOI")
        wmo = wowdb2.open_table("WMOAreaTable")
    except (ImportError, OSError, KeyError):
        return None
    zones, subs, factions, skills, specs = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
    for aid, row in area.by_id.items():
        nm = norm_name(row.get("AreaName"))
        if not nm:
            continue
        subs[nm].append(int(aid))
        if not int(row.get("ParentAreaID") or 0):
            zones[nm].append(int(aid))
    for fid, row in faction.by_id.items():
        if row.get("Name"):
            factions[norm_name(row.get("Name"))].append(int(fid))
    for sid, row in skill.by_id.items():
        if row.get("DisplayName"):
            skills[norm_name(row.get("DisplayName"))].append(int(sid))
    for pid, row in spec.by_id.items():
        if row.get("Name"):
            specs[norm_word(row.get("Name"))].append((int(pid), int(row.get("ClassID") or 0)))

    mapart = defaultdict(list)
    for _xid, row in xart.by_id.items():
        mapart[int(row.get("UiMapID") or 0)].append((int(row.get("PhaseID") or 0), int(row.get("UiMapArtID") or 0)))

    # AreaPOI.db2 has no field names in this fork's layout: Field8 is the PlayerConditionID and Field10 the
    # WorldStateExpressionID (item 745, checked 2026-10-20: for every POI a condition uses - 6573, 6574, 7461,
    # 8794 - Field8 is a PlayerCondition row and a nonzero Field10 a WorldStateExpression row).
    pois = {int(pid): (int(row.get("Field8") or 0), int(row.get("Field10") or 0)) for pid, row in areapoi.by_id.items()}
    wmo_areas = defaultdict(list)
    for wid, row in wmo.by_id.items():
        nm = norm_name(row.get("AreaName"))
        if nm:
            wmo_areas[nm].append(int(wid))

    def zone_fn(name):
        # The LibRover/UiMap path that places `|goto` zones: a zone name -> its UiMaps -> their AreaIDs.
        if not librover or not uimap_index:
            return None
        floors = librover.get(name)
        if floors is None:
            stripped = strip_lone_capital(name)
            floors = librover.get(stripped) if stripped else None
        if not floors:
            return None
        ids = {uimap_index.get("area_by_id", {}).get(ui) for k, ui in floors.items() if k != "default"}
        ids.discard(0)
        ids.discard(None)
        return sorted(ids)

    return CondResolver(zones, subs, factions, skills, specs, load_name_overrides(), zone_fn, dict(mapart), pois,
                        dict(wmo_areas))


# --- the atom -> test tree -------------------------------------------------------------------------

def _unparsed(raw):
    return ("test", _test("unparsed", raw=raw))


def _leaf(kind, a1=None, a2=None, op=None, raw=None, a3=None):
    return ("test", _test(kind, a1, a2, op, raw, a3))


def _and(parts):
    """AND of test trees with constants folded (True drops out, False wins)."""
    rest = []
    for p in parts:
        if p is False:
            return False
        if p is not True:
            rest.append(p)
    return True if not rest else rest[0] if len(rest) == 1 else ("and", rest)


def _or(parts):
    rest = []
    for p in parts:
        if p is True:
            return True
        if p is not False:
            rest.append(p)
    return False if not rest else rest[0] if len(rest) == 1 else ("or", rest)


def _not(x):
    if isinstance(x, bool):
        return not x
    return x[1] if x[0] == "not" else ("not", x)


class _Num:
    """A numeric fact awaiting its comparison. `shape`: 'eq' (== / ~= only: class, faction, chromie time,
    UiMap, gender), 'level' (arg2 op), 'count' (arg1 + arg2 op), 'objective' (arg1, arg2, arg3 op).
    `words` maps a string/identifier right-hand side to the number; `bare` is the test of a bare use."""

    def __init__(self, kind, shape, a1=None, a2=None, words=None, bare=None):
        self.kind, self.shape, self.a1, self.a2, self.words, self.bare = kind, shape, a1, a2, words, bare


# Zygor's named phases (ZygorGuidesViewer.lua:5944-5987 InPhase), resolved before runtime:
# ('art', uimap, art) = `C_Map.GetMapArtID(uimap) == art` -> the PhaseIDs UiMapXMapArt gives that art;
# ('lua', text) = the addon's own quest/POI/level test, parsed by this same parser;
# ('never', why) = a state the server has no counterpart for.
COND_PHASES = {
    "olddarnassus": ("art", 62, 67), "oldsilithus": ("art", 81, 86), "oldsilithius": ("art", 81, 86),
    "oldblastedlands": ("art", 17, 18), "newblastedlands": ("art", 17, 628), "oldarathi": ("art", 14, 15),
    "newarathi": ("art", 14, 1137), "olddustwallow": ("art", 70, 75), "newdustwallow": ("art", 70, 498),
    "bfa": ("lua", "(Horde and QuestActiveOrComplete(50769)) or (Alliance and QuestActiveOrComplete(46728))"),
    "oldundercity": ("lua", "not completedq(51443,60361,46727,58983) or completedq(52758)"),
    "undercityooze": ("lua", "completedq(51443,60361,46727,58983) and not completedq(65655,65656) and not completedq(52758)"),
    "undercitycharred": ("lua", "completedq(65655,65656) and not completedq(52758)"),
    "olddarkshore": ("lua", "completedq(54411)"),
    "olduldum": ("lua", "completedq(50659)"),
    "oldvale": ("lua", "completedq(59024) or not (IsPOIActive(6573) or IsPOIActive(6574))"),
    "oldsilvermoon": ("lua", "level < 80 or not IsPOIActive(8794)"),
    "oldpeak": ("lua", "hasbuff(609811)"),
    "exilesreach": ("lua", "completedq(58418) or CurrentMapID == 1726 or CurrentMapID == 1409"),
    **{k: ("never", "warfront contribution state is not modelled") for k in (
        "warfrontarathiassault", "warfrontarathicontrol", "warfrontdarkshoreassault", "warfrontdarkshorecontrol")},
    **{k: ("never", "8.3 invasion map texture is not modelled") for k in (
        "ulduminvasionleft", "ulduminvasioncenter", "ulduminvasionright", "valeinvasionleftcenter",
        "valeinvasionleft", "valeinvasionright")},
}
# Parser.lua:583 isevent(name) / ZGV:FindEvent: the calendar name -> TrinityCore world.game_event eventEntry.
COND_EVENTS = {"love is in the air": 8, "darkmoon faire": 3}
# Functions and words with no server counterpart, folded before runtime (user 2026-10-13: no covenant,
# garrison, follower, torghast, toy or timeline state). False = never true; a number = its fixed value.
COND_CONSTANT_CALLS = {
    **{k: False for k in COND_NEVER_FNS},
    "covenant": False, "playerhastoy": False,                         # LibRover-1.0.lua:751 covenant
    "zgv.islegionon": False, "zgv.islegionremix": False, "zgv.islegionboatlock": False,
    "librover:isvindicaarin": False, "librover.isvindicaarin": False,
    "librover:iswintergraspcontrolled": False, "librover.cantrips:ready": False,
    "covenantnetwork": 0, "c_garrison.getgarrisoninfo": 0,             # LibRover-1.0.lua:752
    # Battle pets: a bot owns, levels and summons none (Parser.lua:739 haspet, :743 petlevel, :1170 activepet), so a
    # step gated on one (`|only if petlevel(3235) >= 25`) folds to never and is skipped.
    "haspet": False, "activepet": False, "petlevel": 0,
    # A Grand Commendation's doubled reputation gain (`ZGV:GetReputation(name).hasBonus`, Faction.lua:617
    # hasBonusRepGain): the commendation spell is a Dummy effect and the server never sets the bonus.
    "repbonus": False,
}
# The prefixes that only name the environment a call resolves in (ConditionEnv, _G).
COND_ENV_PREFIXES = ("zgv.parser.conditionenv.", "zgv.parser.conditionenv:", "_g.")
CLASS_BY_SEGMENT_LOWER = {k.lower(): v for k, v in CLASS_BY_SEGMENT.items()}
COND_FACTION_WORDS = {"alliance": COND_FACTIONS["alliance"], "horde": COND_FACTIONS["horde"]}


class _CondTranslator:
    """AST -> True | False | test tree | _Num | literal. A name outside the table raises CondError (the whole
    expression becomes one `unparsed` row)."""

    def __init__(self, ctx=None):
        self.ctx = ctx or {}
        self.depth = 0

    def boolean(self, v):
        if isinstance(v, bool) or (isinstance(v, tuple) and v and v[0] in ("test", "and", "or", "not")):
            return v
        if isinstance(v, _Num) and v.bare is not None:
            return v.bare
        raise CondError("value used as a boolean")

    def value(self, ast):
        kind = ast[0]
        if kind in ("num", "str"):
            return ast[1]
        if kind == "or":
            return _or([self.boolean(self.value(a)) for a in ast[1]])
        if kind == "and":
            return _and([self.boolean(self.value(a)) for a in ast[1]])
        if kind == "not":
            return _not(self.boolean(self.value(ast[1])))
        # an atom the table cannot type stays ONE `unparsed` test holding its own text; the rest is typed
        try:
            if kind == "cmp":
                return self.compare(ast[1], self.value(ast[2]), self.value(ast[3]))
            if kind == "id":
                if ast[1] in ("true", "false"):        # Lua literals (case-sensitive; `TRUE` is a name)
                    return ast[1] == "true"
                return self.ident(_cond_name(ast[1]))
            return self.call(_cond_name(ast[1]), ast[2])
        except CondError:
            if self.depth:
                raise
            return _unparsed(_lua_text(ast))

    def compare(self, op, left, right):
        if isinstance(right, _Num) and not isinstance(left, _Num):
            left, right, op = right, left, {"<": ">", ">": "<", "<=": ">=", ">=": "<="}.get(op, op)
        if left is False or right is False:     # a server-less feature (covenant, garrison) compared: never true
            return False
        if not isinstance(left, _Num):
            if isinstance(left, (bool, tuple)) or isinstance(right, (bool, tuple, _Num)) \
                    or isinstance(left, str) != isinstance(right, str):
                raise CondError("comparison of mixed values")
            return {"==": left == right, "~=": left != right, "<": left < right, "<=": left <= right,
                    ">": left > right, ">=": left >= right}[op]
        if isinstance(right, str) and left.words is not None:
            right = left.words.get(right.lower(), right)
        if isinstance(right, float) and right.is_integer():
            right = int(right)
        elif isinstance(right, float) and left.shape == "level":
            # Item 743: the level is a whole number, so `level < 10.50` is `level <= 10`.
            fl = math.floor(right)
            if op == "==":
                return False
            if op == "~=":
                return True
            op, right = ("<=", fl) if op in ("<", "<=") else (">=", fl + 1)
        if not isinstance(right, int) or isinstance(right, bool):
            raise CondError("comparison with a non-number")
        if left.shape == "sum":
            # several items summed (Parser.lua:776 itemcount): only "any of them held" (sum > 0) and "none held"
            # (sum == 0) are an OR / AND of the one-item tests; a sum against any other number is not.
            have = {(">", 0): True, (">=", 1): True, ("~=", 0): True, ("==", 0): False, ("<", 1): False, ("<=", 0): False}
            any_held = have.get((op, right))
            if any_held is None:
                raise CondError("a sum of items compared with a number other than 0 or 1")
            tests = [_leaf(left.kind, i, 0, ">") for i in left.a1]
            return _or(tests) if any_held else _and([_not(t) for t in tests])
        if left.shape == "eq":
            if op not in ("==", "~="):
                raise CondError("ordered comparison of an equality fact")
            t = _leaf(left.kind, right)
            return _not(t) if op == "~=" else t
        if left.shape == "level":
            if not -2**31 <= right < 2**31:
                raise CondError("a number outside the arg2 column")
            return _leaf(left.kind, None, right, op)
        if left.shape == "count":
            return _leaf(left.kind, left.a1, right, op)
        return _leaf(left.kind, left.a1, left.a2, op, a3=right)

    def ident(self, name):
        R = COND_RESOLVER
        if name in COND_NEVER_WORDS:
            return False
        if name in CLASS_BY_SEGMENT_LOWER:
            return _leaf("class", CLASS_BY_SEGMENT_LOWER[name])
        if name in COND_FACTION_WORDS:
            return _leaf("faction", COND_FACTION_WORDS[name])
        if name in COND_RACES:
            return _or([_leaf("race", r) for r in COND_RACES[name]])
        if name in ("level", "intlevel"):                       # Parser.lua:487
            return _Num("level", "level")
        if name in ("currentmapid", "zgv.currentmapid"):        # LibRover data_items: the player's UiMap
            return _Num("ui_map", "eq")
        if name in COND_STANDING:
            return COND_STANDING[name]
        if name in COND_CHROMIE:
            return COND_CHROMIE[name]
        if name == "questpossible":
            return self.call(name, [])
        if name in ("walking", "iswalking", "indoors", "isindoors", "inscenario", "invehicle", "chromietime"):
            return self.call(name, [])                          # Parser.lua:1530 a bare function name is a call
        specs = R.spec(name) if R else []
        if specs:   # a bare spec word: the player's spec is one of the specs of that name (Parser.lua:494-496)
            return _or([_leaf("spec", s) for s in specs])
        raise CondError("identifier " + name)

    def ints(self, args):
        vals = [self.value(a) for a in args]
        if not vals or not all(isinstance(v, int) and not isinstance(v, bool) for v in vals):
            raise CondError("arguments other than integers")
        return vals

    def quest_ids(self, args):
        """`completedq` / `haveq` arguments: ids, or a quoted `'a-b'` range of ids (Parser.lua:295 ParseRanges,
        :605 / :673); a quoted `"q/obj"` is not one of them."""
        out = []
        for a in args:
            v = self.value(a)
            if isinstance(v, int) and not isinstance(v, bool):
                out.append(v)
                continue
            m = re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)\s*", v) if isinstance(v, str) else None
            if not m or int(m.group(1)) > int(m.group(2)):
                raise CondError("quest argument other than an id or a range")
            out.extend(range(int(m.group(1)), int(m.group(2)) + 1))
        if not out:
            raise CondError("no quest ids")
        return out

    def string(self, args):
        if len(args) != 1 or args[0][0] != "str":
            raise CondError("argument other than one string")
        return args[0][1]

    def call(self, name, args):
        R = COND_RESOLVER
        fn = COND_CALLS.get(name)
        if fn is not None:
            return fn(self, args)
        if name in COND_CONSTANT_CALLS:
            return COND_CONSTANT_CALLS[name]
        if name == "select":        # select(2, UnitClass('player')) == 'WARRIOR'
            if len(args) == 2 and args[0] == ("num", 2) and args[1][0] == "call" and _cond_name(args[1][1]) == "unitclass":
                return _Num("class", "eq", words=CLASS_BY_SEGMENT_LOWER)
            raise CondError("select")
        if name in ("zone", "subzone"):
            nm = self.string(args)
            ids = None if R is None else (R.zone(nm) if name == "zone" else R.subzone(nm))
            if not ids and name == "subzone" and R is not None and R.wmo_area(nm):
                return _leaf("wmo_area", R.wmo_area(nm))
            if not ids:
                raise CondError("unresolved " + name)
            return _or([_leaf("area_zone" if name == "zone" else "area_sub", i) for i in ids])
        if name in ("rep", "skill", "hasprof"):
            nm = self.string(args[:1])
            ids = None if R is None else (R.faction(nm) if name == "rep" else R.skill(nm))
            if not ids:
                raise CondError("unresolved " + name)
            if name == "rep":           # Parser.lua:506: the standing by name (COND_STANDING)
                return _Num("reputation_rank", "count", ids[0], words=COND_STANDING)
            if name == "skill":         # :526
                return _Num("skill", "count", ids[0])
            n = self.ints(args[1:]) if len(args) == 2 else None          # :537 hasprof(name[, level])
            return _leaf("skill", ids[0], n[0], ">=") if n else _leaf("skill", ids[0], 0, ">")
        if name in ("zgv.inphase", "inphase"):
            return self.phase(self.string(args))
        if name in ("isevent", "zgv:findevent", "findevent"):
            ev = COND_EVENTS.get(self.string(args).lower())
            if ev is None:
                raise CondError("event not in COND_EVENTS")
            return _leaf("game_event", ev)
        raise CondError("function " + name)

    def phase(self, name):
        key = re.sub(r"\s+", "", name).lower()
        got = COND_PHASES.get(key)
        if got is None:
            raise CondError("phase " + name)
        if got[0] == "never":
            return False
        if got[0] == "lua":
            if self.depth > 3:
                raise CondError("phase recursion")
            self.depth += 1
            try:
                toks = tokenize_condition(got[1])
                return self.boolean(self.value(_CondParser(toks).parse()))
            finally:
                self.depth -= 1
        _k, uimap, art = got
        rows = COND_RESOLVER.mapart(uimap) if COND_RESOLVER is not None else None
        if not rows:
            raise CondError("no UiMapXMapArt rows")
        mine = sorted({ph for ph, a in rows if a == art and ph})
        if mine:
            return _or([_leaf("phase", p) for p in mine])
        if not any(a == art and not ph for ph, a in rows):
            raise CondError("art not of this UiMap")
        # the art without a phase is the default: shown while none of the other arts' phases is
        return _not(_or([_leaf("phase", p) for p in sorted({ph for ph, a in rows if a != art and ph})]))


def _lua_text(ast):
    """The Lua text of an AST node (an `unparsed` row's raw)."""
    kind = ast[0]
    if kind == "num":
        return str(ast[1])
    if kind == "str":
        return ('"%s"' if "'" in ast[1] else "'%s'") % ast[1]
    if kind == "id":
        return ast[1]
    if kind == "call":
        return ast[1] + "(" + ",".join(_lua_text(a) for a in ast[2]) + ")"
    if kind == "cmp":
        return _lua_text(ast[2]) + " " + ast[1] + " " + _lua_text(ast[3])
    if kind == "not":
        return "not " + _lua_text(ast[1])
    return "(" + (" %s " % kind).join(_lua_text(a) for a in ast[1]) + ")"


def _cond_name(raw):
    low = raw.lower()
    for p in COND_ENV_PREFIXES:
        if low.startswith(p):
            low = low[len(p):]
    return low


def _quests(kind, combine=_or, ranges=False):
    return lambda tr, args: combine([_leaf(kind, i) for i in (tr.quest_ids(args) if ranges else tr.ints(args))])


def _one_int(kind):
    def fn(tr, args):
        return _leaf(kind, tr.ints(args)[-1])
    return fn


def _aura(tr, args):     # Parser.lua:544 hasbuff(spell[, count]); LibRover GetPlayerAuraBySpellID(spell)
    vals = [tr.value(a) for a in args]
    if not vals or len(vals) > 2:
        raise CondError("aura arguments")
    v = vals[0]
    m = re.fullmatch(r"(?:spell:)?(\d+)", v.strip()) if isinstance(v, str) else None
    spell = v if isinstance(v, int) else int(m.group(1)) if m else None
    if spell is None:
        raise CondError("aura spell")
    if len(vals) == 2:
        if not isinstance(vals[1], int):
            raise CondError("aura count")
        return _leaf("aura", spell, vals[1], ">=")
    return _leaf("aura", spell)


def _achieved(tr, args):    # Parser.lua:700 achieved(id[, criterion])
    ids = tr.ints(args)
    if len(ids) > 2:
        raise CondError("achieved arguments")
    return _leaf("achievement", ids[0], ids[1] if len(ids) == 2 else None)


def _questpossible(tr, args):
    q = tr.ints(args)[0] if args else tr.ctx.get("quest_id")
    if not q:
        raise CondError("questpossible without a quest")
    return _leaf("quest_active", q)


def _num(kind, shape, words=None, bare=None, nargs=0):
    def fn(tr, args):
        a = tr.ints(args) if nargs else []
        if len(a) != nargs:
            raise CondError(kind + " arguments")
        b = bare(a) if callable(bare) else bare
        return _Num(kind, shape, *(a + [None, None])[:2], words=words, bare=b)
    return fn


def _area_poi(tr, args):
    """An AreaPOI is active while its PlayerCondition and WorldStateExpression hold (both DB2 ids TrinityCore
    evaluates itself: ConditionMgr::IsPlayerMeetingCondition / IsMeetingWorldStateExpression), resolved here."""
    poi = tr.ints(args)[-1]
    got = COND_RESOLVER.poi(poi) if COND_RESOLVER is not None else None
    if got is None:
        raise CondError("AreaPOI %d not resolved" % poi)
    pc, wse = got
    return _and([_leaf("player_condition", pc) if pc else True, _leaf("world_state_expression", wse) if wse else True])


def _raceclass(tr, args):   # ZGV:RaceClassMatch('WARRIOR' | 'VOIDELF')
    w = tr.string(args).lower()
    if w in CLASS_BY_SEGMENT_LOWER:
        return _leaf("class", CLASS_BY_SEGMENT_LOWER[w])
    if w in COND_RACES:
        return _or([_leaf("race", r) for r in COND_RACES[w]])
    raise CondError("RaceClassMatch word")


def _no_args(kind):
    def fn(tr, args):
        if args:
            raise CondError(kind + " takes no arguments")
        return _leaf(kind)
    return fn


def _inscenario(tr, args):   # Parser.lua:964: in a scenario (no id = any)
    return _leaf("in_scenario", tr.ints(args)[0]) if args else _leaf("in_scenario")


def _scenariocriteria(tr, args):
    """`scenariocriteria(step, tree[, max])`: the RestedXP `.scenario` goal. arg1 = ScenarioStep id, arg2 = the
    CriteriaTree id of the step's criterion (0 = test the whole step), arg3 = the quantity the goal needs or NULL.
    True while the bot's scenario is the step's, and the step is done, a later step is current, or the criterion's
    tree is complete (progress >= arg3 when given)."""
    vals = tr.ints(args)
    if len(vals) not in (2, 3):
        raise CondError("scenariocriteria arguments")
    return _leaf("scenario_criteria", vals[0], vals[1], None, None, vals[2] if len(vals) == 3 else None)


def _itemcount(tr, args):   # Parser.lua:776 itemcount(...): the summed count of the items
    ids = tr.ints(args)
    if len(ids) == 1:
        return _Num("item", "count", ids[0], bare=_leaf("item", ids[0], 0, ">"))
    return _Num("item", "sum", tuple(ids), bare=_or([_leaf("item", i, 0, ">") for i in ids]))


def _countremains(tr, args):  # Parser.lua:586 countremains(quest, objective) <op> n
    q, o = tr.ints(args)
    return _Num("objective_remaining", "objective", q, o)


# Every call of either environment -> its typed test. Guide names are Parser.lua's ConditionEnv
# (lower-cased, :1507); LibRover names are LibRover-1.0.lua:745-753 cond_env; the rest is the WoW API
# both fall through to (_G).
COND_CALLS = {
    # quests: Parser.lua:593 completedq / :623 completedallq / :664 haveq / :647 readyq (several ids = OR)
    "completedq": _quests("quest_completed", ranges=True), "completedallq": _quests("quest_completed", _and),
    "haveq": _quests("quest_active", ranges=True), "readyq": _quests("quest_ready"),
    "playercompletedquest": _quests("quest_completed"), "isquestflaggedcompleted": _quests("quest_completed"),
    "c_questlog.isquestflaggedcompleted": _quests("quest_completed"),
    "playerisonquest": _quests("quest_active"), "c_questlog.isonquest": _quests("quest_active"),
    "c_questlog.getlogindexforquestid": _quests("quest_active"),
    "questactiveorcomplete": lambda tr, a: _or([_leaf("quest_active", i) for i in tr.ints(a)]
                                               + [_leaf("quest_completed", i) for i in tr.ints(a)]),
    "questpossible": _questpossible,
    # the player
    "playerlevel": lambda tr, a: _Num("level", "level"), "unitlevel": lambda tr, a: _Num("level", "level"),
    "unitfactiongroup": lambda tr, a: _Num("faction", "eq", words=COND_FACTION_WORDS),
    "unitchromietimeid": lambda tr, a: _Num("chromie_time", "eq"),
    # the bot's Bot.ChromieTime.Expansion policy resolves to this UIChromieTimeExpansionInfo id (RestedXP `.chromietime N`)
    "chromiepolicy": lambda tr, a: _leaf("chromie_policy", tr.ints(a)[0]),
    "chromietime": _num("chromie_time", "eq", words=COND_CHROMIE, bare=_leaf("chromie_time")),   # :1223
    "unitsex": lambda tr, a: _Num("gender", "eq"),
    "getmoney": lambda tr, a: _Num("money", "level"),                  # _G.GetMoney(): copper carried
    "bareonly": _bare_only,
    "zgv:raceclassmatch": _raceclass, "raceclassmatch": _raceclass, "raceclass": _raceclass,
    "hasbuff": _aura, "havebuff": _aura,
    "c_unitauras.getplayeraurabyspellid": _aura, "getplayeraurabyspellid": _aura,
    "isspellknown": _one_int("spell_known"), "isplayerspell": _one_int("spell_known"),
    "knowspell": _one_int("spell_known"),                                                      # :735
    "achieved": _achieved, "librover.hasachievement": _achieved, "hasachievement": _achieved,
    "walking": _no_args("walking"), "iswalking": _no_args("walking"),                          # :490/927
    "indoors": _no_args("indoors"), "isindoors": _no_args("indoors"),                          # :772
    "heroic_dung": _no_args("heroic_dung"),      # item 1162: the dungeon is run on heroic difficulty
    "invehicle": _no_args("in_vehicle"),                                                       # :1227
    "inscenario": _inscenario,
    "scenariocriteria": _scenariocriteria,
    # an AreaTable id the player's zone / subarea is (the RestedXP `.subzoneskip id`)
    "areazone": _one_int("area_zone"), "areasub": _one_int("area_sub"),
    # items, currencies, reputation: Parser.lua:776 itemcount / :798 curcount / :802 curmax / :1216 renown
    "itemcount": _itemcount,
    "curcount": _num("currency", "count", bare=lambda a: _leaf("currency", a[0], 0, ">"), nargs=1),
    "curmax": _num("currency_max", "count", nargs=1),
    "factionrenown": _num("renown", "count", nargs=1),
    "friendrep": _num("reputation_value", "count", nargs=1),
    "countremains": _countremains,
    # the world: an area POI (LibRover ZGV:IsPOIActive(poi) / ConditionEnv areapoi(uimap, poi))
    "zgv:ispoiactive": _area_poi, "ispoiactive": _area_poi, "areapoi": _area_poi,
}


def _contradicts(alt):
    seen = {}
    for t in alt:
        k = (t["kind"], t["arg1"], t["arg2"], t["arg3"], t["op"], t["raw"])
        if seen.setdefault(k, t["negate"]) != t["negate"] and t["kind"] != "unparsed":
            return True
    return False


def _dnf(node, neg):
    kind = node[0]
    if kind == "not":
        return _dnf(node[1], not neg)
    if kind == "test":
        return [[dict(node[1], negate=(node[1]["negate"] ^ 1) if neg else node[1]["negate"])]]
    parts = [_dnf(c, neg) for c in node[1]]
    if (kind == "and") != neg:
        acc = [[]]
        for part in parts:
            # an alternative holding a test and its negation is never true: pruned as it is built
            acc = [a + b for a in acc for b in part if not _contradicts(a + b)]
            if len(acc) > COND_MAX_ALTS:
                raise CondError("too many alternatives")
        return acc
    acc = [alt for part in parts for alt in part]
    if len(acc) > COND_MAX_OR_ALTS:
        raise CondError("too many alternatives")
    return acc


# Lua spellings the parser has no syntax for -> the call it knows.
def _raceclass_table(m):   # Item 743: raceclass{'a','b'} is raceclass('a') or raceclass('b')
    words = re.findall(r"""['"]([A-Za-z]+)['"]""", m.group(1))
    return "(" + " or ".join("raceclass('%s')" % w for w in words) + ")" if words else m.group(0)


COND_LUA_REWRITES = (
    (re.compile(r"\braceclass\s*\{([^}]*)\}"), _raceclass_table),
    (re.compile(r"_G\s*\[\s*['\"]UnitSex['\"]\s*\]"), "UnitSex"),
    (re.compile(r"ZGV\s*:\s*GetReputation\s*\(\s*(\d+)\s*\)\s*\.\s*friendRep"), r"friendrep(\1)"),
    (re.compile(r"""ZGV\s*:\s*GetReputation\s*\(\s*("[^"]*"|'[^']*'|\d+)\s*\)\s*\.\s*hasBonus"""), r"repbonus(\1)"),
    # a quest call whose ids the guide's template never filled in (`completedq(,,,)`): Lua cannot load it, so it is
    # never true
    (re.compile(r"\b(?:completedq|haveq|readyq)\s*\(\s*(?:,\s*)*\)"), "false"),
)
# A LibRover `cond=function() ... end` body (data.lua / data_items.lua): `local c = ZGV.Parser.ConditionEnv`
# names ConditionEnv, `local m = ZGV.CurrentMapID` the player's UiMap, and the expression follows `return`.
COND_LOCAL_ENV_RE = re.compile(r"\blocal\s+(\w+)\s*=\s*ZGV\.Parser\.ConditionEnv\b\s*")
COND_LOCAL_MAP_RE = re.compile(r"\blocal\s+(\w+)\s*=\s*ZGV\.CurrentMapID\b\s*")


def _prepare(text):
    s = text.strip()
    for rx, rep in COND_LUA_REWRITES:
        s = rx.sub(rep, s)
    envs = COND_LOCAL_ENV_RE.findall(s)
    s = COND_LOCAL_ENV_RE.sub("", s)
    maps = COND_LOCAL_MAP_RE.findall(s)
    s = COND_LOCAL_MAP_RE.sub("", s)
    for a in envs:
        s = re.sub(rf"\b{a}\.", "", s)
    for m in maps:
        s = re.sub(rf"\b{m}\b", "CurrentMapID", s)
    return re.sub(r"^\s*return\s+", "", s).strip()


def compile_condition(text, ctx=None):
    """A Zygor condition (guide `|only if` or LibRover `cond`) -> True | False | rows
    `{alt, kind, arg1, arg2, arg3, op, negate, raw}`.

    True = no condition left, False = never true (both folded before runtime). Rows are an OR of ANDs:
    rows of one `alt` are ANDed, the alts are ORed; `not` is pushed onto the tests (`negate`). A name outside
    COND_CALLS, an over-deep nesting or a DNF over COND_MAX_ALTS alternatives turns the WHOLE expression
    into one `unparsed` row holding the text. Never raises. `ctx` carries the record's `quest_id` for a bare
    `questpossible`. Names resolve through COND_RESOLVER (set_cond_resolver); without one a name is unparsed.
    """
    text = (text or "").strip()
    if not text:
        return True
    try:
        toks = tokenize_condition(_prepare(text))
        if not toks:
            raise CondError("untokenizable")
        tr = _CondTranslator(ctx)
        tree = tr.boolean(tr.value(_CondParser(toks).parse()))
        if isinstance(tree, bool):
            return tree
        alts = _dnf(tree, False)
        if not alts:
            return False
    except (CondError, RecursionError, ValueError, TypeError, IndexError):
        return [dict(_test("unparsed", raw=text), alt=0)]
    return _alt_rows(alts)


def _alt_rows(alts):
    """DNF alternatives (lists of tests) -> rows: each alt's repeated tests and repeated alts dropped."""
    rows, seen = [], set()
    for alt in alts:
        key, tests = [], []
        for t in alt:
            k = (t["kind"], t["arg1"], t["arg2"], t["arg3"], t["op"], t["negate"], t["raw"])
            if k not in key:
                key.append(k)
                tests.append(t)
        if tuple(key) in seen:
            continue
        seen.add(tuple(key))
        for t in tests:
            rows.append(dict(t, alt=len(seen) - 1))
    return rows


def and_event_gate(rows, events):
    """Condition rows (an OR of ANDs by `alt`) ANDed with "one of `events` is active" -> rows.

    The gate of an event-only target (tc-probe's `event_only`): its `game_event` leaves go through the same
    tree and DNF as a parsed condition. No rows = no condition, so the result is the event gate alone.
    Raises CondError when the product exceeds COND_MAX_ALTS.
    """
    alts = defaultdict(list)
    for r in rows:
        alts[r["alt"]].append(("test", {k: r.get(k) for k in ("kind", "arg1", "arg2", "arg3", "op", "negate", "raw")}))
    have = _or([_and(a) for _alt, a in sorted(alts.items())]) if alts else True
    return _alt_rows(_dnf(_and([have, _or([_leaf("game_event", e) for e in sorted(events)])]), False))


def parse_condition(text, ctx=None):
    """compile_condition for a guide line: no condition = no rows, never true = one `never` row."""
    got = compile_condition(text, ctx)
    if got is True:
        return []
    if got is False:
        return [dict(_test("never", raw=text.strip()), alt=0)]
    return got


def _and_text(exprs):
    return exprs[0] if len(exprs) == 1 else " and ".join("(%s)" % e for e in exprs)


# A line that is not a goal of its own (Goal.lua numbers goals; these set up the step instead).
ZYP_NON_GOAL_RE = re.compile(
    r"^(\||only\b|label\b|next\b|step\b|stickystart\b|stickystop\b|sticky\b|stickyif\b|condition_|"
    r"leechsteps|title\b|map\b|path\b)")
# `|sticky`, `|sticky saved`, `|sticky only` (Parser.lua:2121-2147, :2420); not `stickystart`.
ZYP_STICKY_RE = re.compile(r"\|\s*sticky(?![A-Za-z0-9_])")
# Item 798: `stickystart "Kobold_Diggers"` / `stickystop "L"` (Parser.lua:2028-2048; one guide line is unquoted).
ZYP_STICKY_SPAN_RE = re.compile(r"^sticky(start|stop)\b\s*(.*)$")
# `label "Kobold_Diggers"` - the step's label (Parser.lua:1763 assign_label_from).
ZYP_LABEL_LINE_RE = re.compile(r"^label\s+(.+?)\s*$")
# Item 746: the step's travel options. `|notravel` is the goal's (Parser.lua:2234 waypoint_notravel ->
# Pointer.lua direct=true -> Node.lua:146 one forced start->end link); `|travelcfg <field>,<value>` and
# `|nohearth` (= use_hearth false) are the step's (Parser.lua:2513-2520 step.travelcfg -> Waypoints.lua:226
# LibRover cfgNodeStepOverride).
ZYP_NOTRAVEL_RE = re.compile(r"\|\s*notravel(?![A-Za-z0-9_])")
ZYP_TRAVELCFG_RE = re.compile(r"\|\s*(?:travelcfg\s+([^,|]+),([^|]+)|nohearth(?![A-Za-z0-9_]))")


def block_travelcfg(lines):
    """A step's `travelcfg` as `field=0|1` pairs sorted by field, comma-joined, or None.

    The last value of a field wins, as in Parser.lua (a later `|travelcfg` overwrites the key)."""
    cfg = {}
    for line in lines:
        for m in ZYP_TRAVELCFG_RE.finditer(line):
            if m.group(1):
                cfg[m.group(1).strip()] = m.group(2).strip().lower() == "true"
            else:
                cfg["use_hearth"] = False
    return ",".join("%s=%d" % (k, v) for k, v in sorted(cfg.items())) or None
DEFAULT_TEXTS = set()   # the `not (...)` texts built for a `default`, to tell an overflow from any other


def _paren(e):
    return "(%s)" % e


def effective_only(lines):
    """Per line: its `|only if` expression texts with `ditto` and `default` expanded.

    Goal.lua:3536-3545: `ditto` shows the goal when the goal above (`goals[num-1]`, a goal line, not a
    `|tip` or the step's `only if`) is visible - so it IS that goal's condition, recursively (no condition
    above = always visible = no rows). `default` shows the goal only when no sibling goal that has a
    condition (other than `default`/`ditto` themselves) is visible - `not (c1 or c2 or ...)` over the
    siblings' own `only if` texts; no such sibling = always visible.
    """
    inline = [[e.strip() for r, e in ZYP_INLINE_COND_RE.findall(l) if r == "only if" and e.strip()] for l in lines]
    goals = [i for i, l in enumerate(lines) if not ZYP_NON_GOAL_RE.match(l)]
    memo = {}

    def eff(i):
        if i in memo:
            return memo[i]
        memo[i] = list(inline[i])        # cycle guard (a ditto cannot look forward, so none in practice)
        out = []
        for e in inline[i]:
            if e == "ditto":
                prev = [g for g in goals if g < i]
                if not prev:
                    out.append(e)
                else:
                    pe = eff(prev[-1])
                    if pe:
                        out.append(_and_text(pe))
            elif e == "default":
                sib = [_and_text(inline[g]) for g in goals
                       if g != i and inline[g] and inline[g] not in (["default"], ["ditto"])]
                if sib:
                    t = "not (%s)" % " or ".join(map(_paren, sib))
                    DEFAULT_TEXTS.add(t)
                    out.append(t)
            else:
                out.append(e)
        memo[i] = out
        return out

    return [eff(i) for i in range(len(lines))]


def line_conditions(line, block_only=(), ctx=None, only=None, extra_complete=()):
    """The condition rows of one record: its line's directives plus the block's standalone `only if`.

    `only` replaces the line's own `|only if` texts (the `ditto`/`default` expansion, effective_only).
    `extra_complete` are `|complete` texts ANDed in front of the line's own (a bound row's objectives).
    """
    complete = list(extra_complete)
    own = []
    for role, expr in ZYP_INLINE_COND_RE.findall(line):
        (own if role == "only if" else complete).append(expr.strip())
    own_bare = [bare_only_expr(t) for t in ZYP_BARE_ONLY_RE.findall(line)]       # item 895
    only = list(block_only) + (own if only is None else only) + own_bare
    future = ZYP_FUTURE_RE.search(line) is not None
    rows = []
    for role, exprs in (("only", [e for e in only if e]), ("complete", [e for e in complete if e])):
        if exprs:
            text = _and_text(exprs)
            got = parse_condition(text, ctx)
            if role == "complete" and not got:
                # `|complete true` (or an expression that folds true): Zygor marks the goal done at once
                # (Goal.lua:3664: a true condition overrides), so it is a row, not "no condition"
                got = [dict(_test("always", raw=text), alt=0)]
            if role == "only" and len(got) == 1 and got[0]["kind"] == "unparsed" and got[0]["raw"] == text \
                    and any(d in text for d in DEFAULT_TEXTS):
                DEFAULT_OVER_CAP["default"] += 1       # a `default` too wide for the DNF: unparsed + reported
                got = [dict(got[0], raw="default")]
            rows += [dict(r, role=role) for r in got]
    if future:
        rows.append(dict(_test("future"), role="future", alt=0))
    return rows


# Item 745: every compiled condition - a guide step's `only`/`complete` and a travel edge's gate - is rows of
# one table, `bot_condition` (owner, cond_id, alt, kind, arg1-3, op, negate, raw), keyed by a content hash, so
# one loader and one evaluator serve both. A step names its conditions by id (`only_cond`, `complete_cond`);
# `|future` is the step's `future` flag. Each compiler replaces only its own owner's rows.
COND_COLS = ("alt", "kind", "arg1", "arg2", "arg3", "op", "negate", "raw")


def condition_key(rows):
    """The canonical text of a condition's rows (its identity: same rows, same id)."""
    return "[" + ",".join(sorted(json.dumps([r.get(c) for c in COND_COLS], separators=(",", ":")) for r in rows)) + "]"


def condition_id(key, taken):
    """A stable content-hashed id for `key`; `taken` {id: key} resolves a collision by probing."""
    cid = zlib.crc32(key.encode()) & 0x7FFFFFFF or 1
    while cid in taken and taken[cid] != key:
        cid = (cid + 1) & 0x7FFFFFFF
    taken[cid] = key
    return cid


def condition_insert_sql(owner, cid, rows):
    """The `bot_condition` INSERT of one condition (its rows, one statement)."""
    vals = ",".join("(%s,%d,%d,%s,%s,%s,%s,%s,%d,%s)" % (
        sqlq(owner), cid, c["alt"], sqlq(c["kind"]), sqlq(c["arg1"]), sqlq(c["arg2"]), sqlq(c.get("arg3")),
        sqlq(c["op"]), c["negate"], sqlq(c["raw"])) for c in rows)
    return "INSERT INTO bot_condition (owner,cond_id,alt,kind,arg1,arg2,arg3,op,negate,raw) VALUES %s;\n" % vals


def step_conditions(r, taken, emitted):
    """Sets the record's `only_cond` / `complete_cond` / `future` and returns the INSERTs of the conditions
    `emitted` (a set of ids) has not seen yet."""
    out = []
    conds = r.get("conditions") or ()
    r["future"] = any(c["role"] == "future" for c in conds)
    for role in ("only", "complete"):
        rows = [{k: c.get(k) for k in COND_COLS} for c in conds if c["role"] == role]
        r[role + "_cond"] = None
        if rows:
            cid = condition_id(condition_key(rows), taken)
            r[role + "_cond"] = cid
            if cid not in emitted:
                emitted.add(cid)
                out.append(condition_insert_sql("guide", cid, rows))
    return out


def condition_name(raw):
    """The function or word an unparsed row is about (for the census)."""
    m = re.match(r"\s*([A-Za-z_][A-Za-z0-9_.:]*)", raw or "")
    return m.group(1).lower() if m else (raw or "")


def condition_report(records):
    """Printable lines: condition rows by role x kind, and the top unparsed names."""
    by_rk, names = Counter(), Counter()
    for r in records:
        for c in r.get("conditions") or ():
            by_rk[(c["role"], c["kind"])] += 1
            if c["kind"] == "unparsed":
                names[condition_name(c["raw"])] += 1
    lines = ["condition rows by role/kind: " + (", ".join(f"{a}/{b}={n}" for (a, b), n in sorted(by_rk.items())) or "none")]
    lines.append("top unparsed: " + ", ".join(f"{k}={n}" for k, n in names.most_common(15)))
    lines.append("unparsed: %d row(s), %d distinct text(s); sticky records: %d; `default` over the DNF cap: %d"
                 % (sum(names.values()), len({c["raw"] for r in records for c in r.get("conditions") or ()
                                              if c["kind"] == "unparsed"}),
                    sum(1 for r in records if r.get("sticky")), DEFAULT_OVER_CAP["default"]))
    return lines


# --- Roadmap item 508: location fallback for steps no zone point reached ----------------------
#
# After inherit_locations, a leveling row still at loc_source NULL/'unresolved' is placed, in order,
# (a) 'npc' at a spawn of its npc (or the quest's giver/ender for accept/turnin), (b) 'poi' at the
# centroid of the quest's POI blob, (c) 'stand' with no point at all (act where the bot stands).
# A turn-in of an AUTO_COMPLETE quest (quest_template.Flags 0x10000, Zygor's 'Click the Complete
# Quest Box') goes straight to (c): the bot submits it from the quest log where it stands, so a
# spawn of its ender is a walk the turn-in never needs.
# A `use` row (no npc spawn) whose quest POI lies on another map than its anchor is 'stand' as well
# (item 1097): a self-use item such as a teleport is used where the bot is, not at a POI it cannot reach.
# An `accept` row with no spawn place (a), whose quest has a creature starter and none of the creature
# starters has a spawn, and no gameobject starter, is 'stand' as well (item 1088): the starter is a summon
# (a companion a spell_area aura calls), and the runtime finds it by FindNearestCreature around the bot,
# so the POI (usually the turn-in's place) is a walk away from the aura.

QUEST_FLAGS_AUTO_COMPLETE = 0x10000     # game/Quests/QuestDef.h; BotQuestMgr turns it in with the player as source

def _placed(rec):
    return rec.get("loc_source") in ("zone", "manual", "inherited") and rec.get("map_id") is not None


def _pick_spawn(spawns, anchor):
    """`(map, x, y)` from `spawns`: nearest to the anchor on its map, else the only map's first."""
    if not spawns:
        return None
    if anchor is not None:
        same = [s for s in spawns if s[0] == anchor[0]]
        if same:
            return min(same, key=lambda s: (math.hypot(s[1] - anchor[1], s[2] - anchor[2]), s))
    if len({s[0] for s in spawns}) == 1:
        return min(spawns)
    return None


def fallback_locations(records, givers, creature_spawns, pois, auto_complete=frozenset(), go_starters=frozenset()):
    """Place the still-unlocated leveling rows (module note above); returns a Counter by loc_source.

    `givers` is `creature_givers`'s dict, `creature_spawns` `entry -> [(map, x, y)]`, `pois`
    `quest -> {objective index (the DB's, 0-based; -1 = the quest-wide blob) -> [(idx, map, x, y)]}`,
    `auto_complete` the quest ids with QUEST_FLAGS_AUTO_COMPLETE, `go_starters` the quest ids with a gameobject starter.
    A row's anchor is the nearest-by-step-order located row of the same guide.
    """
    by_guide = defaultdict(list)
    for r in records:
        if is_leveling_step(r) and _placed(r):
            by_guide[(r["source"], r["guide"], r.get("faction"))].append(r)
    counts = Counter()
    for rec in records:
        if not is_leveling_step(rec) or rec.get("loc_source") not in (None, "unresolved"):
            continue
        near = by_guide.get((rec["source"], rec["guide"], rec.get("faction"))) or []
        donor = min(near, key=lambda d: (abs(d["order"] - rec["order"]), d["order"]), default=None)
        anchor = (donor["map_id"], donor["world_x"], donor["world_y"]) if donor else None
        quest = rec.get("quest_id")
        if quest in auto_complete and rec.get("action") == "turnin":
            rec["loc_source"] = "stand"
            counts["stand"] += 1
            counts["stand_auto_complete"] += 1
            continue
        ids = [rec["npc_id"]] if rec.get("npc_id") else []
        if not any(creature_spawns.get(i) for i in ids) and quest and rec.get("action") in ("accept", "turnin"):
            ids = sorted((givers.get(quest) or {}).get("S" if rec["action"] == "accept" else "E", ()))
        # Item 1069: a row inside an instance the guide entered stays on that map - no spawn or POI of another map.
        ctx = rec.get("inside_map")
        if ctx is not None:
            anchor = (ctx, 0.0, 0.0) if anchor is None or anchor[0] != ctx else anchor
        place, how = _pick_spawn([s for i in ids for s in creature_spawns.get(i, ()) if ctx is None or s[0] == ctx],
                                 anchor), "npc"
        if place is None and quest and rec.get("action") == "accept" and quest not in go_starters:
            starters = (givers.get(quest) or {}).get("S") or ()
            if starters and not any(creature_spawns.get(i) for i in starters):
                # Item 1088: a summon-only starter is found around the bot at run time; stand where the aura applies.
                rec["loc_source"] = "stand"
                counts["stand"] += 1
                counts["stand_giver_unspawned"] += 1
                continue
        if place is None and quest:
            obj = rec.get("objective_index")
            cands = []
            for key in ([obj - 1] if obj else []) + [-1]:
                cands = (pois.get(quest) or {}).get(key) or []
                if cands:
                    break
            on_map = [c for c in cands if anchor and c[1] == anchor[0]]
            if cands and not on_map and anchor and ctx is None and rec.get("action") == "use":
                # Item 1097: a `use` row acts where the bot is; a POI on another map than its anchor is no place to walk to.
                rec["loc_source"] = "stand"
                counts["stand"] += 1
                counts["stand_use_other_map"] += 1
                continue
            pick = ((on_map if ctx is not None else on_map or sorted(cands))[:1] or [None])[0] if cands else None
            place, how = (pick[1:] if pick else None), "poi"
        if place is None and ctx is not None and rec.get("inside_entrance"):
            place, how = tuple(rec["inside_entrance"]), "inherited"
        if place is None:
            rec["loc_source"] = how = "stand"
        else:
            rec.update({"map_id": place[0], "area_id": None, "world_x": round(place[1], 3),
                        "world_y": round(place[2], 3), "floor": 0, "loc_source": how})
        counts[how] += 1
    return counts


def load_quest_pois(db_cmd, quests):
    """`quest -> {ObjectiveIndex -> [(Idx1, MapID, x, y)]}`, one centroid (mean of the points) per blob."""
    pois = defaultdict(lambda: defaultdict(list))
    for chunk in _chunks(quests):
        rows = _db_rows(db_cmd, "SELECT p.QuestID, p.ObjectiveIndex, p.Idx1, p.MapID, AVG(q.X), AVG(q.Y) "
                                "FROM quest_poi p JOIN quest_poi_points q ON q.QuestID=p.QuestID AND q.Idx1=p.Idx1 "
                                "WHERE p.QuestID IN (%s) GROUP BY p.QuestID, p.ObjectiveIndex, p.Idx1, p.MapID;"
                                % ",".join(str(q) for q in chunk), 6)
        if rows is None:
            return None
        for a, b, c, d, e, f in rows:
            try:
                pois[int(a)][int(b)].append((int(c), int(d), float(e), float(f)))
            except ValueError:
                continue
    return {q: dict(v) for q, v in pois.items()}


def auto_complete_quests(db_cmd, quests):
    """The ids in `quests` whose quest_template.Flags has QUEST_FLAGS_AUTO_COMPLETE, or None."""
    if not quests:
        return frozenset()
    w = tc_world(db_cmd)
    if w is None:
        return None
    return frozenset(q for q in quests if (w.quest_flags(q) or 0) & QUEST_FLAGS_AUTO_COMPLETE)


def load_fallback_data(db_cmd, records):
    """`(givers, creature_spawns, pois, auto_complete, go_starters)` for the unlocated rows, or None when a query failed."""
    rows = [r for r in records if is_leveling_step(r) and r.get("loc_source") in (None, "unresolved")]
    quests = {r["quest_id"] for r in rows if r.get("quest_id")}
    auto = auto_complete_quests(db_cmd, {r["quest_id"] for r in rows
                                         if r.get("quest_id") and r.get("action") == "turnin"})
    if auto is None:
        return None
    givers = creature_givers(db_cmd, quests) if quests else {}
    if givers is None:
        return None
    npcs = {r["npc_id"] for r in rows if r.get("npc_id")}
    for g in givers.values():
        npcs |= g["S"] | g["E"]
    spawns = world_points(db_cmd, "creature", npcs) if npcs else {}
    pois = load_quest_pois(db_cmd, quests) if quests else {}
    if spawns is None or pois is None:
        return None
    w = tc_world(db_cmd) if quests else None
    go = frozenset(q for q in quests if w and any(x.kind == "gameobject" for x in w.quest_givers(q).starters))
    return givers, spawns, pois, auto, go


# --- Roadmap item 505: cross-checks against the world's spawns --------------------------------

CHECK_THRESHOLDS = (5, 15, 50, 150)
CHECK_OUTLIER_YARDS = 150.0


def _chunks(items, size=1500):
    items = sorted(items)
    for i in range(0, len(items), size):
        yield items[i:i + size]


def _db_rows(db_cmd, sql, width):
    try:
        out = subprocess.run(shlex.split(db_cmd) + [sql], capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    rows = []
    for line in out.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) == width:
            rows.append(parts)
    return rows


# --- Respawn of a bound row's target -------------------------------------------------------------

RESPAWN_NEAR_YARDS = 300.0


def load_quest_objective_targets(db_cmd, quests):
    """`quest -> [(Type, ObjectID), ...]` in the order the core lists a quest's objectives, or None.

    `Quest::GetObjectives()` is loaded `ORDER BY Order, StorageIndex`; the runtime's 1-based
    objective index (`objs[Arg2-1]`) is a position in that list.
    """
    out = defaultdict(list)
    for chunk in _chunks(quests):
        rows = _db_rows(db_cmd, "SELECT QuestID, Type, ObjectID FROM quest_objectives WHERE QuestID IN (%s) "
                                "ORDER BY QuestID, `Order`, StorageIndex;" % ",".join(str(q) for q in chunk), 3)
        if rows is None:
            return None
        for a, b, c in rows:
            try:
                out[int(a)].append((int(b), int(c)))
            except ValueError:
                continue
    return dict(out)


def load_objective_amounts(db_cmd, quests):
    """`quest -> [Amount, ...]` of the objectives `GetGuideQuestObjective` counts, or None on a failed query.

    The core loads `quest_objectives` `ORDER BY Order, StorageIndex` (ObjectMgr's quest objectives query) and the
    runtime's 1-based index skips the objectives whose Flags carry HIDDEN, so the list holds only the others.
    A PROGRESS_BAR objective counts as PROGRESS_BAR_FULL: its progress is the bar's percent, its Amount is 1.
    """
    out = defaultdict(list)
    for chunk in _chunks(quests):
        rows = _db_rows(db_cmd, "SELECT QuestID, Amount, Flags, Type FROM quest_objectives WHERE QuestID IN (%s) "
                                "ORDER BY QuestID, `Order`, StorageIndex;" % ",".join(str(q) for q in chunk), 4)
        if rows is None:
            return None
        for a, b, c, d in rows:
            try:
                q, amount, flags, typ = int(a), int(b), int(c), int(d)
            except ValueError:
                continue
            if not flags & QUEST_OBJECTIVE_FLAG_HIDDEN:
                out[q].append(PROGRESS_BAR_FULL if typ == QUEST_OBJECTIVE_PROGRESS_BAR else amount)
    return dict(out)


def apply_objective_counts(records, amounts, stats):
    """Item 1103: a goal `|q Q/N |count K` is done when the objective's progress reaches K (Goal.lua).

    `amounts`: `load_objective_amounts`'s map, or None (no readable DB: the rows keep what they have).
    A bound row's `countremains(Q,N) == 0` of the pair that carries the count becomes `<= Amount-K`; a non-bound
    row carrying its own `|q Q/N |count K` gets that rule as an alternative of its `|complete` (Goal.lua: a true
    `|complete` completes the goal whatever the quest says, so the two are ORed). K >= Amount is `== 0`.
    A pair with no objective row is left as it was and counted.
    """
    for r in records:
        goals = r.pop("count_goals", None)
        if not goals or amounts is None:
            continue
        changed = full = missing = 0
        for q, n, k in goals:
            objs = amounts.get(q) or []
            if not 1 <= n <= len(objs):
                missing += 1
                continue
            left = max(0, objs[n - 1] - k)
            new = parse_condition("countremains(%d,%d) %s %d" % (q, n, "<=" if left else "==", left), {})[0]
            conds = r.get("conditions") or []
            if r.get("bound"):
                hit = [c for c in conds if c["role"] == "complete" and c["kind"] == "objective_remaining"
                       and (c["arg1"], c["arg2"]) == (q, n)]
                for c in hit:
                    c.update(op=new["op"], arg3=new["arg3"], raw=new["raw"])
                if not hit:
                    continue
            else:
                alt = 1 + max((c["alt"] for c in conds if c["role"] == "complete"), default=-1)
                conds.append(dict(new, alt=alt, role="complete"))
                r["conditions"] = conds
            if left:
                changed += 1
            else:
                full += 1
        stats["count_rows"] += 1 if changed else 0
        stats["count_full_rows"] += 1 if full and not changed else 0
        stats["count_no_objective_rows"] += 1 if missing else 0


def respawn_seconds(spawns, map_id, x, y):
    """MAX `spawntimesecs` of the spawns on `map_id` within RESPAWN_NEAR_YARDS (2D) of `(x, y)`,
    else of all of them on the map; None when the entry has no spawn on the map."""
    on_map = [s for s in spawns or () if s[0] == map_id]
    if not on_map:
        return None
    near = [s for s in on_map if x is not None and y is not None
            and math.hypot(s[1] - x, s[2] - y) <= RESPAWN_NEAR_YARDS]
    return max(s[3] for s in (near or on_map))


def apply_respawn(records, objectives, creature_spawns, object_spawns):
    """Fill `respawn_s` on every bound row; returns how many rows got one.

    The target is the creature / object the step names (`respawn_target`), else the ObjectID of
    the quest objective the row is bound to when that objective is a kill (Type 0) or a game
    object (Type 2). `objectives` is `load_quest_objective_targets`'s map, the spawns are `entry ->
    [(map, x, y, spawntimesecs)]`.
    """
    got = 0
    for r in records:
        if not r.get("bound") or r.get("map_id") is None:
            continue
        cands = []
        if r.get("respawn_target"):
            cands.append(tuple(r["respawn_target"]))
        objs = (objectives or {}).get(r.get("quest_id")) or []
        idx = r.get("objective_index") or 0
        if 1 <= idx <= len(objs) and objs[idx - 1][0] in (0, 2) and objs[idx - 1][1] > 0:
            cands.append(("creature" if objs[idx - 1][0] == 0 else "object", objs[idx - 1][1]))
        for kind, entry in cands:
            pool = creature_spawns if kind == "creature" else object_spawns
            secs = respawn_seconds((pool or {}).get(entry), r["map_id"], r.get("world_x"), r.get("world_y"))
            if secs is not None:
                r["respawn_s"] = secs
                got += 1
                break
    return got


def load_and_apply_respawn(db_cmd, records):
    """The DB half of `apply_respawn`; returns the row count, or None when a query failed."""
    bound = [r for r in records if r.get("respawn_target") or r.get("bound")]
    quests = {r["quest_id"] for r in bound if r.get("quest_id")}
    objectives = load_quest_objective_targets(db_cmd, quests) if quests else {}
    w = tc_world(db_cmd)
    if objectives is None or w is None:
        return None
    targets = [tuple(t) for r in bound for t in [r.get("respawn_target")] if t]
    targets += [("creature" if typ == 0 else "object", oid) for objs in objectives.values() for typ, oid in objs
                if oid > 0 and typ in (0, 2)]
    spawns = {"creature": {}, "object": {}}
    for kind, entry in set(targets):
        spawns[kind][entry] = [(s.map, s.x, s.y, s.respawn)
                               for s in w.spawns("creature" if kind == "creature" else "gameobject", entry)]
    return apply_respawn(records, objectives, spawns["creature"], spawns["object"])


# What the addon's step says about a place: (source, guide, order) -> text, of the steps whose words can name a floor.
STEP_TEXT = {}


def note_step_text(source, guide, order, lines):
    """Keep a step's display lines when one names a floor (`guide_heights.text_floor`)."""
    text = " ".join(l for l in lines if l)
    if guide_heights.LOW_WORDS.search(text) or guide_heights.HIGH_WORDS.search(text):
        key = (source, guide, order)
        STEP_TEXT[key] = text if STEP_TEXT.get(key, text) == text else STEP_TEXT[key] + " " + text


def load_quest_poi_points(data, quests):
    """quest -> [(ObjectiveIndex, map, [(x, y, z)])], the blobs of the client's quest POIs with their points."""
    out = defaultdict(list)
    for chunk in _chunks(quests):
        blobs = {}
        for q, objective, blob, m, x, y, z in data.q(
                "SELECT p.QuestID, p.ObjectiveIndex, p.Idx1, p.MapID, q.X, q.Y, q.Z FROM quest_poi p JOIN quest_poi_points q "
                "ON q.QuestID = p.QuestID AND q.Idx1 = p.Idx1 WHERE p.QuestID IN (%s) ORDER BY p.QuestID, p.Idx1, q.Idx2"
                % ",".join(str(q) for q in chunk), 7):
            blobs.setdefault((int(q), int(objective), int(blob), int(m)), []).append((float(x), float(y), float(z)))
        for (q, objective, _blob, m), points in blobs.items():
            out[q].append((objective, m, points))
    return dict(out)


def load_creature_moves(data):
    """`guide_heights.movement_mark`'s tables: which creatures float, hover or swim, by entry and by spawn."""
    def num(v):
        return None if v in ("NULL", "") else int(v)
    template, spawn = defaultdict(lambda: [0, 0, 0]), defaultdict(lambda: [None, None, None])
    wanted = guide_heights.FLAG_AQUATIC | guide_heights.FLAG_CAN_SWIM | guide_heights.FLAG_FLOATING
    for at, table, sql in (
            (0, template, "SELECT Entry, BIT_OR(StaticFlags1) FROM creature_template_difficulty WHERE StaticFlags1 & %d GROUP BY Entry" % wanted),
            (1, template, "SELECT CreatureId, HoverInitiallyEnabled FROM creature_template_movement WHERE HoverInitiallyEnabled > 0"),
            (2, template, "SELECT entry, AnimTier FROM creature_template_addon WHERE AnimTier > 0"),
            (0, spawn, "SELECT SpawnId, StaticFlags1 FROM creature_static_flags_override WHERE StaticFlags1 IS NOT NULL"),
            (1, spawn, "SELECT SpawnId, HoverInitiallyEnabled FROM creature_movement_override WHERE HoverInitiallyEnabled IS NOT NULL"),
            (2, spawn, "SELECT guid, AnimTier FROM creature_addon WHERE AnimTier > 0")):
        for key, value in data.q(sql, 2):
            table[int(key)][at] = num(value)
    return {"template": {k: tuple(v) for k, v in template.items()}, "spawn": {k: tuple(v) for k, v in spawn.items()}}


def load_trigger_places(data, facts):
    """`(kind, entry) -> [(map, x, y, z)]` of the areatriggers that give a credit or that a quest objective names, the kind as
    `CreditGiver.how`; `("areatrigger_quest", quest)` holds those of `areatrigger_involvedrelation`."""
    wanted, out, quests = set(), defaultdict(list), defaultdict(list)
    for own in facts.givers.values():
        wanted |= {(k, e) for k, e, _a, _h in own if k.startswith("areatrigger")}
    for own in facts.objectives.values():
        wanted |= {key for o in own for key in guide_heights.objective_triggers(o)}
    for trigger, quest in data.q("SELECT id, quest FROM areatrigger_involvedrelation", 2):
        quests[int(trigger)].append(int(quest))
    for r in data.table("AreaTrigger").records:
        place = (r["ContinentID"], r["PosX"], r["PosY"], r["PosZ"])
        if (key := ("areatrigger_%d" % SMART_AREATRIGGER, r.id)) in wanted:
            out[key].append(place)
        for quest in quests.get(r.id, ()):
            out[("areatrigger_quest", quest)].append(place)
    data.spawned_ats(0)
    for m, own in data._tmpl["_spawned"].items():
        for sp in own:
            if (key := ("areatrigger_%d" % sp["smart_type"], sp["at_id"])) in wanted:
                out[key].append((m, sp["x"], sp["y"], sp["z"]))
    return dict(out)


def apply_row_heights(args, records):
    """`world_z` of the leveling rows (`guide_heights`). Returns `(counts, unproven)`, or None when something it reads is missing."""
    mmaps = args.mmaps or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(args.dbc))), "mmaps")
    if not os.path.isdir(mmaps):
        print(f"world_z skipped: no navmesh directory {mmaps} (--mmaps)", file=sys.stderr)
        return None
    data = args.event_data
    rows = [r for r in records if guide_heights.has_point(r)]
    pois = load_quest_poi_points(data, {r["quest_id"] for r in rows if r.get("quest_id")})
    moves, triggers = load_creature_moves(data), load_trigger_places(data, args.target_facts)
    if data.failed:
        print("world_z skipped: a --db query failed", file=sys.stderr)
        return None
    parents = {r.id: p for r in data.table("Map").records for p in (r["ParentMapID"], r["CosmeticParentMapID"]) if p >= 0}
    floors = guide_heights.map_floors(mmaps, guide_heights.all_points(records), parents)
    return guide_heights.apply_heights(records, guide_heights.Evidence(args.target_facts, floors, pois, moves, triggers, STEP_TEXT))


def report_heights(args, counts, unproven):
    """Write `floor_unproven.jsonl`, print the rows per evidence and return them for summary.json."""
    path = os.path.join(args.out, "floor_unproven.jsonl")
    atomic_write(path, (json.dumps(u, ensure_ascii=False) + "\n" for u in unproven))
    by_source, by_action, marks = defaultdict(Counter), defaultdict(Counter), Counter()
    for (source, action, how, mark, proven), n in counts.items():
        how = how if proven else "NULL:" + how
        by_source[source if action != guide_heights.HUNT_POINT else source + " hunt points"][how] += n
        by_action[action][how] += n
        if mark:
            marks[mark] += n
    for name, own in sorted(by_source.items()):
        print(f"world_z {name}: " + ", ".join(f"{k}={v}" for k, v in own.most_common()))
    print("world_z kept off the navmesh floors:", ", ".join(f"{k}={v}" for k, v in marks.most_common()) or "none")
    print(f"wrote {path} ({len(unproven)} place(s))")
    return {"by_source": {k: dict(v.most_common()) for k, v in sorted(by_source.items())},
            "by_action": {k: dict(v.most_common()) for k, v in sorted(by_action.items())}, "marks": dict(marks.most_common())}


def load_target_facts(args, records):
    """`guide_targets.Facts` for this compile, or None when a query failed."""
    w, data, credit = tc_world(args.db), getattr(args, "event_data", None), getattr(args, "credit_data", None)
    if w is None or data is None or credit is None:
        return None
    objectives = data.quest_objectives({r["quest_id"] for r in records if r.get("quest_id") and r.get("objective_index")})
    shown = {q: shown_objectives(o) for q, o in objectives.items()}
    items = {r["item_id"] for r in records if r.get("item_id") and r["action"] in guide_targets.ITEM_ACTIONS}
    items |= {o[1] for own in shown.values() for o in own if o[0] == QUEST_OBJECTIVE_ITEM and o[1] > 0}
    loot = load_item_sources(args.db, items)
    vendors = data.q("SELECT DISTINCT item, entry FROM npc_vendor WHERE type = 1", 2)
    if data.failed or loot is None:
        return None
    sources = defaultdict(list)
    for item, entries in loot[0].items():
        sources[item] += [("creature", e, "loot") for e in sorted(entries)]
    for item, entries in loot[1].items():
        sources[item] += [("gameobject", e, "loot") for e in sorted(entries)]
    for item, entry in vendors:
        if int(item) in items:
            sources[int(item)].append(("creature", int(entry), "vendor"))
    givers = {c: sorted({(g.how if g.kind == "areatrigger" else g.kind, g.entry, g.action, g.how) for g in own})
              for c, own in credit["givers"].items()}
    credits = {c: [g for g in own if g[3].startswith("cpp_")] for c, own in givers.items()}
    return guide_targets.Facts(w, shown, guide_targets.killers_of(credit["templates"]["creature"]), dict(sources),
                               {c: own for c, own in credits.items() if own}, givers)


def nearest_on_map(spawns, map_id, x, y):
    """Distance in yards to the nearest `(map, x, y)` spawn on `map_id`, or None."""
    best = None
    for m, sx, sy in spawns:
        if m == map_id:
            d = math.hypot(x - sx, y - sy)
            if best is None or d < best:
                best = d
    return best


# How far a same-named creature's spawn may lie from an id-less talk row's point to be the one
# it means. Wider than the dungeon radius: an open-world `|goto` is often the approach point
# rather than the NPC's own spot.
TALK_NAME_SPAWN_RADIUS = 300.0


def talk_name_candidates(raw):
    """The `creature_template` names an id-less talk line may mean, longest first.

    `talk Baine Bloodhoof` names the NPC outright. `Speak with Moz on the Second Floor |q ...`
    names it inside prose, so every word prefix of what follows `to`/`with` (a leading `the`
    dropped) is a candidate: `Moz on the Second Floor`, ..., `Moz` (compared case-folded).
    """
    m = re.match(r"(\w+)\s+(.*)", raw)
    if not m:
        return []
    head = split_zygor_name(m.group(2).split("##")[0])[0] or ""
    prose = re.match(r"(?:to|with)\s+(.*)", head, re.I)
    if not prose:
        return [head] if head else []
    words = re.sub(r"^the\s+", "", prose.group(1), flags=re.I).split()
    return [" ".join(words[:n]).rstrip(".,!") for n in range(min(len(words), 6), 0, -1)]


def drop_unplaced_reminder_talks(records):
    """Remove the quest-less talk rows of a `#completewith` step with no `.goto` whose creature the world data does not
    place: they name an optional npc beside the way, and the point they carry is the next step's. Returns the count."""
    drop = {id(r) for r in records if r.get("borrowed_point") and r.get("npc_id") is None}
    if drop:
        records[:] = [r for r in records if id(r) not in drop]
    return len(drop)


def resolve_talk_npc_names(records, db_cmd):
    """Item 780: the `npc_id` of the talk rows their block could not bind, from the world data.

    The longest candidate name (`talk_name_candidates`) `creature_template` carries wins. Among
    its entries, in this order: the only one (`name`); the only one that starts or ends a quest
    the step accepts or turns in (`name_quest`: `talk Niya` / `turnin Recovering the
    Animacones##60647`, Niya being one of a dozen entries); the one with a spawn on the step's
    map nearest its point within TALK_NAME_SPAWN_RADIUS (`name_spawn`); the only one spawned on
    that map at all (`name_map`). Otherwise (`name_ambiguous`), or with no known name
    (`name_unknown`), the row stays NULL and is listed in `summary.json`. The point is the row's
    own or the step's first located row's. Returns the outcome counts, or None if a query failed.
    """
    pending = [r for r in records if r.get("action") == "talk" and r.get("npc_id") is None]
    if not pending:
        return Counter()
    step_key = lambda r: (r["source"], r["guide"], r.get("faction"), r["order"])
    wanted = {step_key(r) for r in pending}
    step_quests = defaultdict(set)
    step_point = {}
    for r in records:
        k = step_key(r)
        if k not in wanted:
            continue
        if r.get("quest_id") and r.get("action") in ("accept", "turnin", "talk"):
            step_quests[k].add(r["quest_id"])
        if r.get("map_id") is not None and r.get("world_x") is not None:
            step_point.setdefault(k, (r["map_id"], r["world_x"], r["world_y"]))
    cands = {id(r): talk_name_candidates(r["raw"]) for r in pending}
    by_name = defaultdict(set)
    for chunk in _chunks(sorted({c.lower() for cs in cands.values() for c in cs}), 500):
        found = load_creature_names(db_cmd, chunk)
        if found is None:
            return None
        for n, es in found.items():
            by_name[n] |= es
    spawns = world_points(db_cmd, "creature", sorted({e for es in by_name.values() for e in es}))
    givers = creature_givers(db_cmd, sorted({q for qs in step_quests.values() for q in qs}))
    if spawns is None or givers is None:
        return None
    counts = Counter()
    for r in pending:
        name = next((c for c in cands[id(r)] if c.lower() in by_name), None)
        if name is None:
            r["talk_bound"] = "name_unknown"
            counts["name_unknown"] += 1
            continue
        entries = sorted(by_name[name.lower()])
        k = step_key(r)
        quest_npcs = set()
        for q in step_quests.get(k, ()):
            quest_npcs |= givers.get(q, {}).get("S", set()) | givers.get(q, {}).get("E", set())
        by_quest = [e for e in entries if e in quest_npcs]
        point = step_point.get(k)
        best = None
        on_map = []
        if point is not None:
            map_id, x, y = point
            for e in entries:
                d = nearest_on_map(spawns.get(e, ()), map_id, x, y)
                if d is None:
                    continue
                on_map.append(e)
                if d <= TALK_NAME_SPAWN_RADIUS and (best is None or d < best[0]):
                    best = (d, e)
        if len(entries) == 1:
            how, npc = "name", entries[0]
        elif len(by_quest) == 1:
            how, npc = "name_quest", by_quest[0]
        elif best is not None:
            how, npc = "name_spawn", best[1]
        elif len(on_map) == 1:
            how, npc = "name_map", on_map[0]
        else:
            how, npc = "name_ambiguous", None
        if npc is not None:
            r["npc_id"] = npc
            r["npc_name"] = name
        r["talk_bound"] = how
        counts[how] += 1
    return counts


# --- RestedXP rows: the ids a quest objective gives the names RestedXP writes ----------------------------------

QUEST_OBJECTIVE_TALKTO = 3      # quest_objectives.Type
QUEST_OBJECTIVE_GAMEOBJECT = 2
RXP_NAME_SPAWN_RADIUS = 300.0   # yd: a same-named creature's spawn this near a `.mob` row's point is the one it means
RXP_NAME_MAP_RADIUS = 1500.0    # yd: with none nearer, the same-named creature spawned nearest on the row's map
RXP_NAME_MAX_IDS = 8


def load_rxp_world(db_cmd, rows):
    """`(objectives, crediting, names_by_lower)` for `resolve_rxp_rows`, or None when a query failed.

    `objectives` is `quest -> [(Type, ObjectID, Flags)]` (the core's order), `crediting` is `entry -> {creatures
    whose kill credits it}` (KillCredit1/2), `names_by_lower` is `lower name -> {creature entries}` for the
    creature names the rows carry."""
    quests = sorted({r["quest_id"] for r in rows if r.get("quest_id")})
    objectives = defaultdict(list)
    for chunk in _chunks(quests, 2000):
        got = _db_rows(db_cmd, "SELECT QuestID, Type, ObjectID, Flags FROM quest_objectives WHERE QuestID IN (%s) "
                               "ORDER BY QuestID, `Order`, StorageIndex;" % ",".join(map(str, chunk)), 4)
        if got is None:
            return None
        for q, t, o, f in got:
            objectives[int(q)].append((int(t), int(o), int(f)))
    links = _db_rows(db_cmd, "SELECT entry, KillCredit1, KillCredit2 FROM creature_template "
                             "WHERE KillCredit1 <> 0 OR KillCredit2 <> 0;", 3)
    if links is None:
        return None
    crediting = defaultdict(set)
    for e, k1, k2 in links:
        for k in (int(k1), int(k2)):
            if k:
                crediting[k].add(int(e))
    wanted = set()
    for r in rows:
        for part in (r.get("npc_name") or "").split(";"):
            if part.strip() and part.strip() != "Creature":
                wanted.add(part.strip().lower())
    names = defaultdict(set)
    for chunk in _chunks(sorted(wanted), 500):
        found = load_creature_names(db_cmd, chunk)
        if found is None:
            return None
        for n, es in found.items():
            names[n] |= es
    return dict(objectives), dict(crediting), dict(names)


def load_item_sources(db_cmd, items):
    """`(creatures, objects)` of `items`: item -> {creature entries} and item -> {gameobject entry: name} whose loot
    (its own table, or a reference it draws from) holds the item, or None when a query failed."""
    def query(sql, wanted, width):
        rows = []
        for chunk in _chunks(sorted(wanted), 2000):
            got = _db_rows(db_cmd, sql % ",".join(map(str, chunk)), width)
            if got is None:
                return None
            rows += got
        return rows

    # (ItemType, Item) of a loot row -> the items it can give: the item itself, then each reference holding it
    gives = {(0, i): {i} for i in items}
    level = set(gives)
    while level:
        found = defaultdict(set)
        for typ in (0, 1):
            wanted = {i for t, i in level if t == typ}
            got = query("SELECT Entry, Item FROM reference_loot_template WHERE ItemType = %d AND Item IN (%%s);" % typ, wanted, 2)
            if got is None:
                return None
            for ref, i in got:
                found[(1, int(ref))] |= gives[(typ, int(i))]
        level = {k for k, v in found.items() if not v <= gives.get(k, set())}
        for k in level:
            gives[k] = gives.get(k, set()) | found[k]
    creatures, objects = defaultdict(set), defaultdict(dict)
    for typ in (0, 1):
        wanted = {i for t, i in gives if t == typ}
        got = query("SELECT DISTINCT l.Item, d.Entry FROM creature_loot_template l JOIN creature_template_difficulty d "
                    "ON d.LootID = l.Entry WHERE l.Entry > 0 AND l.ItemType = %d AND l.Item IN (%%s);" % typ, wanted, 2)
        gos = query("SELECT DISTINCT l.Item, g.entry, g.name FROM gameobject_loot_template l JOIN gameobject_template g "
                    "ON g.type = 3 AND l.Entry IN (g.Data1, g.Data30) WHERE l.Entry > 0 AND l.ItemType = %d "
                    "AND l.Item IN (%%s);" % typ, wanted, 3)
        if got is None or gos is None:
            return None
        for i, e in got:
            for item in gives[(typ, int(i))]:
                creatures[item].add(int(e))
        for i, e, name in gos:
            for item in gives[(typ, int(i))]:
                objects[item][int(e)] = name
    return dict(creatures), dict(objects)


def rxp_objective_row(src, pair):
    """A new `Complete |q Q/N` row of `src`'s step for `pair`: no target, typed later by the quest's objective."""
    r = copy.deepcopy(src)
    r.update({"action": "objective", "raw": "Complete |q %d/%d" % pair, "quest_id": pair[0], "objective_index": pair[1],
              "npc_id": None, "npc_name": None, "item_id": None, "spell_id": None, "rxp_complete": True, "rxp_added": True})
    for k in ("npc_ids", "item_count", "rxp_pairs", "talk_bound", "respawn_target"):
        r.pop(k, None)
    return r


def rxp_assign_objectives(records, db_cmd, data, counts):
    """Give every `.complete Q,N` of a RestedXP step a row that works on it. Returns False when a query failed.

    The lowering binds a step's action rows to its first objective and leaves the others a target-less row
    (`rxp_complete`). Here, per step (per `<<` variant of it):
    * a kill or talk row serves each kill, talk-to or progress bar objective its named creature credits: it moves
      there from a first objective it does not credit, and is copied when it serves several. A creature that drops
      the item of an item objective is a source of that objective's `collect` row (`rxp_sources`). A row that credits
      none of them, or whose first objective the world data cannot judge, stays on the first.
    * of the objectives no named creature credits, one that no spawned creature or loot gives (a credit-only creature,
      an item from a gossip) belongs to the step's talk rows that credit nothing. The rest belong to its use and cast
      rows, except a lootable item, a talk-to and, unless the item's first objective is one, a game object. The
      objectives in line order take those rows in line order, the last one again when they run out.
    * any other objective keeps its target-less row, which `resolve_rxp_rows` types."""
    objectives, crediting, names = data
    steps = defaultdict(list)
    for r in records:
        if r.get("rxp_pairs"):
            steps[(r["guide"], r["order"], r["rxp_pairs"])].append(r)
    if not steps:
        return True
    completes, named = defaultdict(dict), set()        # `named`: the objectives a collect or buy row of the step names
    for r in records:
        if r.get("rxp_complete"):
            completes[(r["guide"], r["order"])][(r["quest_id"], r["objective_index"])] = r
        elif r.get("source") == "rxp" and not r.get("rxp_pairs") and r.get("objective_index"):
            named.add((r["guide"], r["order"], r.get("quest_id"), r["objective_index"]))

    def objective(pair):
        shown = [o for o in objectives.get(pair[0], ()) if not o[2] & QUEST_OBJECTIVE_FLAG_HIDDEN]
        return shown[pair[1] - 1] if 1 <= pair[1] <= len(shown) else (None, 0, 0)

    def is_item(pair):
        return objective(pair)[0] == QUEST_OBJECTIVE_ITEM and objective(pair)[1] > 0

    all_pairs = {p for _g, _o, ps in steps for p in ps} | {(r["quest_id"], r["objective_index"]) for rs in steps.values() for r in rs}
    sources = load_item_sources(db_cmd, {objective(p)[1] for p in all_pairs if is_item(p)})
    if sources is None:
        return False
    droppers, holders = sources

    credit = {}         # pair -> the creatures that give it, None when the world data cannot say
    for p in all_pairs:
        typ, oid, _f = objective(p)
        if typ == QUEST_OBJECTIVE_ITEM:
            credit[p] = droppers.get(oid)
            continue
        own = {oid} if typ == QUEST_OBJECTIVE_TALKTO and oid else objective_credit_entries(objectives.get(p[0], ()), p[1])
        credit[p] = own and own | {e for c in own for e in crediting.get(c, ())}
    spawned = world_points(db_cmd, "creature", sorted({e for es in credit.values() for e in es or ()}))
    if spawned is None:
        return False

    def sourced(pair):
        return is_item(pair) and bool(droppers.get(objective(pair)[1]) or holders.get(objective(pair)[1]))

    def by_interaction(pair):
        """Nothing is there to kill or loot for the objective."""
        if is_item(pair):
            return not sourced(pair)
        return objective(pair)[0] == QUEST_OBJECTIVE_MONSTER and not any(spawned.get(e) for e in credit[pair] or ())

    after, gone = defaultdict(list), set()
    for (guide, order, pairs), rows in steps.items():
        firsts = {(r["quest_id"], r["objective_index"]) for r in rows}
        covered, matched, idle, source_ids, labels = set(), set(), [], defaultdict(set), set()
        mine = completes[(guide, order)]

        def add_copy(src, pair, counts=counts, covered=covered):
            row = copy.deepcopy(src)
            row.update({"quest_id": pair[0], "objective_index": pair[1], "rxp_added": True})
            after[id(src)].append(row)
            covered.add(pair)
            counts["objective_row_copied"] += 1

        for r in rows:
            first = (r["quest_id"], r["objective_index"])
            if r["action"] not in ("kill", "talk"):
                covered.add(first)
                continue
            own = {p.strip().lower() for p in (r.get("npc_name") or "").split(";") if p.strip()}
            labels |= own
            cands = {e for n in own for e in names.get(n, ())}
            hits = [p for p in pairs if credit[p] and cands & credit[p]]
            for p in hits:
                if is_item(p):
                    source_ids[p] |= cands & credit[p]
            matched.update(hits)
            serves = [p for p in hits if p == first or not is_item(p)]
            if first not in hits and hits and credit[first]:
                serves = serves or hits[:1]
                r["quest_id"], r["objective_index"] = serves[0]
                counts["objective_row_moved"] += 1
            else:
                if not hits:
                    idle.append(r)
                serves = [first] + [p for p in serves if p != first]
            covered.add(serves[0])
            for p in serves[1:]:
                add_copy(r, p)

        def hand_out(actors, wanted, covered=covered, add_copy=add_copy):
            for i, p in enumerate(wanted if actors else ()):
                if p not in covered:
                    add_copy(actors[min(i, len(actors) - 1)], p)

        left = [p for p in pairs if p not in matched]
        hand_out([r for r in idle if r["action"] == "talk"], [p for p in left if by_interaction(p)])
        tools = [r for r in rows if r["action"] in ("use", "cast")]
        on_object = tools and objective((tools[0]["quest_id"], tools[0]["objective_index"]))[0] == QUEST_OBJECTIVE_GAMEOBJECT
        typed = (None, QUEST_OBJECTIVE_TALKTO) + (() if on_object else (QUEST_OBJECTIVE_GAMEOBJECT,))
        hand_out(tools, [p for p in left if not sourced(p) and objective(p)[0] not in typed])

        for p in pairs:
            row = mine.get(p)
            if p in covered and not (sourced(p) and p not in firsts):
                if row is not None:
                    gone.add(id(row))
                continue
            if row is None:
                if (guide, order) + p in named:
                    continue
                row = rxp_objective_row(next(iter(mine.values()), rows[-1]), p)
                after[id(rows[-1])].append(row)
            counts["objective_row_own"] += 1
            if is_item(p):
                item = objective(p)[1]
                row["rxp_sources"] = sorted(source_ids[p]), sorted(
                    e for e, name in holders.get(item, {}).items() if name.lower() in labels)
    records[:] = [x for r in records for x in ([] if id(r) in gone else [r]) + after.get(id(r), [])]
    for r in records:
        r.pop("rxp_pairs", None)
    return True


def resolve_rxp_rows(records, db_cmd):
    """The ids RestedXP leaves to the world data: its rows name a creature, never give an entry.

    * a `kill` row (`.mob <name>`) takes the creature entries that credit its objective (`|q Q/N`, the Nth shown
      objective of the quest, `objective_credit_entries`) and carry the name; with no name match the objective's
      own creature; with no kill objective the name's only entry (`npc_ids` when several).
    * a `talk` row (`.target <name>` of a `.complete` step) whose objective is a kill objective is a `kill` row;
      it stays a `talk` row when no creature that credits the objective spawns (the objective's creature is a
      credit-only entry) and a gossip creature of the row's name spawns at its point (`credit_only_talk`): the talk
      gives the credit, and the nearest such creature is the row's npc. One whose objective is a talk-to objective
      takes that creature.
    * a `Complete |q Q/N` row nothing bound (`.complete` alone, or an objective no action row of the step works on)
      takes the objective's type: an item objective is a `collect` of that item (with the step's creatures that drop
      it), a kill objective a `kill`, a game object a `click`, a talk-to a `talk`.
    Before that, `rxp_assign_objectives` gives every objective of a step its rows.
    Returns the outcome counts, or None when a query failed."""
    rows = [r for r in records if r.get("source") == "rxp" and is_leveling_step(r)]
    want = [r for r in rows if (r["action"] in ("kill", "talk") and r.get("npc_id") is None)
            or (r.get("rxp_complete") and r.get("quest_id") and r.get("objective_index"))]
    counts = Counter()
    if not want:
        return counts
    data = load_rxp_world(db_cmd, want)
    if data is None:
        return None
    objectives, crediting, names = data
    if not rxp_assign_objectives(records, db_cmd, data, counts):
        return None
    want = [r for r in records if r.get("source") == "rxp" and is_leveling_step(r) and (
        (r["action"] in ("kill", "talk") and r.get("npc_id") is None)
        or (r.get("rxp_complete") and r.get("quest_id") and r.get("objective_index")))]

    def shown(r):
        ol = [o for o in objectives.get(r.get("quest_id"), ()) if not o[2] & QUEST_OBJECTIVE_FLAG_HIDDEN]
        n = r.get("objective_index") or 0
        return ol[n - 1] if 1 <= n <= len(ol) else None

    def labels_of(r):
        return [p.strip() for p in (r.get("npc_name") or "").split(";") if p.strip() and p.strip() != "Creature"]

    def creditors(r):
        """The creatures whose kill credits the row's objective (with those naming them in KillCredit1/2)."""
        obj = shown(r)
        if obj is None or obj[0] != QUEST_OBJECTIVE_MONSTER:
            return set()
        credit = objective_credit_entries(objectives.get(r.get("quest_id"), ()), r.get("objective_index"))
        return set(credit or ()) | {e for c in (credit or ()) for e in crediting.get(c, ())}

    talks = [r for r in want if r["action"] == "talk" and not r.get("rxp_complete")]
    talk_spawns = world_points(db_cmd, "creature", sorted(
        {e for r in talks if creditors(r) for e in creditors(r) | {n for p in labels_of(r) for n in names.get(p.lower(), ())}}))
    if talk_spawns is None:
        return None

    gossip = set()
    for chunk in _chunks(sorted(talk_spawns), 2000):
        got = _db_rows(db_cmd, "SELECT entry FROM creature_template WHERE (npcflag & 1) <> 0 AND entry IN (%s);" % ",".join(map(str, chunk)), 1)
        if got is None:
            return None
        gossip |= {int(row[0]) for row in got}

    def credit_only_talk(r):
        """`(entry, label)` of the gossip creature a credit-only objective's talk row means, or None."""
        if any(talk_spawns.get(e) for e in creditors(r)):
            return None
        named = {e: p for p in labels_of(r) for e in names.get(p.lower(), ()) if e in gossip and talk_spawns.get(e)}
        if r.get("map_id") is None or r.get("world_x") is None:
            return next(iter(named.items())) if len(named) == 1 else None
        near = [(d, e) for e in named
                if (d := nearest_on_map(talk_spawns[e], r["map_id"], r["world_x"], r["world_y"])) is not None
                and d <= TALK_NAME_SPAWN_RADIUS]
        return (min(near)[1], named[min(near)[1]]) if near else None

    ambiguous = []
    for r in want:
        obj = shown(r)
        creatures, holders = r.pop("rxp_sources", ((), ()))
        if r.get("rxp_complete"):
            if obj is None:
                counts["complete_no_objective"] += 1
                continue
            typ, oid, _f = obj
            if typ == QUEST_OBJECTIVE_ITEM and oid:
                r["action"], r["item_id"] = "collect", oid
                if creatures:
                    r["npc_id"] = creatures[0]
                    if len(creatures) > 1:
                        r["npc_ids"] = list(creatures)
                elif holders:
                    r["gameobject_id"] = holders[0]
            elif typ == QUEST_OBJECTIVE_MONSTER and oid:
                r["action"], r["npc_id"] = "kill", oid
            elif typ == QUEST_OBJECTIVE_GAMEOBJECT and oid:
                r["action"], r["gameobject_id"] = "click", oid
            elif typ == QUEST_OBJECTIVE_TALKTO and oid:
                r["action"], r["npc_id"] = "talk", oid
            else:
                counts["complete_type_%d" % typ] += 1
                continue
            counts["complete_" + r["action"]] += 1
            continue
        cands = set()
        labels = labels_of(r)
        for n in labels:
            cands |= names.get(n.lower(), set())
        credit = None
        if obj is not None and obj[0] == QUEST_OBJECTIVE_MONSTER:
            credit = objective_credit_entries(objectives.get(r.get("quest_id"), ()), r.get("objective_index"))
        if r["action"] == "talk":
            if credit and (npc := credit_only_talk(r)):
                r["npc_id"], r["npc_name"] = npc
                r["talk_bound"] = "credit_only"
                counts["talk_credit_only"] += 1
                continue
            if obj is not None and obj[0] == QUEST_OBJECTIVE_MONSTER and credit:
                r["action"] = "kill"
                counts["talk_is_kill"] += 1
            elif obj is not None and obj[0] == QUEST_OBJECTIVE_TALKTO and obj[1]:
                r["npc_id"] = obj[1]
                counts["talk_objective"] += 1
                continue
            else:
                continue            # resolve_talk_npc_names binds it by name
        extended = set(credit or ()) | {e for c in (credit or ()) for e in crediting.get(c, ())}
        matched = sorted(cands & extended)
        if matched:
            ids, how = matched, "name_objective"
        elif credit:
            ids, how = sorted(credit), "objective"
        elif len(cands) == 1:
            ids, how = sorted(cands), "name"
        elif cands:
            ambiguous.append((r, sorted(cands), labels))      # the spawns near the row's point decide, below
            continue
        else:
            counts["kill_unresolved"] += 1
            continue
        if credit and matched:
            first = [e for e in matched if e in credit]
            ids = first + [e for e in matched if e not in first]
        r["npc_id"] = ids[0]
        if len(ids) > 1:
            r["npc_ids"] = ids
        if labels:
            r["npc_name"] = labels[0]
        r["rxp_id"] = how
        counts["kill_" + how] += 1
    if ambiguous:
        # Same-named creatures with no objective to tell them apart (a `.mob` of a drop quest): the entries with a
        # spawn within RXP_NAME_SPAWN_RADIUS of the row's point, nearest first; a row with no point stays unbound.
        spawns = world_points(db_cmd, "creature", sorted({e for _r, es, _l in ambiguous for e in es}))
        if spawns is None:
            return None
        for r, es, labels in ambiguous:
            near, on_map = [], []
            if r.get("map_id") is not None and r.get("world_x") is not None:
                for e in es:
                    d = nearest_on_map(spawns.get(e, ()), r["map_id"], r["world_x"], r["world_y"])
                    if d is not None:
                        on_map.append((d, e))
                        if d <= RXP_NAME_SPAWN_RADIUS:
                            near.append((d, e))
            if near:
                ids, how = [e for _d, e in sorted(near)][:RXP_NAME_MAX_IDS], "name_spawn"
            elif on_map and min(on_map)[0] <= RXP_NAME_MAP_RADIUS:
                ids, how = [min(on_map)[1]], "name_map"
            else:
                if r.get("map_id") is None or r.get("world_x") is None:
                    counts["kill_name_no_point"] += 1
                elif not on_map:
                    counts["kill_name_none_spawned_on_the_map"] += 1
                else:
                    counts["kill_name_spawned_too_far"] += 1
                continue
            r["npc_id"] = ids[0]
            if len(ids) > 1:
                r["npc_ids"] = ids
            if labels:
                r["npc_name"] = labels[0]
            r["rxp_id"] = how
            counts["kill_" + how] += 1
    # a row the objective gave an entry for carries that creature's name, as a Zygor row carries the guide's
    nameless = sorted({r["npc_id"] for r in want if r.get("npc_id") and not r.get("npc_name")})
    for chunk in _chunks(nameless, 2000):
        got = _db_rows(db_cmd, "SELECT entry, name FROM creature_template WHERE entry IN (%s);" % ",".join(map(str, chunk)), 2)
        if got is None:
            return None
        by_entry = {int(e): n for e, n in got}
        for r in want:
            if r.get("npc_id") in by_entry and not r.get("npc_name"):
                r["npc_name"] = by_entry[r["npc_id"]]
    return counts


# Item 1150: how far a same-named gameobject's spawn may lie from an id-less click row's point to be the
# one it means. A click's `|goto` is the spot the guide stands in to reach the object: the Translocation
# Portal of step 44 is 2 yd from its point. Tighter than TALK_NAME_SPAWN_RADIUS (a creature walks about; an
# object stays put), and a same-named object that is further away is more likely a different one.
CLICK_NAME_SPAWN_RADIUS = 40.0
CLICK_NEAREST = []      # (guide, step order, line, entry, distance, candidate count) of every row the nearest-spawn rule resolved


def resolve_click_name_spawns(records, uimap_index, librover, overrides, db_cmd):
    """Item 1150: resolve the id-less `click <name>` rows `_click_pending` marks, once the world points exist.

    A pending row's name is carried by several gameobject_template entries and the quest-objective rule did not
    pick one. The point is the row's own `|goto`, else its block's (`point`, located like any row's); the entry
    whose spawn is nearest that point on its map within CLICK_NAME_SPAWN_RADIUS wins (ties: the lower entry).
    The row then becomes a `click` on it (its point is the block's when the line has none). A row nothing
    resolves ends as it did before: an `objective` row, dropped when it carried no quest, point or npc.
    Returns the outcome counts, or None when a spawn query failed (the pending rows end as unresolved).
    """
    pending = [r for r in records if "_click_pending" in r]
    counts = Counter()
    if not pending:
        return counts
    spawns = {}
    if db_cmd:
        spawns = world_points(db_cmd, "gameobject", sorted({e for r in pending for e in r["_click_pending"]["cands"]}))
    failed = spawns is None
    spawns = spawns or {}
    step_rows = click_step_rows(records, pending)
    drop = []
    for r in pending:
        pend = r.pop("_click_pending")
        probe = dict(r, coords=pend["point"], loc_source=None)
        probe.pop("map_id", None)
        locate_records([probe], uimap_index, librover, overrides)
        best = None
        if probe.get("map_id") is not None and probe.get("world_x") is not None:
            for e in sorted(pend["cands"]):
                d = nearest_on_map(spawns.get(e, ()), probe["map_id"], probe["world_x"], probe["world_y"])
                if d is not None and d <= CLICK_NAME_SPAWN_RADIUS and (best is None or d < best[0]):
                    best = (d, e)
        if best is None:
            counts["unresolved"] += 1
            if pend["drops"]:
                drop.append(r)
            continue
        r["action"] = "click"
        r["gameobject_id"] = best[1]
        r["gameobject_name"] = pend["name"]
        bind = pend.get("bind")
        if bind:
            # Item 1317: the binding a click with a known object takes at parse time (parse_zygor_steps).
            pair = bind["chest"].get(best[1])
            if pair:
                r["quest_id"], r["objective_index"] = pair      # a chest a collect objective loots: stays unbound
                if r.get("coords") is None:
                    r["coords"] = bind["coords"]
            else:
                drop += bind_click_row(r, bind, step_rows)
                counts["bound"] += 1
            if r.get("coords") is not None:
                locate_records([r], uimap_index, librover, overrides)
        if r.get("coords") is None:
            r["coords"] = pend["point"]
            locate_records([r], uimap_index, librover, overrides)
        counts["resolved"] += 1
        CLICK_NEAREST.append((r["guide"], r["order"], r["raw"], best[1], round(best[0], 1), len(pend["cands"])))
    if drop:
        gone = {id(r) for r in drop}
        records[:] = [r for r in records if id(r) not in gone]
    clear_pending_drops(records)
    return None if failed else counts


def click_step_rows(records, clicks):
    """`{(guide, step order): its rows}` of the steps the click rows `clicks` belong to."""
    steps = {(r.get("guide"), r.get("order")): [] for r in clicks}
    for r in records:
        rows = steps.get((r.get("guide"), r.get("order")))
        if rows is not None:
            rows.append(r)
    return steps


def bind_click_row(r, bind, step_rows):
    """Bind a resolved id-less click row to its block's `|q` pairs, as a click with a known object binds at
    parse time. Returns the block's rows that binding covers (`_pend_dropq`, `_pend_droptext`), for the caller to
    drop; `step_rows` is `click_step_rows`' index."""
    r["quest_id"], r["objective_index"] = bind["pairs"][0]
    r["bound"] = True
    r["conditions"] = bind["conditions"]
    goals = [(q, n, bind["counts"][(q, n)]) for q, n in bind["pairs"] if (q, n) in bind["counts"]]
    if goals:
        r["count_goals"] = goals
    if r.get("coords") is None:
        r["coords"] = bind["coords"]
    r["respawn_target"] = _respawn_target(r)
    return [x for x in step_rows[(r.get("guide"), r.get("order"))]
            if x is not r and (x.get("_pend_dropq") or (x.get("_pend_droptext") and not _respawn_target(x)
                                                        and not x.get("item_id") and not x.get("spell_id")))]


def clear_pending_drops(records):
    """Clear the block flags a pending click's binding would use, except in the blocks whose id-less click still waits
    for resolve_click_spellclick_creatures to bind it."""
    waiting = {(r.get("guide"), r.get("order")) for r in records if "bind" in r.get("_click_name", ())}
    for r in records:
        if (r.get("guide"), r.get("order")) not in waiting:
            r.pop("_pend_dropq", None)
            r.pop("_pend_droptext", None)


GO_FLAG_NOT_SELECTABLE = 0x10
UNIT_NPC_FLAG_SPELLCLICK = 0x1000000
CLICK_SPELLCLICK_ROWS = []      # (guide, step order, line, creature entry, distance) of every click row turned into a spellclick talk
CLICK_UNSELECTABLE_ROWS = []    # (guide, step order, line, gameobject entry) of every click row left on a not-selectable object, demoted


def load_click_name_facts(db_cmd, go_entries, names):
    """`({gameobject entry: gameobject_template_addon.flags}, {lower name: [spellclick creature entries]})`, or None.

    A spellclick creature is a `creature_template` with npcflag UNIT_NPC_FLAG_SPELLCLICK and an
    `npc_spellclick_spells` row.
    """
    flags, creatures = {}, defaultdict(list)
    for chunk in _chunks(sorted(go_entries)):
        rows = _db_rows(db_cmd, "SELECT entry, flags FROM gameobject_template_addon WHERE entry IN (%s);"
                        % ",".join(map(str, chunk)), 2)
        if rows is None:
            return None
        flags.update({int(a): int(b) for a, b in rows if a.strip().isdigit() and b.strip().lstrip("-").isdigit()})
    for chunk in _chunks(sorted(names)):
        rows = _db_rows(db_cmd, "SELECT DISTINCT t.entry, LOWER(t.name) FROM creature_template t "
                        "JOIN npc_spellclick_spells s ON s.npc_entry = t.entry WHERE t.npcflag & %d "
                        "AND LOWER(t.name) IN (%s);" % (UNIT_NPC_FLAG_SPELLCLICK, ",".join(sql_literal(n.lower(), mode="quote") for n in chunk)), 2)
        if rows is None:
            return None
        for a, n in rows:
            if a.strip().isdigit():
                creatures[n.strip()].append(int(a))
    return flags, dict(creatures)


def resolve_click_spellclick_creatures(records, uimap_index, librover, overrides, db_cmd, vehicle_npcs=None):
    """Item 1163: an id-less `click <name>` row whose name has no selectable gameobject near its point, and a
    spellclick creature near it, becomes a `talk` row on that creature, as a `clicknpc <name>##<entry>` line
    compiles (the runtime spell-clicks it; `in_vehicle` when `clicknpc_boards_vehicle`).

    The point is the row's own, else its block's, located like any row's; "near" is CLICK_NAME_SPAWN_RADIUS on the
    point's map. A selectable gameobject (gameobject_template_addon.flags & GO_FLAG_NOT_SELECTABLE == 0) near
    the point wins and the row stays a click. A row that stays a click on a not-selectable gameobject is never
    a click target: it falls back to the `objective` row it was before the click existed (dropped when it carried no
    quest, npc or point). A row that names no object and has no quest or point of its own (`drops`: `click Windyfin
    Gorloc Corpse` above its block's `|q 66104/2 |goto` line) is kept only when a creature takes it; then it binds the
    block's `|q` (`bind`, bind_click_row) and the block's text row for that objective goes. Returns the outcome counts,
    or None when a query failed (the rows stay as they are, the `drops` rows are dropped).
    """
    marked = [r for r in records if "_click_name" in r]
    counts = Counter()
    if not marked:
        clear_pending_drops(records)
        return counts
    go_entries = {e for r in marked for e in r["_click_name"]["cands"]}
    names = {r["_click_name"]["name"].lower() for r in marked}
    facts = load_click_name_facts(db_cmd, go_entries, names) if db_cmd else None
    spawns = world_points(db_cmd, "gameobject", sorted(go_entries)) if facts else None
    creature_ids = sorted({e for v in facts[1].values() for e in v}) if facts else []
    cspawns = world_points(db_cmd, "creature", creature_ids) if facts else None
    if facts is None or spawns is None or cspawns is None:
        # A row that waited only for this pass ends as it would have without it: dropped.
        gone = {id(r) for r in marked if r.pop("_click_name")["drops"]}
        records[:] = [r for r in records if id(r) not in gone]
        clear_pending_drops(records)
        return None
    flags, by_name = facts
    selectable = lambda e: not (flags.get(e, 0) & GO_FLAG_NOT_SELECTABLE)
    step_rows = click_step_rows(records, marked)
    drop = []
    for r in marked:
        pend = r.pop("_click_name")
        probe = dict(r, coords=pend["point"], loc_source=None)
        probe.pop("map_id", None)
        locate_records([probe], uimap_index, librover, overrides)
        where = (probe.get("map_id"), probe.get("world_x"), probe.get("world_y"))
        near = lambda sp: (nearest_on_map(sp, *where) if None not in where else None)
        within = lambda d: d is not None and d <= CLICK_NAME_SPAWN_RADIUS
        if pend.get("by_id"):
            # Item 1321: an id-bearing click keeps its object when any spawn of it (any flags) stands on the
            # point's map: a far one is still the object the line means (Eye of Twilight 206569, the quest
            # ender of 27947, 450 yd from its point beside the same-name creature 48116). With none on that
            # map, a same-name spellclick creature near the point takes the row. No creature: the row stays as
            # it is (no objective fallback).
            if any(near(spawns.get(e, ())) is not None for e in pend["cands"]):
                counts["id_object_on_map"] += 1
                continue
        elif any(selectable(e) and within(near(spawns.get(e, ()))) for e in pend["cands"]):
            counts["selectable_object"] += 1
            if pend.get("drops"):
                drop.append(r)
            continue
        best = None
        for e in sorted(by_name.get(pend["name"].lower(), ())):
            d = near(cspawns.get(e, ()))
            if within(d) and (best is None or d < best[0]):
                best = (d, e)
        if best is not None:
            r["action"] = "talk"
            r["npc_id"], r["npc_name"] = best[1], split_zygor_name(pend["name"])[0] or pend["name"]
            r["gameobject_id"] = None
            r.pop("gameobject_name", None)
            r.pop("gameobject_ids", None)
            if r.get("coords") is None:
                r["coords"] = pend["point"]
                locate_records([r], uimap_index, librover, overrides)
            if not r.get("in_vehicle") and clicknpc_boards_vehicle(best[1], vehicle_npcs):
                r["in_vehicle"] = 1
            if pend.get("bind"):
                drop += bind_click_row(r, pend["bind"], step_rows)
                locate_records([r], uimap_index, librover, overrides)
                counts["bound"] += 1
            counts["spellclick_creature"] += 1
            CLICK_SPELLCLICK_ROWS.append((r["guide"], r["order"], r["raw"], best[1], round(best[0], 1)))
        elif (r["action"] == "click" and r.get("gameobject_id") and not selectable(r["gameobject_id"])
              and not pend.get("by_id")):
            CLICK_UNSELECTABLE_ROWS.append((r["guide"], r["order"], r["raw"], r["gameobject_id"]))
            r["action"] = "objective"
            r["gameobject_id"] = None
            r.pop("gameobject_name", None)
            r.pop("gameobject_ids", None)
            counts["unselectable_object"] += 1
            if not (r.get("quest_id") or r.get("npc_id")):
                drop.append(r)
        elif pend.get("drops"):
            counts["unresolved_dropped"] += 1
            drop.append(r)
    if drop:
        gone = {id(r) for r in drop}
        records[:] = [r for r in records if id(r) not in gone]
    for r in records:
        r.pop("_pend_dropq", None)
        r.pop("_pend_droptext", None)
    return counts


ITEM_TRIGGER_ON_USE = 0         # ItemEffect.TriggerType ITEM_SPELLTRIGGER_ON_USE
CONDITION_SOURCE_SPELL_IMPLICIT_TARGET = 13
CONDITION_OBJECT_ENTRY_GUID = 31
TYPEID_UNIT = 3


def load_item_use_spells(dbc_dir, items):
    """`{item: [on-use spell ids]}` from ItemXItemEffect + ItemEffect, or None if the DB2s cannot be read."""
    reader = os.path.join(str(repo_root()), "dev-tools", "wowdb2")
    if not os.path.isdir(reader) or not os.path.isdir(dbc_dir):
        return None
    if reader not in sys.path:
        sys.path.insert(0, reader)
    try:
        import wowdb2
        link = wowdb2.open_table("ItemXItemEffect", directory=dbc_dir)
        effect = wowdb2.open_table("ItemEffect", directory=dbc_dir).by_id
    except (ImportError, OSError, KeyError):
        return None
    out = defaultdict(list)
    for r in link.records:
        e = effect.get(r["ItemEffectID"])
        if r["ItemID"] in items and e is not None and e["TriggerType"] == ITEM_TRIGGER_ON_USE and e["SpellID"]:
            out[r["ItemID"]].append(e["SpellID"])
    return out


def load_spell_target_units(db_cmd, spells):
    """`{spell: {creature entries}}` its implicit-target conditions accept (positive OBJECT_ENTRY_GUID on a unit),
    or None if a query failed."""
    out = defaultdict(set)
    for chunk in _chunks(sorted(spells)):
        rows = _db_rows(db_cmd, "SELECT SourceEntry, ConditionValue2 FROM conditions "
                                "WHERE SourceTypeOrReferenceId = %d AND ConditionTypeOrReference = %d "
                                "AND ConditionValue1 = %d AND ConditionValue2 > 0 AND NegativeCondition = 0 "
                                "AND SourceEntry IN (%s);"
                        % (CONDITION_SOURCE_SPELL_IMPLICIT_TARGET, CONDITION_OBJECT_ENTRY_GUID, TYPEID_UNIT,
                           ",".join(map(str, chunk))), 2)
        if rows is None:
            return None
        for spell, entry in rows:
            out[int(spell)].add(int(entry))
    return out


def load_creature_entry_names(db_cmd, entries):
    """`{entry: name}` from `world.creature_template`, or None if a query failed."""
    out = {}
    for chunk in _chunks(entries):
        rows = _db_rows(db_cmd, "SELECT entry, name FROM creature_template WHERE entry IN (%s);"
                        % ",".join(map(str, chunk)), 2)
        if rows is None:
            return None
        out.update((int(e), n) for e, n in rows)
    return out


# Item 1176: how far a vehicle that carries the ability may spawn from the ride step's point (a bare `click <vehicle>`
# names no entry); the Death Knight starter's horses all lie within 70 yd of it.
VEHICLE_ABILITY_SPAWN_RADIUS = 150.0
PET_BAR_SLOTS = 10      # MAX_UNIT_ACTION_BAR_INDEX: the runtime reads slot `pet_action - 1` of a 10-slot bar


class DataGap(Exception):
    pass


class VehicleAbilityData:
    """The world data `resolve_vehicle_ability_rows` reads, loaded lazily: spell ids by name (SpellName), the
    `creature_template_spell` rows, creature entries by name and their spawns. A failed lookup raises DataGap."""

    def __init__(self, db_cmd, dbc_dir):
        self.db_cmd, self.dbc_dir = db_cmd, dbc_dir
        self._spell_names = None

    def spell_ids(self, name):
        if self._spell_names is None:
            reader = os.path.join(str(repo_root()), "dev-tools", "wowdb2")
            if reader not in sys.path:
                sys.path.insert(0, reader)
            try:
                import wowdb2
                table = wowdb2.open_table("SpellName", directory=self.dbc_dir)
                names = defaultdict(set)
                for r in table.records:
                    if r["Name"]:
                        names[r["Name"].strip().lower()].add(r.id)
            except (ImportError, OSError, KeyError) as exc:
                raise DataGap("SpellName unreadable: %s" % exc)
            self._spell_names = names
        return self._spell_names.get(name.strip().lower(), set())

    def vehicle_spells(self, entries=None, spells=None):
        """`[(creature entry, Index, spell)]` of the `creature_template_spell` rows of those entries or spells."""
        col, ids = ("CreatureID", entries) if entries is not None else ("Spell", spells)
        if not ids:
            return []
        sql = ("SELECT CreatureID, `Index`, Spell FROM creature_template_spell WHERE %s IN (%s);"
               % (col, ",".join(str(int(i)) for i in sorted(ids))))
        rows = _db_rows(self.db_cmd, sql, 3)
        if rows is None:
            raise DataGap("creature_template_spell query failed")
        return [(int(a), int(b), int(c)) for a, b, c in rows
                if a.strip().isdigit() and b.strip().isdigit() and c.strip().isdigit()]

    def creature_ids(self, name):
        found = load_creature_names(self.db_cmd, [name.strip().lower()])
        if found is None:
            raise DataGap("creature_template query failed")
        return set(found.get(name.strip().lower(), ()))

    def spawns(self, entries):
        got = world_points(self.db_cmd, "creature", sorted(entries))
        if got is None:
            raise DataGap("creature spawns unreadable")
        return got


def resolve_vehicle_ability_rows(records, data):
    """Item 1176: bind a `Use the "<Ability>" ability [next to <NPC>]` row (`vehicle_ability_line`) to its spell,
    pet-bar slot and target creature. Returns the outcome counts; a row that cannot be bound keeps NULL columns
    and `ability_unresolved` / `ability_npc_unresolved` for the coverage report.

    The ability is a spell of the vehicle the bot sits on: the nearest preceding `|invehicle` or `clicknpc` row of the
    same guide is the ride; its vehicle is the creature entries the step's `clicknpc` lines name (or, when none of them
    carries the spell, the same-named creatures that do), or - a bare `click <Name>`
    - the creatures that carry a spell of that name in `creature_template_spell` and spawn within
    VEHICLE_ABILITY_SPAWN_RADIUS of the ride's point. Exactly one (spell, Index) pair over those vehicles binds
    `spell_id` and `pet_action` = Index + 1 (the runtime reads slot `pet_action - 1`); none or several leave both
    NULL. `next to <NPC>` is bound as `resolve_dungeon_npc_ids` binds a boss: a name exactly one creature_template
    carries, else the carrier spawned nearest the row's point on its map (TALK_NAME_SPAWN_RADIUS), else NULL."""
    counts = Counter()
    pending = [(i, r) for i, r in enumerate(records) if r.get("ability_name") and r.get("action") == "use"
               and not r.get("item_id") and r.get("spell_id") is None]
    guide_rows = {_guide_copy(r): [] for _i, r in pending}       # the rows of each guide copy, with their index
    for i, r in enumerate(records) if pending else ():
        rows = guide_rows.get(_guide_copy(r))
        if rows is not None:
            rows.append((i, r))
    for i, r in pending:
        try:
            _bind_vehicle_ability(i, r, guide_rows[_guide_copy(r)], data, counts)
            _bind_ability_npc(r, data, counts)
        except DataGap as exc:
            r["ability_unresolved"] = r.get("ability_unresolved") or "no_data"
            counts["no_data"] += 1
            print("vehicle ability pass: %s" % exc, file=sys.stderr)
    return counts


def _guide_copy(r):
    return r.get("source"), r.get("guide"), r.get("faction")


def _bind_vehicle_ability(i, r, guide_rows, data, counts):
    """`i` is the index of `r` in the records; `guide_rows` are the `(index, row)` pairs of its guide copy."""
    # The ride is the nearest preceding row that boards something: an `|invehicle` row, or a `clicknpc` line (the
    # Alliance Death Knight guide steals the Acherus Deathcharger with `clicknpc` and a `|confirm` line, no `|invehicle`).
    is_clicknpc = lambda x: str(x.get("raw", "")).lower().startswith("clicknpc")
    ride = next((x for at, x in reversed(guide_rows) if at < i and (x.get("in_vehicle") or is_clicknpc(x))), None)
    if ride is None:
        r["ability_unresolved"] = "no_vehicle_step"
        counts["no_vehicle_step"] += 1
        return
    clicknpc_rows = [x for _at, x in guide_rows if x["order"] == ride["order"] and is_clicknpc(x)]
    clicked = {int(e) for x in clicknpc_rows for e in re.findall(r"##(\d+)", x["raw"])}
    spells = data.spell_ids(r["ability_name"])
    if not spells:
        r["ability_unresolved"] = "spell_unknown"
        counts["spell_unknown"] += 1
        return
    rows = data.vehicle_spells(spells=spells)
    if clicked:
        named = [x for x in rows if x[0] in clicked]
        if not named:
            # The clicked entry is not the vehicle itself but a same-named template (`clicknpc Acherus Deathcharger##28302`
            # names the Dark Rider's mount; the spellclick vehicle left by the kill is 28782, which carries Horseman's Call).
            names = {n.strip().lower() for x in clicknpc_rows
                     for n in re.findall(r"([^,#]+?)##\d+", re.sub(r"^clicknpc\s+", "", x["raw"], flags=re.I))}
            same_name = set().union(*(data.creature_ids(n) for n in names)) if names else set()
            named = [x for x in rows if x[0] in same_name]
        rows = named
    elif ride.get("map_id") is None or ride.get("world_x") is None:
        rows = []
    else:
        spawns = data.spawns({x[0] for x in rows}) if rows else {}
        rows = [x for x in rows if (nearest_on_map(spawns.get(x[0], ()), ride["map_id"], ride["world_x"],
                                                    ride["world_y"]) or 1e9) <= VEHICLE_ABILITY_SPAWN_RADIUS]
    pairs = {(spell, index) for _entry, index, spell in rows}
    if len(pairs) != 1:
        r["ability_unresolved"] = "ability_ambiguous" if pairs else "ability_not_on_vehicle"
        counts[r["ability_unresolved"]] += 1
        return
    spell, index = pairs.pop()
    r["spell_id"] = spell
    if r.get("pet_action") is None and 1 <= index + 1 <= PET_BAR_SLOTS:
        r["pet_action"] = index + 1
    r["ability_bound"] = "clicked" if clicked else "near_ride"
    counts[r["ability_bound"]] += 1


def _bind_ability_npc(r, data, counts):
    name = r.get("ability_npc_name")
    if not name or r.get("npc_id"):
        return
    entries = sorted(data.creature_ids(name))
    if len(entries) == 1:
        r["npc_id"], r["npc_name"] = entries[0], name
        counts["npc_unique_name"] += 1
        return
    best = None
    if entries and r.get("map_id") is not None and r.get("world_x") is not None:
        spawns = data.spawns(entries)
        for e in entries:
            d = nearest_on_map(spawns.get(e, ()), r["map_id"], r["world_x"], r["world_y"])
            if d is not None and d <= TALK_NAME_SPAWN_RADIUS and (best is None or d < best[0]):
                best = (d, e)
    if best is None:
        r["ability_npc_unresolved"] = "ambiguous" if entries else "unknown"
        counts["npc_" + r["ability_npc_unresolved"]] += 1
        return
    r["npc_id"], r["npc_name"] = best[1], name
    counts["npc_by_spawn"] += 1


def resolve_use_targets(records, db_cmd, dbc_dir):
    """Item 804: the `npc_id` of a `use` row that names no creature, from its item's on-use spell.

    A guide often names the creature a quest item works on only in a `|tip` (`use the Harvest
    Watcher Heart##57954` / `|tip Use it on an Overloaded Harvest Golem.`). The spell carries it:
    its `conditions` rows of source type 13 (CONDITION_SOURCE_TYPE_SPELL_IMPLICIT_TARGET) name the
    creature entries its targeting accepts (79436 -> 42381). Exactly one entry over all the item's
    on-use spells binds the row (`conditions`); several leave it NULL (`conditions_ambiguous`) for
    the engine's nearest-of-entries fallback; none (`no_conditions`) leaves it as it was. Returns
    the outcome counts, or None if a lookup failed.
    """
    pending = [r for r in records if r.get("action") == "use" and r.get("item_id") and r.get("npc_id") is None]
    if not pending:
        return Counter()
    item_spells = load_item_use_spells(dbc_dir, {r["item_id"] for r in pending})
    if item_spells is None:
        return None
    units = load_spell_target_units(db_cmd, {s for ss in item_spells.values() for s in ss})
    if units is None:
        return None
    names = load_creature_entry_names(db_cmd, sorted({e for es in units.values() for e in es}))
    if names is None:
        return None
    counts = Counter()
    for r in pending:
        entries = set()
        for spell in item_spells.get(r["item_id"], ()):
            entries |= units.get(spell, set())
        if len(entries) == 1:
            how = "conditions"
            r["npc_id"] = entries.pop()
            r["npc_name"] = names.get(r["npc_id"])
        else:
            how = "conditions_ambiguous" if entries else "no_conditions"
        r["use_bound"] = how
        counts[how] += 1
    return counts


def check_giver_positions(records, givers, creature_spawns):
    """Cross-check (i): accept/turnin points against the quest giver's nearest spawn on the map.

    Returns `{'compared', 'median', 'within': {5: n, ...}, 'other_map': [rec...], 'no_spawn': n,
    'no_giver': n}`. A giver that spawns only on other maps is listed, not moved (user decision:
    Zygor's map stays).
    """
    dists, other_map = [], []
    no_spawn = no_giver = 0
    for rec in records:
        if rec.get("action") not in ("accept", "turnin") or not rec.get("quest_id"):
            continue
        if rec.get("loc_source") not in ("zone", "manual") or rec.get("map_id") is None:
            continue
        entry = givers.get(rec["quest_id"])
        ids = entry["S" if rec["action"] == "accept" else "E"] if entry else set()
        if not ids:
            no_giver += 1
            continue
        cands = [s for i in ids for s in creature_spawns.get(i, ())]
        if not cands:
            no_spawn += 1
            continue
        d = nearest_on_map(cands, rec["map_id"], rec["world_x"], rec["world_y"])
        if d is None:
            other_map.append(rec)
        else:
            dists.append(d)
    dists.sort()
    n = len(dists)
    return {"compared": n, "median": statistics.median(dists) if n else None,
            "within": {t: sum(d <= t for d in dists) for t in CHECK_THRESHOLDS},
            "other_map": other_map, "no_spawn": no_spawn, "no_giver": no_giver}


def check_target_positions(records, creature_spawns, object_spawns):
    """Cross-check (ii): a kill/talk row's creature, or a click row's object, against its nearest
    spawn on the converted map. Returns `{'checked', 'outliers': [(rec, yards)], 'unchecked': n}`;
    a row with neither anchor, or no spawn on the map, is unchecked (it stays converted)."""
    checked, unchecked, outliers = 0, 0, []
    for rec in records:
        if rec.get("loc_source") not in ("zone", "manual") or rec.get("map_id") is None:
            continue
        if rec.get("npc_id"):
            spawns = creature_spawns.get(rec["npc_id"], ())
        elif rec.get("gameobject_id"):
            spawns = object_spawns.get(rec["gameobject_id"], ())
        else:
            unchecked += 1
            continue
        d = nearest_on_map(spawns, rec["map_id"], rec["world_x"], rec["world_y"])
        if d is None:
            unchecked += 1
            continue
        checked += 1
        if d > CHECK_OUTLIER_YARDS:
            outliers.append((rec, d))
    return {"checked": checked, "unchecked": unchecked, "outliers": outliers}


def check_report(records, db_cmd):
    """The `--check-report` text, or a one-line reason when the world DB is unreachable."""
    located = [r for r in records if is_leveling_step(r) and r.get("map_id") is not None]
    quests = {r["quest_id"] for r in located if r.get("action") in ("accept", "turnin") and r.get("quest_id")}
    givers = creature_givers(db_cmd, quests)
    if givers is None:
        return "check-report: world DB unreachable (givers); skipped\n"
    npcs = {i for g in givers.values() for k in g.values() for i in k}
    npcs |= {r["npc_id"] for r in located if r.get("npc_id")}
    cspawns = world_points(db_cmd, "creature", npcs)
    ospawns = world_points(db_cmd, "gameobject", {r["gameobject_id"] for r in located if r.get("gameobject_id")})
    if cspawns is None or ospawns is None:
        return "check-report: world DB unreachable (spawns); skipped\n"
    g = check_giver_positions(located, givers, cspawns)
    t = check_target_positions(located, cspawns, ospawns)
    lines = ["-- check-report (item 505) --",
             f"(i) accept/turnin vs the quest giver's nearest spawn on the converted map: "
             f"{g['compared']} compared, {g['no_giver']} quests with no giver row, "
             f"{g['no_spawn']} givers unspawned in the DB, {len(g['other_map'])} givers spawned only on other maps"]
    if g["compared"]:
        lines.append(f"    median {g['median']:.1f} yd; " + ", ".join(
            f"<= {t_} yd: {n} ({100.0 * n / g['compared']:.1f}%)" for t_, n in g["within"].items()))
    lines.append("    steps whose giver spawns only on other maps (Zygor's map kept):")
    for r in g["other_map"]:
        lines.append(f"      {r['guide']} | step {r['order']} | {r['action']} quest {r['quest_id']} "
                     f"| zone map {r['map_id']}")
    lines.append(f"(ii) kill/talk creature or click object vs nearest spawn on the converted map: "
                 f"{t['checked']} checked, {t['unchecked']} unchecked (no anchor or no spawn on the map), "
                 f"{len(t['outliers'])} outliers > {CHECK_OUTLIER_YARDS:g} yd")
    for r, d in sorted(t["outliers"], key=lambda x: -x[1]):
        lines.append(f"      {r['guide']} | step {r['order']} | {r['action']} "
                     f"{'npc ' + str(r['npc_id']) if r.get('npc_id') else 'object ' + str(r['gameobject_id'])} "
                     f"| map {r['map_id']} | {d:.0f} yd")
    return "\n".join(lines) + "\n"


# --- Roadmap item 945: the `|goto ... < N` arrival radius of a leveling arrival row ------------------

ZYP_COMPLETE_TAG_RE = re.compile(r"\|c(?=\s|\||$)")
ARRIVE_RADIUS_CLASSES = ("c", "noway", "other", "interaction_excluded")


def arrive_radius_class(r):
    """`(class, radius)` of a leveling row with an arrival candidate, else None.

    A candidate is an `objective` row with no objective index, no npc/gameobject/item id and no instance map,
    whose own line's `|goto` carries `< N`. The class says why it keeps the radius: `c` (the goto is Zygor's
    completion test), `noway` (the radius still means arrived), `other`; `interaction_excluded` (the line's
    verb is an interaction whose target did not resolve: the interaction completes the step) gets none."""
    if r.get("instance_map") is not None or r.get("action") != "objective":
        return None
    if (r.get("objective_index") is not None and r["objective_index"] >= 0) or r.get("npc_id") \
            or r.get("gameobject_id") or r.get("item_id"):
        return None
    line = (r.get("raw") or "").lstrip("'")
    gm = ZYP_GOTO_RE.search(line)
    if not gm or not gm.group(4) or float(gm.group(4)) <= 0:
        return None
    radius = float(gm.group(4))
    if ZYP_COMPLETE_TAG_RE.search(line):
        return "c", radius
    if "|noway" in line:
        return "noway", radius
    vm = re.match(r"(\w[\w-]*)", line)
    verb = vm.group(1).lower() if vm else ""
    if verb in ZYGOR_VERB_ACTIONS or verb in ZYP_BIND_VERBS:
        return "interaction_excluded", radius
    return "other", radius


def assign_arrive_radius(records):
    """Store `arrive_radius` on the leveling arrival rows `arrive_radius_class` keeps; returns
    `(per-guide Counter, per-class Counter, per-class sample lines)`."""
    per_guide, per_class, samples = Counter(), Counter(), defaultdict(list)
    for r in records:
        got = arrive_radius_class(r)
        if got is None:
            continue
        cls, radius = got
        per_class[cls] += 1
        if len(samples[cls]) < 5:
            samples[cls].append("%s | step %s | %s" % (r.get("guide"), r.get("order"), r.get("raw")))
        if cls != "interaction_excluded":
            r["arrive_radius"] = radius
            per_guide[r.get("guide")] += 1
    return per_guide, per_class, samples


def report_arrive_radius(records):
    per_guide, per_class, samples = assign_arrive_radius(records)
    for g in sorted(per_guide):
        print(f"arrive radius: {g}: {per_guide[g]}")
    print(f"arrive radius: total {sum(per_guide.values())} rows over {len(per_guide)} guides")
    print("arrive radius classes: " + ", ".join(f"{k}={per_class[k]}" for k in ARRIVE_RADIUS_CLASSES))
    for k in ARRIVE_RADIUS_CLASSES:
        for x in samples[k]:
            print(f"  arrive radius sample [{k}]: {x}")


def apply_locations(args, records, uimap_index):
    """Item 505: locate every leveling row, print the outcome, fail loudly on unresolved zones."""
    librover = load_librover(args.client)
    overrides = load_zone_overrides()
    counts, unresolved, used = locate_records(records, uimap_index, librover, overrides)
    # Item 1069: the instance entrance / exit rows, before inheritance gives them the portal row's point.
    targets = load_teleport_targets(args.db) if getattr(args, "db_given", False) and any(
        r.get("map_goto") for r in records) else None
    itrans = locate_instance_transitions(records, uimap_index, librover, overrides, targets)
    print("instance transitions:", ", ".join(f"{k}={itrans[k]}" for k in (
        "enter", "inside", "inside_target", "leave", "enter_unresolved", "leave_unresolved", "inside_unresolved", "nodb", "enter_dropped", "dropped_leave")))
    for t in INSTANCE_TRANSITIONS:
        print("  instance transition: %s | step %s | %s map %s | %s | map %s x=%s y=%s" % t)
    click = resolve_click_name_spawns(records, uimap_index, librover, overrides,
                                      args.db if getattr(args, "db_given", False) else None)
    if click is None:
        print("click name nearest-spawn pass: a --db query failed, the rows stay unresolved", file=sys.stderr)
    else:
        print("id-less click rows by nearest spawn: " + ", ".join(f"{k}={click[k]}" for k in ("resolved", "unresolved")))
    # Item 1163: an id-less click by name that means a spellclick creature (no selectable object of the name near it).
    sc_db = args.db if getattr(args, "db_given", False) else None
    sc = resolve_click_spellclick_creatures(
        records, uimap_index, librover, overrides, sc_db,
        load_vehicle_npcs(sc_db, args.dbc) if sc_db and any("_click_name" in r for r in records) else None)
    if sc is None:
        if sc_db:
            print("click spellclick-creature pass: a --db query failed, the rows stay clicks", file=sys.stderr)
    else:
        print("id-less click rows by spellclick creature: " + ", ".join(
            f"{k}={sc[k]}" for k in ("spellclick_creature", "selectable_object", "unselectable_object")))
        for row in CLICK_SPELLCLICK_ROWS:
            print("  click -> spellclick talk: %s | step %s | %s | npc %s | %s yd" % row)
        for row in CLICK_UNSELECTABLE_ROWS:
            print("  click on a not-selectable object -> objective: %s | step %s | %s | object %s" % row)
    unlocated, inherited, open_steps = inherit_locations(records)
    fallback = Counter()
    if getattr(args, "db_given", False):
        # Item 924: before the location fallback, so a point-less row is located at its new npc's spawns.
        # Item 1167: before the unspawned pass and the scripted-event pass, which then read the repointed npc.
        args.event_data = EventData(args.db, args.tc_src, args.dbc)
        if any(r.get("source") == "rxp" for r in records):
            rxp_ids = resolve_rxp_rows(records, args.db)
            if rxp_ids is None:
                print("rxp id pass skipped: a --db query failed", file=sys.stderr)
            else:
                print("rxp sticky windows of steps typed as kills by their objective:", rxp_extend_sticky(records))
                print("rxp rows by quest objective / name:", ", ".join(f"{k}={v}" for k, v in sorted(rxp_ids.items())) or "none")
        numbered = args.event_data.quest_objectives({r["quest_id"] for r in records if r.get("quest_id") and r.get("objective_index")})
        clicks = load_click_item_data(args.db, args.event_data)
        if args.event_data.failed or clicks is None:
            print("objective number and click object passes skipped: a --db query failed", file=sys.stderr)
        else:
            fixed = fix_objective_numbers(records, numbered)
            print("rows by the quest's present objectives:", ", ".join(f"{k}={fixed[k]}" for k in ("renumbered", "dropped", "kept")))
            print("click rows moved to the object that holds the item:", fix_click_item_objects(records, numbered, *clicks))
        credit_caster = resolve_credit_caster_kill_ids(records, args.event_data)
        kdata = load_unspawned_kill_data(args.db, records)
        if kdata is None:
            print("unspawned kill id pass skipped: a --db query failed", file=sys.stderr)
        else:
            kc = resolve_unspawned_kill_ids(records, *kdata)
            print("kill rows off an unspawned npc:",
                  f"credit_caster={credit_caster}, " + ", ".join(f"{k}={kc[k]}" for k in ("line_id", "objective_credit", "name_creditor", "event_step", "no_spawned_creditor",
                                                       "creditor_far", "not_a_kill_objective", "no_point",
                                                       "no_objective")))
        # Before the fallback: a talk row bound here can then be located at its NPC's spawn.
        talk = resolve_talk_npc_names(records, args.db)
        if talk is None:
            print("talk npc name pass skipped: a --db query failed", file=sys.stderr)
        else:
            print("id-less talk rows by world-data name:",
                  ", ".join(f"{k}={talk[k]}" for k in ("name", "name_quest", "name_spawn", "name_map", "name_ambiguous", "name_unknown")))
            print("reminder talk rows with no placed npc dropped:", drop_unplaced_reminder_talks(records))
        ability = resolve_vehicle_ability_rows(records, VehicleAbilityData(args.db, args.dbc))
        print("vehicle ability rows:", ", ".join(f"{k}={n}" for k, n in sorted(ability.items())) or "none")
        use = resolve_use_targets(records, args.db, args.dbc)
        if use is None:
            print("use target pass skipped: a --db query or the item DB2s failed", file=sys.stderr)
        else:
            print("target-less use rows by item spell conditions:",
                  ", ".join(f"{k}={use[k]}" for k in ("conditions", "conditions_ambiguous", "no_conditions")))
        data = load_fallback_data(args.db, records)
        if data is None:
            print("location fallback skipped: a --db query failed", file=sys.stderr)
        else:
            fallback = fallback_locations(records, *data)
        drop_gone_objective_rows(records)
        # After the fallback, whose places come from the addon's own points and not from a giver's.
        credit_data = args.credit_data = load_credit_givers(args.db, args.event_data)
        if credit_data is None:
            print("credit giver pass skipped: a --db query failed", file=sys.stderr)
        else:
            talk = fix_talk_options(records, numbered, credit_data)
            print("talk rows by the option that credits:", ", ".join(f"{k}={talk[k]}" for k in ("option", "objective")))
            cg = resolve_credit_givers(records, numbered, credit_data)
            print("kill rows on a credit entry by its giver:",
                  ", ".join(f"{k}={cg[k]}" for k in ("talk", "click", "kill", "objective", "options", "moved")) + "; left:",
                  ", ".join(f"{k}={cg[k]}" for k in CREDIT_GIVER_REASONS))
    hunt = apply_hunt_points(records, uimap_index, librover, overrides,
                             args.db if getattr(args, "db_given", False) else None, used)
    print(f"hunt points: zygor={hunt['zygor']} spawns={hunt['spawns']} unresolved={hunt['unresolved']} "
          f"rows={hunt['rows']}")
    if hunt["nodb"]:
        print(f"hunt point spawn fallback skipped for {hunt['nodb']} row(s): no readable --db")
    print("located steps by loc_source:",
          ", ".join(f"{k}={counts[k]}" for k in ("zone", "manual", "unresolved")),
          f"inherited={inherited}",
          ", ".join(f"{k}={fallback[k]}" for k in ("npc", "poi", "stand")),
          f"(auto-complete turn-ins as stand={fallback['stand_auto_complete']},",
          f"use rows with a POI on another map as stand={fallback['stand_use_other_map']},",
          f"accepts of summon-only starters as stand={fallback['stand_giver_unspawned']})",
          "(LibRover: %s)" % (f"{len(librover)} zones" if librover else "MISSING"))
    print(f"steps still unlocated after inheritance: {open_steps} step(s), {unlocated} row(s) "
          f"(no point of their own and no located row in their step)")
    for row in stale_overrides(overrides, used):
        print(f"STALE zone-map override (matched no step): {row[0]}\t{row[1]}\t"
              f"{'*' if row[2] is None else row[2]}\t{row[3]}")
    if unresolved:
        names = Counter()
        for (_guide, zone, floor), n in unresolved.items():
            names[(zone, floor)] += n
        print(f"UNRESOLVED zone/floor: {len(names)} name(s), {sum(names.values())} row(s) in "
              f"{len({g for g, _z, _f in unresolved})} guide(s)")
        for (zone, floor), n in sorted(names.items(), key=lambda kv: (-kv[1], kv[0][0], -1 if kv[0][1] is None else kv[0][1])):
            print(f"  {zone}/{'-' if floor is None else floor}: {n} row(s)")
        print("per guide:")
        print("\n".join(unresolved_report(unresolved)))
        if not args.allow_unresolved:
            print("compile_guides: unresolved zone/floor names (add a row to "
                  "tools/guide-compiler/zone-map-overrides.tsv, or pass --allow-unresolved)",
                  file=sys.stderr)
            sys.exit(1)


def report_condition_names(args):
    """Item 508 (typings): a condition name nothing resolved fails the compile like an unresolved zone."""
    resolver = COND_RESOLVER
    if resolver is None:
        return
    for kind, name, ids, _reason in resolver.stale():
        print(f"STALE condition-name override (matched no condition): {kind}\t{name}\t{','.join(map(str, ids))}")
    if resolver.missing:
        print(f"UNRESOLVED condition names: {len(resolver.missing)} name(s), {sum(resolver.missing.values())} use(s)")
        for (kind, name), n in sorted(resolver.missing.items(), key=lambda kv: (-kv[1], kv[0])):
            print(f"  {kind}({name!r}): {n} use(s)")
        if not args.allow_unresolved:
            print("compile_guides: unresolved condition names (add a row to "
                  "tools/guide-compiler/condition-name-overrides.tsv, or pass --allow-unresolved)", file=sys.stderr)
            sys.exit(1)


# --- Roadmap item 799: scripted-event steps -------------------------------------------------------
#
# Some Zygor steps cannot be done by acting on what the step names: the quest credit arrives through a
# scripted event the bot must START, HOLD through (dialogue, scene) and only then act. The guide prose
# ("Watch the dialogue") is only a hint (it is flavour on most talk steps); the decision comes from server
# data. A step with a `|q Q/N` goal is a candidate when the credit is a PROXY: the quest has no objectives, or
# objective N's ObjectID is not any target the step names. Each candidate then resolves, at compile time and
# from the world DB, the client DB2s and the C++ scripts (nothing committed as a table):
#   event_trigger   use:<item> | areatrigger:<id> | at_spawn:<SpawnId> | talk:<npc> | click:<go> | unknown
#   event_hold_ms   how long the scene runs before the bot may act, event_hold_src where that came from
#                   (smartai | conversation | cpp | none | unresolved)
#   event_end       vehicle_exit | targets_attackable | credit
#   event_ref       the smart list / file:line the hold was read from (diagnostic)
# They ride on routes.jsonl; routes.sql carries them (bot_guide_step.event_*, migration 2026_10_22_03) only for
# the rows `event_in_scope` keeps - the rest are NULL and keep the plain step behaviour.

CASC_LOCALE_ENUS = 1                            # BroadcastTextDuration.Locale of enUS (CascLocaleBit)
EVENT_UNATTACKABLE = 0x100 | 0x2000000          # UNIT_FLAG_IMMUNE_TO_PC | UNIT_FLAG_UNINTERACTIBLE-ish NOT_SELECTABLE
EVENT_OBJECTIVE_TYPES = (0, 1, 2, 3)            # monster, item, gameobject, talkto: ObjectID is comparable to a target
EVENT_START_EVENTS = (54, 63, 37)               # smart events that run when a summoned/created creature appears
EVENT_GOSSIP_EVENTS = (62, 64)
EVENT_END_RE = re.compile(r"SetImmuneToAll\s*\(\s*false|\bAttackStart\s*\(|"
                          r"\b(?:ExitVehicle|RemoveAllPassengers|EjectPassenger|EjectAllPassengers)\s*\(")
_CPP_UNITS = {"ms": 1, "milliseconds": 1, "s": 1000, "seconds": 1000, "min": 60000, "minutes": 60000,
              "h": 3600000, "hours": 3600000}


def tc_src_default():
    """The main checkout's trinitycore/src (the clone is gitignored, so a worktree has none)."""
    root = repo_root()
    try:
        out = subprocess.run(["git", "-C", str(root), "rev-parse", "--git-common-dir"],
                             capture_output=True, text=True, timeout=30)
        common = out.stdout.strip()
        if out.returncode == 0 and common:
            return str((root / common).resolve().parent / "trinitycore" / "src")
    except (OSError, subprocess.SubprocessError):
        pass
    return str(root / "trinitycore" / "src")


# -- the C++ side: a ScheduleEvent chain read from the scripts -----------------------------------

def cpp_blank_comments(text):
    """`text` with every comment blanked (newlines kept, so offsets and line numbers hold)."""
    return re.sub(r"//[^\n]*|/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S)


def cpp_match_brace(text, open_pos):
    """Index just past the `}` that closes the `{` at `open_pos`, or -1."""
    depth = 0
    for i in range(open_pos, len(text)):
        c = text[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i + 1
    return -1


def cpp_duration_ms(expr):
    """A delay literal in ms: `5s`, `8s + 500ms`, `Seconds(n)`, `Milliseconds(n)`, `std::chrono::seconds(n)`, a bare
    integer (ms); None for anything else (a variable, urand, a function)."""
    total = 0
    expr = expr.strip()
    if not expr:
        return None
    for term in expr.split("+"):
        term = term.strip().replace("std::chrono::", "")
        m = re.fullmatch(r"(\d+)\s*(ms|s|min|h)", term)
        if m:
            total += int(m.group(1)) * _CPP_UNITS[m.group(2)]
            continue
        m = re.fullmatch(r"([A-Za-z]+)\s*\(\s*(\d+)\s*\)", term)
        if m and m.group(1).lower() in _CPP_UNITS:
            total += int(m.group(2)) * _CPP_UNITS[m.group(1).lower()]
            continue
        if re.fullmatch(r"\d+", term):
            total += int(term)
            continue
        return None
    return total


def cpp_split_args(s):
    """Top-level comma split of a call's argument text."""
    out, depth, cur = [], 0, []
    for c in s:
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        if c == "," and depth == 0:
            out.append("".join(cur))
            cur = []
        else:
            cur.append(c)
    out.append("".join(cur))
    return [a.strip() for a in out]


def cpp_schedules(text, lo, hi):
    """The `ScheduleEvent(id, delay ...)` calls in text[lo:hi]: (event name, delay ms or None, conditional, why).

    `conditional` = the call sits inside a nested block or behind a brace-less if/else/for/while (a branch)."""
    blk = text[lo:hi]
    base = 1 if blk.lstrip().startswith("{") else 0
    out = []
    for m in re.finditer(r"\bScheduleEvent\s*\(", blk):
        j, depth = m.end(), 1
        while j < len(blk) and depth:
            depth += {"(": 1, ")": -1}.get(blk[j], 0)
            j += 1
        args = cpp_split_args(blk[m.end():j - 1])
        before = blk[:m.start()]
        d = before.count("{") - before.count("}")
        seg = before[max(before.rfind(";"), before.rfind("{"), before.rfind("}")) + 1:]
        conditional = d > base or bool(re.search(r"\b(?:if|else|for|while)\b", seg))
        ev = re.findall(r"\w+", args[0])[-1] if args and re.findall(r"\w+", args[0]) else ""
        delay = cpp_duration_ms(args[1]) if len(args) > 1 else None
        why = "" if delay is not None else "delay `%s` is not a literal" % (args[1] if len(args) > 1 else "")
        if len(args) > 2 and cpp_duration_ms(args[2]) is not None:
            delay, why = None, "random delay range"
        out.append((ev, delay, conditional, why))
    return out


def cpp_case_span(text, lo, hi, ident):
    """The span of `case [Ns::]ident:` in text[lo:hi] up to the next case/default at its own depth, or None."""
    m = re.search(r"\bcase\s+(?:[\w:]+::)?%s\s*:" % re.escape(ident), text[lo:hi])
    if not m:
        return None
    start = lo + m.end()
    depth, i = 0, start
    while i < hi:
        c = text[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth < 0:
                break
        elif depth == 0 and (text.startswith("case", i) or re.match(r"default\s*:", text[i:i + 12])) \
                and not (text[i - 1].isalnum() or text[i - 1] == "_"):
            break
        i += 1
    return start, i


def cpp_line(text, off):
    return text.count("\n", 0, off) + 1


def cpp_scene_hold(text, cls, entry, credit_names=()):
    """Follow the ScheduleEvent chain from `entry` (a method body span) through `case X:` blocks of `cls` (a class
    span), summing the delays, until the block that ends the scene (SetImmuneToAll(false) / AttackStart( / a cast
    of a credit spell / a vehicle eject) or the last block. Returns {"ms", "first", "last"} (line numbers) or
    {"why"} when a branch, loop or non-literal delay stops the read."""
    end_re = EVENT_END_RE
    if credit_names:
        end_re = re.compile(end_re.pattern + r"|\bCastSpell\s*\([^;]*\b(?:%s)\b" % "|".join(map(re.escape, credit_names)))
    first = cpp_line(text, entry[0])
    sched = cpp_schedules(text, *entry)
    if not sched:
        return {"first": first, "why": "the entry schedules no event"}
    total, seen, last = 0, set(), first
    while True:
        if len(sched) > 1 or sched[0][2]:
            return {"first": first, "why": "branch at %s" % (sched[0][0] if sched else "entry")}
        ev, delay, _cond, why = sched[0]
        if delay is None:
            return {"first": first, "why": why}
        total += delay
        if ev in seen:
            return {"first": first, "why": "loop at %s" % ev}
        seen.add(ev)
        span = cpp_case_span(text, cls[0], cls[1], ev)
        if span is None:
            return {"first": first, "why": "no case for %s" % ev}
        blk = text[span[0]:span[1]]
        if re.search(r"\b(?:Repeat|RescheduleEvent)\s*\(", blk):
            return {"first": first, "why": "repeat in %s" % ev}
        m = end_re.search(blk)
        last = cpp_line(text, span[0] + (m.start() if m else 0))
        if m:
            return {"ms": total, "first": first, "last": last}
        sched = cpp_schedules(text, *span)
        if not sched:
            return {"ms": total, "first": first, "last": last}


class CppIndex:
    """The script sources under `<tc_src>/server/scripts`, read once and found by registered name."""

    def __init__(self, tc_src):
        self.root = tc_src
        self._files = None

    def files(self):
        if self._files is None:
            self._files = {}
            base = os.path.join(self.root, "server", "scripts")
            for path in glob.glob(os.path.join(base, "**", "*.cpp"), recursive=True):
                try:
                    with open(path, encoding="utf-8", errors="replace") as fh:
                        self._files[os.path.relpath(path, base)] = cpp_blank_comments(fh.read())
                except OSError:
                    continue
        return self._files

    def class_span(self, text, pos):
        """The span of the class/struct whose body holds `pos`."""
        best = None
        for m in re.finditer(r"\b(?:class|struct)\s+\w+\s*(?:final\s*)?:[^;{]*\{", text):
            if m.start() > pos:
                break
            end = cpp_match_brace(text, m.end() - 1)
            if end > pos:
                best = (m.end() - 1, end)
        return best

    def find_struct(self, name):
        rx = re.compile(r"\b(?:class|struct)\s+%s\s*(?:final\s*)?:[^;{]*\{" % re.escape(name))
        for rel, text in self.files().items():
            if name in text:
                m = rx.search(text)
                if m:
                    return rel, text, (m.end() - 1, cpp_match_brace(text, m.end() - 1))
        return None

    def find_at_script(self, name):
        rx = re.compile(r"AreaTriggerScript\s*\(\s*\"%s\"\s*\)" % re.escape(name))
        for rel, text in self.files().items():
            if name in text:
                m = rx.search(text)
                if m:
                    return rel, text, self.class_span(text, m.start())
        return None

    def find_at_registration(self, name):
        """(struct name, [template argument identifiers]) of `new GenericAreaTriggerEntityScript<Struct<A, B>>("name")`
        (the argument list is empty for a plain `<Struct>`), or None."""
        rx = re.compile(r"GenericAreaTriggerEntityScript\s*<\s*(\w+)\s*(?:<([^<>]*)>)?\s*>\s*\(\s*\"%s\"\s*\)"
                        % re.escape(name))
        for rel, text in self.files().items():
            if name in text:
                m = rx.search(text)
                if m:
                    return m.group(1), [a.strip() for a in cpp_split_args(m.group(2))] if m.group(2) else []
        return None

    def mentions(self, number):
        """The scripts that name the spell id literally (credit casters)."""
        rx = re.compile(r"\b%d\b" % number)
        return sorted(rel for rel, text in self.files().items() if rx.search(text))


def cpp_method_body(text, span, name):
    """(lo, hi) of the first `name(...) ... { }` definition inside `span`, or None."""
    for m in re.finditer(r"\b%s\s*\([^;{}]*\)\s*(?:const\s*)?(?:override\s*)?(?:final\s*)?\{" % re.escape(name),
                         text[span[0]:span[1]]):
        lo = span[0] + m.end() - 1
        hi = cpp_match_brace(text, lo)
        if hi > 0:
            return lo, hi
    return None


def cpp_find_entry(text, cls, hooks):
    """The method body that starts the scene: the first hook (or a same-class method it calls) that schedules."""
    for hook in hooks:
        body = cpp_method_body(text, cls, hook)
        if body is None:
            continue
        if cpp_schedules(text, *body):
            return body
        for called in dict.fromkeys(re.findall(r"\b([A-Za-z_]\w*)\s*\(", text[body[0]:body[1]])):
            sub = cpp_method_body(text, cls, called)
            if sub and sub != body and cpp_schedules(text, *sub):
                return sub
    return None


def cpp_credit_names(text, spell_ids):
    """The spell ids as they may be written in `text`: the number and the enum constants bound to it."""
    names = []
    for sid in spell_ids:
        names.append(str(sid))
        names += re.findall(r"\b(\w+)\s*=\s*%d\b" % sid, text)
    return tuple(names)


def cpp_hold_for_at(index, script_name, creature_script, credit_ids=()):
    """(ms|None, ref, why) for an areatrigger_scripts name: OnTrigger -> the AI hook it calls -> the event chain."""
    found = index.find_at_script(script_name)
    if found is None or found[2] is None:
        return None, "", "the script class is not under the scripts tree"
    rel, text, span = found
    hook = cpp_method_body(text, span, "OnTrigger")
    if hook is None:
        return None, "", "no OnTrigger"
    return _cpp_follow_creature_ai(index, rel, text, hook, creature_script, credit_ids)


def _cpp_follow_creature_ai(index, rel, text, hook, creature_script, credit_ids):
    """(ms|None, ref, why): the creature AI methods the hook body at `hook` (lo, hi) calls -> their event chain."""
    body = text[hook[0]:hook[1]]
    names = list(dict.fromkeys(re.findall(r"->AI\(\)->(\w+)\(", body) + re.findall(r"->(SetGUID|DoAction|SetData)\(", body)))
    cls = None
    m = re.search(r"FindNearestCreature\w*\(\s*([\w:]+)", body)
    if m:
        ident = re.findall(r"\w+", m.group(1))[-1]
        v = re.search(r"\b%s\s*=\s*(\d+)" % re.escape(ident), text)
        script = creature_script(int(v.group(1))) if v else None
        st = index.find_struct(script) if script else None
        if st and st[0] == rel:
            cls = st[2]
    spans = [cls] if cls else [(m_.end() - 1, cpp_match_brace(text, m_.end() - 1))
                               for m_ in re.finditer(r"\b(?:class|struct)\s+\w+\s*(?:final\s*)?:[^;{]*\{", text)]
    good, fail = [], None
    for sp in spans:
        entry = cpp_find_entry(text, sp, names)
        if entry:
            res = cpp_scene_hold(text, sp, entry, cpp_credit_names(text, credit_ids))
            if "ms" in res:
                good.append((res["ms"], "%s:%d-%d" % (rel, res["first"], res["last"])))
            else:
                fail = fail or (None, "%s:%d" % (rel, res["first"]), res["why"])
    if len(good) == 1:
        return good[0][0], good[0][1], ""
    if len(good) > 1:
        return None, good[0][1], "%d classes define a matching entry; the creature is not named by entry" % len(good)
    # no class schedules an event from the hook: the script acts at once (a cast, a credit) - no scene to hold
    return fail or (0, "%s:%d" % (rel, cpp_line(text, hook[0])), "")


CPP_AT_AI_HOOKS = ("OnUnitEnter", "OnInitialize", "OnCreate")
_CPP_CONV_RE = re.compile(r"\bConversation::CreateConversation\s*\(")


def cpp_enum_value(text, ident):
    """The integer an identifier is (a literal, or the enum constant `ident = N` in `text`), or None."""
    words = re.findall(r"\w+", ident)
    ident = words[-1] if words else ""
    if ident.isdigit():
        return int(ident)
    m = re.search(r"\b%s\s*=\s*(\d+)\b" % re.escape(ident), text) if ident else None
    return int(m.group(1)) if m else None


def cpp_hold_for_at_ai(index, script_name, creature_script, credit_ids=()):
    """For an AreaTriggerAI struct (a spawned areatrigger's ScriptName): its OnUnitEnter (then OnInitialize, OnCreate)
    -> `Conversation::CreateConversation(<id or enum constant>, ...)` or the creature AI the hook calls.

    Returns {"conversation": id, "ref": "file:line"} or {"hold": (ms|None, ref, why)}."""
    struct, args = script_name, []
    reg = index.find_at_registration(script_name)
    if reg:
        struct, args = reg
    st = index.find_struct(struct)
    if st is None:
        return {"hold": (None, "", "no %s struct in the scripts tree" % struct)}
    rel, text, span = st
    # the template parameters of the struct take the registration's arguments
    params = {}
    m = re.search(r"\btemplate\s*<([^<>]*)>\s*(?:struct|class)\s+%s\b" % re.escape(struct), text)
    if m and args:
        names = [re.findall(r"\w+", a)[-1] for a in cpp_split_args(m.group(1)) if re.findall(r"\w+", a)]
        params = dict(zip(names, args))

    def value(ident):
        words = re.findall(r"\w+", ident)
        key = words[-1] if words else ""
        return cpp_enum_value(text, params.get(key, ident))

    for hook_name in CPP_AT_AI_HOOKS:
        hook = cpp_method_body(text, span, hook_name)
        if hook is None:
            continue
        body = text[hook[0]:hook[1]]
        m = _CPP_CONV_RE.search(body)
        if m:
            j, depth = m.end(), 1
            while j < len(body) and depth:
                depth += {"(": 1, ")": -1}.get(body[j], 0)
                j += 1
            arg = cpp_split_args(body[m.end():j - 1])[0]
            ref = "%s:%d" % (rel, cpp_line(text, hook[0] + m.start()))
            cid = value(arg)
            if cid is None:
                return {"hold": (None, ref, "conversation id `%s` is not a literal or an enum constant of the file" % arg)}
            return {"conversation": cid, "ref": ref}
        m = re.search(r"\bCastSpell\s*\(", body)
        if m:
            j, depth = m.end(), 1
            while j < len(body) and depth:
                depth += {"(": 1, ")": -1}.get(body[j], 0)
                j += 1
            cargs = cpp_split_args(body[m.end():j - 1])
            ref = "%s:%d" % (rel, cpp_line(text, hook[0] + m.start()))
            spell = value(cargs[1]) if len(cargs) > 1 else None
            if spell is None:
                return {"hold": (None, ref, "cast spell `%s` is not a literal or an enum constant of the file" % (cargs[1:2] or [""])[0])}
            return {"spell": spell, "ref": ref}
        if re.search(r"->AI\(\)->", body):
            return {"hold": _cpp_follow_creature_ai(index, rel, text, hook, creature_script, credit_ids)}
    return {"hold": (0, "", "")}


def cpp_conversation_credit_line(index, script_name, credit_ids=()):
    """The ConversationLine id whose end time the ConversationAI schedules the credit at, or None.

    Finds `ScheduleEvent(EV, ... GetLineEndTime(locale, LINE))` whose `case EV:` block credits the objective
    (KilledMonsterCredit / a credit spell cast / QuestObjectiveCredit)."""
    st = index.find_struct(script_name) if script_name else None
    if st is None:
        return None
    _rel, text, span = st
    extra = ""
    if credit_ids:
        extra = "|\\bCastSpell\\s*\\([^;]*\\b(?:%s)\\b" % "|".join(map(re.escape, cpp_credit_names(text, credit_ids)))
    credit_re = re.compile(r"\bKilledMonsterCredit\s*\(|\bQuestObjectiveCredit\s*\(|\bCompleteQuest\s*\("
                           r"|\bAreaExploredOrEventHappens\s*\(" + extra)
    for m in re.finditer(r"\bScheduleEvent\s*\(\s*([\w:]+)\s*,[^;]*?\bGetLineEndTime\s*\([^,;]+,\s*([\w:]+)\s*\)",
                         text[span[0]:span[1]]):
        ev = re.findall(r"\w+", m.group(1))[-1]
        case = cpp_case_span(text, span[0], span[1], ev)
        if case and credit_re.search(text[case[0]:case[1]]):
            return cpp_enum_value(text, m.group(2))
    return None


def cpp_hold_for_struct(index, script_name, hooks, credit_ids=()):
    """(ms|None, ref, why) for a creature/gameobject ScriptName struct: its gossip/quest hook -> the event chain."""
    st = index.find_struct(script_name)
    if st is None:
        return None, "", "no %s struct in the scripts tree" % script_name
    rel, text, span = st
    entry = cpp_find_entry(text, span, hooks)
    if entry is None:
        return 0, "", ""
    res = cpp_scene_hold(text, span, entry, cpp_credit_names(text, credit_ids))
    if "ms" in res:
        return res["ms"], "%s:%d-%d" % (rel, res["first"], res["last"]), ""
    return None, "%s:%d" % (rel, res["first"]), res["why"]


# -- the client side: an AreaTrigger shape against a point ---------------------------------------

def at_contains(at, x, y, z=None):
    """Whether a DB2 AreaTrigger row (dict: ShapeType, PosX/Y/Z, Radius, BoxLength/Width/Height, BoxYaw) holds the
    point, the way Position::IsWithinBox / IsInDist do (z is tested only when given)."""
    shape = at["ShapeType"]
    if shape not in (0, 1):
        return False
    dx, dy = x - at["PosX"], y - at["PosY"]
    dz = None if z is None else z - at["PosZ"]
    if shape == 0:
        return dx * dx + dy * dy + (dz * dz if dz is not None else 0) <= at["Radius"] ** 2
    if shape == 1:
        rot = 2 * math.pi - at["BoxYaw"]
        c, s = math.cos(rot), math.sin(rot)
        rx, ry = dx * c - dy * s, dy * c + dx * s
        return (abs(rx) <= at["BoxLength"] / 2 and abs(ry) <= at["BoxWidth"] / 2
                and (dz is None or abs(dz) <= at["BoxHeight"] / 2))
    return False


def at_spawn_contains(sp, x, y):
    """Whether a `world.areatrigger` spawn (dict: shape, sd0..sd2, x, y, o) holds the point in 2D, the way
    AreaTrigger::SearchUnitInSphere / SearchUnitInBox do: a sphere has radius ShapeData0; a box has HALF extents
    ShapeData0..2 (the rotated box spans -extent..+extent) turned by the spawn's orientation."""
    dx, dy = x - sp["x"], y - sp["y"]
    if sp["shape"] == 0:
        return dx * dx + dy * dy <= sp["sd0"] ** 2
    if sp["shape"] == 1:
        c, s = math.cos(sp["o"]), math.sin(sp["o"])
        return abs(dx * c + dy * s) <= sp["sd0"] and abs(dy * c - dx * s) <= sp["sd1"]
    return False


# -- the data one compile reads --------------------------------------------------------------------

class EventData:
    """The world DB (SELECT-only through `db_cmd`), the client DB2s and the C++ scripts the resolver reads."""

    def __init__(self, db_cmd, tc_src, dbc_dir):
        self.db_cmd, self.dbc_dir = db_cmd, dbc_dir
        self.cpp = CppIndex(tc_src)
        self._smart, self._tmpl, self._conv = {}, {}, {}
        self.failed = False

    def q(self, sql, width):
        rows = _db_rows(self.db_cmd, sql, width)
        if rows is None:
            self.failed = True
            return []
        return rows

    def table(self, name):
        return dbc_table(name, self.dbc_dir)

    # world DB
    def objectives(self, quests):
        out = defaultdict(list)
        for chunk in _chunks(quests):
            for qid, order, typ, oid in self.q(
                    "SELECT QuestID, `Order`, Type, ObjectID FROM quest_objectives WHERE QuestID IN (%s)"
                    % ",".join(map(str, chunk)), 4):
                out[int(qid)].append((int(order), int(typ), int(oid)))
        return {q: [(t, o) for _ord, t, o in sorted(v)] for q, v in out.items()}

    def creatures(self, ids):
        if not ids:
            return {}
        if "_creatures" not in self._tmpl:
            rows = self.q("SELECT entry, unit_flags, VehicleId, KillCredit1, KillCredit2, ScriptName, name "
                          "FROM creature_template", 7)
            self._tmpl["_creatures"] = {int(r[0]): r for r in rows}
            self._tmpl["_spawned_ids"] = {int(r[0]) for r in self.q("SELECT DISTINCT id FROM creature", 1)}
        out = {}
        for entry in sorted(set(ids)):
            row = self._tmpl["_creatures"].get(entry)
            if row:
                _e, fl, veh, k1, k2, sn, nm = row
                out[entry] = {"flags": int(fl), "vehicle": int(veh), "kc": {int(k1), int(k2)} - {0}, "name": nm,
                              "script": sn if sn not in ("", "NULL") else "",
                              "spawned": entry in self._tmpl["_spawned_ids"]}
        return out

    def quest_objectives(self, quests):
        """quest -> [(Type, ObjectID, Flags)] in the core's order (`Order`, `StorageIndex`)."""
        out = defaultdict(list)
        for chunk in _chunks(quests):
            for q, t, o, f in self.q("SELECT QuestID, Type, ObjectID, Flags FROM quest_objectives WHERE QuestID IN (%s) "
                                     "ORDER BY QuestID, `Order`, StorageIndex" % ",".join(map(str, chunk)), 4):
                out[int(q)].append((int(t), int(o), int(f)))
        return out

    def smart_fetch(self, entry, source_type):
        """`[(action_type, p1..p6)]` of the smart_scripts rows of `entry` (for `smart_cast_spells`)."""
        return [tuple(int(v) if v not in ("NULL", "") else 0 for v in r[3:]) for r in self.smart_rows(entry, source_type)]

    def smart_rows(self, entry, source_type):
        """The smart_scripts rows of `entry` by (id, link): `[id, event_type, event_param1, action_type,
        action_param1..6]` as text. One read of the table serves every entry."""
        if "_smart_rows" not in self._tmpl:
            by_owner = defaultdict(list)
            for owner, kind, *row in self.q(
                    "SELECT entryorguid, source_type, id, event_type, event_param1, action_type, action_param1, "
                    "action_param2, action_param3, action_param4, action_param5, action_param6 FROM smart_scripts "
                    "ORDER BY entryorguid, source_type, id, link", 12):
                by_owner[(int(owner), int(kind))].append(row)
            self._tmpl["_smart_rows"] = by_owner
        return self._tmpl["_smart_rows"].get((entry, source_type), [])

    def creature_script(self, entry):
        info = self.creatures([entry]).get(entry)
        return info["script"] if info else None

    def go_script(self, entry):
        if "_go_scripts" not in self._tmpl:
            self._tmpl["_go_scripts"] = {int(e): name for e, name in self.q(
                "SELECT entry, ScriptName FROM gameobject_template WHERE ScriptName <> ''", 2)}
        return self._tmpl["_go_scripts"].get(entry, "")

    def smart(self, entry, source_type):
        key = (entry, source_type)
        if key not in self._smart:
            self._smart[key] = [tuple(int(v) if v not in ("NULL", "") else 0 for v in r[:6])
                                for r in self.smart_rows(entry, source_type)]
        return self._smart[key]

    def at_script_name(self, at_id):
        rows = self.q("SELECT ScriptName FROM areatrigger_scripts WHERE entry = %d" % at_id, 1)
        return rows[0][0] if rows else ""

    def spawned_ats(self, map_id):
        """The `world.areatrigger` spawns on `map_id` with a script (ScriptName on the spawn or its create properties,
        or SmartAI rows of source_type 11/12 for the template id): dicts for `at_spawn_contains` plus `script`/`smart`."""
        if "_spawned" not in self._tmpl:
            smart = {(int(e), int(t)) for e, t in self.q(
                "SELECT DISTINCT entryorguid, source_type FROM smart_scripts WHERE source_type IN (11, 12)", 2)}
            by_map = defaultdict(list)

            def num(v):
                return float(v) if v not in ("NULL", "") else 0.0
            for r in self.q(
                    "SELECT a.SpawnId, a.MapId, a.PosX, a.PosY, a.PosZ, a.Orientation, a.ScriptName, p.Shape, "
                    "p.ShapeData0, p.ShapeData1, p.ShapeData2, p.ScriptName, p.AreaTriggerId, p.IsAreatriggerCustom "
                    "FROM areatrigger a JOIN areatrigger_create_properties p "
                    "ON p.Id = a.AreaTriggerCreatePropertiesId AND p.IsCustom = a.IsCustom ORDER BY a.SpawnId", 14):
                spawn_script = r[6] if r[6] not in ("", "NULL") else ""
                create_script = r[11] if r[11] not in ("", "NULL") else ""
                at_id, custom = int(num(r[12])), int(num(r[13]))
                by_map[int(r[1])].append({
                    "spawn": int(r[0]), "x": num(r[2]), "y": num(r[3]), "z": num(r[4]), "o": num(r[5]),
                    "shape": int(num(r[7])), "sd0": num(r[8]), "sd1": num(r[9]), "sd2": num(r[10]),
                    "script": spawn_script or create_script, "at_id": at_id,
                    "smart_type": 12 if custom else 11, "smart": (at_id, 12 if custom else 11) in smart})
            self._tmpl["_spawned"] = by_map
        return [sp for sp in self._tmpl["_spawned"].get(map_id, ()) if sp["script"] or sp["smart"]]

    def conversation_script(self, conv_id):
        rows = self.q("SELECT ScriptName FROM conversation_template WHERE Id = %d" % conv_id, 1)
        return rows[0][0] if rows and rows[0][0] not in ("", "NULL") else ""

    def scripted_ats(self):
        if "_ats" not in self._tmpl:
            ids = {int(r[0]) for r in self.q("SELECT entry FROM areatrigger_scripts", 1)}
            ids |= {int(r[0]) for r in self.q("SELECT DISTINCT entryorguid FROM smart_scripts WHERE source_type = 2", 1)}
            self._tmpl["_ats"] = ids
        return self._tmpl["_ats"]

    # client DB2
    def areatriggers(self, map_id):
        if "_at" not in self._tmpl:
            by_map = defaultdict(list)
            for r in self.table("AreaTrigger").records:
                by_map[r["ContinentID"]].append(r.as_dict())
            self._tmpl["_at"] = by_map
        return self._tmpl["_at"].get(map_id, [])

    def spell_table(self):
        """spell -> [(effect, aura, misc1, trigger spell)] for the effects a scripted event reads."""
        if "_spells" not in self._tmpl:
            spells = defaultdict(list)
            for r in self.table("SpellEffect").records:
                if r["Effect"] in (16, 28, 64, 90, 134, 140, 219, 267):
                    spells[r["SpellID"]].append((r["Effect"], r["EffectAura"], r["EffectMiscValue1"], r["EffectTriggerSpell"]))
            self._tmpl["_spells"] = spells
        return self._tmpl["_spells"]

    def item_spells(self, item):
        if "_item" not in self._tmpl:
            eff = defaultdict(list)
            for r in self.table("ItemXItemEffect").records:
                eff[r["ItemID"]].append(r["ItemEffectID"])
            self._tmpl["_item"] = eff
        ie = self.table("ItemEffect").by_id
        return [ie[e]["SpellID"] for e in self._tmpl["_item"].get(item, ()) if e in ie]

    def credit_spells(self, quest, objective):
        """Spells whose effect is the credit for `objective` (KILL_CREDIT 90/134 with its ObjectID) or the quest (16)."""
        if "_credit" not in self._tmpl:
            kill, complete = defaultdict(list), defaultdict(list)
            for at, (spell, effs) in enumerate(self.spell_table().items()):
                for eff, _aura, misc, _trig in effs:
                    if eff in CREDIT_EFFECTS:
                        kill[misc].append((at, spell))
                    elif eff == 16:
                        complete[misc].append((at, spell))
            self._tmpl["_credit"] = kill, complete
        kill, complete = self._tmpl["_credit"]
        # the set is filled in the spell table's order: its iteration order decides which script match is found first
        return {spell for _at, spell in sorted((kill.get(objective, []) if objective else []) + complete.get(quest, []))}

    def conversation_ms(self, conv_id, until_line=None):
        """The conversation's length: the whole ConversationLine chain, or (until_line) up to the end of that line
        (None when the line is not in the chain)."""
        rows = self.q("SELECT FirstLineId FROM conversation_template WHERE Id = %d" % conv_id, 1)
        if not rows:
            return None
        if "_dur" not in self._tmpl:
            # Locale is the CASC locale bit (CascLocaleBit::enUS = 1), the key DB2Manager::GetBroadcastTextDuration reads
            self._tmpl["_dur"] = {r["BroadcastTextID"]: r["Duration"] for r in self.table("BroadcastTextDuration").records
                                  if r["Locale"] == CASC_LOCALE_ENUS}
        lines = self.table("ConversationLine").by_id
        line, total, guard = int(rows[0][0]), 0, 0
        self.conv_missing = 0
        while line and guard < 64:
            row = lines.get(line)
            if row is None:
                return None
            dur = self._tmpl["_dur"].get(row["BroadcastTextID"])
            if dur is None:
                # Conversation::Create adds only AdditionalDuration for a line with no duration row
                dur = 0
                self.conv_missing += 1
            total += dur + row["AdditionalDuration"]
            if until_line is not None and line == until_line:
                return total
            # the file stores the next id in 16 bits; the high bits are the row's own (wowdb2 README)
            stored = row["NextConversationLineID"]
            line, guard = (line & ~0xFFFF) | stored if stored else 0, guard + 1
        return total if until_line is None else None


def smart_list_ms(data, list_id, depth=0):
    """(ms|None, why): a timed action list's length = the sum of its rows' delays (event_param1), nested lists added."""
    if depth > 4:
        return None, "nested lists too deep"
    total = 0
    for _id, ev, p1, act, a1, _a2 in data.smart(list_id, 9):
        if ev == 0:
            total += p1
        if act in (87, 88):
            return None, "random timed action list in %d" % list_id
        if act == 80:
            sub, why = smart_list_ms(data, a1, depth + 1)
            if sub is None:
                return None, why
            total += sub
    return total, ""


def _missing_note(data, ms):
    """event_ref suffix naming the conversation lines that had no BroadcastTextDuration row."""
    n = getattr(data, "conv_missing", 0) if ms is not None else 0
    return " (%d line(s) without a duration row count 0, as the core does)" % n if n else ""


def smart_hold(data, entry, source_type, events):
    """(ms, src, ref, why) of the scene the smart rows of `entry` start on `events`: timed lists and conversations."""
    best, src, ref, why = 0, "none", "", ""
    for _id, ev, _p1, act, a1, _a2 in data.smart(entry, source_type):
        if ev not in events:
            continue
        ms, w = None, ""
        if act == 80:
            ms, w = smart_list_ms(data, a1)
            kind, label = "smartai", "smartlist:%d" % a1
        elif act == 143:
            ms = data.conversation_ms(a1)
            kind, label = "conversation", "conversation:%d" % a1 + _missing_note(data, ms)
            w = "" if ms is not None else "conversation %d has no resolvable line durations" % a1
        else:
            continue
        if ms is None:
            return None, "unresolved", label, w
        if ms >= best:
            best, src, ref = ms, kind, label
    return best, src, ref, why


# -- the classifier + resolver -----------------------------------------------------------------

def _immune_target_step(every, creat, quest, n):
    """Item 916: the interaction row that triggers objective `quest`/`n`, or None.

    The objective's kill/mob row names an id unattackable at spawn (an immune initiate behind a prison), so the
    step is a scripted event though the named target credits the objective. The trigger is the step's
    click/talk/use row bound to the same quest, or its only interaction row when that row has no quest and is
    not a talk beside an accept/turnin row.
    """
    def is_interaction(r):
        return r["action"] in ("click", "talk", "use") and (r.get("gameobject_id") or r.get("npc_id") or r.get("item_id"))
    inter = [r for r in every if is_interaction(r)]
    trigger = next((r for r in inter if r.get("quest_id") == quest), None)
    if trigger is None and len(inter) == 1 and not inter[0].get("quest_id"):
        # a questless talk beside an accept/turnin row is that row's NPC, not an event trigger
        if not (inter[0]["action"] == "talk" and any(r["action"] in ("accept", "turnin") for r in every)):
            trigger = inter[0]
    if trigger is None:
        return None
    for r in every:
        if r["action"] not in ("kill", "mob") or r.get("quest_id") != quest or r.get("objective_index") != n:
            continue
        for npc in [r.get("npc_id")] + list(r.get("npc_ids") or ()):
            info = creat.get(npc) if npc else None
            if info and info["flags"] & EVENT_UNATTACKABLE:
                return trigger
    return None


def event_candidates(records, data):
    """[{key, rows, quest, obj, named}] - the steps whose `|q Q/N` credit is a proxy for what the step names."""
    groups = defaultdict(list)
    step_rows = defaultdict(list)
    for r in records:
        if r.get("source") not in ("zygor", "rxp") or not r.get("quest_id"):
            continue
        step_rows[(r["guide"], r["order"])].append(r)
    for (guide, order), rows in step_rows.items():
        for r in rows:
            if r["action"] in ("accept", "turnin") or r.get("objective_index") is None and r["action"] != "use":
                continue
            groups[(guide, order, r["quest_id"], r.get("objective_index"))].append(r)
    if not groups:
        return []
    quests = {k[2] for k in groups}
    objs = data.objectives(quests)
    npcs = set()
    # every row of the step names a target, whatever quest its `|q` is
    step_all = defaultdict(list)
    for r in records:
        if r.get("source") in ("zygor", "rxp"):
            step_all[(r["guide"], r["order"])].append(r)
    for rows in step_all.values():
        npcs |= {r["npc_id"] for r in rows if r.get("npc_id")}
        npcs |= {i for r in rows if r["action"] in ("kill", "mob") for i in r.get("npc_ids") or ()}
    oids = {o for ol in objs.values() for t, o in ol if t in (0, 3)}
    creat = data.creatures(npcs | oids) if npcs or oids else {}
    map_ats, map_spawned_ats = {}, {}       # map -> its scripted areatriggers (client DB2 / world spawns)
    out = []
    for key, rows in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2], kv[0][3] or 0)):
        guide, order, quest, n = key
        every = step_all[(guide, order)]
        t_npc = {r["npc_id"] for r in every if r.get("npc_id")}
        t_go = {r["gameobject_id"] for r in every if r.get("gameobject_id")}
        t_item = {r["item_id"] for r in every if r.get("item_id")}
        ol = objs.get(quest, [])
        why = None
        trigger = None
        if not ol:
            why = "no_objectives"
        elif n is not None and n <= len(ol) and ol[n - 1][0] in EVENT_OBJECTIVE_TYPES:
            typ, oid = ol[n - 1]
            at_only = False
            if not (t_npc or t_go or t_item):
                # the step names nothing the objective could be compared with, unless its point lies inside a scripted areatrigger
                pt = _step_point({"step": every, "rows": rows})
                if pt is None:
                    continue
                if typ in (0, 3) and pt[0] not in map_ats:
                    scripted = data.scripted_ats()
                    map_ats[pt[0]] = [at for at in data.areatriggers(pt[0]) if at["ID"] in scripted]
                if not (typ in (0, 3) and any(at_contains(at, pt[1], pt[2]) for at in map_ats[pt[0]])):
                    if pt[0] not in map_spawned_ats:
                        map_spawned_ats[pt[0]] = data.spawned_ats(pt[0])
                    if not any(at_spawn_contains(sp, pt[1], pt[2]) for sp in map_spawned_ats[pt[0]]):
                        continue
                at_only = True
            if at_only:
                ok = False          # no target at all: the scripted areatrigger is the event
            elif typ in (0, 3):
                # the named creature is the objective's, credits it (KillCredit) or is a same-named variant
                oname = creat.get(oid, {}).get("name")
                ok = (oid in t_npc or any(oid in creat.get(c, {}).get("kc", ()) for c in t_npc)
                      or (oname is not None and any(creat.get(c, {}).get("name") == oname for c in t_npc)))
            elif typ == 1:
                ok = oid in t_item or bool(t_npc or t_go)
            else:
                ok = oid in t_go
            why = None if ok else "proxy"
            if ok:
                trigger = _immune_target_step(every, creat, quest, n)
                if trigger is not None:
                    why = "immune_target"
        if why is None:
            continue
        out.append({"key": key, "rows": rows, "quest": quest, "n": n, "why": why,
                    "objective": ol[n - 1] if ol and n is not None and n <= len(ol) else None,
                    "npc": t_npc, "go": t_go, "item": t_item, "step": every,
                    "trigger": trigger if why == "immune_target" else None})
    return out


def _step_point(cand):
    for r in cand["step"] + cand["rows"]:
        if r.get("map_id") is not None and r.get("world_x") is not None:
            return r["map_id"], r["world_x"], r["world_y"]
    return None


CPP_TALK_HOOKS = ("OnGossipSelect", "OnGossipHello", "OnQuestAccept", "OnQuestReward")


def _cpp_hold(res):
    """(ms, src, ref, why) from a cpp_hold_for_* (ms|None, ref, why)."""
    ms, ref, why = res
    if ms is None:
        return None, "unresolved", ref, why
    if ms == 0:
        return 0, "none", ref, ""
    return ms, "cpp", ref, ""


def _summon_hold(data, spell, depth=0):
    """((ms, src, ref, why)|None, vehicle) of the creatures `spell` summons (effect 28), following its trigger-spell
    effects (64 TRIGGER_SPELL, 140 FORCE_CAST) to a bounded depth; the hold is the creature's smart rows on its start events."""
    hold, vehicle = None, False
    for eff, _a, misc, trig in data.spell_table().get(spell, ()):
        if eff == 28 and misc > 0:
            info = data.creatures([misc]).get(misc)
            if info and info["vehicle"]:
                vehicle = True
            got = smart_hold(data, misc, 0, EVENT_START_EVENTS)
            if hold is None or got[1] != "none" or hold[1] == "none":
                hold = got
        elif eff in (64, 140) and trig and depth < 3:
            got, veh = _summon_hold(data, trig, depth + 1)
            vehicle = vehicle or veh
            if got is not None and (hold is None or got[1] != "none" or hold[1] == "none"):
                hold = got
    return hold, vehicle


def _cast_summon_hold(data, at_id, source_type=2):
    """The hold of the scene an areatrigger's smart rows start by casting a spell (CAST 11, SELF_CAST 85, CROSS_CAST 86,
    INVOKER_CAST 134) that summons a creature, the spell named in the ref; None when no cast spell summons one."""
    best = None
    for _id, _ev, _p1, act, a1, _a2 in data.smart(at_id, source_type):
        if act not in (11, 85, 86, 134) or a1 <= 0:
            continue
        got, _veh = _summon_hold(data, a1)
        if got is None or got[1] == "none":
            continue
        got = (got[0], got[1], "%s via spell %d" % (got[2], a1), got[3])
        if best is None or best[1] == "unresolved" or (got[1] != "unresolved" and (got[0] or 0) >= (best[0] or 0)):
            best = got
    return best


def _conversation_hold(data, conv_id, ref, credit):
    """(ms, src, ref, why) of a C++ `CreateConversation`: the line chain, up to the end of the credit line when the
    conversation's ConversationAI schedules its credit at one."""
    until = cpp_conversation_credit_line(data.cpp, data.conversation_script(conv_id), credit)
    ms = data.conversation_ms(conv_id, until) if until is not None else None
    label = "%s conversation:%d" % (ref, conv_id) if ref else "conversation:%d" % conv_id
    if ms is not None:
        return ms, "conversation", "%s (to credit line %d)%s" % (label, until, _missing_note(data, ms)), ""
    ms = data.conversation_ms(conv_id)
    if ms is None:
        return None, "unresolved", label, "conversation %d has no ConversationLine chain" % conv_id
    return ms, "conversation", label + _missing_note(data, ms), ""


def _spell_conversation_hold(data, spell, ref, credit):
    """The hold of a spell the AreaTriggerAI casts: its CREATE_CONVERSATION 219 / CREATE_PRIVATE_CONVERSATION 267
    effect's conversation (MiscValue1); unresolved when the spell starts none."""
    for eff, _a, misc, _t in data.spell_table().get(spell, ()):
        if eff in (219, 267) and misc > 0:
            return _conversation_hold(data, misc, "%s spell:%d" % (ref, spell), credit)
    return None, "unresolved", "%s spell:%d" % (ref, spell), "the spell has no conversation effect (219/267) to follow"


def _resolve_at_spawn(data, pt, credit):
    """(`at_spawn:<SpawnId>`, hold) for the first scripted `world.areatrigger` spawn on the point's map that holds the
    point (a hold other than none wins over a later spawn), or None. The script is a C++ AreaTriggerAI
    (OnUnitEnter -> CreateConversation / creature AI) or SmartAI rows of the template (source_type 11/12)."""
    best = None
    for sp in data.spawned_ats(pt[0]):
        if not at_spawn_contains(sp, pt[1], pt[2]):
            continue
        hold = (0, "none", "", "")
        if sp["script"] and sp["script"] != "SmartAreaTriggerAI":     # SmartAreaTriggerAI = the smart rows are the script
            res = cpp_hold_for_at_ai(data.cpp, sp["script"], data.creature_script, credit)
            if "conversation" in res:
                hold = _conversation_hold(data, res["conversation"], res["ref"], credit)
            elif "spell" in res:
                hold = _spell_conversation_hold(data, res["spell"], res["ref"], credit)
            else:
                hold = _cpp_hold(res["hold"])
        if hold[1] in ("none", "unresolved") and (sp["smart"] or sp["script"] == "SmartAreaTriggerAI"):
            got = smart_hold(data, sp["at_id"], sp["smart_type"], (46,))
            if got[1] not in ("none", "unresolved") or hold[1] == "none":
                hold = got
            if hold[1] == "none":
                got = _cast_summon_hold(data, sp["at_id"], sp["smart_type"])
                if got is not None:
                    hold = got
        cand = ("at_spawn:%d" % sp["spawn"], hold)
        if best is None or (best[1][1] in ("none", "unresolved") and hold[1] != "none"):
            best = cand
        if hold[1] not in ("none", "unresolved"):
            break
    return best


def resolve_event(data, cand, creat):
    """The scripted-event fields of one candidate, or None when the credit is a direct spell (not an event)."""
    quest, n, objective = cand["quest"], cand["n"], cand["objective"]
    credit = data.credit_spells(quest, objective[1] if objective else 0)
    use_rows = [r for r in cand["rows"] if r["action"] == "use" and r.get("item_id")]
    talk = [r for r in cand["step"] if r["action"] == "talk" and r.get("npc_id")]
    click = [r for r in cand["step"] if r["action"] == "click" and r.get("gameobject_id")]
    trig = cand.get("trigger")
    if trig is not None:                # immune_target: the interaction row bound to this quest
        use_rows = [trig] if trig["action"] == "use" and trig.get("item_id") else []
        talk = [trig] if trig["action"] == "talk" and trig.get("npc_id") else []
        click = [trig] if trig["action"] == "click" and trig.get("gameobject_id") else []
    ev = {"event_trigger": "unknown", "event_hold_ms": None, "event_hold_src": "unresolved",
          "event_end": "credit", "event_ref": ""}
    hold = (0, "none", "", "")
    vehicle = False
    pt = _step_point(cand)
    if use_rows:
        item = use_rows[0]["item_id"]
        ev["event_trigger"] = "use:%d" % item
        spells = list(data.item_spells(item))
        for sp in list(spells):
            spells += [t for _e, _a, _m, t in data.spell_table().get(sp, ()) if t]
        if any(sp in credit for sp in spells):
            return None
        for sp in spells:
            for eff, _a, misc, _t in data.spell_table().get(sp, ()):
                if eff == 28 and misc > 0:
                    got, veh = _summon_hold(data, sp)
                    vehicle = vehicle or veh
                    if got is not None and (got[1] != "none" or hold[1] == "none"):
                        hold = got
                    break
    elif talk:
        npc = talk[0]["npc_id"]
        ev["event_trigger"] = "talk:%d" % npc
        hold = smart_hold(data, npc, 0, EVENT_GOSSIP_EVENTS)
        info = creat.get(npc) or data.creatures([npc]).get(npc)
        if hold[1] == "none" and info and info["script"]:
            hold = _cpp_hold(cpp_hold_for_struct(data.cpp, info["script"], CPP_TALK_HOOKS, credit))
    elif click:
        go = click[0]["gameobject_id"]
        ev["event_trigger"] = "click:%d" % go
        hold = smart_hold(data, go, 1, EVENT_GOSSIP_EVENTS + (70,))
        script = data.go_script(go) if hold[1] == "none" else ""
        if script:
            hold = _cpp_hold(cpp_hold_for_struct(data.cpp, script, CPP_TALK_HOOKS, credit))
    elif pt:
        ats = [at["ID"] for at in data.areatriggers(pt[0])
               if at["ID"] in data.scripted_ats() and at_contains(at, pt[1], pt[2])]
        for at_id in ats:
            ev["event_trigger"] = "areatrigger:%d" % at_id
            script = data.at_script_name(at_id)
            hold = (0, "none", "", "")
            if script and script != "SmartTrigger":      # SmartTrigger = the smart_scripts rows are the script
                hold = _cpp_hold(cpp_hold_for_at(data.cpp, script, data.creature_script, credit))
            if hold[1] in ("none", "unresolved"):
                got = smart_hold(data, at_id, 2, (46, 0, 1))
                if got[1] not in ("none", "unresolved") or hold[1] == "none":
                    hold = got
            if hold[1] == "none":       # the rows cast a spell that summons the creature whose JUST_SUMMONED list is the scene
                got = _cast_summon_hold(data, at_id)
                if got is not None:
                    hold = got
            if hold[1] != "none":
                break
    if pt and not (use_rows or talk or click) and hold[1] in ("none", "unresolved") and (
            ev["event_trigger"] == "unknown" or hold[1] == "none"):
        got = _resolve_at_spawn(data, pt, credit)
        if got is not None and (ev["event_trigger"] == "unknown" or got[1][1] != "none"):
            ev["event_trigger"], hold = got
    if ev["event_trigger"] != "unknown":
        ev["event_hold_src"] = hold[1]
        ev["event_hold_ms"] = None if hold[1] == "unresolved" else hold[0]
        ev["event_ref"] = ": ".join(x for x in (hold[2], hold[3]) if x)
    unattackable = False
    for npc in cand["npc"] | {i for r in cand["step"] if r["action"] in ("kill", "mob") for i in r.get("npc_ids") or ()}:
        info = creat.get(npc)
        if info and (info["flags"] & EVENT_UNATTACKABLE or not info["spawned"]):
            if any(r["action"] == "kill" and (r.get("npc_id") == npc or npc in (r.get("npc_ids") or ()))
                   for r in cand["rows"]):
                unattackable = True
    ev["event_end"] = "vehicle_exit" if vehicle else ("targets_attackable" if unattackable else "credit")
    return ev


def apply_scripted_events(args, records):
    """Mark every scripted-event candidate row with the four event fields; return the report lines' data."""
    data = getattr(args, "event_data", None) or EventData(args.db, args.tc_src, args.dbc)
    cands = event_candidates(records, data)
    npcs = {n for c in cands for n in c["npc"]}
    npcs |= {i for c in cands for r in c["step"] if r["action"] in ("kill", "mob") for i in r.get("npc_ids") or ()}
    creat = data.creatures(npcs) if npcs else {}
    found = []
    cache = {}
    for c in cands:
        ck = (c["key"][2], c["key"][3], tuple(sorted(c["npc"])), tuple(sorted(c["item"])), tuple(sorted(c["go"])),
              c.get("trigger") and id(c["trigger"]),
              _step_point(c) and (_step_point(c)[0], round(_step_point(c)[1]), round(_step_point(c)[2])))
        if ck not in cache:
            cache[ck] = resolve_event(data, c, creat)
        ev = cache[ck]
        if ev is None:
            continue
        # The giver of a `runtime` row waits for the player: a wait for a target to fight would keep the bot from it.
        rows = [r for r in c["rows"] if not (r.get("credit_giver_offered") and ev["event_end"] == "targets_attackable")]
        for r in rows:
            r.update(ev)
        if rows:
            found.append((c, ev))
    return found, data


EVENT_SQL_HOLD_SRC = ("smartai", "conversation", "cpp")
EVENT_SQL_TRIGGERS = ("use", "areatrigger", "talk", "click", "at_spawn")
EVENT_SQL_NULL = (None, None, None, None, None, None)


def event_in_scope(ev):
    """The user's phase-2 scope: a hold read from the data (smartai/conversation/cpp, > 0 ms), or a
    `targets_attackable` end with a known trigger. Everything else (unresolved, hold-none `credit`) is NULL."""
    trig = (ev.get("event_trigger") or "unknown").split(":")[0]
    if trig not in EVENT_SQL_TRIGGERS:
        return False
    if ev.get("event_hold_src") in EVENT_SQL_HOLD_SRC and (ev.get("event_hold_ms") or 0) > 0:
        return True
    return ev.get("event_end") == "targets_attackable"


def event_sql_fields(r):
    """bot_guide_step's event_trigger, event_trigger_id, event_hold_ms, event_hold_src, event_end, event_ref:
    the row's resolved event when it is in scope, else six NULLs (the step keeps today's behaviour)."""
    if not r.get("event_trigger") or not event_in_scope(r):
        return EVENT_SQL_NULL
    kind, _, ident = r["event_trigger"].partition(":")
    if not ident.isdigit():
        return EVENT_SQL_NULL
    hold = r.get("event_hold_ms") if r.get("event_hold_src") in EVENT_SQL_HOLD_SRC else None
    return (kind, int(ident), hold or None, r.get("event_hold_src"), r.get("event_end"),
            (r.get("event_ref") or "")[:128] or None)


def scripted_events_report(found, tc_src, failed=False):
    """The `--scripted-events-report` text: counts by trigger kind / hold source / end, then one line per candidate."""
    resolved = [f for f in found if f[1]["event_trigger"] != "unknown" and f[1]["event_hold_src"] != "unresolved"]
    actionable = [f for f in found if (f[1]["event_hold_ms"] or 0) > 0 or f[1]["event_end"] != "credit"]
    kinds = Counter(f[1]["event_trigger"].split(":")[0] for f in found)
    lines = ["-- scripted events (item 799; tc-src %s) --" % tc_src,
             "candidates: %d (resolved %d, unresolved %d); actionable (hold > 0 or end != credit): %d"
             % (len(found), len(resolved), len(found) - len(resolved), len(actionable))]
    if failed:
        lines.append("WARNING a world DB query failed; the counts are partial")
    for title, cnt in (("by trigger kind", kinds), ("by hold_src", Counter(f[1]["event_hold_src"] for f in found)),
                       ("by end", Counter(f[1]["event_end"] for f in found)),
                       ("actionable by hold_src", Counter(f[1]["event_hold_src"] for f in actionable))):
        lines.append("%s: %s" % (title, ", ".join("%s=%d" % kv for kv in sorted(cnt.items())) or "-"))
    lines.append("guide | step | quest/obj | trigger | hold_ms | hold_src (ref) | end | why")
    for c, ev in sorted(found, key=lambda f: (-(f[1]["event_hold_ms"] or 0), f[0]["key"][0], f[0]["key"][1])):
        guide, order, quest, n = c["key"]
        lines.append("%s | %s | %s/%s | %s | %s | %s%s | %s | %s" % (
            guide, order, quest, n if n is not None else "-", ev["event_trigger"],
            ev["event_hold_ms"] if ev["event_hold_ms"] is not None else "-", ev["event_hold_src"],
            " (%s)" % ev["event_ref"] if ev["event_ref"] else "", ev["event_end"], c["why"]))
    return "\n".join(lines) + "\n"


def probe_steps(records, w):
    """tc-probe's checks on the leveling rows -> (defects, number of event-gated rows).

    A row's id is its `bot_guide_step.id` (its index in `records`, as routes.sql numbers it). An event-only
    target (npc or object) ANDs its `game_event` gate into the row's `only` condition; an accept / turn-in
    whose quest has no spawned giver is a dead-target defect; an all-phased target no `phase_area` row
    reaches is a report-only finding.
    """
    found, gated = [], 0
    for i, r in enumerate(records):
        if r.get("instance_map") is not None:
            continue
        src, quest = f"{r['guide']}#{r['order']}", r.get("quest_id")
        target = ("creature", r["npc_id"]) if r.get("npc_id") else \
            ("gameobject", r["gameobject_id"]) if r.get("gameobject_id") else None
        events = w.event_only(*target) if target else None
        if events:
            conds = r.get("conditions") or []
            try:
                gate = and_event_gate([c for c in conds if c["role"] == "only"], events)
            except CondError:
                found.append(tcdefects.Defect("event_gate_too_wide", i, quest, target[1], src,
                                              f"{target[0]} events {sorted(events)}"))
            else:
                r["conditions"] = [c for c in conds if c["role"] != "only"] + [dict(g, role="only") for g in gate]
                gated += 1
        reach = w.phase_reach(*target) if target else None
        if reach and not reach.areas:
            found.append(tcdefects.Defect("phase_unreached", i, quest, target[1], src,
                                          f"{target[0]} phases {list(reach.phase_ids)} groups "
                                          f"{list(reach.phase_groups)}: no phase_area row"))
        role = {"accept": "starter", "turnin": "ender"}.get(r.get("action"))
        finding = w.giver_defect(quest, role) if role and quest else None
        if finding:
            kind, reason = finding
            found.append(tcdefects.Defect(kind, i, quest, None, src, f"{r['action']} quest {quest}: {reason}"))
    return found, gated


def write_probe_output(out_dir, found, gated):
    """defects.tsv, the dead-target SQL (owner 'guide') and report.md's Defects section."""
    tcdefects.write_all(out_dir, "guide", found)
    lines = ["# guide compile report (tc-probe)", ""] + tcdefects.report_section(found, gated)
    atomic_write(os.path.join(out_dir, "report.md"), "\n".join(lines) + "\n")


def route_copy_census(records):
    """[((source, guide, faction), why)] for every route the runtime would load with a step played twice.

    A leveling route is a guide's `Both` rows plus one faction's (`CHAR_SEL_BOT_GUIDE_STEPS`), a dungeon
    route every row of its guide. Each must hold one compiled copy - a guide with `Both` rows has no
    faction rows - and, in emitted order, each step_order must be one contiguous run."""
    seqs, facs = defaultdict(list), defaultdict(set)
    for r in records:
        facs[(r["source"], r["guide"])].add(r.get("faction") or "Both")
    for r in records:
        sg = (r["source"], r["guide"])
        fac = r.get("faction") or "Both"
        if r["guide"].startswith(DUNGEON_PREFIX):
            views = ["*"]
        elif fac == "Both":
            views = [f for f in FACTIONS if f in facs[sg]] or ["Both"]
        else:
            views = [fac]
        for v in views:
            seqs[sg + (v,)].append(r["order"])
    bad = []
    for sg, fs in sorted(facs.items()):
        if not sg[1].startswith(DUNGEON_PREFIX) and "Both" in fs and len(fs) > 1:
            bad.append((sg + ("Both",), "shared rows beside %s rows" % "/".join(sorted(fs - {"Both"}))))
    for k, seq in sorted(seqs.items()):
        runs = [o for i, o in enumerate(seq) if i == 0 or seq[i - 1] != o]
        if len(runs) != len(set(runs)):
            again = sorted(o for o, n in Counter(runs).items() if n > 1)
            bad.append((k, "step_order(s) in more than one run: %s" % ", ".join(map(str, again[:8]))))
    return bad


def finish(args, records, guide_count, stats=None, dungeon_guides=None, uimap_index=None):
    global NPC_IDS_COLUMN, PET_ACTION_COLUMN, GOSSIP_OPTION_COLUMN, GOSSIP_TEXT_COLUMN, ITEM_COUNT_COLUMN, WORLD_Z_COLUMN
    NPC_IDS_COLUMN = bool(getattr(args, "npc_ids_column", False))
    PET_ACTION_COLUMN = bool(getattr(args, "pet_action_column", False))
    GOSSIP_OPTION_COLUMN = bool(getattr(args, "gossip_option_column", False))
    GOSSIP_TEXT_COLUMN = bool(getattr(args, "gossip_option_text_column", False))
    ITEM_COUNT_COLUMN = bool(getattr(args, "item_count_column", False))
    WORLD_Z_COLUMN = bool(getattr(args, "world_z_column", False))
    if not ITEM_COUNT_COLUMN:
        # Without the flag the outputs (routes.jsonl, summary.json) stay what they were before the count.
        for r in records:
            r.pop("item_count", None)
        if stats is not None:
            stats.pop("item_count_rows", None)
    report_kill_overrides(records)
    apply_locations(args, records, uimap_index)
    report_step_path_overrides(records, uimap_index)
    report_confirm_overrides()
    if RXP_NEXT_KEYS:
        report_goto_overrides()
    report_arrive_radius(records)
    if getattr(args, "db_given", False):
        n = load_and_apply_respawn(args.db, records)
        if n is None:
            print("respawn_s skipped: a --db query failed", file=sys.stderr)
        elif stats is not None:
            stats["respawn_rows"] = n
        args.target_facts = load_target_facts(args, records)
        if args.target_facts is None:
            print("respawn_s of the unbound rows and targets.jsonl skipped: a --db query failed", file=sys.stderr)
        else:
            args.target_spawns = guide_targets.Spawns(args.target_facts)
            n = guide_targets.fill_unbound_respawn(records, args.target_facts, args.target_spawns)
            if stats is not None:
                stats["respawn_unbound_rows"] = n
            heights = apply_row_heights(args, records)
            if heights is not None:
                args.height_counts = report_heights(args, *heights)
    report_condition_names(args)
    # Item 1103: always runs, so no `count_goals` field stays on a row.
    amounts = None
    if getattr(args, "db_given", False):
        wanted = {q for r in records for q, _n, _k in r.get("count_goals", ())}
        amounts = load_objective_amounts(args.db, wanted) if wanted else {}
        if amounts is None:
            print("count goals skipped: a --db query failed", file=sys.stderr)
    if stats is not None:
        apply_objective_counts(records, amounts, stats)
    events_text = None
    # Item 799 phase 2: every compile with a world DB resolves the scripted events, since routes.sql carries
    # them (event_* columns); the report file is still only written on request.
    if getattr(args, "scripted_events_report", False) or getattr(args, "db_given", False):
        found, edata = apply_scripted_events(args, records)
        if stats is not None:
            stats["scripted_event_rows"] = sum(1 for r in records if event_sql_fields(r)[0] is not None)
        immune = sorted({"%s#%s %s/%s" % (c["key"][0], c["key"][1], c["key"][2], c["key"][3])
                         for c, _ev in found if c["why"] == "immune_target"})
        print(f"immune_target scripted-event candidates: {len(immune)}" + "".join("\n  " + x for x in immune))
        if getattr(args, "scripted_events_report", False):
            events_text = scripted_events_report(found, args.tc_src, edata.failed)
            atomic_write(os.path.join(args.out, "scripted-events.txt"), events_text)
    if getattr(args, "db_given", False):
        w = tc_world(args.db)
        if w is None:
            print("tc-probe checks skipped: a --db query failed", file=sys.stderr)
        else:
            found, gated = probe_steps(records, w)
            write_probe_output(args.out, found, gated)
            print(f"tc-probe: {gated} row(s) event-gated, {sum(1 for d in found if d.dead)} dead target(s), "
                  f"{sum(1 for d in found if not d.dead)} report-only finding(s) -> report.md, defects.tsv")
    multi = sum(1 for r in records if len(r.get("npc_ids") or r.get("gameobject_ids") or ()) > 1)
    print(f"multi-id target rows (len(npc_ids) > 1, gameobject_ids for click): {multi}")
    jsonl = os.path.join(args.out, "routes.jsonl")
    atomic_write(jsonl, (json.dumps(r, ensure_ascii=False) + "\n" for r in records))
    if getattr(args, "target_facts", None) is not None:
        targets = guide_targets.build_targets(records, args.target_facts, args.target_spawns)
        targets_path = os.path.join(args.out, "targets.jsonl")
        atomic_write(targets_path, guide_targets.target_lines(targets))
        print(f"wrote {targets_path} ({len(targets)} target(s); check them: tools/quest-audit/quest-audit targets)")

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
        # Item 1150: the class of every `|confirm` row, the rows given `always`, and the click rows the
        # nearest-spawn rule resolved.
        "confirm_classes": {k: {"count": CONFIRM_CLASS_COUNT[k], "sample": CONFIRM_CLASS_SAMPLES[k]}
                            for k in CONFIRM_CLASSES},
        "confirm_always": {"rows": len(CONFIRM_ALWAYS_ROWS),
                           "quests": len({q for _g, _o, q in CONFIRM_ALWAYS_ROWS if q}),
                           "guides": len({g for g, _o, _q in CONFIRM_ALWAYS_ROWS})},
        "click_nearest_spawn": {"radius": CLICK_NAME_SPAWN_RADIUS, "count": len(CLICK_NEAREST),
                                "rows": [list(x) for x in CLICK_NEAREST]},
        # Item 777: `#include` names used with no `RegisterInclude` definition -> uses.
        "include_undefined": dict(INCLUDE_MISSING.most_common()),
        # Item 780: how the id-less talk rows got their `npc_id` (`talk_bound`), and the ones
        # still without one - each would stop a bot at its step.
        "talk_bound": dict(Counter(r["talk_bound"] for r in records if r.get("talk_bound")).most_common()),
        "talk_unbound": [{"guide": r["guide"], "order": r["order"], "faction": r.get("faction"),
                          "how": r.get("talk_bound"), "raw": r["raw"]}
                         for r in records if r.get("action") == "talk" and r.get("npc_id") is None],
        # Item 804: how the target-less use rows got their `npc_id` from the item spell's conditions.
        "use_bound": dict(Counter(r["use_bound"] for r in records if r.get("use_bound")).most_common()),
        # Item 1054: `use <item>` rows completed by the aura of the same step's `|havebuff` goal.
        "use_havebuff_linked": (stats or {}).get("use_havebuff_linked", 0),
        "world_z": getattr(args, "height_counts", None),
    }
    atomic_write(os.path.join(args.out, "summary.json"), json.dumps(summary, indent=2))

    print(f"parsed {guide_count} guides / {len(records)} steps -> {jsonl}")
    if stats and (GUIDE_COPIES_DROPPED or stats["guide_variants_merged"] or stats["guide_copy_both_as_faction"]):
        print(f"guide copies: {stats['guide_variants_merged']} variant copies merged (gated by their hideif), "
              f"{stats['guide_copy_both_as_faction']} shared copy(ies) compiled for a faction with none of its own, "
              f"{len(GUIDE_COPIES_DROPPED)} copy(ies) not compiled")
        for g, fac, f, why in GUIDE_COPIES_DROPPED:
            print(f"  {fac:8} {f}: {g} ({why})")
    bad = route_copy_census(records)
    print(f"route census: {len(bad)} (source, guide, faction) route(s) whose steps are not one run each")
    for k, why in bad[:20]:
        print(f"  {k[2]:8} {k[1]}: {why}")
    if stats and (stats["include_lines_expanded"] or INCLUDE_MISSING):
        # Item 777: an `#include` with no definition stays a dropped line, as before; name every one.
        print(f"#include: {stats['include_lines_expanded']} line(s) expanded -> {stats['include_rows']} row(s); "
              f"undefined for the guide file's faction (line left as before): "
              f"{sum(INCLUDE_MISSING.values())} use(s) of {len(INCLUDE_MISSING)} name(s)"
              + "".join(f"\n  {n:4} {name}" for name, n in INCLUDE_MISSING.most_common()))
    if stats and stats["ding_steps"]:
        print(f"ding steps (level gates): {stats['ding_steps']}")
    if summary["talk_bound"]:
        print("id-less talk rows:", ", ".join(f"{k}={v}" for k, v in summary["talk_bound"].items()),
              f"-> {len(summary['talk_unbound'])} still without an npc_id (summary.json talk_unbound)")
    print("top actions:", ", ".join(f"{k}={v}" for k, v in by_action.most_common(12)))
    if stats:
        # Item 746: a `|notravel` line no row keeps is one the router never sees as direct.
        print(f"|notravel: {stats['notravel_lines']} line(s) in parsed steps, {stats['notravel_kept']} kept on a row; "
              f"rows {sum(1 for r in records if r.get('notravel'))} (faction copies included), "
              f"travelcfg rows {sum(1 for r in records if r.get('travelcfg'))}")
    if dungeon_guides:
        print(f"dungeon guides: {len(dungeon_guides)} keyed to an instance map, "
              f"{stats['dungeon_tips']} tip step(s) "
              f"({stats['dungeon_tip_role_TANK']} tank, {stats['dungeon_tip_role_HEALER']} healer, "
              f"{stats['dungeon_tip_role_DAMAGE']} damage, {stats['dungeon_tip_role_TANK,DAMAGE']} tank+damage, "
              f"{stats['dungeon_tip_role_general']} general), "
              f"{stats['dungeon_duplicate_steps']} duplicate step(s) collapsed, "
              f"{stats['dungeon_no_map']} guide(s) with no resolvable instance map")
        located = sum(1 for r in records if r.get("instance_map") is not None and r.get("loc_source"))
        print(f"dungeon rows: {sum(1 for r in records if r.get('instance_map') is not None)}, "
              f"{located} with a place (map_id/loc_uimap/loc_source), "
              f"{sum(1 for r in records if r.get('instance_map') is not None and r.get('conditions'))} with an only_cond")
        print(f"dungeon path points: {stats['dungeon_path_points']} in {stats['dungeon_path_steps']} step(s), "
              f"{stats['dungeon_path_points_carried']} carried to the next row, "
              f"{stats['dungeon_path_points_dropped']} dropped (no later row), "
              f"{stats['dungeon_path_points_unresolved']} unresolved")
        for (title, zone, floor), n in PATH_UNRESOLVED.most_common(15):
            print(f"  unresolved path points: {n} in {title} ({zone}/{floor})")
        print(f"dungeon guides kept as two faction copies: {len(DUNGEON_FACTION_COPIES)}")
        for title, f1, f2 in DUNGEON_FACTION_COPIES:
            print(f"  {title} ({f1} + {f2})")
        print("dungeon npc ids from name:",
              f"{stats['dungeon_npc_by_spawn']} step(s) by spawn, "
              f"{stats['dungeon_npc_by_unique_name']} by a unique name, "
              f"{stats['dungeon_npc_ambiguous'] + stats['dungeon_npc_no_db']} still unnamed")
        print("dungeon kill ids repointed off an unspawned entry:",
              f"{stats['dungeon_kill_repointed']} step(s)"
              f" ({stats['dungeon_kill_far']} of them to a spawn more than "
              f"{GUIDE_NPC_SPAWN_MATCH_RADIUS:g} yd from the step's own point), "
              f"{stats['dungeon_kill_unspawned']} kept on an entry no map spawns, "
              f"{stats['dungeon_kill_ambiguous']} left on one because two same-named "
              f"spawns and no point to choose between them, "
              f"{stats['dungeon_kill_no_db']} unchecked")
        print("dungeon kill ids repointed off an entry spawned only on another map:",
              f"{stats['dungeon_kill_offmap_repointed']} step(s)")
        print("dungeon kill ids repointed by the encounter markers:",
              f"{stats['dungeon_kill_marker_repointed']} step(s) moved off a same-named "
              f"unscripted decoy on the row's own map, "
              f"{stats['dungeon_kill_marker_ambiguous']} kept on one because its same-named "
              f"spawns carry no unique ScriptName/LootID marker, "
              f"{stats['dungeon_kill_marker_no_db']} unchecked")
        # A `zone` step whose named UiMap has no assignment row on the guide's own
        # instance map: there the first row still decides, which is the one case
        # the instance-map preference cannot fix (roadmap item 219's class).
        print("dungeon zone-frame steps read against their instance map:",
              f"{stats['dungeon_zone_off_instance']} step block(s) had no assignment on "
              f"the guide's own instance map and kept the first row")
        print("dungeon floors taken:",
              f"{stats['dungeon_floor_librover']} by LibRover's floor table, "
              f"{stats['dungeon_floor_id_order']} by UiMap id order (no usable LibRover floor on the instance map)")
        print("dungeon floors by the kill rows' spawns:",
              f"{stats['dungeon_floor_evidence_librover']} kept LibRover's, "
              f"{stats['dungeon_floor_evidence_idorder']} moved to the id order, "
              f"{stats['dungeon_floor_no_evidence']} with no measurable kill row (LibRover's)")
        print("dungeon pre-instance lead-in blocks dropped:",
              f"{stats['dungeon_lead_in_dropped']} block(s) (the guide's `queue / enter "
              f"the dungeon` instruction and the `|goto <zone> 0,0` placeholder)")
        # Roadmap item 252: the guide's human-facing rows, reported the way the
        # lead-in drop is - a coverage line for the count and the distinct wordings
        # underneath, so the rule's blast radius is checkable (`stdout` only; the
        # guide text is licensed data and is not written to the repo).
        print("tip rows dropped:", f"{stats['dungeon_tip_dropped']} row(s) whose sentence "
              f"addresses the guide addon's own UI (its map overlay, the finder's queue UI, "
              f"its own guide/video links) or is its bare `follow the path` navigation "
              f"prose - a `tip` row is only that sentence and is never a walk target")
        for rule, _rx in HUMAN_FACING_TIP_RULES:
            n = stats["dungeon_tip_dropped_" + rule]
            if n:
                print(f"  dropped by rule, {rule}: {n} row(s)")
        print("guide sentences cleared from routing rows:",
              f"{stats['dungeon_prose_cleared']} row(s) kept (they are walk targets or "
              f"kill rows - only `guide_text`, the sentence the chat voice reads, was cleared)")
        if TIP_DROPS:
            print("  human-facing tips dropped, by wording (rows | rule | text):")
            for (rule, word), n in sorted(TIP_DROPS.items(), key=lambda kv: (-kv[1], kv[0])):
                print(f"    {n:>5} | {rule:<10} | {word}")
        if PROSE_CLEARED:
            distinct = len(PROSE_CLEARED)
            print(f"  cleared sentences: {sum(PROSE_CLEARED.values())} row(s) over "
                  f"{distinct} distinct wording(s), most common first:")
            for word, n in sorted(PROSE_CLEARED.items(), key=lambda kv: (-kv[1], kv[0]))[:10]:
                print(f"    {n:>5} | {word}")
            if distinct > 10:
                print(f"    ... {distinct - 10} more distinct wording(s)")
    if stats:
        print("step-unit binding:",
              f"{stats['bound_rows']} bound action row(s),"
              f" {stats['dropped_q_rows']} verb-less `|q` row(s) dropped,"
              f" {stats['dropped_text_goal_rows']} capitalised text-goal row(s) dropped,"
              f" {stats['respawn_rows']} bound and {stats['respawn_unbound_rows']} unbound row(s) with respawn_s")
        print("item 1103:", f"{stats['count_rows']} row(s) done at a partial `|q Q/N |count K` (remaining <= Amount-K),",
              f"{stats['count_full_rows']} row(s) with K >= Amount (remaining == 0),",
              f"{stats['count_no_objective_rows']} row(s) left at their old condition: no objective row")
        print("item 934:", f"{stats['havebuff_rows']} row(s) completed by a `|havebuff` aura,",
              f"{stats['pet_action_rows']} row(s) with a `|petaction N` slot,",
              f"{stats['use_havebuff_linked']} `use` row(s) linked to their step's `|havebuff` aura (item 1054)")
        if ITEM_COUNT_COLUMN:
            print("item 1021:", f"{stats['item_count_rows']} collect|loot|buy row(s) with Zygor's count (item_count)")
        gossip_rows = sum(1 for r in records if r.get("gossip_option_id") is not None)
        print("item 761:", f"{gossip_rows} row(s) with a gossip_option_id (Zygor's `|gossip N`),",
              f"{stats['gossip_tags']} `|gossip` tag(s), {stats['gossip_multi_steps']} step(s) naming more than one")
        print("kill continuation lines:", f"{stats['kill_continuation_ids']} kill row(s) given ids by a `'|kill` line")
        text_rows = sum(1 for r in records if r.get("gossip_option_text"))
        text_only = sum(1 for r in records if r.get("gossip_option_text") and r.get("gossip_option_id") is None)
        print("item 1167:", f"{text_rows} row(s) with a gossip_option_text (`Select _\"...\"_`), {text_only} without a gossip_option_id")
        print("click lines:",
              f"{stats['click_steps']} steps"
              f" (by id {stats['click_by_id']}, by display id {stats['click_by_display']}, by name {stats['click_by_name']},"
              f" unchecked {stats['click_by_unchecked']}, id-less by quest objective {stats['click_by_objective']}),"
              f" {stats['click_stale']} stale id(s) and {stats['click_no_id']} line(s) without one"
              f" (kept as objective steps, or dropped when they carried nothing else),"
              f" {stats['click_chest_unbound']} chest click(s) left unbound as their block's collect source")
        print("item 1089:", f"{stats['outvehicle_rows']} `|outvehicle` row(s) (out_vehicle),",
              f"{stats['clicknpc_vehicle_rows']} clicknpc row(s) on a vehicle creature (in_vehicle),",
              f"{stats['click_name_ambiguous']} id-less click line(s) left unresolved (several objects carry the name),",
              f"{stats['click_name_unspawned']} left unresolved (the one object of that name is unspawned and no objective names it)")
        for g, o, n, c in CLICK_NAME_AMBIGUOUS:
            print(f"  ambiguous click name: {g} step {o}: {n!r} ({c} gameobject_template entries)")
        reasons = Counter(r for _i, r in COLLECT_ITEM_SWAPS.values())
        print("item 901:", f"{stats['collect_item_swapped']} collect line(s) took their objective's item,",
              f"{len(COLLECT_ITEM_SWAPS)} distinct (quest, objective, item):",
              f"same name {reasons['same_name']}, not an item {reasons['not_an_item']}")

    for line in condition_report(records):
        print(line)

    if events_text is not None:
        print(events_text.split("guide | step")[0], end="")

    if args.check_report:
        text = check_report(records, args.db)
        atomic_write(os.path.join(args.out, "check-report.txt"), text)
        print(text, end="")

    if args.coverage:
        rep = coverage_report(args.db, records, os.path.join(args.out, "coverage.txt"))
        print(rep)

    class_rows = derive_guide_classes(records)
    if class_rows:
        by_marker = Counter(row[2] for row in class_rows)
        print("guide class rows:",
              f"{len(class_rows)} guide(s) locked to a class"
              f" ({', '.join(f'{n} {m}' for m, n in by_marker.most_common())});"
              f" every other guide stays open to all classes")

    if args.sql:
        sql_path = os.path.join(args.out, "routes.sql")
        # Roadmap item 49: the fallback route skeleton behind the compiled guide.
        # Built here, so its two world queries run only when the import is asked for.
        route_rows = build_instance_routes(records, dungeon_guides, args.db)
        if route_rows:
            print(f"instance route rows: {len(route_rows)} over "
                  f"{len({r[0] for r in route_rows})} instance map(s)")
            print(route_z_coverage(route_rows)[1])

        atomic_write(sql_path, routes_sql_lines(records, dungeon_guides, route_rows, class_rows))
        print(f"wrote {sql_path}")
        paths_path = os.path.join(args.out, "routes_paths.sql")
        atomic_write(paths_path, paths_sql_lines(records))
        print(f"wrote {paths_path} ({sum(len(r.get('path_points') or ()) for r in records)} path point(s))")
        points_path = os.path.join(args.out, "routes_points.sql")
        atomic_write(points_path, points_sql_lines(records))
        print(f"wrote {points_path}")
        jumps_path = os.path.join(args.out, "routes_jumps.sql")
        atomic_write(jumps_path, jumps_sql_lines(records))
        print(f"wrote {jumps_path}")
        rows, cond, done, same, other, unknown = jump_summary(records, {r["guide"] for r in records})
        print(f"jumps: {rows} row(s) ({cond} conditional, {done} on completion; {same} to a step of the same "
              f"guide, {other} to another guide); accept |or rows: {sum(1 for r in records if r.get('accept_or'))}")
        print(f"jumps with an unresolved label: {len(JUMP_UNRESOLVED)}")
        for g, fac, label in JUMP_UNRESOLVED:
            print(f"  unresolved jump label: {g} [{fac}] -> {label}")
        picks = Counter(p for *_x, p in JUMP_DUP_LABEL)
        print(f"jumps to a label on more than one step: {len(JUMP_DUP_LABEL)} in "
              f"{len({(g, f) for g, f, *_x in JUMP_DUP_LABEL})} guide(s) (closest: {picks['fore']} forward, "
              f"{picks['back']} back; forced: {picks['+']} '+', {picks['-']} '-')")
        for g, target in sorted(set(unknown)):
            print(f"  jump to a guide this compile did not produce: {g} -> {target}")
        known = {r["guide"] for r in records}
        absent = sorted({starter_guide(row) for row in STARTER_ROWS} - known)
        print(f"starter map rows: {len(STARTER_ROWS)} ({len(STARTER_ORIGINAL)} hand-authored + "
              f"{len(STARTER_ADDED)} added)")
        for guide in absent if any(r["source"] == "zygor" for r in records) else ():
            print(f"WARNING starter map row names a guide this compile did not produce: {guide}", file=sys.stderr)


# --- Roadmap item 505 D3: the starter guides' `bot_guide_map` rows --------------------------------
#
# The compiler owns EVERY `bot_guide_map` row whose guide starts `Leveling Guides\Starter Guides\`: the
# routes.sql DELETEs them and INSERTs them from the table below. The bands generator
# (trinitycore/sql/updates/characters/bots/2026_09_25_05_..._bands.sql) skips the starter guides and its race-0
# DELETE spares their prefix, so the race-0 starters (Death Knight, Demon Hunter, Exile's Reach) survive
# it; the bands file also locks Earthen Exploration to races 85/84 itself.
#
# Row = (race, class, faction, min_level, max_level, guide leaf, priority); 0 = any. A race-specific
# starter sits in its own priority tier (100000) so it wins the levels it is for; a class-gated starter
# one above (100001) so it beats the plain race starter; Exile's Reach is lowest (50) so it only wins
# on its own map. The class gate also lives in `bot_guide_class` (the loader lets that win over the
# row's column, BotGuideMgr.cpp:394-399, because an import rewrites `bot_guide_map.class`).
STARTER_PREFIX = "Leveling Guides\\Starter Guides\\"
STARTER_LIKE = r"Leveling Guides\\\\Starter Guides\\\\%"     # the LIKE pattern: each backslash twice, then SQL-quoted
# The rows that were hand-authored (2026_09_24_02): a test pins them byte for byte.
STARTER_ORIGINAL = (
    (1, 0, 0, 1, 10, "Human Starter", 100000), (2, 0, 0, 1, 10, "Orc Starter", 100000),
    (3, 0, 0, 1, 10, "Dwarf Starter", 100000), (4, 0, 0, 1, 10, "Night Elf Starter", 100000),
    (5, 0, 0, 1, 10, "Undead Starter", 100000), (6, 0, 0, 1, 10, "Tauren Starter", 100000),
    (7, 0, 0, 1, 10, "Gnome Starter", 100000), (8, 0, 0, 1, 10, "Troll Starter", 100000),
    (9, 0, 0, 1, 10, "Goblin Starter", 100000), (10, 0, 0, 1, 10, "Blood Elf Starter", 100000),
    (11, 0, 0, 1, 10, "Draenei Starter", 100000), (22, 0, 0, 1, 10, "Worgen Starter", 100000),
    (24, 0, 0, 1, 15, "Pandaren (1-15)", 100000), (25, 0, 0, 1, 15, "Pandaren (1-15)", 100000),
    (26, 0, 0, 1, 15, "Pandaren (1-15)", 100),
)
# Allied race -> its starter guide (ChrRaces ids; level 10 starts).
STARTER_ALLIED = {27: "Nightborne", 28: "Highmountain Tauren", 29: "Void Elf", 30: "Lightforged Draenei",
                  31: "Zandalari Troll", 32: "Kul Tiran", 34: "Dark Iron Dwarf", 35: "Vulpera",
                  36: "Mag'har Orc", 37: "Mechagnome"}
CLASS_EVOKER, CLASS_DEATH_KNIGHT, CLASS_DEMON_HUNTER = 13, 6, 12
STARTER_ADDED = (
    tuple((race, 0, 0, 10, 10, name + " Starter", 100000) for race, name in STARTER_ALLIED.items())
    + ((85, 0, 0, 10, 11, "Earthen Starter (10-11)", 100000),
       (86, 0, 0, 10, 10, "Haranir Starter", 100000),
       (52, CLASS_EVOKER, 0, 10, 15, "Dracthyr Starter (10-15)", 100001),
       (52, 0, 0, 10, 10, "Non-Evoker Dracthyr Starter", 100000),
       # the Horde twins (ChrRaces.db2 Alliance=1): Dracthyr 70, Earthen 84, Haranir 91
       (84, 0, 0, 10, 11, "Earthen Starter (10-11)", 100000),
       (91, 0, 0, 10, 10, "Haranir Starter", 100000),
       (70, CLASS_EVOKER, 0, 10, 15, "Dracthyr Starter (10-15)", 100001),
       (70, 0, 0, 10, 10, "Non-Evoker Dracthyr Starter", 100000))
    # a Pandaren or allied-race Death Knight: the allied-race guide beats the original race's
    + tuple((race, CLASS_DEATH_KNIGHT, 0, 10, 10, "Allied Race Death Knight Starter", 100001)
            for race in (24, 25, 26) + tuple(STARTER_ALLIED))
    + ((0, CLASS_DEATH_KNIGHT, 0, 8, 10, "Death Knight Starter", 100000),
       (0, CLASS_DEMON_HUNTER, 0, 8, 10, "Demon Hunter Starter", 100000),
       (0, 0, 1, 1, 10, "Exile's Reach", 50),
       (0, 0, 2, 1, 10, "Exile's Reach (1-10)", 50)))
STARTER_ROWS = STARTER_ORIGINAL + STARTER_ADDED
# `Earthen Exploration Leveling (10-71)` is Earthen-only: Alliance 85 and Horde 84 (ChrRaces.db2). The lock
# lives in the bands file (user 2026-10-13: "in the bands generator"); these two are the reference the
# starter tests pin it against.
EARTHEN_GUIDE = "Leveling Guides\\Allied Races\\Earthen Exploration Leveling (10-71)"
EARTHEN_RACES = (85, 84)


def starter_guide(row):
    return STARTER_PREFIX + row[5]


def starter_sql_lines():
    """The starter rows' statements: the DELETE of everything under the prefix, then one INSERT per row."""
    yield "DELETE FROM bot_guide_map WHERE guide LIKE '%s';\n" % STARTER_LIKE
    for race, cls, faction, lo, hi, leaf, prio in STARTER_ROWS:
        yield ("INSERT INTO bot_guide_map (race,class,faction,min_level,max_level,source,guide,priority,enabled) "
               "VALUES (%d,%d,%d,%d,%d,'zygor',%s,%d,1);\n"
               % (race, cls, faction, lo, hi, sqlq(STARTER_PREFIX + leaf), prio))


# --- RestedXP selection rows (`bot_guide_map`, source 'rxp') ---------------------------------------
#
# routes.sql deletes and re-inserts every `source = 'rxp'` row of `bot_guide_map`; the Zygor rows stay the
# bands file's and the starter table's. Two kinds, both from what the compile produced:
#   * race starters: the guides a `#defaultfor` header names. Per race one head guide: among the guides that list the
#     race, those no other of them names as its `#next` (for that race), the first by the addon's chapter letters
#     (`ab)` before `ac)`), then the one whose `#next` chain runs through the most compiled guides, in the
#     `RestedXP Midnight` copy on a tie. Priority 100000 (the Zygor starters' tier), the
#     band and faction the guide's steps carry. A `!Class` of the header becomes one row per class the race can be
#     except the excluded ones (a row's `class` names the one class it is for; there is no "not this class" column);
#     a bare class word restricts the row to those classes.
#   * bands: race 0 rows of the leveling subgroups of the two leveling groups (`(a-b) Default`, `Speedrun Route`,
#     `Campaign`, `Alt Leveling`, `Sojourner`), with the band and priority the bands file derives for Zygor
#     (`min_level * 1000 + LEAST(steps, 999)`). A guide with a `#defaultfor` is race-bound and gets no band row.
# `#disabled` guides are not loaded by the addon (none has steps); `#internal` guides are include / `#next` targets
# the addon hides from its guide list; `#veteran` guides are for veteran characters: none of the three gets a row.
RXP_MAP_META = {}      # guide key -> {group, subgroup, faction, defaultfor, next, flags}
RXP_MAP_GROUPS = ("RestedXP Midnight", "RestedXP Speed Leveling")      # the leveling groups; the first wins a tie
RXP_BAND_LABEL_RE = re.compile(r"^\((\d+)-(\d+)\)\s*(.*)$")
RXP_BAND_KEEP_RE = re.compile(r"\b(Default|Speedrun Route|Campaign|Alt Leveling|Sojourner)\b", re.I)
RXP_BAND_SKIP_RE = re.compile(r"Remix|Loremaster|Delve|Treasure|Tips|Pre-|Multibox|Prey|Adventure Mode", re.I)
RXP_STARTER_PRIORITY = 100000
RXP_STARTER_CLASSES = tuple(range(1, 12))      # a base race's classes; Demon Hunter (12) only for the elves
RXP_STARTER_DH_RACES = (4, 10)
RXP_STARTER_MAX_LEVEL = 10
RXP_CHAIN_MAX = 40


def rxp_header_races(value):
    """`(races, classes, excluded classes)` of one `#defaultfor` alternative (`Orc !DK`), or None for no race."""
    races, classes, excluded = [], [], []
    for word in value.split():
        neg = word.startswith("!")
        w = word.lstrip("!")
        w = RXP_TAG_WORD_ALIASES.get(w.lower(), w)
        low = w.lower()
        if low in COND_RACES:
            if not neg:
                races += list(COND_RACES[low])
        elif low in CLASS_BY_SEGMENT_LOWER:
            (excluded if neg else classes).append(CLASS_BY_SEGMENT_LOWER[low])
    return (races, classes, excluded) if races else None


def rxp_next_entry(entries, race_word, faction):
    """The `#next` entry that applies to a race / faction: the first whose `<<` word matches (`Troll`, `!Troll`,
    `Alliance`), else the first without one."""
    for value, cond in entries:
        if cond is None:
            return value
        c = cond.strip()
        neg = c.startswith("!")
        word = c.lstrip("!").lower()
        hit = word in (race_word, (faction or "").lower())
        if hit != neg:
            return value
    return None


def rxp_next_key(group, value):
    return rxp_resolve_next(value, group, RXP_NEXT_KEYS)


def rxp_map_rows(records):
    """`(rows, stats)`: the `bot_guide_map` rows of the rxp records, `(race, class, faction, min, max, guide,
    priority)` in the order they are inserted, and what was counted. Pure: reads the records and RXP_MAP_META."""
    per = {}
    for r in records:
        if r.get("source") != "rxp":
            continue
        e = per.setdefault(r["guide"], {"steps": 0, "lo": [], "hi": [], "factions": set()})
        e["steps"] += 1
        if r.get("level_min") is not None:
            e["lo"].append(r["level_min"])
        if r.get("level_max") is not None:
            e["hi"].append(r["level_max"])
        if r.get("faction") and r["faction"] != "Both":
            e["factions"].add(r["faction"])
    stats = Counter()
    rows = []

    def faction_of(e):
        # the bands file's rule: one real faction decides it, none or both is "any"
        return 0 if len(e["factions"]) != 1 else (1 if "Alliance" in e["factions"] else 2)

    def eligible(key):
        meta = RXP_MAP_META.get(key)
        if meta is None or key not in per:
            return None
        return None if meta["flags"] else meta

    for key in per:
        for flag in RXP_MAP_META.get(key, {}).get("flags", ()):
            stats["skipped_" + flag] += 1
    # race starters
    candidates = defaultdict(list)       # race -> [(key, classes, excluded, race word)]
    for key in sorted(per):
        meta = eligible(key)
        if meta is None or not meta["defaultfor"]:
            continue
        for value, _cond in meta["defaultfor"]:
            for alt in value.split("/"):
                got = rxp_header_races(alt)
                if got:
                    for race in got[0]:
                        word = next((w for w, ids in COND_RACES.items() if race in ids and len(ids) == 1), "")
                        candidates[race].append((key, got[1], got[2], word))
    heads = {}
    for race in sorted(candidates):
        best = None
        for group in {RXP_MAP_META[k]["group"] for k, _c, _x, _w in candidates[race]}:
            mine = [c for c in candidates[race] if RXP_MAP_META[c[0]]["group"] == group]
            named = set()
            for key, _c, _x, word in mine:
                value = rxp_next_entry(RXP_MAP_META[key]["next"], word, RXP_MAP_META[key]["faction"])
                if value:
                    named.add(rxp_next_key(group, value))
            for key, classes, excluded, word in sorted(mine):
                if key in named:
                    continue
                depth, cur, seen = 0, key, {key}
                while depth < RXP_CHAIN_MAX:
                    value = rxp_next_entry(RXP_MAP_META[cur]["next"], word, RXP_MAP_META[cur]["faction"]) \
                        if cur in RXP_MAP_META else None
                    nxt = rxp_next_key(RXP_MAP_META[cur]["group"], value) if value else None
                    if not nxt or nxt in seen or nxt not in per:
                        break
                    seen.add(nxt)
                    depth, cur = depth + 1, nxt
                # the addon's chapter letters order a race's guides (`ab)` before `ac)`), then the longest chain, then the
                # group order
                letters = key.split("\\", 1)[-1].split(")", 1)[0]
                rank = (letters, -depth, RXP_MAP_GROUPS.index(group) if group in RXP_MAP_GROUPS else len(RXP_MAP_GROUPS))
                if best is None or rank < best[0]:
                    best = (rank, key, classes, excluded, depth)
        heads[race] = best
    for race in sorted(heads):
        _rank, key, classes, excluded, depth = heads[race]
        e = per[key]
        lo = min(e["lo"]) if e["lo"] else 1
        # the starter tier wins every level its band covers, so the band is the Zygor starters' (1-10): a starter's
        # steps carry the subgroup label's whole band (`(1-90) Default`), and a bot past its starter reaches the next
        # guide through the `#next` chain or the band rows
        hi = min(max(e["hi"]) if e["hi"] else RXP_STARTER_MAX_LEVEL, RXP_STARTER_MAX_LEVEL)
        allowed = classes or [c for c in RXP_STARTER_CLASSES + ((12,) if race in RXP_STARTER_DH_RACES else ())]
        allowed = [c for c in allowed if c not in excluded]
        if not classes and not excluded:
            allowed = [0]
        stats["starter_races"] += 1
        stats["starter_chain_hops"] += depth
        for cls in allowed:
            rows.append((race, cls, faction_of(e), lo, hi, key, RXP_STARTER_PRIORITY))
            stats["starter_rows"] += 1
    stats["starter_guides"] = len({h[1] for h in heads.values()})

    # bands
    for key in sorted(per):
        meta = RXP_MAP_META.get(key)
        if meta is None or meta["group"] not in RXP_MAP_GROUPS:
            continue
        m = RXP_BAND_LABEL_RE.match(meta["subgroup"] or "")
        if not m or not RXP_BAND_KEEP_RE.search(m.group(3)) or RXP_BAND_SKIP_RE.search(m.group(3)):
            continue
        if eligible(key) is None:
            continue
        if meta["defaultfor"]:
            stats["skipped_defaultfor"] += 1
            continue
        e = per[key]
        lo, hi = int(m.group(1)), int(m.group(2))
        rows.append((0, 0, faction_of(e), lo, hi, key, lo * 1000 + min(e["steps"], 999)))
        stats["band_rows"] += 1
    return rows, stats


def rxp_map_sql_lines(records):
    """The rxp selection rows' statements: the DELETE of every rxp row, then one INSERT per row."""
    rows, _stats = rxp_map_rows(records)
    yield "DELETE FROM bot_guide_map WHERE source = 'rxp';\n"
    for race, cls, faction, lo, hi, guide, prio in rows:
        yield ("INSERT INTO bot_guide_map (race,class,faction,min_level,max_level,source,guide,priority,enabled) "
               "VALUES (%d,%d,%d,%d,%d,'rxp',%s,%d,1);\n" % (race, cls, faction, lo, hi, sqlq(guide), prio))


# Item 616: starters whose RegisterGuide carries no `next`, so a bot that finishes one parks. Zygor gives
# the Death Knight, Mechagnome and Lightforged starters `next="...Chromie Time"`; the Demon Hunter starter
# (both faction copies) names none (user 2026-10-18: "Compiler override -> Chromie Time"). A guide's own
# `next` wins over this table.
NEXT_OVERRIDES = {
    STARTER_PREFIX + "Demon Hunter Starter": STARTER_PREFIX + "Chromie Time",
}


# Item 861: Zygor's intra-guide jumps. A step line's `|next "<label>"` (or `|next "<guide key>"`) moves the
# viewer to the step carrying `label "<label>"` (or to that guide) when the line's goal completes; with `|or`
# the goal completes the step on its own. Compiled as `bot_guide_step_jump` rows on the step's first row:
#   on_complete 0 - a `|complete <expr> |or |next` line: checked on step entry and every skip pass; the
#                   condition is the expression (ANDed with the line's and the block's `only if`);
#   on_complete 1 - every other `|next` line (a standalone `|next`, a goal line's `|next`): fires when the
#                   step completes, gated by the line's/block's `only if` when it has one.
# A `|confirm` choice is not compiled (the bot does not choose), except the choices listed below.
ZYP_NEXT_RE = re.compile(r'\|\s*next\s+(?:"((?:[^"\\]|\\.)*)"|([^|"\s][^|"]*?))\s*(?=\||$)')
ZYP_CONFIRM_RE = re.compile(r"\|\s*confirm\b")
ZYP_OR_RE = re.compile(r"\|\s*or\b")
ZYP_ALT_ACCEPT_RE = re.compile(r"^'?\|accept\b")
ZYP_OR_ACCEPT_RE = re.compile(r"^(?:'?\|)?accept\b.*\|\s*or\b")
# Guide -> {(choice line's goal text, its `|next` target): the target compiled} for the `|confirm |next` choices
# compiled as that step's unconditional jump. Chromie Time: the eligibility question resolves to "Yes - Choose
# a Different Expansion" (bots choose a timeline at Chromie); the Wrath section's zone choice to Borean Tundra;
# the Cataclysm section's "Return to Chromie" (the player then picks a zone guide by hand) to the guide's end,
# where the runtime selects a zone guide; the Dragonflight section's Full Zones / Story Only choice to the
# Full Zone intro. Every other `|confirm` is not compiled.
JUMP_END = "<guide end>"            # a jump target: past the guide's last step (target_order JUMP_END_ORDER)
JUMP_END_ORDER = 65535
CONFIRM_NEXT_CHOICES = {
    STARTER_PREFIX + "Chromie Time": {
        ("Yes - Choose a Different Expansion", "Chromie_Time_Start"): "Chromie_Time_Start",
        ("Borean Tundra", "Borean_Tundra"): "Borean_Tundra",
        ("Click Here to Return to Chromie", "Chromie_Time_Start"): JUMP_END,
        ("Full Zone (Story + Side Quests) Guides",
         "Leveling Guides\\Dragonflight (10-70)\\Full Zones (Story + Side Quests)\\Intro & The Waking Shores (Full Zone)"):
            "Leveling Guides\\Dragonflight (10-70)\\Full Zones (Story + Side Quests)\\Intro & The Waking Shores (Full Zone)",
    },
}
JUMP_UNRESOLVED = []     # (guide, faction, label) of every `|next` naming no label of its guide and no guide key
JUMP_DUP_LABEL = []      # (guide, faction, from_order, label, target_order, pick) of every jump to a repeated label
JUMP_ROW_FOLD_DEPTH = 8


def block_jump_lines(guide, lines, block_only, line_only, stats):
    """Item 861: the `|next` jumps of one step block, in line order, labels unresolved:
    [{on_complete, cond_rows (None = unconditional), target}]."""
    out = []
    choices = CONFIRM_NEXT_CHOICES.get(guide["guide"])
    for i, s in enumerate(lines):
        for nm in ZYP_NEXT_RE.finditer(s):
            target = (nm.group(1) if nm.group(1) is not None else nm.group(2) or "").strip().replace("\\\\", "\\")
            if not target:
                continue
            if ZYP_CONFIRM_RE.search(s):
                chosen = choices.get((s.split("|", 1)[0].strip(), target)) if choices else None
                if chosen is None:
                    stats["jump_confirm_skipped"] += 1
                    continue
                stats["jump_confirm_choice"] += 1
                out.append({"on_complete": 1, "cond_rows": None, "target": chosen})
                continue
            complete = [e.strip() for r, e in ZYP_INLINE_COND_RE.findall(s) if r == "complete" and e.strip()]
            entry = bool(complete) and ZYP_OR_RE.search(s) is not None
            exprs = [e for e in list(block_only) + list(line_only[i] if i < len(line_only) else ())
                     + (complete if entry else []) if e]
            rows = parse_condition(_and_text(exprs), {"quest_id": None}) if exprs else []
            if any(r["kind"] == "never" for r in rows) and len({r["alt"] for r in rows}) == 1 \
                    and all(r["kind"] == "never" for r in rows):
                stats["jump_never"] += 1
                continue
            if entry and not rows:
                entry = False            # an always-true `|complete`: the jump is the step's completion
            out.append({"on_complete": 0 if entry else 1,
                        "cond_rows": [{k: r.get(k) for k in COND_COLS} for r in rows] or None,
                        "target": target})
    return out


# Item 1150: Zygor's `|confirm` goal (Goal.lua:840, Step.lua:73,138) is optional and done only when the player
# clicks it: `Click Here After X |confirm |goto ... |q Q` follows the action line(s) the player does. A bot never
# clicks it, and an `objective` row carrying quest Q is finished only when Q is complete, so the bot would hold
# on it. A questing `|confirm` line with no `|next` therefore keeps its row and completes `always`: it is done
# once the step's earlier rows are. `confirm-overrides.tsv` names the lines that need a real wait instead.
# A `|confirm |next` line stays a choice (CONFIRM_NEXT_CHOICES); a `|confirm |loadguide` line is left as it
# always was: a plain row (its `|q` quest, if any, still has to complete; no guide is loaded).
CONFIRM_OVERRIDES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "confirm-overrides.tsv")
CONFIRM_CLASSES = ("after_action", "note", "wait_event", "arrival", "header", "choice", "override")
CONFIRM_CLASS_COUNT = Counter()
CONFIRM_CLASS_SAMPLES = defaultdict(list)      # class -> up to 5 "guide | step | line"
CONFIRM_ALWAYS_ROWS = []                       # (guide, step order, quest) of every row given `always`
_CONFIRM_OVERRIDES = None                      # [(guide glob, text, expression)], loaded on first use
CONFIRM_OVERRIDES_USED = set()


def load_confirm_overrides(path=CONFIRM_OVERRIDES_FILE):
    """`[(guide_glob, text, complete_expression)]`: the hand-written lines; `#` lines are comments."""
    rows = []
    try:
        fh = open(path, encoding="utf-8")
    except OSError:
        return rows
    with fh:
        for n, line in enumerate(fh, 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            cols = line.rstrip("\n").split("\t")
            if len(cols) < 3 or not all(c.strip() for c in cols[:3]):
                raise SystemExit(f"{path}:{n}: want guide_glob<TAB>text<TAB>complete expression")
            rows.append((cols[0].strip(), cols[1].strip(), cols[2].strip()))
    return rows


def confirm_override(guide_name, text):
    """The Zygor condition expression `confirm-overrides.tsv` gives the confirm line `text` of `guide_name`, or None."""
    global _CONFIRM_OVERRIDES
    if _CONFIRM_OVERRIDES is None:
        _CONFIRM_OVERRIDES = load_confirm_overrides()
    for i, (glob_, line_text, expr) in enumerate(_CONFIRM_OVERRIDES):
        if line_text == text and fnmatch.fnmatchcase(guide_name, glob_):
            CONFIRM_OVERRIDES_USED.add(i)
            return expr
    return None


def report_confirm_overrides():
    for i, (glob_, text, _expr) in enumerate(_CONFIRM_OVERRIDES if _CONFIRM_OVERRIDES is not None else load_confirm_overrides()):
        if _CONFIRM_OVERRIDES is not None and i not in CONFIRM_OVERRIDES_USED:
            print(f"STALE confirm override (matched no confirm line): {glob_}\t{text}")


CONFIRM_ACTION_VERBS = frozenset(ZYP_BIND_VERBS) | {"collect", "loot", "buy", "accept", "turnin", "turn-in", "home", "fpath"}
CONFIRM_WAIT_RE = re.compile(r"\b(wait|until|once|after|when|finish(?:es|ed)?|complet(?:e|es|ed)|cutscene|event|scene)\b", re.I)
CONFIRM_ARRIVE_RE = re.compile(r"\b(arriv\w*|reach\w*|get to|go to|enter\w*|travel\w*|fly|flying|ride|riding|landed|here)\b", re.I)
ZYP_NEXT_TAG_RE = re.compile(r"\|\s*next\b")
ZYP_LOADGUIDE_RE = re.compile(r"\|\s*loadguide\b")
ZYP_CONFIRM_ALWAYS_RE = re.compile(r"\|\s*confirm\s+always\b")
ZYP_SKIP_TAG_RE = re.compile(r"\|\s*skip")


def confirm_class(line, lines, overridden):
    """The class of one `|confirm` line of a step (`lines`): a simple rule over the step's other lines' verbs and the
    line's text. override | header (`|confirm always`) | choice (`|or`, `|next`, `|loadguide`, a skip) |
    after_action (the step has an action line the player does) | wait_event (the text waits for something) |
    arrival (a `|goto` and arrival words) | note."""
    if overridden:
        return "override"
    if ZYP_CONFIRM_ALWAYS_RE.search(line):
        return "header"
    if ZYP_OR_RE.search(line) or ZYP_NEXT_TAG_RE.search(line) or ZYP_LOADGUIDE_RE.search(line) \
            or ZYP_SKIP_TAG_RE.search(line):
        return "choice"
    if any(role == "complete" for role, _expr in ZYP_INLINE_COND_RE.findall(line)):
        return "wait_event"          # the line states its own wait: kept (confirm_row_conditions)
    for other in lines:
        if other is line or other.startswith("|") or ZYP_CONFIRM_RE.search(other):
            continue
        word = re.match(r"([\w-]+)", other)
        if word and word.group(1) in CONFIRM_ACTION_VERBS:
            return "after_action"
    text = line.split("|", 1)[0]
    if CONFIRM_WAIT_RE.search(text):
        return "wait_event"
    if "|goto" in line and CONFIRM_ARRIVE_RE.search(text):
        return "arrival"
    return "note"


def confirm_row_conditions(guide, line, lines, rec, stats):
    """Item 1150: tag a `|confirm` row's class and, for a questing `objective` row with no `|next`, no `|loadguide`
    and no `|complete` of its own, give it the `complete` condition `always` (or the expression `confirm-overrides.tsv` names)."""
    text = line.split("|", 1)[0].strip()
    expr = confirm_override(guide["guide"], text)
    cls = confirm_class(line, lines, expr is not None)
    CONFIRM_CLASS_COUNT[cls] += 1
    if len(CONFIRM_CLASS_SAMPLES[cls]) < 5:
        CONFIRM_CLASS_SAMPLES[cls].append("%s | step %s | %s" % (guide["guide"], rec["order"], line))
    if ZYP_NEXT_TAG_RE.search(line) or ZYP_LOADGUIDE_RE.search(line):
        return
    if rec["action"] != "objective" or "_click_pending" in rec or (
            expr is None and any(role == "complete" for role, _e in ZYP_INLINE_COND_RE.findall(line))):
        # A row that is a real action (`accept`, `talk`, a click on its object) or states its own `|complete`
        # keeps its condition: `always` would finish it before it ran.
        stats["confirm_kept_rows"] += 1
        return
    rows = [dict(r, role="complete") for r in parse_condition(expr, {"quest_id": rec["quest_id"]})] if expr else []
    rows = rows or [dict(_test("always", raw=expr or "true"), alt=0, role="complete")]
    conds = rec["conditions"]
    rec["conditions"] = ([c for c in conds if c["role"] not in ("complete", "future")] + rows
                         + [c for c in conds if c["role"] == "future"])
    stats["confirm_always_rows" if expr is None else "confirm_override_rows"] += 1
    CONFIRM_ALWAYS_ROWS.append((guide["guide"], rec["order"], rec["quest_id"]))


def label_destination(label_steps, target, frm):
    """Zygor's label jump (Step.lua GetJumpDestination): `(order, pick)` of the step `|next "L"` on step `frm`
    reaches, or None. Of L's steps the nearest earlier and the nearest later one count (a step carrying L
    itself is neither); `+L`/`-L` take the later/earlier one, a bare L the closer, a tie going forward.
    `pick` is `only` for an unsigned label on one step, else `fore`/`back`/`+`/`-`."""
    sign = target[:1] if target[:1] in ("+", "-") and target[1:] in label_steps else ""
    orders = label_steps.get(target[1:] if sign else target)
    if not orders:
        return None
    back = max((o for o in orders if o < frm), default=None)
    fore = min((o for o in orders if o > frm), default=None)
    if sign == "+":
        pick, o = "+", fore
    elif sign == "-":
        pick, o = "-", back
    elif fore is None or (back is not None and frm - back < fore - frm):
        pick, o = "back", back
    else:
        pick, o = "fore", fore
    if o is None:
        return None
    return o, (pick if sign or len(orders) > 1 else "only")


def resolve_block_jumps(guide, block_jumps, block_rows, label_steps, stats):
    """Item 861: resolve each block's jumps (label -> step_order, a guide key stays a guide) and attach them,
    ordinal-numbered, to every compiled row of their host step as `rec["jumps"]` (one shared list; the SQL
    emitter writes it once, on the first emitted row).

    A step that compiled no row cannot host a jump: a jump that targets it follows that step's own single
    unconditional jump (the Dragonflight section's Full Zone choice), and the step's own jumps move to the
    nearest earlier step with rows as completion jumps (the bot falls through that step into it)."""
    def resolve(target, frm, depth=0):
        if target == JUMP_END:
            return ("order", JUMP_END_ORDER)
        dest = label_destination(label_steps, target, frm)
        if dest is not None:
            o, pick = dest
            if pick != "only":
                stats["jump_dup_label"] += 1
                JUMP_DUP_LABEL.append((guide["guide"], guide.get("faction"), frm, target, o, pick))
            js = block_jumps.get(o) or []
            if not block_rows.get(o) and depth < JUMP_ROW_FOLD_DEPTH and len(js) == 1 \
                    and js[0]["on_complete"] and not js[0]["cond_rows"]:
                stats["jump_folded"] += 1
                return resolve(js[0]["target"], o, depth + 1)
            return ("order", o)
        if "\\" in target:
            return ("guide", target)
        return None

    hosted = defaultdict(list)
    prev_rowed = None
    for o in sorted(set(block_rows) | set(block_jumps)):
        if block_rows.get(o):
            prev_rowed = o
        host = o if block_rows.get(o) else prev_rowed
        for j in block_jumps.get(o) or ():
            tgt = resolve(j["target"], o)
            if tgt is None:
                stats["jump_unresolved"] += 1
                JUMP_UNRESOLVED.append((guide["guide"], guide.get("faction"), j["target"]))
                continue
            if host is None:
                stats["jump_unhosted"] += 1
                continue
            if host != o:
                stats["jump_hoisted"] += 1
            hosted[host].append({
                "on_complete": j["on_complete"] if host == o else 1,
                "cond_rows": j["cond_rows"],
                "target_order": tgt[1] if tgt[0] == "order" else None,
                "target_guide": tgt[1] if tgt[0] == "guide" else None,
                "label": j["target"],
            })
    for host, js in hosted.items():
        for i, j in enumerate(js):
            j["ord"] = i
        for r in block_rows[host]:
            r["jumps"] = js
        stats["jumps"] += len(js)


def jump_conditions(records, taken, emitted):
    """Item 861: give each jump with a condition its `bot_condition` id (shared `taken`/`emitted` with the
    steps' conditions) and return the INSERTs of the conditions not emitted yet."""
    out, seen = [], set()
    for r in records:
        js = r.get("jumps")
        if not js or id(js) in seen:
            continue
        seen.add(id(js))
        for j in js:
            j["cond_id"] = None
            if j["cond_rows"]:
                cid = condition_id(condition_key(j["cond_rows"]), taken)
                j["cond_id"] = cid
                if cid not in emitted:
                    emitted.add(cid)
                    out.append(condition_insert_sql("guide", cid, j["cond_rows"]))
    return out


def jumps_sql_lines(records):
    """Item 861: `routes_jumps.sql` - the TRUNCATE, one `bot_guide_step_jump` INSERT per jump (on its host
    step's first emitted row, `bot_guide_step.id` = the row's index in `records`) and the `accept_or` marks.

    Kept out of routes.sql so an import against a DB without the table keeps working; written after
    routes.sql, whose conditions carry the jumps' `cond_id`s (jump_conditions)."""
    yield "-- generated by tools/guide-compiler/compile_guides.py\n"
    yield "DELETE FROM bot_guide_step_jump WHERE step_id < %d;\n" % NATIVE_STEP_ID_BASE
    seen = set()
    for i, r in enumerate(records):
        js = r.get("jumps")
        if not js or id(js) in seen:
            continue
        seen.add(id(js))
        for j in js:
            yield ("INSERT INTO bot_guide_step_jump (step_id,ord,on_complete,cond_id,target_order,target_guide,label) "
                   "VALUES (%d,%d,%d,%s,%s,%s,%s);\n"
                   % (i, j["ord"], j["on_complete"], sqlq(j.get("cond_id")), sqlq(j["target_order"]),
                      sqlq(j["target_guide"]), sqlq(j["label"])))
    ids = [i for i, r in enumerate(records) if r.get("accept_or")]
    yield "UPDATE bot_guide_step SET accept_or = 0 WHERE accept_or <> 0;\n"
    for k in range(0, len(ids), 1000):
        yield "UPDATE bot_guide_step SET accept_or = 1 WHERE id IN (%s);\n" % ",".join(map(str, ids[k:k + 1000]))


def jump_summary(records, known_guides):
    """Item 861: the jump counts the compile prints - (rows, conditional, completion, same-guide,
    other-guide, other-guide keys that name no compiled guide)."""
    seen, rows, cond, done, same, other, unknown = set(), 0, 0, 0, 0, 0, []
    for r in records:
        js = r.get("jumps")
        if not js or id(js) in seen:
            continue
        seen.add(id(js))
        for j in js:
            rows += 1
            cond += 1 if j["cond_rows"] else 0
            done += j["on_complete"]
            if j["target_guide"]:
                other += 1
                if j["target_guide"] not in known_guides:
                    unknown.append((r["guide"], j["target_guide"]))
            else:
                same += 1
    return rows, cond, done, same, other, unknown


def guide_next(record):
    """The guide's successor: its own `next`, else the NEXT_OVERRIDES entry for a zygor guide."""
    if record.get("next"):
        return record["next"]
    return NEXT_OVERRIDES.get(record["guide"]) if record["source"] == "zygor" else None


def starter_class_rows(class_rows):
    """`class_rows` plus a `bot_guide_class` row for every class-gated starter guide the derivation missed."""
    have = {g for g, _c, _m in class_rows}
    extra = {}
    for row in STARTER_ROWS:
        if row[1] and starter_guide(row) not in have:
            extra[starter_guide(row)] = (starter_guide(row), row[1], "starter")
    return list(class_rows) + [extra[g] for g in sorted(extra)]


def next_sql_lines(records):
    """One `bot_guide_next` INSERT per (source, guide) with a successor (a guide name can be registered
    more than once, e.g. Leveling vs Trial files, with the same or a slightly different `next`; keep the first)."""
    seen_next = set()
    for r in records:
        next_guide = guide_next(r)
        if not next_guide or next_guide == r["guide"]:
            continue
        key = (r["source"], r["guide"])
        if key in seen_next:
            continue
        seen_next.add(key)
        yield (
            "INSERT INTO bot_guide_next (source,guide,next_guide) VALUES (%s,%s,%s);\n"
            % (sqlq(r["source"]), sqlq(r["guide"]), sqlq(next_guide))
        )


def guide_valid_rows(records, taken, emitted):
    """([(source, guide, cond_id)], [bot_condition INSERT]) for every zygor guide whose header has a
    `condition_valid` that is not always true."""
    rows, sql = [], []
    for source, guide in sorted({(r["source"], r["guide"]) for r in records}):
        text = GUIDE_META_VALID.get(guide) if source == "zygor" else None
        if not text:
            continue
        got = [{k: c.get(k) for k in COND_COLS} for c in parse_condition(text)]
        if not got:
            continue
        cid = condition_id(condition_key(got), taken)
        if cid not in emitted:
            emitted.add(cid)
            sql.append(condition_insert_sql("guide", cid, got))
        rows.append((source, guide, cid))
    return rows, sql


ITEM_COUNT_COLUMN = False   # item 1021: routes.sql writes bot_guide_step.item_count
PET_ACTION_COLUMN = False   # item 934: routes.sql writes bot_guide_step.pet_action
GOSSIP_OPTION_COLUMN = False   # item 761: routes.sql writes bot_guide_step.gossip_option_id
GOSSIP_TEXT_COLUMN = False   # item 1167: routes.sql writes bot_guide_step.gossip_option_text
WORLD_Z_COLUMN = False   # routes.sql writes bot_guide_step.world_z
NPC_IDS_COLUMN = False   # item 916: routes.sql writes bot_guide_step.npc_ids (the migration lands in phase 2)


def npc_ids_sql(r):
    """The `npc_ids` column value: every id of a multi-id target line, comma-joined, else NULL."""
    ids = r.get("npc_ids") or r.get("gameobject_ids")
    return ",".join(map(str, ids)) if ids and len(ids) > 1 else None


def routes_sql_lines(records, dungeon_guides, route_rows, class_rows):
    """Every line of routes.sql: the TRUNCATEs, one INSERT per record, the dungeon/route/class/next rows."""
    yield "-- generated by tools/guide-compiler/compile_guides.py\n"
    # Empty the tables first so routes.sql is safe to re-import (the
    # explicit `id` values would otherwise collide on a second run).
    # Item 1231: the native dungeon guides' rows (source 'native', ids from NATIVE_STEP_ID_BASE) stay.
    if len(records) >= NATIVE_STEP_ID_BASE:
        raise SystemExit(f"{len(records)} guide rows: a Zygor id must stay below {NATIVE_STEP_ID_BASE}, "
                         "the native step id range")
    yield "DELETE FROM bot_guide_step WHERE source <> 'native';\n"
    yield "TRUNCATE TABLE bot_guide_next;\n"
    yield "DELETE FROM bot_dungeon_guide WHERE source <> 'native';\n"
    yield "TRUNCATE TABLE bot_guide_class;\n"
    if NATIVE_DUNGEON_MAPS:
        yield "DELETE FROM bot_instance_route WHERE instance_map NOT IN (%s);\n" % ",".join(
            str(m) for m in sorted(NATIVE_DUNGEON_MAPS))
    else:
        yield "DELETE FROM bot_instance_route;\n"
    yield "DELETE FROM bot_condition WHERE owner = 'guide';\n"
    # Items 508/745: the leveling steps' conditions, by id (shared rows: same condition, one copy).
    taken, emitted, cond_sql = {}, set(), []
    for r in records:
        if r.get("instance_map") is None:
            cond_sql += step_conditions(r, taken, emitted)
    # Item 861: the jumps' conditions, same table and ids (their rows live in routes_jumps.sql).
    cond_sql += jump_conditions(records, taken, emitted)
    # Item 743: each guide's own `condition_valid`, by id (shared `taken`/`emitted`: no id collides with a step's).
    valid_rows, valid_sql = guide_valid_rows(records, taken, emitted)
    # Item 1162: the dungeon rows' `only` conditions, ids taken after every leveling one (a content-hash
    # collision can then never move a leveling row's id).
    for r in records:
        if r.get("instance_map") is not None:
            cond_sql += step_conditions(r, taken, emitted)
    for i, r in enumerate(records):
        yield step_insert_sql(i, r, NPC_IDS_COLUMN, PET_ACTION_COLUMN, GOSSIP_OPTION_COLUMN, ITEM_COUNT_COLUMN,
                              GOSSIP_TEXT_COLUMN, WORLD_Z_COLUMN)
    yield from cond_sql
    yield "TRUNCATE TABLE bot_guide_valid;\n"
    yield from valid_sql
    for source, guide, cid in valid_rows:
        yield "INSERT INTO bot_guide_valid (source,guide,cond_id) VALUES (%s,%s,%d);\n" % (
            sqlq(source), sqlq(guide), cid)
    # The instance-map key: which guide belongs to which instance map.
    for row in (dungeon_guides or {}).values():
        yield (
            "INSERT INTO bot_dungeon_guide (instance_map,source,guide,map_name,ui_maps,floors,"
            "faction,level_min,level_max,boss_count) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
            "ON DUPLICATE KEY UPDATE map_name=VALUES(map_name), ui_maps=VALUES(ui_maps), "
            "floors=VALUES(floors), faction=VALUES(faction), level_min=VALUES(level_min), "
            "level_max=VALUES(level_max), boss_count=VALUES(boss_count);\n"
            % (
                sqlq(row["instance_map"]), sqlq(row["source"]), sqlq(row["guide"]),
                sqlq(row["map_name"]), sqlq(row["ui_maps"]), sqlq(row["floors"]),
                sqlq(row["faction"]), sqlq(row["level_min"]), sqlq(row["level_max"]),
                sqlq(row["boss_count"]),
            )
        )
    # Roadmap item 49: the instance route skeleton, one waypoint list per
    # instance map - the map's entrance anchor, the guide's own positioned
    # steps and each boss it names at that boss's spawn on the map.
    for mp, ordinal, x, y, z, radius, label, source in route_rows:
        yield (
            "INSERT INTO bot_instance_route (instance_map,ordinal,world_x,world_y,world_z,"
            "arrive_radius,label,source) VALUES (%s,%s,%s,%s,%s,%s,%s,%s);\n"
            % (sqlq(mp), sqlq(ordinal), sqlq(x), sqlq(y), "NULL" if z is None else sqlq(z), sqlq(radius),
               sqlq(label), sqlq(source))
        )
    # Item 250: the class each guide is locked to, if any (the rule at the top of this module).
    for guide, cls, marker in starter_class_rows(class_rows):
        yield (
            "INSERT INTO bot_guide_class (guide, class, source) VALUES (%s,%d,%s);\n"
            % (sqlq(guide), cls, sqlq(marker))
        )
    yield from next_sql_lines(records)
    # Item 505 D3: the starter guides' selection rows (the compiler owns every row under the prefix); they name
    # Zygor guides, so a compile with none of them writes none.
    if not records or any(r["source"] == "zygor" for r in records):
        yield from starter_sql_lines()
    # The RestedXP selection rows (the compiler owns every `source = 'rxp'` row).
    if any(r["source"] == "rxp" for r in records):
        yield from rxp_map_sql_lines(records)


def points_sql_lines(records):
    """Item 796: `routes_points.sql` - the TRUNCATE and one `bot_guide_step_point` INSERT per hunt point.

    Kept out of routes.sql so an import against a DB without the table keeps working. `step_id` is the
    row's `bot_guide_step.id`, its index in `records` (`step_insert_sql`).
    """
    yield "-- generated by tools/guide-compiler/compile_guides.py\n"
    yield "DELETE FROM bot_guide_step_point WHERE step_id < %d;\n" % NATIVE_STEP_ID_BASE
    for i, r in enumerate(records):
        for p in r.get("hunt_points") or ():
            yield ("INSERT INTO bot_guide_step_point (step_id,idx,map_id,x,y,z,source) VALUES (%d,%d,%d,%s,%s,%s,%s);\n"
                   % (i, p["idx"], p["map_id"], sqlq(p["x"]), sqlq(p["y"]), sqlq(p["z"]), sqlq(p["source"])))


def paths_sql_lines(records):
    """Item 1162: `routes_paths.sql` - the TRUNCATE and one `bot_guide_step_path` INSERT per Zygor `path`
    waypoint of a dungeon step, in walk order. Kept out of routes.sql like the hunt points: the import runs
    it only where the table exists. `step_id` is the row's `bot_guide_step.id`, its index in `records`."""
    yield "-- generated by tools/guide-compiler/compile_guides.py\n"
    yield "DELETE FROM bot_guide_step_path WHERE step_id < %d;\n" % NATIVE_STEP_ID_BASE
    for i, r in enumerate(records):
        for idx, p in enumerate(r.get("path_points") or ()):
            yield ("INSERT INTO bot_guide_step_path (step_id,idx,map_id,x,y,loc_uimap) VALUES (%d,%d,%d,%s,%s,%s);\n"
                   % (i, idx, p["map_id"], sqlq(round(p["x"], 4)), sqlq(round(p["y"], 4)), sqlq(p.get("loc_uimap"))))


def step_insert_sql(i, r, npc_ids_column=None, pet_action_column=None, gossip_option_column=None,
                    item_count_column=None, gossip_text_column=None, world_z_column=None):
    """One `bot_guide_step` INSERT.

    A leveling row (no `instance_map`) also carries item 505's resolved place - `map_id`,
    `area_id`, `loc_source` beside the existing `floor`/`world_x`/`world_y`. A dungeon row keeps the
    statement it always had, byte for byte: its place is `instance_map` + `floor` + `world_x/y`.
    """
    coords = r.get("coords") or {}
    cols = ("id,source,guide,faction,level_min,level_max,"
            "step_order,action,quest_id,objective_index,item_id,gameobject_id,npc_id,npc_name,"
            "coord_frame,coord_map,x,y,no_walk,force_walk,in_vehicle,"
            "instance_map,floor,world_x,world_y,arrive_radius,role,tip,outcome_id,guide_text")
    fmt = ("%d,%s,%s,%s,%s,%s,%d,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%d,%d,%d,"
           "%s,%s,%s,%s,%s,%s,%s,%s,%s")
    vals = (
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
        1 if r.get("force_walk") else 0,
        1 if r.get("in_vehicle") else 0,
        # The dungeon half (roadmap item 49's guide slice). A leveling step's world
        # position is item 505's (`locate_records`), in the same two columns.
        sqlq(r.get("instance_map")), sqlq(r.get("floor")),
        sqlq(r.get("world_x")), sqlq(r.get("world_y")),
        sqlq(r.get("arrive_radius")), sqlq(r.get("role")),
        sqlq(r.get("tip")), sqlq(r.get("outcome_id")),
        # The guide's own words on the row, directives stripped:
        # what the run's chat voice can say to the party.
        sqlq(r.get("guide_text")),
    )
    if r.get("instance_map") is not None:
        # Item 1162: a dungeon row carries its place (`map_id`, `loc_uimap`, `loc_source`: the floor the
        # `world_x/y` point is on, so the runtime's `HasCoordinate()` holds) and its `only_cond`. Its other
        # leveling-only columns (area, travel options, completion, events, spell, counts) are not used by a
        # dungeon run and stay at their defaults.
        cols += ",map_id,loc_source,loc_uimap,only_cond"
        fmt += ",%s,%s,%s,%s"
        vals += (sqlq(r.get("map_id")), sqlq(r.get("loc_source")), sqlq(r.get("loc_uimap")),
                 sqlq(r.get("only_cond")))
    if r.get("instance_map") is None:
        # Item 746: the step's resolved UiMap (the router's destination UiMap) and its travel options.
        # Item 777: `ding_level` - the level a `ding` step grinds to (NULL on every other row).
        # Item 484: `respawn_s` - the bound target's respawn; `bound` - the row acts for its step's `|q`
        # objectives, so the controller runs it until its complete_cond holds.
        cols += (",map_id,area_id,loc_source,sticky,loc_uimap,notravel,travelcfg,only_cond,complete_cond,future,"
                 "ding_level,respawn_s,bound,sticky_orders,"
                 "event_trigger,event_trigger_id,event_hold_ms,event_hold_src,event_end,event_ref,spell_id")
        fmt += ",%s,%s,%s,%d,%s,%d,%s,%s,%s,%d,%s,%s,%d,%s,%s,%s,%s,%s,%s,%s,%s"
        vals += (sqlq(r.get("map_id")), sqlq(r.get("area_id")), sqlq(r.get("loc_source")),
                 1 if r.get("sticky") else 0, sqlq(r.get("loc_uimap")),
                 1 if r.get("notravel") else 0, sqlq(r.get("travelcfg")),
                 sqlq(r.get("only_cond")), sqlq(r.get("complete_cond")), 1 if r.get("future") else 0,
                 sqlq(r.get("ding_level")), sqlq(r.get("respawn_s")), 1 if r.get("bound") else 0,
                 sqlq(r.get("sticky_orders"))) + tuple(sqlq(v) for v in event_sql_fields(r)) + (sqlq(r.get("spell_id")),)
    if npc_ids_column and r.get("instance_map") is None:
        cols += ",npc_ids"
        fmt += ",%s"
        vals += (sqlq(npc_ids_sql(r)),)
    if pet_action_column and r.get("instance_map") is None:
        cols += ",pet_action"
        fmt += ",%s"
        vals += (sqlq(r.get("pet_action")),)
    if gossip_option_column and r.get("instance_map") is None:
        cols += ",gossip_option_id"
        fmt += ",%s"
        vals += (sqlq(r.get("gossip_option_id")),)
    if gossip_text_column and r.get("instance_map") is None:
        cols += ",gossip_option_text"
        fmt += ",%s"
        vals += (sqlq(r.get("gossip_option_text")),)
    if item_count_column and r.get("instance_map") is None:
        cols += ",item_count"
        fmt += ",%s"
        vals += (sqlq(r.get("item_count")),)
    if world_z_column and r.get("instance_map") is None:
        cols += ",world_z"
        fmt += ",%s"
        vals += (sqlq(r.get("world_z")),)
    return "INSERT INTO bot_guide_step (%s) VALUES (%s);\n" % (cols, fmt % vals)


def sqlq(v):
    """A `bot_guide_step` column: the shared literal, with a number kept bare."""
    return sql_literal(v, numeric=(int, float))


if __name__ == "__main__":
    main()
