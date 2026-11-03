# nav-links — offline validator for proposed bot routes and nav-link candidates

**Owner: this repository.** One maintained reader for TrinityCore's `data/mmaps`
(Detour navmeshes) so a *route generator* can answer, offline and before anything
is written, the only question that matters: **can a unit actually walk from one
candidate point to the next on this mesh?**

The shape is Voidspark's dungeon route generator (a generator script plus an external
`mmap_probe.exe`): snap the mouths, chain the points, **validate every consecutive
pair is followable**, and only then write. It has two halves:
**report mode** — the tool prints what it would write and a verdict per pair
and writes **nothing** to any database, file or mmap — and then `--write`, which
emits a *fully validated* link set as a SQL migration. A set that does not validate
whole is written not at all.

## Using it

```sh
dev-tools/nav-links/bin/nav-links --links FILE.sql|FILE.json --report
dev-tools/nav-links/bin/nav-links --routes FILE.jsonl --report
dev-tools/nav-links/bin/nav-links --links FILE.sql --json         # machine-readable
dev-tools/nav-links/bin/nav-links --routes FILE.jsonl --validate  # exit 1 on a bad pair
dev-tools/nav-links/bin/nav-links --offmesh --map 1481          # off-mesh links built into the tiles
# the write half: a validated set -> a characters-DB data migration
NAME=$(tools/sql-migration/wow-sql-migration next --db characters --stream local --slug bot_nav_link | head -1)
dev-tools/nav-links/bin/nav-links --links FILE.sql --write local_sql_fixes/characters/$NAME
```

`FILE.jsonl` for `--routes` is the shape of `samples/authored-mouths.jsonl` (the 3-pair route
sample the cost table below reports on).

