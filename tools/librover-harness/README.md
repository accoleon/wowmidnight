# tools/librover-harness

Offline oracle tooling for the LibRover C++ port (umbrella 678, contract `docs/librover-port.md`).

| path | what | item |
|---|---|---|
| `schemas/case.schema.json`, `schemas/route.schema.json` | the case profile and route result every oracle shares | 679 |
| `examples/` | three hand-written cases + routes (shape illustrations, not oracle output) | 679 |
| `check-contract <doc>` | validates the examples against the schemas and resolves every `path:line` in the doc; exit 0 = ok | 679 |
| `harness route <case>` / `harness validate <route>` / `harness smoke [DIR]` (routes `cases/smoke/*.json`, checks each `.expect.json` invariants, `smoke: N/10 pass`) | the Lua harness: real LibRover engine + data under lupa/LuaJIT, WoW API stubbed (`lua/`, Internals below); prints one route JSON, `oracle: lua` | 680, 681 |
| `gen-cases snapshot\|build\|ui\|check` + `snapshot-queries.tsv` + `cases/set-v2/` (431 cases, `manifest.json`, `coverage.md`; `cases/set-v1/` is the superseded 2026-10-18 set); `check DIR` -> `set-v2: N/N schema-valid`, exit 0 only when all valid and N >= 500 | 682, 687 |
| `harness route-all` / `diff` / `ledger` (section 7 match rule, mismatch ledger `ledger.jsonl`, `schemas/ledger.schema.json`) | 683 |

**Cases must be states a real bot can be in.** Two oracles fed the same impossible profile agree and prove
nothing, or disagree and eat runs: item 687 found 77 `gen-cases synth()` profiles no character has, and item 735
found every level>=10 case missing Skyriding 376777, which every bot knows (so all diffs were ground-only). Before
debugging a failing case, check its profile against reality; an invalid case goes to the user as a case-set
defect, never a stub to fix or a row to ledger.

Run: `tools/librover-harness/check-contract docs/librover-port.md`.

Route one case: `tools/librover-harness/harness route tools/librover-harness/examples/case_b.json > /tmp/r.json` (exit 0 found, 1 none/UNSTUBBED, 2 error),
then `tools/librover-harness/check-contract --route /tmp/r.json` -> `route ok: found=true hops=N`.

Oracle diff (item 683):

- `harness route-all CASES_DIR -o OUT_DIR` writes `OUT_DIR/<case_id>.json` for every case (`found:false` when no route).
- `harness diff LEFT RIGHT --pair lua~cpp|client~cpp|lua~client|lua~lua [--ledger PATH] [--no-ledger] [--json]`; each side is a dir of
  route JSONs or `lua:<cases dir>` (routed live). Prints `MISMATCH <case_id> <clause> <detail>` (clause a found, b non-walk hops, c cost,
  `missing-left|right`; hop index is within the non-walk/fly list), then `diff <pair>: m/n match (pct%)`. Exit 0 all match, 1 mismatch, 2 error.
- Ledger: new mismatches append as `unexplained`; known ones update `last_seen`; a ledgered case that now matches becomes `resolved`.
  `harness ledger list [--open] [--unexplained]`; `harness ledger explain <case_id>@<pair> --cause router-bug|librover-bug|db-gap|accepted --evidence E [--overlay-ref R]` (`librover-bug` needs `--overlay-ref`).
- `harness diff --selftest`: self-diff of cases/smoke (10/10) plus three seeded mutations in a temp ledger and the item-710 fold seed (smoke-05's tram hop split 0->369->0 still matches; with 369 marked a continent it fails clause b); prints `selftest: ok`.

## client-oracle (item 686)

`client-oracle preload CASES_DIR --sv <WTF/Account/<acct>/SavedVariables/WowTestHarness.lua> [--faction A|H]` writes the
`WowTestHarnessRover = {set, cases}` assignment (keeps `WowTestHarnessDB`; refuses while the client runs). `client-oracle run
CASES_DIR --target <slice> --char <name> -o OUT_DIR` drives `.wth get <char> route|rpoll|rcases` through `observe <slice> console`
and reads the `WTH reply` lines with a narrow `observe ... logs --grep`; `OUT_DIR/<case_id>.json` is the `route-all` layout, so
`harness diff lua:<cases> OUT_DIR --pair lua~client` works. `--dry-run` prints the command sequence and checks the 255-byte limit
and the Lua round trip. Limits: Internals, "Client oracle limits".

Startup profile (item 687 run 8): LibRover keeps the walk *or* the fly variant of its baked graph, chosen once at its startup
from the riding spells (LibRover-1.0.lua:1413, :1774-1779). `preload --startup auto|CASE_ID|none` (default `auto`, the
commonest speed key among the preloaded cases) makes the dispatchers answer that profile outside a job too, so the graph is
built for the cases and not the logged-in character. Each job compares its own walk/fly key with the startup's (rpoll
`speeds`); `run` skips a case that does not fit as `startup_speeds_mismatch` (preload a second batch with `--startup <it>`).

