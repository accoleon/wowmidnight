# NokrebCore repack — findings (what is portable into this server)

**Requested:** 2026-09-25. **Roadmap:** item 11 (*Mine the NokrebCore repack for portable
fixes and features*).
**Status:** complete — three read-only audits ran (SQL catalogue, config surface, binary identity
+ patch tooling). **Nothing here has been applied to our server.**
**Location:** the repack lives at `third-party-cores/NokrebCore/` (it was `NokrebCore/` at the repo
root until 2026-09-29). Every `NokrebCore/...` path below is repo-root-relative, so prefix it with
`third-party-cores/`.
**Limits:** the audits had no shell, so nothing below was checked against the live databases;
"exists for us" verdicts come from `trinitycore/src` (the C++ DB layer is the authority) and
`trinitycore/sql/base`. Items marked *(verified)* I re-checked myself; three audit claims failed
and are corrected in §2.7.

Verdict labels: **portable data** = pure data on tables/columns our binary loads ·
**needs validation** = data-only, per-row diff against our DB first · **needs their C++** =
targets scripts/systems absent here · **not applicable** = no reader/loader, or actively harmful.

## 1. What the thing is

`NokrebCore/` is a **prebuilt Windows repack** — there are **no C++ sources** in it
(verified: 0 `.cpp`/`.h` files under `NokrebCore/`):

|Path|Size|What it is|
|---|---|---|
|`worldserver.exe`|29 MB|the server binary (Windows x64)|
|`bnetserver.exe`|3.4 MB|the auth binary|
|`worldserver.conf` / `.dist`|179 KB / 171 KB|their live + template config|
|`install_patch.py`|35 KB|their patch installer|
|`patch/`|—|SQL patches, grouped per target database|
|`SQL Fixe.sql` (repo root)|192 KB|a second copy/collection of SQL fixes|

`patch/` subdirectories and the files in them (verified by `ls`):

```
patch/FSB/                 create_mysql.sql, followship_database.sql (710 KB)
patch/auth/                rbac_permissions_auth.sql
patch/characters/          AnimalCompanion.sql, Archeology_characters.sql,
                           ChromieTime_characters.sql, FSB/, Spells/,
                           TradingPostClubFinder/, Warband/
patch/high_prority/        01_09_2026.sql, 03_09_2026.sql, 9999_99_99_99_hp_dmg.sql,
                           ArmorTalentHotfixes_patch.sql, Chromie.sql,
                           Custom_DemonHunter_Spell_Fixes_patch.sql (38 KB),
                           "The lines have not been updated on the new server.sql"
patch/hotfixes/            Archeology_hotfixes.sql, ChromieTime_hotfixes.sql,
                           CustomHotfixes.sql, Delves/, SkyRiding/, Warband/
patch/world/               Class/, Delves/, Events/, FSB/, Misc/, Spells/, Systems/,
                           Tables/, TextsGossipStrings/
patch/npcbot/
patch/installed_patches.json   journal for install_patch.py (empty: {"patches": {}})
```

**88 `.sql` files** (1 auth, 8 characters, 62 world, 8 hotfixes, 6 `high_prority`, 3 npcbot, 2 FSB)
plus `SQL Fixe.sql` (590 lines). Their `installed_patches.json` is an **empty template** — we
cannot infer which of their own files they ever ran.

**Identity.** TrinityCore **master fork**, Windows x64. `worldserver.exe` VERSIONINFO: CompanyName
`TrinityCore Developers`, ProductName `TrinityCore World Server`,
FileVersion/ProductVersion `fcfc239b8929+ 2026-09-25 15:17:20 +0300 (master branch)`. The `+` is
TC's *dirty working tree* marker. Our build: `a352b1fa9017+` (Linux, Release, Static) from
`github.com/TrinityCore/TrinityCore` origin/master, local bot work on branch `bots` =
`be6503660795`. `fcfc239b8929` appears **nowhere** in our git objects/refs/reflogs → an unrelated
private fork; **nothing ports blindly**. Toolchain: MSVC vc145 (VS2022), Boost 1.91, dynamic
`libmysql.dll`, OpenSSL 3 + a bespoke `openssl_ed25519.dll`, `zstd.dll`; ships `mysql.exe`.
`bnetserver.conf(.dist)` is stock — all customisation is worldserver + modules.

**Module list** (their generation): Followship/FSB hireable follower bots, rewritten as
**NPCBots + NpcLLM** (+ `NPCVilian.*`/`NPCHero.*` ambient spawners), **Warband** (account
bank/groups/taxi + scene placement), **Delves**, **ChromieTime** (`.chromietime`), **Trading
Post/Perks + ClubFinder**, **Archeology**, **SkyRiding**, **scrapping** loot.

## 2. SQL patches — what we could actually use

### 2.1 world database (62 files)

