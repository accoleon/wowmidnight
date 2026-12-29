#!/usr/bin/env python3
"""The store of decoded tables on a small synthetic DB2 file: equality with the decoder, and every way an entry is
missing, damaged, outdated or written twice at once.

    python3 dev-tools/wowdb2/tests/test_store.py
"""

import glob
import math
import multiprocessing
import os
import shutil
import struct
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wowdb2 import store, wdc5  # noqa: E402
from wowdb2.db2 import DB2, CopiedRecord  # noqa: E402
from wowdb2.tables import TABLES, Field, Table  # noqa: E402

# Names that differ only in case, SQL keywords and the store's own column names
LAYOUT = Table("StoreFixture", 1, -1, "ID", 5, "OwnerID", 6, 5, 0x1234, (
    Field(0, "Name", "STRING", 1, True, True, ("Name",)),
    Field(1, "name", "LONG", 1, False, True, ("name",)),
    Field(2, "Order", "FLOAT", 2, True, True, ("Order1", "Order2")),
    Field(3, "Index", "SHORT", 1, True, True, ("Index",)),
    Field(4, "_id", "BYTE", 1, False, True, ("_id",)),
    Field(5, "OwnerID", "INT", 1, False, False, ("OwnerID",))), "DB2LoadInfo.h", "none")
TABLES["StoreFixture"] = LAYOUT

NAN = float("nan")
ROWS = [  # name, name, Order1, Order2, Index, _id
    ("first", (1 << 64) - 1, 0.1, -0.0, -1, 255),
    ("", 5, NAN, 2.0, 7, 0),
    (None, 1 << 63, 1.0, 1e30, 7, 1),
    ("h\u00e9llo\nworld", 0, 0.0, 0.0, 0, 7)]
IDS = [10, 12, 12, 20]                             # a repeated id: the first row is the one by id
PARENTS = {0: 700, 1: 700, 3: 701}
COPIES = [(30, 10), (31, 30), (12, 10), (30, 12), (32, 99)]   # a copy, its copy, a taken id, a repeated one, no source


def db2_bytes(rows=ROWS):
    """A WDC5 file with an encrypted section of two rows between two readable ones."""
    record = struct.Struct("<IQffhB")
    parts = ((rows[:3], 0), ([rows[0]] * 2, 77), (rows[3:], 0))
    total = sum(len(part) for part, _key in parts)
    index, string_offset, blocks, first = 0, total * record.size, [], 0
    for part, key in parts:
        records, strings = b"", b""
        for row in part:
            distance = 0
            if row[0] is not None:
                distance = string_offset + len(strings) - index * record.size
                strings += row[0].encode() + b"\0"
            records += record.pack(distance, *row[1:])
            index += 1
        ids = b"" if key else struct.pack("<%dI" % len(part), *IDS[first:first + len(part)])
        copies = b"".join(struct.pack("<II", *copy) for copy in COPIES) if first and not key else b""
        parents = [] if key else [(owner, row - first) for row, owner in PARENTS.items() if 0 <= row - first < len(part)]
        lookup = struct.pack("<III", len(parents), 0, 0) + b"".join(struct.pack("<II", *entry) for entry in parents)
        blocks.append((key, len(part), len(strings), len(ids), len(lookup), len(copies) // 8,
                       records + strings + ids + copies + lookup))
        string_offset += len(strings)
        first += 0 if key else len(part)
    columns = b"".join(struct.pack("<HHII12x", bit, size, 0, wdc5.NONE)
                       for bit, size in ((0, 32), (32, 64), (96, 64), (160, 16), (176, 8)))
    head = struct.pack("<II128s9IHh7I", wdc5.SIGNATURE, 5, b"fixture", total, 5, record.size, 0, 0, 0x1234, 1, 40, 0, 4, 0,
                       5, 0, 1, len(columns), 0, 0, len(blocks))
    offset = len(head) + len(blocks) * 40 + 5 * 4 + len(columns)
    sections = b""
    for key, count, strings, ids, lookup, copies, block in blocks:
        sections += struct.pack("<Q8I", key, offset, count, strings, 0, ids, lookup, 0, copies)
        offset += len(block)
    return head + sections + b"\0" * 20 + columns + b"".join(block[-1] for block in blocks)


