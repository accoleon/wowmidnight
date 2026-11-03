"""Tests for dev-tools/nav-links.

Everything here reads the real `data/mmaps` files: the point of the module is
that our offline reading of a shipped binary format agrees with the core's own
generator, so a synthetic fixture would prove nothing. The tests are bounded to
one small map (33, 23 tiles) plus a single portal probe on map 0.
"""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "dev-tools" / "nav-links"))

from navlinks import candidates, mesh  # noqa: E402
from navlinks.cli import main  # noqa: E402

MMAPS = REPO_ROOT / "data" / "mmaps"
# The runtime tree (`data/`) is a gitignored symlink: a worktree or slice checkout has no
# mmaps, and these tests exist to read the real files. Skip (with the reason) instead of
# failing, like the Voidspark reference SQL below; the main checkout still runs them in full.
needs_mmaps = unittest.skipUnless(
    (MMAPS / "0033.mmap").is_file(),
    f"{MMAPS} is the runtime tree (gitignored); run these from the main checkout",
)
SFK = 33  # Shadowfang Keep: 23 tiles, the smallest useful instance map
LINKS_SQL = (
    REPO_ROOT
    / "third-party-cores"
    / "Voidspark"
    / "sql"
    / "playerbot_v2"
    / "auxiliary"
    / "0005_nav_links_data.sql"
)
# The 0003 file carries one link whose `from` mouth sits 42y below the mesh: the
# row the write gate exists for.
LINKS_SQL_0003 = (
    REPO_ROOT
    / "third-party-cores"
    / "Voidspark"
    / "sql"
    / "playerbot_v2"
    / "auxiliary"
    / "0003_nav_links.sql"
)
# A shipped, owner-verified Shadowfang Keep link mouth (0005_nav_links_data.sql).
SFK_MOUTH = (-253.7, 2130.9, 75.3)
ROUTES_SAMPLE = (
    REPO_ROOT / "dev-tools" / "nav-links" / "samples" / "authored-mouths.jsonl"
)


@needs_mmaps
class TileLayoutTest(unittest.TestCase):
    def test_shipped_tile_has_the_documented_layout(self):
        tiles = sorted((MMAPS).glob(f"{SFK:04d}_*.mmtile"))
        self.assertTrue(tiles, f"no tiles under {MMAPS}")
        header, payload = mesh.read_tile(str(tiles[0]), keep_payload=True)
        # read_tile already asserts payload_size == the file's declared size; the
        # header fields below are the ones the reader consumes.
        self.assertEqual(header["magic"], mesh.DT_NAVMESH_MAGIC)
        self.assertEqual(header["version"], mesh.DT_NAVMESH_VERSION)
        self.assertGreater(header["poly_count"], 0)
        self.assertGreater(header["vert_count"], 0)
        self.assertIsNotNone(payload)
        # The polys live directly after the verts; every index must be in range
        # and every `neis` entry must be a neighbour, an external border, or 0.
        tile = mesh.MapMesh(str(MMAPS), SFK).tile(header["x"], header["y"])
        self.assertIsNotNone(tile)
        assert tile is not None
        for poly_verts, neis, _area, _ptype in tile.polys:
            for index in poly_verts:
                self.assertLess(index, header["vert_count"])
            self.assertGreaterEqual(len(poly_verts), 3)
            for neighbour in neis:
                if neighbour == 0 or neighbour & mesh.DT_EXT_LINK:
                    continue
                self.assertLess(neighbour - 1, header["poly_count"])

    def test_mmap_params_are_the_shipped_header(self):
        params = mesh.read_mmap_params(str(MMAPS / f"{SFK:04d}.mmap"))
        self.assertEqual(params["magic"], mesh.MMAP_MAGIC)
        self.assertEqual(params["version"], mesh.MMAP_VERSION)
        self.assertEqual(params["offmesh_connection_count"], 0)
        self.assertGreater(params["max_tiles"], 0)

    def test_payload_size_formula_matches_the_writer(self):
        # dtLink is 16 bytes because this fork defines DT_POLYREF64; the sum is
        # what pins that (a 12-byte dtLink comes up 4*maxLinkCount short).
        header = {
            "vert_count": 133,
            "poly_count": 95,
            "max_link_count": 436,
            "detail_mesh_count": 95,
            "detail_vert_count": 0,
            "detail_tri_count": 188,
            "bv_node_count": 190,
            "offmesh_con_count": 0,
        }
        self.assertEqual(mesh.payload_size(header), 16644)


