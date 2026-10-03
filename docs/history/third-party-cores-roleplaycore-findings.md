# RoleplayCore — reference findings (features and fixes upstream TrinityCore does not ship)

**Requested:** 2026-09-28 — *"pull `https://github.com/KamiliaBlow/RoleplayCore` and store it in a
subdir of this project, use as reference for features and fixes that trinitycore does not provide."*
**Clone:** `third-party-cores/RoleplayCore/` (gitignored, read-only reference; `.gitignore`
`/third-party-cores/RoleplayCore/`; it was `RoleplayCore/` at the repo root until 2026-09-29, so
prefix every `RoleplayCore/...` path below with `third-party-cores/`).
**Status:** mined, nothing applied to our server. No file of ours was edited except the `.gitignore`
entry (now `/third-party-cores/RoleplayCore/`) and the two reference lines in `AGENTS.md`.

**Verdict labels** (the vocabulary the deleted `nokrebcore-findings.md` used too): **portable data** = pure data on
tables/columns our binary loads · **needs validation** = data-only, per-row diff against our DB first ·
**needs their C++** = targets a system we do not have · **not applicable** = no reader/loader, or
actively harmful · **conflicts with our series** = the same file/function our 188-patch bot series
rewrites.

**Evidence convention.** Every *pointer*, count and quoted line is read from the clone or from our
own tree at `origin/master` (`7fd1b8105496`). Anything that is judgement rather than a read fact — a
portability verdict, a "this would help us" claim, a statement about intent — is marked
`[INFERENCE]`. The one *measured* experiment in this report is §3 (a real 3-way apply of the fork's
delta onto upstream + our series).

---

## 1. Provenance and licence

| Field | Value |
|---|---|
| Upstream | `https://github.com/KamiliaBlow/RoleplayCore` |
| Clone HEAD | `20696ad8c3bdf744bdac388e5b4afa58859d687d` — "Compile fix", 2026-09-28 09:05:39 +0900. **Refreshed 2026-09-29** by `wow_framework op=cores.pull` to `5178ce90b1` (5 commits, all upstream TrinityCore merges/scripts) — every pointer below was read at `20696ad8c3` |
| Branches | `master` (default), `origin/housing_test` = `d664edae2a00dafbbe40296510ff58bff623f17d` — "Core/Housing part 3 by @Devilskyrogx", 2026-09-28 15:25 +0900 |
| **Base** | the fork's newest upstream merge is `d13eb9edf3` (2026-09-28), and the last upstream commit it contains is **`7fd1b8105496`** — *the exact commit our `trinitycore/origin/master` is pinned at*. So `git -C RoleplayCore diff 7fd1b8105496 master` is the fork's own delta, with no upstream content mixed in. |
| Own history | 1 656 commits reachable from `master` but not from `7fd1b8105496`, oldest `d41ca65b75` (2023-03-19 "New Version RPCore") — a three-year fork that merges upstream regularly |
| Licence | **GNU GPLv2** — `COPYING` is the verbatim GPL-2.0 text, identical in kind to ours; every new source file carries the standard TrinityCore GPL header. **Exception:** the vendored Eluna engine's own 59 files are marked **GPLv3** and ship no licence file — see §5 (`[INFERENCE]` code reuse is licence-compatible with attribution, but this report stays at the insight level and copies no code) |
| Size on disk | 5.4 GB total (1.2 GB `.git`); `src/` is 52 MB — the bulk is `sql/old/` (see §2.4) |
| Client build it targets | its own sniffs are **12.1.0.69299 / 69382 / 69404** (`[INFERENCE]` from `src/server/game/Handlers/MiscHandler.cpp:1528,1561` and `src/server/game/Miscellaneous/SharedDefines.h:5874`) — the same 12.1 client generation as our live **69933**, but a *few builds older* |

`[INFERENCE]` The base alignment is the single most useful fact here: unlike `Voidspark/` (12.0.7-era,
patch-only) or the deleted `NokrebCore/` (Windows binaries), RoleplayCore is a **buildable source tree at our exact
upstream commit**, which is why §3's port experiment means something.

---

## 2. What it is — shape of the delta

### 2.1 Totals

```
$ git -C RoleplayCore diff --shortstat 7fd1b8105496 master
 513 files changed, 137632 insertions(+), 1961 deletions(-)
$ ... --name-status | awk '{print $1}' | sort | uniq -c
 260 A    252 M    1 D
```

`[INFERENCE]` The name says "roleplay", but the delta's centre of mass is **retail systems
upstream does not implement** (region-wide characters and the warband bank, communities/club finder,
Trading Post, housing, archaeology, an embedded Lua engine) plus a large self-contained **content
pack**. It is a full server fork, not a module.

### 2.2 The areas, measured (`git diff --shortstat 7fd1b8105496 master -- <path>`)

| Area | Size | What it is (`[INFERENCE]` from the paths; detail in §5-§8) |
|---|---|---|
| `src/server/game/LuaEngine` | 111 files, +31 204 | embedded **Eluna** Lua engine (plus vendored `dep/lualib`) |
| `src/server/scripts/CoreExtended` | 22 files, +24 785 | the biggest content pack (Eastern Kingdoms / Kalimdor / Pandaria script trees) |
| `sql/RoleplayCore` | 32 files, +18 217 | their DB bootstrap: `1. auth` … `5 character`, warband migrations, archaeology, customization |
| `sql/custom` | 20 files, +11 347 | Westfall + The Wandering Isle custom content |
| `src/server/scripts/DarkmoonIsland` | 15 files, +4 507 | Darkmoon Island scripts |
| `src/server/game/Entities` | 39 files, +4 715/-437 | the retail-feature hooks (bank, chromie/timerunning, perks, pet `favorite`, …) |
| `src/server/game/Server` | 41 files, +3 449/-205 | packets/opcodes/handlers for those features |
| `src/server/scripts/Custom` | 11 files, +2 561 | custom GM/script content (partly **unpublished**, see §8) |
| `src/server/game/RolePlay` | 2 files, +1 636 | their RP layer itself |
| `src/server/game/Services` | 11 files, +1 233 | club/community services, profanity blob, service dispatcher |
| `src/server/game/Archaeology` | 2 files, +647 | archaeology manager |
| `src/tools` | 10 files, +416/-10 | map/vmap/mmap extractor changes (a fix class we care about, §7) |
| `src/server/game/Hoff` / `Craft` | 2 files each, +300 / +295 | two small subsystems (identified in §4) |
| `sql/DoomCore` | 5 files, +323 | club-finder tables, professions, warlock/DH/evoker spell fixes |

### 2.3 One deleted file

`sql/custom/world/.gitignore` — the fork *tracks* its `sql/custom` content; our tree ignores that
directory as a whole. `[INFERENCE]` our updater's `$/sql/custom/world` include means their files would
be picked up verbatim if dropped in, which is exactly why §7 diffs them row by row first.

### 2.4 `sql/old/` is 96 % of the clone and is noise

4.2 GB / 20 224 tracked files of per-expansion dumps (`sql/old/{2.4.3,3.3.5a,4.3.4,6.x,…,12.x}`; the
newest directory is `12.x`, 374 MB). `[INFERENCE]` it is a historical archive of their earlier servers;
nothing in `src/` *compiles* it.

**Corrected 2026-10-01 — two claims here were wrong, and the second one matters.** (1) The
worldserver's `updates_include` **does** name `sql/old`: our own four live databases carry 28 such rows
(`$/sql/old/{6.x,7,8.x,9.x,10.x,11.x,12.x}/<db>`, all `ARCHIVED`), and `world.updates` holds 9,480
`ARCHIVED` bookkeeping rows for them. So the directory is *enumerated on every boot*;
`Updates.ArchivedRedundancy = 0` is what stops the contents being hashed.
(2) `sparse-checkout set --no-cone '!/sql/old'` — measured in a scratch clone — **empties the
worktree** (`sparse-checkout list` = `!/sql/old`, worktree `[]`, exit 0). The form that does what the
sentence means is `git -C <clone> sparse-checkout set --no-cone '/*' '!/sql/old'`.

