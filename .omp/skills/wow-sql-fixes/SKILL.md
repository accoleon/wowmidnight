---
name: wow-sql-fixes
description: Local SQL fixes (`local_sql_fixes/`) — mechanism, current fixes, recipes and traps (passenger mounts, LFG `Result: 6`, clientless human sessions, guide-key faction copies). Read before adding or debugging one.
---

## Local SQL fixes (`local_sql_fixes/`)

TDB gaps `sql/updates` lacks (e.g. quest-giver relations) are patched by local SQL, applied by the
worldserver updater (no manual import).

### Mechanism

`updates_include` (per database) holds:

```
$/sql/custom/world        RELEASED
$/sql/custom/characters   RELEASED
```

`$` = `SourceDirectory` (`/home/circleci/project`) → `/home/circleci/project/sql/custom/{world,characters}`,
bind-mounted by `docker-compose.yml`:

```yaml
- ./local_sql_fixes/world:/home/circleci/project/sql/custom/world:ro
- ./local_sql_fixes/characters:/home/circleci/project/sql/custom/characters:ro
```

Each start rescans both recursively, comparing file name + content hash against `updates` — **editing a
file re-applies it** next restart; all fixes are idempotent.

In a **slice**, `$` is the slice's own worktree (`stacks/active/<stack>/tree/sql`, mounted by
`stacks/compose.slice.yml`), so a migration the slice authors in `tree/sql/updates/<db>/master/` is
applied by that slice's own updater (`./dev-loop.sh --stack <slice> --sql` — a restart, nothing is
copied). Fixed 2026-10-01: before it the slice mounted the **live** tree, so a slice's own SQL never
applied and had to be hand-applied (`docs/traps.md`, `docs/history/slice-dev-speed-2026-10-01.md`).

### Adding a fix

1. Drop `YYYY_MM_DD_NN_world.sql` (or `..._characters.sql`) in `local_sql_fixes/<db>/`, written
   idempotently (`DELETE`+`INSERT`, `ON DUPLICATE KEY UPDATE`, `INSERT ... WHERE NOT EXISTS`).
2. Apply:

   ```bash
   docker compose up -d          # recreates worldserver if a mount changed
   docker logs wowmidnight-worldserver 2>&1 | grep -i "Applying update"
   ```
3. Force re-apply: edit the file, or delete its `world.updates` / `characters.updates` row, then restart.
   Details: `local_sql_fixes/README.md`.
- `tools/sql-migration/wow-sql-migration check` — before committing SQL: duplicate names, non-newer ids, edited applied files, orphaned rows (`next` allocates the free, newer id; `--json` is the guard form).

### Current fixes

