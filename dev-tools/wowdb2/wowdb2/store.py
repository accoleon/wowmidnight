"""The store of decoded tables: one SQLite file per DB2 file, read instead of decoding the DB2 again.

    <store>/<Table>.<key>.sqlite   a decoded table; <key> hashes the DB2 file's bytes, its layout, the decoder and STORE_VERSION
    <store>/refs/<hash>            names the entry of one file state (path, inode, size, mtime, ctime), which saves hashing the file
    <store>/locks/<Table>.lock     flock held while the table is filled

An entry holds:

    rows(_row, _id, _parent, <field elements>)   the records in file order; `_row` is the record index
    copies(seq, new_id, source_id, source_row)   the record copies: the row `source_row` under the id `new_id`
    columns(position, name, sql_name, type, field, array_index, unsigned64)
    info(json)                                   counts, header, the present record ranges, column storage

The values are SQLite's own INTEGER, REAL and TEXT, with two exceptions: a column marked `unsigned64` keeps values
from 2^63 on as their two's complement, and NULL in a FLOAT column is NaN. NULL in a string column is "no string".

The store is `$WOWDB2_STORE_DIR`, else `$RUNTIME_ROOT/cache/wowdb2`; `WOWDB2_STORE=off` turns it off. An entry is
written to a temporary file and renamed, so it is complete or absent, and it is never changed afterwards: readers take
no lock. A reader of a pruned entry keeps its open file.
"""

import atexit
import fcntl
import hashlib
import json
import os
import sqlite3
import sys
import time

from . import wdc5
from .tables import TABLES

STORE_VERSION = 1            # raised when the entry's schema or the meaning of a stored value changes
UNUSED_DAYS = 7              # an entry no call opened for this long is pruned
_TOUCH_SECONDS = 86400       # an entry's mtime is its last use, to this precision
_SETTLED_SECONDS = 2         # a file changed more recently gets no ref: a second write could leave the same timestamps
_PAGE_SIZE = 8192

_REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
_NAME, _TYPE, _FIELD, _ARRAY = range(4)


# -- where -------------------------------------------------------------------

def _runtime_root():
    if os.environ.get("RUNTIME_ROOT"):
        return os.environ["RUNTIME_ROOT"]
    parts = _REPO.split(os.sep)     # a linked worktree lives under <main>/.claude/worktrees/
    main = os.sep.join(parts[:parts.index(".claude")]) if ".claude" in parts and "worktrees" in parts else _REPO
    return os.path.join(os.path.dirname(main), "wowmidnight-runtime")


def directory():
    """The store's directory, or None when the store is off or the host has no runtime root."""
    if os.environ.get("WOWDB2_STORE", "").lower() in ("off", "0", "no"):
        return None
    if os.environ.get("WOWDB2_STORE_DIR"):
        return os.environ["WOWDB2_STORE_DIR"]
    root = _runtime_root()
    return os.path.join(root, "cache", "wowdb2") if os.path.isdir(root) else None


# -- keys --------------------------------------------------------------------

_DECODER = None


def _layout_key(layout):
    """Hash of everything besides the DB2 bytes that decides a decoded value."""
    global _DECODER
    if _DECODER is None:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "wdc5.py"), "rb") as handle:
            _DECODER = hashlib.sha256(handle.read()).hexdigest()
    return hashlib.sha256(repr((STORE_VERSION, _DECODER, tuple(layout))).encode()).hexdigest()


def _entry_name(layout, data):
    digest = hashlib.sha256(_layout_key(layout).encode())
    digest.update(data)
    return "%s.%s.sqlite" % (layout.name, digest.hexdigest()[:24])


def _ref_name(path, state, layout):
    key = (os.path.realpath(path), state.st_ino, state.st_size, state.st_mtime_ns, state.st_ctime_ns, _layout_key(layout))
    return hashlib.sha256(repr(key).encode()).hexdigest()[:32]