The consequence, worth keeping in mind for our own tree (see the `Not implemented` item 0 in
`docs/build-tooling.md`): because the updater enumerates these directories, removing the files without
also removing the `updates_include` and `updates` rows turns every one of those 9,480 rows into an
orphan — one `WARN` each plus `Cleanup is disabled!` (`Updates.CleanDeadRefMaxCount` is 3).

---

## 3. Port cost, measured (the experiment)

Both sides derive from the same base commit `7fd1b8105496`, so a 3-way apply of the fork's delta is
exactly a merge. Run in a throwaway worktree (`git worktree add --detach /tmp/rpc-port origin/master`),
with the fork's delta exported by
`git -C RoleplayCore diff --binary --full-index 7fd1b8105496 master -- src cmake dep contrib` (453
files — 204 added, 249 modified; `sql/` excluded, because data does not conflict).

| Arm | Command | Result |
|---|---|---|
| **A — control** | fork delta onto clean `origin/master` | **0 conflicts** (by construction: same base) |
| **B — our real state** | our 188-patch series applied (`git apply` × 188, 0 failures), then the fork delta | **259 files added, 259 modified, 21 files / 53 hunks in conflict** |

The 21 conflicted files and their hunk counts:

| file | hunks | file | hunks |
|---|---|---|---|
| `Entities/Player/Player.cpp` | 11 | `Handlers/MiscHandler.cpp` | 6 |
| `Database/…/CharacterDatabase.cpp` | 4 | `scripts/World/npcs_special.cpp` | 4 |
| `DungeonFinding/LFGMgr.cpp` | 3 | `Server/Packets/MiscPackets.{cpp,h}` | 3 / 3 |
| `Conditions/ConditionMgr.cpp` | 2 | `Protocol/Opcodes.cpp` | 2 |
| `Server/WorldSession.h` | 2 | `Spells/SpellEffects.cpp` | 2 |
| `scripts/Commands/cs_misc.cpp` | 2 | `Accounts/RBAC.h`, `CharacterDatabase.h`, `HotfixDatabase.cpp`, `ConditionMgr.h`, `LFGMgr.h`, `Entities/Creature/Creature.cpp`, `Entities/Player/Player.h`, `Server/Packets/MiscPackets.h` (1 each), `Spells/Spell.h`, `worldserver.conf.dist` | 1 each |

**What the conflicts actually are.** Sampling them, they are *adjacent-list* conflicts — the fork and
our series both append to the same enum tail, the same packet-declaration block, the same handler
switch:

```c
// WorldSession.h, hunk 2 (ours = left, theirs = fork) - the markers below are quoted as they appear in the
// fork's own merge output, indented so no tool (or reader) mistakes them for a live conflict in this file.
    <<<<<<< ours
        class ChromieTimeSelectExpansion;
    =======
        class PerksProgramReqestPendingRewards;
        class FactionSelect;
        ...
        class ChromieTimeSelectExpansion;
    >>>>>>> theirs
```

…with **one genuine collision**: `RBAC.h`. The fork adds `RBAC_PERM_COMMAND_* = 1002 …` (`1. auth
db.sql` inserts `.barber` 1002, `.castgroup` 1003, `.castscene` 1004; `RBAC.h` carries 1002-1037 in
total) — the same reserved 1000+ block our series owns (`RBAC_PERM_COMMAND_BOTS_LOGIN = 1000` …
`…_BOTS_SPEC = 1016`). Upstream's highest id is **653**, so both forks picked "the next free block"
independently. `[INFERENCE]` a merge must renumber one side *and* its `rbac_permissions` rows.

**Reading of the measurement.** `[INFERENCE]` The *code* is close to mergeable: 452 of 473 source
changes apply cleanly, including every new subsystem in full (the 259 added files — `LuaEngine`,
`RolePlay`, `Hoff`, `Craft`, `Archaeology`, `Services`, `CoreExtended`, `DarkmoonIsland`, `lualib` —
land without a single conflict). The cost is concentrated in 21 shared files, of which `Player.cpp`
(11 hunks), `WorldSession.h` (PCH — its two hunks force a near-full rebuild, see `AGENTS.md`'s *PCH
blast radius*) and `RBAC.h` are the expensive ones. This was **not** taken as far as a compile: with
conflict markers in 21 files the build cannot be evaluated, and the experiment's purpose is the cost
number, not a merge.

### 3.1 Database prerequisites their code brings

Read out of `sql/RoleplayCore/*`; these are **schema deltas, not data** — our binary does not need the
columns, their binary does:

| DB | delta | our state |
|---|---|---|
| world | `gameobject.size`, `gameobject.visibility`, `creature.size`, `npc_vendor.OverrideGoldCost`, `item_template_addon.ScrappingLootId`, `scrapping_loot_template.ItemType` (`4.1 world db (misc column).sql`, `4. world db.sql`) | we do **not** have these columns → their C++ would fail to prepare statements against our DB |
| characters | `character_pet.favorite`, `guild.flags`, `characters.timerunningSeasonId`, `characters.flags4`, tables `character_perks_{currency,purchases,frozen,completed_milestones}` (`5 character db.sql`) | absent; `characters.chromieTimeExpansionId` already exists on our branch (upstream has it) |
| auth | `rbac_permissions` rows 1002-… and 1360+/2101+ (`1. auth db.sql`) | collides with our 1000-1016 range (§3) |
| **roleplay** (a 5th database) | `creature_extra`, `creature_template_extra`, `custom_npcs`, `server_settings` (`3. roleplay db.sql`, 4 tables) | we have no such database; the connection is `RoleplayDatabaseInfo` + `DATABASE_Roleplay = 16` |

One gap worth recording: `DBUpdater<RoleplayDatabaseConnection>::GetBaseFile()` points at
`sql/base/Roleplay_database.sql` (`src/server/database/Updater/DBUpdater.cpp`), and **that file does not
exist in the clone** (`sql/base/` holds only `auth_database.sql`, `characters_database.sql`, `dev/`) —
the roleplay database has to be created by hand from `sql/RoleplayCore/3. roleplay db.sql`
`[INFERENCE]` their bootstrap is undocumented for exactly the reason the whole `sql/RoleplayCore`
directory exists.

### 3.2 Config and build switches the fork adds

`src/server/worldserver/worldserver.conf.dist` (diff) adds: `RoleplayDatabaseInfo`,
`RoleplayDatabase.WorkerThreads`, `RoleplayDatabase.SynchThreads`, `CharacterSelect.ExtraRealms =
"auto"`, `fatigue.enabled`, `fishing_fix.enabled`, `Guild.Rename.{Enabled,Cost,Cooldown,RefundWindow}`,
`Club.StreamHistory.{MaxMessages,MaxDays}` and the `ELUNA` block. `cmake` gains `option(ELUNA …)` (on by
default) and `option(DISABLE_DRESSNPCS_CORESOUNDS …)`; `dep/CMakeLists.txt` adds `lualib` when `ELUNA`.

---

## 4. Custom subsystems and the extra `roleplay` database

All pointers below are relative to `third-party-cores/RoleplayCore/` (the clone's old root-relative
name `RoleplayCore/`) unless prefixed `our:` (= our tree at `origin/master`).