| File | What it changes | Verdict | Evidence |
|---|---|---|---|
| `world/Misc/2026_06_26_01_custom_sniffs.sql`, `2026_06_29_01_custom_sniffs.sql` | Sniff-derived Midnight creature/gameobject queststarter+ender (quests 86621-93784, NPC named in each comment), `npc_vendor` (242398, items 233061-264860), `spawn_tracking_template` | **portable data** | `ObjectMgr.cpp:8550/8564/11569`; rows `26_01:29-45,183-195`, `29_01:68-81,260-264,391-395,565-569` |
| `world/Tables/lfg_dungeon_template.sql` + `SQL Fixe.sql:40-333` | LFG teleport anchors incl. Midnight dungeons (Altar of Fangs 3190-3194/3231, Den of Nalorakk 3235, Murder Row 3233, Blinding Vale 3232, Voidscar Arena 3234, Darkflame Cleft 2809) | **portable data** | `LFGMgr.cpp:218` selects those columns, `:234` rejects unknown ids → validate against our `LFGDungeons` DB2 |
| `world/Misc/0000_00_00_01_QuestData.sql` (3668) | Bulk Zandalar `creature_queststarter`/`ender` repair (quests 47915-59888) | **portable data** | header `:1`, DELETEs `:2`/`:1080`, INSERTs `:50`/`:1125`; `ObjectMgr.cpp:8550/8564` |
| `world/Events/GameEventTimes.sql` (72) | `UPDATE game_event SET start_time='2026-…', end_time='2036-12-31'` for ~23 events | **portable data** | `GameEventMgr.cpp:221` reads exactly those columns |
| `world/Misc/0000_00_00_01_ClassExpansionRequirement.sql` + `SQL Fixe.sql:17-36` | `class_expansion_requirement` (ActiveExpansionLevel=11) unlocking classes for Haranir races 86/91 + `playercreateinfo` | **portable data** | file read in full (18 rows); `configs/worldserver.conf:718 Expansion = 11`; use the `REPLACE` form |
| `world/Events/Winterveil/*`, `Brewfest/Brewfest_1.sql` | Winter Veil `npc_vendor` rows; Brewfest `gameobject` spawns + `game_event_gameobject` | **portable data** | `Winterveil_vendors_1.sql:1-18` matches `WorldDatabase.cpp:39`; `Brewfest_1.sql:2731-2754` |
| `world/Misc/GiftVoucherQuests.sql` | `creature_questender` for classic voucher quests (5805, 5841-5847, 8547, 9278); DELETE-by-quest + `INSERT IGNORE` | **portable data** | `:29-37,68-75`; `ObjectMgr.cpp:8564` |
| Stock-table dumps: `NpcSpellClickSpells.sql` (1579), `GameTele.sql`, `BattleMasterData.sql`, `NpcText.sql`, `GossipMenu.sql`, `world/TextsGossipStrings/*`, `Tables/{scenario_poi,scenario_poi_points,skinning_loot_template,reference_loot_template,item_loot_template}.sql` + SpellLoot/disenchant/prospecting dumps | `npc_spellclick_spells`, teleports, battlemaster spawns, `npc_text`, `gossip_menu`/`gossip_menu_option`, `creature_template_gossip`, POI and loot rows | **portable data** | loaders: `ObjectMgr.cpp:9039/6246/9524/476`, `ScenarioMgr.cpp:160/168/206`, `LootMgr.cpp:47-58`; invalid rows are log-skipped. Row-level diff only |
| `world/Systems/Warband/Warband_bank_world.sql` (3) | `UPDATE creature_template SET npcflag = npcflag \| 0x4 WHERE npcflag & 0x20000` — account-banker flag for existing bankers | **portable data** *(verified: `UnitDefines.h:322 UNIT_NPC_FLAG_ACCOUNT_BANKER = 0x4`; `BankHandler.cpp:71/88-91`)* | idempotent, no schema risk |
| `world/Delves/9999_99_99_99_delves.sql` (18) | `world_state` bundle for Midnight/Journeys/Delves-season gates (17742-31025) | **portable data** *(verified our `world_state` has the 6th `Comment` column, `sql/base/dev/world_database.sql:4993-5001`, so their explicit column list loads)* | `WorldStateMgr.cpp:56`; per-ID retail comments at `:1-16` |
| `high_prority/Chromie.sql` (2) | `creature_template_gossip` 167032 → menu 25426 (was 13389) | **portable data** | `ObjectMgr.cpp:476/496`; only useful once menu 25426 + `GossipNpcOption` 32282 exist here |
| `high_prority/ArmorTalentHotfixes_patch.sql` (35) | 3 `hotfixes.spell_effect` + 4 `hotfix_data`; **(c)** Enduring Torment 453314: broken aura 218 → 133/142 | **portable data (caveat)** | their column list is byte-identical to `HotfixDatabase.cpp:1625-1631 HOTFIX_SEL_SPELL_EFFECT`; their header `:5-9` says rows (a)/(b) need a core `FIX_ARMOR_TALENT_TOTAL_PCT` change that is **not shipped** |
| `high_prority/01_09_2026.sql` (52), `conditions` block only | Restores a player ElseGroup for spell 50995 (a real TDB-regression class) | **needs validation** | `:1-28`; the file's faction/unit_flags/spawn edits are fork housekeeping |
| `0000_00_00_01_DBErrors.sql` + `9999_99_99_99_BulkFixes.sql` (58) | Deletes bogus loot ids/illegal unit_flags bits/a waypoint path, then blanket `faction=35 WHERE faction=0`, `Chance<1→1`, MovementType sync, swim flags on ~100 entries | **needs validation** | `DBErrors:1-15`, `BulkFixes:1-43`. Take the deletions; skip the blanket rewrites (silently change faction/drop behaviour; duplicate our TDB checker) |
| `0000_00_00_01_GameobjectLootTemplate.sql` (4.3 MB) | Full `gameobject_loot_template` dump, incl. `(176793,0,13872,100,…,'Bundle of Wood')` — objective item of our blocked quest 5545 | **needs validation** | row `:15380`; `LootMgr.cpp:50`. **Never bulk-import.** Does **not** close 5545: it agrees with our data, the defect is our creature-only bot loot hunt |
| `world/Systems/ChromieTime_world.sql` (145) | Terrain-swap `conditions`, gossip menu 25426 options 51901-51903, phases 16439/16440, Chromie spawn + `creature_text` | **needs their C++** | rows use `ConditionTypeOrReference=61` (`:26-30`) while the header `:15` claims 60; our enum ends at `CONDITION_GROUP_STATUS=60`/`CONDITION_MAX=61` (`ConditionMgr.h:122-123`) → **every row rejected as invalid**. `CONDITION_SOURCE_TYPE_TERRAIN_SWAP=25` **does** match (`:182`); `ScriptName 'npc_chromie_timewalking'` and `SPELL_EFFECT_SET_CHROMIE_TIME` (mapped to `EffectNULL`) are absent |
| `world/Systems/TradingPost/*`, `characters/TradingPostClubFinder/*` | `perks_*` config tables, `character_perks_*`, `club_finder_post/applicant`; one `creature_questender (185468, 66858)` row | **needs their C++** | grep `club_finder\|character_perks\|perks_vendor_item` in `src` → no matches; `CMSG_CLUB_FINDER_*` are `Handle_NULL` (`Opcodes.cpp:366-370`). Only the quest-ender row ports |
| `world/Systems/Archeology/*` (18 files) + `hotfixes/Archeology_hotfixes.sql` | Dig sites/polygons/branches, GO `go_archaeology_find`, spell scripts, `character_research_*`, `research_*` | **needs their C++** | their own header says *their* fork added the DB2 loaders; grep `research_site` in `DB2Stores.cpp`/`HotfixDatabase.cpp` → no matches; dig-site mapping is self-declared **PROVISIONAL** |
| `world/Delves/{_toReview,AtalAman/*,TheShadowEnclave/*}` | Two scripted delves: `instance_*_delve`, `npc_enter_delve`, `go_leave_delve`, content tuning 4898, ~430 spawns | **needs their C++** | every `ScriptName` absent from our tree; entry spell INSERT left commented out (`AtalAman_setup.sql:17-19`); file self-named `_toReview` |
| `world/Class/**` (13 files) | `spell_script_names`/`spell_proc`/`serverside_spell_effect` wiring **plus `DELETE`s of our native bindings** (`spell_dru_natures_grace`, `spell_dru_eclipse_*`, `spell_pri_power_word_fortitude`) | **needs their C++ — destructive** | do-not-import: their ScriptNames (`spell_*_custom`) don't exist here, and the DELETEs would break working Druid/Priest mechanics |
| `world/FSB/FSB_base_world.sql` | `ScriptName='npc_followship_bots'` over ~180-300 creature entries | **needs their C++ — destructive** | would strip existing bindings in favour of a script that cannot resolve (`grep followship` in `src` → 0 hits) |
| `world/Tables/scrapping_loot_template.sql` (254) + `item_template_addon.sql`; `player_classlevelstats.sql` | New `scrapping_loot_template` + `ScrappingLootId` column; `player_classlevelstats` rows incl. levels 122/123 | **not applicable** | no `ScrappingLootId`/`scrapping_loot_template` in `src`, `ObjectMgr.cpp:3388` reads 8 other columns → dead column. Our cap is `worldserver.conf:912 MaxPlayerLevel = 90`, table already full 1..90 (`ObjectMgr.cpp:4319-4321`) → collisions |
| `world/Spells/SkyRiding.sql` (38) | Binds 12 `spell_switch_flight`/`spell_af_*`/`spell_dragonriding_*` | **needs their C++** | ScriptNames absent here |
| `high_prority/9999_99_99_99_hp_dmg.sql` (9), `03_09_2026.sql` (78), `"The lines have not been updated…"` (27) | Blanket `HealthModifier/DamageModifier=1`, `HealthModifier=17` on 4 entries, faction flips, full-row Navicat `creature_template` dumps | **needs validation — landmines** | `hp_dmg.sql:1-9` would destroy TDB per-creature tuning; the dumps overwrite our templates |
| `high_prority/Custom_DemonHunter_Spell_Fixes_patch.sql` (361) | ~100 `spell_script_names` pairs + `spell_proc` + `areatrigger_scripts` (`at_dh_*`) + 14 authored `spell_effect` hotfix rows | **needs their C++** (audit partly wrong, §2.7) | `spell_dh_devour`, `spell_dh_void_metamorphosis_*`, `at_dh_mana_rift`, `at_dh_demonic_trample` → 0 hits in `src`; `spell_dh_reap`/`spell_dh_cull` are **ours** → those two rows are redundant, not inert |
| `SQL Fixe.sql` (590) | Full `creature_template` rewrites (1-16), Haranir block (17-36), LFG block (40-333), `spell_linked_spell` fixes (340-352), mount/vendor vehicles (353-441), full rebuild of quest 78531 (442-523) | **needs validation** | Haranir + LFG + the 78531 rebuild are the useful parts; mixes DBs without `USE` and some INSERTs omit qualifiers |

