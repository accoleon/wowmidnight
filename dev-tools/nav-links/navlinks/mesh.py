"""Offline mmap (Detour navmesh) reader and pair validator.

Reads TrinityCore's shipped `data/mmaps` files directly, with no Detour, no C++
and no server. The binary layout below is transcribed from this tree:

* `trinitycore/src/common/mmaps_common/MMapDefines.h:29`  `MmapNavMeshHeader`
  (40 bytes: MMAP magic, version, `dtNavMeshParams`, offmesh count);
  `:41` `MmapTileHeader` (20 bytes: magic, dtNavMesh version, mmap version,
  `size`, `usesLiquids`, 3 padding bytes).
* `trinitycore/src/common/mmaps_common/Generator/TileBuilder.cpp:480-486` — the
  tile file is exactly `MmapTileHeader` + `tileResult.data` (`header.size`
  bytes), nothing else.
* `trinitycore/dep/recastnavigation/Detour/Source/DetourNavMesh.cpp:974-996` —
  the payload is `dtMeshHeader` then the 4-byte-aligned arrays
  verts, polys, links, detailMeshes, detailVerts, detailTris, bvTree,
  offMeshCons. `dtLink` is **16** bytes here because this fork sets
  `DT_POLYREF64` (`Detour/Include/DetourNavMesh.h`, hunk of
  `dep/recastnavigation/recastnavigation.diff`); that is the only reason the
  section sum would otherwise come up short.
* `DetourNavMesh.cpp:543-549` — a `dtPoly.neis` entry of 0 is "no neighbour",
  else the **same-tile** neighbour polygon index is `neis - 1`; a set
  `DT_EXT_LINK` (0x8000) bit marks a tile border whose neighbour direction is
  `neis & 0xff` (`DetourNavMesh.cpp:404-415`), and the direction → tile offset
  table is `DetourNavMesh.cpp:1069-1085`.
* Recast axes: the generator feeds Recast `(worldY, worldZ, worldX)`
  (`Generator/TerrainBuilder.cpp:797-799` for off-mesh points; the same
  transform for the solid verts) and derives the Detour tile indices from the
  Recast XZ bounds (`Generator/TileBuilder.cpp:366-367`), so a WoW world point
  `(x, y, z)` maps to Recast `(y, z, x)` and Detour's height axis is index 1.

The reader only consumes the header, the vertices and the polygons — the arrays
that carry the topology needed to answer "can a unit walk from A to B". The
validator is deliberately read-only: it never writes a DB row, a file or the
mmaps.

Cost: a map is indexed by reading 120 bytes per tile (header only); tile bodies
are loaded lazily, and only the tiles a search actually touches.
"""

from __future__ import annotations

import glob
import os
import struct
from dataclasses import dataclass, field
from typing import Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

MMAP_MAGIC = 0x4D4D4150  # 'MMAP', MMapDefines.h:24
MMAP_VERSION = 16  # MMapDefines.h:25
DT_NAVMESH_MAGIC = 0x444E4156  # 'DNAV', DetourNavMesh.h:82
DT_NAVMESH_VERSION = 7  # DetourNavMesh.h:85
DT_EXT_LINK = 0x8000  # DetourNavMesh.h:97
VERT_PER_POLY = 6  # DetourNavMesh.h:73

TILE_HEADER_SIZE = 20  # sizeof(MmapTileHeader)
MESH_HEADER_SIZE = 100  # dtAlign4(sizeof(dtMeshHeader))
DT_POLY_SIZE = 32  # firstLink + verts[6] + neis[6] + flags + 2 bytes
DT_LINK_SIZE = 16  # DT_POLYREF64: dtPolyRef is 8 bytes
DT_POLY_DETAIL_SIZE = 12  # dtAlign4(sizeof(dtPolyDetail)=10)
DT_BV_NODE_SIZE = 16
DT_OFFMESH_CON_SIZE = 36  # pos[6], rad, poly (u16), flags, side, userId (u32)
DT_OFFMESH_CON_BIDIR = 1  # DetourNavMesh.h DT_OFFMESH_CON_BIDIR
# Off-mesh link kinds by NavArea (the bots link file's area field).
OFFMESH_KINDS = {7: "jump", 6: "drop", 5: "glide"}

# DetourNavMesh.cpp:1069-1085 `getNeighbourTilesAt`.
TILE_DIRS: Dict[int, Tuple[int, int]] = {
    0: (1, 0),
    1: (1, 1),
    2: (0, 1),
    3: (-1, 1),
    4: (-1, 0),
    5: (-1, -1),
    6: (0, -1),
    7: (1, -1),
}

