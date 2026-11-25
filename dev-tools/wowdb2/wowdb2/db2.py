"""Table-aware DB2 access: rows, named fields, ids and the parent lookup.

`WDC5File` (wdc5.py) is the format; this module is what questions are asked of.
A `DB2` is one file opened with one layout from tables.py:

    db2 = wowdb2.open_table("ItemEffect")
    row = db2.by_id[70123]
    row["SpellID"]                    # named access (names from DB2LoadInfo.h)
    db2.field(row, 6)                 # positional access (file field index)
    db2.find(Effect=150)              # where-style search

Owner: this repository - see dev-tools/wowdb2/README.md.
"""

import os
from collections import OrderedDict

from .tables import TABLES
from .wdc5 import DB2Error, open_file

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
DEFAULT_DATA_DIR = os.path.join(REPO, "data", "dbc", "enUS")
_STRINGS = ("STRING", "STRING_NOT_LOCALIZED")


def data_dir(path=None):
    """The DB2 directory: explicit argument, $WOWDB2_DATA_DIR, then data/dbc/enUS."""
    return path or os.environ.get("WOWDB2_DATA_DIR") or DEFAULT_DATA_DIR


_FIELD_INDEX = {}


def field_index(table):
    """name (per array element) -> (field, array index) for a layout, cached."""
    index = _FIELD_INDEX.get(table.name)
    if index is None:
        index = {}
        for field in table.fields:
            for array_index, element in enumerate(field.elements):
                index.setdefault(element, (field, array_index))
        _FIELD_INDEX[table.name] = index
    return index


class Record(object):
    """One row.  Field values are decoded on demand and cached per field."""

    __slots__ = ("db2", "index", "_cache")

    def __init__(self, db2, index):
        self.db2 = db2
        self.index = index
        self._cache = None

    @property
    def id(self):
        """The row key: the index column or, for layouts without one, the id table."""
        return self.db2.file.record_id(self.index)

    @property
    def parent_id(self):
        """The parent lookup value (DB2FileLoader::FillParentLookup)."""
        return self.db2.file.parent_id(self.index)

    def _value(self, name):
        """Decode one named field (or array element) without touching the others."""
        cache = self._cache
        if cache is None:
            cache = self._cache = {}
        if name in cache:
            return cache[name]
        layout = self.db2.layout
        if name == layout.index_name:
            value = self.id
        else:
            found = field_index(layout).get(name)
            if found is None:
                raise KeyError("%s has no field %r; see `wowdb2 fields %s`"
                               % (self.db2.table_name, name, self.db2.table_name))
            field, array_index = found
            if not field.in_file:
                value = self.parent_id if field.index == layout.parent_index_field else None
            elif field.type in _STRINGS:
                value = self.db2.file.string(self.index, field.index, array_index)
            else:
                value = self.db2.file.value(self.index, field.index, array_index,
                                            field.type, field.signed)
        cache[name] = value
        return value

    @property
    def values(self):
        out = OrderedDict()
        for field in self.db2.layout.fields:
            if not field.in_file:
                continue
            if field.type in _STRINGS:
                for array_index, name in enumerate(field.elements):
                    out[name] = self._value(name)
            else:
                for name in field.elements:
                    out[name] = self._value(name)
        return out

    def field(self, index, array_index=0):
        """Positional access by file field index (see `wowdb2 fields <Table>`)."""
        return self.db2.field(self, index, array_index)

    def __getitem__(self, name):
        return self._value(name)

    def get(self, name, default=None):
        try:
            return self._value(name)
        except KeyError:
            return default

    def as_dict(self):
        out = OrderedDict()
        out[self.db2.layout.index_name] = self.id
        out.update(self.values)
        return out

    def __repr__(self):
        return "<%s id=%s>" % (self.db2.table_name, self.id)


class CopiedRecord(Record):
    """A row the record-copy table adds: the source row under another id."""

    __slots__ = ("_copy_id", "_copy_values")

    def __init__(self, source, copy_id, values):
        super(CopiedRecord, self).__init__(source.db2, source.index)
        self._copy_id = copy_id
        self._copy_values = values

    @property
    def id(self):
        return self._copy_id

    def _value(self, name):
        return self._copy_values.get(name)


