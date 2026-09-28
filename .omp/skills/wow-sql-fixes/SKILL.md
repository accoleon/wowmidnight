---
name: wow-sql-fixes
description: The local SQL fixes mechanism, current fixes and the recipe/trap sections (passenger mounts, LFG teleport Result: 6, human-side testing, guide-key faction copies). Read when adding or debugging a local SQL fix.
---

## Local SQL fixes (`local_sql_fixes/`)

Content gaps in TDB that are not covered by TrinityCore's `sql/updates` (e.g. missing
quest-giver relations) are patched with local SQL files. These are applied
automatically by the worldserver's built-in DB updater — no manual import.

### Mechanism

The updater reads `updates_include` from each database, which already contains:

```
$/sql/custom/world        RELEASED
$/sql/custom/characters   RELEASED
```

`$` expands to `SourceDirectory` (`/home/circleci/project`), so the updater scans
`/home/circleci/project/sql/custom/{world,characters}`. `docker-compose.yml` bind-mounts
the repo's matching subdirectories onto those paths:

```yaml
- ./local_sql_fixes/world:/home/circleci/project/sql/custom/world:ro
- ./local_sql_fixes/characters:/home/circleci/project/sql/custom/characters:ro
```

On every worldserver start the updater scans each directory recursively, compares each
file name + content hash against the matching `updates` table, and applies new/changed
files. Because the hash is checked, **editing a file re-applies it** on the next restart.
All local fixes are written to be idempotent.

### Adding a fix

1. Drop `YYYY_MM_DD_NN_world.sql` (or `..._characters.sql`) in the matching
   `local_sql_fixes/<db>/` directory (idempotent SQL: `DELETE`+`INSERT`,
   `ON DUPLICATE KEY UPDATE`, or `INSERT ... WHERE NOT EXISTS`).
2. Apply it:

   ```bash
   docker compose up -d          # recreates worldserver if a mount changed
   docker logs wowmidnight-worldserver 2>&1 | grep -i "Applying update"
   ```

3. To force re-application, edit the file, or delete its row from
   `world.updates`/`characters.updates` and restart.

Full details in `local_sql_fixes/README.md`.

### Current fixes