def shown(value):
    return "nan" if isinstance(value, float) and math.isnan(value) else repr(value)


def content(db2):
    """Everything a caller can see of a table, with the values' types."""
    def row(record):
        names = db2.field_names + ["ID", "Nope"]
        return (type(record).__name__, record.index, record.id, record.parent_id,
                [shown(record.get(name, "none")) for name in names],
                [(name, shown(value)) for name, value in record.as_dict().items()])
    return ([row(record) for record in db2.records], [(key, row(record)) for key, record in db2.by_id.items()],
            db2.copies, db2.header, db2.sparse, db2.records_without_id, db2.compressions, len(db2), len(db2.by_id))


def fill_when_told(start, path, answers):
    start.wait()
    answers.put(store.fill("StoreFixture", path))


class StoreTest(unittest.TestCase):

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="wowdb2-store-")
        self.addCleanup(shutil.rmtree, self.root)
        self.store = os.path.join(self.root, "store")
        self.addCleanup(os.environ.pop, "WOWDB2_STORE_DIR", None)
        self.addCleanup(store._requested.clear)     # no background fill when the suite ends
        os.environ.pop("WOWDB2_STORE", None)
        os.environ["WOWDB2_STORE_DIR"] = self.store
        self.path = os.path.join(self.root, "StoreFixture.db2")
        self.write(db2_bytes())

    def write(self, data):
        with open(self.path, "wb") as handle:
            handle.write(data)

    def open(self, **options):
        return DB2(self.path, table="StoreFixture", **options)

    def entries(self):
        return glob.glob(os.path.join(self.store, "*.sqlite"))

    def stored(self):
        store.fill("StoreFixture", self.path)
        db2 = self.open()
        self.assertIsNotNone(db2._entry)
        return db2

    def test_fixture_is_decoded(self):
        db2 = self.open(use_store=False)
        self.assertEqual([record["Name"] for record in db2.records], [row[0] for row in ROWS])
        self.assertEqual([record.index for record in db2.records], [0, 1, 2, 5])
        self.assertEqual(db2.records[0]["name"], (1 << 64) - 1)
        self.assertEqual(db2.copies, [(30, 10), (31, 30), (12, 10), (30, 12)])
        self.assertEqual((db2.by_id[31]["Name"], db2.by_id[30]["Name"], db2.by_id[12]["Name"]), ("first", "first", ""))
        self.assertIsNone(db2.by_id[31]["ID"])
        self.assertEqual([record.parent_id for record in db2.records], [700, 700, None, 701])

    def test_store_equals_decoding(self):
        plain = self.open(use_store=False)
        self.assertEqual(content(self.stored()), content(plain))
        single = self.stored()
        for key in list(plain.by_id) + [11, None, "10", 1 << 70, 12.0]:
            left, right = single.id(key), plain.id(key)
            self.assertEqual(left is None, right is None, key)
            if left is not None:
                self.assertEqual([shown(v) for v in left.values.values()], [shown(v) for v in right.values.values()])
                self.assertEqual(isinstance(left, CopiedRecord), isinstance(right, CopiedRecord))
        self.assertIs(single.by_id[10], single.records[0])

    def test_find_equals_decoding(self):
        plain = self.open(use_store=False)
        values = [None, "", "first", 0, 1, 7, 7.0, True, -1, 700, 0.1, NAN, 1 << 63, (1 << 64) - 1, 1 << 70]
        for name in plain.field_names:
            for value in values:
                self.assertEqual([record.index for record in self.stored().find(**{name: value})],
                                 [record.index for record in plain.find(**{name: value})], (name, value))
        self.assertEqual(len(self.stored().find(OwnerID=700, Index=7)), 1)
        self.assertRaises(KeyError, self.stored().find, Nope=1)

    def test_changed_file_is_decoded_again(self):
        self.stored()
        state = os.stat(self.path)
        self.write(db2_bytes([("other",) + ROWS[0][1:]] + ROWS[1:]))
        os.utime(self.path, ns=(state.st_atime_ns, state.st_mtime_ns))
        self.assertEqual(self.open().by_id[10]["Name"], "other")
        self.assertEqual(self.stored().by_id[10]["Name"], "other")

    def test_ref_does_not_outlive_a_same_size_change(self):
        old = time.time() - 100
        state = os.stat(self.path)
        name = store._entry_name(LAYOUT, db2_bytes())
        settled = os.stat_result(state, {"st_mtime_ns": state.st_mtime_ns, "st_ctime_ns": state.st_ctime_ns,
                                         "st_mtime": old, "st_ctime": old})
        self.stored()
        store._write_ref(self.store, self.path, settled, LAYOUT, name)
        self.assertEqual(len(os.listdir(os.path.join(self.store, "refs"))), 1)
        self.assertIsNotNone(self.open()._entry)
        time.sleep(0.02)
        self.write(db2_bytes().replace(b"first", b"FIRST"))
        os.utime(self.path, ns=(state.st_atime_ns, state.st_mtime_ns))
        self.assertEqual(os.stat(self.path).st_size, state.st_size)
        self.assertEqual(self.open().by_id[10]["Name"], "FIRST")

    def test_damaged_entry_falls_back(self):
        expected = content(self.open(use_store=False))
        self.stored()
        entry, = self.entries()
        with open(entry, "rb") as handle:
            good = handle.read()
        page = store._PAGE_SIZE
        for damaged in (b"", good[:100], good[:-page], b"x" * len(good), good[:page] + b"\xff" * (len(good) - page)):
            with open(entry, "wb") as handle:
                handle.write(damaged)
            self.assertEqual(content(self.open()), expected)
            with open(entry, "wb") as handle:
                handle.write(damaged)
            self.assertEqual(self.open().by_id[31]["Name"], "first")
            self.assertEqual(self.entries(), [], "a damaged entry is removed")
        self.assertEqual(store.fill("StoreFixture", self.path), "filled")

    def test_damage_after_opening(self):
        plain, db2 = self.open(use_store=False), self.stored()
        db2.records[0]["Index"]
        db2._entry._connection.close()
        self.assertEqual(content(db2), content(plain))

    def test_unusable_directory_falls_back(self):
        os.environ["WOWDB2_STORE_DIR"] = os.path.join(self.path, "store")     # below a regular file
        self.assertEqual(self.open().by_id[10]["Name"], "first")
        self.assertRaises(OSError, store.fill, "StoreFixture", self.path)
        os.environ["WOWDB2_STORE"] = "off"
        self.addCleanup(os.environ.pop, "WOWDB2_STORE")
        self.assertEqual(store.fill("StoreFixture", self.path), "off")
        self.assertEqual(self.open().by_id[10]["Name"], "first")

    def test_parallel_fills_write_once(self):
        fork = multiprocessing.get_context("fork")
        start, answers = fork.Event(), fork.Queue()
        workers = [fork.Process(target=fill_when_told, args=(start, self.path, answers)) for _ in range(4)]
        for worker in workers:
            worker.start()
        start.set()
        self.assertEqual(sorted(answers.get(timeout=30) for _ in workers), ["filled"] + ["present"] * 3)
        for worker in workers:
            worker.join()
        self.assertEqual(len(self.entries()), 1)
        self.assertEqual(glob.glob(os.path.join(self.store, "*.tmp")), [])
        self.assertIsNotNone(self.open()._entry)

    def test_prune_spares_used_entries_and_open_readers(self):
        reader = self.stored()
        entry, = self.entries()
        self.assertEqual(store.prune(), 0)
        os.utime(entry, (0, 0))
        self.open()                              # a use renews the entry
        self.assertEqual(store.prune(), 0)
        os.utime(entry, (0, 0))
        self.assertEqual(store.prune(table="Other"), 0)
        self.assertEqual(store.prune(), 1)
        self.assertEqual(content(reader), content(self.open(use_store=False)))

    def test_fork_reads_through_its_own_connection(self):
        db2 = self.stored()
        with multiprocessing.get_context("fork").Pool(1) as pool:
            pool_value = pool.apply(_child_value, (self.path,))
        self.assertEqual(pool_value, db2.by_id[10]["Name"])


def _child_value(path):
    return DB2(path, table="StoreFixture").by_id[10]["Name"]


if __name__ == "__main__":
    unittest.main()