| File | Purpose |
|---|---|
| `2026_09_18_00_world_a_paladins_service.sql` | Quest 58923 **A Paladin's Service**: TDB had no NPC wiring — Private Cole (156801) giver, Yorah (162998) turn-in, `UNIT_NPC_FLAG_QUESTGIVER` both, paladin-only, Yorah spawn absent. |
| `2026_09_18_01_world_who_lurks_in_the_pit.sql` | Quest 55639 **Who Lurks in the Pit**: Alaria (156803) giver, Jaina Proudmoore (156807)/Captain Garrick (245394) turn-in + giver flags, prerequisite Westward Bound (55965) via `quest_template_addon`, scripted "Ride Ralia" (393740) optional. |
| `2026_09_18_02_world_pit_ambience_scene.sql` | Disables the broken pit area aura (`312605` "Ambience (DNT)", *Apply Aura: Play Scene (2380)*); removes the `spell_area` row for area 10527 (TC replays the login scene, unfinishable). |
| `2026_09_18_00_characters_pit_ambience_scene.sql` | Removes the applied `312605` play-scene aura from `character_aura`, so offline characters are not stuck on next login. |
| `2026_09_21_00_world_ring_of_valor_removed.sql` | Drops **The Ring of Valor** data 12.x lacks: `battleground_template` ID 11, `battleground_scripts` map 618 (`arena_ring_of_valor`). Silences *"Battleground ID 11 could not be found in BattlemasterList.dbc"* and *"LoadBattlegroundScriptTemplate: bad mapid 618"*; C++ `RegisterBattlegroundMapScript(..., 618)` still logs *"Invalid BattlegroundMapScript for 618"*. |
| `2026_09_18_04_world_pit_scene_trigger_revert.sql` | Reverts the `SmartQuest` trigger for 55639. **Scene 2380 = client package "NPE 9 - Hrun's Tomb Escape - (STM)"**: blocks on `WaitForTrigger("...")` / `scene:TriggerServerEvent("Teleport")`; TC has only `SMSG_PLAY_SCENE`/`SMSG_CANCEL_SCENE` (no server→client trigger), so it never finishes. Clears `quest_template_addon.ScriptName` + the `smart_scripts` row. |
| `2026_09_25_00_characters_bot_rotation.sql` | M4 rotation schema + data: `bot_rotation` (SBA priority list), `bot_rotation_condition` (gates, Fury first), `bot_rotation_spec` (class defaults: warrior → Fury 72, mage → Frost 64, ...), `character_bot_rotation` (per-bot override). Spell list committed as `bot_rotations_dsl/**` since item 267 (the ladder is the source, compiled by `tools/rotation-dsl/compile_dsl.py`); `bot_rotation`/`bot_rotation_condition` are dropped by `2026_09_30_22`/`_23`. |
| `2026_09_25_01_characters_bot_rotation_baseline.sql` | Pre-spec baseline rotation conditions (patch 0014): self-buffs once, out of combat (`Power Word: Fortitude`, `Lightning Shield`, `Arcane Intellect`, `Mark of the Wild`); `Charge`'s enemy target forced. Baseline lists in `bot_rotation`, spec ids `100000 + class`. |
| `2026_09_25_02_characters_bot_guide_next.sql` | Zygor guide-chain schema (patch 0021): `bot_guide_next (source, guide, next_guide)`; 107 links compiled from `RegisterGuide` `next=` by `tools/guide-compiler/import-routes.sh --compile` (schema only committed). |
| `2026_09_25_03_characters_bot_gear.sql` | Autogearing schema + two mapping tables: `bot_gear_ruleset` / `bot_gear_stat_weight` / `bot_gear_itemtype_weight` (compiled by `tools/gear-compiler/import-gear.sh`); `bot_gear_stat_map` (Zygor stat key → `ITEM_MOD_*` / armour / DPS / socket); `bot_gear_itemtype_map` (Zygor item key → `ItemClass`/`ItemSubClass`/`InventoryType`). |
| `2026_09_26_00_world_chromie_time.sql` | Chromie Time world data (patch 0065): 19 `CONDITION_CHROMIE_TIME` (61) terrain-swap conditions, Chromie's gossip menu 25426 options + state conditions, `npc_chromie_timewalking` binding on creature 167032. |
| `2026_09_26_02_world_quest_26209.sql` | Item 46 / patch 0081: `npcflag \|= 1` + `ainame = 'SmartAI'` on the four homeless NPCs (42383/42384/42386/42391); SmartAI on the **2-copper** gossip option 38008 (menu 11635, `OrderIndex 1`) — random phase 1..5, four phase-gated `SMART_ACTION_CALL_KILLEDMONSTER` rows crediting 42414..42417 with target 7. Live 19:33:29; 20 `smart_scripts` rows. |
| `2026_09_26_03_world_brutosaur_vehicle.sql` | Item 63, Trader's Gilded Brutosaur (`465235`): `creature_template 305.VehicleId = 8702`; `vehicle_template_accessory` `231086` Melanie seat 0 / `231085` Killia seat 1 (`summontype 6, summontimer 30000`); auctioneer (`2097152`) / mail (`67108864`) npcflags; `vehicle_seat_addon` exits seats 24814/24815. Nothing else from `SQL Fixe.sql` (no `REPLACE INTO creature_template`/spellclick). **The root `SQL Fixe.sql` itself was deleted 2026-10-01** — see the note below. |
| `2026_09_27_09_world_azure_vault_crystal_trash_dormant_stun.sql` | Item 140: Azure Vault (map 2515) Crystal Fury/Crystal Thrasher passivity — the **11 spawns** of `187160`/`187139` carry `creature_addon.auras = 375407` ("Ready Defense"), effect only `SPELL_AURA_MOD_STUN` duration `-1`; `AuraEffect::HandleAuraModStun` → `Unit::SetStunned` roots, clears target, `CastStop`s, `Unit::CanFreeMove()` false — no move, no fight. Cleared for exactly those 11 (per-spawn only — no other `creature_addon`/`creature_template_addon`/`spell_area`/`spell_script_names` row, `AIName`/`ScriptName` or `smart_scripts` on map 2515). Other half: `196116` `faction 0` → 35 via `ObjectMgr::CheckCreatureTemplate`, fixed by `2026_09_27_08_world_azure_vault_crystal_fury_faction.sql` (faction 14). Verified in `azuretrash` (`slice/azuretrash`, rev `c9739424063c`): no engagement for 45 s before, engages after. |

