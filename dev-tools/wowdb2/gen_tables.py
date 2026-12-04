#!/usr/bin/env python3
"""Regenerate wowdb2/tables.py from TrinityCore's own DB2 metadata.

The layouts the reader decodes with are *not* hand-maintained: they are
transcribed from the two headers the core itself loads DB2 files with, so the
C++ metadata stays the single source of truth:

  trinitycore/src/server/game/DataStores/DB2Metadata.h    field types, array
                                                         sizes, signedness,
                                                         IndexField /
                                                         ParentIndexField,
                                                         FileFieldCount,
                                                         LayoutHash, FileDataId
  trinitycore/src/server/game/DataStores/DB2LoadInfo.h    the field *names*
                                                         (DB2FieldMeta::Name)

`wowdb2/tables.py` is the generated output and is committed, so the package has
no build step and no dependency on a TrinityCore checkout at runtime.  The
runtime *drift check* is separate and lives in the reader: `open_table()` fails
when a file's header field count no longer matches the declared layout (exactly
the check DB2FileLoader::LoadHeaders performs), and the test suite runs it for
every supported table.

Usage:
    gen_tables.py [--metadata DB2Metadata.h] [--loadinfo DB2LoadInfo.h] [--out FILE]

Owner: this repository (see dev-tools/wowdb2/README.md).  Extend this tool
rather than adding another DB2 reader.
"""

import argparse
import os
import re
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
# WOWDB2_DATASTORES_DIR points at a directory holding the three files (a worktree has no
# trinitycore/ checkout; extract them with `git -C trinitycore show bots:<path>`)
DATASTORES_DIR = os.environ.get("WOWDB2_DATASTORES_DIR") or os.path.join(
    REPO, "trinitycore", "src", "server", "game", "DataStores")
DEFAULT_METADATA = os.path.join(DATASTORES_DIR, "DB2Metadata.h")
DEFAULT_LOADINFO = os.path.join(DATASTORES_DIR, "DB2LoadInfo.h")
DEFAULT_STORES = os.path.join(DATASTORES_DIR, "DB2Stores.cpp")
DEFAULT_OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wowdb2", "tables.py")
DEFAULT_DATA_DIR = os.environ.get("WOWDB2_DATA_DIR") or os.path.join(REPO, "data", "dbc", "enUS")

# Which tables to ship is discovered from the core, not listed here: the store
# declarations in DB2Stores.cpp are the only place where a *file name* is tied
# to its metadata pair, and the two do not always share a spelling
# (`LFGDungeons.db2` is described by `LfgDungeonsLoadInfo` / `LfgDungeonsMeta`,
# `Achievement_Category.db2` by `AchievementCategoryLoadInfo`).  Keying on the
# file name alone silently dropped every such table.
STORE_RE = re.compile(r'"([A-Za-z0-9_]+)\.db2"\s*,\s*&(\w+)::Instance')

# Files that exist in the client data but that this fork does not load through a
# store declaration, so discovery cannot find them:
#   Spell                    - has metadata but no DB2LoadInfo (columns are positional)
#   AssistedCombat[_Step]    - read by the rotation compiler, not by the core
# Their layout is still transcribed from <Name>Meta; Spell's columns have no
# names anywhere in this fork, so they are positional `FieldN`.
EXTRA_FILES = ["Spell", "AssistedCombat", "AssistedCombatStep",
               "JournalInstanceEntrance", "JournalInstanceQueueLoc", "AreaPOI",
               "JournalSectionXDifficulty"]

FIELD_RE = re.compile(
    r"\{\s*\.Type\s*=\s*(FT_\w+)\s*,\s*\.ArraySize\s*=\s*(\d+)\s*,\s*\.IsSigned\s*=\s*(true|false)\s*\}")
NAMED_FIELD_RE = re.compile(
    r"\{\s*\.IsSigned\s*=\s*(true|false)\s*,\s*\.Type\s*=\s*(FT_\w+)\s*,\s*\.Name\s*=\s*\"(\w+)\"\s*\}")
