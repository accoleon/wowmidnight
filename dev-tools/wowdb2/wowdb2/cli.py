"""The `wowdb2` command line: client-data questions with no throwaway reader.

    wowdb2 tables                                  layouts this tool knows
    wowdb2 fields ItemEffect                       every field, its type and source
    wowdb2 get ItemEffect --id 70123               one row
    wowdb2 find SpellEffect --where Effect=150     rows matching a field value
    wowdb2 item 1357                               name/quality/class + effect spells
    wowdb2 spell 1292034 [--encounter ID]          spell facts; a journal encounter's spells
    wowdb2 spell 1292034 [--encounter ID]          spell facts; a journal encounter's spells
    wowdb2 check                                   validate layouts against the files
    wowdb2 store fill [--jobs N]                   decode every table once into the store
    wowdb2 store prune [--days N]                  remove the store entries no call used

Data path: data/dbc/enUS by default, `--dbc DIR` or $WOWDB2_DATA_DIR otherwise.
See dev-tools/wowdb2/README.md; this repository owns the tool.
"""

import argparse
import json
import os
import re
import sys
import time
from collections import OrderedDict

from .db2 import DB2, conversation_line_next_id, data_dir, supported_tables
from .tables import TABLES
from .wdc5 import COMPRESSION_NAMES, DB2Error, DB2LayoutError, NONE

# The `item` summary: the question "what is this item" in one screen.
_ITEM_FIELDS = (
    ("ItemSparse", "Display"),
    ("ItemSparse", "Display1"),
    ("ItemSparse", "OverallQualityID"),
    ("ItemSparse", "ItemLevel"),
    ("ItemSparse", "RequiredLevel"),
    ("ItemSparse", "Stackable"),
    ("ItemSparse", "BuyPrice"),
    ("ItemSparse", "SellPrice"),
    ("ItemSparse", "StartQuestID"),
    ("ItemSparse", "BagFamily"),
    ("ItemSparse", "Material"),
    ("ItemSparse", "SheatheType"),
    ("ItemSparse", "Bonding"),
    ("ItemSparse", "InventoryType"),
    ("ItemSparse", "ContentTuningID"),
    ("ItemSparse", "ExpansionID"),
    ("Item", "ClassID"),
    ("Item", "SubclassID"),
    ("Item", "InventoryType"),
    ("Item", "IconFileDataID"),
    ("Item", "ItemGroupSoundsID"),
    ("Item", "ContentTuningID"),
    ("Item", "CraftingQualityID"),
)


def _cell(value):
    """One line per row: string values may embed newlines (LFGDungeons names do)."""
    if isinstance(value, str):
        return value.replace("\r", "\\r").replace("\n", "\\n")
    return value


def _display_row(table_name, row, row_id=None):
    """A row as printed by get/find: ConversationLine gets the rebuilt next id (the file keeps 16 bits)
    in NextConversationLineID and the raw value in NextConversationLineIDStored."""
    if table_name != "ConversationLine" or "NextConversationLineID" not in row:
        return row
    out = OrderedDict()
    for name, value in row.items():
        if name == "NextConversationLineID":
            out[name] = conversation_line_next_id({"ID": row["ID"] if row_id is None else row_id,
                                                   "NextConversationLineID": value})
            out["NextConversationLineIDStored"] = value
        else:
            out[name] = value
    return out


def _emit(value, as_json, stream):
    if as_json:
        json.dump(value, stream, indent=1, sort_keys=False)
        stream.write("\n")
    else:
        stream.write(value + "\n")


def _parse_value(field_type, text):
    if field_type in ("STRING", "STRING_NOT_LOCALIZED"):
        return text
    if field_type == "FLOAT":
        return float(text)
    try:
        return int(text, 0)
    except ValueError:
        raise SystemExit("error: %r is not a number (field type %s)" % (text, field_type))


def _where_terms(db2, terms):
    out = []
    for term in terms:
        if "=" not in term:
            raise SystemExit("error: --where expects Field=Value, got %r" % term)
        name, text = term.split("=", 1)
        if name not in db2.field_names:
            raise SystemExit("error: %s has no field %s; see `wowdb2 fields %s`"
                             % (db2.table_name, name, db2.table_name))
        field_type = "INT"
        for field in db2.layout.fields:
            if name in field.elements:
                field_type = field.type
                break
        out.append((name, _parse_value(field_type, text)))
    return out


