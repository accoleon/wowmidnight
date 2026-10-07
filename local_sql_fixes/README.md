# local_sql_fixes

Custom TrinityCore world/characters/hotfixes DB fixes that are **not** in TDB. They
are applied automatically by the worldserver's built-in DB updater.

## How it works

TrinityCore's updater reads `updates_include` from each database. Those tables
already contain:

```
`$/sql/custom/world        RELEASED`
`$/sql/custom/characters   RELEASED`
`$/sql/custom/hotfixes     RELEASED`
```

`$` is replaced with `SourceDirectory` from `worldserver.conf`
(`/home/circleci/project`), so the updater scans
`/home/circleci/project/sql/custom/world`,
`/home/circleci/project/sql/custom/characters` and
`/home/circleci/project/sql/custom/hotfixes`.

`docker-compose.yml` bind-mounts this repo's matching subdirectories to exactly
those paths:

```yaml
- ./local_sql_fixes/world:/home/circleci/project/sql/custom/world:ro
- ./local_sql_fixes/characters:/home/circleci/project/sql/custom/characters:ro
- ./local_sql_fixes/hotfixes:/home/circleci/project/sql/custom/hotfixes:ro
```

(The third mount, and this directory, were added 2026-10-07 for roadmap item 357:
the fork's Archeology ships 8 `research_*` hotfix tables and the hotfixes database
was the one stream with no root-repo directory.)

On every worldserver start the updater:

1. scans `sql/custom/<db>/*.sql` (recursively),
2. compares each file name + content hash against that DB's `updates` table,
3. applies new/changed files and records them in `updates`.

No manual DB import is needed. Files are applied once; **editing a file**
changes its hash and causes it to be re-applied on the next restart.

## Adding a fix

1. Drop a `YYYY_MM_DD_NN_world.sql` (or `..._characters.sql`,
   `..._hotfixes.sql`) file in the matching `local_sql_fixes/<db>/` directory.
2. Make it **idempotent** (it may be re-applied after a DB reset or after an
   edit), e.g. use `DELETE`+`INSERT`, `ON DUPLICATE KEY UPDATE`, or
   `INSERT ... WHERE NOT EXISTS`.
3. Restart the stack to apply:

   ```bash
   cd /home/accoleon/wowmidnight
   docker compose up -d          # recreates worldserver if a mount changed
   docker logs wowmidnight-worldserver 2>&1 | grep -i "Applying update"
   ```

To re-apply a file that was already recorded (e.g. after manually reverting a
row), edit the file or delete its row:

```sql
DELETE FROM world.updates      WHERE name = 'YYYY_MM_DD_NN_world.sql';
DELETE FROM characters.updates WHERE name = 'YYYY_MM_DD_NN_characters.sql';
DELETE FROM hotfixes.updates   WHERE name = 'YYYY_MM_DD_NN_hotfixes.sql';
```

## Current fixes

