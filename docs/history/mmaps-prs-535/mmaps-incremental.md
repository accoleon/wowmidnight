# Tools/mmaps_generator: Add incremental regeneration of mmaps

Branch `pr/mmaps-incremental` (G9), commit `892a6e625a`, base master (independent of the others; it hooks the same
functions, see README). Files: new `src/common/mmaps_common/Generator/Incremental.{h,cpp}`, `TileBuilder.cpp`,
`src/tools/mmaps_generator/{MapBuilder.cpp,PathGenerator.cpp,Info/readme.txt}`.

**This is the largest and most opinionated PR of the set**: a new feature (about 570 new lines), three new command
line options, its own SHA-256 implementation, a Linux-only reflink path and a policy about what counts as a tile's
input. Expect review discussion; it should not block the others.

## Problem
After a client patch most tiles are unchanged, yet `mmaps_generator` rebuilds every tile (about an hour stock, 16 min
with the other PRs). Its only resume mechanism skips any existing `.mmtile` without checking that it is current.

## Change
`--write-inputs` writes `mmaps/.inputs.tsv` (per tile: map, x, y, SHA-256 of the tile's inputs, tile|none).
`--incremental <dir>` implies it and clones `<dir>/mmaps/<tile>.mmtile` (reflink via `FICLONE` where available, plain
copy otherwise) for every tile whose digest equals the one in `<dir>`'s sidecar, building only the rest; the resume
skip is off in these modes. `--dump-inputs` prints each requested tile's digest and input list and builds nothing.
Digest inputs: tool version constant, the relevant arguments, the LiquidType sound-bank map, the navmesh params,
the Map.db2 fields used along the parent chain, the tile's `.map` and its four neighbours' (by content), the map's
`.vmtree`/`.vmtileidx`, the tile's `.vmtile` spawns canonicalised (the vmap extractor hands out unique ids in thread
order, so raw `.vmtile` bytes differ between two extractions of the same client) together with the hash of every
`.vmo` they name, and the tile's off-mesh connections. The per-map `.mmap` is always rewritten. Without the options
nothing changes; `DynamicTileBuilder` goes through the other `buildMoveMapTile` overload and is not affected.

## Measured win
On the experiment copy: incremental A -> B with nothing changed 4 s (51244 tiles reused, 0 built) against a 979 s
full run; one `.vmo` changed: 7 rebuilt in 4 s; re-extracted vmaps: 147 tiles rebuilt in 6 s (false positives from
the extractor's nondeterministic ids, harmless).

## Identity proof
Full run A with sidecar identical to golden; incremental A -> B identical (nothing built), in-place identical;
C (one `.vmo` changed, 7 rebuilt) == full run D; E (re-extracted vmaps, 147 rebuilt) == full run F == golden;
`--dump-inputs` identical across two vmap extractions. Normal runs without the options are byte-identical to the
unmodified generator. To repeat on this branch with the protocol in README step 6.

## Risk
Medium-high as a review matter, low as a correctness matter for normal runs (inactive without the options). The risk of
the feature is a stale digest: any input the digest does not see (Recast/Detour code, config constants such as
`walkableHeight`, per-map overrides in `GetMapSpecificConfig`) makes `--incremental` reuse a wrong tile, hence the
`kToolVersion` constant that must be bumped on such changes. Known review points: the in-tree SHA-256 could be
replaced by `Trinity::Crypto::SHA256` (not done: it would be an untested substitution here); `FICLONE` is guarded by
`__linux__`; the sidecar is rewritten sorted at the end of a run and a partial run overwrites it (use a scratch output
dir).