@needs_mmaps
class AxisTransformTest(unittest.TestCase):
    def test_shipped_link_mouth_lands_inside_a_polygon(self):
        """Proves recast = (worldY, worldZ, worldX) against shipped authored data."""
        map_mesh = mesh.MapMesh(str(MMAPS), SFK)
        anchored = map_mesh.anchor(SFK_MOUTH)
        self.assertIsNotNone(anchored, "the shipped link mouth must be on the mesh")
        assert anchored is not None
        self.assertEqual(anchored.tile.x, 2)
        self.assertEqual(anchored.tile.y, 2)
        # The authored mouth is the owner's standing position, and the navmesh is
        # a voxelised surface (this map's tiles carry walkableHeight 1.6,
        # walkableClimb 0.533), so a hand-recorded position sits ~1y off the
        # surface: measured 1.033y here, 1.25y against the best-fit plane of the
        # same non-planar hexagon. What the test really pins is that the height
        # axis is not one of the other two (either wrong choice puts the mouth
        # tens of yards away or inside no polygon at all).
        self.assertLess(anchored.vertical_distance, 2.0)

    def test_reading_the_mouth_verbatim_finds_no_polygon(self):
        """The negative case: the WoW triple is not the navmesh frame."""
        map_mesh = mesh.MapMesh(str(MMAPS), SFK)
        tile = map_mesh.tile(2, 2)
        assert tile is not None
        px, pz = SFK_MOUTH[0], SFK_MOUTH[2]
        containing = [
            poly_index
            for poly_index, (poly_verts, _neis, _area, _ptype) in enumerate(tile.polys)
            if mesh._point_in_poly(px, pz, [tile.verts[i] for i in poly_verts])
        ]
        self.assertEqual(containing, [])