def _load(table, args, request_fill=True):
    try:
        return DB2.open(table, directory=args.dbc, request_fill=request_fill)
    except (DB2Error, DB2LayoutError) as error:
        raise SystemExit("error: %s" % error)


def cmd_tables(args):
    rows = []
    for table in supported_tables():
        path = os.path.join(data_dir(args.dbc), table + ".db2")
        entry = OrderedDict([("table", table), ("fields", TABLES[table].field_count),
                             ("file", path), ("present", os.path.isfile(path))])
        if entry["present"]:
            try:
                db2 = DB2.open(table, directory=args.dbc, request_fill=False)
            except DB2Error as error:
                entry["error"] = str(error)
            else:
                entry["rows"] = len(db2)
                entry["ids"] = len(db2.by_id)
                entry["sparse"] = db2.sparse
                if db2.records_without_id:
                    entry["rows_without_id"] = db2.records_without_id
        rows.append(entry)
    if args.json:
        _emit(rows, True, sys.stdout)
        return 0
    for row in rows:
        if not row["present"]:
            print("%-20s %5d fields  file missing" % (row["table"], row["fields"]))
        elif "error" in row:
            print("%-20s %5d fields  ERROR %s" % (row["table"], row["fields"], row["error"]))
        else:
            print("%-20s %5d fields  %7d rows  %7d ids  %s"
                  % (row["table"], row["fields"], row.get("rows", -1), row.get("ids", -1),
                     "sparse" if row["sparse"] else "regular"))
    return 0


def cmd_fields(args):
    db2 = _load(args.table, args, request_fill=False)
    layout = db2.layout
    print("%s: %d fields, %d rows (%s layout), layout hash 0x%08X, file data id %d"
          % (db2.table_name, layout.field_count, len(db2),
             "sparse" if db2.sparse else "regular", layout.layout_hash,
             layout.file_data_id))
    if layout.names_from != "DB2LoadInfo.h":
        print("  note: this fork's DB2LoadInfo.h has no names for %s; names are positional"
              % db2.table_name)
    print("  %-4s %-30s %-7s %-6s %-15s %s" % ("idx", "name", "type", "array", "source", "storage"))
    rows = []
    if layout.index_field == -1:
        rows.append(("id table", layout.index_name, "INT", 1, "id table"))
    for field in layout.fields:
        if not field.in_file:
            source = "parent lookup" if field.index == layout.parent_index_field else "id table"
        elif field.index == layout.index_field:
            source = "file (row key)"
        else:
            source = "file"
        rows.append((field.index, field.name, field.type, field.array_size, source))
    for index, name, field_type, array_size, source in rows:
        if db2.sparse:
            storage = "n/a (sparse)"
        elif isinstance(index, int) and index < len(db2.compressions):
            storage = COMPRESSION_NAMES.get(db2.compressions[index], "?")
        else:
            storage = "-"
        print("  %-4s %-30s %-7s %-6d %-15s %s" % (index, name, field_type, array_size, source, storage))
    if layout.parent_name:
        print("  parent lookup supplies %s; row key is %s" % (layout.parent_name, layout.index_name))
    return 0


def cmd_get(args):
    db2 = _load(args.table, args)
    record = db2.id(args.id)
    if record is None:
        raise SystemExit("error: %s has no row with id %d (id table + %d record copies, %d rows)"
                         % (db2.table_name, args.id, len(db2.copies), len(db2)))
    out = OrderedDict()
    out[db2.layout.index_name] = record.id
    if record.parent_id is not None:
        out["_parent_id"] = record.parent_id
    out.update(record.values)
    out = _display_row(db2.table_name, out)
    if args.json:
        _emit(out, True, sys.stdout)
    else:
        for name, value in out.items():
            print("%-28s %s" % (name, _cell(value)))
    return 0


def cmd_find(args):
    db2 = _load(args.table, args)
    where = _where_terms(db2, args.where)
    matches = db2.find(**dict(where))
    shown = matches[:args.limit] if args.limit else matches
    if args.json:
        _emit([_display_row(db2.table_name, row.as_dict()) for row in shown], True, sys.stdout)
    else:
        # the summary goes to stderr so `find ... | wc -l` counts rows only
        print("%d match(es)" % len(matches), file=sys.stderr)
        for row in shown:
            parts = ["%s=%s" % (name, _cell(value))
                     for name, value in _display_row(db2.table_name, row.values, row.id).items()
                     if value not in (None, 0, "")]
            print("%s %s" % (row.id, " ".join(parts)))
    return 0