### 2.2 characters database (8 files)

| File | What it changes | Verdict | Evidence |
|---|---|---|---|
| `characters/Spells/SkyRiding.sql` (~14) | `DELETE FROM character_spell/character_aura/character_aura_effect WHERE spell IN (404464,404468,372773)` — skyriding auras wrongly persisted as learned spells | **portable data** | `CharacterDatabase.cpp:132/700`; confirm those 3 ids are skyriding-only for client 69875 |
| `Warband/*`, `TradingPostClubFinder/*`, `ChromieTime_characters.sql`, `Archeology_characters.sql`, `AnimalCompanion.sql`, `FSB/character_arena_stats(FSB).sql` | New tables (`account_bank_item`, `character_warband_groups`, `character_perks_*`, `character_research_*`) and `ALTER`s adding `chromieTimeExpansionId`, `timerunningSeasonId`, `character_pet.favorite`, `character_arena_stats.rating` | **not applicable** | grep every symbol in `src` → no matches; our `character_pet` insert enumerates 17 columns (`CharacterDatabase.cpp:770/777`), `character_arena_stats` only (guid, slot, matchMakerRating) (`:289/451-452`) → dead columns; `ItemSearchLocation::AccountBank` is `// NYI` (`Player.h:850`) |

### 2.3 hotfixes database (8 files)

| File | What it changes | Verdict | Evidence |
|---|---|---|---|
| `high_prority/ArmorTalentHotfixes_patch.sql` | see §2.1 — the only hotfix file verifiable column-for-column | **portable data (caveat)** | `HotfixDatabase.cpp:1625-1631` |
| `hotfixes/CustomHotfixes.sql` (59) | Worked example of the DB2-hotfix injection pattern: `hotfix_data` 800001-800016 (Phase/AreaTrigger/achievement/criteria/item hashes) then `phase`, `area_trigger`, `achievement`, `criteria`, `item`, `item_sparse` inserts | **needs validation** *(two audit risks dissolve: our `phase` is (ID, Flags, VerifiedBuild) at `hotfixes_database.sql:7197-7202`, matching their 3-value INSERT; `DB2Stores.cpp:1738` + `HotfixHandler.cpp:27/93` do map hash → store)* | still unverified: whether the TableHash literals match **our client 69875**'s DB2 hashes |
| `hotfixes/{SkyRiding/Tables,Delves/DelvesTables_hotfixes,Warband/warband_base_hotfixes,Archeology_hotfixes,ChromieTime_hotfixes}` | `drive_capability(_tier)`, `delves_season*`, `player_companion_info*`, `perks_activity_*`, `warband_scene_placement*`, `ui_chromie_time_expansion_info`, `research_*` | **not applicable** | no DB2 storage registered in `DB2Stores.cpp` for any of them (metadata structs in `DB2Metadata.h` only), no `HOTFIX_SEL` → never read. Only `warband_scene` itself is upstream (`DB2Stores.cpp:406`) |