@needs_mmaps
class ValidatePairTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.map_mesh = mesh.MapMesh(str(MMAPS), SFK)
        cls.tile = cls.map_mesh.tile(2, 2)
        assert cls.tile is not None

    def _poly_centre_world(self, poly_index):
        recast = self.map_mesh.poly_centre((self.tile, poly_index))
        return mesh.recast_to_world(recast)

    def test_point_in_its_own_polygon_is_a_one_polygon_path(self):
        world = self._poly_centre_world(0)
        verdict = mesh.validate_pair(
            str(MMAPS), SFK, world, world, mesh=self.map_mesh
        )
        self.assertEqual(verdict.verdict, "NORMAL")
        self.assertEqual(verdict.polys, 1)
        self.assertTrue(verdict.anchored)

    def test_point_far_above_the_mesh_is_farfrompoly(self):
        world = self._poly_centre_world(0)
        high = (world[0], world[1], world[2] + 50.0)
        verdict = mesh.validate_pair(
            str(MMAPS), SFK, high, world, mesh=self.map_mesh
        )
        self.assertEqual(verdict.verdict, "FARFROMPOLY_START")
        self.assertIsNone(verdict.start)

    def test_cap_may_never_exceed_the_core_limit(self):
        world = self._poly_centre_world(0)
        with self.assertRaises(ValueError):
            mesh.validate_pair(
                str(MMAPS),
                SFK,
                world,
                world,
                cap=mesh.CORE_POLY_CAP + 1,
                mesh=self.map_mesh,
            )

    def test_border_portals_resolve_except_genuine_dangling_edges(self):
        """Every external border edge with a tile behind it should resolve.

        A poly can carry a border flag with no facing polygon in the neighbour
        tile (a drop-off or a sliver the neighbour's mesh never reaches) — Detour
        finds nothing there either, so those are expected. What must not happen
        is a border whose neighbour edge *is* there but stores the portal split
        differently (Detour may split one edge across several shorter ones), which
        an exact-edge lookup alone misses. Measured here: 11/1606 borders on map
        33 and 0/724 on map 47, all of the residual cases with the neighbour's
        nearest vertex >= 0.26y away.
        """
        for map_id, maximum_rate in ((33, 0.01), (47, 0.01)):
            map_mesh = mesh.MapMesh(str(MMAPS), map_id)
            checked = 0
            unresolved = 0
            for key in sorted(map_mesh.index):
                tile = map_mesh.tile(*key)
                if tile is None:
                    continue
                for poly_index, (poly_verts, neis, _area, _ptype) in enumerate(tile.polys):
                    for edge in range(len(poly_verts)):
                        neighbour = neis[edge]
                        if not neighbour & mesh.DT_EXT_LINK:
                            continue
                        direction = neighbour & 0xFF
                        dx, dy = mesh.TILE_DIRS[direction]
                        if (tile.ref.x + dx, tile.ref.y + dy) not in map_mesh.index:
                            continue
                        checked += 1
                        targets, _by_direction = map_mesh._portal_targets(
                            tile, poly_index, edge, direction
                        )
                        if not targets:
                            unresolved += 1
            self.assertGreater(checked, 100)
            self.assertLessEqual(
                unresolved / checked,
                maximum_rate,
                f"map {map_id}: {unresolved}/{checked} borders unresolved",
            )

    def test_split_border_edge_still_resolves(self):
        """A border stored as one edge here and two shorter ones there.

        With the exact-edge lookup alone this portal is missed (it is one of the
        residual cases the rate test above tolerates); the overlap path in
        `_portal_targets` must find it.
        """
        map_mesh = mesh.MapMesh(str(MMAPS), SFK)
        tile = map_mesh.tile(1, 0)
        assert tile is not None
        # The polygon index changes with every mmaps extraction (454 before build
        # 70391, 409 after), so locate the border edge whose exact key is absent
        # from the neighbour tile instead of pinning it.
        found = None
        for poly_index, (verts, neis, _area, _ptype) in enumerate(tile.polys):
            for edge, neighbour in enumerate(neis):
                if not neighbour & mesh.DT_EXT_LINK:
                    continue
                dx, dy = mesh.TILE_DIRS[neighbour & 0xFF]
                other = map_mesh.tile(tile.ref.x + dx, tile.ref.y + dy)
                a = tile.verts[verts[edge]]
                b = tile.verts[verts[(edge + 1) % len(verts)]]
                if other is not None and mesh._edge_key(a, b) not in other.edges:
                    found = (poly_index, edge, neighbour & 0xFF)
        self.assertIsNotNone(found, "tile(1,0) has no split border edge to test")
        targets, by_direction = map_mesh._portal_targets(tile, *found)
        self.assertTrue(targets, "the split border portal did not resolve")
        self.assertTrue(by_direction)

    def test_cross_tile_portal_resolves_and_makes_a_two_polygon_path(self):
        """The riskiest logic: a Detour border edge must reach its neighbour tile."""
        map_mesh = mesh.MapMesh(str(MMAPS), 0)
        found = None
        for key in sorted(map_mesh.index):
            tile = map_mesh.tile(*key)
            if tile is None:
                continue
            for poly_index, (_verts, neis, _area, _ptype) in enumerate(tile.polys):
                for edge, neighbour in enumerate(neis):
                    if not neighbour & mesh.DT_EXT_LINK:
                        continue
                    targets, by_direction = map_mesh._portal_targets(
                        tile, poly_index, edge, neighbour & 0xFF
                    )
                    if targets and by_direction:
                        # skip intra-layer links in the same grid cell
                        other = targets[0][0]
                        if (other.ref.x, other.ref.y) != (tile.ref.x, tile.ref.y):
                            found = (tile, poly_index, other, targets[0][1])
                            break
                if found:
                    break
            if found:
                break
        self.assertIsNotNone(found, "no resolvable border portal found on map 0")
        assert found is not None
        first, first_poly, second, second_poly = found
        start = mesh.recast_to_world(map_mesh.poly_centre((first, first_poly)))
        end = mesh.recast_to_world(map_mesh.poly_centre((second, second_poly)))
        verdict = mesh.validate_pair(str(MMAPS), 0, start, end, mesh=map_mesh)
        self.assertEqual(verdict.verdict, "NORMAL")
        self.assertEqual(verdict.polys, 2)
        self.assertGreaterEqual(verdict.tiles_loaded, 2)
        self.assertEqual(verdict.portals_unresolved, 0)


