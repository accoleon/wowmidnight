# Dungeon entrances — our baseline, measured 2026-09-29

The reference point for the cross-mine survey of dungeon-entrance handling (the per-mine findings are
appended below as each scout reports). Every line here was read in `trinitycore/` or queried from the live
`world` DB on 2026-09-29; nothing is inferred. **The mines' own code was not searched in this recce** — the
four scouts' reports below are the first evidence read from them, which is why this section is only our side.

## The chain, as our tree actually resolves it

| step | where | what it does |
|---|---|---|
| a player's dungeon release | `Player::RepopAtGraveyard` → `Player::GetDungeonEntrance()` (`Entities/Player/Player.cpp:4841`, `:20400`) | the entrance we added in patch 0214: the map's own entrance, else the instance-lock's |
| the map's entrance | `ObjectMgr::GetMapEntranceTrigger(mapId)` (`Globals/ObjectMgr.cpp:7295`) | **a linear scan of the areatrigger store**, returning the first trigger whose `Loc.GetMapId() == map` *and* which has an `AreaTrigger` DB2 record — so a map with several entrance triggers resolves by container order, not by data |
| which world-safe that trigger means | `areatrigger_teleport.PortLocID` → `world_safe_locs` | our 12.x table has only `ID, PortLocID, Name` — **no `target_map` and no coordinates** (a WotLK-era tree carries those in-table, a different mechanism) |
| fallback | `Player::GetInstanceEntrance(targetMapId)` (`:20373`) | (1) the instance script's `GetEntranceLocation()`; (2) else the active instance lock's `EntranceWorldSafeLocId` |
| who fills the script's value | `Map.cpp:3059` — `i_data->SetEntranceLocation(lockData->EntranceWorldSafeLocId)` | the **core**, from the lock. Nothing in `src/server/scripts` calls `SetEntranceLocation` *or* `SetTemporaryEntranceLocation` (verified: zero hits in that tree), so branch (1) above is a copy of branch (2) unless a script or `SetTemporary…` ever sets it |
| the finder's teleport-in | `LFGMgr::LoadLFGDungeons` → `GetMapEntranceTrigger(dungeon.map)` (`DungeonFinding/LFGMgr.cpp:302`) | the same scan. If a map has no trigger the dungeon is **locked out of the finder's pools** (item 92's fix), with a `sql.sql` ERROR naming it |
| the exit paths | `AreaTrigger.cpp:1298`, `Handlers/MiscHandler.cpp:691`, `Player.cpp:18691-18694` | all three go through `GetInstanceEntrance`/`GetEntranceLocation` |
| our bots' death recovery | `Bots/BotAI.cpp:1899` (`ReviveAtDungeonEntrance`) | `Player::GetDungeonEntrance()`, then revive at it |

## Data: the modern dungeon maps do carry entrances

`world_safe_locs` has rows on every dungeon map we checked, named for the era they came from:

```
map 34   -> 3599   Stormwind Jail Entrance Target
map 90   -> 3613 / 3619 / 3640   Gnomeregan Entrance Target / Entrance 02 / Teleport Target
map 2515 -> 100022  10.x Dungeon - The Azure Vault ...
map 2521 -> 100030  10.x Dungeon - Ruby Life Pools ...
map 2648 -> 100067  11.x Dungeon - The Rookery ...
```

So 0214's resolve is not a data-gap workaround for these maps: the trigger → `PortLocID` → world-safe chain
exists for them.

## The three places we look thin (the survey's targets)

1. **The rolling entrance is unimplemented.** `InstanceScript::ComputeEntranceLocationForCompletedEncounters(mask)`
   returns `nullopt` (`Instances/InstanceScript.cpp:561` is the only implementation), yet `Map.cpp:3175/3197`
   feed its result into `InstanceLockUpdateEvent` as encounters complete — i.e. the instance-lock entrance is
   *meant* to move with progress, and in our tree it never does.
2. **No script ever sets an entrance.** `SetEntranceLocation`/`SetTemporaryEntranceLocation` are declared and
   unused; a retail-shaped instance script sets the entrance for its own map, and `_temporaryEntranceId`
   exists precisely for a scripted interval.
3. **The entrance scan is order-dependent.** `GetMapEntranceTrigger` returns the first store match, so a map
   with more than one entrance trigger (map 90 carries three world-safes) resolves by container order rather
   than by anything the data says — worth knowing before trusting a per-map entrance.

## Per-mine findings

**RoleplayCore** (scout, 2026-09-29; vintage `5178ce90b1 2026-09-29 Merge branch 'master' of
github.com:TrinityCore/TrinityCore` — stock 12.x, at or very near the base commit we pin).

*Null result: nothing entrance-shaped that we lack.* Its surface is our upstream's shape or a strict subset —
and the negatives are the useful part:
- **No `Player::GetDungeonEntrance` at all** (that rung is patch 0214's, ours alone); its `GetInstanceEntrance`
  is the upstream version ours was built from, so a release there lands on whatever `GetClosestGraveyard`
  returns.
- `SetEntranceLocation` / `SetTemporaryEntranceLocation`: **zero callers in its whole `src/`**, and no Lua
  binding either (Eluna ships with the fork; `Entrance` in `LuaEngine` → 0 hits). So the "dead branch" is
  **upstream's shape, not a defect we introduced** — the two unexercised hooks the baseline named are
  unimplemented upstream, not mistuned here.
- `ComputeEntranceLocationForCompletedEncounters`: **no override in any of its instance scripts**, same as us.
- **The completed-dungeon exit is the identical same-map no-op we hit** (`LFGMgr.cpp:1376-1380` +
  `TeleportToBGEntryPoint` → `TeleportTo(m_bgData.joinPos)`).
- Dungeon death is stock `RepopAtGraveyard` (battlefield → the instance script entrance → `GetClosestGraveyard`).

**What that settles:** ROADMAP item 205 has **no upstream fix to borrow** — the no-op lives in the family of
trees we compare against, so the fix is ours to design (the `DungeonEnd` slice is doing exactly that).

**stefalwow** (scout, 2026-09-29; vintage `def0367395 2026-09-29 Core/Scripts/FSB: fix bots party/raid frame -
was broken after 12.1` — the same 12.x base as ours, and the nearest model of the four).

*No code fix to port — and one data table that looks like a fix but is a trap.*

- Byte-identical on every entrance point: the same `areatrigger_teleport(ID, PortLocID, Name)` schema (its legacy
  `target_map` + coordinate shape survives only in its 3.3.5-era SQL history), the same linear-scan
  `GetMapEntranceTrigger`, the same `GetInstanceEntrance` ladder, no `Player::GetDungeonEntrance`, no script
  calling `SetEntranceLocation`/`SetTemporaryEntranceLocation`, `ComputeEntranceLocationForCompletedEncounters`
  still `return {}`, and **the identical LFG exit no-op** (`if (GetMapId() == dungeon->map) TeleportToBGEntryPoint()`,
  no guard). Its dungeon release is the same dead instance branch with no areatrigger step — strictly weaker than
  patch 0214.
- **The one thing it has that we do not: a fully populated `lfg_dungeon_template`** — 1557 rows
  (`sql/custom/world/Tables/lfg_dungeon_template.sql`), which the LFG loader *prefers* over the areatrigger. Our
  table has **86 rows** (PK `dungeonId`), 18 of them zero-coordinate, and nothing is stranded: our loader's
  fallback fills from the areatrigger, and `grep "cant find areatrigger for map" logs/worldserver/Server.log`
  returns **0**, so no dungeon of ours is locked out of the finder.
- **Why importing that table would be a regression, not a gain:** the loader falls back to the areatrigger only
  when a row's `x = y = z = 0`, and stefalwow's **12.x rows are placeholders at (10,10,0)** — non-zero, so they
  pass the check and *win* over the correct trigger target, teleporting a party to (10,10,0). Its older rows are
  real, but our 86 rows or the trigger fallback already cover those dungeons.
- Dead in both trees: `MapEntry::GetEntrancePos` (the DB2 `CorpseMapID`/`Corpse.X/Y` primitive), the only
  script-free per-map entrance primitive either tree carries.

**What that settles:** nothing to port from stefalwow for entrances, and one plausible-looking import is now known
to be harmful. If a future item wants per-dungeon *authored* entry points (better placed than a trigger's target),
the rows have to be authored or sourced elsewhere — not copied from that table.

_(AzerothCore-wotlk and Voidspark are still sweeping; their sections land here when they report.)_