`run` options (item 687): `--ids FILE` (one case id per line), `--resume` (skip cases whose output exists, append the jsonl files),
`--staged` (`route <id> staged`, writes `staged.jsonl` with the real start per case), `--before T` (repeatable staging step per case:
a console line, or `!` + a host command; `{target} {char} {case_id} {map} {x} {y} {z}` substituted) + `--settle S`. A staging recipe, e.g. `--before '!./client.sh {target} type ".go xyz {x} {y} {z} {map}"' --before '!./client.sh {target} type ".go xyz {x} {y}"'`
(the second snaps a z=0 start to the ground).

**Zone texts** (item 687): LibRover tags the start node with `GetZoneText`/`GetRealZoneText`/`GetSubZoneText`/`GetMinimapZoneText`
(LibRover-1.0.lua:2887-2890) and files it into a zonematch region by them when the player cannot fly there (Region.lua:65-79).
The cases do not carry them (frozen), so `client-oracle zones CASES_DIR --target SLICE --char GM [--ids F] [--resume]` teleports
the GM character to each distinct start (default: the two `.go xyz` lines above), asks the `rzone` verb and writes the sidecar
`zones-<set>.json` here (`{case_id: {zone, realzone, subzone, minizone, indoors, at}}`, rewritten after every start; a start
the teleport missed -> `zones-<set>.errors.jsonl`, no entry). `preload` merges it as `case.zones` (`--zones FILE` adds one from elsewhere, `--no-zones` leaves all out) and
`harness` reads every `zones-*.json` too (`HARNESS_ZONES=FILE` adds one, `HARNESS_NO_ZONES=1` ignores them). A slice cannot write
here: it runs `zones -o docs/evidence/<set>/zones-set-v1.json` and passes that file to both; the main session copies it in after review, so both oracles answer the same texts; a case with no
entry answers `""` on both sides.

**Route ends carry their UiMap** (item 687, user 2026-10-19): LibRover routes between UiMap points (a player's is
`GetBestMapForUnit` + `GetPlayerMapPosition`), and world -> UiMap is ambiguous wherever maps overlap, so a case's `start.ui`
/ `dest.ui` = `{area, m, x, y}` is computed once, by `uimap_at.py`, from the data the server reads: the terrain grid's area
(`GridMap::getArea` over `data/maps`) and the game's assignment rule (`FindNearestMapAssignment`, World system; one
deviation, an area match ranks before a whole-map box - see the module). Both oracles route from it as-is (Rover.lua `endUi`,
`stubs.lua` `end_ui`); neither derives a UiMap from x/y. `gen-cases build` writes it, `gen-cases ui DIR` (re)writes it for
existing cases and deletes a case with an end on no UiMap. Not ported: the indoor (vmap WMO) area, so a point inside a city
WMO (Ironforge) takes the ground area.

## Internals

**Loading.** `harness` (Python, DB2 -> Lua tables via `dev-tools/wowdb2`) runs LibRover's engine and data under lupa's
bundled LuaJIT (`lupa.luajit21`); `lua/loader.lua` is the stub environment + file loader, `lua/stubs.lua` one function per
stub group. Load order is the xml's: `Libs/LibStub`, `CallbackHandler-1.0`, `HereBeDragons-2.0.lua` (Zygor fork
`HereBeDragons-ZGV`), then `Libs-Retail/Libs.xml` (LibTaxi data + LibTaxi, LibRover data, the baked
`Data-Retail/LibRoverCache_<faction>.lua`, `baked_neutral.lua`, then the engine `Libs/LibRover-1.0/lib.xml`). `HBDragons.lua`
is not loaded; HBD's `mapData` feeds `ZGV.MapCoords.MAPDATA`/`Mdist`. Stubbed libraries: `AceTimer-3.0` (no-op),
`LibBabble-SubZone-3.0` (identity), frames, events. Every global not stubbed raises `UNSTUBBED: <name>`; names the engine
only tests for existence are `NIL_OK` in `loader.lua`. `HARNESS_DISCOVER=1` logs an UNSTUBBED read and returns a permissive
ghost instead, to list every gap in one run (that route is never an oracle answer). `data_transit.lua:592` has `\<`, which
LuaJIT rejects: `loader.lua` retries a failing chunk with the backslash dropped from odd-length runs before a non-escape.

**Driving.** `LibTaxi:Startup({})` (UI-only steps no-op) then `Lib:DoStartup()`; `_StartupThread` is stepped with
`Lib:StartupStep(50)` until it dies; the search is `Lib:FindPath(0,..)` (the player, via the position stubs on `case.start`)
then `Lib:OnUpdate(1/60)` until `success`/`failure`. The clock is fake: it starts at 1000 s (CheckMaxSpeeds,
`LibRover-1.0.lua:4785`) and advances 0.5 ms per call. `Lib.UpdateConfig` copies `case.config` into `Lib.cfg`.
`player.known_taxi_nodes` is the bot's whole knowledge: after startup a listed node is `known = true` and every other node
`false` (never `nil`, which LibRover plans as "Try to Fly to"); a node with a real `taxinodeID` matches by id only, an id-less
or negative-id LibRover node by the TaxiNodes name before the comma. The client oracle does the same, so the logged-in
character's own flight paths (another account's warband) never leak in. The harness logs listed ids with no LibRover node.