| Subsystem | Size | Entry point | Needs first | Verdict |
|---|---|---|---|---|
| `roleplay` DB (5th database) | `3. roleplay db.sql` + `RoleplayDatabase.{h,cpp}` (114 LOC) | `World.cpp:1411 sRoleplay->LoadAllTables()` | new pool member across 8 database files + a hand-created schema | **needs their C++** |
| RolePlay — dress-NPC / `.customnpc` world editing | `RolePlay.{cpp,h}` (1 636) | `cs_customnpc.cpp`, `ObjectMgr.cpp:2419`, `Creature.cpp:1294` | roleplay DB, `creature_template_outfits(_customizations)`, 4 stock-table columns | **needs their C++**; its data **not applicable** as-is |
| `CreatureOutfit` | 123 | `ObjectMgr::LoadCreatureOutfits()` (:9060) | `creature_template_outfits` | bundled with RolePlay |
| `Hoff` | 300 | `scripts/Spells/spell_warlock.cpp:2773` | nothing (pure helpers) | drop-able dependency of their warlock rewrite |
| `Craft` (craft orders / modified crafting) | 295 | `Spell::EffectCraftItem`, wired for effect **288** | DB2 `crafting_data` + 14 hotfix tables + 2 `item_instance_modifiers` columns | **needs their C++** |
| `TransmogMgr` fix | +17/-4 | `TransmogMgr::GetDefaultItemModifiedAppearance` | nothing | **portable C++** (17 lines; our patch 0164 also touches this file) |
| Club stream history + club services | +850 (new `ClubStreamHistoryMgr.cpp` 574) | `ClubService::HandleCreateMessage`, `WorldserverServiceDispatcher.cpp:41` | 4 characters tables (absent in `our:sql/base/characters_database.sql`) | **portable C++** + **portable data** |
| Profanity blob server | ~470 (`ProfanityBlobServer.cpp` 247, `ProfanityFilterDefaults.h` 483) | `ResourcesService::HandleGetContentHandle` | one conf key; the protobuf `profanity_filter_config.pb.*` **already exists in our tree** | **portable C++**, no DB |

