"""The `wowdb2` command line: client-data questions with no throwaway reader.

    wowdb2 tables                                  layouts this tool knows
    wowdb2 fields ItemEffect                       every field, its type and source
    wowdb2 get ItemEffect --id 70123               one row
    wowdb2 find SpellEffect --where Effect=150     rows matching a field value
    wowdb2 item 1357                               name/quality/class + effect spells
    wowdb2 check                                   validate layouts against the files

Data path: data/dbc/enUS by default, `--dbc DIR` or $WOWDB2_DATA_DIR otherwise.
See dev-tools/wowdb2/README.md; this repository owns the tool.
"""

import argparse
import json
import os
import sys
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


def _load(table, args):
    try:
        return DB2.open(table, directory=args.dbc)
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
                db2 = DB2.open(table, directory=args.dbc)
            except DB2Error as error:
                entry["error"] = str(error)
            else:
                entry["rows"] = len(db2.records)
                entry["ids"] = len(db2.by_id)
                entry["sparse"] = db2.file.sparse
                if db2.file.records_without_id:
                    entry["rows_without_id"] = db2.file.records_without_id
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
    db2 = _load(args.table, args)
    layout = db2.layout
    print("%s: %d fields, %d rows (%s layout), layout hash 0x%08X, file data id %d"
          % (db2.table_name, layout.field_count, len(db2.records),
             "sparse" if db2.file.sparse else "regular", layout.layout_hash,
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
        if db2.file.sparse:
            storage = "n/a (sparse)"
        elif isinstance(index, int) and index < len(db2.file.columns):
            storage = COMPRESSION_NAMES.get(db2.file.columns[index].compression, "?")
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
                         % (db2.table_name, args.id, len(db2.copies), len(db2.records)))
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
            db2 = DB2.open(table, directory=args.dbc)
        except DB2Error as error:
            failures += 1
            print("%-20s FAIL %s" % (table, error))
            continue
        lines = ["%d rows" % len(db2.records)]
        if db2.file.sparse:
            lines.append("sparse")
        if db2.file.records_without_id:
            lines.append("%d encrypted-section row(s) absent" % db2.file.records_without_id)
        if db2.layout.parent_name:
            lines.append("parent %s" % db2.layout.parent_name)
        print("%-20s ok   %s" % (table, ", ".join(lines)))
    return 1 if failures else 0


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

    quest = add_sub("quest", help="which client data starts a quest")
    quest.add_argument("id", type=lambda text: int(text, 0))

    add_sub("check", help="validate every layout against its file")

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 2
    handlers = {"tables": cmd_tables, "fields": cmd_fields, "get": cmd_get, "find": cmd_find,
                "item": cmd_item, "quest": cmd_quest, "check": cmd_check}
    try:
        return handlers[args.command](args)
    except DB2Error as error:
        sys.stderr.write("error: %s\n" % error)
        return 1
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    sys.exit(main())
