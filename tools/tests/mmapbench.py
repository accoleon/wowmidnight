#!/usr/bin/env python3
"""Offline unit test for tools/mmapbench's pure helpers (item 535): corpus pick, args, perf CSV, cmp.

No docker, no perf, no data/: fixtures live in a temp dir.
"""

import importlib.util
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "mmapbench" / "mmapbench"


def load_tool():
    loader = SourceFileLoader("mmapbench_under_test", str(TOOL))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


mb = load_tool()


def fake_tiles():
    t = {}
    for i in range(7):
        t[(0, 10 + i, 20)] = 5000 + i * 1000  # map 0 terrain
    t[(1, 5, 5)] = 100  # empty-ish continent tile, below min_bytes
    t[(1, 6, 5)] = 3000  # smallest real continent tile
    t[(530, 1, 1)] = 900000  # largest
    for i in range(25):
        t[(33, i, 0)] = 700  # a 25-tile instance map
    t[(34, 0, 0)] = 50  # 1-tile map, outside [10,60]
    return t


class PickTest(unittest.TestCase):
    def test_picks(self):
        cases = {c["name"]: c for c in mb.pick_corpus(fake_tiles())}
        self.assertEqual((cases["dense"]["map"], cases["dense"]["tile"]), (530, [1, 1]))
        self.assertEqual(cases["coast"]["tile"], [6, 5])
        self.assertEqual(cases["terrain"]["map"] in (0, 1), True)
        self.assertEqual((cases["smallmap"]["map"], cases["smallmap"]["tiles"], cases["smallmap"]["threads"]), (33, 25, 32))
        self.assertEqual(cases["dense"]["threads"], 1)

    def test_scan_and_args(self):
        with tempfile.TemporaryDirectory() as d:
            for n in ("0000_08_38.mmtile", "0001.mmap", "junk.txt"):
                (Path(d) / n).write_bytes(b"x" * 10)
            self.assertEqual(mb.scan_mmaps(Path(d)), {(0, 8, 38): 10})
        c = {"map": 1, "kind": "tile", "tile": [3, 4], "threads": 1}
        self.assertEqual(mb.case_args(c, Path("/d"), Path("/o"))[:3], ["1", "--tile", "3,4"])

    def test_perf_and_compare(self):
        ev = mb.parse_perf_stat("1000,,cycles:u,5,100.00,,\n2500,,instructions:u,5,100.00,,\n<not counted>,,x,0,0,,\n")
        self.assertEqual((ev["cycles"], ev["instructions"], ev["ipc"]), (1000, 2500, 2.5))
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d, "a"), Path(d, "b")
            a.mkdir(), b.mkdir()
            (a / "x.mmtile").write_bytes(b"1"), (b / "x.mmtile").write_bytes(b"1")
            (a / "y.mmtile").write_bytes(b"1"), (b / "y.mmtile").write_bytes(b"2")
            (a / "z.mmtile").write_bytes(b"1")
            r = mb.compare_dirs(a, b)
            self.assertEqual((r["identical"], r["different"], r["missing_in_ref"]), (1, ["y.mmtile"], ["z.mmtile"]))


class FullTest(unittest.TestCase):
    def test_compare_full_both_ways(self):
        with tempfile.TemporaryDirectory() as d:
            out, ref = Path(d, "out"), Path(d, "ref")
            out.mkdir(), ref.mkdir()
            for n, a, b in (("0001.mmap", b"m", b"m"), ("0001_01_01.mmtile", b"t", b"t")):
                (out / n).write_bytes(a), (ref / n).write_bytes(b)
            (ref / "0002.mmap").write_bytes(b"gone")  # golden has it, the run did not produce it
            r = mb.compare_full(out, ref)
            self.assertEqual((r["identical"], r["missing_in_out"], mb.full_ok(r)), (2, ["0002.mmap"], False))
            (out / "0002.mmap").write_bytes(b"gone")
            self.assertTrue(mb.full_ok(mb.compare_full(out, ref)))
            (out / "0002.mmap").write_bytes(b"gonX")  # same size, different content: filecmp must see it
            self.assertEqual(mb.compare_full(out, ref)["different"], ["0002.mmap"])
            self.assertFalse(mb.full_ok(mb.compare_full(Path(d, "nope"), ref)))

    def test_labels_and_targets(self):
        self.assertEqual((mb.build_label("base"), mb.build_label("base", "pr1")), ("base", "base-pr1"))
        with tempfile.TemporaryDirectory() as d:
            src = Path(d)
            (src / "src/tools/mmaps_generator").mkdir(parents=True)
            self.assertEqual(mb.build_targets(src), ["mmaps_generator", "mapextractor"])
            (src / "src/tools/mmaps_generator_fast").mkdir()
            (src / "src/tools/map_extractor_fast").mkdir()
            self.assertEqual(mb.build_targets(src), ["mmaps_generator", "mapextractor", "mmaps_generator_fast", "mapextractor_fast"])


if __name__ == "__main__":
    unittest.main()