**Pit scene note:** do **not** re-add the `312605` area aura (area 10527) or a `SMART_ACTION_SCENE_PLAY(2380)`: `SPELL_AURA_PLAY_SCENE` re-fires on every apply, and scene `2380` (**Hrun's Tomb Escape**, `WaitForTrigger`-scripted) cannot complete under TC. Needs a TC `SceneScript` + a new server→client scene-trigger packet, or a non-scene DB implementation (teleport + credit).

**`SQL Fixe.sql` was deleted from the repo root on 2026-10-01 — do not go looking for it.** It was foreign data from an older build (its own first line: *"The lines have not been updated on the new server"*; `VerifiedBuild`s 56110/64502 against our 69497) and it was **actively hazardous**, not merely stale: **57 of its 291 `REPLACE INTO world.lfg_dungeon_template` rows collide with rows the tree shipped on 2026-09-30** (`sql/updates/world/master/2026_09_30_03_world_raid_lfg_entrances.sql` and `…_06_world_lfg_entrances_midnight_delves.sql`, the migrations that closed items 234/240/49/52) at *different* coordinates, so running it against a live DB would silently replace freshly GM-measured dungeon entrances with `VerifiedBuild 61609`-era values and re-break the locked-out-teleport defect. Its full assessment and every value taken from it survive in [`docs/history/framework-log.md`](../../../docs/history/framework-log.md) (*"`SQL Fixe.sql` — the mount fixes: the foreign file was not applied"*) and [`docs/history/roadmap-narrative.md`](../../../docs/history/roadmap-narrative.md). Item 63's own derivation is in the table row above.

### C++ / script fixes (only if SQL cannot express it)

DB fixes (incl. SmartAI) preferred — no rebuild. Local C++ ships as the **out-of-tree `bots` branch**,
and the release authority is the clone's **committed `refs/heads/bots`**: `docker/Dockerfile.trinitycore`
builds that committed branch, never the working tree and never from the bundle. `framework/work.sh
publish` exports the branch as the thin bundle `framework/bots.bundle` for **distribution/recovery only**
(see `framework/README.md`; the retired numbering is mapped by `framework/patch-map.tsv`).
`framework/work.sh check` is the export preflight that `publish`/`integrate`/`promote` run — a bare build
does not call it, and `./update-trinitycore.sh` is not bundle-gated (it reports `bots` drift,
`--rebase-bots` rebases); `--no-framework` = vanilla upstream. An in-place edit is
`git -C trinitycore checkout bots` (then commit on the branch), not an applier script.
the `wow-packaging` skill.

### Passenger mounts (vendor passengers)

Since item 550 (core, `bots` 9206d929e620) the **accessory installer seats the passengers itself** - no SmartAI
board, no non-ride spellclick trick. A vehicle mount (Tundra Mammoth, Expedition Yak, Gilded Brutosaur) needs:

1. `creature_template.<vehicle>.VehicleId` = the kit the client mount aura names
   (`dev-tools/wowdb2 get Vehicle --id <kit>`; the spell's `EffectMiscValue1` is the mount creature).
2. a `npc_spellclick_spells` row whose spell **is** a ride aura (`SPELL_AURA_CONTROL_VEHICLE`; TDB's 61424 /
   122729, or the hardcoded 46598).
3. accessory rows with `minion = 1` - vehicle uninstall removes the passenger on dismount.

The core part (why the old ride-aura data drew passengers on the ground): `Unit::Mount` used to seat them
before the client acked `SMSG_MOVE_SET_VEHICLE_REC_ID`; now `WorldSession::HandleMoveSetVehicleRecAck` installs
them, login re-sends the rec id from `Player::SendInitialPacketsAfterAddToMap`, a base leaving the world unsummons
its accessories at once, and a player base unsummons an accessory whose board never started (else
`summontype 6` keeps it in the world forever). Bots never ack, so a bot session installs directly (fork-only).

**Never add a second board** (an AI `ENTER_VEHICLE` on top of the installer): re-boarding a seated accessory
drives `Unit::_EnterVehicle`'s "reenter in a new seat" path, and an incomplete join is aborted by
`VehicleJoinEvent::Abort`, which **unsummons** the accessory (a passenger vanishing mid-ride - Hakmud).

History: `local_sql_fixes/world/2026_09_26_03_world_brutosaur_vehicle.sql` and `..._05_..._ai_seating.sql`
(items 63, 65) were the workaround; they stay applied (editing re-runs them) and the `bots` migration
`2026_10_15_01_world_vendor_mount_ride_spellclick.sql` overrides their spellclick/SmartAI rows. Evidence:
`trinitycore/docs/evidence/vmount550/NOTES.md`. Open: the seat-enter "jump" on summon (item 551).

### LFG teleport diagnostics: `Result: 6` is a *skipped* teleport, not a failure

`LFGMgr::TeleportPlayer` takes its `else` branch (`error = LFG_TELEPORT_RESULT_NO_RETURN_LOCATION` = 6,
plus `SMSG_LFG_TELEPORT_DENIED reason: 6`) whenever the member is **already on the dungeon's map**, logging
`is being teleported in to map N (x: .., y: .., z: ..) Result: 6` for the teleport it skipped; a first
teleport from another map reads `Result: 0`. `Result: 6` ≠ "the party failed to enter" — `DungeonData` hit
this verifying the Dragon Isles entrances (cases were in `stacks/slice-dungeondata-logs-*/`, removed
2026-10-01 — the cases are also recorded in the item's roadmap row).

### Testing a human-side path without a client

`StaleFill` needed a *non-bot* session for the LFG fill's human detection: a `WorldSession` on the public
`shared_ptr<WorldSocket>` ctor — a **connected loopback socket pair** (a socket-less session not
flagged `IsBotSession()` is deleted by `World::UpdateSessions` on its first pass) — do **not** call
`SetBotSession(true)`, register with `sWorld->AddSession(GUID)`, drive
`WorldSession::HandleBotPlayerLogin(guid)` for an offline character. Not in `BotMgr::_botSessions` (no
`BotAI` ticks it) — a silent client. The character may need SQL first (dungeon 2356's content-tuning band
starts at 15).

### A guide key's compiled rows can hold both factions' zone copies

`bot_guide_step` is keyed by `(source, guide)` and tagged by `faction`, but Zygor registers a zone for
Alliance **and** Horde, both copies sharing one `step_order` space — so
`ORDER BY step_order, id` interleaves a non-copy order (Northern Stranglethorn: 617 rows where the zone
has 310; a successor's `accept` lands before its prerequisite's `turnin`). Loaders must filter by the bot's
faction (`Both` always) and cache per `(key, faction)` — `BotGuideMgr` does since patch 0103; `_guideMaps`
stays per key (both copies are the same zone).