INSTANCE_RE = re.compile(r"\.FileDataId\s*=\s*(\d+)\s*,.*?\.IndexField\s*=\s*(-?\d+)\s*,"
                         r".*?\.ParentIndexField\s*=\s*(-?\d+)\s*,.*?\.FieldCount\s*=\s*(\d+)\s*,"
                         r".*?\.FileFieldCount\s*=\s*(\d+)\s*,.*?\.LayoutHash\s*=\s*(0x[0-9A-Fa-f]+)\s*,",
                         re.S)


def struct_block(text, struct_name):
    """The body of `struct <struct_name> { ... };` (None when absent)."""
    match = re.search(r"struct\s+%s\s*\n?\{" % re.escape(struct_name), text)
    if not match:
        return None
    start = text.index("{", match.end() - 1)
    depth = 0
    for index in range(start, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1:index]
    raise ValueError("unbalanced braces in struct %s" % struct_name)


def parse_meta(text, meta_name):
    body = struct_block(text, meta_name)
    if body is None:
        raise ValueError("struct %s not found" % meta_name)
    fields = [(name, int(array), signed == "true") for name, array, signed in FIELD_RE.findall(body)]
    instance = INSTANCE_RE.search(body)
    if instance is None:
        raise ValueError("Instance of %s not found" % meta_name)
    data_id, index_field, parent_field, field_count, file_field_count, layout_hash = instance.groups()
    meta = {
        "fields": fields,
        "file_data_id": int(data_id),
        "index_field": int(index_field),
        "parent_index_field": int(parent_field),
        "field_count": int(field_count),
        "file_field_count": int(file_field_count),
        "layout_hash": int(layout_hash, 16),
    }
    if len(fields) != meta["field_count"]:
        raise ValueError("%s: %d field entries, FieldCount %d" % (meta_name, len(fields), meta["field_count"]))
    return meta


def parse_loadinfo(text, loadinfo_name):
    body = struct_block(text, loadinfo_name)
    if body is None:
        raise ValueError("struct %s not found" % loadinfo_name)
    names = [(name, signed == "true") for signed, _type, name in NAMED_FIELD_RE.findall(body)]
    meta_match = re.search(r"&(\w+Meta)::Instance", body)
    if meta_match is None:
        raise ValueError("%s does not reference a Meta instance" % loadinfo_name)
    return names, meta_match.group(1)


def positional_names(meta):
    """Fallback names for a table the core's metadata carries no DB2LoadInfo for.

    Only used for tables with a DB2Meta but no DB2LoadInfo (Spell.db2 in this
    fork): the core has no name for those columns anywhere, so the reader tells
    the truth and calls them Field1..FieldN in structure order.
    """
    names = []
    if meta["index_field"] == -1:
        names.append(("ID", False))
    flat = 1 if meta["index_field"] == -1 else 0
    index_position = None if meta["index_field"] == -1 else sum(
        array_size for _type, array_size, _signed in meta["fields"][:meta["index_field"]])
    for _type, array_size, signed in meta["fields"]:
        for _element in range(array_size):
            if flat == index_position:
                names.append(("ID", False))
            else:
                names.append(("Field%d" % (flat + 1), signed))
            flat += 1
    return names


