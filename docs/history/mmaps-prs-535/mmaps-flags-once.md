# Tools/mmaps_generator: Compute triangle area flags once per ADT tile

Branch `pr/mmaps-flags-once` (G1), commit `d8435e4c31`, base master `34fd0ebd83`. File:
`src/common/mmaps_common/Generator/TileBuilder.cpp`.

## Problem
`TileBuilder::buildMoveMapTile` splits an ADT tile into 25x25 Recast sub-tiles. Inside that loop it re-created the
per-triangle walkable area array (`memset` + `rcClearUnwalkableTriangles` + `rcMarkWalkableTriangles` over every solid
triangle of the whole ADT) for every sub-tile, i.e. 625 times, although the result does not depend on the sub-tile.
In a profile of a terrain tile `rcClearUnwalkableTriangles` and `rcMarkWalkableTriangles` were 25.7 % and 25.6 % of
the time; on a dense tile 10.4 % each.

## Change
Compute the array once before the sub-tile loop and reuse it. The inputs are the ADT's vertices and triangles and the
slope angles of `tileCfg` (unmodified in the loop); the only consumer, `rcRasterizeTriangles`, takes the array as
`const`.

## Measured win
G1 and G2 were measured together (each alone was not): terrain tile 1.92 s -> 0.60 s (3.2x), dense WMO tile
24.19 s -> 17.76 s (1.36x), a 30-tile map at 32 threads 2.30 s -> 1.25 s wall (41.4 -> 24.3 s CPU), all of map 1
(Kalimdor, 715 tiles) at 32 threads 43 s -> 23 s (1.87x). The profile above bounds G1 alone at roughly half of a
terrain tile's time.

## Identity proof
Byte-identical `.mmtile`/`.mmap` over a full all-maps run of build 70391 against the unmodified generator (28689
files, same file list). The experiment version (same change on the `*_fast` copy) was identical on the 4-case corpus
(35 files), on all of map 1 (715/715) and later in the full runs of the stack. The reasoning is also local: the
array was a freshly filled local per iteration, never written after the mark step.

## Risk
Very low. One array hoisted out of a loop. Also used by the worldserver's `DynamicMMapTileBuilder` (it calls the same
`buildMoveMapTile` overload), where it removes the same repeated work for each dynamically rebuilt tile.
