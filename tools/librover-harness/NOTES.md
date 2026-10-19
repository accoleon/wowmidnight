# Lua harness - notes (item 680, T1a of umbrella 678)

`harness route <case.json>` runs LibRover's real engine + data in-process under lupa's bundled LuaJIT
(`lupa.luajit21`, pinned in the script header; no system lua) and prints one route JSON (`oracle: "lua"`).
Files: `harness` (Python driver, DB2 -> Lua tables via `dev-tools/wowdb2`), `lua/loader.lua` (stub environment +
file loader), `lua/stubs.lua` (one function per stub group, extend in place for 681).

## Run

    tools/librover-harness/harness route tools/librover-harness/examples/case_b.json > /tmp/r680.json   # exit 0
    tools/librover-harness/check-contract --route /tmp/r680.json        # route ok: found=true hops=12   (or: harness validate)
    tools/librover-harness/check-contract docs/librover-port.md         # schemas ok: 3 case(s), 3 route(s) / source refs ok: 104/104

Measured wall clock for case_b (this host): **0.9 s** total (db2 load 0.4 s, addon files 0.1 s, startup 12 frames +
search 0.2 s). Cases a and c also run in < 1 s. Acceptance bound is 120 s.
Exit status: 0 found, 1 no route or an UNSTUBBED hit, 2 usage/runtime error. `--raw-instances` keeps hops inside
instance maps; `HARNESS_DISCOVER=1` makes an UNSTUBBED read log + return a permissive ghost instead of raising, to list
every gap in one run (the route is then untrustworthy - never use it as an oracle answer).

## How it loads

Load order is what the xml files say: `Libs/LibStub`, `CallbackHandler-1.0`, `HereBeDragons-2.0.lua` (a Zygor fork, lib
name `HereBeDragons-ZGV`), then `Libs-Retail/Libs.xml` (LibTaxi data + LibTaxi, LibRover data files, the baked
`Data-Retail/LibRoverCache_<faction>.lua`, `baked_neutral.lua`, then `Libs/LibRover-1.0/lib.xml` = engine). The addon
table every file receives as `...` is the `ZygorGuidesViewer` global (stubbed). `HBDragons.lua` (Zygor shim: pins,
`FixPhasedContinents`) is not loaded; HBD's own `mapData` feeds `ZGV.MapCoords.MAPDATA`/`Mdist`.
Stubbed libraries: `AceTimer-3.0` (no-op timers), `LibBabble-SubZone-3.0` (identity table), frames/`CreateFrame`, events.
The engine starts from the baked neighbourhood cache (version 728 == data version 728), exactly as the client does.

Every global not stubbed raises `UNSTUBBED: <name>` (metatable `__index` on the env, on `ZGV`, `ZGV.db*`, `ZGV.Parser.*`,
`ZGV.MapCoords`, `ZGV.Localizers`, `C_*` tables). Names the engine only tests for existence are in `NIL_OK`
(`loader.lua`; incl. `LibStub`, `DEBUG_MATCHING`, `PlayerGetTimerunningSeasonID`).

Driving: `_StartupThread` is stepped with `Lib:StartupStep(50)` until the thread dies (12 steps); the search is
`Lib:FindPath(0,..)` (am=0 = "the player", via the `GetBestMapForUnit`/`GetPlayerMapPosition`/`UnitPosition` stubs on
`case.start`) then `Lib:OnUpdate(1/60)` until the handler gets `success`/`failure`. The clock (`debugprofilestop`,
`GetTime`) is fake: it starts at 1000 s (CheckMaxSpeeds, `LibRover-1.0.lua:4785`, treats a young clock as "checked <1 s
ago") and advances 0.5 ms per call. `Lib.UpdateConfig` is replaced by "copy `case.config` into `Lib.cfg`", so `GetCFG`
returns the case's values and `ZGV.db` is never read for config (`ZGV.db.profile.pathfinding`/`char`/`global.travelmode`
exist only so `DoStartup` runs).

## Coordinates

