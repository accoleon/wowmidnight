# Tools/mmaps_generator: Bin triangles per sub-tile before rasterizing

Branch `pr/mmaps-subtile-binning` (G2), commit `975df93503`, base `pr/mmaps-flags-once` (dependent: it reads the
hoisted area array). File: `src/common/mmaps_common/Generator/TileBuilder.cpp`.

## Problem
For each of the 625 sub-tiles `buildMoveMapTile` called `rcRasterizeTriangles` with all solid and all liquid triangles
of the ADT tile, although `rasterizeTri` rejects nearly all of them with its X/Z bounds-overlap test. Profile:
`rasterizeTri` 20.9 % (terrain tile) / 15.1 % (dense tile), `rcRasterizeTriangles` 5.4 %.

## Change
Bin the triangle indices per sub-tile once, using the exact X/Z bounds that `rcCreateHeightfield` receives
(`tileCfg.bmin/bmax`, border included; computed once into per-sub-tile arrays that both the binning and the
heightfield creation read, so they use the same floats) and Recast's own inclusive, negated `overlapBounds` test on X
and Z (touching boundaries and NaN are kept). Rasterize only that sub-tile's bin (compacted triangle and area arrays).
Triangles are appended in ascending index order, so the span insertion order (which matters for span merging) is
unchanged. Empty bins still run the pipeline (see G3).

## Measured win
Measured together with G1: see `mmaps-flags-once.md` (terrain tile 3.2x, dense 1.36x, map 1 1.87x at 32 threads).

## Identity proof
Byte-identical `.mmtile`/`.mmap` over a full all-maps run of build 70391 (28689 files, same file list). Argument: a
triangle failing the X or Z test is a no-op in the original (`rasterizeTri` returns before touching the heightfield),
the Y test is still done by Recast for binned triangles, and the order of the remaining triangles is preserved.

## Risk
Low-medium; a mistake here would be silent, which is why the identity run matters: if the binning bounds ever
drift from the `rcCreateHeightfield` bounds (e.g. a later change to the border size) triangles would be dropped.
Both now read the same arrays. Memory: one index/area vector per sub-tile, reused. Also speeds up
`DynamicMMapTileBuilder`.

Worldserver: behaviourally identical on the mesh-data overload of `buildMoveMapTile` that `DynamicTileBuilder` calls (same output, only faster).