# `PathGenerator.h:37 #define MAX_PATH_LENGTH 74`, mirrored from the core.
# NEVER raise this: Voidspark tried 256 and froze the world thread
# (the reference's "Do NOT raise MAX_PATH_LENGTH" warning). The validator refuses to run with a larger cap.
CORE_POLY_CAP = 74

# `distToStartPoly > 7.0f` in `PathGenerator.cpp:219-221` is the core's own
# "far from poly" boundary; the default tolerance mirrors it.
CORE_FAR_FROM_POLY = 7.0


class MeshFormatError(Exception):
    """The file does not look like a TrinityCore mmap for this reader."""


def world_to_recast(point: Sequence[float]) -> Tuple[float, float, float]:
    """WoW `(x, y, z)` -> Recast/Detour `(a0, height, a2)`.

    TerrainBuilder pushes vmap vertices in this order, so the navmesh's polygon
    plane is axes (0, 2) and axis 1 is the height.
    """
    return (point[1], point[2], point[0])


def recast_to_world(point: Sequence[float]) -> Tuple[float, float, float]:
    """The inverse of `world_to_recast` (`(a0, h, a2)` -> WoW `(x, y, z)`)."""
    return (point[2], point[0], point[1])


@dataclass(frozen=True)
class TileRef:
    """A tile identified the way Detour knows it: the header's grid index."""

    x: int
    y: int
    path: str
    bmin: Tuple[float, float, float]
    bmax: Tuple[float, float, float]

    @property
    def name(self) -> str:
        return os.path.basename(self.path)


