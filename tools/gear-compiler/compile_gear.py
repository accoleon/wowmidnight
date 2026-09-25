#!/usr/bin/env python3
"""Compile the ZygorGuidesViewer gear advisor into bot autogearing SQL.

The Zygor addon ships a per-class/spec gear advisor ("ItemScore" + "Upgrades"):

  Data-Retail/Item-Statweights.lua   stat weights, usable item types and the
                                     primary stat per class + ruleset
  Item-ItemScore.lua                 scoring: sum(stat * weight), armor/DPS
                                     fallback weight, armor-type level limits
  Item-Upgrades.lua                  the equip decision (slot, 2H/dual-wield,
                                     uniqueness, quest-item protection)

This tool reads *only* `Item-Statweights.lua` -- the scoring and equip rules are
re-implemented server-side with TrinityCore's own item APIs (see
docs/bot-autogearing.md). It resolves Zygor's ruleset index to a
`ChrSpecialization` id with the same WDC5 reader the rotation compiler uses
(index 1..4 -> the class's specializations in `OrderIndex` order, index 5 =
"before choosing spec" -> the synthetic pre-spec id `100000 + class`, which is
also the id `BotRotationMgr` uses for the class baseline rotation).

Emitted tables (characters DB, schema committed in
local_sql_fixes/characters/2026_09_25_03_characters_bot_gear.sql):

  bot_gear_ruleset(spec_id, class, spec_index, spec_name, primary_stat,
                   white_score_weight, enabled)
  bot_gear_stat_weight(spec_id, stat_key, weight)
  bot_gear_itemtype_weight(spec_id, item_key, weight)

The data is derived from licensed addon content and must not be committed
(build/ is git-ignored). Only this compiler, the schema and the key->core-data
map tables live in the repository.

Usage:
    compile_gear.py [--lua DIR] [--dbc DIR] [--out DIR] [--sql] [--json] [--check]

Defaults: --lua <repo>/client/_retail_/Interface/AddOns/ZygorGuidesViewer,
          --dbc <repo>/data/dbc/enUS, --out <repo>/build/gear
"""

import argparse
import json
import os
import re
import sys

# --- reuse the WDC5 (DB2) reader from the rotation compiler -------------------

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(os.path.dirname(_HERE))
sys.path.insert(0, os.path.join(_REPO, "tools", "rotation-compiler"))
from compile_rotations import DB2  # noqa: E402

# --- constants mirrored by local_sql_fixes/characters/..._bot_gear.sql --------

PRE_SPEC_SPEC_BASE = 100000

CLASS_IDS = {
    "WARRIOR": 1, "PALADIN": 2, "HUNTER": 3, "ROGUE": 4, "PRIEST": 5,
    "DEATHKNIGHT": 6, "SHAMAN": 7, "MAGE": 8, "WARLOCK": 9, "MONK": 10,
    "DRUID": 11, "DEMONHUNTER": 12, "EVOKER": 13,
}

PRIMARY_STATS = {"STRENGTH": 1, "AGILITY": 2, "INTELLECT": 3}

# Zygor stat keys the runtime knows how to feed from ItemTemplate.
STAT_KEYS = {
    "STRENGTH", "AGILITY", "INTELLECT", "STAMINA",
    "CRIT", "HASTE", "MASTERY", "VERSATILITY",
    "ATTACK_POWER", "SPELL_POWER", "LIFESTEAL",
    "ARMOR", "DAMAGE_PER_SECOND", "DAMAGE_PER_SECOND_OFFHAND",
    "EMPTY_SOCKET_DOMINATION", "EMPTY_SOCKET_PRISMATIC",
}

# Zygor item-type keys -> (ItemClass, ItemSubClass, InventoryType or 0=any).
# Mirrors bot_gear_itemtype_map in the committed schema.
ITEM_KEYS = {
    "CLOTH": (4, 1, 0), "LEATHER": (4, 2, 0), "MAIL": (4, 3, 0), "PLATE": (4, 4, 0),
    "SHIELD": (4, 6, 0), "MISCARM": (4, 0, 23),
    "AXE": (2, 0, 0), "TH_AXE": (2, 1, 0), "MACE": (2, 4, 0), "TH_MACE": (2, 5, 0),
    "SWORD": (2, 7, 0), "TH_SWORD": (2, 8, 0), "DAGGER": (2, 15, 0), "FIST": (2, 13, 0),
    "WARGLAIVE": (2, 9, 0), "TH_POLE": (2, 6, 0), "TH_STAFF": (2, 10, 0),
    "BOW": (2, 2, 0), "GUN": (2, 3, 0), "CROSSBOW": (2, 18, 0), "WAND": (2, 19, 0),
}

