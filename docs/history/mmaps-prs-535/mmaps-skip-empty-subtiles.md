# Tools/mmaps_generator: Skip the Recast pipeline for sub-tiles without triangles

Branch `pr/mmaps-skip-empty-subtiles` (G3), commit `bc249c0ead`, base `pr/mmaps-subtile-binning` (dependent: it
uses the per-sub-tile bins). File: `src/common/mmaps_common/Generator/TileBuilder.cpp`.

## Problem
Coast, ocean and map-edge ADT tiles consist mostly of sub-tiles that contain no solid and no liquid triangle, yet each
ran the full pipeline (heightfield, compact heightfield, regions, contours, poly mesh, detail mesh) on an empty
heightfield.

## Change
When both bins of a sub-tile are empty, the original pipeline produces a polymesh with 0 vertices and 0 polygons
and an empty detail mesh. Such a mesh contributes only its header to `rcMergePolyMeshes`: its bounds are folded into
the merged bounds (they define every other sub-tile's `ox/oz` and the border flags) and `meshes[0]` supplies
`nvp/cs/ch`. So push a header-only stub with the values `rcBuildPolyMesh` would derive into the merge array at the
same position (the detail entry is `nullptr`, which the detail merge skips). `nmerge` and the order are unchanged.

## Measured win
Not separately measured. The full all-maps run of the G1-G5 stack went 57.05 min -> 16.7 min (user 28500 s); the
single-tile corpus is unchanged by G3 (dense tile 17.63 s) because dense tiles have few empty sub-tiles; the gain is
on coast/ocean/edge tiles and shows in the full run.

## Identity proof
Byte-identical `.mmtile`/`.mmap` over a full all-maps run of build 70391 (28689 files, same file list). This is the
subtlest of the three because it relies on the merge only reading headers of empty meshes: the full run is
required, not only the corpus.

## Risk
Medium-low. It encodes what `rcBuildPolyMesh` derives for an empty contour set (bounds, `cs`, `ch`, `nvp`, border
size); a future Recast change to those header fields would need the stub updated. Covered by the byte-identity proof
on the current Recast.

Worldserver: behaviourally identical on the mesh-data overload of `buildMoveMapTile` that `DynamicTileBuilder` calls (same output, only faster).