def cmd_item(args):
    sparse = _load("ItemSparse", args)
    item = _load("Item", args)
    row = sparse.id(args.id)
    base = item.id(args.id)
    if row is None and base is None:
        raise SystemExit("error: item %d is in neither Item.db2 nor ItemSparse.db2" % args.id)
    out = OrderedDict([("id", args.id)])
    for table, name in _ITEM_FIELDS:
        source = sparse if table == "ItemSparse" else item
        record = row if table == "ItemSparse" else base
        label = name if table == "ItemSparse" else "Item.%s" % name
        out[label] = record.get(name) if record is not None else None
    out["display_variants"] = [row.get("Display1"), row.get("Display2"), row.get("Display3"),
                               row.get("Description")] if row is not None else None
    # the item's "on use"/passive effects: ItemXItemEffect -> ItemEffect (SpellID)
    effects = []
    links = _load("ItemXItemEffect", args) if os.path.isfile(
        os.path.join(data_dir(args.dbc), "ItemXItemEffect.db2")) else None
    if links is not None:
        effect_ids = [link.get("ItemEffectID") for link in links.find(ItemID=args.id)]
        if effect_ids:
            effect_table = _load("ItemEffect", args)
            for effect_id in effect_ids:
                effect = effect_table.id(effect_id)
                if effect is None:
                    effects.append(OrderedDict([("ItemEffectID", effect_id), ("SpellID", None)]))
                    continue
                effects.append(OrderedDict([
                    ("ItemEffectID", effect_id),
                    ("SpellID", effect.get("SpellID")),
                    ("TriggerType", effect.get("TriggerType")),
                    ("Charges", effect.get("Charges")),
                ]))
    out["effects"] = effects
    if args.json:
        _emit(out, True, sys.stdout)
    else:
        for name, value in out.items():
            if name == "display_variants":
                value = [v for v in value if v]
            print("%-24s %s" % (name, _cell(value)))
    if row is None:
        print("note: no ItemSparse row (quality/name come from ItemSparse.db2)")
    return 0


_DIFFICULTY = {0: "any", 14: "normal", 15: "heroic", 16: "mythic", 17: "raid finder"}
_EFFECT_FIELDS = ("Effect", "EffectAura", "EffectAuraPeriod", "EffectBasePoints", "EffectTriggerSpell",
                  "GroupSizeBasePointsCoefficient", "EffectMiscValue1", "ImplicitTarget1", "ImplicitTarget2")
_CREATE_AREATRIGGER = 179   # SPELL_EFFECT_CREATE_AREATRIGGER: EffectMiscValue1 is the area trigger id


def _optional(table, args):
    path = os.path.join(data_dir(args.dbc), table + ".db2")
    return _load(table, args) if os.path.isfile(path) else None


def _by_id(table, row_id):
    if table is None or not row_id:
        return None
    return table.id(row_id)


def _spell_text(spell_table, text, depth=0):
    """`$@spelldescNNN` is a reference to another spell's description."""
    match = re.fullmatch(r"\$@spelldesc(\d+)", text or "")
    if match and depth < 3:
        other = spell_table.id(int(match.group(1)))
        if other is not None:
            return _spell_text(spell_table, other.get("Field3"), depth + 1) or text
    return text