def _write_ref(store, path, state, layout, name):
    """Record that `path` in `state` has the entry `name`. An unwritable store only loses the shortcut."""
    if time.time() - max(state.st_mtime, state.st_ctime) < _SETTLED_SECONDS:
        return
    target = os.path.join(store, "refs", _ref_name(path, state, layout))
    temporary = "%s.%d.tmp" % (target, os.getpid())
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(temporary, "w") as handle:
            handle.write(name)
        os.replace(temporary, target)
    except OSError:
        pass


def _read(path):
    """The file's bytes with the state they belong to; the state is None when the file changed meanwhile."""
    before = os.stat(path)
    with open(path, "rb") as handle:
        data = handle.read()
    after = os.stat(path)
    same = all(getattr(before, name) == getattr(after, name)
               for name in ("st_ino", "st_size", "st_mtime_ns", "st_ctime_ns"))
    return data, after if same else None


# -- reading -----------------------------------------------------------------

def _touch(path, now):
    try:
        if now - os.stat(path).st_mtime > _TOUCH_SECONDS:
            os.utime(path)
    except OSError:
        pass


def lookup(path, layout):
    """The `Entry` of the DB2 file `path` as it is now, or None."""
    store = directory()
    if store is None:
        return None
    try:
        ref = os.path.join(store, "refs", _ref_name(path, os.stat(path), layout))
        try:
            with open(ref) as handle:
                name = handle.read()
            _touch(ref, time.time())
        except FileNotFoundError:
            # the file has another path or new timestamps: its content can still have an entry
            if not any(known.startswith(layout.name + ".") for known in os.listdir(store)):
                return None
            data, state = _read(path)
            name = _entry_name(layout, data)
            if state is not None and os.path.isfile(os.path.join(store, name)):
                _write_ref(store, path, state, layout, name)
    except (OSError, UnicodeDecodeError):
        return None
    target = os.path.join(store, name)
    try:
        entry = Entry(target, layout)
    except FileNotFoundError:
        return None
    except (sqlite3.Error, ValueError, KeyError, TypeError, OSError):
        discard(target)
        return None
    _touch(target, time.time())
    return entry


def discard(path):
    """Remove a damaged entry, so that the next fill writes it again."""
    try:
        os.unlink(path)
    except OSError:
        pass


def columns_of(layout):
    """(name, type, field index, array index) of every value the DB2 file stores in a row."""
    return [(element, field.type, field.index, array_index) for field in layout.fields if field.in_file
            for array_index, element in enumerate(field.elements)]


def _sql_names(columns):
    """A distinct SQL name per column: SQLite compares names without case."""
    taken, out = {"_row", "_id", "_parent"}, []
    for column in columns:
        name, number = column[_NAME], 1
        while name.lower() in taken:
            number += 1
            name = "%s__%d" % (column[_NAME], number)
        taken.add(name.lower())
        out.append('"%s"' % name.replace('"', '""'))
    return out


class Damaged(sqlite3.Error):
    """The entry does not hold what its info says."""