@needs_mmaps
class CandidatesTest(unittest.TestCase):
    def test_reads_shipped_link_rows(self):
        if not LINKS_SQL.exists():
            self.skipTest(f"{LINKS_SQL} is a gitignored reference checkout")
        pairs = candidates.load_links(str(LINKS_SQL))
        self.assertEqual(len(pairs), 3)
        self.assertEqual(pairs[0].map_id, 43)
        self.assertEqual(pairs[0].kind, "link")
        self.assertAlmostEqual(pairs[0].start[0], 0.0, places=3)
        self.assertEqual(pairs[1].map_id, 33)
        self.assertAlmostEqual(pairs[1].start[0], -253.7, places=3)

    def test_route_steps_become_consecutive_pairs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "routes.jsonl")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(
                    json.dumps(
                        {
                            "route": "demo",
                            "map": 33,
                            "points": [
                                [-253.7, 2130.9, 75.3],
                                [-256.1, 2117.1, 81.3],
                            ],
                        }
                    )
                    + "\n"
                )
                handle.write(
                    json.dumps({"route": "demo2", "map": 33, "x": 1.0, "y": 2.0}) + "\n"
                )
                handle.write(
                    json.dumps(
                        {
                            "route": "demo2",
                            "map": 33,
                            "x": 3.0,
                            "y": 4.0,
                            "order": 2,
                        }
                    )
                    + "\n"
                )
            pairs = candidates.load_routes(path)
        self.assertEqual(len(pairs), 2)
        self.assertEqual(pairs[0].kind, "route")
        self.assertEqual(pairs[0].map_id, 33)
        self.assertTrue(pairs[0].start_z_known)
        # the guide-style record carries x/y only
        self.assertFalse(pairs[1].start_z_known)
        self.assertFalse(pairs[1].end_z_known)