def _spell_facts(spell_id, tables):
    names, spells = tables["SpellName"], tables["Spell"]
    name_row, spell = names.id(spell_id), spells.id(spell_id)
    out = OrderedDict([("id", spell_id), ("name", name_row.get("Name") if name_row is not None else None)])
    out["description"] = _spell_text(spells, spell.get("Field3")) if spell is not None else None
    out["aura_description"] = _spell_text(spells, spell.get("Field4")) if spell is not None else None
    misc = []
    for row in tables["SpellMisc"].find(SpellID=spell_id):
        cast = _by_id(tables["SpellCastTimes"], row.get("CastingTimeIndex"))
        duration = _by_id(tables["SpellDuration"], row.get("DurationIndex"))
        rng = _by_id(tables["SpellRange"], row.get("RangeIndex"))
        misc.append(OrderedDict([
            ("difficulty", _DIFFICULTY.get(row.get("DifficultyID"), row.get("DifficultyID"))),
            ("cast_ms", cast.get("Base") if cast is not None else 0),
            ("duration_ms", duration.get("Duration") if duration is not None else 0),
            ("range", rng.get("RangeMax1") if rng is not None else None),
            ("range_name", rng.get("DisplayName") if rng is not None else None),
            ("school_mask", row.get("SchoolMask"))]))
    out["misc"] = misc
    out["cooldowns"] = [OrderedDict([
        ("difficulty", _DIFFICULTY.get(row.get("DifficultyID"), row.get("DifficultyID"))),
        ("recovery_ms", row.get("RecoveryTime")), ("category_recovery_ms", row.get("CategoryRecoveryTime")),
        ("start_recovery_ms", row.get("StartRecoveryTime"))]) for row in tables["SpellCooldowns"].find(SpellID=spell_id)]
    effects, triggers = [], []
    rows = sorted(tables["SpellEffect"].find(SpellID=spell_id),
                  key=lambda row: (row.get("DifficultyID") or 0, row.get("EffectIndex") or 0))
    for row in rows:
        entry = OrderedDict([("index", row.get("EffectIndex")),
                             ("difficulty", _DIFFICULTY.get(row.get("DifficultyID"), row.get("DifficultyID")))])
        for field in _EFFECT_FIELDS:
            if row.get(field):
                entry[field] = row.get(field)
        radii = [_by_id(tables["SpellRadius"], row.get(key)) for key in ("EffectRadiusIndex1", "EffectRadiusIndex2")]
        radii = [radius.get("Radius") for radius in radii if radius is not None]
        if radii:
            entry["radius"] = radii
        effects.append(entry)
        if row.get("Effect") == _CREATE_AREATRIGGER and row.get("EffectMiscValue1"):
            triggers.append(row.get("EffectMiscValue1"))
    out["effects"] = effects
    out["area_trigger_ids"] = sorted(set(triggers))
    return out


def _print_spell(facts):
    print("== %d %s" % (facts["id"], facts["name"] or "?"))
    for key, label in (("description", "description"), ("aura_description", "aura")):
        if facts[key]:
            print("   %s: %s" % (label, _cell(facts[key])))
    for row in facts["misc"]:
        print("   cast [%s]: %s ms, duration %s ms, range %s%s, school %s"
              % (row["difficulty"], row["cast_ms"], row["duration_ms"], row["range"],
                 " (%s)" % row["range_name"] if row["range_name"] else "", row["school_mask"]))
    for row in facts["cooldowns"]:
        print("   cooldown [%s]: %s ms (category %s, global %s)"
              % (row["difficulty"], row["recovery_ms"], row["category_recovery_ms"], row["start_recovery_ms"]))
    for row in facts["effects"]:
        rest = " ".join("%s=%s" % (k, v) for k, v in row.items() if k not in ("index", "difficulty"))
        print("   effect %s [%s]: %s" % (row["index"], row["difficulty"], rest))
    if facts["area_trigger_ids"]:
        print("   area triggers: %s" % ", ".join(str(i) for i in facts["area_trigger_ids"]))


def cmd_spell(args):
    if not args.ids and args.encounter is None:
        raise SystemExit("error: give spell ids and/or --encounter JOURNAL_ENCOUNTER_ID")
    tables = {name: _load(name, args) for name in ("Spell", "SpellName", "SpellMisc", "SpellCooldowns",
                                                   "SpellEffect", "SpellCastTimes", "SpellDuration",
                                                   "SpellRange", "SpellRadius")}
    sections, ids = [], list(args.ids)
    if args.encounter is not None:
        journal = _load("JournalEncounter", args)
        if journal.id(args.encounter) is None:
            raise SystemExit("error: JournalEncounter has no row %d" % args.encounter)
        for row in _load("JournalEncounterSection", args).find(JournalEncounterID=args.encounter):
            if row.get("SpellID"):
                sections.append(OrderedDict([("section", row.id), ("title", row.get("Title")),
                                             ("spell", row.get("SpellID"))]))
        sections.sort(key=lambda entry: entry["section"])
        ids += [entry["spell"] for entry in sections if entry["spell"] not in ids]
    spells = [_spell_facts(spell_id, tables) for spell_id in ids]
    titles = {}
    for entry in sections:
        label = "%s (section %d)" % (entry["title"], entry["section"])
        titles.setdefault(entry["spell"], []).append(label)
    for facts in spells:
        facts["sections"] = titles.get(facts["id"], [])
    if args.json:
        _emit(OrderedDict([("encounter", args.encounter), ("sections", sections), ("spells", spells)]),
              True, sys.stdout)
        return 0
    for facts in spells:
        _print_spell(facts)
        if facts["sections"]:
            print("   journal section: %s" % "; ".join(_cell(t) for t in facts["sections"]))
    return 0