### 2.4 auth database (1 file)

| File | What it changes | Verdict | Evidence |
|---|---|---|---|
| `auth/rbac_permissions_auth.sql` (11) | `rbac_permissions` id **1000** `'Command: chromietime'` + `rbac_default_permissions` (secId 2 → 1000) | **needs validation — confirmed collision** *(verified: the file is `DELETE FROM rbac_permissions WHERE id = 1000; INSERT … (1000, …)`, and our `.bots` commands own ids **1000-1007** — `local_sql_fixes/cpp/patches/0002,0004,0005,0008,0013,0039`)* | running it deletes `Command: bots login`; the granted command doesn't exist here either |

### 2.5 extra databases: `npcbot` + `followship` (5 files) — **not applicable**

Nothing here reads them, and `patch/FSB/create_mysql.sql` also creates a MySQL user
`'trinity'@'localhost'` with `GRANT OPTION`. **Minable as reference:** `npchero_whitelist` /
`npchero_blacklist` (their quest-feasibility findings with readable objectives, e.g.
`(5545,'A Bundle of Trouble','8x entry 176793')`), `npcbots_hero_poi` + `npcbots_hero_zone_link`
(a small POI/zone travel graph with `travel_time_sec`), `npchero_class` (per-archetype
spell/aura/weapon loadouts), `bot_spells` (role-masked buff/emergency lists), `bot_chatter_lines`
(~7k lines on a 17-value personality taxonomy — we have nothing comparable).

### 2.6 Ranked top-10 (SQL audit)

1. `world/Misc/2026_06_26_01_*` + `2026_06_29_01_custom_sniffs.sql` — only quest-availability data for the current expansion; cherry-pick per block.
2. `world/Tables/lfg_dungeon_template.sql` + `SQL Fixe.sql:40-333` — LFG anchors incl. Midnight dungeons; validate ids (`LFGMgr.cpp:234`).
3. `world/Misc/0000_00_00_01_QuestData.sql` — Zandalar relation repair; the model for our own rows (diff per creature, it DELETEs first).
4. `world/Events/GameEventTimes.sql` — holidays fire; zero schema risk.
5. `0000_00_00_01_ClassExpansionRequirement.sql` + `SQL Fixe.sql:17-36` — Haranir class unlocks.
6. `high_prority/ArmorTalentHotfixes_patch.sql` — the Enduring Torment aura correction (skip the two %-armour rows).
7. `world/Delves/9999_99_99_99_delves.sql` — the `world_state` gate bundle.
8. `world/Events/Winterveil/*` + `Brewfest_1.sql` — seasonal vendor/spawn data.
9. `world/Misc/GiftVoucherQuests.sql` — tiny idempotent `no_ender`-class repair.
10. `characters/Spells/SkyRiding.sql` — auras-persisted-as-spells cleanup.

Also portable as single rows: `TradingPostNPCs.sql:11-12` `creature_questender (185468, 66858)`;
`spell_linked_spell` rows at `SQL Fixe.sql:340-352`; the `DBErrors.sql` loot-id/flag deletions.

### 2.7 Corrections to the audits (found on re-check)

| Audit claim | Reality (verified here) | Effect |
|---|---|---|
| SQL audit: ChromieTime condition rows use `ConditionType=60` and "must be remapped 60→300" | Rows use **61**; 300 (`PlayerIsInChromieTime`) is a `ModifierTreeType` (`DBCEnums.h:2002`), **not** a `ConditionType`. Our enum ends at 60 with `CONDITION_MAX=61` | Config audit was right. Verdict unchanged, but the fix is *add a condition type in C++*, not a SQL remap |
| SQL audit: their DH script names "exist solely in their SQL" | `spell_dh_reap`/`spell_dh_cull` are **ours** (`spell_dh.cpp:1905/658`, registered `:2845/2807`); `sql/old/12.x/world/26021_2026_09_09/2026_04_25_00_world.sql:4-5` already binds 1226019 and 1245453 | Those 2 of ~100 rows are redundant duplicates, not inert; the rest are correctly inert |
| SQL audit caution: their `world_state`/`phase` INSERTs may not match our schema | Our `world_state` **does** have the `Comment` column (`world_database.sql:4999`); our `phase` is 3 columns (`hotfixes_database.sql:7197-7202`) | Both INSERTs are schema-valid; the caution is withdrawn |

## 3. Config and feature surface

**Exactly five custom key groups exist in their shipped `.dist`** — the rest of it is upstream TC:

| Group | Where | Effect | Verdict |
|---|---|---|---|
| 5th-DB wiring | `.dist:107-161`, `:1546` | `FollowshipDatabaseInfo` + Worker/Synch threads + `DATABASE_FOLLOWSHIP = 16` | **needs their C++** — we have 4 `DatabaseInfo` keys; `DatabaseLoader.h:45-55` has only bits 1/2/4/8 |
| `Followship.Bots.*` (48 keys) | `.dist:4475-4836` | Hire pricing (base cost × level, 3 timed durations + permanent), regen/chatter/OOC-AFK, stat multipliers, a 21-key `GenAI.*` block | **needs their C++** — no `followship`/`fsb`/`GenAI` symbol in `trinitycore/src` *(verified)* |
| FSB/NPCB loggers | `.dist:4819-4836`, conf `:5008-5022` | `Appender.FSB=2,2,0,FSB.log,w` + 15 `Logger.scripts.fsb.*` channels | **adoptable, inert** — TC parses appenders/loggers generically; useful only with their code |
| `Warband.StarterScenes.{Enable,List}` | `.dist:1484-1502` | Grants configured WarbandScene ids at login | **needs their C++** — WarbandScene collections are upstream (`CollectionMgr.cpp:37,77-82`) but there is no starter-list hook |
| `Player.Extended.BackPackSlots = 4` | `.dist:3326-3331` (set to 4) | +4 backpack slots for "secure" accounts | **needs their C++** — no such key/flag here |