| File | Purpose |
|---|---|
| `2026_09_18_00_world_a_paladins_service.sql` | Restores Exile's Reach quest **A Paladin's Service** (58923), which TDB shipped without any NPC wiring: Private Cole (156801) quest-giver relation, Yorah (162998) turn-in relation, `UNIT_NPC_FLAG_QUESTGIVER` on both, paladin class restriction, and a spawn for Yorah (she had none). Verified working in game. |
| `2026_09_18_01_world_who_lurks_in_the_pit.sql` | Restores Exile's Reach quest **Who Lurks in the Pit** (55639): Alaria (156803) quest-giver relation, Lady Jaina Proudmoore (156807)/Captain Garrick (245394) turn-in relations + quest-giver flags, prerequisite Westward Bound (55965) via `quest_template_addon`, and marks the unimplemented scripted "Ride Ralia" objective (393740) optional so the quest can complete. Alaria now offers the quest in game (verified). |
| `2026_09_18_02_world_pit_ambience_scene.sql` | Disables the broken Exile's Reach pit area aura (spell `312605`, "Ambience (DNT)", effect *Apply Aura: Play Scene (2380)*). TrinityCore replays the scene on every login and has no script to finish it, leaving characters stuck in a non-interactive scene. Removes the `spell_area` row for area 10527. Verified: Amelia can move normally on login. |
| `2026_09_18_00_characters_pit_ambience_scene.sql` | Companion fix: removes the already-applied `312605` play-scene aura from `character_aura` so offline characters are not stuck on their next login. Verified working in game. |
| `2026_09_21_00_world_ring_of_valor_removed.sql` | Removes stale **The Ring of Valor** data from TDB that the 12.x client no longer ships: `battleground_template` ID 11 and `battleground_scripts` map 618 (`arena_ring_of_valor`). Silences the startup errors *"Battleground ID 11 could not be found in BattlemasterList.dbc"* and *"LoadBattlegroundScriptTemplate: bad mapid 618"*. (The C++ `RegisterBattlegroundMapScript(..., 618)` still logs *"Invalid BattlegroundMapScript for 618"* — that one is upstream and not DB-fixable.) |
| `2026_09_18_04_world_pit_scene_trigger_revert.sql` | Reverts the temporary `SmartQuest` trigger for 55639 after investigation. **Scene 2380 is the client scene package "NPE 9 - Hrun's Tomb Escape - (STM)"**, an escape sequence whose client script blocks on `WaitForTrigger("...")` / calls `scene:TriggerServerEvent("Teleport")`. TrinityCore only implements `SMSG_PLAY_SCENE`/`SMSG_CANCEL_SCENE` (no server→client scene trigger), so that scene can never finish — it is what produced the original stuck cinematic. Clears `quest_template_addon.ScriptName` and the `smart_scripts` row. |
| `2026_09_25_00_characters_bot_rotation.sql` | Schema + hand-authored data for the M4 class ability rotation: `bot_rotation` (compiled SBA spell priority list), `bot_rotation_condition` (hand-authored gates, Fury first), `bot_rotation_spec` (class default per class: warrior → Fury 72, mage → Frost 64, ...) and `character_bot_rotation` (per-bot override). The spell list itself is imported locally by `tools/rotation-compiler/import-rotations.sh` and is not committed. |
| `2026_09_25_01_characters_bot_rotation_baseline.sql` | Hand-authored condition layer for the pre-specialization class baseline rotation (patch 0014): gates the baseline self-buffs so they are applied once, out of combat (`Power Word: Fortitude`, `Lightning Shield`, `Arcane Intellect`, `Mark of the Wild`), and forces `Charge`'s enemy target. Baseline spell lists live in `bot_rotation` under spec ids `100000 + class`. |
|`2026_09_25_02_characters_bot_guide_next.sql`|Schema for the Zygor guide chain (patch 0021): `bot_guide_next (source, guide, next_guide)`. The 107 links are compiled locally from the `RegisterGuide` `next=` metadata and imported by `tools/guide-compiler/import-routes.sh --compile`; this schema is the only committed part.|
|`2026_09_25_03_characters_bot_gear.sql`|Autogearing schema + the two hand-authored mapping tables: `bot_gear_ruleset` / `bot_gear_stat_weight` / `bot_gear_itemtype_weight` (compiled locally by `tools/gear-compiler/import-gear.sh`), `bot_gear_stat_map` (Zygor stat key → `ITEM_MOD_*` / armour / DPS / socket) and `bot_gear_itemtype_map` (Zygor item key → `ItemClass`/`ItemSubClass`/`InventoryType`).|
|`2026_09_26_00_world_chromie_time.sql`|Chromie Time world data (patch 0065) reviewed per row: 19 `CONDITION_CHROMIE_TIME` (61) terrain-swap conditions (an era's terrain is hidden in the timelines that must not show it), Chromie's gossip menu 25426 options with their state conditions, and the `npc_chromie_timewalking` script binding on creature 167032.|
|`2026_09_26_02_world_quest_26209.sql`|Item 46 / patch 0081: `npcflag \|= 1` + `ainame = 'SmartAI'` on the four homeless NPCs (42383/42384/42386/42391), and SmartAI on the priced **2-copper** gossip option 38008 (menu 11635, `OrderIndex 1`) — a random phase 1..5, four phase-gated `SMART_ACTION_CALL_KILLEDMONSTER` rows crediting 42414..42417 with target 7, so one bribe in five buys nothing and one successful bribe grants one clue. Live 19:33:29; 20 `smart_scripts` rows; idempotent (re-applying leaves the same state MD5).|
|`2026_09_26_03_world_brutosaur_vehicle.sql`|Item 63: the Trader's Gilded Brutosaur (`465235`) — `creature_template 305.VehicleId = 8702`, the two `vehicle_template_accessory` rows (`231086` Melanie seat 0, `231085` Killia seat 1, `summontype 6, summontimer 30000`), the auctioneer (`2097152`) / mail (`67108864`) npcflags, and the `vehicle_seat_addon` exits for seats 24814/24815. It deliberately takes nothing else from `SQL Fixe.sql` (no `REPLACE INTO creature_template`, no spellclick row). Live 19:33:29; the seated passengers are server-side observable, the auction/mail **frames** need a real client, so the summon-and-look check is the reporting user's.|
|`2026_09_27_09_world_azure_vault_crystal_trash_dormant_stun.sql`|Item 140, the root cause of the Azure Vault (map 2515) Crystal Fury/Crystal Thrasher passivity: the **11 spawns** of `187160`/`187139` carry `creature_addon.auras = 375407` ("Ready Defense"), whose only effect is `SPELL_AURA_MOD_STUN` at duration `-1` — `AuraEffect::HandleAuraModStun` → `Unit::SetStunned` roots the creature, clears its target, `CastStop`s it, and `Unit::CanFreeMove()` is false while stunned, so it can neither move nor fight. A per-**spawn** aura (no `creature_template_addon` row for these entries, and no other creature in the world database carries 375407), cleared for exactly those 11 spawns. Nothing in this branch or in `stefalwow` ever removed it (no `AIName`/`ScriptName`, zero `smart_scripts` rows on map 2515, no `spell_script_names`/`spell_area` row), so it is inert data standing in for unimplemented content, not a running mechanic. The *other* half of item 140 — `196116`'s `faction 0`, which `ObjectMgr::CheckCreatureTemplate` rewrites to the friendly faction 35 — is the sibling file `2026_09_27_08_world_azure_vault_crystal_fury_faction.sql` (faction 14). Verified in the `azuretrash` slice stack (branch `slice/azuretrash`, rev `c9739424063c`): a bot standing on the pack produced no engagement for 45 s before, and engages after.|

**Note on the pit scene:** the `2026_09_18_02/00` fixes delete the `spell_area` row for spell `312605` (area 10527). That area aura was the root cause of the login-stuck scene, because `SPELL_AURA_PLAY_SCENE` re-fires on every aura apply. Investigation (2026-09-18) showed the aura was playing scene `2380`, the **Hrun's Tomb Escape** scene, which is client-scripted with `WaitForTrigger` and cannot complete under TrinityCore. Do **not** re-add the aura or a `SMART_ACTION_SCENE_PLAY(2380)` trigger. If the escape visual is wanted later it needs a dedicated TC `SceneScript` plus a new server→client scene-trigger packet, or a non-scene DB implementation (teleport + objective credit).

### C++ / script fixes (only if SQL cannot express it)

DB fixes (including SmartAI rows) are still preferred: they are applied automatically by
the worldserver updater with no rebuild. Since 2026-09-23 the server image is compiled
locally (`./build-trinitycore.sh`), so custom C++ no longer requires a rebuilt upstream
image. Local C++ is shipped as an **out-of-tree patch series**:

```
local_sql_fixes/cpp/
├── patches/
│   └── 0001-*.patch     # git format-patch output, applied in lexical order
├── apply-patches.sh     # --check / --apply / --revert / --list
└── README.md            # authoring + rebase workflow
```

`docker/Dockerfile.trinitycore` copies `patches/` into the builder and `git apply`s it
before cmake, so `trinitycore/` is never modified on the host and stays fast-forwardable.
`build-trinitycore.sh` and `update-trinitycore.sh` preflight the series
(`apply-patches.sh --check`) before a long compile; the update script checks it against
`origin/master` **before** fast-forwarding and aborts with a rebase hint if upstream
changed the same lines. Pass `--no-patches` to build vanilla upstream. Keep patches small
and isolated to minimise rebases, and regenerate the series after a conflict (see
`local_sql_fixes/cpp/README.md`).
**For the pit escape scene this would also require a new server→client scene-trigger
packet, which TrinityCore currently lacks, so it is not a small change.**

---


### Passenger mounts (vendor passengers): the recipe (verified live 2026-09-26)

A mount that carries passengers (`vehicle_template_accessory`) needs all four of these - each was load-bearing on
the Traveler's Tundra Mammoth, the Grand Expedition Yak and the Trader's Gilded Brutosaur:

1. `creature_template.<vehicle>.VehicleId` = the kit the client's own mount aura names (read it with
   `dev-tools/wowdb2 get Vehicle --id <kit>`; the spell's `EffectMiscValue1` is the creature the mount creates).
2. a `npc_spellclick_spells` row for that vehicle **whose spell is *not* a ride aura** - the mount's own
   `SPELL_AURA_MOUNTED` spell is the right choice. This is the crux and it is counter-intuitive:
   `Vehicle::InstallAccessory` boards accessories itself with `Unit::HandleSpellClick`, which requires the row's
   spell to carry a control-vehicle aura. When that call **succeeds**, the client draws the passenger as a mounted
   NPC *standing on the ground* beside the vehicle. Pointing the row at a mount aura makes the call fail, leaving
   the passengers' own AI as the only board - which is the placement that works. (That call then fails on every summon, which is the intended state; before patch 0083 it wrote the
   error-level line `Spell N specified in npc_spellclick_spells is not a valid vehicle enter aura!`, and the patch
   downgraded it to debug - a non-ride spell here is a legitimate configuration, not a defect.)
