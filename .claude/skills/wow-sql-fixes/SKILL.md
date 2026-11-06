---
name: wow-sql-fixes
description: Local SQL fixes (`local_sql_fixes/`) — mechanism, how to add one, the passenger-mount recipe and the guide-key faction-copy trap. Read before adding or debugging one.
---

## Local SQL fixes (`local_sql_fixes/`)

TDB gaps `sql/updates` lacks (e.g. quest-giver relations) are patched by local SQL, applied by the
worldserver updater (no manual import). Each file's header states its purpose.

### Mechanism

`updates_include` (per database) holds:

```
$/sql/custom/world        RELEASED
$/sql/custom/characters   RELEASED
$/sql/custom/hotfixes     RELEASED
```

`$` = `SourceDirectory` (`/home/circleci/project`). The live compose file bind-mounts
`./local_sql_fixes/{world,characters,hotfixes}` read-only onto `/home/circleci/project/sql/custom/<db>`.

Each start rescans them recursively, comparing file name + content hash against `updates` — an edited
file re-applies at the next restart, so a change to a fix is an edit in place and every fix stays
idempotent.

In a **slice**, `$` is the slice's own worktree (`stacks/active/<stack>/tree/sql`, mounted by
`stacks/compose.slice.yml`), so a migration the slice authors in `tree/sql/updates/<db>/master/` is
applied by that slice's own updater (`./dev-loop.sh --stack <slice> --sql` — a restart, nothing is
copied). The slice never applies the live tree's SQL, and the live stack never applies the slice's.

### Adding a fix

1. Allocate the file name with `tools/sql-migration/wow-sql-migration next --db <db> --stream local
   --slug <slug>` and write it in `local_sql_fixes/<db>/` idempotently (`DELETE`+`INSERT`,
   `ON DUPLICATE KEY UPDATE`, `INSERT ... WHERE NOT EXISTS`). A migration the `bots` branch carries
   belongs in the tree (`trinitycore/sql/updates/<db>/master/`), never in both places: a duplicated
   file name crash-loops the updater.
2. Prove it in a slice (`./dev-loop.sh --stack <slice> --sql`); the live stack picks it up at the next
   landing or restart (procedure: `docs/operations.md`). Tooling work never recreates the live stack.
3. A change to an applied fix is an edit in place (it re-applies at the next restart). Deleting its `world.updates` / `characters.updates`
   row (then restarting) is only for re-running an unchanged file after a manual revert.
4. `tools/sql-migration/wow-sql-migration check` before committing SQL: duplicate names, non-newer ids,
   edited applied files (re-applied at the next restart), orphaned rows (`next` allocates the free, newer id; `--json` is the guard form).

A scene whose package is `WaitForTrigger`-scripted cannot complete under TC, so no fix plays it
(`SMART_ACTION_SCENE_PLAY`) or applies the aura that starts it (scene 2380, aura `312605`).

### C++ / script fixes (only if SQL cannot express it)

DB fixes (incl. SmartAI) are preferred — no rebuild. C++ fixes ship on the `bots` branch (`wow-packaging`).

### Passenger mounts (vendor passengers)

The vehicle **accessory installer seats the passengers itself** — no SmartAI board, no non-ride
spellclick trick. A vehicle mount (Tundra Mammoth, Expedition Yak, Gilded Brutosaur) needs:

1. `creature_template.<vehicle>.VehicleId` = the kit the client mount aura names
   (`dev-tools/wowdb2 get Vehicle --id <kit>`; the spell's `EffectMiscValue1` is the mount creature).
2. a `npc_spellclick_spells` row whose spell **is** a ride aura (`SPELL_AURA_CONTROL_VEHICLE`; TDB's 61424 /
   122729, or the hardcoded 46598).
3. accessory rows with `minion = 1` — vehicle uninstall removes the passenger on dismount.

The installer runs from `WorldSession::HandleMoveSetVehicleRecAck` (after the client acks
`SMSG_MOVE_SET_VEHICLE_REC_ID`); login re-sends the rec id from `Player::SendInitialPacketsAfterAddToMap`.
Bots never ack, so a bot session installs directly (fork-only).

**Never add a second board** (an AI `ENTER_VEHICLE` on top of the installer): re-boarding a seated
accessory drives `Unit::_EnterVehicle`'s "reenter in a new seat" path, and an incomplete join is aborted
by `VehicleJoinEvent::Abort`, which **unsummons** the accessory.

### A guide key's compiled rows can hold both factions' zone copies

`bot_guide_step` is keyed by `(source, guide)` and tagged by `faction`, but Zygor registers a zone for
Alliance **and** Horde, both copies sharing one `step_order` space — so
`ORDER BY step_order, id` interleaves a non-copy order (a successor's `accept` lands before its
prerequisite's `turnin`). Loaders filter by the bot's faction (`Both` always) and cache per
`(key, faction)` — `BotGuideMgr` does; `_guideMaps` stays per key (both copies are the same zone).