**Live-only extras** — present in `worldserver.conf` but **absent from the shipped `.dist`**, which
is therefore **stale relative to the binary they run** (always treat the live conf as the
authoritative feature list): `NPCBots.DatabaseName = npcbot` + 28 `NPCBots.*` keys (`:4802-5022`),
`NpcLLM.*` (14 keys, OpenRouter/`qwen3-235b`), `NPCVilian.*` and `NPCHero.*` ambient spawners,
`PlayerBot.*` (~11 keys: keeps every offline character in-world as an AI Player, own `playerbot`
DB — **redundant against our richer `Bot.*` framework**), `DBAutoFix.*`/`gm_fixer_startup`, and 4
`Season.*` keys (`MythicPlusDisplaySeasonID=34`, `MythicPlusMilestoneSeasonID=117`,
`PvpSeasonID=39`, `WeeklyRewardChestsEnabled=1`).

**adoptable vs needs_cpp.** The only adoptable *keys* are the logger/appender blocks (harmless
no-ops) and four standard **values** our binary honours: `CharacterCreating.DisableAlliedRaceAchievementRequirement=1`,
`Quests.IgnoreRaid=1` (raid-flagged quests soloable — relevant to bot questing),
`StartPlayerMoney=1000`, `Support.Enabled=0`. `Season.*` values are retail data hints only; the
keys are inert. Everything else in their custom surface is `needs_cpp` (the systems in §6's
ignore list).

**FSB 5th-database detail.** Their `.dist` ships `Updates.EnableDatabases = 31` (all five DBs)
while their live conf sets **`= 0`** (core updater disabled; they patch with `install_patch.py`).
Ours is **15** (`trinitycore/src/server/worldserver/worldserver.conf.dist:1504`,
`configs/worldserver.conf:1505` — *(verified)*): bits 1/2/4/8 = login+character+world+hotfix, bit
16 undefined. The 5th DB is structural, not a switch — adopting it means extending
`DatabaseLoader`/`DatabasePool`/`UpdateFetcher` in C++, which we do not need.

**Do not overwrite:** their `.dist` lacks our `ExtendedAccountNameLengthLimit` (`dist:638`) and our
entire `BOT FRAMEWORK` block (`Bot.*`, `dist:4409+`); their conf has the unrelated `PlayerBot.*`
family instead. All rates/XP/drop/caps are upstream defaults on **both** sides.

## 4. Binary identity, custom commands, patch tooling

**Certain (read from files).** Identity and toolchain as in §1; PE sections
`.text/.rdata/.data/.pdata/.rsrc/.reloc`. Their SQL binds `ScriptName 'npc_followship_bots'`
(~180 entries) and `'npc_chromie_timewalking'`, neither present in our tree — the clearest proof
that their data is bound to their C++.

**Evidenced command surface** (from shipped SQL/conf comments, *not* from the binary):
`.chromietime` (`auth/rbac_permissions_auth.sql:3-8`, permission 1000 → secId 2);
`.npcbots hire` / `.npcbots dismiss` (`worldserver.conf:4811`); `.npcbot hire` older spelling
(`patch/npcbot/create_npcbot_database.sql:178`); the `[HIRE:entry]` chat tag
(`worldserver.conf:4810`). No other `Command: …` RBAC insert exists in `patch/` or `SQL Fixe.sql`.

**How `install_patch.py` applies patches** (912 lines, read in full). *Target DB per file,*
first match wins: (1) any qualified `db.table` reference (world wins ties); (2) the first
`USE \`db\``; (3) the first-level folder under `patch/` (`high_prority` → world, applied last);
(4) filename suffix (`_world`/`_characters`/`_auth`/`_hotfixes`/…); (5) table-name heuristics
(`creature_llm*` → `npcbot`). Unresolvable files are reported and skipped. *Ordering:* `followship,
auth, world, characters, hotfixes, npcbot, playerbot`, with `create|base|setup|schema|database`
names first inside each DB and `high_prority/*` + multi-DB files last. The FSB bootstrap runs
outside any DB (creating user + schema); "already exists" errors (1396/1007/1050) are tolerated.
*Journal semantics:* two layers — a JSON journal `patch/installed_patches.json` keyed by relative
path with a sha1, **and** each target DB's TC-style `updates` table (name → hash, batches of 200).
A file runs only if absent from **both**, or with `--force` plus a changed sha1; if every table it
would create already exists it is merely *marked* applied. *Idempotency:* only the bootstrap/`create`
files are re-runnable by design — ordinary files are **not** (`USE` + `DELETE`/`TRUNCATE`/`DROP` +
full-row `REPLACE`/`UPDATE`), and there are **no transactions** (files are piped into
`mysql --binary-mode --batch`), so a failure can leave partial state. *Replay hazards:* it would
`CREATE DATABASE` the extra schemas, `CREATE USER 'trinity'@'localhost' … WITH GRANT OPTION`, and
write their naming/hashes into our `updates` tables. Replay is mechanically possible but must
**never** be wholesale — cherry-pick into `local_sql_fixes/`.

**FSB database.** `patch/FSB/followship_database.sql` (7903 lines) defines their 5th schema:
`updates`/`updates_include` (with a `$/sql/updates/followship` include), `bot_owners`,
`bot_templates` (~240 rows: class/race/companion_spell/chatter_type/pet_source),
`bot_chatter_lines` (~7k hand-written lines keyed by zone/race/class and a 17-value
`FSB_ChatterType` personality enum) and `bot_spells` (spell_id + allowed race/class, `spell_type`
Any/Emergency/Heal/Buff/Damage, hp_threshold, range, cooldown_override, `role_mask`). Unreachable
here without a compiled 5th `DatabaseInfo` connection.