**The `roleplay` database** holds four tables — `creature_extra` (per-spawn scale/display/gender/
phaseMask/swim/gravity/fly), `creature_template_extra`, `custom_npcs` (string key → creature entry) and
`server_settings` (the static-time scripts' `static_hour`/`static_minute`/`time_freezed`) — read by 10
prepared statements (`RoleplayDatabase.cpp:27-42`) through `DATABASE_Roleplay = 16`
(`DatabaseLoader.h:53`) and the new `RoleplayDatabaseInfo` DSN. Two holes make it manual even in the
fork: `DBUpdater<RoleplayDatabaseConnection>::GetBaseFile()` names `sql/base/Roleplay_database.sql`,
which **does not exist**, and `Updates.EnableDatabases = 15` leaves bit 16 off, so the roleplay updater
never runs. `[INFERENCE]` a port must create the schema by hand from `3. roleplay db.sql`.
`creature_template_extra.disabled` is dead data even there — `GetCreatureTemplateExtraData` /
`SetCreatureTemplateExtraDisabledFlag` have no callers, and our `DisableMgr` has no
`DISABLE_TYPE_CREATURE`.

**RolePlay** is the fork's own feature and the reason it adds all four columns: a GM builds a creature
from their own character (`.customnpc add <key>`), edits race/gender/display/subname/guild/scale, equips
slots, and every edit is written straight into the **world** DB and re-pushed as a creature query
packet. It has **no packets of its own** `[INFERENCE]` (it reuses `SMSG_QUERY_CREATURE_RESPONSE`); what
is client-coupled is the outfit encoding — a "fake" display id above `0x30D40` and
`CreatureOutfit::IsFake`. Its world writes `REPLACE INTO creature_template`,
`creature_template_model`, `creature_equip_template`, `creature_template_outfits`,
`creature_template_addon` (`WorldDatabase.cpp:95-124`), and two of its `INSERT`s
(`WORLD_INS_CREATURE`, `WORLD_INS_GAMEOBJECT`) carry the new `size`/`visibility` columns — i.e. the
fork's own prepared statements **cannot** run against our schema, so the data side is inert for us.

**Config keys** (27 added to `worldserver.conf.dist`; the ones that matter):

| Key | Default | Reader | Note |
|---|---|---|---|
| `CharacterSelect.ExtraRealms` | `"auto"` | `World.cpp:1338,3679-3722`, `CharacterDatabase.cpp` (`BuildCharacterEnumQuery`, `QualifyTables`) | the region-wide characters model; the region-wide `CharacterDatabase.{h,cpp}` rework is our 29-patch conflict zone → **not applicable** for a single-realm stack |
| `RoleplayDatabase*` (3 keys) | — | `Main.cpp:654` | see above |
| `fatigue.enabled` | `0` | `Player.cpp:715,814` (per-player tick) | **the patch is malformed**: the `if` is injected before the first `case FATIGUE_TIMER:` label (`Player.cpp:713-717`), so it guards one label only |
| `fishing_fix.enabled` | `0` | `Player.cpp:5629` | `Player.cpp` is touched by 12 of our patches → **conflicts with our series** |
| `Guild.Rename.{Enabled,Cost,Cooldown,RefundWindow}` | `1`, 100 g, `0`, 7 d | `GuildRenameMgr.cpp:43-46` | self-contained; neither our series nor upstream touches `Guilds/`, `Clubs/`, `Services/` (0 patches) |
| `Club.StreamHistory.{MaxMessages,MaxDays}` | `100`, `30` | `ClubStreamHistoryMgr.cpp:61,82` | guild-chat scrollback the client asks for via `GetStreamHistory` |
| `ProfanityFilter.ServeURL` | `""` (off) | `ProfanityBlobServer.cpp:35` | serve the client's word filter from our own HTTP listener |
| `Roleplay.CustomNpc.{OutfitIdStart,CreatureTemplateIdStart}` | `200001`, `400000` | `RolePlay.cpp:744`, `ObjectMgr.cpp:2416` | bundled with RolePlay |
| `SoloLFG.Enable` | `0` | `LFGScripts.cpp:54` | allows a groupless LFG queue; our LFG is heavily patched → **needs validation** |
| `Eluna.*` (10 keys) | — | `ElunaConfig.cpp:53-63` | §5 |

**The `rbac_permissions` ids are a real collision.** `sql/RoleplayCore/1. auth db.sql` inserts 1002
(`.barber`), 1003 (`.castgroup`), 1004 (`.castscene`), 1005-1007 (`.typing *`), 1008-1021 (`.disp *`),
1360-1398 (`.customnpc set *`, `.gobject set scale`), 1589, 2101-2112 and 3004 — the **same 1000+ block
our series owns 1000-1016** (§3), and the fork's rows would silently re-point 14 of our bot
permissions. A port must renumber the fork's 1002-1021 to a free block (e.g. 1100+) and re-link
`rbac_linked_permissions`. Its non-1000 ids (1360+, 2101+, 3004) are free. `.chromietime` in its
`cs_misc.cpp` is a **duplicate of our own, further-along Chromie Time work** (our RBAC 1012/1013,
patches 0065-0095) and its `Other/chromie_time.sql` conditions (type 60) presume its own
`CONDITION_CHROMIE_TIME` — do not port.

**What it does not have:** `sql/base/*` and `sql/create/*` are byte-identical to upstream (the delta is
additions under `sql/DoomCore`, `sql/RoleplayCore`, `sql/custom` only), and there is no `updates_include`
machinery change — the fork's own SQL is split between auto-applied `sql/updates/{auth,characters,
hotfixes,world}/master/*.sql` (5/2/1/42 files) and the manual dumps above.

---

## 5. Eluna — the embedded Lua engine

| Fact | Value | Evidence |
|---|---|---|
| What it is | **upstream Eluna** (`ElunaLuaEngine/Eluna`), vendored as plain files and locally patched; the fork tracks Eluna's **`tc-retail`** branch (`Core/Eluna - 4008d28bc2f620221b36b8abda8fd73392a9d936`, 2025-09-10) | 59 vendored files carry the Eluna header (`LuaEngine.h:2-3`); fork history for `LuaEngine/` starts 2023-03-19 and is 83 commits |
| **Licence** | the 59 engine files are marked **GPLv3** and point at a `DOCS/LICENSE.md` that **is not shipped**; the fork's own `COPYING` is **GPLv2** (ours) | `find src/server/game/LuaEngine -iname "*licen*"` → only `extensions/StackTracePlus/LICENSE` |
| Lua itself | **not vendored** — `dep/lualib` holds 4 CMake files (24 KB) that `FetchContent` the interpreter at configure time: lua 5.1.5/5.2.4/5.3.6/5.4.4 (MIT, SHA256-pinned) or LuaJIT tag `a91d0d9d3b` (MIT). Default `LUA_VERSION=lua52` | `dep/lualib/lua/CMakeLists.txt:34-55`, `dep/lualib/CMakeLists.txt:1` |
| Size | 111 files / +31 204 diff lines; **62 sources / 26 420 LOC** — engine core 5 861, hooks 2 939, Lua bindings 17 620 (`PlayerMethods.h` 4 227, `GlobalMethods.h` 3 368) | `wc -l` |
| Hook surface (the port contract) | **201 `#ifdef ELUNA` blocks in 32 non-engine core files**, 72 `ScriptMgr` call-throughs (+537 lines in `ScriptMgr.cpp`), 146 `Eluna::OnXxx` entry points, **188 registerable Lua events** (Player 54, Creature 36, Server 35, GameObject 14, Guild 11, …) | counts in the audit; complete `file:line` list in the raw draft |
| Scripts | `lua_scripts/` (relative to the binary), recursive load, `.ext` before `.lua`, per-`(mapId,instanceId)` VM plus one global VM, `Eluna.OnlyOnMaps` filter | `ElunaLoader.cpp:46-52,408-434`, `ElunaMgr.h:20-50`, `Map.cpp:151-157` |
| DB | **none** — no Eluna table anywhere in either tree | `git diff --name-status … -- sql/ \| grep -i eluna` → empty |
| Config | 12 `Eluna.*` keys (`Enabled`/`TraceBack`/`ScriptReloader`/`ReloadCommand`/`UseUnsafeMethods`/`UseDeprecatedMethods`/`OnlyOnMaps`/`ScriptPath`/`RequirePaths`/`RequireCPaths`/`ReloadSecurityLevel`); `.reload eluna` is implemented *inside* Eluna, not as a core command | `ElunaConfig.cpp:31-45`, `worldserver.conf.dist:4484-4566` |

**The port is mostly mechanical but not small.** Build wiring is 4 CMake edits (`option(ELUNA)` on by
default, `-DELUNA`, link `lualib`, copy `extensions/`) — and, usefully, **no source-list change is
needed**: `CollectAndAddSourceFiles(game …)` globs `LuaEngine/**.cpp` automatically
(`cmake/macros/AutoCollect.cmake:22-55`). `LuaEngine/CMakeLists.txt` is dead in the fork tree (nothing
`add_subdirectory`s it), and `LuaEngine/{docs,.github,ElunaDoc}` (852 KB of the 1.8 MB dir) is inert —
`extensions/` is loaded at runtime, so it must come along. Two caveats for our Docker build:
`FetchContent` needs **network at configure time** (or a pre-seeded tarball), and `-DTRINITY` in the
fork's `showoptions.cmake` is vestigial — the real guards are `ELUNA_TRINITY`/`TRINITY_PLATFORM`, and
`ELUNA_TRINITY` is never defined by any build file, so `Eluna.ScriptReloader` is compiled **out**
(which is why the conf text says "IT WILL NEVER WORK").

**Only three API extensions are actually new relative to our `origin/master`**: the two gossip hooks
(`ScriptMgr::OnGossipSelect`/`OnGossipSelectCode`, absent upstream — `git show
origin/master:.../ScriptMgr.h | grep -c OnGossipSelect` = **0**, the fork's has 12 references),
`InstanceScript::Load`/`GetSaveData` made virtual (for `ElunaInstanceAI`), `ObjectGuid::GetTypeId(HighGuid)`
and `DB2Store::SetEntry`. Everything else Eluna calls is stock upstream API (all 13 `sXxxStore`
globals and the 4 DB pools verified present).

**Overlap with our series: low where it matters.** `ScriptMgr.{h,cpp}` — the 72-hook surface — is
**not touched by any of our 188 patches** (`grep -l '^+++ b/src/server/game/Scripting/'
local_sql_fixes/cpp/patches/*.patch` → 0 files — a *record* of that measurement, not a command to re-run:
the series was retired 2026-09-30 in favour of `local_sql_fixes/cpp/bots.bundle`), and it does not appear in the measured conflict set
(§3). The ten files that overlap are the usual hot ones (`worldserver.conf.dist`, `Player.cpp`,
`MiscHandler.cpp`, `Unit.cpp`, `WorldSession.cpp`, `World.cpp`, `Creature.cpp`, `ChatHandler.cpp`,
`GroupHandler.cpp`, `SpellEffects.cpp`).

**Verdict: needs their C++ (an engine import), 31k added lines, with a real licence question.** It buys
no-rebuild scripting of RP, quests, creatures, instances and chat — the one thing our current tree has
no substitute for. `[INFERENCE]` it is *technically* the least risky large port in this fork, because
it was compiled against exactly our upstream commit, needs no SQL and leaves `ScriptMgr` untouched by
our series; the cost is the vendored engine, a configure-time download, and resolving GPLv3-in-a-GPLv2-tree
before shipping binaries.

---

## 6. Retail protocol systems, and the housing branch

| System | Fork delta | Verdict | Value to us | Port cost |
|---|---|---|---|---|
| Opcode table | **101 lines re-pointed, zero new opcode IDs** (`Opcodes.h` unchanged; 53 `CMSG` stubs become handlers, 48 `SMSG` flip `UNHANDLED`→`NEVER`) | **conflicts with our series** (3 lines) | — | trivial |
| Region-wide characters (`CharacterSelect.ExtraRealms`) | ~600 lines / 4 files + an auth table | **needs their C++** | **none for bots** (see below) | medium-high, pays off only multi-realm |
| Warband bank (account bank) | storage layer + 4 CRUD opcodes + tab settings, 8 files | **needs their C++** (DDL alone inert) | **yes** — public `Player` API a bot can use with no packets | high |
| Warband groups (char-select) | packet + handler + 6 statements | **needs their C++** | none (char-select only) | medium |
| ClubFinder / guild rename / club chat history | ~3.5k + 450 + 770 lines, 7 tables | **needs their C++**; DDL is **portable data** | partial | high |
| PerksProgram (Trading Post) | ~1 100 lines / 7 files + 13 DB2 stores + 11 tables | **needs their C++** | partial (read API) | high; **no Tender-earning path exists** |
| **Craft orders** | **not implemented by the fork** — all 11 `CMSG_CRAFTING_ORDER_*` are still `Handle_NULL` | **not applicable** | — | **0** |
| Profession crafting (`SPELL_EFFECT_CRAFT_ITEM` = 288) | ~700 lines + 7 stores + 2 columns | **needs their C++** | indirect (spell-driven) | high |
| AdvFly / skyriding | engine is **already ours**; the fork adds drive/impulse + `DriveCapability` DB2 + a 709-line script | **needs their C++** | yes (public `Unit`/`Player` API; ACKs never awaited) | medium, **no collisions** |
| `origin/housing_test` | 101 `src/` files, +42 446 (106 files with SQL), 95 new DB2 stores, 4 SQL files, 9 config keys | **needs their C++** + a hand merge (18 files) | partial | high, but **our tree is already scaffolded upstream** |

**The opcode delta adds nothing to the enum** — the fork re-points existing table lines only
(`Opcodes.h` byte-identical; `Opcodes.cpp` +101/-101). New packet files: `ClubFinderPackets`
(+678), `PerksProgramPackets` (+449), `ArchaeologyPackets` (+73).

**The overlap with our series is two-way and worse in the reverse direction.** Forwards (§3): our
series then the fork → 21 conflicted files. Reversed — the fork's 43 touched files laid over a clean
`7fd1b8105496` and our series applied with `git apply --reject` — gives **27 files with rejected
hunks, all 27 of them fork-modified**, against a control run of **188/188 patches clean** (note: the
series is **188** patch files `0001`–`0188`, not the 183 `AGENTS.md` still says). The biggest source
is our **patch 0065 (Chromie Time)** — both projects implemented Chromie Time independently, so
`Player.cpp`, `MiscHandler.cpp`, `MiscPackets.*`, `LFGMgr.*`, `DB2*`, `ConditionMgr.*`, `Spell*`,
`creature`, `cs_misc`, `npcs_special` all collide there.

The one collision that would **not compile**: patch 0001 inserts `WorldSession::HandleBotPlayerLogin`
after `HandleLoadScreenOpcode`, anchored on the literal `// TODO: Do something with this packet`
body — which the fork replaced with real code — **and** the fork widened the holder
(`LoginQueryHolder(uint32 accountId, uint32 battlenetAccountId, ObjectGuid guid)` vs our 2-argument
call). Any port that takes the fork's `CharacterHandler.cpp` must re-express patch 0001.

**Region-wide characters are inert for bots by construction.** `ExtraRealms="auto"` registers each
realm's schema in `auth.realm_character_schemas` at startup (`World.cpp:1336-1340`), merges sibling
schemas' characters into the character list, and redirects world entry across realms with
`SendConnectToHomeRealm` (`CharacterHandler.cpp:1645`) — i.e. it needs a **real client reconnect**.
Our bot login (`HandleBotPlayerLogin`) builds its `LoginQueryHolder` against the local characters
schema and jumps into `HandlePlayerLogin`, so it never sends `CMSG_CHAR_ENUM` and never reaches
`IsLegitCharacterForAccount`. Also note `MigrateAccountBankItems()` is called from
`HandleContinuePlayerLogin` (`CharacterHandler.cpp:1670`) — a path bots bypass, so a warband-bank port
that wants bots to see it must add the call to the bot login path too.

**Warband bank is the one system here with a clean bot story**: upstream already ships the
scaffolding (`BankType::Account`, `ACCOUNT_BANK_SLOT_BAG_START/END` = 100..105,
`UF::ActivePlayerData::AccountBankTabSettings`, `UNIT_NPC_FLAG_ACCOUNT_BANKER`, the tab-bag items,
`BankTab.db2` with 5 `BankType=2` rows — and our 69933 extraction has the data), and the fork adds the
storage layer (`auth.account_bank_item`, `auth.account_bank_coinage`,
`auth.account_bank_tab_settings` + real rows in each realm's `characters.item_instance*`), the
tab-settings/buy handlers upstream rejects, and account-bank persistence on `Player::LoadFromDB`/
`SaveToDB`. Every invariant-bearing operation is public `Player` API
(`CanAccountBankItem`, `ModifyAccountBankCoinage`, …), so a `.bots` command could drive it with **no
packets at all**; the 4 new opcodes themselves are unreachable for a socket-less bot. Caution from the
audit: the fork's own warband migrations **partly undo each other**
(`2026_09_11_00_per-account group ids` → `2026_09_26_01_groups account-scoped pk` is a revert-with-merge),
its fresh-install `1. auth db.sql` declares `PRIMARY KEY (accountId, realmId, id)` on a table with **no
`realmId` column**, and one migration points at a `sql/updates/auth/master/2026_09_26_00_auth.sql` that
**does not exist**. Do not copy that DDL blind.

**PerksProgram is a shop against a frozen balance**: `ModifyPerksCurrency` is called only negatively on
purchase and positively on refund, `perks_activity_threshold.CurrencyAmount` is loaded and never read,
and the monthly rotation never refreshes (`SendPerksProgramVendorUpdate` has no caller). Its world rows
are also hard-coded to March 2026 windows (`1772377200`–`1775055600`, `4. world db.sql:114-119`) —
already expired.

**AdvFly is mostly already ours** (`MovementInfo.h` byte-identical, `FlightCapability.db2` store, the 14
`SMSG_MOVE_SET_ADV_FLYING_*` opcodes and the 8 aura handlers all present at our pin). What the fork
adds is the `DriveCapability` DB2 layer, `Unit::SetDriveCapabilityID`/`SendAddImpulse`,
`Player::AddMoveImpulse`/`UpdateDynamicFlight` and a 709-line skyriding script
(`scripts/Custom/spell_dragonriding.cpp`) — ~270 lines of engine plus that script, in files our series
shares only at file level (insertions land in different regions), and **no `UpdateFields` delta at all**,
so no clash with our patch 0073.

**Craft orders do not exist in the fork** (all 11 `CMSG_CRAFTING_ORDER_*` still `STATUS_UNHANDLED`, all
`SMSG_CRAFTING_ORDER_*` too) — one of the most useful negatives in this audit. What it does have is
order-less profession crafting (`Craft/Crafting.*`, 295 lines) hung off spell effect 288, which our tree
maps to `Spell::EffectNULL` (`our:SpellEffects.cpp:380`). Its `hotfixes_craft.sql` is **DDL with zero
INSERTs** and would *drop and recreate* `crafting_quality` with a **narrower** column set than the
fork's own loader expects — a hazard, not a data gift.

**The housing branch is the fork's biggest single feature and is not self-contained.** 3 housing commits
plus a re-sync merge onto fork master; applying its `src/` delta to **our** pinned commit rejects
**18 files / 38 hunks**, every one of them a file the fork's own master had already modified (the housing
hunks carry fork-master context, e.g. `CMSG_GET_ACCOUNT_CHARACTER_LIST`). Semantically it references no
fork-only subsystem. Two things make it genuinely useful as a reference even so: **our tree is already
scaffolded by upstream** (`HighGuid::Housing = 55`, `MAP_HOUSE_INTERIOR`/neighborhood scaffolding types,
housing spell-effect slots, `HousingHandler`/`HousingPackets` stubs, **179** `HOUSING`/`NEIGHBORHOOD`
opcode names already in `our:Opcodes.h`), and **all 95 DB2 stores the branch adds exist in our 69933 extraction with
layouts already generated in our `DB2Metadata.h`** (the branch's metadata delta is 22 signedness flips).
What it still needs: 18 character tables, 56 hotfix tables (empty), map 2735/2736 spawn payload
(2 811 creature + 1 065 gameobject rows), 9 `Housing.*` config keys, and 4 scripts that are not
standalone.

---

## 7. Custom scripts and content SQL

**Delivery model — the first thing that gates everything else.** The fork's SQL is *not* in the update
tree: `git diff 7fd1b8105496 master -- sql/updates/ sql/base sql/create` is **empty** (50 files both
sides — our own `sql/updates` has 63 files, the extra 13 are ours from the bot series). Everything the
fork adds lives in `sql/RoleplayCore`, `sql/DoomCore` and `sql/custom/world` — paths the upstream
`DBUpdater` never reads — so **all of it is a manual load**, and its `sql/custom/{auth,characters,
hotfixes}/.gitignore` still hides `*.sql` (the `sql/custom/world` one was deleted by the fork). Script
modules need **no build-system change**: the loader list is a CMake glob
(`cmake/macros/ConfigureScripts.cmake:45`), so `Add<Dir>Scripts()` is picked up automatically.

### 7.1 The script modules

| Module | Size | What it implements | Verdict |
|---|---|---|---|
| `scripts/DarkmoonIsland/` (new) | 15 files, ~4.5k lines, 12 registered | Darkmoon Faire minigames: Cannon, Tonk, Whack-a-Gnoll, Shooting Gallery, Ring Toss, Firebird's Challenge, Dance Battle (scene 2709), Blight Board, Rabbit world boss, island ambience/costume/frog fixes | **needs their C++**: one fork-only API (`Unit::RemoveAllAreaObjects()`, 0 hits in our tree) used by `DarkmoonBlightBoard.cpp`; everything else is upstream API. 2 of its files are dead (`DarkmoonETC.cpp` is 0 bytes; `DarkmoonMountRace.cpp` is compiled but **never registered**; `DarkmoonRollerCoaster.cpp`'s registration body is empty) |
| `scripts/CoreExtended/` (new) | 22 files, ~24.7k lines, 168 registrations | Re-authored zones: Elwynn (Hogger), Tirisfal, Duskwood (Stalvan 26674), Gilneas ch.1-3 (mostly commented out), Westfall revamp (AT + NPC + Quest), Azuremyst (Inoculating Crystal), a **full custom The Wandering Isle** (≈87 hooks) | **needs their C++**; no new core API, but see §7.3 — whole zones have **no DB rows anywhere in their SQL** |
| `scripts/Custom/` (dir exists upstream) | `spell_dragonriding.cpp` 709, `free_share_scripts.cpp` 586, toys 215, `npc_perks_program_vendor.cpp` 93, `RolePlayFunction/{Display,Effect}` | skyriding spells, GM/RP command packs (`.typing`, `.barber`, `.display…`, `.effect…`), Trading Post vendor | **needs their C++** (PerksProgramMgr/RolePlay), *except* the display/effect command packs, which only need their RBAC ids |
| Stock script edits | 14 `Spells/spell_*.cpp`, +14.3k lines (dh 3 647, warlock 2 904, monk 2 153, hunter 1 222) | the implementations behind their `spell_script_names` bindings | **no file overlap with our series** → cherry-pickable per file, but only with the matching bindings; `World/npcs_special.cpp`, `Commands/cs_misc.cpp` and `Commands/cs_script_loader.cpp` **are** in our patch set |

### 7.2 The unpublished gap (what a reader of this fork cannot get)

* `.gitignore` hides `src/server/scripts/Custom/{cs_custom.cpp,custom_commandscrip.cpp,private_work.cpp}`
  and **none of the three exists in the clone**; nothing published references them (the only hit is a
  commented `//void AddSC_PrivateWork();`), so no published symbol fails to link.
* What *is* missing is content their own SQL binds: of **457 distinct script names bound by their SQL**,
  445 are defined in their `src/`, **12 are defined nowhere** (`spell_af_swap_power_impulse`,
  `spell_dh_collapsing_star_passive`, `spell_dh_fiery_brand_dot`, `spell_dh_hungering_slash_passive`,
  `spell_dh_metamorphosis_immunity`, `spell_dh_void_metamorphosis_passive`, `spell_dru_twin_moons_effect`,
  `spell_shaman_generic_summon_elemental`, `spell_warl_conflagrate_aura`, `spell_warl_eye_laser`,
  `spell_warlock_drain_life`, `spell_warr_enrage_aura`). Conversely **410 of the 457 do not exist in our
  tree at all**, so importing those rows alone is just `ScriptName not found` noise.
* `CoreExtended`'s **Tirisfal, Duskwood and Gilneas** content is registered but has **no DB rows in any
  file under their `sql/`** — dead on any clean install and unrecoverable from the public fork.
* ~10 `rbac_permissions` rows in `1. auth db.sql` (1362, 2004/2005, 3000-3007) have symbols only in
  `RBAC.h` and are checked by no tracked command.

### 7.3 Content SQL — verdicts

| File | Verdict | Why |
|---|---|---|
| `Other/another commits.sql` (21 `spell_script_names` + 26 `spell_proc`) | **portable data** | **18 of 21** names exist in our core; row-diff the 3 unknown ones |
| `Other/spells_aquadeus_fix.sql` (7 bindings + 12 procs) | **portable data** | **7/7** names exist in our core |
| `sql/custom/world/**/Westfall_Waypoints.sql` | **portable data** | new `waypoint_path` rows only |
| `sql/custom/world/**/Westfall_*.sql` (7 files, 175 KB) | **needs validation** | spawn `@CGUID` 900000-901003 is **free in our TDB** (verified: 0 occupied), but every `creature_template`/`npc_text`/`creature_text`/loot row that already exists is replaced by an older snapshot; 16 `creature_text` groups are deleted then re-added |
| `sql/custom/world/Pandaria/TheWanderingIsle/*` (11 files, 640 KB) | **needs their C++** + **needs validation** | script-name-driven; 4 `quest_template_addon` rows (26297/26322/29422/29782) exist in our TDB and would be replaced; 2 files **fail on our schema** (`creature.size`) |
| `DarkmoonFaire_patch.sql` | **needs validation** | our TDB **already spawns all 16 Darkmoon creatures** (~1 spawn each) with `ScriptName=''`; the patch adds the bindings we lack — but its **5 full-row `REPLACE creature_template`** statements overwrite newer TDB rows (e.g. `15303` subname → NULL) and 4 `npc_text` rows are overwritten |
| `1. auth db.sql` | **needs their C++** | 8 new auth tables + 40 RBAC rows; **perms 1002-1004 already exist in our auth DB** (max id 1016) and the 1000-block collides with our bot range (§4) |
| `2. hotfixes db.sql` (59 `CREATE TABLE`) | **not applicable** | **none of the 59 names exists** in our hotfixes DB (484 tables) nor in our base schema; the 42 `DROP`s are no-ops for us |
| `2.1 hotfixes db spell changes.sql` | **needs their C++** | arity error against our schema (below) |
| `3. roleplay db.sql` | **not applicable** | no reader, no connection, no base file (§4) |
| `4. world db.sql`, `4.1`, `4.2` | **needs their C++** | 4.1's five columns are what their `ObjectMgr`/`WorldDatabase`/`ItemTemplate` select; 4.2's item/NPC scripts are theirs |
| `5 character db.sql` | **conflicts with our series** | its `chromieTimeExpansionId` ALTER duplicates one our own series already ships (`sql/updates/characters/master/2026_09_26_00_characters.sql`); the rest (`favorite`, `guild.flags`, `timerunningSeasonId`, `flags4`, `character_perks_*`) belongs to their C++ |
| `Other/chromie_time.sql` | **conflicts with our series — do not import** | it duplicates the very rows our `local_sql_fixes/world/2026_09_26_00_world_chromie_time.sql` ships, and its own header says *"ConditionType 60 = CONDITION_CHROMIE_TIME"* while its own `ConditionMgr.h:122-123` defines **60 = `CONDITION_GROUP_STATUS`** and **61 = `CONDITION_CHROMIE_TIME`** (our series adds 61; our local file uses 61). Self-inconsistent |
| `Other/Agatho/arch_*` (7 files) | **needs their C++** | the three `archaeology_*` world tables and 8 `research_*` hotfix tables do not exist in our core or schema |
| `RoleplayPatches/Customization/*` (3 files, 637 KB) | **needs validation / needs their C++** | `TRUNCATE` + 2 858 `chr_customization_choice` rows; **2 628 of them set `ChrCustomizationReqID = 141`** while the client's own row for id 11 has 12 → they rewrite client records with a custom requirement; the `hotfix_data` hash has **0 rows** in our 21 985-row table |
| `DoomCore/*` | **needs their C++** | club-finder/club-history tables (absent in ours) and 40 warlock/DH/evoker bindings, of which 5 DH names do exist in our core (**needs validation**) |
| `Other/2026_02_22_00_*profession*` | **needs validation** | they are a **policy change / data migration** (auto-learn profession headers, backfill `character_spell`), not a fix |
| `sql/old/**` | **not applicable** | superseded upstream archives, newest 26021 vs our TDB 26091 (§2.4) |

### 7.4 Hard blockers, verified against our live schema

* **10 statements fail outright with MySQL error 1136 (column-count mismatch)**: 8 are
  `REPLACE INTO areatrigger_create_properties` in `4. world db.sql` supplying **25/26/27 values** against
  our **34 columns** (verified: `information_schema` = 34), 1 more in `DarkmoonFaire_patch.sql`, and
  `2.1`'s `REPLACE spell_misc` (34 values vs our **35** columns).
* **2 files insert into `creature.size`**, a column we do not have (verified: 0 such columns) and which
  their own `ObjectMgr.cpp` reads as `fields[27]`.
* **Full-row `REPLACE creature_template` clobbers**: `4. world db.sql` has **12** such statements
  (entries 29264, 55659, 59262, 59271, 60849, 63508, 73967, 76168, 82521, 98035, 102199, 103673 — all 12
  verified present in our live world DB, e.g. `55659 Wild Imp`, `63508 Xuen`) and `DarkmoonFaire_patch.sql`
  has **5** more. Every one overwrites a newer TDB row with an older snapshot.
* **34 spell ids are already bound to a different script name** in our `spell_script_names` (unique key
  `(spell_id, ScriptName)`), so a `REPLACE` **adds a second binding** rather than replacing one
  (e.g. our `603 spell_warl_doom` vs their `spell_warlock_doom`).

---

## 8. Behaviour fixes on stock systems

Method: of the 1 656 commits in `7fd1b8105496..master`, **901 are the fork's upstream-sync merges**
(already in our pin) and 755 are fork work; 30 of those are SQL content and 122 touch only fork-only
directories. The rest were read hunk-by-hunk on both sides. Rows marked **[v]** were re-verified from
our own tree while writing this report, because they are the ones worth acting on; rows marked
**[audit]** come from the audit's reads.

### 8.1 Portable fixes (repair stock behaviour; ~1-3 hunks each)

| # | What is wrong upstream | Change | Cost |
|---|---|---|---|
| 1 **[v]** | **`GetRedirectedContentTuningId` tests the wrong operand.** `DB2Stores.cpp:2193-2198` (ours): `flag = RedirectEnum % 32; if (flag & redirectFlag[block])` — i.e. it treats the *bit index* as a *mask*. The fork: `if (redirectFlag[block] & (1u << flag))`. **Re-measured 2026-10-02 (item 237): it is not a pure gain.** (a) *Reachability:* `block >= redirectFlag.size()` and the player's `ConditionalFlags` is a **one-word** vector (only `Player::SetChromieTimeConditionalFlags` writes it, index 0), so all 834 rows at `RedirectEnum >= 32` are skipped by **both** tests; the reachable sets are 638 rows firing only under the fix (`RedirectEnum == 0`) vs 835 firing only under the bug (odd indices), overlap 0 — not 875 vs 657. (b) *It changes shipped behaviour:* bit 0 is the timeline flag (all 129 rows targeting a Chromie-Time expansion tuning, `UIChromieTimeExpansionInfo` 1700-1705/2570, are `RedirectEnum == 0`), and patch 0073's measured fixture (entry 701, tuning 18, `flags[0] = 1`) resolves `3011`/band 10..90 today and `1796`/band 10..81 after — the A/B must re-run `.bots scaling <bot> 701` (roadmap item 237). | 1 line | 1 hunk |
| 2 **[v]** | **A -100 % cast-time modifier becomes a 500 ms cast**: `SpellInfo.cpp:4015` adds the ranged-slot penalty after modifiers. The fork prepends `castTime > 0 &&`. | 1 line | 1 hunk |
| 3 **[v]** | **Allied races never learn flight-master nodes**: `PlayerTaxi.cpp:50-70`/`:79-99` switch on the 7 original races per side with **no `default:`**. The fork adds the 8 alliance and 8 horde allied races (`RACE_VOID_ELF … RACE_HARANIR_*`) to the same node sets. | 16 `case` labels × 2 | 2 hunks |
| 4 **[v]** | **Stealth removal leaves Vanish up**: `SpellAuras.cpp` (ours, no `115191` anywhere) only removes 1784 when 1784 is removed. Fork: `if (GetId() == 1784 \|\| GetId() == 115191)`. | 1 line | 1 hunk |
| 5 **[audit]** | `AreaTrigger::HandleUnitEnter/Exit` deref `GetTemplate()` without a null check (crash on a missing template row). | guard | 2 hunks |
| 6 **[audit]** | `AreaTrigger` exit path has no re-entrancy guard after `UndoActions` can despawn/teleport (the enter path already has one). | guard | 1 hunk |
| 7 **[audit]** | `Quest::XPValue` (`QuestDef.cpp:443`) uses the **unredirected** ContentTuning row, so `QuestXpMultiplier` is wrong inside a Timewalking/Chromie timeline — pairs with #1. | resolve first | 1 hunk |
| 8 **[audit]** | **OOB write for a neutral pandaren** in outdoor PvP: `m_players` is `GuidSet[2]`, `GetTeamId()` can be `TEAM_NEUTRAL = 2` (`OutdoorPvP.cpp:66,74,177`); the same class repeats in `Battlefield.cpp` at ~12 sites. | early return on neutral | 3 + ~12 hunks |
| 9 **[audit]** | `Guild::Validate` (`Guild.cpp:2680`) derefs a null `RankInfo*` — exactly the rank-gap case the loop exists to detect. | `if (!rankInfo) continue;` | 1 hunk |
| 10 **[audit]** | Per-spec transmog touches **spec slots 1-4 only**, while `MAX_SPECIALIZATIONS = 5`: a 5th-spec character keeps a stale appearance beating `ALL_SPECS` (`TransmogrificationHandler.cpp`, 9 sites). | add the `SPEC_5` pair | ~6 hunks |
| 11-15 **[audit]** | Dead/unimplemented aura handlers that the core already has helpers for: **355** `MOD_CASTING_SPEED` → `HandleModCastingSpeed`; **317** `MOD_SPELL_POWER_PCT`; **363** `MOD_NEXT_SPELL`; `AFLAG_SCALABLE` for `SPELL_ATTR8_MASTERY_AFFECTS_POINTS` (client renders unscaled mastery); `Vehicle::InstallAccessory`'s `ASSERT(accessory)` → log+return. | 1 hunk each | 5 files |
| 16-20 **[audit]** | Smaller stock repairs: `ConversationData::Flags` never written; negative spline velocity never clamped (`std::min` cannot clamp a negative — `MoveSplineInit.cpp:156`); localized **female** creature names never resolved (`Creature.cpp`; `CreatureLocale::NameAlt`/`FemaleName` are already loaded in our `ObjectMgr`); `$gMale:Female;` tokens never substituted (no handler anywhere in our `src/`, while `creature_text` uses them); `HandleStoreTeleportReturnPoint` derefs a possibly-null session. | 1 hunk each | 5 files |
| 21 **[audit]** | **Loot-method changes are dead code upstream** — the entire `HandleSetLootMethodOpcode` body is commented out — so the fork restores it with validation plus a `SetLootMethodFailed` packet. A real feature gap in stock, 4 files. | ~4 hunks | 4 files |

### 8.2 Needs validation before trusting

`Item` era-squish/stat rounding (3 hunks — item levels of every scaling item move; part is a backport of
an upstream commit we already have), `GetRandomPropertyPoints` giving white items the uncommon budget,
creature health/damage from the **viewer's redirected** ContentTuning (overlaps our item 45 path and
hard-codes a `ConditionalFlags[0] & 1` gate), `EffectOpenLock` honouring `chest.conditionID1`,
`EffectCreateItem2` keying `spell_loot_template` by `MiscValue` (breaks every row keyed by spell id
unless the SQL is re-keyed), `CheckItems`' 0-count reagent semantics, `ItemBonusMgr`'s hardcoded
bonus-tree id list, stable-pet `Specialization` update field, criteria ModifierTree 65/66,
battleground queue packet guids, `LMS_PLAY_OBJECT_SOUND` sender/receiver 3-D fields, and a rewritten
`spell_warl_health_funnel` (755) that adds the missing 2× heal to the target. One is a **crash-risk
guard worth taking regardless**: `HandleStoreTeleportReturnPoint` (listed in 8.1).

### 8.3 Already ours — do not port

The whole **Chromie Time cluster** (our patch **0065**, plus 0084/0087/0089) is the *same change* as the
fork's, with the same log text, and ours is ahead (we cast the era spell and hand over the intro quest).
The server-opcode `STATUS_UNHANDLED → STATUS_NEVER` flips are our **0084/0085** opcode sweep, which
already found the three that matter. The only genuine gaps inside that overlap are #1 and #7 above.

### 8.4 Do not port (harmful or fork-only)

* `WorldSocket::IsValidSize` `0x10000 → 0x8000000` — accepts **128 MiB before authentication**.
* `CMSG_SORT_BANK_BAGS` handler deleted (breaks the stock bank-sort button); barber-shop cost/chair checks
  removed behind a fork-only one-shot flag; `HandleGetPVPOptionsEnabled` flips 8 capability flags to `true`
  for content the core does not service.
* `bnetserver` marks **every** realm offline at startup (`UPDATE realmlist …` with no `WHERE`).
* `Map::ShouldBeSpawnedOnGridLoad` turned a debug assert into **runtime deletion of DB rows**.
* `HotfixDatabase.Close()` commented out and the roleplay pool never closed (§4).
* AOI/visibility rework that drops the stock `UNIT_FLAG2_*_AOI` handling, the `PetAI` `REACT_DEFENSIVE`
  early-return (looks like a regression), `Player::TextEmote`'s cross-faction gate removal, and removal of
  the stock dragonriding aura hack.
* `SoloLFG.Enable` (default **true**, applied on every login) rewrites `LFGQueue::CheckCompatibility` and
  the proposal wait — a behaviour switch on a hot path, not a fix.
* `DB2Store` RCU snapshot refactor + per-store `LoadFromDB()` + a `.reload hotfixes` command — invasive,
  exists to serve their hot reload and Lua threads.
* `src/tools` `-custom` mode: everything is behind `IsCustomMode()` and our `extract-client-data.sh`
  passes no `-custom`, so **our extraction pipeline is byte-identical**; `[INFERENCE]` it is unusable on
  Linux anyway (hardcoded `"{}\\DBFilesClient\\Map.db2"` paths).

### 8.5 One rejected suspicion

`Spell::EffectModifyCooldowns` "flag128 bit-test bug" is **not a bug**: upstream's
`SpellFamilyFlags[i/32] & (1u << (i % 32))` is already correct (`<<` binds tighter than `&`); the fork's
rewrite is cosmetic.

---

## 9. What to mine, in priority order

Ranked by (value to our 12.1.0.69933 stack) ÷ (port cost × conflict risk). Everything here is a candidate,
nothing is applied.

1. **The verified one-line fixes (§8.1 #1-#4, #7).** `GetRedirectedContentTuningId`'s wrong operand is the
   standout: it is a real scaling bug on the path our own per-viewer scaling (roadmap item 45), quest XP,
   LFG and Chromie Time all read, and the client data proves the fork's reading (bit index) rather than
   upstream's (mask) — 1 717/2 554 `ConditionalContentTuning` rows encode `RedirectFlag == 1<<(Enum%32)`,
   and with the Chromie flag mask the two tests disagree on 875 vs 657 rows — **but only 638 vs 835 of
   those are reachable** (`ConditionalFlags` is one word here, so every `RedirectEnum >= 32` row is
   skipped by both tests), and the fix is a *behaviour change* on already-shipped work: bit 0 is the
   timeline flag and patch 0073's measured campaign band (`3011`, 10..90) is the bug's output (entry 701
   resolves `1796`, 10..81, after the fix) — A/B `.bots scaling <bot> 701` before landing. Then `castTime > 0` for the
   ranged penalty, the allied-race taxi switch, the `115191` Vanish fix, and `Quest::XPValue`'s redirect.
   Cost: 5 files, ~6 hunks, **no conflict with our series**.
2. **The remaining portable fix list (§8.1 #5-#21)** — area-trigger null/re-entrancy guards, the
   `TEAM_NEUTRAL` OOB class, `Guild::Validate`'s null deref, the `SPEC_5` transmog gap, the four dead aura
   handlers, `ASSERT(accessory)`, conversation `Flags`, negative spline velocity, female-name locales,
   `$gMale:Female;` substitution, and the **commented-out loot-method handler** (a stock feature that
   simply does not work). ~15 files, 1-3 hunks each, mostly in files our series leaves alone.
3. **The profanity blob server** (≈470 lines, no DB, no conflicts): serves the client's own word-filter
   dictionary from our worldserver instead of the Blizzard depot, with the protobuf already in our tree.
   `[INFERENCE]` the cheapest *new* client-visible capability in the fork.
4. **Club stream history + club finder + guild rename** (≈850 + 450 + 770 lines, 7 characters tables): they
   implement RPCs and packet stubs upstream leaves empty, in `Clubs/`, `Services/` and `Guilds/` — **none
   of which our series touches** — with the real conflict confined to `CharacterDatabase.{h,cpp}`.
5. **Eluna** (§5): the largest option, ~31k added lines / 155 files, and the one feature with no substitute
   in our tree (no-rebuild Lua scripting). Gated on the **GPLv3-in-a-GPLv2-tree** question and a
   configure-time download; the hook surface (`ScriptMgr`) is untouched by our series.
6. **The warband bank** (§6): high cost, but the only retail system here a *bot* can actually use — every
   invariant-bearing operation is public `Player` API and the persistence rides `LoadFromDB`/`SaveToDB`.
   Do not copy its migration chain blind; its own fresh-install DDL is broken.
7. **The housing branch as a reference**, not as a patch: our tree already carries upstream's scaffolding
   (Housing guid type, 179 opcode names, `MAP_HOUSE_*`) and DB2 layouts for every store the branch needs
   (95 new stores, all present in our extraction), so the branch answers "what else does 12.1 housing
   need" (18 character tables, 56 hotfix tables, map spawn payloads, 9 config keys) while its `src/` delta
   needs an 18-file hand merge.
8. **Deliberately not to port**: region-wide characters (inert for a single realm and unusable by bots),
   **craft orders** (the fork has not implemented them), PerksProgram (no Tender-earning path; expired
   windows), the fork-only `sql/old` archives, its hotfix-schema dump (0 of 59 tables overlap ours), and
   everything in §8.4.

**Reproducing this report.** `git clone https://github.com/KamiliaBlow/RoleplayCore.git RoleplayCore`;
`git -C RoleplayCore diff --shortstat 7fd1b8105496 master`. The port experiment in §3 is
`git worktree add --detach /tmp/rpc-port origin/master`, then our framework *as it then shipped* — the
188 patch files applied in order with `git apply` (that series was retired 2026-09-30 for
`framework/bots.bundle`; the same tree today is a `git fetch` of that bundle plus
`git checkout FETCH_HEAD`), then
`git -C RoleplayCore diff --binary --full-index 7fd1b8105496 master -- src cmake dep contrib | git -C
/tmp/rpc-port apply --3way`. Client-data checks use `dev-tools/wowdb2`; schema checks the live
`wowmidnight-db` on port 3307.

**One correction while reading this**: `AGENTS.md` still says the bot series is **183** patches; the
directory holds **188** (`0001`-`0188`), and every count in this report uses the directory.