3. `creature_template.ainame = 'SmartAI'` on every passenger plus one row each:
   `SMART_EVENT_UPDATE (60, 1s)` -> `SMART_ACTION_ENTER_VEHICLE (155, seat)` ->
   `SMART_TARGET_OWNER_OR_SUMMONER (23)`, the seat taken from that NPC's own accessory row. Without `ainame` the
   rows are skipped at load (`SmartAIMgr: Creature entry N is not using SmartAI, skipped loading`).
4. the accessory rows themselves with `minion = 1` - the fate binding: the vehicle's uninstall removes the
   passenger on a dismount.

**Never add a second board** beside the installer's one: re-boarding an already-seated accessory drives
`Unit::_EnterVehicle`'s "reenter in a new seat" path, and a join that does not complete is aborted by
`VehicleJoinEvent::Abort`, which **unsummons** the accessory (that is how a passenger disappears mid-ride, and how
the mammoth's Hakmud vanished in the first attempt).

Shipped as `local_sql_fixes/world/2026_09_26_03_world_brutosaur_vehicle.sql` (vehicle 305) and
`..._2026_09_26_05_world_mount_passenger_ai_seating.sql` (32633/32640/62809); roadmap items 63 and 65.

### LFG teleport diagnostics: `Result: 6` is a *skipped* teleport, not a failure

`LFGMgr::TeleportPlayer` takes its `else` branch (`error = LFG_TELEPORT_RESULT_NO_RETURN_LOCATION` = 6, plus
`SMSG_LFG_TELEPORT_DENIED reason: 6`) whenever the member is **already on the dungeon's map**, and it still logs
`is being teleported in to map N (x: .., y: .., z: ..) Result: 6` for the teleport it skipped. So a party that is
already inside reads `Result: 6` for every member; only a first teleport from another map reads `Result: 0`. Worth
knowing before reading a log tail as "the party failed to enter" - `DungeonData` hit exactly this while verifying
the Dragon Isles entrances (both cases are kept in `stacks/slice-dungeondata-logs-*/`).

### Testing a human-side path without a client (2026-09-26)

The `StaleFill` slice needed a *non-bot* session to exercise the group fill's human detection, and a slice stack
has no client. The trick, worth reusing: create a `WorldSession` with the public constructor that takes a
`shared_ptr<WorldSocket>` - a **connected loopback socket pair**, because a socket-less session that is not
flagged `IsBotSession()` is deleted by `World::UpdateSessions` on its first pass - do **not** call
`SetBotSession(true)`, register it with `sWorld->AddSession(GUID)` and drive
`WorldSession::HandleBotPlayerLogin(guid)` for an offline character. Such a session is not in
`BotMgr::_botSessions`, so no `BotAI` ticks it: it behaves like a client that opened a dialog and never
answered, which is exactly what the LFG fill's human side has to cope with. The character's level may need SQL
first (dungeon 2356's content tuning band starts at 15).

### A guide key's compiled rows can hold both factions' zone copies (2026-09-26)

`bot_guide_step` is keyed by `(source, guide)` and the compiler tags each row with its `faction`, but Zygor
registers a zone in the Alliance **and** the Horde levelling file and the two copies share one `step_order`
space. So `ORDER BY step_order, id` interleaves them into an order that is neither copy's (Northern
Stranglethorn: 617 rows where the zone has 310, and a successor's `accept` landing before its prerequisite's
`turnin`). Any loader of that table must filter by the bot's faction (`Both` always) and cache per
`(key, faction)` - `BotGuideMgr` does since patch 0103, and `_guideMaps` deliberately stays per key because
both copies are the same zone by construction.
