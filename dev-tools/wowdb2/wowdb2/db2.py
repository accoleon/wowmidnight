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
from _thread import RLock
from collections import OrderedDict

from .tables import TABLES
from .wdc5 import DB2Error, open_file

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
DEFAULT_DATA_DIR = os.path.join(REPO, "data", "dbc", "enUS")
_STRINGS = ("STRING", "STRING_NOT_LOCALIZED")
_LOST = object()             # the store has no usable answer
store = None                 # the module store.py, imported with the first table: `--help` does without sqlite3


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


_FILE_NAMES = {}


def field_names_in_file(table):
    """The names of the values the file stores in a row, in store order, cached."""
    names = _FILE_NAMES.get(table.name)
    if names is None:
        names = _FILE_NAMES[table.name] = [column[0] for column in store.columns_of(table)]
    return names


_ID, _PARENT = "_id", "_parent"             # the store's names of the two row keys
_CACHED = {_ID: 0, _PARENT: 1}              # their keys in a record's cache, which no field name equals


class Record(object):
    """One row.  Field values are read on demand: decoded from the DB2 file, or taken from the store."""

    __slots__ = ("db2", "index", "_cache")

    def __init__(self, db2, index):
        self.db2 = db2
        self.index = index
        self._cache = None

    @property
    def id(self):
        """The row key: the index column or, for layouts without one, the id table."""
        ids = self.db2._ids
        return ids[self.index] if ids is not None else self.db2._key(self, _ID)

    @property
    def parent_id(self):
        """The parent lookup value (DB2FileLoader::FillParentLookup)."""
        parents = self.db2._parents
        return parents[self.index] if parents is not None else self.db2._key(self, _PARENT)

    def _value(self, name):
        """One named field (or array element) without touching the others."""
        column = self.db2._columns.get(name)
        if column is not None:
            return column[self.index]
        cache = self._cache
        if cache is None:
            cache = self._cache = {}
        elif name in cache:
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
            elif self.db2._stored(self, name):
                return self._value(name)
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

    __slots__ = ("_copy_id",)

    def __init__(self, db2, index, copy_id):
        super(CopiedRecord, self).__init__(db2, index)
        self._copy_id = copy_id

    @property
    def id(self):
        return self._copy_id

    def _value(self, name):
        """A field the file stores; None for any other name, the id and parent names of a lookup table included."""
        found = field_index(self.db2.layout).get(name)
        if found is None or not found[0].in_file:
            return None
        if found[0].index == self.db2.layout.index_field:
            return self._copy_id
        column = self.db2._columns.get(name)
        return column[self.index] if column is not None else self.db2._record(self.index)._value(name)


class _FilledById(dict):
    """`DB2.by_id` once every row is in it: a plain dict."""


class _ById(_FilledById):
    """`DB2.by_id`: id -> row.  Single lookups read single rows; anything that needs all of them fills the
    dict and turns the object into a `_FilledById`."""

    def __init__(self, db2):
        super(_ById, self).__init__()
        self._db2 = db2

    def __len__(self):
        entry = self._db2._entry
        return entry.info["ids"] if entry is not None else dict.__len__(self._fill())

    def __bool__(self):
        return len(self) > 0

    def _fill(self):
        return self._db2._fill_by_id(self)

    def __getitem__(self, key):
        record = self._db2.id(key)
        if record is None:
            raise KeyError(key)
        return record

    def get(self, key, default=None):
        record = self._db2.id(key)
        return default if record is None else record

    def __contains__(self, key):
        return self._db2.id(key) is not None


def _filling(name):
    method = getattr(dict, name)

    def call(self, *args, **kwargs):
        return method(self._fill(), *args, **kwargs)
    call.__name__ = name
    return call


for _name in ("__iter__", "__reversed__", "keys", "values", "items", "copy", "__eq__", "__ne__", "__or__", "__ror__",
              "__ior__", "__repr__", "__setitem__", "__delitem__", "setdefault", "pop", "popitem", "update", "clear"):
    setattr(_ById, _name, _filling(_name))