class Entry(object):
    """One decoded table, open for reading. Every method can raise sqlite3.Error for a damaged file."""

    def __init__(self, path, layout):
        self.path = path
        self.columns = columns_of(layout)
        self.sql_names = _sql_names(self.columns)
        self.position = {}
        for position, column in enumerate(self.columns):
            self.position.setdefault(column[_NAME], position)
        size = os.stat(path).st_size
        self._connect()
        pages = self._connection.execute("PRAGMA page_count").fetchone()[0]
        if pages * self._connection.execute("PRAGMA page_size").fetchone()[0] != size:
            raise Damaged("%s is truncated" % path)
        self.info = json.loads(self._connection.execute("SELECT json FROM info").fetchone()[0])
        self.rows = self.info["rows"]
        self.ranges = self.info["ranges"]
        self._unsigned = set(self.info["unsigned64"])
        self._fix = [(position, position in self._unsigned) for position, column in enumerate(self.columns)
                     if position in self._unsigned or position in self.info["nan"]]

    def _connect(self):
        # immutable: no lock files and no change checks, since an entry is never written after its rename
        self._pid = os.getpid()
        self._connection = sqlite3.connect("file:%s?mode=ro&immutable=1" % self.path.replace("%", "%25").replace(
            "?", "%3f").replace("#", "%23"), uri=True, check_same_thread=False)

    def __del__(self):
        connection = getattr(self, "_connection", None)
        if connection is not None:
            connection.close()

    def _execute(self, sql, values=()):
        if self._pid != os.getpid():     # SQLite does not carry a connection across a fork
            self._connect()
        return self._connection.execute(sql, values)

    def indices(self):
        """The record indices in file order (an encrypted section leaves a gap)."""
        if len(self.ranges) == 1:
            return range(self.ranges[0][0], self.ranges[0][0] + self.ranges[0][1])
        return [index for start, count in self.ranges for index in range(start, start + count)]

    def _row(self, row):
        """(record index, id, parent id, value list) of a `SELECT *` row."""
        values = list(row[3:])
        for position, unsigned in self._fix:
            value = values[position]
            if value is None:
                values[position] = float("nan")
            elif unsigned and value < 0:
                values[position] = value + (1 << 64)
        return row[0], row[1], row[2], values

    def row(self, index):
        row = self._execute("SELECT * FROM rows WHERE _row=?", (index,)).fetchone()
        if row is None:
            raise Damaged("%s lacks record %d" % (self.path, index))
        return self._row(row)

    def row_by_id(self, row_id):
        row = self._execute("SELECT * FROM rows WHERE _id IS ? ORDER BY _row LIMIT 1", (row_id,)).fetchone()
        return self._row(row) if row is not None else None

    def copy_by_id(self, new_id):
        """The source record index of the copy `new_id`, or None."""
        row = self._execute("SELECT source_row FROM copies WHERE new_id IS ? ORDER BY seq LIMIT 1", (new_id,)).fetchone()
        return row[0] if row is not None else None

    def copies(self):
        """[(new id, source id, source record index)] in file order."""
        rows = self._execute("SELECT new_id, source_id, source_row FROM copies ORDER BY seq").fetchall()
        if len(rows) != self.info["copies"]:
            raise Damaged("%s lacks record copies" % self.path)
        return rows

    def column(self, key):
        """One value per record index (None where the record is absent): `key` is a position, "_id" or "_parent"."""
        stored = isinstance(key, int)
        name = self.sql_names[key] if stored else key
        values = [value for value, in self._execute("SELECT %s FROM rows ORDER BY _row" % name)]
        if len(values) != self.rows:
            raise Damaged("%s has %d of %d rows" % (self.path, len(values), self.rows))
        if stored and key in self._unsigned:
            values = [value + (1 << 64) if value < 0 else value for value in values]
        elif stored and key in self.info["nan"]:
            values = [float("nan") if value is None else value for value in values]
        if len(self.ranges) == 1 and self.ranges[0][0] == 0:
            return values
        out, taken = [], 0
        for start, count in self.ranges:
            out.extend([None] * (start - len(out)))
            out.extend(values[taken:taken + count])
            taken += count
        return out

    def comparable(self, key, value):
        """Whether SQL compares a stored value with `value` as Python does."""
        kind = type(value)
        if kind is str or value is None:
            return not (value is None and isinstance(key, int) and self.columns[key][_TYPE] == "FLOAT")
        if isinstance(key, int) and key in self._unsigned:
            return False
        return kind in (int, bool) and -(1 << 63) <= value < 1 << 63 or kind is float and value == value

    def find(self, terms, limit):
        """The rows matching every (key, value) term, in file order: a list of `limit` rows at most, or, when more
        match, None and the list of their record indices."""
        names = [self.sql_names[key] if isinstance(key, int) else key for key, _value in terms]
        where = " AND ".join("%s IS ?" % name for name in names)
        values = [value for _key, value in terms]
        rows = self._execute("SELECT * FROM rows WHERE %s ORDER BY _row LIMIT %d" % (where, limit + 1), values).fetchall()
        if len(rows) <= limit:
            return [self._row(row) for row in rows], None
        return None, [index for index, in self._execute("SELECT _row FROM rows WHERE %s ORDER BY _row" % where, values)]


