# Upstream TrinityCore PR branches for the mmaps tooling speedups (item 535)

Local branches in the trinitycore worktree `/home/accoleon/wowmidnight-runtime/mmapbench/pr` (base `pr/mmaps-base`
= `34fd0ebd83`, "Core: Update to 12.1.5", current upstream master). Each PR branch is ONE commit in upstream
style. They change the real files (`src/common/mmaps_common/Generator/*`, `src/tools/mmaps_generator/*`,
`src/tools/map_extractor/*`), not the `*_fast` experiment copies they were ported from
(`exp/mmapsfast535` in `/home/accoleon/wowmidnight-runtime/mmapbench/tc`). Nothing is pushed.

| branch (description file) | experiment | base | commit | files |
|---|---|---|---|---|
| `pr/mmaps-flags-once` ([mmaps-flags-once.md](mmaps-flags-once.md)) | G1 | master | `d8435e4c31` | TileBuilder.cpp |
| `pr/mmaps-subtile-binning` ([mmaps-subtile-binning.md](mmaps-subtile-binning.md)) | G2 | G1 branch | `975df93503` | TileBuilder.cpp |
| `pr/mmaps-skip-empty-subtiles` ([mmaps-skip-empty-subtiles.md](mmaps-skip-empty-subtiles.md)) | G3 | G2 branch | `bc249c0ead` | TileBuilder.cpp |
| `pr/mmaps-vmap-manager-reuse` ([mmaps-vmap-manager-reuse.md](mmaps-vmap-manager-reuse.md)) | G4 | master | `594ee395d8` | TerrainBuilder.{h,cpp}, TileBuilder.{h,cpp} |
| `pr/mmaps-map-decode-cache` ([mmaps-map-decode-cache.md](mmaps-map-decode-cache.md)) | G5 | master | `bc8919d5b1` | TerrainBuilder.{h,cpp}, mmaps_generator/PathGenerator.cpp (opt-in switch) |
| `pr/mmaps-schedule` ([mmaps-schedule.md](mmaps-schedule.md)) | G8 + G6 | master | `dc30b35bb7` | MapBuilder.{h,cpp} |
| `pr/mapextractor-parallel-adt` ([mapextractor-parallel-adt.md](mapextractor-parallel-adt.md)) | G7 | master | `1e7162fd43` | map_extractor/System.cpp |
| `pr/mmaps-incremental` ([mmaps-incremental.md](mmaps-incremental.md)) | G9 | master | `f346a91668` | new Generator/Incremental.{h,cpp}; TileBuilder.cpp, MapBuilder.cpp, PathGenerator.cpp, Info/readme.txt |
| `pr/mmaps-all` | all of the above | merge of every branch | `b779437381` | union |

G4, G5, G8+G6, G7 and G9 apply to master on their own (G5's `TerrainBuilder.h` hunk was adapted: the context
line it sat next to belongs to G4, see its description). They are textually independent but touch neighbouring
lines (G4/G5 in TerrainBuilder.h, G1-G4/G9 in TileBuilder.cpp, G8/G9 in MapBuilder.cpp), so whichever lands second
needs a trivial rebase; `pr/mmaps-all` merges them cleanly (no conflicts) in the order G1-G3, G4, G5, G8+G6, G9, G7.

`pr/mmaps-incremental` is the largest and most opinionated PR (new feature, ~570 lines, new CLI options, a
Linux-only reflink path, its own SHA-256): it is the one most likely to be asked to change or to be declined, so
send it last and do not make the others wait for it.

## Not in these branches (Recast internals)

TrinityCore vendors `dep/recastnavigation` (with its own `recastnavigation*.diff` patch files), so the three changes
that reimplement Recast internals are not TrinityCore PRs. Notes on each, and whether it fits upstream
recastnavigation/recastnavigation: [`recast-notes.md`](recast-notes.md). `pr/mmaps-all` therefore does NOT contain
G10 (`rcFilterLedgeSpansFast`), F6 (heightfield reuse) or G11 (`rcRasterizeTrianglesFast`); its full-run time is
expected a little slower than the 16.38 min of the experiment tree that had them (G10/F6/G11 together: dense tile
17.63 s -> 14.86 s, full run 16.70 -> 16.38 min per the roadmap evidence).

## Push / PR order

Suggested order on the fork (smallest, safest, most valuable first):

1. `pr/mmaps-flags-once` (G1), then `pr/mmaps-subtile-binning` (G2), then `pr/mmaps-skip-empty-subtiles` (G3):
   stacked; open G1 first, and open G2/G3 once the previous one is merged or as stacked PRs against its branch.
   They are the bulk of the win and also speed up the worldserver's `DynamicMMapTileBuilder`.
