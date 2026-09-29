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

## What the baseline measures, and the three places we look thin

One measured detail, set straight because two readings collided here at first — and the *scout was right*: the
lock's `EntranceWorldSafeLocId` **is consumed at runtime**. It is written by the update path
(`InstanceLockMgr.cpp:365-366`) and two save statements (`:392`, `:427`; shared update `:416-417`), and read at
`Map.cpp:3041`/`:3059` (seeding the instance script's `_entranceId` at instance construction) and
`Player.cpp:20394` (the ladder's fallback). What the lock's **load** does not do is read the column back — both
SELECTs carry `(instanceId, data, completedEncountersMask)` and `(guid, mapId, lockId, instanceId, difficulty,
data, completedEncountersMask, expiryTime, extended)` — so after a boot the value is 0 until something writes it.
"Written but not read back at startup" and "consumed at three sites" are both true of *different* things; only the
first is about persistence. That is precisely why patch 0214's areatrigger rung is the load-bearing one: it does
not depend on the lock.

The three places we look thin:

1. **The rolling entrance is never computed.** `InstanceScript::ComputeEntranceLocationForCompletedEncounters(mask)`
   returns `nullopt` (`Instances/InstanceScript.cpp:561` is the only implementation), while `Map.cpp:3175/3197`
   feed its result into `InstanceLockUpdateEvent` as encounters complete — the lock's entrance is *meant* to move
   with progress and in our tree it never does. Not to be confused with the paragraph above: that value is applied,
   this one is never produced.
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

- **What a ported or authored table would add** (if a future item wants it): *deliberate* per-dungeon entry
  points rather than whatever target the map's entrance trigger happens to carry, plus `requiredItemLevel`
  (ours defaults to 0). Today neither is needed: our fallback places correctly, and our loader locks nothing out.

**AzerothCore-wotlk** (scout, 2026-09-29; `mod-playerbots/azerothcore-wotlk` branch `Playerbot`, HEAD
`7f12e89ee5f467a50e62eba1d525eac7dc953d03`, a depth-1 clone taken 2026-09-29 by
`wow-update-third-party-cores`; **WotLK 3.3.5a**, actively maintained — a *different era* from ours, not a stale
snapshot of it, which is what makes it the interesting one).

*Null on the whole entrance surface, with one behavioural difference worth porting.*

- It has **no `EntranceLocation` concept at all**: `SetEntranceLocation`, `SetTemporaryEntranceLocation`,
  `ComputeEntranceLocationForCompletedEncounters`, `GetEntranceLocation`, `PortLocID` and `world_safe_locs` have
  **zero hits in its entire `src/`**. Its answer to "where is this dungeon's door" is three WotLK-era mechanisms:
  `areatrigger_teleport` with **in-table coordinates** (the pre-migration schema), `graveyard_zone` plus
  `Map.dbc entrance_map/entrance_x/y` for releases, and a **dedicated persisted LFG entry point**
  (`character_entry_point`) for exits.
- **The port candidate — entry-point hygiene, which addresses the *cause* of our same-map exit no-op** (item 205):
  their exit target is never `dungeon->map`'s coordinates. `LFGMgr::TeleportPlayer(player, true)` does
  `if (player->GetMapId() == uint32(dungeon->map)) player->TeleportToEntryPoint();` — the same-map case is
  exactly the one that gets the entry point. `Player::TeleportToEntryPoint()` reads
  `m_entryPointData.joinPos`, clears it, and falls back to homebind; `SetEntryPoint()` re-captures when the
  stored point is invalid and **clears to MAPID_INVALID before resolving**, then resolves
  `GetClosestGraveyard(...)` — which for an instance map returns a graveyard on the dungeon's **entrance map**,
  so the destination is off-instance *by construction* and a failed resolve cannot leave a stale in-instance
  target. For us this is **not a drop-in**: `TeleportToEntryPoint`, `SetEntryPoint`, `m_entryPointData` and
  `character_entry_point` have **zero hits** in our tree — the mechanism would have to be added; the *hygiene*
  (resolve off-instance, never keep a stale in-instance target) is what transfers, and two resolves already
  exist here: `ObjectMgr::GetGoBackTrigger` (the parent-map exit trigger, confirmed by the stefalwow scout) and
  a graveyard/`world_safe_locs` on the entrance map. Handed to the `DungeonEnd` slice while it is designing
  that fix, with the trap that `GetDungeonEntrance()`'s world-safe for map 34 (3599) is **on map 34 itself** —
  a revive point, not an exit target.

**What that settles:** nothing else entrance-shaped to port from the WotLK line, and a concrete, causal
improvement to our own exit path that our current design would otherwise have missed.

**Voidspark** (scout, 2026-09-29; HEAD `cb13b0d29096` — "Release 12.1 startup crash fix pack 1.0.2", upstream
`github.com/Nasris8583/Voidspark`, cloned ~2026-09-26; **TrinityCore 12.1.0 / client build 69404 at source
revision `4b7f8f62124c`** — the same core generation as ours, one patch level behind).

**Method trap, for anyone mining this repo again.** Voidspark is a *packaging* repo: **no `src/` tree on disk**,
only `patches/0001-Port-Playerbot-V2-to-TrinityCore-12.1.0.69404.patch` (11.7 MB, 290 779 lines, 572 files).
`grep` over that file stops at ~4 MB (~line 124k) while its core hunks sit past line 266k, so every core fact
below was read by line-range on the patch. A grep-only sweep of Voidspark silently reads nothing.

*Server side: stock plus nothing.* The finder places a party at `lfg_dungeon_template.position_x/y/z`, with the
`areatrigger_teleport.PortLocID` → `world_safe_locs` fallback **applied at load** inside `LFGMgr::LoadLFGDungeons`
("No teleport coords in database, load from areatriggers") — the same pair we have, so no mechanism to port. It sets
and consumes **no `InstanceScript` entrance** (the patch touches no `Instances/*` file, contains no instance script
and no `SetEntranceLocation` call) and it **does not touch the same-map exit no-op**.

*What it does instead is bot policy, not a core fix:* on `dungeon_complete()` (not in combat, not casting, no human
inside) a bot leaves through a nearby game object whose `teleport_dest_map != here` (5 y interact, else walk to
30 y and interact), else `can_hearth()` → `hearth()`, else park — exiting *before* the LFG teardown instead of being
teleported out. On a dungeon death it runs a corpse run: release to the graveyard, walk the ghost back to the
**portal** (`MapEntry::GetEntrancePos`, Map.db2 `CorpseMapID` + entrance x/y) and rely on TC's server-side
auto-resurrect on portal re-entry, with a 25 s `SpiritResurrect` fallback. The corpse run is the mechanism rejected
here on 2026-09-29 as too error-prone, and our 0214 revive-at-the-entrance is the stronger answer; the exit ladder
sidesteps the no-op rather than fixing it.

*The five things actually worth taking*, ranked, each verified absent or unanalogued in our tree:

1. **A server-side post-teleport off-mesh rescue** — `PostTeleportSnap` / `SafeNearTeleport` / `SnapToGround` /
   `NearestNavPoint`. Absent from our `Bots/` layer, and the exact fix for a bot that lands on an off-mesh
   `world_safe_locs` entrance and then fights `move_blocked`. **This is a seam patch 0214 opened**: reviving a bot
   *at* the entrance trades the corpse run for a teleport to a position nothing verifies is on the mesh.
2. **The generator's entrance handling** — a cylinder search (`SNAP_RINGS` × `SNAP_ZS`) invoked *only* when the raw
   entrance is `FARFROMPOLY_START`, ranked by forward status then proximity, plus a `MESH GAP` / `ENTRANCE
   DISCONNECT` classifier and a write gate that never wipes a validated route: a per-map, navmesh-verified entrance
   anchor and a diagnosis vocabulary we have no analogue of.
3. **`MAP_STEP_OVERRIDE = {33: (12.0, 14.0)}`** — the pattern for a per-map route-data override, whose trigger is
   the runtime's >15 y off-mesh-jump false positive on SFK's cell→Silverlaine leg.
4. **`playerbot_nav_links`** — verified, hot-reloadable DB traversal links threaded through the chain. We have the
   validator (item 224's `dev-tools/nav-links/`) but nothing hot-reloadable feeding a run.
5. Two cheap anchors: `BotAI::inside_entrance_*` (the first observed in-instance position, for wipe-regroup — the
   mined tree had to fix its own rule because it read the *parent-map* ghost port instead), and
   `MapEntry::GetEntrancePos` as the "outside of this instance's portal" primitive.

*One clarification of our own earlier note:* the "snap the LFG entrance to the mesh" line in
`voidspark-findings.md` is about a **walking crumb**, not an entrance — the generator reads the same
`lfg_dungeon_template` row, snaps it, writes it as `seq=0` of `playerbot_dungeon_routes`, and the server consumes it
as route waypoint 0 for the boss navigator. Nothing sets an entrance from it.

## What the survey concludes

- **The mechanism is settled, and our patch 0214 is the family's only entrance improvement.** All four mines resolve
  doors the way we do (the WotLK tree, the pre-migration way); none has `Player::GetDungeonEntrance`, none sets an
  `InstanceScript` entrance, none computes the rolling completed-encounters entrance. So both unexercised hooks in the
  baseline are unimplemented *upstream*, not mistuned here — and on this evidence they are not worth implementing
  for their own sake.
- **Item 205 has no upstream fix to borrow** (RoleplayCore and stefalwow hit the identical same-map no-op; Voidspark
  and AzerothCore-wotlk sidestep it in their bot layer rather than fixing it), but **AzerothCore-wotlk's entry-point
  hygiene names the cause** — capture an off-instance target, clear before resolving, never keep a stale in-instance
  one — and that is with the `DungeonEnd` slice now.
- **One tempting import is a trap — and the stranding it looked irrelevant to is real.** stefalwow's
  `lfg_dungeon_template` (1557 rows) would override correct trigger targets with 12.x placeholders at (10,10,0):
  the loader's fallback fires only when a row is `x=y=z=0`, and (10,10,0) passes. But the earlier claim here that
  "nothing is stranded" was wrong, and the mistake is instructive: the loader's lockout line uses the `sql.sql`
  logger, which writes to **`logs/worldserver/DBErrors.log`**, not the `Server.log` this survey grepped. That file
  carries **1210** `cant find areatrigger for map …` lines, including 7 for map 2648 (The Rookery), 7 for 2649
  (Priory), 6 for 2651 (Darkflame Cleft), 6 for 2652 (The Stonevault), 7 for 2660 (Ara-Kara), 6 for 2661
  (Cinderbrew Meadery), 6 for 2669 (City of Threads) and 6 for 2830 (Eco-Dome Aldani). So **eight of the ten modern
  dungeons are locked out of every finder pool** — a specific join is filtered and no random category expands to
  them — because they have neither an authored `lfg_dungeon_template` row nor an entrance trigger whose
  `world_safe_locs` sits on their map (`areatrigger_teleport` has 344 rows, and only maps 34 and 90 have linked
  entrances among those checked). The two that work — **The Azure Vault** (6 rows) and **Ruby Life Pools** (7) —
  are the two the TDB authors. The fix is therefore the *correct* rows (or the entrance world-safes + triggers),
  never stefalwow's placeholders.
* **A random queue is not filled itself — its *selected* dungeon is.** Verified in the client data: a random
  *category* carries `TypeID=6` and `MapID=-1` (`LFGDungeons` 258 "Random Classic Dungeon", 259/260, …), so it has
  no dungeon to place a party in; the loader's fallback is guarded by `dungeon.type != LFG_TYPE_RANDOM`
  (`LFGMgr.cpp:300`), so a random entry is never filled — it can only ever be a pool. The entries that *do* carry
  coordinates are the **specific** ones (`TypeID=1`, grouped into the pools by `GroupID`/`RandomID`: the Azure
  Vault's `2332`/`2333`/`2334`/`2335`/`2498`/`3148`), and the party is placed on the coords of whichever specific
  entry the proposal resolved to. That is what made "Random Dragonflight dungeon" land correctly.
* **Which source filled the Azure Vault — stated precisely, because two of them coincide.** Its six specific ids
  each carry an authored `lfg_dungeon_template` row at `(-5050.5, 1024.6, 594.2)`, and its map's entrance
  world-safe (`100022 "10.x Dungeon - The Azure Vault - Entrance"`) sits at exactly the same point. So the
  *placement* alone cannot tell the two apart; the **loader's order can** — the fallback runs only when a row is
  absent or `x=y=z=0`, and this row is present, so the row is the source. (The ROADMAP line about "the Midnight
  LFG rows have no `lfg_dungeon_template` entry" is about the *Midnight* dungeons, which is exactly why eight of
  them are locked out; The Azure Vault is a Dragonflight one and does have its rows.)
* **The trigger fallback is real where a trigger is linked, and the 18 zero-coordinate rows all work.** Checked
  against the lockout log: of the 18 authored-with-zero-coords rows, **0** appear in `DBErrors.log` — their maps'
  entrance triggers resolve, so the fallback fills them correctly (that is what the Stockade/Gnomeregan links at
  maps 34/90 illustrate). The stranding is specific to the modern maps, which have *neither* a row nor a linked
  trigger: 50 specific entries over 8 maps, 7/7/6/6/7/6/6/6.
* **The gap the survey did find is at the seam 0214 opened:** reviving a bot *at* the entrance teleports it to a
  world-safe position nothing verifies is on the navmesh, and we have no post-teleport rescue — Voidspark does
  (`PostTeleportSnap` and friends). That, its navmesh-verified entrance anchor, and its hot-reloadable nav links are
  the candidates to number. **Decided 2026-09-29: all five declined** (none selected) — so the survey's answer to
  "do the mines have an entrance fix we are missing?" is **no**, and the off-mesh risk named above stays recorded
  here, unmitigated, rather than queued as work. The one entrance item the survey produced *besides* the mines is
  ROADMAP item 209's open core half (the LFG same-map exit no-op), which the `DungeonEnd` slice surfaced by pushing
  back on a mis-scoped handoff.