World yards `{map,x,y,z}` are TrinityCore order (x north, y west), which is also what `UnitPosition` returns and what
HBD's `GetWorldPosFromMapPos` vector holds (`GetXY()` = x, y). UiMap -> world uses the primary `UiMapAssignment` of the
map (lowest `OrderIndex`): `worldX = RegionMax.x - v*(range)`, `worldY = RegionMax.y - u*(range)`, scaled by
`UiMin/UiMax`. `C_Map.GetMapWorldSize` is the same box extrapolated to the full map.
World -> UiMap (case start/dest, `GetBestMapForUnit`) cannot use terrain areas, so `API.world_to_ui` picks among the
zone/dungeon-type assignment boxes holding the point: (1) drop a box that contains every other candidate (The Great
Sea), (2) if one box lies inside another (Ironforge inside Dun Morogh) keep the inner ones, (3) nearest box centre as a
fraction of box size (Blasted Lands over Swamp of Sorrows at -11038,-3445). **Heuristic; 681 should revisit** (a profile
could carry an explicit UiMap hint, or areas could come from AreaTable + world DB).
`z` of an intermediate hop endpoint is 0 (UiMap has no z); the first `src` / last `dst` are the case's start / dest.

## Route mapping

hop i = result node i-1 -> node i, `kind` from node i's `link.mode`: walk/fly as is, swim->walk, portal/courtesy/
teleport/mole->portal, ship/ferry->ship, zeppelin, tram, taxi as is, spell/astralrecall/mageteleport->spell,
useitem/ghearth/dhearth/whistle->item, hearth->hearth. An unmapped mode is an error (exit 2), not a guess.
`cost_s` = node.cost delta; `total_cost_s` = last node.cost; `title` = node text with colour codes stripped;
`content_key` = null (s10 item 3). **Instance transits are collapsed**: Deeprun Tram is portal-in, walk inside map 369,
portal-out; the default output is ONE hop (kind of the entering link = `portal`, dst = the exit), so case_b's endpoints
are all map 0 as the acceptance asks. `--raw-instances` gives the 3 hops through map 369. Decision for 683 (diff): apply
the same collapse to the C++ router's route, or switch the default.

case_b result (this host): found, total_cost_s 1005.0, 12 hops (walk to the Ironforge tram portal, tram to Stormwind,
walk Stormwind -> Elwynn -> Deadwind Pass -> Swamp of Sorrows -> Blasted Lands). It does not use the level-58 portal
(gameobject 195141); the example `route_b.json` is a shape illustration and was not matched.

## Fixes the real data needed under LuaJIT

- `data_transit.lua:592` has `\<` in a string: PUC Lua 5.1 (WoW) reads it as `<`, LuaJIT 2.1 rejects it. `loader.lua`
  retries a failing chunk with the backslash dropped from odd-length runs before a non-escape character (only on that error).