@needs_mmaps
class WriteSetTest(unittest.TestCase):
    """`--write` (item 224's authoring half): a set is written whole, or not at all."""

    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_an_unanchored_mouth_refuses_the_whole_set(self):
        if not LINKS_SQL_0003.exists():
            self.skipTest(f"{LINKS_SQL_0003} is a gitignored reference checkout")
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "a.sql")
            code, _, err = self._run(
                [
                    "--links",
                    str(LINKS_SQL_0003),
                    "--mmaps",
                    str(MMAPS),
                    "--write",
                    target,
                ]
            )
            self.assertEqual(code, 1)
            self.assertIn("UNANCHORED", err)
            self.assertIn("Nothing was written", err)
            # neither the target nor the temporary file beside it may survive
            self.assertEqual(os.listdir(tmp), [])

    def test_a_validated_set_is_written_and_reads_back_identically(self):
        if not LINKS_SQL.exists():
            self.skipTest(f"{LINKS_SQL} is a gitignored reference checkout")
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "c.sql")
            code, out, _ = self._run(
                [
                    "--links",
                    str(LINKS_SQL),
                    "--mmaps",
                    str(MMAPS),
                    "--write",
                    target,
                    "--quiet",
                ]
            )
            self.assertEqual(code, 0)
            self.assertIn(f"wrote {target}", out)
            text = Path(target).read_text(encoding="utf-8")
            self.assertIn("INSERT INTO `bot_nav_link`", text)
            self.assertIn("ON DUPLICATE KEY UPDATE", text)
            self.assertIn("AS `new`", text)
            # The file is a candidate set of the same shape it reads: every
            # authored column survives the write.
            source = candidates.load_links(str(LINKS_SQL))
            emitted = candidates.load_links(target)
            self.assertEqual(len(emitted), len(source))
            self.assertGreater(len(emitted), 1)
            fields = ("map_id", "start", "end", "radius", "bidirectional",
                      "link_kind", "comment", "verified", "created_by")
            self.assertEqual(
                [tuple(getattr(pair, field) for field in fields) for pair in emitted],
                [tuple(getattr(pair, field) for field in fields) for pair in source],
            )

    def test_write_refuses_to_reuse_a_file(self):
        if not LINKS_SQL.exists():
            self.skipTest(f"{LINKS_SQL} is a gitignored reference checkout")
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "c.sql")
            argv = [
                "--links",
                str(LINKS_SQL),
                "--mmaps",
                str(MMAPS),
                "--write",
                target,
                "--quiet",
            ]
            self.assertEqual(self._run(argv)[0], 0)
            first = Path(target).read_text(encoding="utf-8")
            code, _, err = self._run(argv)
            self.assertEqual(code, 1)
            self.assertIn("is never reused", err)
            self.assertEqual(Path(target).read_text(encoding="utf-8"), first)

    def test_strict_writes_only_what_topology_requires(self):
        """The shipped map-43 row is REDUNDANT: the mesh already routes it."""
        if not LINKS_SQL.exists():
            self.skipTest(f"{LINKS_SQL} is a gitignored reference checkout")
        with tempfile.TemporaryDirectory() as tmp:
            loose = os.path.join(tmp, "loose.sql")
            strict = os.path.join(tmp, "strict.sql")
            self.assertEqual(
                self._run(
                    ["--links", str(LINKS_SQL), "--map", "43", "--mmaps", str(MMAPS),
                     "--write", loose, "--quiet"]
                )[0],
                0,
            )
            code, _, err = self._run(
                ["--links", str(LINKS_SQL), "--map", "43", "--mmaps", str(MMAPS),
                 "--write", strict, "--strict", "--quiet"]
            )
            self.assertEqual(code, 1)
            self.assertIn("REDUNDANT", err)
            self.assertFalse(os.path.exists(strict))

    def test_a_route_pair_has_no_table_to_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "routes.sql")
            with self.assertRaises(SystemExit) as raised:
                self._run(
                    ["--routes", str(ROUTES_SAMPLE), "--mmaps", str(MMAPS),
                     "--write", target]
                )
            self.assertEqual(raised.exception.code, 2)
            self.assertEqual(os.listdir(tmp), [])

    def test_a_quote_in_an_authored_comment_is_escaped(self):
        with tempfile.TemporaryDirectory() as tmp:
            candidate = os.path.join(tmp, "candidate.json")
            Path(candidate).write_text(
                json.dumps(
                    [
                        {
                            "map_id": SFK,
                            "from_x": -253.7,
                            "from_y": 2130.9,
                            "from_z": 75.3,
                            "to_x": -256.1,
                            "to_y": 2117.1,
                            "to_z": 81.3,
                            "radius": 10,
                            "bidirectional": 1,
                            "kind": "climb",
                            "comment": "bot's SFK climb",
                            "verified": 1,
                            "created_by": "owner",
                        }
                    ]
                ),
                encoding="utf-8",
            )
            target = os.path.join(tmp, "d.sql")
            code, _, _ = self._run(
                ["--links", candidate, "--mmaps", str(MMAPS), "--write", target]
            )
            self.assertEqual(code, 0)
            text = Path(target).read_text(encoding="utf-8")
            self.assertIn("'bot''s SFK climb'", text)
            # numbers stay numbers (an index on a quoted '1' would be a defect)
            self.assertIn(", 10, 1, 'climb',", text)


@needs_mmaps
class ReportWritesNothingTest(unittest.TestCase):
    def test_report_mode_creates_no_file(self):
        if not LINKS_SQL.exists():
            self.skipTest(f"{LINKS_SQL} is a gitignored reference checkout")
        with tempfile.TemporaryDirectory() as tmp:
            previous = os.getcwd()
            os.chdir(tmp)
            try:
                buffer = io.StringIO()
                with contextlib.redirect_stdout(buffer):
                    code = main(
                        [
                            "--links",
                            str(LINKS_SQL),
                            "--map",
                            str(SFK),
                            "--mmaps",
                            str(MMAPS),
                            "--validate",
                        ]
                    )
                self.assertEqual(os.listdir(tmp), [])
                self.assertIn("nav-links validate mode", buffer.getvalue())
                self.assertIn("nothing was written", buffer.getvalue())
                self.assertEqual(code, 0)
            finally:
                os.chdir(previous)


