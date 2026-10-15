# Tools/mmaps_generator: Decode each .map file once through a shared cache

Branch `pr/mmaps-map-decode-cache` (G5), commit `bc8919d5b1`, base master (independent). File:
`src/common/mmaps_common/Generator/TerrainBuilder.{h,cpp}`, `src/tools/mmaps_generator/PathGenerator.cpp`.

## Problem
`TerrainBuilder::loadMap` reads and decodes the tile's `.map` plus those of its four neighbours for every tile, so each
file was decoded about five times per run (neighbouring tiles are handed to different workers).

## Change
Split the decoding from the mesh assembly. A `.map` is decoded into an immutable `DecodedMapTile` (V9/V8 heights,
holes, liquid header, flags, heights), cached, only when the opt-in `TerrainBuilder::EnableDecodedMapTileCache(true)` is set (off by default; only `mmaps_generator` `main` sets it), in a process-wide mutex-guarded LRU (1024 entries; key = input
directory, skip-liquid flag, map, x, y; decoding runs outside the lock, first insert wins). The vertex/triangle
generation is the original code reading the cached arrays through const pointers in the same order. Missing or
invalid files are not cached and give the same diagnostics. `getHeightCoord` takes `float const*` accordingly.

Port note: the experiment commit sat on top of G4 in `TerrainBuilder.h`; its one hunk next to G4's member was
re-applied by hand on master (only the `float const* v` signature change).

## Measured win
Measured only within the G1-G5 stack (full run 57.05 -> 16.7 min; the findings doc estimated 4/5 of the `.map`
decodes saved, 5-25 % for G4+G5). Single-tile runs do not change.

## Identity proof
Byte-identical `.mmtile`/`.mmap` over a full all-maps run of build 70391 (28689 files, same file list).

## Risk
The worldserver is unaffected by construction: the cache is off unless `mmaps_generator` enables it, so
`DynamicTileBuilder` -> `TerrainBuilder::loadMap` decodes every call exactly as before (no cache memory, no stale
`.map` reads); only the decode/assembly split is shared code, with the same reads in the same order. In the generator:
entries up to ~200 KB each, 1024 entries (up to ~200 MB), and thread safety rests on immutability plus the mutex (a
TSAN pass is still open).