def cmd_quest(args):
    """Which client data starts a quest: item StartQuestID and quest-start spells.

    This is the question that motivated the tool ("which item starts quest
    26353"), answered from the client files instead of from a comment in a SQL
    file.  Two independent mechanisms are reported:

    * `ItemSparse.StartQuestID` - the "use this item to start the quest" link;
    * `SpellEffect` rows with `Effect = 150` (SPELL_EFFECT_QUEST_START) whose
      `EffectMiscValue1` is the quest, then the `ItemEffect` rows that cast that
      spell and the items linking to them through `ItemXItemEffect`.
    """
    quest = args.id
    out = OrderedDict([("quest", quest)])
    sparse = _load("ItemSparse", args)
    items = []
    for row in sparse.find(StartQuestID=quest):
        items.append(OrderedDict([("item", row.id), ("name", row.get("Display")),
                                  ("via", "ItemSparse.StartQuestID")]))
    out["items_with_start_quest_id"] = items

    effects = _load("SpellEffect", args)
    spells = sorted({row.parent_id for row in effects.find(Effect=150, EffectMiscValue1=quest)
                     if row.parent_id})
    out["quest_start_spells"] = spells

    linked = []
    if spells:
        spell_set = set(spells)
        effect_table = _load("ItemEffect", args)
        effect_ids = {}
        for row in effect_table.records:
            spell = row.get("SpellID")
            if spell in spell_set:
                effect_ids[row.id] = spell
        if effect_ids:
            links = _load("ItemXItemEffect", args)
            for row in links.records:
                effect_id = row.get("ItemEffectID")
                if effect_id in effect_ids:
                    item_id = row.get("ItemID")
                    item = sparse.id(item_id) if item_id is not None else None
                    linked.append(OrderedDict([
                        ("item", item_id),
                        ("name", item.get("Display") if item is not None else None),
                        ("ItemEffectID", effect_id),
                        ("SpellID", effect_ids[effect_id]),
                    ]))
    out["items_casting_quest_start_spell"] = linked
    out["starters"] = items + linked

    if args.json:
        _emit(out, True, sys.stdout)
    else:
        print("quest %d client-data starters:" % quest)
        for item in items:
            print("  item %-8s %-40s %s" % (item["item"], item["name"] or "", item["via"]))
        for spell in spells:
            print("  spell %-8d SPELL_EFFECT_QUEST_START (Effect=150, EffectMiscValue1=%d)"
                  % (spell, quest))
        for item in linked:
            print("  item %-8s %-40s via ItemEffect %d -> spell %d"
                  % (item["item"], item["name"] or "", item["ItemEffectID"], item["SpellID"]))
        if not items and not spells:
            print("  none: no ItemSparse.StartQuestID and no SPELL_EFFECT_QUEST_START row")
    return 0


def cmd_check(args):
    """Validate every supported layout against its file (the drift check)."""
    failures = 0
    for table in supported_tables():
        path = os.path.join(data_dir(args.dbc), table + ".db2")
        if not os.path.isfile(path):
            print("%-20s SKIP (no %s)" % (table, path))
            continue
        try:
            db2 = DB2.open(table, directory=args.dbc, request_fill=False)
        except DB2Error as error:
            failures += 1
            print("%-20s FAIL %s" % (table, error))
            continue
        lines = ["%d rows" % len(db2)]
        if db2.sparse:
            lines.append("sparse")
        if db2.records_without_id:
            lines.append("%d encrypted-section row(s) absent" % db2.records_without_id)
        if db2.layout.parent_name:
            lines.append("parent %s" % db2.layout.parent_name)
        print("%-20s ok   %s" % (table, ", ".join(lines)))
    return 1 if failures else 0


def _fill_one(job):
    from . import store
    table, path = job
    start = time.perf_counter()
    try:
        outcome = store.fill(table, path)
    except (DB2Error, OSError, store.sqlite3.Error) as error:
        outcome = "FAIL %s" % error
    return table, outcome, time.perf_counter() - start