class OffMeshTest(unittest.TestCase):
    """`read_offmesh` / `--offmesh` against a synthetic one-link tile (no shipped tile has links)."""

    @staticmethod
    def _tile_bytes(area: int, bidir: bool) -> bytes:
        import struct

        # dtMeshHeader: 2 verts, 1 off-mesh polygon (index 0), 1 connection, nothing else.
        header = struct.pack("<6i", mesh.DT_NAVMESH_MAGIC, mesh.DT_NAVMESH_VERSION, 5, 5, 0, 0)
        header += struct.pack("<4i", 1, 2, 0, 0)  # polys, verts, links, detail meshes
        header += struct.pack("<5i", 0, 0, 0, 1, 0)  # detail verts/tris, bv, offmesh count, base
        header += struct.pack("<3f", 0.0, 0.0, 0.0)  # walkable height/radius/climb
        header += struct.pack("<3f", 0.0, 0.0, 0.0) + struct.pack("<3f", 1.0, 1.0, 1.0)
        header += struct.pack("<f", 0.0)  # bvQuantFactor
        header = header.ljust(mesh.MESH_HEADER_SIZE, b"\0")
        # world from (1175, 3203, 51.4) to (1094.2, 3186.1, 28.8) -> recast (y, z, x)
        src = mesh.world_to_recast((1175.0, 3203.0, 51.4))
        dst = mesh.world_to_recast((1094.2, 3186.1, 28.8))
        verts = struct.pack("<6f", *src, *dst)
        flags = 1 << (11 - area)
        poly = struct.pack("<I6H6HHBB", 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, flags, 2, area | (1 << 6))
        con = struct.pack("<6f", *src, *dst) + struct.pack("<fHBBI", 2.0, 0, 1 if bidir else 0, 0xFF, 876)
        payload = header + verts + poly + con
        tile_header = struct.pack("<4I", mesh.MMAP_MAGIC, mesh.DT_NAVMESH_VERSION, mesh.MMAP_VERSION, len(payload))
        return tile_header + b"\0\0\0\0" + payload

    def test_reads_link_kind_direction_and_world_points(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "1481_05_05.mmtile")
            Path(path).write_bytes(self._tile_bytes(area=5, bidir=False))
            links = mesh.read_offmesh(path)
            self.assertEqual(len(links), 1)
            link = links[0]
            self.assertEqual(link["kind"], "glide")
            self.assertFalse(link["bidirectional"])
            self.assertEqual(link["flags"], 0x40)
            self.assertEqual(link["user_id"], 876)
            for got, want in zip(link["from"], (1175.0, 3203.0, 51.4)):
                self.assertAlmostEqual(got, want, places=3)
            for got, want in zip(link["to"], (1094.2, 3186.1, 28.8)):
                self.assertAlmostEqual(got, want, places=3)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main(["--offmesh", "--map", "1481", "--mmaps", tmp])
            self.assertEqual(code, 0)
            self.assertIn("links 1481: 1", out.getvalue())
            self.assertIn("glide  one-way", out.getvalue())

    def test_offmesh_needs_map(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["--offmesh"])


class RoutesLoaderTest(unittest.TestCase):
    def test_map_zero_and_zless_array_point(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "r.jsonl")
            Path(path).write_text(
                json.dumps({"route": "a", "map": 0, "points": [[-9800.0, -930.0, 46.0], [-9788.0, -933.0]]}) + "\n"
            )
            pairs = candidates.load_routes(path)
            self.assertEqual(len(pairs), 1)
            self.assertEqual(pairs[0].map_id, 0)
            self.assertFalse(pairs[0].end_z_known)

    def test_missing_map_is_named(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "r.jsonl")
            Path(path).write_text(json.dumps({"route": "a", "points": [[1, 2, 3], [4, 5, 6]]}) + "\n")
            with self.assertRaisesRegex(ValueError, "no map or map_id"):
                candidates.load_routes(path)


if __name__ == "__main__":
    unittest.main()