**Uncertain — binary archaeology only, do not treat as fact.** The audits could not enumerate
strings inside the executables: `grep` skips binaries (capped at the first 4 MB, no match even for
`TrinityCore`), `read` is a ~2.8 KB/line-window reader, and spilled `artifact://` output is not
greppable. So **the only certain binary fact is the VERSIONINFO block**. Unverified: the
`TrinityCore rev. <hash>` startup banner, whether the command is `.npcbot` or `.npcbots`,
NPCBots/FSB/NpcLLM module version strings, console-only or unlisted GM subcommands, the `.rdata`
command table generally, and DLL versions (names only). Also unverified: their exact **client
build** is stated in no shipped file — DB2 field tags (`Field_11_0_0_54210`, `Field_11_1_0_58221`,
`Field_11_2_0_61476`) and VerifiedBuilds (61609, 64978, 66709) put their *data* in the 11.0-11.2
era while Midnight rows (Haranir 86/91, Midnight dungeon names) show the core also spans Midnight;
their ChromieTime SQL cites client 68275/68887 vs our **69875**. Closing the gap needs a shell:
`strings -n 6 -a NokrebCore/worldserver.exe | grep -Ei 'rev\.|\.(npcbot|chromie|warband|delve|fsb)|NPCBots|NpcLLM'`.

### 4.5 Binary strings — the gap above, closed with a shell

`strings -n 6/-n 8 -a NokrebCore/worldserver.exe` (the audits had no shell and could not read the
28 MB binary) settles the parts §4 had to mark uncertain:

* **Exact build banner** (matches the VERSIONINFO): `TrinityCore rev. fcfc239b8929+
  2026-09-25 15:17:20 +0300 (master branch) (Windows, AMD64, Release, Static)` — a *dirty*
  upstream `master` checkout, so the fork is uncommitted local changes on top of some master
  revision, not a named branch.