def resolve_names(table, meta, flat_names):
    """Name every logical field of the layout, in the core's structure order.

    `DB2LoadInfo::Fields` is the *flat* name list (array elements get numbered
    names, e.g. `SocketType1`..`SocketType3`) in structure order, including the
    row id.  `DB2Meta::Fields` is the logical list: one entry per field, with
    `ArraySize` covering the numbering, and it *omits* the row id when
    `IndexField == -1` (the loader then prepends the id, read from the file's id
    table).  Walking both together gives every file field its name.
    """
    names = list(flat_names)
    # the flat list has one entry per *array element* (numbered names), plus the row id
    expect = sum(array_size for _type, array_size, _signed in meta["fields"]) + (0 if meta["index_field"] != -1 else 1)
    if len(names) != expect:
        raise ValueError("%s: %d names in DB2LoadInfo, layout expects %d" % (table, len(names), expect))
    index_name = None
    fields = []
    cursor = 0
    if meta["index_field"] == -1:
        index_name = names[cursor][0]
        cursor += 1
    for position, (ftype, array_size, signed) in enumerate(meta["fields"]):
        base = names[cursor][0]
        cursor += array_size
        if position == meta["index_field"]:
            index_name = base
        # array elements are numbered in the flat list; keep the per-element names
        element_names = tuple(names[cursor - array_size + z][0] for z in range(array_size))
        if array_size > 1:
            base = element_names[0]
        fields.append({
            "name": base,
            "type": ftype,
            "array_size": array_size,
            "signed": signed,
            "elements": element_names,
        })
    if index_name is None:
        raise ValueError("%s: no index field resolved" % table)
    parent_name = None
    if meta["parent_index_field"] != -1:
        parent_name = fields[meta["parent_index_field"]]["name"]
    return index_name, parent_name, fields


def render(tables, metadata_path, loadinfo_path, stores_path):
    lines = [
        '"""Per-table DB2 layouts, transcribed from TrinityCore\'s own metadata.',
        "",
        "GENERATED FILE - do not edit by hand.  Run `python3 dev-tools/wowdb2/gen_tables.py`",
        "to regenerate it from:",
        "",
        # fixed text, not the --metadata paths: the output must not depend on where
        # the headers were read from (a worktree has no trinitycore/ checkout)
        "    trinitycore/src/server/game/DataStores/DB2Metadata.h",
        "    trinitycore/src/server/game/DataStores/DB2LoadInfo.h",
        "    trinitycore/src/server/game/DataStores/DB2Stores.cpp     (which file uses which metadata)",
        "",
        "`Field` mirrors DB2MetaField (type, ArraySize, IsSigned) and the matching",
        "DB2FieldMeta name; `Table` mirrors the DB2Meta Instance (IndexField,",
        "ParentIndexField, FieldCount, FileFieldCount, LayoutHash, FileDataId).  The",
        "reader validates every file against these values before decoding a record.",
        '"""',
        "",
        "from collections import namedtuple",
        "",
        "__all__ = [\"Field\", \"Table\", \"TABLES\"]",
        "",
        "# type:   the DB2FieldMeta::Type enum name, without the FT_ prefix",
        "# signed: DB2MetaField::IsSigned (and DB2FileLoadInfo's sign validation)",
        "# in_file: False for fields the file does not store: the row id read from the",
        "#          id table (index_field == -1) and a parent id read from the parent",
        "#          lookup table (parent_index_field >= file_field_count)",
        "Field = namedtuple(\"Field\", \"index name type array_size signed in_file elements\")",
        "Table = namedtuple(\"Table\", \"name file_data_id index_field index_name parent_index_field \"",
        "                   \"parent_name field_count file_field_count layout_hash fields names_from \"",
        "                   \"loadinfo\")",
        "",
        "TABLES = {",
    ]
    for table in sorted(tables):
        entry = tables[table]
        meta = entry["meta"]
        lines.append('    "%s": Table(' % table)
        lines.append('        name="%s",' % table)
        lines.append("        file_data_id=%d," % meta["file_data_id"])
        lines.append("        index_field=%d," % meta["index_field"])
        lines.append('        index_name="%s",' % entry["index_name"])
        lines.append("        parent_index_field=%d," % meta["parent_index_field"])
        lines.append('        parent_name=%s,' % ('"%s"' % entry["parent_name"] if entry["parent_name"] else "None"))
        lines.append("        field_count=%d," % meta["field_count"])
        lines.append("        file_field_count=%d," % meta["file_field_count"])
        lines.append("        layout_hash=0x%08X," % meta["layout_hash"])
        lines.append('        names_from="%s",' % entry["names_from"])
        lines.append('        loadinfo="%s",' % entry["loadinfo"])
        lines.append("        fields=(")
        for position, field in enumerate(entry["fields"]):
            in_file = position < meta["file_field_count"]
            elements = field["elements"]
            element_literal = ("(%s)" % ", ".join('"%s"' % name for name in elements)
                               if len(elements) > 1 else '("%s",)' % elements[0])
            lines.append('            Field(%d, "%s", "%s", %d, %s, %s, %s),' % (
                position, field["name"], field["type"].replace("FT_", ""), field["array_size"],
                field["signed"], in_file, element_literal))
        lines.append("        ),")
        lines.append("    ),")
    lines.append("}")
    lines.append("")
    lines.append("# Convenience: DB2 file name -> layout (the file's stem).")
    lines.append("BY_FILE = dict(TABLES)")
    lines.append("")
    return "\n".join(lines)