- The engine captures many globals as locals at load, so those must exist before the file loads (e.g. `C_Housing`,
  `C_Spell`, `BASE_MOVEMENT_SPEED`, LibTaxi's `TaxiNodeName`...).

## Stubs that are real (profile/DB driven) vs defaulted

Real: `UnitLevel/FactionGroup/Race/Class`, `IsSpellKnown`, `IsQuestFlaggedCompleted`, `C_Item.GetItemCount/IsUsableItem`,
`PlayerHasToy`, `C_UnitAuras.GetPlayerAuraBySpellID`, ConditionEnv `hasbuff/questactive/completedq/completedallq/
isevent` + `ZGV:FindEvent` (case `world.active_events`, upper-cased like `Parser.lua`), `ZGV.InPhase`, `UnitPosition`,
`GetBestMapForUnit`, `GetPlayerMapPosition`, `GetInstanceInfo`, `GetBindLocation` (name of the nearest inn node to
`player.bind` on its map), `C_Map.GetMapInfo/GetMapChildrenInfo/GetWorldPosFromMapPos/GetMapWorldSize/GetMapLevels`
(UiMap, UiMapAssignment, ContentTuning min/max level), `ZGV.GetMapInfo/GetMapContinent/GetMapNameByID`,
`ZGV.MapCoords.Mdist/MAPDATA`.
Zone texts (`GetZoneText/GetRealZoneText/GetSubZoneText/GetMinimapZoneText`): the case's `zones` from the
`zones-<set>.json` sidecar the client measured (`client-oracle zones`, item 687), else `""`.
Defaulted ("false/zero", s4a last rows): on ground (`UnitOnTaxi/IsFlying/IsSwimming/IsSubmerged/IsIndoors` false,
`GetUnitSpeed` 0,7,7,4.72), `C_PlayerInfo.GetGlidingInfo` false, reputation zero (`C_Reputation.GetFactionDataByID`, `ZGV:GetReputation`), `GetAchievementInfo`
not earned, covenants false, `C_Traits.GetConfigIDByTreeID` nil, no house (`C_Housing`, `C_HousingNeighborhood`,
`ZGV.Modules.Housing.House` nil), `C_Garrison.GetGarrisonInfo` nil (no garrison; item 713, was the whole table absent).

## What 681 did (profile drives the stubs; smoke cases)

`harness smoke [DIR]` (default `cases/smoke`) routes every `<case>.json`, validates the route against `route.schema.json`,
checks `<case>.expect.json` and prints `PASS <id> found=<b> hops=<n> total=<s>` / `FAIL <id> <matcher>` then
`smoke: N/10 pass` (exit 0 only when all pass; ~8 s for 10 cases). `case.schema.json` has `additionalProperties:false`, so the
expectations are **sidecar** files. Vocabulary: `found`; `must_use` / `must_not_use` = lists of hop matchers
`{kind?, title_re?, src_map?, dst_map?}` (all given fields must hold on one hop; `title_re` is a regex search over the
cleaned hop title; maps are MapIDs, so **all of Pandaria is 870** - a matcher cannot say "from Jade Forest" by `src_map`,
it says it by the unique title).

Profile field -> stub map (nothing below reads a hard-coded value):

| profile field | stub that reads it |
|---|---|
| `player.level` | `UnitLevel`, `ZGV.GetPlayerPreciseLevel` |
| `player.faction/race/class` | `UnitFactionGroup/UnitRace/UnitClass`, `ZGV.RaceClassMatch` (new) |
| `player.known_spells` | `IsSpellKnown` |
| `player.items` | `C_Item.GetItemCount/IsUsableItem`, `PlayerHasToy` |
| `player.completed_quests` | `C_QuestLog.IsQuestFlaggedCompleted`, ConditionEnv `completedq/completedallq` |
| `player.active_quests` | `C_QuestLog.IsOnQuest` (new), ConditionEnv `questactive`, `haveq` (new) |
| `player.auras` | `C_UnitAuras.GetPlayerAuraBySpellID`, ConditionEnv `hasbuff` |
| `player.cooldowns` | `C_Spell.GetSpellCooldown` (also feeds `Lib:GetCooldownWithoutGCD`, which LibRover calls at :2225/:2338), `C_Container.GetItemCooldown`; remaining s > 0 -> `{startTime = now, duration = remaining}` |
| `player.known_taxi_nodes` | `Node.known = true` on the matching `LibRover.nodes.taxi` after startup (`API.drive`); by `taxinodeID` or, for nodes without one, by the DB2 TaxiNodes name before the comma (heuristic). Unlisted nodes stay `nil` ("maybe"), not `false`: LibTaxi's own source is a scan of the open taxi map, which the harness never runs. Verified: ids 2,6,7 mark 3/3 nodes (case_b route unchanged) |
| `player.bind` | **still the nearest-inn heuristic** (`GetBindLocation` -> nearest `LibRover.nodes.inn` on the bind's map); an exact read needs the hearth-binding inn named per profile, not cheap |
| `world.active_events`, `world.time_utc` | `C_DateAndTime.GetCurrentCalendarTime` (= `time_utc`), `C_Calendar.GetNumDayEvents/GetDayEvent` (every name = a running `HOLIDAY` event, start `time_utc - 1 d`, end `+ 1 d`, `eventID` reverse-looked from `ZGV.WorldEventIDs`), `GetServerTime`. **`ZGV:FindEvent`, `ZGV.WorldEventIDs` and `ZGV.F.GetSecondsFromTime` are the addon's own source text** (`ZygorGuidesViewer.lua:3342/3358`, `Functions.lua:2189`) extracted and compiled unchanged (`load_addon_source`); `isevent` is Parser.lua:583 as written; `ZGV.IsSecret` is false. The 680 case-name-compare `FindEvent` stub is gone |
| `world.phases` | `ZGV.InPhase` (exact name compare) |
| `start`, `dest` | `UnitPosition`, `GetBestMapForUnit`, `GetPlayerMapPosition`, `GetInstanceInfo`, `FindPath` target |

New minimal stubs for names a smoke case reached (each commented in `stubs.lua`): ConditionEnv `haveq`, `covenantfeature`
(0 = no covenant network), `ZGV.RaceClassMatch`, `C_QuestLog.IsOnQuest`. Strict mode still raises for the rest. Still unstubbed and
**not reached** by any of the 10 cases: `C_TaxiMap.*`, landmarks, `C_Scenario`, `HasFlyingMount`, `C_MountJournal`,
`C_Map.GetMapRectOnMap`, ConditionEnv `skill`, the `HBDragons.lua` shim.

### Smoke cases (`cases/smoke/`, start/dest from `data_transit.lua`'s zone %-coords through the harness's own UiMap transform)

All Alliance human warrior (Horde orc warrior), level 70, bind in the faction capital, `use_hearth:false` (a hearth to a capital
bind would otherwise trivialise 1, 2, 7-10; recorded per the brief), except 5/6 (Dwarf priest, `use_hearth:true` as `case_b`).
Cases 7 and 10 set `completed_quests:[67030]` (the Valdrakken portals' `PlayerCompletedQuest(67030)` cond). Case 1-4 and 8-9
differ only in `world.active_events`.

Choices where the first matcher was too loose (the invariant was made *more precise*, never weaker):
- case 2: `src_map:870` is the whole of Pandaria; the no-event route legitimately uses the Vale of Eternal Blossoms mage-tower
  portal, titled "Click the Portal to Stormwind City". The event portal's title is exactly "Click the Portal to Stormwind", so the
  matcher is `Scenic Getaway|Portal to Stormwind$`.
- case 9: the permanent Horde exit (data_transit.lua:2025) is used (walk hop titled "Click the Portal to Orgrimmar", then a portal
  hop "Arrive at Orgrimmar"), so the matcher also requires `kind:portal`; case 8 (event on) has the same matcher satisfied.
- case 5: L20 and L60 (case 6) return the **same route** (12 hops, 1005.0 s, Deeprun Tram): the Honor Hold mage portal (:1619) is also
  gated by `chromie 6` (`UnitChromieTimeID` = 0), so level alone does not open it. Case 6 therefore only guards `found`.

Counterfactual (case 1 with `active_events` flipped to `[]`, then restored):

    FAIL smoke-01-jf-sw-lita must_use {"kind": "portal", "title_re": "Click the Portal to Stormwind$", "src_map": 870, "dst_map": 0}
    smoke: 9/10 pass

## Left for 683 (C++ diff) and later

- `GetBindLocation` is still a heuristic; `world_to_ui` is still the box heuristic (a profile UiMap hint would remove it).
- Taxi "unknown" (`known == false`) is never set, only `true`; a case that needs a *known-absent* taxi cannot be written yet.
- Instance-transit collapse (see Route mapping) still needs the C++ side's decision. Hop `z` of intermediate nodes is 0.
- Not profile-driven: reputation, achievements, covenants, housing, garrison, mounts/flying (`IsFlying`, `GetUnitSpeed`: ground), `Chromie` time (0).
- `harness smoke` expectations are a Lua-oracle contract; 683 should run the same `.expect.json` against the C++ route (`found`, `must_use`,
  `must_not_use` are oracle-independent).
- `HBDragons.lua` shim not loaded; `C_Map.GetMapGroupID/GetMapGroupMembersInfo` nil; `MapCoords.lua` fix-ups not replicated.

## 682 case set (`gen-cases`, `cases/set-v1/`)

Frozen set: 510 cases (s1 57, s2 297, s3g 120, s3e 36), 3.0 MB, built from the main-session snapshot of 2026-10-18 06:42:10 UTC
(`stacks/evidence-archive-2026-10-17/i682-snapshot`, not committed; `gen-cases snapshot --target live --out DIR` reproduces the layout
from `snapshot-queries.tsv` and is the main session's to run) with seed 682. `gen-cases build` is deterministic (rebuild = empty `git status`);
`gen-cases check` schema-validates and prints `set-v1: N/N schema-valid` + one `coverage:` line. `manifest.json` has per case
`source` (s1/s2/s3g/s3e), `class` (A/B/C/D/677/other, bot-next-step, guide-start, k<kind>), `faction`, `band`, `cross_map`
(+ `hop` / `edge`). `coverage.md` has the tables, the edge-kind x faction matrix (one miss: kind 6 zeppelin has no Alliance edge) and the fill note.

Rules as built:
- **Player state**: s1/s2 from the snapshot tables (spells with `disabled=0`, items summed by entry over all bags, rewarded quests `active=1`,
  all `character_queststatus` rows as active, taxi nodes = bit `i` of byte `j` of `taximask` -> node `8j+i+1`, cooldown remaining = `time` - snapshot unix, expired dropped,
  homebind, auras). Race -> faction table in the tool (ChrRaces `Alliance` field: 0 Alliance, 1 Horde); 145 of the 146 bots are Alliance, so s1/s2 are almost all Alliance.
  s3: Human/Orc Warrior, empty state, bind Stormwind inn (case_b) / Orgrimmar (smoke-08), level = band midpoint (or the guide's `level_min` when higher); edge cases L90
  (the edge `gate_id` is an opaque hash, so a lower-level gate is not decoded). Edge kind 8 puts `db_ref_id` (the spell) in `known_spells`, kind 9 with `db_ref_type` 5 puts the item in `items`; the start is the faction bind. Other edges start 30 yd (+x) from `src_*`.
- **s2**: guide = `route_key` of the bot's latest `bot_route_history` row, steps with `world_x` (faction rows = bot faction, else Both), anchor = nearest same-map step (else lowest `step_order`), the next 2 steps >200 yd from the previously chosen one or on another map. z of every guide-step destination is 0.0.
  Fill: 469 cases came out of the rules, so 41 third-step `s2-<bot>-3` cases top the set up to 510.
- **s1**: 272 distinct (bot, hop) pairs, classified A (entries 411616/414929), B (420909/420910), D (293894), other; sampled one bot first. Hop dest map = `bot_travel_edge.dst_map` for hop ids < 2^31, else from the title (Stormwind 0, Orgrimmar 1, Hellfire 530); the dest is the next guide step on that map. Class C (no cross-map log lines exist) = bots on a Deepholm/Thaldraszus guide, dest = the guide's first step. 677 = the four Ironforge bots x Blasted Lands steps 36/45 (Alliance rows).
  Class B/other coverage is small because the log's biggest B-like hits (420913, 420982...) are in `other`.
- **s3g**: 12 per faction x band (10-29..80-90) from guides whose level range overlaps the band; "Both" guides go to a faction by a stable hash. Dest = first step of another usable guide in a different (map, area).

For 683: the set is oracle-neutral (no expectations, no route); a case's `purpose` names what it is meant to exercise. `known_taxi_nodes` for s1/s2 are the real node ids, which the harness marks `known=true` only. s2/s1 dest z = 0.0 and several starts are indoors/instance positions (maps 369, 609, 646...), so expect UNSTUBBED or no-route outcomes there.

## 683 (oracle diff)

Selftest (`harness diff --selftest`, ~8 s):

    selftest: seeds smoke-01-jf-sw-lita=c smoke-02-jf-sw-no-event=b smoke-03-sw-jf-lita=a, control smoke-04-sw-jf-no-event matches
    selftest: ok

- The Lua routes carry no `content_key` (null), so the b-seed moves a portal hop's `dst` 100 yd; a key on only one side falls back to endpoints.
- Match is by `case_id`, not filename. Only the first failed clause (a, then b, then c) is reported/ledgered per case.
- `ledger.jsonl` does not exist until the first real mismatch.

Left for 689: run each `.expect.json` (`found`, `must_use`, `must_not_use` are oracle-independent) against the cpp oracle's routes, produce
cpp route JSONs, and run the first real `lua~cpp` diff, recording the baseline pass rate on item 678.

## 686 (client oracle: addon verbs + override layer + host driver)

Source-only; the live round trip is item 687. Pieces: `tools/client-testing/addons/WowTestHarness/Modules/Rover.lua`
(verbs `route <case_id>`, `rpoll <job>`, `rcases` over the `.wth get` RPC; README section "The LibRover oracle verbs"),
`tools/client-testing/rover-selftest.lua` (offline, fake `Lib`, in `tests/selftest.sh`) and `client-oracle`
(`preload` / `run`, both with `--dry-run`).

Override coverage (section 4a, all from the case profile for one job, restored after): `UnitLevel`, `ZGV:GetPlayerPreciseLevel`,
`UnitFactionGroup/Race/Class`, `ZGV:RaceClassMatch`, `IsSpellKnown`, `C_Item.GetItemCount/IsUsableItem`, `PlayerHasToy`,
`(C_QuestLog.)IsQuestFlaggedCompleted`, `C_QuestLog.IsOnQuest`, ConditionEnv `questactive/haveq/hasbuff`, `GetSpellCooldown`,
`C_Spell.GetSpellCooldown`, `C_Container.GetItemCooldown`, `GetBindLocation` (nearest inn on the bind's map, as the harness),
`C_UnitAuras.GetPlayerAuraBySpellID`, `UnitBuff`, the five position APIs + `Lib:GetPlayerPosition`, the on-ground defaults,
`Lib:GetCFG` for the case's `config{}` keys, `C_Calendar`/`C_DateAndTime`/`GetServerTime` from `world.active_events`/`time_utc`,
`ZGV.InPhase`, taxi `node.known` (saved and restored). The search is `Lib:FindPath(0,0,0,bm,bx,by,handler,{},true,true)`
after a `Lib:Abort` when `Lib.calculating`; the real `Lib:OnUpdate` drives it.

Known limits: `GetFactionInfoByID` (LibRover-1.0.lua:49) and `GetAchievementInfo` (:4774) are file-local captures taken at load and
cannot be overridden (reputation/achievement conds read the real character); `IsSpellKnown`/`UnitLevel`/`C_QuestLog.IsQuestFlaggedCompleted`/`C_Spell.GetSpellCooldown` (:71-72) are
captured too and reach the overrides only through Rover.lua's early dispatchers, installed on WowTestHarness's ADDON_LOADED when
the preload sets `WowTestHarnessRover.dispatch` (`rcases` reports `dispatch`; an override `run` refuses anything but `early`, item 687); LibRover's faction (`myfac`, :777-778) is fixed at
load, hence the per-faction character and `faction_mismatch`; a user Zygor travel mid-search is aborted; taxi name matching
("before the comma") needs a node-name source the client does not expose by id, so the client oracle marks taxi nodes by
`taxinodeID` only; `z` of intermediate hop points is 0 as in the harness.

Left for 687: the C_Map world vector order (resolved 2026-10-18, item 687 run 5: it is TC order `x = TC x, y = TC y`; the swapped
assumption mirrored every override destination across x=y, so no-riding cases came back 'Destination unreachable'); the zone texts (found in the run 7 review: Rover.lua left the four zone-text APIs real, so a no-riding override start was filed into the zonematch region of wherever the character stood - LibRover-1.0.lua:2887-2890, Region.lua:65-79 - and came back 'Destination unreachable'; both oracles now answer the measured sidecar, item 687); the real `C_Map.GetMapPosFromWorldPos` picking the UiMap the harness' `world_to_ui` heuristic picked; reply paging
if a route exceeds the cap; running set-v1 and diffing `lua~client`.

## 713 (taxi oracle: LibTaxi:Startup runs)

Before 713 the harness never ran `LibTaxi:Startup` (`LibTaxi-1.0.lua:131-183`, called at `ZygorGuidesViewer.lua:824`), so
`MergeData` never gave a node `taxicosts` (`:927`) and LibRover's `InitializeTaxis` (`LibRover-1.0.lua:1197-1201`) linked
0 of 620 taxi nodes: every set-v1 route had 0 taxi hops. Its `ZGV.CoroPairs` stub was also `pairs(t)`, which ignores the
`IterateCZNN` iterator MergeData walks; it is now the real coroutine iterator (`Functions.lua:655-663`).

`API.drive` now runs the real `Startup({})` before `Lib:DoStartup()` (the order the addon runs them in; Startup also sets
the file's `ZGV`/`LibRover` locals, so its steps cannot be called alone). Its UI-only steps are no-ops:
`ImportTaxiDataFromGame` (open taxi map scan), `HookMapChange`, `HookTaxiAborts`, `HookTakeTaxiNode`. New stubs it needs:
`ZGV.AddMessageHandler`, `ZGV.DIR`, `ZGV.db.global.taxitimes`, `ZGV.Pointer:SanitizePhase` (identity, as the real one).
The save is empty, so `MarkKnownTaxis` leaves `known` nil; `player.known_taxi_nodes` is applied after startup as before,
now also matching the `taxinodeID`s MergeData filled in. The log line `taxi nodes N taxi links L with-taxicosts C` is the
diagnostic: s1-A-Jethro-12 gives `620 / 2898 / 617` (live `bot_travel_edge` kind 11 = 2923), known marked 222/225.

Set-v1 route-all after 713 (2026-10-18, 8m27s): 510 routes, 372 found / 138 not (was 370/140), 205 routes with a taxi
hop, 574 taxi hops (was 0); other hops walk 1346, portal 272, zeppelin 18, hearth 17, ship 15, fly 10, item 3; 0 UNSTUBBED.
A taxi-linked route reached the Lunarfall portal `{cond:}` (data_transit.lua:2094), so `C_Garrison` is a stub, not NIL_OK.