* **The fork has a name and an author.** Embedded source paths expose its build tree:
  `C:\Users\Revan\Documents\_code\StefalWoW\…`, with the custom code under
  `src\server\scripts\Custom\`:
  * `Custom\FollowshipBots\Followship_bots_db.cpp` (the FSB/hired-follower system, which the
    live config now calls `NPCBots.*`),
  * `Custom\Nokreb\NPCBots\npcbots_db.cpp` (the Nokreb NPCBots work).
  So "NokrebCore" is a repack of a personal **StefalWoW** fork; the module directory names are a
  map of exactly which systems are *theirs* (everything §3/§6 lists as "needs their C++").
* **Command surface, verbatim strings**: `.npcbots poi list`, `.npcbots poi del <id>`,
  `.npcbot(s) hire` (`NPCB Command: {} hired {} (entry={}) via .npcbot(s) hire`),
  `.npcbots dismiss` (`NPCB Command: {} dismissed via .npcbots dismiss`) — plus the script class
  names `npcbots_commandscript`, `npcbots_world_script`, `npchero_player_script`, and the AI
  classes `npc_npcbotsAI`, `NPCVilianAI`, `NPCHeroAI`. `NpcLLM::SendChatRequest` appears as a
  Boost.Beast/Asio HTTP client template instantiation (the GenAI chat path is compiled in).
* **Their data contract, from their own error strings**: `npchero_whitelist` / `npchero_blacklist`
  (quest feasibility), `npcbots_hero_poi` (POI travel graph), `npchero_class` (archetype
  loadouts), `npcbots_owners` ("hire is session-only" without it), and the required SQL files
  `sql/npcbots_hero.sql`, `NpcLLM/sql/08_zone_lore_knowledge.sql`,
  `patch/npcbot/create_npcbot_database.sql`. This corroborates §6's "bot reference data"
  candidates as real tables with known semantics — and confirms the hire system, the LLM chat and
  the hero/villain bots are all runtime C++ we do not have.
* Additional config keys seen as strings: `NPCBots.AFKChance`, `NPCBots.AFKIntervalMs`,
  `NPCBots.AllowGold`, `scripts.fsb.stats`, `scripts.fsb.buffs` (i.e. the `*.fsb.*` logger
  channels are real emission points, not dead config).

Not obtainable this way: a full command dump and the `SpellEffect.db2` TableHash check — both
still need the live-DB validation listed below.

## 5. Does it close any of our known blockers?

**No.** Not one row of `characters.bot_problematic_quests` is closed by any file in the repack:

1. Quest-relation data exists in exactly five files — `0000_00_00_01_QuestData.sql` (Zandalar
   5xxxx), the two `custom_sniffs.sql` (Midnight 86621-93784), `GiftVoucherQuests.sql`
   (5805-9278) and `TradingPostNPCs.sql` (66858) — and **none** names any blocked id (37, 45, 46,
   71, 123, 147, 5545, 54952, 55173, 55174, 55184, 55186, 55193, 55879, 55965, 56034, 59254, 72709).
2. **`areatrigger_involvedrelation` appears in zero files** of the repack *(verified: grep over
   `NokrebCore/` → no matches)* — our `areatrigger_stale` class is untouched.
3. `gameobject_queststarter` rows appear only for delve quests 93385/93386 (GO 612039/612894) —
   **not** the wanted-poster quests 46/123/26152 that dominate our `no_starter` rows. The
   gameobject queststarter/ender gap we care about is therefore absent from their patches.
4. The near-miss is quest **5545** / item 13872: their `gameobject_loot_template` dump contains
   `(176793,0,13872,100,…,1)` and `npcbot.sql:3209` labels 5545 "8x entry 176793" — but our ledger
   already records 13872 coming from a gameobject loot template, so **their data agrees with our
   diagnosis instead of fixing it**. The defect is our creature-only bot hunt, not the table.
5. The root cause our docs identify — the bot controller cannot use **gameobject** quest
   givers/enders — is C++ on our side, and their SQL does not compensate: they have the same
   creature-only relations and no areatrigger data at all.

Expect **no ledger closures**. Use their relation files purely as the *template and convention* for
writing our own missing `creature_queststarter`/`creature_questender`/`areatrigger_involvedrelation`
rows.

## 6. Ranked shortlist — what is actually worth doing

### Data candidates (standard tables, portable)

| # | What | Where | Why portable | Effort | Buys us |
|---|---|---|---|---|---|
| 1 | Midnight sniff quest relations | `patch/world/Misc/2026_06_29_01_custom_sniffs.sql`, `2026_06_26_01_custom_sniffs.sql` | `creature_queststarter/ender`, `gameobject_queststarter`, `npc_vendor` loaded verbatim by our core | S | Restores current-expansion quest chains — our ledger's `no_starter` failure mode, for content bots reach next |
| 2 | LFG teleport anchors | `patch/world/Tables/lfg_dungeon_template.sql`, `SQL Fixe.sql:40-333` | pure `REPLACE` on a table our `LFGMgr` reads | S (validate `dungeonId`s) | Working dungeon-finder entrances incl. Midnight dungeons |
| 3 | Game-event windows | `patch/world/Events/GameEventTimes.sql` | columns match `GameEventMgr.cpp:221` | XS | Holidays actually fire; zero schema risk |
| 4 | Haranir class unlocks | `0000_00_00_01_ClassExpansionRequirement.sql`, `SQL Fixe.sql:17-36` | core table; our `Expansion = 11` matches `ActiveExpansionLevel=11` | XS | Races 86/91 can pick classes |
| 5 | Zandalar relation repair | `patch/world/Misc/0000_00_00_01_QuestData.sql` | same loaders as #1 | M (diff per creature) | Broad old-content repair + template for our own rows |
| 6 | Enduring Torment aura fix | `patch/high_prority/ArmorTalentHotfixes_patch.sql` (rows c) | column list byte-identical to our `HOTFIX_SEL_SPELL_EFFECT` | XS | A plausible genuine DB2 defect fixed here too (skip rows a/b) |
| 7 | `world_state` gate bundle | `patch/world/Delves/9999_99_99_99_delves.sql` | our `world_state` has the `Comment` column; `WorldStateMgr.cpp:56` reads the rest | XS | Season/Journeys/Delves counters other Midnight content gates on |
| 8 | Seasonal vendors/spawns | `patch/world/Events/Winterveil/*`, `Brewfest/Brewfest_1.sql` | exact `npc_vendor` column set; core GO/event tables | S | Non-empty seasonal events |
| 9 | Account-banker npcflag | `patch/world/Systems/Warband/Warband_bank_world.sql` | one idempotent UPDATE; flags exist (`UnitDefines.h:322`, `BankHandler.cpp:71/88-91`) | XS | Bankers open the Warband bank — the only Warband file that does anything here |
| 10 | Skyriding aura cleanup | `patch/characters/Spells/SkyRiding.sql` | characters-DB data on core tables | XS (verify ids) | Removes a flight aura persisted as a learned spell |
| 11 | Gossip/text/teleport, `npc_spellclick_spells`, scenario POI, loot dumps | `patch/world/Misc/`, `TextsGossipStrings/`, `world/Tables/` | all five loaders verified in our core | M (row-level diff) | QoL: NPC dialogue, teleports, clickable NPCs; loot rows are the one place that can close drop-source defects |

### Knowledge candidates (mine as reference, do not import)

- **DB2-hotfix injection pattern** — `patch/hotfixes/CustomHotfixes.sql` writes `hotfix_data`
  (Id/UniqueId/TableHash/RecordId/Status) plus the mirror table so the *client* receives custom
  content. Our `DB2Stores.cpp:1738` + `HotfixHandler.cpp:27/93` implement the same path; the
  TableHash must equal **our** client's. High-value template for any custom content we author.
- **`spell_proc`/`spell_script_names` compatibility** — their `spell_proc` INSERT list matches our
  `SpellMgr.cpp:1506`, and `spell_script_names` is `(spell_id, ScriptName)` (`ObjectMgr.cpp:5978`).
  Their *bindings* are mechanically importable; only the scripts are missing. Useful when writing
  our own class fixes.
- **Quest-objective rebuild pattern** — `SQL Fixe.sql:442-523` rebuilds quest 78531 with
  `world.quest_objectives` + `smart_scripts` + `npc_spellclick_spells`. Directly relevant to our
  `objective_unhandled`/`objective_no_credit` rows.
- **Patch-tooling provenance** — per-file sha1 journal + per-DB `updates` cross-check + treating
  duplicate-object errors as "already applied" is a cleaner model than ours; `DBAutoFix` is
  conceptually what `local_sql_fixes/` + the worldserver updater already do.
- **Bot reference data** — `npchero_whitelist`/`blacklist` (quest-feasibility findings to
  cross-check against our ledger), `npcbots_hero_poi`/`hero_zone_link` (travel graph with travel
  seconds), `npchero_class` (archetype loadouts), `bot_spells` (role-masked buff/emergency lists),
  `bot_chatter_lines` (~7k lines, 17-value personality taxonomy).
- **Their ChromieTime SQL as a cross-check** — written in our own audit idiom ("audit item R2, gaps
  C2/M1/M2/m1", wago 12.0.7.68887) but against client 68275, one build behind ours; it corrects
  exactly the data errors we would otherwise rediscover. Reference for our ChromieTime work, not a
  new data source.

### Explicitly NOT worth it

Their C++-bound systems: Delves (scripts + DB2 storages), Warband bank/groups/taxi persistence and
scene-placement hotfix tables, Trading Post/Perks + ClubFinder persistence, Archeology (they added
the loaders themselves), SkyRiding drive-capability, scrapping loot, ChromieTime *behaviour*
(condition type, gossip NPC type 40 is NYI, `CMSG_CHROMIE_TIME_SELECT_EXPANSION` unhandled, no
persistence column), the FSB/NPCBots/NpcLLM/NPCVilian/NPCHero runtime, the `playerbot` model
(redundant against `Bot.*`), the 5th-DB `followship` pool, `Player.Extended.BackPackSlots`,
`Warband.StarterScenes`, the `Season.*` keys, `DBAutoFix`/`gm_fixer`, and `world/Class/**`
(actively destructive to Druid/Priest bindings). Also **do not** replay `install_patch.py`,
`patch/FSB/create_mysql.sql` (creates user/schema) or `patch/auth/rbac_permissions_auth.sql`
(RBAC id 1000 collision with `.bots`). The four bot-hire config *groups* are inert here — ignore
them as settings.

## 8. Post-audit: the fork's own sources are public

The repack is a **public fork**: `https://github.com/stevebone/StefalWoW` (master). Cloned as
a reference into `stefalwow/` (git-ignored, `--depth 1`, HEAD `b5d94105 Scripts/Mardum: added
script for legion devastator + more db data`). This removes §4.5's binary-archaeology caveat for
everything *present in the public tree*; the repack's exact state does **not** reproduce, because
the binary's banner was `fcfc239b8929+` — a *dirty local* build whose commit is not in the
public repository (`git fetch origin fcfc239b8929` → not found). Treat the clone as "the same
fork, one local-dirty revision apart".

**What the clone adds over the repack's `patch/` subset** (the repack shipped only part of the
fork's data):

| Tree | Size / count | What it is | Relevance |
|---|---|---|---|
| `src/server/scripts/Custom/Class/{DeathKnight,DemonHunter,Druid,Evoker,Hunter,Mage,Monk,Paladin,Shaman,Warrior,Warlock}/` | 524 KB | per-class spell fixes: `Custom_Warrior_Spell_Fixes.cpp` registers 19 scripts (Berserker Rage, Dreadnaught, Cleave/Whirlwind damage, Wrecking & Shattering Throw, Shield Wall, Rend, Defensive Stance, Second Wind + 2PC/6PC procs, Indomitable, Fervor of Battle, Ravager, Honed Reflexes, Powerful Enrage) | the closest reference for our rotation/proc work (items 1/2/9) — **no** Victory Rush/32216 fix in it |
| `src/server/scripts/Custom/EasternKingdoms/{ElwynnForest,Stormwind,Westfall,RedridgeMountains,Duskwood,Deadmines,TirisfalGlades}/` | 740 KB | zone NPC scripts; `ElwynnForest/Custom_ElwynnForest_NPCs.cpp` is 32 KB | our bots' zone; worth reading alongside the zone SQL |
| `src/server/scripts/Custom/FollowshipBots/` | 1.5 MB | the FSB/hired-follower runtime (`Followship_bots_db.cpp` from §4.5) | design reference only |
| `src/server/scripts/Custom/Nokreb/NPCBots/` | 348 KB | the NPCBots work | design reference only |
| `src/server/scripts/Custom/{DoomcoreCustom,Pandaria,World,Spells,Player,Contrib,Zandalar}/` | 188/224/56/36/20/20/8 KB | server-specific + zone modules (`Class/`, `EasternKingdoms/` are the big ones) | selective |
| `sql/custom/{world,characters,hotfixes,auth}/` + `sql/stefal/` | `world/World/**` alone is **117** zone files | *their own* SQL tree, organized by expansion/zone (EasternKingdoms, BrokenIsles, DragonIsles, Draenor, BFA/Zandalar, Pandaria + per-zone files like `EasternKingdoms/ElwyinForest/{Northshire,Goldshire,Eastvale}.sql`) | **bigger than the repack's `patch/` tree** — the follow-up audit target for portable data (zone spawns, quest relations, gameobject spawns) |

**Checks run against the clone** (source-level confirmation of §5/§7):

* **No gameobject quest-giver/ender handling** anywhere in `src/server/scripts/Custom/` (nor in
  their `Handlers/`): `grep -rl "GAMEOBJECT_TYPE_QUESTGIVER|gameobject_queststarter|SendQuestGiverQuestList"`
  → no matches. Our `no_starter`/`no_ender` root cause is untouched by the fork too.
* **No Victory Rush / Victorious State (34428 / 32215 / 32216) work**: same grep over
  `src/server/scripts/Custom/` → no matches.
* **No quest-relation write for a single one of our ledger quests** across *their own* SQL tree
  (`sql/custom/**`, not just the repack's `patch/`): searching
  `(creature|gameobject)_quest(starter|ender)` rows mentioning ids 37, 45, 46, 47, 60, 62, 71,
  123, 147, 5545, 26150, 26152, 55173/74/84/86/93, 55879, 55965, 56034, 59254, 72709 → no
  matches. §5's "expect no ledger closures" holds against the *whole* fork, which makes it a
  statement about their content coverage rather than about the repack subset.

**Revised recommendation:** unchanged for *files to port* (§6/§7 - standard-table data, through
`local_sql_fixes/`, never a replay). What changed is the *reference* set: the per-class spell-fix
modules (`Custom/Class/**`, read before authoring rotation conditions or class fixes) and the
zone SQL under `sql/custom/world/World/**` (their conventions for quest relations, spawns and
gameobject data) are now readable source rather than strings, so any future cherry-pick can be
read and validated instead of guessed. The repack's own tree still must not be replayed.

## 7. Recommendation

**Does the repack contain fixes we should adopt?** In SQL terms: yes — but only standard-table
*data*, and none of it closes a blocker we currently have.

**Port now** (all data-only, low risk): the Midnight sniff quest relations (1), the LFG entrance
block (2), the game-event windows (3), the Haranir class unlocks (4) and the account-banker npcflag
UPDATE (9); then the Enduring Torment aura correction (6) and the `world_state` bundle (7) after a
row-by-row check, plus the two tiny characters-DB cleanups (10) and the seasonal vendor data (8)
opportunistically. Do all of it through `local_sql_fixes/` with our updater — never by replaying
their tree — and diff per row: their files are full-row `DELETE`/`REPLACE` writes against an
11.x-era snapshot of a *different* database, one client build behind ours (68275/68887 vs 69875).

**Mine only as reference:** `CustomHotfixes.sql` (DB2-hotfix injection template), the quest-78531
objective rebuild, `spell_proc`/`spell_script_names` compatibility, the patch-journal provenance
model, and the `npcbot`/`followship` bot data (quest whitelists/blacklists, POI/zone travel graph,
class loadouts, `bot_spells`, chatter lines).

**Ignore entirely:** every custom *system* listed above, their whole loot/hp/faction balance pass,
and the `world/Class/**` files. Treat the repack as evidence for *conventions and data*, not as an
import.

**Verification status:** the binaries have since been mined with `strings` — see **§4.5**, which
replaces §4's uncertainty with the exact revision banner and the fork's own module paths
(`StefalWoW\src\server\scripts\Custom\{FollowshipBots,Nokreb\NPCBots}`), the evidenced
command set and their data-table contract. Still open: validate each cherry-picked file against
the live auth/characters/world/hotfixes DBs (columns, not just tables) **before** it enters
`local_sql_fixes/`, and check whether `hotfix_data` TableHash `4030871717` matches our client
69875's `SpellEffect.db2`.