def discover_tables(store_text, data_dir, only=None):
    """The DB2 file stems to ship: every store the core declares whose file exists.

    Returns `{stem: loadinfo_name}`; the metadata name comes from the LoadInfo
    body itself, so file/metadata spelling differences are handled by the core's
    own declarations rather than by a name convention.
    """
    stores = {}
    for stem, loadinfo in STORE_RE.findall(store_text):
        stores.setdefault(stem, loadinfo)
    tables = {}
    for stem, loadinfo in sorted(stores.items()):
        if only and stem not in only:
            continue
        if not os.path.isfile(os.path.join(data_dir, stem + ".db2")):
            continue
        tables[stem] = loadinfo
    for stem in EXTRA_FILES:
        if only and stem not in only:
            continue
        if os.path.isfile(os.path.join(data_dir, stem + ".db2")):
            tables.setdefault(stem, None)
    return tables


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--metadata", default=DEFAULT_METADATA, help="DB2Metadata.h")
    parser.add_argument("--loadinfo", default=DEFAULT_LOADINFO, help="DB2LoadInfo.h")
    parser.add_argument("--stores", default=DEFAULT_STORES, help="DB2Stores.cpp (file -> metadata map)")
    parser.add_argument("--data", default=DEFAULT_DATA_DIR, help="DB2 directory (which files exist)")
    parser.add_argument("--only", default=None, help="comma-separated subset of table names")
    parser.add_argument("--out", default=DEFAULT_OUT, help="generated module (default: wowdb2/tables.py)")
    parser.add_argument("--check", action="store_true", help="fail when the output file is stale")
    args = parser.parse_args()

    metadata_text = open(args.metadata).read()
    loadinfo_text = open(args.loadinfo).read()
    store_text = open(args.stores).read()

    only = set(args.only.split(",")) if args.only else None
    discovered = discover_tables(store_text, args.data, only)

    tables = {}
    for table, loadinfo_name in sorted(discovered.items()):
        names_from = "DB2LoadInfo.h"
        flat_names = None
        if loadinfo_name is None:
            # not tied to a store: <Name>Meta by convention, positional names
            meta_name, names_from = table + "Meta", "positional"
        else:
            try:
                flat_names, meta_name = parse_loadinfo(loadinfo_text, loadinfo_name)
            except ValueError as error:
                raise ValueError("%s: %s" % (table, error))
            if meta_name is None:
                names_from = "positional"
        meta = parse_meta(metadata_text, meta_name)
        if flat_names is None:
            flat_names, names_from = positional_names(meta), "positional"
        index_name, parent_name, fields = resolve_names(table, meta, flat_names)
        tables[table] = {"meta": meta, "index_name": index_name, "parent_name": parent_name,
                         "fields": fields, "names_from": names_from,
                         "loadinfo": loadinfo_name or ""}

    rendered = render(tables, args.metadata, args.loadinfo, args.stores)
    if args.check:
        try:
            current = open(args.out).read()
        except OSError:
            print("error: %s does not exist" % args.out, file=sys.stderr)
            return 1
        if current != rendered:
            print("error: %s is stale; re-run gen_tables.py" % args.out, file=sys.stderr)
            return 1
        print("%s is up to date (%d tables)" % (args.out, len(tables)))
        return 0

    with open(args.out, "w") as handle:
        handle.write(rendered)
    print("wrote %s (%d tables: %s)" % (args.out, len(tables), ", ".join(sorted(tables))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