def cmd_store(args):
    """Fill or prune the store of decoded tables (store.py)."""
    from . import store
    if store.directory() is None:
        raise SystemExit("error: the store is off (WOWDB2_STORE, or no runtime root)")
    folder = os.path.abspath(data_dir(args.dbc))
    if args.action == "prune":
        print("%d unused entries removed" % store.prune(days=args.days))
        return 0
    unknown = [table for table in args.tables if table not in TABLES]
    if unknown:
        raise SystemExit("error: no layout for table %s" % ", ".join(unknown))
    if args.background:
        store.fill_in_background(args.tables, folder)
        return 0
    jobs = [(table, os.path.join(folder, table + ".db2")) for table in args.tables or supported_tables()]
    jobs = [job for job in jobs if os.path.isfile(job[1])]
    if not jobs:
        raise SystemExit("error: no DB2 file in %s" % folder)
    jobs.sort(key=lambda job: -os.path.getsize(job[1]))     # the largest first: they bound the total time
    start = time.perf_counter()
    counts = OrderedDict()
    from multiprocessing import Pool
    with Pool(min(args.jobs, len(jobs))) as pool:
        for table, outcome, seconds in pool.imap_unordered(_fill_one, jobs):
            kind = outcome.split(" ", 1)[0]
            counts[kind] = counts.get(kind, 0) + 1
            if kind == "FAIL":
                print("%-28s %s" % (table, outcome), file=sys.stderr)
            elif seconds > 5:
                print("%-28s %s in %.1f s" % (table, outcome, seconds))
    store.prune()
    print("%s: %s in %.1f s with %d processes" % (store.directory(), ", ".join("%d %s" % (count, kind)
          for kind, count in counts.items()), time.perf_counter() - start, min(args.jobs, len(jobs))))
    return 1 if "FAIL" in counts else 0


def _job_count(text):
    count = int(text)
    if not 1 <= count <= 8:
        raise argparse.ArgumentTypeError("1 to 8 processes")
    return count


def build_parser():
    parser = argparse.ArgumentParser(prog="wowdb2", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dbc", default=None,
                        help="DB2 directory (default: data/dbc/enUS or $WOWDB2_DATA_DIR)")
    parser.add_argument("--json", action="store_true", help="JSON output")
    sub = parser.add_subparsers(dest="command")

    def add_sub(name, **kwargs):
        """A subcommand that also accepts the global flags after its own name."""
        child = sub.add_parser(name, **kwargs)
        child.add_argument("--dbc", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
        child.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                           help="JSON output")
        return child

    add_sub("tables", help="list supported tables and their files")

    fields = add_sub("fields", help="the fields of a table, with types and storage")
    fields.add_argument("table")

    get = add_sub("get", help="one row by id")
    get.add_argument("table")
    get.add_argument("--id", type=lambda text: int(text, 0), required=True)

    find = add_sub("find", help="rows matching field values")
    find.add_argument("table")
    find.add_argument("--where", action="append", default=[],
                      metavar="FIELD=VALUE", help="repeatable; all terms must match")
    find.add_argument("--limit", type=int, default=0)

    item = add_sub("item", help="Item + ItemSparse summary for an item id")
    item.add_argument("id", type=lambda text: int(text, 0))

    spell = add_sub("spell", help="spell facts: text, cast, cooldown, duration, range, effects, area triggers")
    spell.add_argument("ids", nargs="*", type=lambda text: int(text, 0), metavar="ID")
    spell.add_argument("--encounter", type=lambda text: int(text, 0), metavar="JOURNAL_ENCOUNTER_ID",
                       help="also list the spells of this encounter's journal sections")

    quest = add_sub("quest", help="which client data starts a quest")
    quest.add_argument("id", type=lambda text: int(text, 0))

    add_sub("check", help="validate every layout against its file")

    stored = add_sub("store", help="fill or prune the store of decoded tables")
    actions = stored.add_subparsers(dest="action", required=True)
    fill = actions.add_parser("fill", help="decode every table (or TABLE...) that has no entry yet")
    fill.add_argument("tables", nargs="*", metavar="TABLE")
    fill.add_argument("--jobs", type=_job_count, default=8, metavar="N", help="processes, 1 to 8 (default 8)")
    fill.add_argument("--background", action="store_true", help=argparse.SUPPRESS)
    prune = actions.add_parser("prune", help="remove the entries no call used lately")
    prune.add_argument("--days", type=float, default=7, metavar="N", help="unused for N days (default 7)")

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 2
    handlers = {"tables": cmd_tables, "fields": cmd_fields, "get": cmd_get, "find": cmd_find,
                "item": cmd_item, "spell": cmd_spell, "quest": cmd_quest, "check": cmd_check,
                "store": cmd_store}
    try:
        return handlers[args.command](args)
    except DB2Error as error:
        sys.stderr.write("error: %s\n" % error)
        return 1
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    sys.exit(main())