| File | Purpose |
|---|---|
| `2026_09_18_00_world_a_paladins_service.sql` | Restores the Exile's Reach quest **A Paladin's Service** (58923): Private Cole (156801) quest-giver relation, Yorah (162998) turn-in relation, `UNIT_NPC_FLAG_QUESTGIVER` on both, paladin class restriction, and a world spawn for Yorah. |
| `2026_09_18_01_world_who_lurks_in_the_pit.sql` | Restores the Exile's Reach quest **Who Lurks in the Pit** (55639): Alaria (156803) quest-giver relation, Lady Jaina Proudmoore (156807)/Captain Garrick (245394) turn-in relations + quest-giver flags, prerequisite Westward Bound (55965), and marks the unimplemented scripted "Ride Ralia" objective optional. |
| `2026_09_18_02_world_pit_ambience_scene.sql` | Disables the broken Exile's Reach pit area aura (spell `312605`, "Ambience (DNT)", which plays scene `2380`). TrinityCore replays it on login and has no script to finish it, leaving characters stuck in a non-interactive scene. Removes the `spell_area` row. |
| `2026_09_18_00_characters_pit_ambience_scene.sql` | Companion to the above: strips the already-applied `312605` play-scene aura from `character_aura` so offline characters are not stuck on their next login. |
| `2026_09_18_04_world_pit_scene_trigger_revert.sql` | Reverts the temporary `SmartQuest` trigger for quest 55639. Investigation proved scene `2380` is the client package **"NPE 9 - Hrun's Tomb Escape"**, which blocks on `WaitForTrigger(...)`; TrinityCore has no server→client scene-trigger packet, so it can never complete (this caused the original stuck cinematic). Removes `quest_template_addon.ScriptName` and the `smart_scripts` row. |
| `2026_09_25_00_characters_bot_rotation.sql` | Player bot rotation schema + hand-authored data: `bot_rotation` (compiled SBA priority list, imported locally), `bot_rotation_condition` (hand-authored gates, Fury first), `bot_rotation_spec` (class default rotation for **all 13 classes** — bots never pick a spec, so a missing row silently disables abilities at level 10+) and `character_bot_rotation` (per-bot override). |
| `2026_09_25_01_characters_bot_rotation_baseline.sql` | Hand-authored condition layer for the pre-spec class baseline rotation: baseline self-buffs are applied once and out of combat, and `Charge`'s target is forced to the enemy. Baseline spell lists live in `bot_rotation` under spec ids `100000 + class`. |
| `2026_09_25_02_characters_bot_guide_next.sql` | Schema for the Zygor guide chain: `bot_guide_next (source, guide, next_guide)`; the 107 links are compiled locally from the guide metadata. |
| `2026_09_25_03_characters_bot_gear.sql` | Autogearing schema + the Zygor-key→core-data maps: `bot_gear_ruleset` / `bot_gear_stat_weight` / `bot_gear_itemtype_weight` (compiled locally from the Zygor gear advisor by `tools/gear-compiler/`) and `bot_gear_stat_map` / `bot_gear_itemtype_map` (stat key → `ITEM_MOD_*`/armour/DPS/socket, item key → `ItemClass`/`ItemSubClass`/`InventoryType`). |
| `2026_09_21_00_world_ring_of_valor_removed.sql` | Removes stale **The Ring of Valor** data that the 12.x client no longer ships (`battleground_template` 11, `battleground_scripts` map 618). |
| `2026_09_27_08_world_azure_vault_crystal_fury_faction.sql` | The Azure Vault (map 2515): `Crystal Fury` (196116, six spawns) shipped with `faction` = 0, which the core rewrites to the **friendly** faction 35 — it could neither attack nor be attacked. Set to 14, the Monster faction its sibling 187160 `Crystal Fury` uses. |
| `2026_09_27_12_world_azure_vault_trash_casts.sql` | The Azure Vault (map 2515): the ten post-Book trash entries plus the Whelps, the Crystal Fury/Thrasher twins, the Lasher and the second-generation Arcane Tender **cast nothing** — an empty `AIName` made `CreatureAISelector` pick `AggressorAI`, whose `UpdateAI` is `UpdateVictim()` only, so no path casts at all (`creature_template_spell` is not what makes a creature cast). 17 entries get `AIName = 'SmartAI'` and 25 `smart_scripts` rows casting the abilities the wowhead guide names for them, linked to client spell IDs (Arcane Bash, Arcane Bolt/Waking Bane, Heavy Tome/Forbidden Knowledge, Icy Bindings/Condensed Frost, Shriek, Piercing Shards, Splintering Shards, Shoulder Slam/Bestial Roar, Null Stomp, Unstable Power, Ice Cutter/Brilliant Scales, Spellfrost Breath, Mystic Vapors, Erratic Growth/Wild Eruption). `Tarasek Looter` (187242) is deliberately left melee-only: the guide gives it no ability. |

## C++ changes

Changes that SQL cannot express (currently the player bot framework) ship as
`framework/bots.bundle`, a thin git bundle of the local `bots` branch.
`docker/Dockerfile.trinitycore` fetches it and checks that branch out during the image
build, so `trinitycore/` stays on vanilla upstream (and `./update-trinitycore.sh` can keep
fast-forwarding `master`) while the branch it is developed on lives in the ignored nested
clone and is only durable here. See `framework/README.md` for the authoring/rebase workflow;
`framework/work.sh check` is the preflight.