| option | meaning |
|---|---|
| `--links FILE` | candidate link rows: a `.sql` `INSERT` dump or a `.json` array in the shape of the reference's `playerbot_nav_links` (`third-party-cores/Voidspark/sql/playerbot_v2/auxiliary/0003_nav_links.sql`): `map_id, from_x/y/z, to_x/y/z, radius, bidirectional, kind, comment, verified, created_by` |
| `--routes FILE` | proposed routes as `.jsonl`, world coordinates: `{"route", "map", "points": [[x,y,z], …]}` or one step per line `{"route", "order", "map", "x", "y", "z"}` (no `z` is allowed; it is reported as a height-ambiguous anchor). Consecutive points of a route are the pairs validated |
| `--offmesh` | list the off-mesh links built into `--map`'s tiles (`links <map>: <n>`, then one row each: tile, kind by NavArea - 7 `jump`, 6 `drop`, 5 `glide`, else `area<n>` - direction, world from/to, radius, poly flags; `--json` for the rows). Read-only |
| `--mmaps DIR` | mmap directory (default `data/mmaps`) |
| `--map N`, `--limit N` | restrict the set |
| `--cap N` | polygon cap per pair; **the maximum is 74**, and a larger value is refused (see below) |
| `--tolerance Y` | how far a mouth may sit off the mesh before it is `FARFROMPOLY` (default 7, the core's own rule) |
| `--budget N` | polygon budget per pair before a search is called truncated |
| `--report` / `--json` / `--validate` | read-only modes; `--report` is the default, `--strict` also fails on redundant/over-cap pairs |
| `--write FILE` | write the whole set as a SQL migration (below); refuses, writing nothing, unless every pair validated. `--force` overwrites an existing target |
| `--report-limit N` | rows printed (default 50, 0 = all) |

Run the tests: `python3 -m unittest discover -s dev-tools/nav-links/tests`
(they read the real `data/mmaps` — the point of the module is agreement with the
core's own generator, which a synthetic fixture cannot show).

## Report vocabulary

Per pair, the mesh verdict is one of:

| verdict | meaning |
|---|---|
| `NORMAL` | a polygon corridor exists inside the cap |
| `INCOMPLETE` | the corridor is cut short at the cap (or the node budget ran out) — the core would truncate here |
| `NOPATH` | both mouths are on the mesh but in disjoint components: a real mesh gap |
| `FARFROMPOLY_START` / `_END` / `_BOTH` | no polygon within `--tolerance` of that mouth |

Rolled up for a **link** candidate: `NEEDED` (`NOPATH`), `NEEDED_OVER_CAP`
(`INCOMPLETE`), `REDUNDANT` (`NORMAL` — the mesh already routes it, so the row is
not needed *for topology*), `UNANCHORED` (a mouth the core could not snap).
For a **route** pair: `FOLLOWABLE`, `OVER_CAP`, `BLOCKED`, `UNANCHORED`.

## Writing a validated set (`--write`)

`--write FILE` is the DB half: it renders the candidate
set as a **data migration** for `characters.bot_nav_link` (the table is the schema
migration `local_sql_fixes/characters/2026_10_07_02_characters_bot_nav_link.sql`,
so a re-emit can never redefine it). Two rules hold:

* **The gate — a set is written whole or not at all.** Any pair whose rollup is
  `UNANCHORED` or `NO_MMAP` refuses the entire file (a mouth the core cannot snap
  can never be entered; `NO_MMAP` means nothing was measured), because a partially
  validated set is never written. `--strict` narrows
  further: it also refuses `REDUNDANT`, writing only what topology requires. The
  reference ships two `REDUNDANT` rows deliberately (a straight/raycast path exists
  where the polygon corridor does not, or the stepper lip-truncates) — those are an
  author's call, so they are written by default and refused under `--strict`.
* **Idempotency.** Rows upsert on the link's own key (`map_id` + both mouths), so
  re-applying an edited file *updates* the rows it names instead of duplicating
  them. A link the file later drops is not deleted by re-applying it: scope a
  `DELETE` in a newer migration. The file's header carries the per-pair verdict
  table — the evidence that it was validated, on which mesh rule and when.

The authored columns (`radius`, `bidirectional`, `kind`, `comment`, `verified`,
`created_by`) are carried through unchanged: `verified` is the *author's* in-game
confirmation, and the offline validator proves polygon topology only. The written
file is also a valid `--links` input, so a set round-trips.

The filename is a migration id: take it from the one implementation of that rule
(`tools/sql-migration/wow-sql-migration next --db characters --stream local`), as
the example above does. Routes have no table here — `--write` refuses `--routes`.

## What this reader cannot see — read before trusting a verdict

The verdict is about **polygon topology**. The runtime has failure modes that a
topology check cannot observe, and the reference hit all of them:

* **Spline rejection.** `MoveSplineInitArgs::_checkPathLengths()` rejects a whole
  spline over a sub-0.1y segment (`Movement/PathGenerator.h:141-145`) — the corridor exists, the unit still never moves.
* **The >15y "off-mesh jump" heuristic** in the reference's stepper (its
  `gen_dungeon_routes.py` sets `MAP_STEP_OVERRIDE = {33: (12.0, 14.0)}` for
  Shadowfang Keep for exactly this reason): a *smoothed* segment longer than 15y is
  treated as an off-mesh jump even when the mesh is continuous.
* **The straight/raycast path** (`PathGenerator::SetUseRaycast`) can return a path
  where the polygon corridor is disjoint, and vice versa.
* **The poly cap must never be raised.** `PathGenerator.h:37`
  `#define MAX_PATH_LENGTH 74`; a larger cap (a per-node travel-graph probe at
  256 polys per A*) exceeds the 60s freeze detector. This tool mirrors 74 and *refuses* a bigger cap
  instead of honouring it.

So a `NORMAL` pair is "the mesh connects it", not "a bot will walk it"; a
`REDUNDANT` link (the two shipped cases below) is exactly that situation — the
corridor is there and the author added the row for a stepper/spline reason.

## The mesh-access layer

`validate_pair` in `navlinks/mesh.py` is the **single mesh-access function**; everything else in
the package calls only it. It is a pure-Python mmap reader (the header/verts/polys layout, the `neis`
neighbour encoding, the border-direction table and an edge-overlap portal match): no build, no
server, no DB. Being a reimplementation, it is pinned to the format by tests: the exact payload-size
identity, the Recast axis transform against shipped authored coordinates, and a border-portal
resolution rate.

## Where the reader's facts come from (all in this tree)

| fact | source |
|---|---|
| `MMAP_MAGIC`, `MMAP_VERSION = 16`, `MmapNavMeshHeader` (40 bytes), `MmapTileHeader` (20 bytes) | `trinitycore/src/common/mmaps_common/MMapDefines.h:24,25,29,41` |
| tile = header + `size` bytes of navmesh payload, nothing else | `trinitycore/src/common/mmaps_common/Generator/TileBuilder.cpp:480-486` |
| payload = `dtMeshHeader` + 4-byte-aligned `verts, polys, links, detailMeshes, detailVerts, detailTris, bvTree, offMeshCons` | `trinitycore/dep/recastnavigation/Detour/Source/DetourNavMesh.cpp:974-996` |
| `dtLink` is **16** bytes because this fork defines `DT_POLYREF64` | `Detour/Include/DetourNavMesh.h` per `dep/recastnavigation/recastnavigation.diff`; the arithmetic (`100 + 12v + 32p + 16l + …`) reproduces the file's declared payload size exactly |
| `neis == 0` = none; else `neis - 1` = same-tile neighbour; `DT_EXT_LINK (0x8000)` = border, direction in the low byte | `DetourNavMesh.cpp:543-549`, `:404-415` |
| direction 0..7 → tile offset `(+1,0), (+1,+1), (0,+1), (-1,+1), (-1,0), (-1,-1), (0,-1), (+1,-1)` | `DetourNavMesh.cpp:1069-1085` |
| Recast axes are `(worldY, worldZ, worldX)`; the tile's `bmin/bmax` and grid index follow from that | `Generator/TerrainBuilder.cpp:797-799`, `Generator/TileBuilder.cpp:366-367,502-505` |
| the cap is 74 and the far-from-poly bound is 7y | `Movement/PathGenerator.h:37`, `PathGenerator.cpp:219-221` |

## Measured cost (`nice -n 19`)

| work | wall | user CPU | notes |
|---|---|---|---|
| whole test suite (20 tests, maps 33/47/0) | 2.0s | — | ~237 MB peak RSS (map 0's 844-tile index) |
| `--report` on the 3 shipped link rows (maps 43/33/47) | 0.30s | 0.28s | 8 tiles loaded |
| `--report` on the 3-pair route sample | 0.27s | 0.28s | 8 tiles loaded |
| one pair on a small instance map | ~5 ms | — | index = 120 bytes read per tile; bodies lazy |
| **full border walk of map 0** (844 tiles, 106 689 borders) | 35s | 35s | the expensive shape: it loads every tile. Only a "validate every route on the continent" sweep looks like this |

A pair costs milliseconds *because* tiles load lazily; a sweep's cost scales with
the candidate count, so a full pass over a large route set should be timed on a
quiet machine before it is allowed to run.

## Shipped data

The committed row is `local_sql_fixes/characters/2026_10_08_02_characters_bot_nav_link_sfk.sql`
(`verified = 1`).

## The runtime consumer

The rows this tool writes are loaded and used by the framework itself:
`Bots/BotDungeonMgr` reads `bot_nav_link` with **`verified = 1` only**
(`LoadNavLinks`, called from `BotMgr::Initialize` and re-runnable at runtime with
`.bots navlinks list|reload`), and commits the hop when a bot standing inside a
link mouth (3D radius; mouth A always, B only when `bidirectional`) has a target
its pathfinder refuses — `NOPATH` commits, `INCOMPLETE` only when the truncated
path makes no net progress toward the target, `NORMAL` never. The hop is a
straight **no-pathfind** `MovePoint` to the far mouth (the fallback
`PointMovementGenerator` takes on its own when a path is NOPATH), bounded by a
per-(bot, link) cooldown (`Bot.Dungeon.NavLink.CooldownSeconds`).

It can fire from three places in a run: the march (`WalkToGuideStep` /
`AdvanceRoute` / `PickNextPack`), a follower's follow (`BotAI::UpdateInstanceParty`,
when its anchor is far), and a per-tick stall sample. The last one exists because
a **chase** across a split does not fall back the way a point move does —
`ChaseMovementGenerator` stops the owner where it stands on `PATHFIND_NOPATH`
(`MovementGenerators/ChaseMovementGenerator.cpp:199`), which is how a bot frozen
in combat at a lip is reached at all. `Bot.Dungeon.NavLink.Enabled = 0` is the
control arm: every probe is skipped and the march is byte-identical to the
behaviour without it. The keys' reference is `configs/bots.d/bots.conf`.

## Not implemented here

* **No DB client.** The tool never opens a connection — not even to read. It emits
  SQL that the characters-DB updater applies, which is also what keeps a tooling
  run from writing to the live database.
* Guide-route coordinates are **not** converted. `characters.bot_guide_step`
  stores Zygor-zone `x`,`y` (0-100) and the runtime converts them with
  `sDB2Manager.Zone2MapCoordinates` (`Bots/BotGuideMgr.cpp:652-667`); a route file
  for this tool must already be in world coordinates (`x`/`y` alone are accepted
  and flagged as height-ambiguous).
* `--dump`-style output and per-link editing are deliberately out of scope in
  report mode.
