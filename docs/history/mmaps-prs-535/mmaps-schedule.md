# Tools/mmaps_generator: Queue the largest maps first and wait for the queue with a condition variable

Branch `pr/mmaps-schedule` (G8 + G6), commit `dc30b35bb7`, base master (independent). Files:
`src/tools/mmaps_generator/MapBuilder.{h,cpp}`.

## Problem
(G8) Building all maps queued them in map id order, so a dense map could start last and leave most workers idle
while it finished (long tail). (G6) `buildMaps` waited for the queue to drain by polling once per second.

## Change
G8: order the maps by a cost estimate, descending (ties by map id): per tile `1 + .vmtile bytes / 2048` (a dense WMO
tile took about 30x a plain terrain tile; sizes are read once in `discoverTiles`). Tiles of one map stay contiguous in
the queue. Only the order of work changes: tiles are independent and each map's `.mmap` is written by
`buildNavMesh` before the map's tiles are queued, from the tile set alone. G6: a `condition_variable` replaces the
1 s poll; the worker that takes the last queued tile notifies under the mutex (no lost wakeup); workers are still
joined by the destructors.

## Measured win
Honest result: no measurable gain on the full all-maps run at 32 threads (16.70 min before and after the batch that
contained this change together with G10 and F6, whose own single-tile gains were hidden the same way). Up to 1 s
saved at the end of a run from the poll. The tail depends less on map id order, but this is the weakest PR; send it
only if the maintainers like the idea.

## Identity proof
Byte-identical `.mmtile`/`.mmap` over a full all-maps run of build 70391 (28689 files, same file list, clean
exit); also a single map with `--threads 1` (31/31). Only the order of work and of log lines changes.

## Risk
Low. Scheduling only. `m_mapCost` is filled during discovery on the calling thread. The condition variable predicate
is `_queue.Empty()`, rechecked under the lock.
