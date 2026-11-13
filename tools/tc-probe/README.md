# tc-probe

TrinityCore's own static world data, checked at compile time. One library and CLI that the guide compiler
(`tools/guide-compiler/compile_guides.py`) and the travel compiler (`tools/travel-compiler/compile_travel.py`)
both import: the one source of world facts for both.

| file | job |
|---|---|
| `snapshot.py` | the world-DB snapshot: build, status, the key |
| `world.py` | `Db` (the SELECT-only connection) and `World` (the tables loaded once; one function per fact) |
| `defects.py` | findings as build output: `defects.tsv`, the report's "Defects" section, the dead-target SQL |
| `cli.py`, `tc-probe` | the argparse front end |
| `tests/selftest.sh` | offline tests: a fake docker and a fake mysql, no stack |

## The snapshot

What live loads, with no live stack: the pinned TDB world dump (`tdb/TDB_full_world_*.sql`) plus
`trinitycore/sql/updates/world` and `local_sql_fixes/world`, applied by TrinityCore's own updater
(`worldserver -u`) into a throwaway MySQL container `tc-probe-db` (network `tc-probe`). The trees are the main
checkout's, the ones docker-compose.yml mounts; the updater container gets the same bind mounts.

    tools/tc-probe/tc-probe snapshot build                 # rebuild when stale
    tools/tc-probe/tc-probe snapshot build --no-rebuild    # exit 1 naming the stale inputs instead
    tools/tc-probe/tc-probe snapshot status                # key, stale or not and why, the `updates` row count

The key is the sha256 of four inputs: the TDB world dump, the `sql/updates/world` tree, the
`local_sql_fixes/world` tree, and the `trinitycore/trinitycore:local` image id. Any one changing makes the
snapshot stale. State lives in `$RUNTIME_ROOT/tc-probe/`: `mysql/` (the datadir), `worldserver.conf`
(generated), `updater.log`, `key.json` (written only after a successful build).

`worldserver -u` cannot run world-only. StartDB opens all four pools, and DatabaseLoader prepares every pool's
statements after the updates. So the generated config names all four databases, and
`Updates.EnableDatabases = 15` with `Updates.AutoSetup = 1` lets TC populate auth, characters and hotfixes
itself. `build` creates the four empty databases first (`CREATE DATABASE IF NOT EXISTS`, utf8mb4): TC's own
create path writes a temporary file into the working directory, which the non-root updater cannot write.
`snapshot.py` cites the source lines.

The compilers read the snapshot through `snapshot.MYSQL_CMD`
(`docker exec tc-probe-db mysql -uroot -ptcprobe world -N -e`), the default of their `--db`.

## Facts

`World.load(db)` reads `creature`, `gameobject`, `game_event_creature`, `game_event_gameobject`, the four quest
relation tables, `phase_area`, `areatrigger_involvedrelation`, `quest_template` (Flags, QuestType, with
`quest_template_addon.SpecialFlags`), the runtime-spawn tables (`RUNTIME_SQL`) and the coverage id sets once.
Every probe after that is a dict lookup.

| probe | answer |
|---|---|
| `spawns(kind, entry)` | `[Spawn]`: guid, map, position, PhaseId, PhaseGroup, game_event ids (negative = despawned during it) |
| `event_only(kind, entry)` | the positive event ids when EVERY spawn is in one, else None |
| `quest_givers(quest)` | starters and enders (creature + gameobject), each with its spawn count |
| `phase_reach(kind, entry)` | an all-phased entry's phases and the `phase_area` rows naming them (empty = nothing reaches it) |
| `areatriggers(quest)` | its `areatrigger_involvedrelation` triggers |
| `giver_defect(quest, role)` | `(kind, reason)` of an accept (`starter`) / turn-in (`ender`) step, or None |

`load_db2(dbc_dir)` reads the DB2 facts once (`Db2Facts`): `PhaseXPhaseGroup` (a PhaseGroup's phases),
`ItemSparse.StartQuestID`, `SpellEffect` summons and the garrison tables `GarrFollower`, `GarrBuilding`,
`GarrPlot`. Without a DB2 dir those exemptions are absent and a PhaseGroup stays unexpanded.

### The giver rule

A finding is **dead** only when static data proves it:

| kind | when |
|---|---|
| `quest_missing` | the quest is not in `quest_template` |
| `no_starter` | no starter relation row, and the quest is not auto-accept, not `QuestType` 3, not item-started |
| `no_ender` | no ender relation row, and the quest is not auto-complete, not a tracking event, not `QuestType` 3 |
| `starter_unspawned` / `ender_unspawned` | every related giver has zero static spawns and no runtime spawn path (a starter of an exempt quest is report-only `starter_unspawned_exempt`) |

Everything else is report-only: `no_starter_exempt` / `no_ender_exempt` (the exemption in `detail`),
`starter_unspawned_exempt` (every starter is unspawned but the quest is auto-accept, a task or item-started; the
exemption and the starters in `detail`) and `unspawned_runtime` (the giver and the source that spawns it). The exemptions and where they come from
(`trinitycore/src/server/game`):

| exemption | read from |
|---|---|
| auto-accept | `quest_template.Flags & 0x80000` (`Quests/QuestDef.h:233`); `SpecialFlags & 4` sets it (`QuestDef.cpp:264`) |
| task quest | `quest_template.QuestType = 3` (`Miscellaneous/SharedDefines.h:5545`) |
| item-started | DB2 `ItemSparse.StartQuestID` |
| auto-complete | `quest_template.Flags & 0x10000` (`Quests/QuestDef.h:230`) |
| tracking event | `quest_template.Flags & 0x400` (`Quests/QuestDef.h:224`; rewarded on completion, `Player.cpp:15385`) |
| runtime spawn | `creature_template` / `gameobject_template.ScriptName <> ''`; `creature_summon_groups.entry`; `smart_scripts` action 12 / 50 `action_param1` (`AI/SmartScripts/SmartScriptMgr.h:470,508`); `garrison_plot_finalize_info` objects (`Garrison/Garrison.cpp:721-733`); DB2 `SpellEffect` effect 28/50/76/104/171 `EffectMiscValue[0]` (`Miscellaneous/SharedDefines.h`); DB2 `GarrFollower` creatures, `GarrBuilding` / `GarrPlot` objects (`Garrison/Garrison.cpp:704,706`) |

    tools/tc-probe/tc-probe spawn gameobject 411616
    tools/tc-probe/tc-probe event gameobject 411616 --json
    tools/tc-probe/tc-probe givers 24745
    tools/tc-probe/tc-probe phase creature 12345 --dbc data/dbc/enUS

## Defects

Both compilers write `defects.tsv` (`kind`, `id`, `quest`, `entry`, `src_line`, `detail`), a "Defects" section
in `report.md` (counts by kind, the event-gated count) and `characters_bot_guide_step_defect.sql` to their build
directory, never to `local_sql_fixes/`. The SQL holds the DDL plus the dead-target rows only (`owner` `guide`
or `travel`, `ref_id` = `bot_guide_step.id` / `bot_travel_edge.id`). A `phase_unreached` finding and the giver
rule's report-only kinds stay out of the SQL.
An event-only target is not a defect: it gets the `game_event` gate in its condition.