@dataclass
class Tile:
    ref: TileRef
    verts: List[Tuple[float, float, float]]
    # per polygon: vertex indices, neis[6], area id, polygon type
    polys: List[Tuple[Tuple[int, ...], Tuple[int, ...], int, int]]
    # exact edge key -> (poly index, edge index); the fast path for a portal
    # whose edge matches a neighbour edge one-for-one
    edges: Dict[Tuple[Tuple[int, ...], Tuple[int, ...]], Tuple[int, int]] = field(
        default_factory=dict
    )
    # coarse grid cell -> [(poly index, edge index, p, q)] so a portal can find
    # the neighbour edges that only *partially* overlap it. Detour does the same
    # in `findConnectingPolys`: one edge can face several shorter ones, so an
    # exact-edge lookup alone misses borders.
    cell_size: float = 4.0
    cells: Dict[Tuple[int, int], List[Tuple[int, int, Tuple[float, float, float], Tuple[float, float, float]]]] = field(
        default_factory=dict
    )

    def _cell_of(self, x: float, z: float) -> Tuple[int, int]:
        return (int(x // self.cell_size), int(z // self.cell_size))

    def build_cells(self) -> None:
        if self.cells:
            return
        for poly_index, (poly_verts, _neis, _area, _ptype) in enumerate(self.polys):
            count = len(poly_verts)
            for edge in range(count):
                p = self.verts[poly_verts[edge]]
                q = self.verts[poly_verts[(edge + 1) % count]]
                # A 4y cell is far smaller than a polygon, so registering the
                # edge in the cells its midpoint touches plus its endpoints'
                # cells keeps the candidate list small.
                keys = {
                    self._cell_of((p[0] + q[0]) / 2, (p[2] + q[2]) / 2),
                    self._cell_of(p[0], p[2]),
                    self._cell_of(q[0], q[2]),
                }
                for key in keys:
                    self.cells.setdefault(key, []).append((poly_index, edge, p, q))

    def edges_near(
        self, a: Tuple[float, float, float], b: Tuple[float, float, float], margin: int = 1
    ) -> List[Tuple[int, int, Tuple[float, float, float], Tuple[float, float, float]]]:
        """Edges whose cells lie within `margin` cells of the segment a-b."""
        self.build_cells()
        samples = {(int((a[0] + (b[0] - a[0]) * t) // self.cell_size),
                    int((a[2] + (b[2] - a[2]) * t) // self.cell_size))
                   for t in (0.0, 0.25, 0.5, 0.75, 1.0)}
        found = []
        seen = set()
        for cell_x, cell_z in samples:
            for dx in range(-margin, margin + 1):
                for dz in range(-margin, margin + 1):
                    for entry in self.cells.get((cell_x + dx, cell_z + dz), ()):
                        key = (entry[0], entry[1])
                        if key in seen:
                            continue
                        seen.add(key)
                        found.append(entry)
        return found


def _align4(value: int) -> int:
    return (value + 3) // 4 * 4


def read_mmap_params(path: str) -> Dict[str, object]:
    """Read `<map>.mmap`: the navmesh parameters and the off-mesh count."""
    with open(path, "rb") as handle:
        raw = handle.read()
    if len(raw) < 40:
        raise MeshFormatError(f"{path}: shorter than MmapNavMeshHeader")
    magic, version = struct.unpack_from("<II", raw, 0)
    if magic != MMAP_MAGIC:
        raise MeshFormatError(f"{path}: bad mmap magic {magic:#x}")
    if version != MMAP_VERSION:
        raise MeshFormatError(f"{path}: mmap version {version} != {MMAP_VERSION}")
    return {
        "magic": magic,
        "version": version,
        "orig": struct.unpack_from("<3f", raw, 8),
        "tile_width": struct.unpack_from("<f", raw, 20)[0],
        "tile_height": struct.unpack_from("<f", raw, 24)[0],
        "max_tiles": struct.unpack_from("<i", raw, 28)[0],
        "offmesh_connection_count": struct.unpack_from("<I", raw, 36)[0],
    }


def _parse_mesh_header(blob: bytes) -> Dict[str, int]:
    if len(blob) < MESH_HEADER_SIZE:
        raise MeshFormatError("tile payload shorter than dtMeshHeader")
    (
        magic,
        version,
        tile_x,
        tile_y,
        layer,
        _user_id,
    ) = struct.unpack_from("<6i", blob, 0)
    if magic != DT_NAVMESH_MAGIC:
        raise MeshFormatError(f"bad tile magic {magic:#x} (expected DNAV)")
    if version != DT_NAVMESH_VERSION:
        raise MeshFormatError(
            f"tile version {version} != DT_NAVMESH_VERSION {DT_NAVMESH_VERSION}"
        )
    (
        poly_count,
        vert_count,
        max_link_count,
        detail_mesh_count,
    ) = struct.unpack_from("<4i", blob, 24)
    (
        detail_vert_count,
        detail_tri_count,
        bv_node_count,
        offmesh_con_count,
        offmesh_base,
    ) = struct.unpack_from("<5i", blob, 40)
    bmin = struct.unpack_from("<3f", blob, 72)
    bmax = struct.unpack_from("<3f", blob, 84)
    return {
        "magic": magic,
        "version": version,
        "x": tile_x,
        "y": tile_y,
        "layer": layer,
        "poly_count": poly_count,
        "vert_count": vert_count,
        "max_link_count": max_link_count,
        "detail_mesh_count": detail_mesh_count,
        "detail_vert_count": detail_vert_count,
        "detail_tri_count": detail_tri_count,
        "bv_node_count": bv_node_count,
        "offmesh_con_count": offmesh_con_count,
        "offmesh_base": offmesh_base,
        "bmin": bmin,  # type: ignore[dict-item]
        "bmax": bmax,  # type: ignore[dict-item]
    }


def payload_size(header: Dict[str, int]) -> int:
    """The exact payload size the layout above implies, for the size assertion."""
    return (
        MESH_HEADER_SIZE
        + _align4(12 * header["vert_count"])
        + _align4(DT_POLY_SIZE * header["poly_count"])
        + _align4(DT_LINK_SIZE * header["max_link_count"])
        + _align4(DT_POLY_DETAIL_SIZE * header["detail_mesh_count"])
        + _align4(12 * header["detail_vert_count"])
        + _align4(4 * header["detail_tri_count"])
        + _align4(DT_BV_NODE_SIZE * header["bv_node_count"])
        + _align4(DT_OFFMESH_CON_SIZE * header["offmesh_con_count"])
    )


def read_tile(path: str, keep_payload: bool = False) -> Tuple[Dict[str, int], Optional[bytes]]:
    """Read one `.mmtile`. With `keep_payload=False` only the header is parsed."""
    with open(path, "rb") as handle:
        outer = handle.read(TILE_HEADER_SIZE)
        if len(outer) != TILE_HEADER_SIZE:
            raise MeshFormatError(f"{path}: shorter than MmapTileHeader")
        magic, dt_version, mmap_version, size = struct.unpack_from("<4I", outer, 0)
        if magic != MMAP_MAGIC:
            raise MeshFormatError(f"{path}: bad tile file magic {magic:#x}")
        if mmap_version != MMAP_VERSION:
            raise MeshFormatError(
                f"{path}: mmap version {mmap_version} != {MMAP_VERSION}"
            )
        if dt_version != DT_NAVMESH_VERSION:
            raise MeshFormatError(
                f"{path}: detour version {dt_version} != {DT_NAVMESH_VERSION}"
            )
        payload = handle.read(size)
        if len(payload) != size:
            raise MeshFormatError(f"{path}: truncated payload ({len(payload)}/{size})")
    header = _parse_mesh_header(payload)
    expected = payload_size(header)
    if expected != size:
        # The layout is pinned by the tests; a mismatch means the vendored Detour
        # or the generator changed and this reader must be revisited.
        raise MeshFormatError(
            f"{path}: payload size {size} != layout sum {expected} "
            f"(poly={header['poly_count']} vert={header['vert_count']} "
            f"link={header['max_link_count']})"
        )
    return header, (payload if keep_payload else None)


def read_offmesh(path: str) -> List[Dict[str, object]]:
    """The off-mesh connections stored in one `.mmtile`, in world coordinates.

    Each connection owns the polygon `offmesh_base + i`; its area (the link kind)
    and flags are read from that polygon.
    """
    header, payload = read_tile(path, keep_payload=True)
    count = header["offmesh_con_count"]
    if not count or payload is None:
        return []
    poly_offset = MESH_HEADER_SIZE + _align4(12 * header["vert_count"])
    offset = (
        poly_offset
        + _align4(DT_POLY_SIZE * header["poly_count"])
        + _align4(DT_LINK_SIZE * header["max_link_count"])
        + _align4(DT_POLY_DETAIL_SIZE * header["detail_mesh_count"])
        + _align4(12 * header["detail_vert_count"])
        + _align4(4 * header["detail_tri_count"])
        + _align4(DT_BV_NODE_SIZE * header["bv_node_count"])
    )
    links: List[Dict[str, object]] = []
    for i in range(count):
        base = offset + DT_OFFMESH_CON_SIZE * i
        pos = struct.unpack_from("<6f", payload, base)
        rad, poly, con_flags, side, user_id = struct.unpack_from("<fHBBI", payload, base + 24)
        poly_base = poly_offset + DT_POLY_SIZE * poly
        poly_flags = struct.unpack_from("<H", payload, poly_base + 28)[0]
        area = struct.unpack_from("<B", payload, poly_base + 31)[0] & 0x3F
        links.append(
            {
                "tile": (header["x"], header["y"]),
                "from": recast_to_world(pos[0:3]),
                "to": recast_to_world(pos[3:6]),
                "radius": rad,
                "area": area,
                "kind": OFFMESH_KINDS.get(area, f"area{area}"),
                "flags": poly_flags,
                "bidirectional": bool(con_flags & DT_OFFMESH_CON_BIDIR),
                "side": side,
                "user_id": user_id,
            }
        )
    return links


def _decode_tile(header: Dict[str, int], payload: bytes, ref: TileRef) -> Tile:
    vert_offset = MESH_HEADER_SIZE
    poly_offset = vert_offset + _align4(12 * header["vert_count"])
    verts = [
        struct.unpack_from("<3f", payload, vert_offset + 12 * i)
        for i in range(header["vert_count"])
    ]
    polys: List[Tuple[Tuple[int, ...], Tuple[int, ...], int, int]] = []
    for i in range(header["poly_count"]):
        base = poly_offset + DT_POLY_SIZE * i
        # dtPoly: firstLink, verts[6], neis[6], flags, vertCount, areaAndtype
        fields = struct.unpack_from("<I6H6HHBB", payload, base)
        poly_verts = fields[1 : 1 + VERT_PER_POLY][: fields[14]]
        neis = tuple(fields[7 : 7 + VERT_PER_POLY])
        area_and_type = fields[15]
        polys.append(
            (
                tuple(poly_verts),
                neis,
                area_and_type & 0x3F,
                area_and_type >> 6,
            )
        )
    tile = Tile(ref=ref, verts=verts, polys=polys)
    for poly_index, (poly_verts, _neis, _area, _ptype) in enumerate(polys):
        count = len(poly_verts)
        for edge in range(count):
            a = poly_verts[edge]
            b = poly_verts[(edge + 1) % count]
            tile.edges[_edge_key(verts[a], verts[b])] = (poly_index, edge)
    return tile


def _edge_key(
    a: Sequence[float], b: Sequence[float], places: int = 2
) -> Tuple[Tuple[int, ...], Tuple[int, ...]]:
    """A tile-border edge key, endpoint-order independent.

    Border vertices are clipped at the same heightfield coordinates on both
    sides of a tile boundary, so the positions agree to the millimetre; the key
    rounds to centimetres so a last-bit difference cannot hide a portal.
    """
    first = (round(a[0], places), round(a[1], places), round(a[2], places))
    second = (round(b[0], places), round(b[1], places), round(b[2], places))
    return (first, second) if first <= second else (second, first)


@dataclass
class Anchored:
    """The polygon a query point snapped to."""

    tile: TileRef
    poly_index: int
    vertical_distance: float
    ambiguous: int


@dataclass
class Verdict:
    verdict: str
    reason: str
    start: Optional[Anchored] = None
    end: Optional[Anchored] = None
    polys: int = 0
    length: float = 0.0
    tiles_loaded: int = 0
    portals_unresolved: int = 0
    portals_mismatched: int = 0

    @property
    def anchored(self) -> bool:
        return self.start is not None and self.end is not None


def _line_distance(
    point: Sequence[float], a: Sequence[float], b: Sequence[float]
) -> float:
    """Perpendicular distance from `point` to the infinite line through a-b (XZ)."""
    px, pz = point[0], point[2]
    ax, az = a[0], a[2]
    bx, bz = b[0], b[2]
    dx, dz = bx - ax, bz - az
    length = (dx * dx + dz * dz) ** 0.5
    if length <= 0.0:
        return ((px - ax) ** 2 + (pz - az) ** 2) ** 0.5
    return abs((px - ax) * dz - (pz - az) * dx) / length


def _edge_overlaps(
    a: Sequence[float],
    b: Sequence[float],
    p: Sequence[float],
    q: Sequence[float],
    tolerance: float = 0.05,
) -> bool:
    """True when the neighbour edge p-q overlaps the portal segment a-b.

    This is Detour's `findConnectingPolys` relation: both endpoints of the
    neighbour edge must lie on the portal's *line* (the tiles are clipped at the
    same boundary, and the neighbour edge may be longer than the portal) and the
    two intervals must overlap.
    """
    if _line_distance(p, a, b) > tolerance or _line_distance(q, a, b) > tolerance:
        return False

    def parameter(point: Sequence[float]) -> float:
        dx = b[0] - a[0]
        dz = b[2] - a[2]
        length_sq = dx * dx + dz * dz
        if length_sq <= 0.0:
            return 0.0
        return ((point[0] - a[0]) * dx + (point[2] - a[2]) * dz) / length_sq

    low = min(parameter(p), parameter(q))
    high = max(parameter(p), parameter(q))
    return high > -tolerance and low < 1.0 + tolerance


class MapMesh:
    """A map's tiles, indexed by header (cheap) and loaded on demand."""

    def __init__(self, mmap_dir: str, map_id: int):
        self.mmap_dir = mmap_dir
        self.map_id = map_id
        pattern = os.path.join(mmap_dir, f"{map_id:04d}_*.mmtile")
        self.paths = sorted(glob.glob(pattern))
        if not self.paths:
            raise FileNotFoundError(f"no tiles for map {map_id} under {mmap_dir}")
        self.index: Dict[Tuple[int, int], TileRef] = {}
        for path in self.paths:
            header, _ = read_tile(path)
            ref = TileRef(
                x=header["x"],
                y=header["y"],
                path=path,
                bmin=header["bmin"],  # type: ignore[arg-type]
                bmax=header["bmax"],  # type: ignore[arg-type]
            )
            self.index[(ref.x, ref.y)] = ref
        self._tiles: Dict[Tuple[int, int], Tile] = {}
        self.portals_unresolved = 0
        self.portals_mismatched = 0

    # -- tile access ---------------------------------------------------------
    def tile(self, x: int, y: int) -> Optional[Tile]:
        key = (x, y)
        if key in self._tiles:
            return self._tiles[key]
        ref = self.index.get(key)
        if ref is None:
            return None
        header, payload = read_tile(ref.path, keep_payload=True)
        tile = _decode_tile(header, payload or b"", ref)
        self._tiles[key] = tile
        return tile

    def tiles_for_point(self, recast: Sequence[float]) -> Iterator[TileRef]:
        for ref in self.index.values():
            if (
                ref.bmin[0] - 1.0 <= recast[0] <= ref.bmax[0] + 1.0
                and ref.bmin[2] - 1.0 <= recast[2] <= ref.bmax[2] + 1.0
            ):
                yield ref

    # -- anchoring -----------------------------------------------------------
    def anchor(
        self,
        point: Sequence[float],
        tolerance: float = CORE_FAR_FROM_POLY,
        z_known: bool = True,
    ) -> Optional[Anchored]:
        """Snap a WoW world point to the closest polygon within `tolerance`.

        With `z_known` the point is authoritative: the poly must lie within
        `tolerance` yards above/below it (the core's own far-from-poly rule) and
        the nearest height wins. Without it (a guide point carries only x and y)
        the tolerance is not applied — there is no height to compare against —
        and the lowest walkable surface at that x/y wins, with the number of
        other candidates reported in `ambiguous`.
        """
        recast = world_to_recast(point)
        best: Optional[Anchored] = None
        best_rank = 0.0
        near = 0
        for ref in self.tiles_for_point(recast):
            tile = self.tile(ref.x, ref.y)
            if tile is None:
                continue
            for poly_index, (poly_verts, _neis, _area, ptype) in enumerate(tile.polys):
                if ptype != 0:  # off-mesh connection: not walkable surface
                    continue
                count = len(poly_verts)
                if count < 3:
                    continue
                pts = [tile.verts[i] for i in poly_verts]
                if not _point_in_poly(recast[0], recast[2], pts):
                    continue
                height = _surface_height(recast[0], recast[2], pts)
                if height is None:
                    # Degenerate/edge polygon: fall back to the mean vertex height.
                    height = sum(p[1] for p in pts) / count
                delta = abs(height - recast[1])
                if z_known:
                    if delta > tolerance:
                        continue
                    rank = delta
                else:
                    rank = height
                near += 1
                if best is None or rank < best_rank:
                    best_rank = rank
                    best = Anchored(
                        tile=ref,
                        poly_index=poly_index,
                        vertical_distance=delta,
                        ambiguous=0,
                    )
        if best is not None:
            best.ambiguous = max(near - 1, 0)
        return best

    # -- search --------------------------------------------------------------
    def _portal_targets(
        self, tile: Tile, poly_index: int, edge: int, direction: Optional[int] = None
    ) -> Tuple[List[Tuple[Tile, int]], bool]:
        """Resolve a border edge to the neighbour tile's polygon.

        Detour stores the neighbour direction in the low byte of the `neis`
        entry (`DetourNavMesh.cpp:404-415`); the portal is matched by the edge
        endpoints, which the generator clips identically on both sides.

        Returns `(targets, matched_by_direction)`.
        """
        poly_verts, _neis, _area, _ptype = tile.polys[poly_index]
        count = len(poly_verts)
        a = tile.verts[poly_verts[edge]]
        b = tile.verts[poly_verts[(edge + 1) % count]]
        key = _edge_key(a, b)

        def targets_in(dx: int, dy: int) -> List[Tuple[Tile, int]]:
            other = self.tile(tile.ref.x + dx, tile.ref.y + dy)
            if other is None:
                return []
            hit = other.edges.get(key)
            if hit is not None:
                return [(other, hit[0])]
            # Partial overlap: one edge on this side can face several shorter
            # ones across the border (Detour's `findConnectingPolys`).
            matches: List[Tuple[Tile, int]] = []
            seen = set()
            for poly_index, _edge, p, q in other.edges_near(a, b):
                if poly_index in seen:
                    continue
                if _edge_overlaps(a, b, p, q):
                    seen.add(poly_index)
                    matches.append((other, poly_index))
            return matches

        if direction is not None:
            dx, dy = TILE_DIRS[direction]
            if (tile.ref.x + dx, tile.ref.y + dy) not in self.index:
                # Nothing behind this border (map edge / tile not built): there
                # is no portal to resolve and no fallback direction to try.
                return [], True
            hits = targets_in(dx, dy)
            if hits:
                return hits, True
        fallback: List[Tuple[Tile, int]] = []
        for dx, dy in TILE_DIRS.values():
            if direction is not None and (dx, dy) == TILE_DIRS[direction]:
                continue
            fallback.extend(targets_in(dx, dy))
        return fallback, False

    def _neighbours(self, tile: Tile, poly_index: int) -> Iterator[Tuple[int, int, int]]:
        """The `(tile x, tile y, poly index)` neighbours of one polygon."""
        poly_verts, neis, _area, _ptype = tile.polys[poly_index]
        count = len(poly_verts)
        for edge in range(count):
            neighbour = neis[edge]
            if neighbour == 0:
                continue
            if neighbour & DT_EXT_LINK:
                direction = neighbour & 0xFF
                dx, dy = TILE_DIRS[direction]
                exists = (tile.ref.x + dx, tile.ref.y + dy) in self.index
                targets, by_direction = self._portal_targets(
                    tile, poly_index, edge, direction
                )
                if not targets:
                    # A border with no tile behind it is a map edge, not a
                    # reading failure; only a missing tile that *is* present in
                    # the index is an unresolved portal.
                    if exists:
                        self.portals_unresolved += 1
                elif not by_direction:
                    self.portals_mismatched += 1
                for other, other_poly in targets:
                    yield other.ref.x, other.ref.y, other_poly
                continue
            yield tile.ref.x, tile.ref.y, neighbour - 1

    def find_path(
        self,
        start: Anchored,
        end: Anchored,
        cap: int = CORE_POLY_CAP,
        budget: int = 200_000,
    ) -> Tuple[str, int, List[Tuple[Tile, int]]]:
        """Breadth-first polygon corridor search, capped like the core.

        Returns `(verdict, polys, path)` with verdict one of `NORMAL`,
        `INCOMPLETE` (the goal was not reached inside `cap` polygons, or the node
        budget ran out) or `NOPATH` (the whole reachable component was explored
        without ever being cut short and the goal is not in it).
        """
        start_key = (start.tile.x, start.tile.y, start.poly_index)
        goal_key = (end.tile.x, end.tile.y, end.poly_index)
        if start_key == goal_key:
            tile = self.tile(start.tile.x, start.tile.y)
            path = [(tile, start.poly_index)] if tile is not None else []
            return "NORMAL", 1, path
        seen = {start_key}
        depth: Dict[Tuple[int, int, int], int] = {start_key: 1}
        parent: Dict[Tuple[int, int, int], Tuple[int, int, int]] = {}
        frontier: List[Tuple[int, int, int]] = [start_key]
        visited = 0
        truncated = False
        while frontier:
            current = frontier.pop(0)
            visited += 1
            if visited > budget:
                truncated = True
                break
            tile = self.tile(current[0], current[1])
            if tile is None:
                continue
            for candidate in self._neighbours(tile, current[2]):
                if candidate in seen:
                    continue
                seen.add(candidate)
                parent[candidate] = current
                depth[candidate] = depth[current] + 1
                if candidate == goal_key:
                    return "NORMAL", depth[candidate], self._rebuild(parent, candidate, start_key)
                if depth[candidate] > cap:
                    # The core truncates at the cap; keep exploring so a real
                    # gap can still be told apart from "further than the cap".
                    truncated = True
                    continue
                frontier.append(candidate)
        if truncated:
            return "INCOMPLETE", visited, []
        return "NOPATH", visited, []

    def _rebuild(
        self,
        parent: Dict[Tuple[int, int, int], Tuple[int, int, int]],
        key: Tuple[int, int, int],
        start_key: Tuple[int, int, int],
    ) -> List[Tuple[Tile, int]]:
        chain: List[Tuple[int, int, int]] = [key]
        while chain[-1] != start_key:
            chain.append(parent[chain[-1]])
        chain.reverse()
        path: List[Tuple[Tile, int]] = []
        for node in chain:
            tile = self.tile(node[0], node[1])
            if tile is not None:
                path.append((tile, node[2]))
        return path

    def poly_centre(self, entry: Tuple[Tile, int]) -> Tuple[float, float, float]:
        tile, poly_index = entry
        poly_verts = tile.polys[poly_index][0]
        count = len(poly_verts)
        acc = [0.0, 0.0, 0.0]
        for index in poly_verts:
            v = tile.verts[index]
            acc[0] += v[0]
            acc[1] += v[1]
            acc[2] += v[2]
        return (acc[0] / count, acc[1] / count, acc[2] / count)


def _point_in_poly(px: float, pz: float, pts: Sequence[Sequence[float]]) -> bool:
    """Detour's 2D test on the (x, z) plane of the Recast polygon."""
    inside = False
    count = len(pts)
    for i in range(count):
        x1, z1 = pts[i][0], pts[i][2]
        x2, z2 = pts[(i + 1) % count][0], pts[(i + 1) % count][2]
        if (z1 > pz) != (z2 > pz):
            cross = (x2 - x1) * (pz - z1) / (z2 - z1) + x1
            if px < cross:
                inside = not inside
    return inside


def _plane_height(
    px: float, pz: float, pts: Sequence[Sequence[float]]
) -> Optional[float]:
    """Best-plane height at (px, pz), or None when the polygon is degenerate."""
    if len(pts) < 3:
        return None
    x1, y1, z1 = pts[0]
    x2, y2, z2 = pts[1]
    x3, y3, z3 = pts[2]
    # normal of the polygon's plane
    ux, uy, uz = x2 - x1, y2 - y1, z2 - z1
    vx, vy, vz = x3 - x1, y3 - y1, z3 - z1
    nx = uy * vz - uz * vy
    ny = uz * vx - ux * vz
    nz = ux * vy - uy * vx
    if abs(ny) < 1e-9:
        return None
    return y1 - (nx * (px - x1) + nz * (pz - z1)) / ny


def _surface_height(
    px: float, pz: float, pts: Sequence[Sequence[float]]
) -> Optional[float]:
    """Height of the polygon's *surface* at (px, pz).

    Recast polygons are convex but not planar (a hexagon can span a metre of
    height), and Detour measures the distance to the surface, not to the best-fit
    plane — it walks the detail triangles. For a convex polygon a fan
    triangulation is the same surface, so the containing triangle gives the
    height Detour would report.
    """
    if len(pts) < 3:
        return None
    if len(pts) == 3:
        return _plane_height(px, pz, pts)
    for i in range(1, len(pts) - 1):
        triangle = (pts[0], pts[i], pts[i + 1])
        if _point_in_poly(px, pz, triangle):
            height = _plane_height(px, pz, triangle)
            if height is not None:
                return height
    # The point sits exactly on a shared fan edge: no triangle reports it.
    return None


def validate_pair(
    mmap_dir: str,
    map_id: int,
    start_xyz: Sequence[float],
    end_xyz: Sequence[float],
    cap: int = CORE_POLY_CAP,
    tolerance: float = CORE_FAR_FROM_POLY,
    start_z_known: bool = True,
    end_z_known: bool = True,
    budget: int = 200_000,
    mesh: Optional[MapMesh] = None,
) -> Verdict:
    """The single mesh-access entry point: can a unit walk A -> B on this map?

    This is the function to swap for a Detour-backed implementation if the repo
    ever wants one: everything above the CLI calls only this.

    `cap` may never exceed `CORE_POLY_CAP`; a larger value is rejected rather
    than honoured, because raising the core cap is what froze the world thread
    in the reference implementation.
    """
    if cap > CORE_POLY_CAP:
        raise ValueError(
            f"cap {cap} exceeds the core's MAX_PATH_LENGTH {CORE_POLY_CAP}: "
            "raising it is a known world-thread freeze (see the module docstring)"
        )
    mesh = mesh or MapMesh(mmap_dir, map_id)
    start = mesh.anchor(start_xyz, tolerance, start_z_known)
    end = mesh.anchor(end_xyz, tolerance, end_z_known)
    if start is None and end is None:
        verdict = "FARFROMPOLY_BOTH"
    elif start is None:
        verdict = "FARFROMPOLY_START"
    elif end is None:
        verdict = "FARFROMPOLY_END"
    else:
        verdict = ""
    if verdict:
        return Verdict(
            verdict=verdict,
            reason="no navmesh polygon within "
            f"{tolerance:g}y of the {'start' if start is None else 'end'} point",
            start=start,
            end=end,
            tiles_loaded=len(mesh._tiles),
            portals_unresolved=mesh.portals_unresolved,
            portals_mismatched=mesh.portals_mismatched,
        )
    result, polys, path = mesh.find_path(start, end, cap=cap, budget=budget)  # type: ignore[arg-type]
    length = 0.0
    for previous, current in zip(path, path[1:]):
        a = mesh.poly_centre(previous)
        b = mesh.poly_centre(current)
        length += (
            (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2
        ) ** 0.5
    if result == "NORMAL":
        reason = f"corridor found in {polys} polygons (cap {cap})"
    elif result == "INCOMPLETE":
        reason = (
            f"no corridor within {cap} polygons ({polys} polygons explored); "
            "the core would truncate here"
        )
    else:
        reason = (
            f"start and end are on the mesh but disconnected "
            f"({polys} polygons in the reachable component)"
        )
    return Verdict(
        verdict=result,
        reason=reason,
        start=start,
        end=end,
        polys=polys,
        length=length if path else 0.0,
        tiles_loaded=len(mesh._tiles),
        portals_unresolved=mesh.portals_unresolved,
        portals_mismatched=mesh.portals_mismatched,
    )
