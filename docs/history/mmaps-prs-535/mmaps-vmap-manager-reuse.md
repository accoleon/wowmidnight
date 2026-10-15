# Tools/mmaps_generator: Reuse one VMapManager per worker thread and map

Branch `pr/mmaps-vmap-manager-reuse` (G4), commit `594ee395d8`, base master (independent). Files:
`src/common/mmaps_common/Generator/TerrainBuilder.{h,cpp}`, `TileBuilder.{h,cpp}`.

## Problem
`buildMoveMapTile(mapID, tileX, tileY, navMesh)` created a new `VMapManager` for every tile, so every `.vmo` model used
by the tile was read and parsed again even when the previous tile of the same map used the same models.

## Change
`TileBuilder` keeps one `VMapManager` (it is per worker thread and never shared) for the map it is building and
recreates it on a map change. `VMapManager` only holds weak references to loaded models, which expire when a tile is
unloaded, so `TerrainBuilder::loadVMap` pins the models of loaded tiles in a small per-worker cache
(`m_modelCache`, opt-in via `setModelPinning`, off by default and enabled only by the 4-argument `buildMoveMapTile` that owns the manager; cleared on map change and when it exceeds 4096 models). The protected model pointer of a
`ModelInstance` is reached through the member-pointer-through-derived-class idiom (no library change). The manager
member is declared before the terrain builder so the pins are released first on destruction.

## Measured win
Single tiles are unchanged (dense tile 17.63 s): it pays off across tiles. Measured only as part of the G1-G5 stack
(57.05 -> 16.7 min full run); the findings doc estimated G4+G5 at 5-25 % before measuring.

## Identity proof
Byte-identical `.mmtile`/`.mmap` over a full all-maps run of build 70391 (28689 files, same file list). The models are
the same immutable parsed data, only their lifetime changes.

## Risk
Medium on memory/threading, none on output. Per worker at most 4096 pinned models (a `WorldModel` of a big WMO can be
large, so peak RSS rises; the stack's full run peaked at 4.4 GB at 32 threads together with G5). Worldserver: behaviourally
identical. `DynamicTileBuilder` calls the mesh-data overload and creates its own `VMapManager` per request; pinning is
off there (a pinned model must not outlive its manager, which the server destroys per request, so enabling it for the
server would be unsafe: it is enabled only where the long-lived per-worker manager is created). A TSAN/helgrind pass is
still open.
