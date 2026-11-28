# dungeon-guide: native dungeon guides

`compile_dungeon_guide.py` compiles the committed `dungeon_guides/*.guide` files (one per dungeon) into one
characters-DB migration, the way `tools/rotation-dsl/compile_dsl.py` compiles `bot_rotations_dsl/`. A dungeon with
a file here is walked from the file; `tools/guide-compiler/compile_guides.py` skips the Zygor guide of its
instance map (no `bot_guide_step`, `bot_dungeon_guide`, `bot_guide_step_path` or `bot_instance_route` row for it)
and prints the skipped guide in its summary.

```sh
tools/dungeon-guide/compile_dungeon_guide.py                       # report only, writes nothing
tools/dungeon-guide/compile_dungeon_guide.py --check --out F.sql   # diff against the written file
tools/dungeon-guide/compile_dungeon_guide.py --write --out <slice tree>/sql/updates/characters/master/<name>.sql
tools/dungeon-guide/compile_dungeon_guide.py --offline             # grammar only: no world DB, DB2 or mmaps (tests)
```

`<name>` comes from `tools/sql-migration/wow-sql-migration next --db characters`. `--db` is the world DB's mysql
command prefix (default: tc-probe's), `--dbc` the client DB2 directory and `--mmaps` the navmesh directory (both
default to `data/`, found through git from a worktree). `--offline` never writes: its SQL has no
`bot_instance_route` rows.

## The source format

Line based; a line starting with `#` is a comment; ` | text` ends a line with a label or comment.

```
dungeon Den of Nalorakk            # the guide key and the dungeon's name
map 2825                           # the instance map
floor 1 2514                       # floor number and its UiMap (repeat per floor)
faction Both                       # optional: Both (default) | Alliance | Horde
levels 88 90                       # optional: bot_dungeon_guide.level_min / level_max
tip - text                         # before the first step: an intro tip with no role

use gameobject 616377 gossip 40087 0 from X Y Z to X Y Z radius 6 | comment
gate 241812 28803 6                # boss entry, world state id, value (done when the state reads >= value)
with creature 244941 | comment     # an entry the party uses for the gate (gameobject|creature [gossip M O])
walk X Y Z UIMAP | label           # a point walked before the next kill (z is for the checks only)
kill 241812 X Y UIMAP [radius R] | boss name
tip ROLE text                      # ROLE = EVERYONE | TANK | HEALER | DAMAGE, or `-` for none
```

Run order is file order. A `tip` follows its `kill` (or opens the guide); a `walk` belongs to the next `kill`;
a `use` ends a walk chain, so walks come after it, never before. There is no gather step kind.

## What it compiles to

For each file, the migration deletes the map's native rows and inserts them again (re-running changes nothing):

| source line | rows |
|---|---|
| `kill`, `tip` | `bot_guide_step`, `source = 'native'`, ids `1000000000 + map * 1000 + n`; a tip row carries its kill's order, floor and point (an intro tip has none) |
| `walk` | `bot_guide_step_path` rows of the next kill step, in order (`map_id`, `x`, `y`, `loc_uimap`) |
| `use` | `bot_nav_link`, `kind = 'use'`, `verified = 1`, `created_by = 'native:<file name>'` |
| `gate` + `with` | `bot_dungeon_gate` |
| the header | `bot_dungeon_guide` (replaces any source's row of the map: the runtime keeps the last key per map) |
| the map's entrance and each kill's spawn | `bot_instance_route` (`entrance` from `world_safe_locs`, `boss` from the kill entry's nearest spawn) |

The Zygor rows of the map stay in `bot_guide_step`. The SQL header names the source file and its sha256.

## Compile checks

Each refuses the whole run (exit 1, nothing written) with `file:line: what`:

- a leg is not FOLLOWABLE under `dev-tools/nav-links` (each consecutive walk pair, and the last walk to the kill
  point at its nearest spawn's z);
- a kill entry missing from `world.creature_template` or without a spawn on the instance map;
- a floor's UiMap that is not a UiMap of the instance map (client DB2 `UiMapAssignment`, through `dev-tools/wowdb2`);
- a use or gate-use entry missing from `gameobject_template` / `creature_template`, or a gossip menu + option
  missing from `gossip_menu_option`;
- a walk or kill on a UiMap that is not a declared floor, a walk with no kill after it, a gate whose boss has no
  `kill`, two files for one map.

## Tests

`uv run --script tools/dungeon-guide/tests/test_dungeon_guide.py` (offline fixtures, a fake world DB command and a
fake nav-links); `tools/guide-compiler/tests/selftest.sh` runs it with the guide compiler's tests.