class DB2(object):
    """A DB2 file opened with its declared layout.

    `records` are the rows the *server* would see: rows inside an encrypted
    section are absent, and every row keeps its `.index` in file order (which is
    what the id table and the parent lookup are keyed by).  `by_id` additionally
    resolves the rows the record-copy table adds - those are reachable by id but
    are not part of `records`, exactly as in DB2Storage.
    """

    def __init__(self, path, table=None, layout=None, skip_encrypted=True):
        if layout is None and table is not None:
            layout = TABLES.get(table)
            if layout is None:
                raise DB2Error("no layout for table %r" % table)
        self.file = open_file(path, table=table, layout=layout, skip_encrypted=skip_encrypted)
        self.path = path
        self.layout = self.file.layout
        self.table_name = self.layout.name
        self.header = self.file.header
        self._records = [Record(self, index) for index in self.file.iter_records()]
        self._by_id = {}
        self._copies = []
        for record in self._records:
            self._by_id.setdefault(record.id, record)
        for new_id, source_id in self.file.copies:
            copy = self._copy(new_id, source_id)
            if copy is not None:
                self._copies.append((new_id, source_id))
                self._by_id.setdefault(new_id, copy)

    # -- construction helpers ---------------------------------------------

    @classmethod
    def open(cls, table, directory=None, skip_encrypted=True):
        """Open `<directory>/<table>.db2` (directory defaults to data/dbc/enUS)."""
        path = os.path.join(data_dir(directory), table + ".db2")
        if not os.path.isfile(path):
            raise DB2Error("%s not found" % path)
        return cls(path, table=table, skip_encrypted=skip_encrypted)

    def _copy(self, new_id, source_id):
        """Mirror DB2FileLoader::AutoProduceRecordCopies.

        The copy table's entries are *ids*: the new row is a byte copy of the row
        `source_id` under the id `new_id`, and the guard is against the index
        table size (`MaxId + 1`), the value DB2Store passes in.
        """
        index_table_size = self.header["max_id"] + 1
        if not source_id or source_id >= index_table_size or new_id >= index_table_size:
            return None
        source = self._by_id.get(source_id)
        if source is None:
            return None
        layout = self.layout
        values = OrderedDict(source.values)
        if layout.index_field != -1 and layout.index_field < layout.file_field_count:
            values[layout.fields[layout.index_field].elements[0]] = new_id
        return CopiedRecord(source, new_id, values)

    # -- accessors ---------------------------------------------------------

    @property
    def records(self):
        return self._records

    @property
    def by_id(self):
        return self._by_id

    @property
    def parents(self):
        """record index -> parent id (the parent lookup table)."""
        return self.file.parents_by_record

    @property
    def copies(self):
        """(new id, source record index) of the materialised record copies."""
        return list(self._copies)

    @property
    def field_names(self):
        names = []
        for field in self.layout.fields:
            names.extend(field.elements)
        return names

    def field(self, record, index, array_index=0):
        """Typed value of file field `index` (accepts a `Record` or a record index)."""
        row = record.index if isinstance(record, Record) else record
        if index < 0 or index >= len(self.layout.fields):
            raise IndexError("%s has no field %d" % (self.table_name, index))
        field = self.layout.fields[index]
        if field.type in _STRINGS:
            return self.file.string(row, index, array_index)
        return self.file.value(row, index, array_index, field.type, field.signed)

    def record_id(self, record):
        return record.id if isinstance(record, Record) else Record(self, record).id

    def string(self, record, index, array_index=0):
        row = record.index if isinstance(record, Record) else record
        return self.file.string(row, index, array_index)

    def id(self, row_id):
        """The row with this id, or None."""
        return self._by_id.get(row_id)

    def find(self, **where):
        """Rows whose named fields equal the given values (ANDed)."""
        if not where:
            return list(self._records)
        unknown = [name for name in where if name not in self.field_names]
        if unknown:
            raise KeyError("%s has no field(s) %s; see `wowdb2 fields %s`"
                           % (self.table_name, ", ".join(sorted(unknown)), self.table_name))
        return [record for record in self._records
                if all(record.get(name) == value for name, value in where.items())]

    def __len__(self):
        return len(self._records)

    def __repr__(self):
        return "<DB2 %s: %d rows, %d fields>" % (self.table_name, len(self._records),
                                                 len(self.layout.fields))


def open_table(table, directory=None, skip_encrypted=True):
    return DB2.open(table, directory=directory, skip_encrypted=skip_encrypted)


def conversation_line_next_id(row):
    """The full id of the line after a ConversationLine row, 0 for the last line.

    The client file stores NextConversationLineID in 16 bits, but line ids run past 65535 (the
    newest content is 65536+). The stored value is the low 16 bits of the real id; the high bits
    are the row's own (`ID & ~0xFFFF`), so a chain stays inside its 65536-id block. Accepts a
    Record or any mapping with `ID` and `NextConversationLineID` (a `wowdb2 --json` row).
    """
    stored = row["NextConversationLineID"]
    return (row["ID"] & ~0xFFFF) | stored if stored else 0


def supported_tables():
    return sorted(TABLES)
