# local_sql_fixes

Custom TrinityCore world/characters DB fixes that are **not** in TDB. They are
applied automatically by the worldserver's built-in DB updater.

## How it works

TrinityCore's updater reads `updates_include` from each database. Those tables
already contain:

```
$/sql/custom/world        RELEASED
$/sql/custom/characters   RELEASED
```

`$` is replaced with `SourceDirectory` from `worldserver.conf`
(`/home/circleci/project`), so the updater scans
`/home/circleci/project/sql/custom/world` and
`/home/circleci/project/sql/custom/characters`.

`docker-compose.yml` bind-mounts this repo's matching subdirectories to exactly
those paths:

```yaml
- ./local_sql_fixes/world:/home/circleci/project/sql/custom/world:ro
- ./local_sql_fixes/characters:/home/circleci/project/sql/custom/characters:ro
```

On every worldserver start the updater:

1. scans `sql/custom/<db>/*.sql` (recursively),
2. compares each file name + content hash against that DB's `updates` table,
3. applies new/changed files and records them in `updates`.

No manual DB import is needed. Files are applied once; **editing a file**
changes its hash and causes it to be re-applied on the next restart.

## Adding a fix

1. Drop a `YYYY_MM_DD_NN_world.sql` (or `..._characters.sql`) file in the
   matching `local_sql_fixes/<db>/` directory.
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
```

## Current fixes

| File | Purpose |
|---|---|
| `2026_09_18_00_world_a_paladins_service.sql` | Restores the Exile's Reach quest **A Paladin's Service** (58923): Private Cole (156801) quest-giver relation, Yorah (162998) turn-in relation, `UNIT_NPC_FLAG_QUESTGIVER` on both, paladin class restriction, and a world spawn for Yorah. |
| `2026_09_18_01_world_who_lurks_in_the_pit.sql` | Restores the Exile's Reach quest **Who Lurks in the Pit** (55639): Alaria (156803) quest-giver relation, Lady Jaina Proudmoore (156807)/Captain Garrick (245394) turn-in relations + quest-giver flags, prerequisite Westward Bound (55965), and marks the unimplemented scripted "Ride Ralia" objective optional. |
| `2026_09_18_02_world_pit_ambience_scene.sql` | Disables the broken Exile's Reach pit area aura (spell `312605`, "Ambience (DNT)", which plays scene `2380`). TrinityCore replays it on login and has no script to finish it, leaving characters stuck in a non-interactive scene. Removes the `spell_area` row. |
| `2026_09_18_00_characters_pit_ambience_scene.sql` | Companion to the above: strips the already-applied `312605` play-scene aura from `character_aura` so offline characters are not stuck on their next login. |
| `2026_09_18_04_world_pit_scene_trigger_revert.sql` | Reverts the temporary `SmartQuest` trigger for quest 55639. Investigation proved scene `2380` is the client package **"NPE 9 - Hrun's Tomb Escape"**, which blocks on `WaitForTrigger(...)`; TrinityCore has no server→client scene-trigger packet, so it can never complete (this caused the original stuck cinematic). Removes `quest_template_addon.ScriptName` and the `smart_scripts` row. |

## C++ patches

Changes that SQL cannot express (currently the player bot framework) live in
`cpp/patches/` as an out-of-tree `git format-patch` series. `docker/Dockerfile.trinitycore`
applies it during the image build, so `trinitycore/` stays on vanilla upstream and
`./update-trinitycore.sh` can keep fast-forwarding `master`. See `cpp/README.md` for the
authoring/rebase workflow and `apply-patches.sh` for `--check`/`--apply`/`--revert`.