# -- writing -----------------------------------------------------------------

def _ranges(indices):
    out = []
    for index in indices:
        if out and out[-1][0] + out[-1][1] == index:
            out[-1][1] += 1
        else:
            out.append([index, 1])
    return out


def _write(target, db2):
    """Decode every value of `db2` (opened without the store) into the new SQLite file `target`."""
    source, layout = db2.file, db2.layout
    columns = columns_of(layout)
    names = _sql_names(columns)
    strings = [column[_TYPE] in ("STRING", "STRING_NOT_LOCALIZED") for column in columns]
    decoders = [(source.string, (field, array_index)) if string else
                (source.value, (field, array_index, kind, layout.fields[field].signed))
                for string, (_name, kind, field, array_index) in zip(strings, columns)]
    unsigned, nan = set(), set()
    indices = list(source.iter_records())
    offsets = source.sparse_offsets_cache if source.sparse else {}

    def rows():
        for index in indices:
            values = [decode(index, *arguments) for decode, arguments in decoders]
            for position, value in enumerate(values):
                kind = type(value)
                if kind is int:
                    if value >= 1 << 63:
                        unsigned.add(position)
                        values[position] = value - (1 << 64)
                elif kind is float:
                    if value != value:
                        nan.add(position)
                elif value is None and not strings[position]:
                    raise wdc5.DB2Error("%s: record %d has no %s" % (source.path, index, columns[position][_NAME]))
            offsets.pop(index, None)
            yield [index, source.record_id(index), source.parent_id(index)] + values

    connection = sqlite3.connect(target, isolation_level=None)
    try:
        connection.execute("PRAGMA page_size=%d" % _PAGE_SIZE)
        connection.execute("PRAGMA journal_mode=OFF")
        connection.execute("PRAGMA synchronous=OFF")
        connection.execute("BEGIN")
        # the columns have no declared type: SQLite then keeps an int an int and a float a float
        connection.execute("CREATE TABLE rows(%s)" % ", ".join(["_row INTEGER PRIMARY KEY", "_id", "_parent"] + names))
        connection.executemany("INSERT INTO rows VALUES(%s)" % ",".join("?" * (len(columns) + 3)), rows())
        copies = db2.copy_rows()
        connection.execute("CREATE TABLE copies(seq INTEGER PRIMARY KEY, new_id, source_id, source_row)")
        connection.executemany("INSERT INTO copies VALUES(?,?,?,?)",
                               [(seq,) + copy for seq, copy in enumerate(copies)])
        connection.execute("CREATE INDEX rows_id ON rows(_id)")
        connection.execute("CREATE INDEX copies_id ON copies(new_id)")
        if source.parents_by_record:
            connection.execute("CREATE INDEX rows_parent ON rows(_parent)")
        for position, column in enumerate(columns):
            if column[_FIELD] == layout.parent_index_field:
                connection.execute("CREATE INDEX rows_relation_%d ON rows(%s)" % (position, names[position]))
        connection.execute("CREATE TABLE columns(position INTEGER PRIMARY KEY, name, sql_name, type, field, array_index,"
                           " unsigned64)")
        connection.executemany("INSERT INTO columns VALUES(?,?,?,?,?,?,?)", [
            (position, column[_NAME], names[position][1:-1].replace('""', '"')) + tuple(column[1:])
            + (int(position in unsigned),) for position, column in enumerate(columns)])
        info = {"table": layout.name, "rows": len(indices), "ids": len(db2.by_id), "copies": len(copies),
                "ranges": _ranges(indices), "sparse": source.sparse, "records_without_id": source.records_without_id,
                "header": source.header, "compressions": [column.compression for column in source.columns],
                "unsigned64": sorted(unsigned), "nan": sorted(nan)}
        connection.execute("CREATE TABLE info(json)")
        connection.execute("INSERT INTO info VALUES(?)", (json.dumps(info),))
        connection.execute("COMMIT")
    finally:
        connection.close()
    descriptor = os.open(target, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def fill(table, path, wait=True):
    """Write the entry of the DB2 file `path` unless it exists. Returns "filled", "present", "busy" (another process
    fills the table and `wait` is off), or "off"; raises DB2Error for an unreadable DB2 file and OSError or
    sqlite3.Error for an unwritable store."""
    from .db2 import DB2
    store = directory()
    if store is None:
        return "off"
    os.makedirs(os.path.join(store, "locks"), exist_ok=True)
    with open(os.path.join(store, "locks", table + ".lock"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            return "busy"
        db2 = DB2(path, table=table, use_store=False)
        if lookup(path, db2.layout) is not None:
            return "present"
        data, state = _read(path)
        if data != db2.file.data:     # the DB2 file changed while it was read
            db2, state = DB2(path, table=table, use_store=False), None
        name = _entry_name(db2.layout, db2.file.data)
        target, temporary = os.path.join(store, name), os.path.join(store, table + ".tmp")
        try:
            _remove(temporary)        # left by a killed fill; the lock says nobody writes it now
            _write(temporary, db2)
            os.replace(temporary, target)
        finally:
            _remove(temporary)
        if state is not None:
            _write_ref(store, path, state, db2.layout, name)
        prune(table, keep=name)
    return "filled"


# -- filling in the background -------------------------------------------------

_BACKGROUND_SECONDS = 60     # at most one background fill starts in this time
_requested = {}


def _background_lock(store):
    return os.path.join(store, "locks", "background")


def request_fill(path, layout):
    """Have the missing entry of `path` written by a separate process that starts when this one ends: the caller
    itself answers from the DB2 file, since decoding a large table completely takes many times longer than a query."""
    folder, name = os.path.split(os.path.abspath(path))
    if name != layout.name + ".db2" or TABLES.get(layout.name) is not layout or directory() is None:
        return
    if not _requested:
        atexit.register(_start_fill, os.getpid())
    _requested.setdefault(folder, set()).add(layout.name)


def _start_fill(owner):
    store = directory()
    if owner != os.getpid() or store is None or not _requested:
        return
    lock = _background_lock(store)
    try:
        os.makedirs(os.path.dirname(lock), exist_ok=True)
        if os.path.exists(lock) and time.time() - os.stat(lock).st_mtime < _BACKGROUND_SECONDS:
            return
        folder, tables = next(iter(_requested.items()))    # another folder's tables wait for their next call
        import subprocess
        subprocess.Popen([sys.executable, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                                       "bin", "wowdb2"),
                          "--dbc", folder, "store", "fill", "--background"] + sorted(tables),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True, cwd="/")
    except OSError:
        pass


def fill_in_background(tables, folder):
    """Fill `tables` one after the other at the lowest priority, unless another background fill runs."""
    store = directory()
    if store is None:
        return
    with open(_background_lock(store), "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        os.nice(19)
        for table in tables:
            os.utime(lock.fileno())
            try:
                fill(table, os.path.join(folder, table + ".db2"), wait=False)
            except (wdc5.DB2Error, OSError, sqlite3.Error):
                pass


def _remove(path):
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass


def prune(table=None, keep=None, days=UNUSED_DAYS):
    """Remove the entries (of one table) and the refs no call used for `days`. Returns the number of entries removed.
    A reader that has an entry open keeps it; one that finds it gone decodes the DB2 file."""
    store, removed = directory(), 0
    if store is None:
        return 0
    limit = time.time() - days * 86400
    for folder, entries in ((store, True), (os.path.join(store, "refs"), False)):
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for name in names:
            if entries and (not name.endswith(".sqlite") or name == keep or table and name.split(".")[0] != table):
                continue
            path = os.path.join(folder, name)
            try:
                if os.stat(path).st_mtime < limit:
                    os.unlink(path)
                    removed += entries
            except OSError:
                pass
    return removed