FLOAT_RE = re.compile(r"([A-Z][A-Z0-9_]*)\s*=\s*(-?[0-9]*\.?[0-9]+)")
CLASS_BLOCK_RE = re.compile(r'\["([A-Z]+)"\]\s*=\s*\{')
SPEC_BLOCK_RE = re.compile(r"\[(\d+)\]\s*=\s*\{")


def _match_brace(text, open_idx):
    """Index just past the '}' matching the '{' at open_idx."""
    depth = 0
    for i in range(open_idx, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return i + 1
    raise ValueError("unbalanced braces")


def parse_statweights(path):
    """Return {class_name: {ruleset_index: {itemtypes, stats, primary, name}}}."""
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()

    classes = {}
    for match in CLASS_BLOCK_RE.finditer(text):
        class_name = match.group(1)
        open_idx = text.index("{", match.end() - 1)
        end = _match_brace(text, open_idx)
        body = text[open_idx + 1:end - 1]

        rulesets = {}
        for spec_match in SPEC_BLOCK_RE.finditer(body):
            index = int(spec_match.group(1))
            spec_open = body.index("{", spec_match.end() - 1)
            spec_end = _match_brace(body, spec_open)
            spec_body = body[spec_open + 1:spec_end - 1]

            # trailing comment on the opening line carries the spec name
            line_end = body.find("\n", spec_match.start())
            name = ""
            if line_end != -1:
                comment = body[spec_match.end():line_end]
                name = comment.split("--", 1)[1].strip() if "--" in comment else ""

            rulesets[index] = {
                "name": name,
                "itemtypes": dict(FLOAT_RE.findall(
                    _section(spec_body, "itemtypes"))),
                "stats": dict(FLOAT_RE.findall(_section(spec_body, "stats"))),
                "primary": dict(FLOAT_RE.findall(_section(spec_body, "primary"))),
            }
        classes[class_name] = rulesets
    return classes


def _section(spec_body, key):
    """The brace body of `key={...}` inside a ruleset body ('' when absent)."""
    match = re.search(r"\b%s\s*=\s*\{" % key, spec_body)
    if not match:
        return ""
    open_idx = spec_body.index("{", match.end() - 1)
    return spec_body[open_idx + 1:_match_brace(spec_body, open_idx) - 1]


def spec_ids_by_class(dbc_dir):
    """{class_id: {ruleset_index: spec_id}} from ChrSpecialization.db2."""
    db2 = DB2(os.path.join(dbc_dir, "ChrSpecialization.db2"))
    result = {}
    for record in db2.records:
        spec_id = db2.record_id(record)
        class_id = db2.field(record, 4)
        order = db2.field(record, 5)
        if not class_id:
            continue
        if order == 4:  # the pre-spec "initial" specialization
            continue
        result.setdefault(class_id, {})[order + 1] = spec_id
    return result


def build_rulesets(classes, spec_ids):
    """Flatten the parsed Lua into emit-ready rows."""
    rulesets, stat_rows, item_rows, problems = {}, [], [], []

    for class_name, by_index in sorted(classes.items()):
        class_id = CLASS_IDS.get(class_name)
        if not class_id:
            problems.append("unknown class '%s'" % class_name)
            continue

        for index, ruleset in sorted(by_index.items()):
            if index == 5:
                spec_id = PRE_SPEC_SPEC_BASE + class_id
                name = "pre-spec"
            else:
                spec_id = spec_ids.get(class_id, {}).get(index)
                if not spec_id:
                    problems.append("%s ruleset %d has no specialization"
                                    % (class_name, index))
                    continue
                name = ruleset["name"].strip() or "spec %d" % index

            weights = {k: float(v) for k, v in ruleset["stats"].items()}
            unknown = sorted(set(weights) - STAT_KEYS)
            if unknown:
                problems.append("%s ruleset %d: unknown stat key(s) %s"
                                % (class_name, index, ", ".join(unknown)))

            positives = [v for v in weights.values() if v > 0]
            white = (min(positives) if positives else 1.0) * 0.1

            primary = 0
            for key, value in ruleset["primary"].items():
                if float(value) > 0:
                    primary = PRIMARY_STATS.get(key, 0)

            rulesets[spec_id] = {
                "spec_id": spec_id, "class": class_id, "spec_index": index,
                "spec_name": name[:32], "primary_stat": primary,
                "white_score_weight": white,
            }
            for key, weight in sorted(weights.items()):
                stat_rows.append((spec_id, key, weight))
            for key, weight in sorted(ruleset["itemtypes"].items()):
                if key not in ITEM_KEYS:
                    problems.append("%s ruleset %d: unknown item type '%s'"
                                    % (class_name, index, key))
                    continue
                item_rows.append((spec_id, key, float(weight)))

    return rulesets, stat_rows, item_rows, problems


def item_coverage(dbc_dir, item_rows):
    """How many client items each mapped item key actually matches.

    Item class/subclass/InventoryType live in Item.db2 (TrinityCore builds
    `ItemTemplate` from Item.db2 + ItemSparse.db2, not from the world DB), and
    the record to id mapping is the file's index table.
    """
    db2 = DB2(os.path.join(dbc_dir, "Item.db2"))
    counts = {}
    for index, record in enumerate(db2.records):
        key = (db2.field(record, 0), db2.field(record, 1))
        inventory = db2.field(record, 3)
        for item_key, (item_class, item_subclass, inventory_type) in ITEM_KEYS.items():
            if key != (item_class, item_subclass):
                continue
            if inventory_type and inventory != inventory_type:
                continue
            counts[item_key] = counts.get(item_key, 0) + 1
    return counts


def _f(value):
    return ("%.4f" % value).rstrip("0").rstrip(".") or "0"


def emit_sql(rulesets, stat_rows, item_rows, out_path):
    lines = [
        "-- Generated by tools/gear-compiler/compile_gear.py -- do not edit.",
        "-- Derived from ZygorGuidesViewer gear advisor data (licensed); this file",
        "-- is build output and must not be committed.",
        "TRUNCATE TABLE `bot_gear_ruleset`;",
        "TRUNCATE TABLE `bot_gear_stat_weight`;",
        "TRUNCATE TABLE `bot_gear_itemtype_weight`;",
    ]
    for spec_id in sorted(rulesets):
        r = rulesets[spec_id]
        lines.append(
            "INSERT INTO `bot_gear_ruleset` (`spec_id`, `class`, `spec_index`, "
            "`spec_name`, `primary_stat`, `white_score_weight`, `enabled`) "
            "VALUES (%d, %d, %d, '%s', %d, %s, 1);"
            % (spec_id, r["class"], r["spec_index"], r["spec_name"].replace("'", "''"),
               r["primary_stat"], _f(r["white_score_weight"])))
    for spec_id, key, weight in stat_rows:
        lines.append(
            "INSERT INTO `bot_gear_stat_weight` (`spec_id`, `stat_key`, `weight`) "
            "VALUES (%d, '%s', %s);" % (spec_id, key, _f(weight)))
    for spec_id, key, weight in item_rows:
        lines.append(
            "INSERT INTO `bot_gear_itemtype_weight` (`spec_id`, `item_key`, `weight`) "
            "VALUES (%d, '%s', %s);" % (spec_id, key, _f(weight)))
    lines.append("")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def emit_json(rulesets, stat_rows, item_rows, out_path):
    payload = {
        "rulesets": [rulesets[k] for k in sorted(rulesets)],
        "stat_weights": [{"spec_id": s, "stat_key": k, "weight": w}
                         for s, k, w in stat_rows],
        "itemtype_weights": [{"spec_id": s, "item_key": k, "weight": w}
                             for s, k, w in item_rows],
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lua", default=os.path.join(
        _REPO, "client", "_retail_", "Interface", "AddOns", "ZygorGuidesViewer",
        "Data-Retail"))
    parser.add_argument("--dbc", default=os.path.join(_REPO, "data", "dbc", "enUS"))
    parser.add_argument("--out", default=os.path.join(_REPO, "build", "gear"))
    parser.add_argument("--sql", action="store_true", help="write gear.sql")
    parser.add_argument("--json", action="store_true", help="write gear.json")
    parser.add_argument("--check", action="store_true", help="report only")
    parser.add_argument("--coverage", action="store_true",
                        help="report how many items each item key matches")
    args = parser.parse_args()

    statweights = os.path.join(args.lua, "Item-Statweights.lua")
    if not os.path.isfile(statweights):
        print("error: %s not found" % statweights, file=sys.stderr)
        return 2

    classes = parse_statweights(statweights)
    spec_ids = spec_ids_by_class(args.dbc)
    rulesets, stat_rows, item_rows, problems = build_rulesets(classes, spec_ids)

    print("classes: %d, rulesets: %d, stat rows: %d, item-type rows: %d"
          % (len(classes), len(rulesets), len(stat_rows), len(item_rows)))
    for problem in problems:
        print("  warning: %s" % problem)

    if args.coverage:
        coverage = item_coverage(args.dbc, item_rows)
        print("items matched per item key (Item.db2):")
        for key in sorted(coverage, key=coverage.get, reverse=True):
            print("  %-10s %6d" % (key, coverage[key]))
        missing = sorted(set(ITEM_KEYS) - set(coverage))
        if missing:
            print("  no items for: %s" % ", ".join(missing))

    if args.check:
        return 1 if problems else 0

    os.makedirs(args.out, exist_ok=True)
    if args.sql:
        emit_sql(rulesets, stat_rows, item_rows, os.path.join(args.out, "gear.sql"))
        print("wrote %s" % os.path.join(args.out, "gear.sql"))
    if args.json:
        emit_json(rulesets, stat_rows, item_rows, os.path.join(args.out, "gear.json"))
        print("wrote %s" % os.path.join(args.out, "gear.json"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