2. `pr/mmaps-vmap-manager-reuse` (G4) and `pr/mmaps-map-decode-cache` (G5), independent of each other.
3. `pr/mmaps-schedule` (G8+G6) - small, but no measured full-run win on its own (see its description).
4. `pr/mapextractor-parallel-adt` (G7) - independent tool, 3.6x on the map step.
5. `pr/mmaps-incremental` (G9) - last, expect discussion.

`pr/mmaps-all` is for our own full byte-identity run only, not for a PR.

## Verification sequence (main session)

Identity claim used by every description: the .mmtile/.mmap files of a full all-maps generation of build 70391 are
byte-identical to the golden `data/mmaps` (28689 files, same file list). The experiment tree proved this for G1-G5
(1003 s), after batch 2 (G6/G8/G10/F6, FULL run) and after G11; the PR branches are re-ports into the real files, so
they must be re-proven. Harness (`tools/mmapbench/mmapbench`, the live stack is down for these):

```
mmapbench build base --src /home/accoleon/wowmidnight-runtime/mmapbench/pr --tag <name>   # after `git checkout <branch>` in that worktree
mmapbench run --variant base --tag <name> --bin original --repeat 1                       # 4-case corpus, then
mmapbench compare                                                                         # cmp vs golden (35 files)
mmapbench full --build base-<name> --threads 32                                           # full run + filecmp vs data/mmaps
```

(`build --src` builds the tree as it stands: use one worktree checkout at a time, or `git worktree add` one per
branch. A stock-only tree has no `*_fast` tools; the harness skips them.)

Which branches need which run:

| step | what | why |
|---|---|---|
| 1 | corpus (`run` + `compare`) on every branch | cheap smoke test, catches a bad port in minutes |
| 2 | FULL run on `pr/mmaps-skip-empty-subtiles` (G1+G2+G3 stack) | the sub-tile logic is where an ordering or bounds mistake would show; one run covers all three PRs because the stack tip contains the other two. Only if it fails bisect with the corpus on G1 and G2 |
| 3 | FULL run on `pr/mmaps-all` | the shared proof for G4, G5, G6/G8, G9 (and G1-G3 again): byte-identical incl. file list, exit 0 |
| 4 | optional: FULL run on `pr/mmaps-vmap-manager-reuse` and `pr/mmaps-map-decode-cache` alone (~25 min each, they are fast branches) | only if a PR is to claim standalone identity; otherwise step 3 plus the corpus is the evidence |
| 5 | G7: `mapextractor` (`-t 1`, `-t 8`, `-t 32`) on build 70391, `cmp` per file vs `data/maps` (45160 files) | the extractor is not covered by the mmaps run |
| 6 | G9: the A->B incremental protocol of the findings doc (full A with sidecar == golden, incremental A->B reuse everything, one changed .vmo rebuilds only dependents, `--dump-inputs` stable across two vmap extractions) | digests are only meaningful with those runs |
| 7 | worldserver compile check (`SERVERS=1`, target `worldserver`) on G1-G5 and `pr/mmaps-all` | `DynamicMMapTileBuilder.cpp` uses TileBuilder/TerrainBuilder; not covered by the tools-only harness. Run it in the builder image as a slice/main-session job (the harness builds tools only) |
| 8 | optional: TSAN/helgrind run of a map with `--threads 8` for G4/G5/G8 | still open in the roadmap |

Host-side checks done for this packaging: the merged tree's Generator, MapBuilder and PathGenerator sources were
diffed against `exp/mmapsfast535` (equal except the Recast-internal hooks and comment/include-order cleanup);
`tools/tests/mmapbench.py` passes. Nothing here has been compiled (no builds were allowed in this task and the host
has no boost): the first compile is the build in step 1.

Worldserver note: the `DynamicMMapTileBuilder` path (mesh-data overload of `buildMoveMapTile`, `TerrainBuilder::loadMap/loadVMap`)
is behaviourally unchanged by G1-G5. G5's decode cache and G4's model pinning are both opt-in and off by default
(`TerrainBuilder::EnableDecodedMapTileCache`, enabled only by `mmaps_generator`; `setModelPinning`, enabled only by the
4-argument `buildMoveMapTile` that owns the long-lived per-worker `VMapManager`). Pinned models must not outlive their
`VMapManager`, which the server destroys per request, so pinning had to stay out of the server path.