class DB2(object):
    """A DB2 file opened with its declared layout.

    `records` are the rows the *server* would see: rows inside an encrypted
    section are absent, and every row keeps its `.index` in file order (which is
    what the id table and the parent lookup are keyed by).  `by_id` additionally
    resolves the rows the record-copy table adds - those are reachable by id but
    are not part of `records`, exactly as in DB2Storage.

    The values come from the table's store entry (store.py) or, without one, from the DB2 file
    itself; `file` opens the DB2 file when it is first used.  `request_fill` asks for a missing
    entry to be written after this process ends.
    """

    def __init__(self, path, table=None, layout=None, skip_encrypted=True, use_store=True, request_fill=False):
        if layout is None and table is not None:
            layout = TABLES.get(table)
            if layout is None:
                raise DB2Error("no layout for table %r" % table)
        global store
        if store is None:
            from . import store
        self.path = path
        self._skip_encrypted = skip_encrypted
        self._file = self._entry = None
        if use_store and skip_encrypted and layout is not None:
            self._entry = store.lookup(path, layout)
        if self._entry is None:
            self._file = open_file(path, table=table, layout=layout, skip_encrypted=skip_encrypted)
            layout = self._file.layout
            if use_store and skip_encrypted and request_fill:
                store.request_fill(path, layout)
        self.layout = layout
        self.table_name = layout.name
        self._lock = RLock()
        self._ids = self._parents = None     # whole columns by record index, once read
        self._columns = {}                   # field name -> whole column by record index, once read
        self._records = self._by_index = None
        self._made = {}                      # record index, or ("copy", id) -> the one Record of that row
        self._by_id = _ById(self)
        self._positions = self._copy_positions = None    # id -> record index, for lookups in the DB2 file
        self._copy_rows = None
        self._row_reads = self._id_reads = 0
        if self._entry is not None:
            # Reading a column, or every id, costs about as much as this many single rows
            self._scan_after = 64 + self._entry.rows // 40
            self._fill_after = 64 + self._entry.info["ids"] // 10

    # -- construction helpers ---------------------------------------------

    @classmethod
    def open(cls, table, directory=None, skip_encrypted=True, request_fill=True):
        """Open `<directory>/<table>.db2` (directory defaults to data/dbc/enUS)."""
        path = os.path.join(data_dir(directory), table + ".db2")
        if not os.path.isfile(path):
            raise DB2Error("%s not found" % path)
        return cls(path, table=table, skip_encrypted=skip_encrypted, request_fill=request_fill)

    @property
    def file(self):
        """The `WDC5File` (the format layer)."""
        if self._file is None:
            self._file = open_file(self.path, layout=self.layout, skip_encrypted=self._skip_encrypted)
        return self._file

    # -- the store ---------------------------------------------------------

    def _ask(self, question, *args):
        """`question(entry, *args)`, or `_LOST` without a (usable) entry: the caller then decodes the DB2 file."""
        entry = self._entry
        if entry is None:
            return _LOST
        try:
            return question(entry, *args)
        except store.sqlite3.Error:
            store.discard(entry.path)
            store.request_fill(self.path, self.layout)
            self._entry = None
            return _LOST

    def _scanning(self):
        """Whether to read whole columns instead of single rows; counts the single rows."""
        self._row_reads += 1
        return self._records is not None or self._row_reads > self._scan_after

    def _key_column(self, key):
        """The whole id or parent id column from the store, or `_LOST`."""
        column = self._ids if key == _ID else self._parents
        if column is None:
            column = self._ask(store.Entry.column, key)
            if column is not _LOST:
                if key == _ID:
                    self._ids = self._columns[self.layout.index_name] = column
                else:
                    self._parents = column
                    if self.layout.parent_index_field >= self.layout.file_field_count:
                        self._columns.setdefault(self.layout.parent_name, column)
        return column

    def _keep(self, record, row):
        """Put a store row (index, id, parent id, values) into the record's cache."""
        cache = dict(zip(field_names_in_file(self.layout), row[3]))
        cache[0], cache[1] = row[1], row[2]
        record._cache = cache
        return record

    def _stored(self, record, name):
        """Make `record._value(name)` answerable from the store; False when the DB2 file has to be decoded."""
        if self._entry is None:
            return False
        if self._scanning():
            column = self._ask(store.Entry.column, self._entry.position[name])
            if column is _LOST:
                return False
            self._columns[name] = column
            return True
        row = self._ask(store.Entry.row, record.index)
        if row is _LOST:
            return False
        self._keep(record, row)
        return True

    def _key(self, record, key):
        """The id or parent id of one record."""
        cache = record._cache
        if cache is not None and _CACHED[key] in cache:
            return cache[_CACHED[key]]
        if self._entry is not None:
            if self._scanning():
                column = self._key_column(key)
                if column is not _LOST:
                    return column[record.index]
            else:
                row = self._ask(store.Entry.row, record.index)
                if row is not _LOST:
                    self._keep(record, row)
                    return row[1] if key == _ID else row[2]
        return self.file.record_id(record.index) if key == _ID else self.file.parent_id(record.index)

    # -- rows --------------------------------------------------------------

    def _record(self, index):
        """The one Record object of a row."""
        if self._records is not None:
            if self._by_index is None:
                self._by_index = {record.index: record for record in self._records}
            return self._by_index[index]
        record = self._made.get(index)
        return record if record is not None else self._made.setdefault(index, Record(self, index))

    def _copied(self, new_id, index):
        key = ("copy", new_id)
        record = self._made.get(key)
        return record if record is not None else self._made.setdefault(key, CopiedRecord(self, index, new_id))

    def _indices(self):
        entry = self._entry
        return entry.indices() if entry is not None else list(self.file.iter_records())

    def _all_ids(self):
        """Every record id by record index."""
        ids = self._key_column(_ID)
        if ids is _LOST:
            source = self.file
            ids = [None] * source.record_count
            for index in source.iter_records():
                ids[index] = source.record_id(index)
            self._ids = ids
        return ids

    def _id_positions(self):
        """id -> record index; the first row of an id wins."""
        if self._positions is None:
            ids, indices = self._all_ids(), self._indices()
            keys = [ids[index] for index in indices]
            positions = dict(zip(keys, indices))
            if len(positions) != len(keys):
                positions = {}
                for key, index in zip(keys, indices):
                    positions.setdefault(key, index)
            self._positions = positions
        return self._positions

    def copy_rows(self):
        """[(new id, source id, source record index)] of the materialised record copies.

        Mirrors DB2FileLoader::AutoProduceRecordCopies.  The copy table's entries are *ids*: the new
        row is a byte copy of the row `source id` (itself possibly a copy) under the id `new id`, and
        the guard is against the index table size (`MaxId + 1`), the value DB2Store passes in.
        """
        if self._copy_rows is None:
            rows = self._ask(store.Entry.copies)
            if rows is _LOST:
                rows = []
                if self.file.copies:
                    positions, copied = self._id_positions(), {}
                    size = self.header["max_id"] + 1
                    for new_id, source_id in self.file.copies:
                        if not source_id or source_id >= size or new_id >= size:
                            continue
                        index = positions.get(source_id, copied.get(source_id))
                        if index is not None:
                            rows.append((new_id, source_id, index))
                            copied.setdefault(new_id, index)
            self._copy_rows = rows
        return self._copy_rows

    def _fill_by_id(self, by_id):
        """Every row and record copy into `by_id`, which becomes a plain dict."""
        with self._lock:
            if type(by_id) is _ById:
                records, ids = self.records, self._all_ids()
                filled = {}
                for record in records:
                    filled.setdefault(ids[record.index], record)
                for new_id, _source_id, index in self.copy_rows():
                    if new_id not in filled:
                        filled[new_id] = self._copied(new_id, index)
                dict.update(by_id, filled)
                by_id.__class__ = _FilledById
        return by_id

    # -- accessors ---------------------------------------------------------

    @property
    def records(self):
        if self._records is None:
            with self._lock:
                if self._records is None:
                    made = self._made
                    if made:
                        self._records = [made.get(index) or Record(self, index) for index in self._indices()]
                    else:
                        self._records = [Record(self, index) for index in self._indices()]
        return self._records

    @property
    def by_id(self):
        return self._by_id

    @property
    def header(self):
        entry = self._entry
        return entry.info["header"] if entry is not None else self.file.header

    @property
    def sparse(self):
        """Whether the file has the sparse (variable-length record) layout."""
        entry = self._entry
        return entry.info["sparse"] if entry is not None else self.file.sparse

    @property
    def records_without_id(self):
        """Rows of encrypted sections, which `records` leaves out."""
        entry = self._entry
        return entry.info["records_without_id"] if entry is not None else self.file.records_without_id

    @property
    def compressions(self):
        """The DB2ColumnCompression of each file column."""
        entry = self._entry
        return entry.info["compressions"] if entry is not None else [c.compression for c in self.file.columns]

    @property
    def parents(self):
        """record index -> parent id (the parent lookup table)."""
        return self.file.parents_by_record

    @property
    def copies(self):
        """(new id, source id) of the materialised record copies."""
        return [(new_id, source_id) for new_id, source_id, _index in self.copy_rows()]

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
        by_id = self._by_id
        if type(by_id) is _FilledById:
            return by_id.get(row_id)
        if self._entry is not None:
            self._id_reads += 1
            if (type(row_id) is not int or not -(1 << 63) <= row_id < 1 << 63 or self._records is not None
                    or self._id_reads > self._fill_after):
                return self._fill_by_id(by_id).get(row_id)
            row = self._ask(store.Entry.row_by_id, row_id)
            if row is not _LOST:
                if row is not None:
                    record = self._record(row[0])
                    return record if record._cache else self._keep(record, row)
                index = self._ask(store.Entry.copy_by_id, row_id)
                if index is not _LOST:
                    return self._copied(row_id, index) if index is not None else None
        index = self._id_positions().get(row_id)
        if index is not None:
            return self._record(index)
        if self._copy_positions is None:
            positions = {}
            for new_id, _source_id, index in self.copy_rows():
                positions.setdefault(new_id, index)
            self._copy_positions = positions
        index = self._copy_positions.get(row_id)
        return self._copied(row_id, index) if index is not None else None

    def _term(self, name):
        """What the store compares for the field `name`: a value position, "_id", "_parent", or None for a
        field no source supplies."""
        layout = self.layout
        if name == layout.index_name:
            return _ID
        field, _array_index = field_index(layout)[name]
        if field.in_file:
            return self._entry.position[name]
        return _PARENT if field.index == layout.parent_index_field else None

    def _find_stored(self, where):
        """`find` through the store's SQL; None when the comparison has to be Python's."""
        if self._entry is None:
            return None
        terms = [(self._term(name), value) for name, value in where.items()]
        if not all(key is not None and self._entry.comparable(key, value) for key, value in terms):
            return None
        found = self._ask(store.Entry.find, terms, self._scan_after)
        if found is _LOST:
            return None
        rows, indices = found
        if rows is None:
            return [self._record(index) for index in indices]
        records = [self._record(row[0]) for row in rows]
        return [record if record._cache else self._keep(record, row) for record, row in zip(records, rows)]

    def _reader(self, name):
        """A function from a record index to the value of the field `name`."""
        layout = self.layout
        if name == layout.index_name:
            return self._all_ids().__getitem__
        field, array_index = field_index(layout)[name]
        if not field.in_file:
            if field.index != layout.parent_index_field:
                return lambda index: None
            parents = self._key_column(_PARENT)
            return parents.__getitem__ if parents is not _LOST else self.file.parent_id
        if self._entry is not None and name not in self._columns:
            column = self._ask(store.Entry.column, self._entry.position[name])
            if column is not _LOST:
                self._columns[name] = column
        if name in self._columns:
            return self._columns[name].__getitem__
        if field.type in _STRINGS:
            return lambda index: self.file.string(index, field.index, array_index)
        value = self.file.value
        return lambda index: value(index, field.index, array_index, field.type, field.signed)

    def find(self, **where):
        """Rows whose named fields equal the given values (ANDed)."""
        if not where:
            return list(self.records)
        names = self.field_names
        unknown = [name for name in where if name not in names]
        if unknown:
            raise KeyError("%s has no field(s) %s; see `wowdb2 fields %s`"
                           % (self.table_name, ", ".join(sorted(unknown)), self.table_name))
        found = self._find_stored(where)
        if found is not None:
            return found
        indices = self._indices()
        for name, value in where.items():
            read = self._reader(name)
            indices = [index for index in indices if read(index) == value]
        return [self._record(index) for index in indices]

    def __len__(self):
        entry = self._entry
        return entry.rows if entry is not None else len(self.records)

    def __repr__(self):
        return "<DB2 %s: %d rows, %d fields>" % (self.table_name, len(self), len(self.layout.fields))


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