**Coordinates.** World `{map,x,y,z}` is TrinityCore order (x north, y west) = `UnitPosition` = HBD's world vector. UiMap ->
world uses the map's primary `UiMapAssignment` (lowest `OrderIndex`). World -> UiMap: only a case's
start/dest, from its `ui` (above). Intermediate hop `z` is 0.

**Route mapping.** hop i = node i-1 -> node i, `kind` from node i's `link.mode`: swim->walk, portal/courtesy/teleport/mole->portal,
ship/ferry->ship, spell/astralrecall/mageteleport->spell, useitem/ghearth/dhearth/whistle->item, the rest as named; an unmapped
mode exits 2. `cost_s` = node.cost delta, `title` = node text without colour codes, `content_key` null. Instance transits are
collapsed into one hop (the entering link's kind, dst = the exit); `--raw-instances` keeps every hop.

**Stubs.** Profile-driven (nothing hard-coded): `player.level` -> `UnitLevel`, `ZGV.GetPlayerPreciseLevel`;
`faction/race/class` -> `UnitFactionGroup/Race/Class`, `ZGV.RaceClassMatch`; `known_spells` -> `IsSpellKnown`; `items` ->
`C_Item.GetItemCount/IsUsableItem`, `PlayerHasToy`; `completed_quests` -> `IsQuestFlaggedCompleted`, `completedq/completedallq`;
`active_quests` -> `C_QuestLog.IsOnQuest`, `questactive`, `haveq`; `auras` -> `GetPlayerAuraBySpellID`, `hasbuff`; `cooldowns`
-> `C_Spell.GetSpellCooldown`, `C_Container.GetItemCooldown`; `bind` -> `GetBindLocation` (nearest inn on the bind's map,
a heuristic); `world.active_events`/`time_utc` -> `C_Calendar`/`C_DateAndTime`/`GetServerTime`, with `ZGV:FindEvent`,
`ZGV.WorldEventIDs`, `ZGV.F.GetSecondsFromTime` compiled from the addon's own source; `world.phases` -> `ZGV.InPhase`;
`zones` (sidecar) -> the four zone-text APIs. Defaulted: on ground (`IsFlying`/`IsSwimming`/`IsIndoors` false, `GetUnitSpeed`
0,7,7,4.72), reputation **neutral** (`ZGV:GetReputation`, `C_Reputation.GetFactionDataByID` reaction 4), achievements not
earned, covenants false, no house, no garrison, Chromie time 0.

**Smoke expectations** (`cases/smoke/<case>.expect.json`, sidecars because `case.schema.json` has
`additionalProperties:false`): `found`, `must_use` / `must_not_use` = hop matchers `{kind?, title_re?, src_map?, dst_map?}`,
all given fields on one hop. Maps are MapIDs (all of Pandaria is 870), so a matcher names a place by its unique title.

**Case set** (`gen-cases`, `cases/set-v2/`, seed 687, snapshot 2026-10-19T23:26:09Z, kept outside git at
`$RUNTIME_ROOT/librover-snapshots/set-v2/` (99 MB); `cases/set-v1/` = seed 682, 2026-10-18, superseded: its snapshot is gone, so
its starts lack the server's recorded zone and a bot inside a city WMO (Ironforge) starts on the ground area). s1/s2 from a live snapshot (`gen-cases snapshot
--target live --out DIR`, the main session's; queries in `snapshot-queries.tsv`): spells `disabled=0`, items summed over
bags, rewarded quests, all `character_queststatus` rows as active, taxi node = bit i of byte j of `taximask` -> `8j+i+1`, merged with the
bot's battle.net account's `warband_taxi_mask` minus `NotAccountWide` nodes (what `Player::LoadFromDB` gives it at login),
live cooldowns, homebind, auras. s2: the bot's latest `bot_route_history` guide, anchor = nearest same-map step, then the
next steps >200 yd away or on another map (dest z 0). Skipped: an end on no zone/continent UiMap (a bot saved off every
map, item 737) and a dest within 5 yd of the start. s1: (bot, cross-map hop) pairs by class. No synthetic cases: the
s3g/s3e empty-state profiles were states no real character has and were removed (user 2026-10-19, item 687). `manifest.json` has per case `source`, `class`, `faction`, `band`, `cross_map`.

**Client oracle limits.** `GetFactionInfoByID` (`LibRover-1.0.lua:49`) and `GetAchievementInfo` (:4774) are file-local
captures, so reputation/achievement conds read the real character; `IsSpellKnown`/`UnitLevel`/`IsQuestFlaggedCompleted`/
`C_Spell.GetSpellCooldown` (:71-72) reach the overrides only through Rover.lua's early dispatchers (`rcases` reports
`dispatch`; an override `run` refuses anything but `early`); LibRover's faction (`myfac`, :777-778) is fixed at load, hence
one character per faction and `faction_mismatch`; taxi nodes are marked by `taxinodeID` only.
