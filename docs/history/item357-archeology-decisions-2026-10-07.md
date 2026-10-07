# Item 357 · stefalwow Archeology port — running decision ledger (2026-10-07)

Roadmap item **357** (key 357, qualifier `archeology`, date 2026-10-07, rank 1290), carved out of item 342
the same day (its strongest remaining candidate). Port source: `third-party-cores/stefalwow/` (git-ignored)
@ `33d5265bc037`, `sql/custom/world/Systems/Archeology/` (17 files) + `sql/custom/characters/Archeology_characters.sql`
+ `sql/custom/hotfixes/Archeology_hotfixes.sql` + the fork's core/script C++ (the `feature/archaeology` /
`evry/master-track/archaeology` merge).

## Round 1 — answers (verbatim, 2026-10-07)

Presentation: 8-question `ask` digest (chip header `357 · <topic>`), options with the tradeoff and the
recommendation marked. Answers as selected:

| # | chip | question (short) | answer (verbatim) |
|---|---|---|---|
| 1 | `357 · port scope` | what of the fork's Archeology to port | **Whole subsystem, fork-faithful** |
| 2 | `357 · hotfixes stream` | where `Archeology_hotfixes.sql` lands (no root-repo hotfixes stream today) | **Root repo: add local_sql_fixes/hotfixes/ + a mount** |
| 3 | `357 · delivery shape` | how to split a ~2,500-line, 19-file port over 50-minute slices | **3 phases** |
| 4 | `357 · acceptance` | what proves it on screen | **Client-slice screenshots** |
| 5 | `357 · content breadth` | all 17 world files, only the Cataclysm core, or drop the inferred rows | **All 17 files (every continent)** |
| 6 | `357 · provisional constants` | the fork's PROVISIONAL-FROM-FORK gameplay numbers | **Port verbatim, provenance kept** |
| 7 | `357 · loot-keying blast radius` | the shared `LootMgr`/`SpellEffects` CREATE_LOOT re-keying | **Fork-verbatim (global)** |
| 8 | `357 · enablement` | no config key in the fork; data-driven activation | **No gate (fork parity)** |

Phase plan (decision 3): **P1** core + DB2 stores + db layer + the SQL data (lands inert),
**P2** the Player gameplay loop + spell scripts, **P3** the client acceptance run (decision 4).

Root-repo work (this session, `local_sql_fixes/**` + `docker-compose.yml`/`stacks/compose.slice.yml`):
the three SQL streams and the hotfixes mount. Code phases are `wow_slice` jobs.

## Measured scoping (2026-10-07, before the port)

* New core: `Archaeology/ArchaeologyMgr.{h,cpp}` (152+495 L), `Server/Packets/ArchaeologyPackets.{h,cpp}` (73 L),
  `scripts/Custom/Spells/spell_archaeology.cpp` (147 L: `go_archaeology_find` GameObjectAI +
  `spell_archaeology_survey` + `spell_archaeology_solve`).
* `Player.{h,cpp}`: ~630 new lines (research site/project/history load+save, survey handling, find owner
  checks, solve-plan validate/consume/complete, tool spawn).
* DB2: 4 stores (`ResearchSite`/`ResearchProject`/`ResearchBranch`/`ResearchField`). Our tree has the
  `*Meta` structs in `DB2Metadata.h` but **no** `DB2Structure.h` entries, no `DB2LoadInfo.h` load infos,
  no store decls/loads in `DB2Stores.{h,cpp}`, and no `HOTFIX_SEL_RESEARCH_*` prepared statements
  (`HotfixDatabase.{h,cpp}`) — the fork's own SQL header notes the loaders shipped with no table SQL.
* db layer: `CharacterDatabase` 9 statements + 3 login queries (`PLAYER_LOGIN_QUERY_LOAD_RESEARCH_{SITES,PROJECTS,HISTORY}`,
  `CharacterHandler` `LoginQueryHolder`); `HotfixDatabase` ~12 statements.
* shared code: `Loot/LootMgr.cpp` + `Spells/SpellEffects.cpp` re-key `spell_loot_template` by the
  `SPELL_EFFECT_CREATE_LOOT` MiscValue (affects every CREATE_LOOT spell — decision 7 keeps it global);
  `Opcodes.cpp` `SMSG_ARCHAEOLOGY_SURVERY_CAST` UNHANDLED→NEVER; `World.cpp` 4 load calls; `Player`
  forwards `CastRequest.Weight` into `m_customArg`.
* SQL: 17 world files → `archaeology_dig_site`, `archaeology_dig_site_point`, `archaeology_research_branch`
  (new) + UPDATEs on `gameobject_template` and inserts into `gameobject_loot_template`,
  `spell_loot_template`, `spell_script_names`, `achievement_reward`; 1 characters file → `character_research_site`,
  `character_research_project`, `character_research_history`; 1 hotfixes file → 8 `research_*` tables
  (data comes from the client DB2 files; the tables exist because `LoadFromDB` queries them).

Live-stack facts (measured): 0 `archaeology_*` / `research_*` / `character_research_*` tables; the 6 find
GameObjects already exist in `world.gameobject_template` (type 3, `data0=1859`; 3 carry a loot id);
`gameobject_loot_template` / `spell_loot_template` / `spell_script_names` archaeology rows: 0;
`achievement_reward` already has 2 of the 3 rows. `updates_include` scans `$/sql/custom/{world,characters,hotfixes}`
+ `$/sql/updates/{world,characters,hotfixes}`; `local_sql_fixes/` has only `world/` and `characters/`, mounted
over exactly those two tree paths in both `docker-compose.yml` and `stacks/compose.slice.yml`.

Client data: `Spell.db2`, `ResearchSite.db2`, `ResearchProject.db2`, `ResearchBranch.db2`, `ResearchField.db2`
all present in `data/dbc/enUS/`; `SMSG_ARCHAEOLOGY_SURVERY_CAST = 0x45001D` exists in our `Opcodes.h`.
The Blizzard Lua UI is **not** extracted (`client/_retail_/Interface/` holds only `AddOns`), so the client's
archaeology journal is unverified — the acceptance risk carried into P3.

Landing-order check (measured): an unresolvable `ScriptName` is inert — `ObjectMgr::GetScriptId()` only
inserts a name→id mapping, `ScriptMgr::AddScript` never validates the DB side, and `CreateSpellScripts`
simply finds no script — so the SQL may land before the code without a boot failure.

## The SQL landing (root repo, 2026-10-07)

The 17 world files were re-dated to `2026_10_07_01..17` (the fork's `2026_08_15_NN` / `2026_09_17_NN`
ids are **older than the newest applied row**, and a non-newer id is skipped *silently* — the rule-2
trap), keeping the fork's file granularity, headers and content byte-for-byte:

| local file | from the fork |
|---|---|
| `local_sql_fixes/world/2026_10_07_01_world_archaeology_dig_site_branch_ek_kalimdor.sql` | `2026_08_15_00` |
| `local_sql_fixes/world/2026_10_07_02_world_archaeology_dig_site_polygons_ek_kalimdor.sql` | `2026_08_15_01` |
| `local_sql_fixes/world/2026_10_07_03_world_archaeology_branch_find_objects_cataclysm.sql` | `2026_08_15_02` |
| `local_sql_fixes/world/2026_10_07_04_world_archaeology_survey_spell_script.sql` | `2026_08_15_03` |
| `local_sql_fixes/world/2026_10_07_05_world_archaeology_solve_spell_scripts.sql` | `2026_08_15_04` |
| `local_sql_fixes/world/2026_10_07_06_world_archaeology_keystone_loot_cataclysm.sql` | `2026_08_15_05` |
| `local_sql_fixes/world/2026_10_07_07_world_archaeology_branch_find_objects_draenei_orc_vrykul.sql` | `2026_08_15_06` |
| `local_sql_fixes/world/2026_10_07_08_world_archaeology_keystone_loot_draenei_orc_vrykul.sql` | `2026_08_15_07` |
| `local_sql_fixes/world/2026_10_07_09_world_archaeology_dig_site_branch_outland_northrend.sql` | `2026_08_15_08` |
| `local_sql_fixes/world/2026_10_07_10_world_archaeology_dig_site_polygons_outland_northrend.sql` | `2026_08_15_09` |
| `local_sql_fixes/world/2026_10_07_11_world_archaeology_branch_find_objects_pandaria.sql` | `2026_08_15_10` |
| `local_sql_fixes/world/2026_10_07_12_world_archaeology_dig_site_branch_pandaria.sql` | `2026_08_15_11` |
| `local_sql_fixes/world/2026_10_07_13_world_archaeology_dig_site_polygons_pandaria.sql` | `2026_08_15_12` |
| `local_sql_fixes/world/2026_10_07_14_world_archaeology_dig_site_branch_draenor_legion_bfa.sql` | `2026_09_17_00` |
| `local_sql_fixes/world/2026_10_07_15_world_archaeology_solve_reward_loot.sql` | `2026_09_17_01` |
| `local_sql_fixes/world/2026_10_07_16_world_archaeology_branch_find_objects_draenor_legion_bfa.sql` | `2026_09_17_02` |
| `local_sql_fixes/world/2026_10_07_17_world_archaeology_achievement_rewards.sql` | `2026_09_17_03` |
| `local_sql_fixes/characters/2026_10_07_01_characters_archaeology_research.sql` | `characters/Archeology_characters.sql` |
| `local_sql_fixes/hotfixes/2026_10_07_01_hotfixes_archaeology_research.sql` | `hotfixes/Archeology_hotfixes.sql` |

`docker-compose.yml` and `stacks/compose.slice.yml` each gained
`./local_sql_fixes/hotfixes:/home/circleci/project/sql/custom/hotfixes:ro` (the hotfixes database was the
one stream with no root-repo directory; `local_sql_fixes/README.md` documents the third dir/mount).
`tools/sql-migration/wow-sql-migration check` → `verdict: ok`, world pending 17 / characters pending 1 /
hotfixes pending 1, no duplicate name, no non-newer id. Copies verified byte-identical to the mine
(`cmp`).

## The code port map

Two slice phases (decision 3). **P1 — core, inert** (no gameplay): the new
`game/Archaeology/ArchaeologyMgr.{h,cpp}`; the 4 `Research*Entry` structs in `DB2Structure.h`, the 4
`Research*LoadInfo` in `DB2LoadInfo.h`, the 4 store decls/definitions/`LOAD_DB2` in `DB2Stores.{h,cpp}`
(our tree already has the `*Meta` structs in `DB2Metadata.h`); the 12 `HOTFIX_SEL_RESEARCH_*` statements
in `HotfixDatabase.{h,cpp}`; the 9 `CHAR_*_CHARACTER_RESEARCH_*` statements in `CharacterDatabase.{h,cpp}`;
`World.cpp`'s 4 `sArchaeologyMgr->Load*()` calls; the `SMSG_ARCHAEOLOGY_SURVERY_CAST`
`STATUS_UNHANDLED → STATUS_NEVER` rebind; and the Player research **load/save** subset only —
`_LoadResearchSites`, `_EnsureResearchSiteFindLocation`, `_LoadResearchProjects`, `_LoadResearchHistory`,
`_SaveResearchSites`, `_SaveResearchProjects`, `_SaveResearchHistory`, the three
`PLAYER_LOGIN_QUERY_LOAD_RESEARCH_*` login queries and the `CharacterHandler` `LoginQueryHolder` wiring.
No seeding call, so nothing gameplay-visible happens.

**P2 — the loop**: `Player.cpp`'s `HandleArchaeologySurvey`, `CanUseArchaeologyFind`,
`OnArchaeologyFindLooted`, `_UpdateArchaeologySurveyIndicator`, `ReplaceResearchSite`,
`InitializeResearchSites`, `GetCurrentResearchProject`, `EnsureResearchProject`,
`InitializeResearchProjects`, `CanCastResearchProjectSpell`, `CanSolveResearchProject`,
`ConsumeResearchProjectSolveResources`, `CompleteResearchProjectSolve`, `RecordCompletedProject`,
`AdvanceResearchProject` + `_pendingArchaeologyFind`/`PendingArchaeologyFind`; the seeding calls
(`LoadFromDB`, `SetSkill`, `UpdatePosition`); the `CastRequest.Weight → m_customArg` forwarding;
`Server/Packets/ArchaeologyPackets.{h,cpp}`; `scripts/Custom/Spells/spell_archaeology.cpp` +
`custom_script_loader.cpp`; and the `LootMgr.cpp` / `SpellEffects.cpp` `CREATE_LOOT`-MiscValue keying
(decision 7 keeps it global).

Measured non-changes: `DBCEnums.h`, `SharedDefines.h`, `GameObjectData.h`, `ItemTemplate.{h,cpp}` and
`ScriptedGossip.h` carry the same archaeology lines as ours already (upstream scaffolding) — nothing to
port there; the `GenAI_conversation_prompts.h` hit is an unrelated word list. `UpdateFields.h` already
has `ResearchSites`/`ResearchSiteProgress`/`Research`, and `Spells/SpellInfo.cpp` is identical to ours.

## Delivery so far

### Phase 1 — core, inert (slice `arch-p1`, commit `8b4021e114b9`, replayed onto `bots` `a37214a945dd`)

New verbatim `game/Archaeology/ArchaeologyMgr.{h,cpp}` (md5 `24719ff2d89d` / `c9703ef8395f` = the mine);
the 4 `Research*Entry` structs, the 4 `Research*LoadInfo`, the 4 `sResearch*Store`
(decl/def/`LOAD_DB2`), the 12 `HOTFIX_SEL_RESEARCH_*` and the 9 `CHAR_*_CHARACTER_RESEARCH_*`
statements, the 3 `PLAYER_LOGIN_QUERY_LOAD_RESEARCH_*` enums + the `CharacterHandler` holder wiring,
`World.cpp`'s 4 load calls, the opcode rebind, and `Player`'s 7 research load/save functions (the
`InitializeResearch*()` calls deliberately omitted).

Boot (`Server.log:15199-15203`): `Loading Archaeology research data...` then
`>> Loaded 453 archaeology research sites across 9 maps`, `>> Loaded 441 archaeology dig-site branch
mappings`, `>> Loaded 20 archaeology research-branch policies`, `>> Loaded 441 archaeology dig-site
polygons (5292 points)`. The 19 migrations applied (`world` 17 rows in `updates`, `characters` 1,
`hotfixes` 1); `world.archaeology_dig_site` = 441, `_dig_site_point` = 5292,
`_research_branch` = 20; `hotfixes.research_{branch,field,project,site}` and
`characters.character_research_{site,project,history}` exist; bots log in with no research errors.

### Phase 2 — the loop (slice `arch-p2`, commit `7a2be90a5470`, replayed onto `bots` `031c75e42259`)

New `Server/Packets/ArchaeologyPackets.{h,cpp}` and `scripts/Custom/Spells/spell_archaeology.cpp`
(md5 `1182f4a5b038`) + its `custom_script_loader.cpp` registration; `Player.cpp`'s 16 loop functions, the
`SPELL_ARCHAEOLOGY_STANDING_ON_IT` enum entry, the `CastRequest.Weight → m_customArg` forwarding, the
seeding call sites (`LoadFromDB`, `SetSkill`, `UpdatePosition`); `Player.h`'s declarations +
`PendingArchaeologyFind`/`_pendingArchaeologyFind`; `LootMgr.cpp` + `SpellEffects.cpp`'s
`CREATE_LOOT`-MiscValue keying (global, decision 7); plus one hunk outside the brief's list that the
ported code requires: `WorldObject::SummonGameObject` gained the `privateObjectOwner` parameter
(defaulted, symmetric with `SummonCreature`'s) and the `SetPrivateObjectOwner` line, so the find object is
private.

Proof in the slice: build + boot clean; the three `Script '…' is referenced by the database, but does not
exist in the core!` warnings are GONE (0 occurrences, whole log); giving guid 6 the Archaeology skill and
relogging writes 36 rows to `character_research_site` (9 surveyable continents × 4, each with a generated
`findX`/`findY`); no new archaeology DBErrors. **Not** driven in phase 2: the survey cast itself — the
slice console is RBAC-restricted and has no `.cast`/`.setskill`/`.go`, so phase 3 (the client) is where
the cast is exercised; the phase-2 slice did not fake it.

### Phase 3 — the client acceptance (slice `arch-p3`, binary `031c75e42259`, no commits needed)

Full record and the five load-bearing screenshots:
[`docs/evidence/357-archeology/`](../evidence/357-archeology/).

**Proven on screen**: the ported code ran (453 research sites / 441 dig-site mappings / 20 branch
policies / 441 polygons in the boot log, right after `Loading Quest POI`); a skill-794 character seeds
36 dig sites (4 × 9 continents); the Survey cast advances `character_research_site.progress` 0 → 1 → 5
with a fresh hidden find each time; the client draws the **Digsite Progress** bar and the **"Digsite
Complete / Tol'vir"** banner; and the revealed find (entry 207190, displayId 10492) is rendered,
hover-named *by the client* **"Tol'vir Archaeology Find"**, and its loot table is the ported row
(`36056` → fragments `401` 100%, keystone `64397` 7%).

**Not delivered, measured, not faked**: the find's **loot** (~30 aimed right-clicks on both pointer
devices with auto-loot on granted nothing; the cause is unsettled — the one control made, the client's
`GameObjects.db2` lacking 207190, is worthless because only 9 of 40 random ids from that DB2 exist in the
world's 83006 `gameobject_template` rows) and the **solved project** (not driven: the driving UI was not
located. `/wth ui find "olve"` → 0 widgets, but that walks the *current* widget tree and WoW builds
frames lazily — the earlier "this build ships no research/solve frame" reading overclaimed, corrected
2026-10-07 after review. What is grounded: `CheckCast` refuses unless `m_spell->m_customArg` holds a
`std::vector<SpellWeight>`, `Player` only sets it from `CastRequest.Weight` — the **crafting** payload
(`SpellPackets.h:256`) — and that comes from the profession journal's Craft action, so a bare
action-bar cast can never pass. The untested route is opening the archaeology profession pane).

**Two defects found in the ported code** (both inherited from the fork): the last find of a completed dig
site is orphaned — `HandleArchaeologySurvey` swaps the site the moment `progress` reaches `FindCount`
(`Player.cpp:28149-28154`) and `ReplaceResearchSite` neither consumes nor clears `_pendingArchaeologyFind`
— and an **expired** find fires the loot hook, because `go_archaeology_find::OnLootStateChanged` treats
`GO_JUST_DEACTIVATED` as a loot while `GameObject.cpp` sets that state on despawn too. The second makes
`character_research_project` useless as a loot oracle.

**Two host findings** (both also break the live client): the NVIDIA CDI spec at
`/var/run/cdi/nvidia.yaml` was stale since the 2026-10-06 driver update (`libnvidia-egl-wayland.so.1.1.23`
→ `.1.1.24`), so no `nvidia.com/gpu=all` client container could start until
`sudo nvidia-ctk cdi generate --output=/var/run/cdi/nvidia.yaml` — that exact path, because `/etc/cdi/`
holds no spec and a second one there would leave the broken file in place. Done by the user 2026-10-07
09:38 and verified (a real `nvidia.com/gpu=all` container start, and the spec now names `.1.1.24`); and
`stack.sh new` aborts before
`slice_realmlist` when the client container fails, leaving a slice whose client joins the **live** realm
(the slice's own auth DB had to be repointed). A third finding is a trap: a fresh slice's build/deploy dir
is seeded from the **host** build, so a slice whose tree is ahead of the live revision boots stale code —
the first phase-3 run drove `be69c5135cc6` and proved nothing. Recorded in the managed skill
`wow-slice-build-seed`.

Also in this landing: `dev-tools/wowdb2` regenerated (commit `206ab1e`) — the port made the four Research
DB2 stores readable, so the reader's generated layouts gained them (377 → 381 tables; its drift suite
passes), which is what answered the solve path's numbers (currency 401, keystone 64397, spell 91782).

### Item 362 — the two find-lifecycle defects fixed (slice `archfind362`, integrated as `bots` `1fe5300f06c1`)

Ran as a slice after round 2's answer 1/4/9 ("fix 362 first, then promote both"). The slice commit is
`33239c3d7f`; **both** defects are fixed and both *measured* arms pass on a real server:

* **D1** — `HandleArchaeologySurvey` no longer swaps the site when a reveal reaches `FindCount`; the
  completing site is recorded in `_archaeologySitePendingSwap` and `_TrySwapCompletedResearchSite` swaps it
  only once the pending find is really gone (from the real-loot path, from the new
  `OnArchaeologyFindExpired`, and from the two lazy pending-find resets). Measured: after the completing
  reveal, before any loot, the row is still `497 6 -8747.5 280.041` with the find on screen; with that find
  gone and unlooted a further cast leaves `497` absent from the 36-row set, so a completed site still swaps.
* **D2** — `go_archaeology_find::OnLootStateChanged` no longer calls `OnArchaeologyFindLooted` on the bare
  `GO_JUST_DEACTIVATED`; it grants only when the find's own loot object exists **and** is emptied
  (`GetLootForPlayer` + `Loot::isLooted`), else calls the new `OnArchaeologyFindExpired` (releases the
  token, may swap a completed site, grants nothing). Measured: standing still past
  `ARCHAEOLOGY_FIND_DURATION`, `character_research_project` for guid 1 had **0 rows** and skill 794 stayed
  `1` — pre-fix that is the state item 357 measured as project 339 with nothing looted.

**The gap, stated plainly**: the **positive** half of D2's discriminator — a *real* loot granting the
project and the skill-up — was **not** exercised, because looting a find is item 361's open question. The
condition is therefore argued from the code and the measured absence of a loot object on a despawn
(`m_loot` is created only on the first `Use`), not observed on a genuine loot. That is the one arm that
still rides on item 361's live-realm test, and it is recorded in item 362's own text.

Two by-products worth keeping: the **trigger** for anything archaeology on a slice is the client's typed
`/cast Survey` (the console refuses every cast — `cs_cast.cpp` marks them `Console::No` — and P3's
action-bar coordinate is UI-dependent: it produced no `CMSG_CAST_SPELL` in this run), and the slice's
auth `realmlist` read `1 127.0.0.1 8185` after `new` — the repoint fix holding on a fresh slice.

### Promotion — 357 + 362 live (2026-10-07 10:10)

The user's answer 1/9 ("fix 362 first, then promote both") executed in that order: `slice/archfind362`
was the only branch integrated (`integration.integrate branches=slice/archfind362` → `bots`
`031c75e422` → **`1fe5300f06c1`**, bundle re-exported in sync), then `promotion.check` (verdict ok, 0
hazards, 0 migration findings, roadmap in sync) and `promotion.promote`, which rebuilt
`trinitycore/trinitycore:local` from the tree (`verdict: image ... is framework source 1fe5300f06c1`) and
recreated the live worldserver + bnetserver. Live state after: `binary now TrinityCore rev.
1fe5300f06c1 ... (bots branch)`, ports unchanged, `RestartCount` 0, 15 bots back online, image == live ==
branch tip.

The **recreation** is the load-bearing part (see the review correction above): the brand-new
`local_sql_fixes/hotfixes` mount attached with it, and the ported SQL is live —
`world.archaeology_dig_site` **441** rows, `archaeology_dig_site_point` **5292**, `archaeology_research_branch`
**20**, `gameobject_loot_template` entry 36056 **2** rows (the fragments + keystone), and
`hotfixes` carries all **8** `research_*` tables. Item 362's fix is in the same image.

What is left is item 361, and its decisive test now runs on this live realm from the **user's own
client**: right-click a revealed find (the loot arm, which also closes the untriggered real-loot half of
362's discriminator) and try the archaeology profession pane's Craft action (the solve arm, whose
server-side fallback is the chosen approach if the client route stays out of reach). Item 363 (the
archaeology BotGoal) depends on 361's fallback.

### The live loot test (2026-10-07, the human's own client on the live realm)

Round 2's answer 1 ("seed my live character, I test") executed as an in-game test right after the
promote. Staging was two live DB writes on **Andra** (account 1, guid 4, level 90 — the highest of the
human's five characters, offline at the time): `character_skills (4,794) = 1/450`,
`character_spell (4,80451)`, a `character_research_site` row for site 497 with the hidden find at the
character's feet (`-8747.5, 280.041`), and the position moved to that point (map 1). All read back; the
login seeding keeps a persisted site and fills the other continents, so the staged find survived.

Verbatim: *"i am in uldum as Andra. I use the Survey skill on my archeology pane, and i see a piece of dig
in the digsite, 1/6. right clicking it loots me Tol'vir Archeology Fragment x6."*

Server side after it (live characters DB): `character_currency (4,401) = 6`; `character_skills (4,794) =
2/450` (was `1/450` — **the loot's skill-up grant fired**); a project rolled into
`character_research_project (4,345)` = *Sketch of a Desert Palace*, `ResearchBranchID 7`,
`RequiredWeight 45`, `NumSockets 2`; `character_research_history` still empty; `character_research_site
(4,497)` at progress 1 with the next hidden find at `-8700.55, 225.253`, the other 35 sites (4 × 9
continents) intact.

Three things this settles, each recorded in its item's own text:

1. **Item 361's loot arm is CLOSED** — the find is lootable and the port's loot path is correct. What
   failed in phase 3 was the **headless container's synthetic right-click**, which is not an archaeology
   question: minted as item **364** (a click is a request, not an action — item 328's own rule).
2. **Item 362's real-loot arm is CLOSED** — the one arm that had to be argued rather than observed. The
   new discriminator (`GetLootForPlayer(owner)` present AND `Loot::isLooted()`) does fire on a genuine
   loot: the skill moved 1 → 2 and a project was rolled.
3. **The archaeology UI exists** — the Survey was cast from the **pane's own button**, so the earlier
   "this build ships no research/solve frame" reading is dead for good and the pane's Craft/Combine
   action is the untested solve route (45 fragments — `character_currency (4,401) = 45` — and the active
   project 345 are staged on that character for it; the server-side fallback is being built in parallel
   as slice `ArchSolve361`).

## Round 2 — answers (verbatim, 2026-10-07, at the phase-3 close)

Presentation: 10-question `ask` digest (chip header `<item> · <topic>`), options with the tradeoff and
the recommendation marked. Answers as selected:

| # | chip | question (short) | answer (verbatim) |
|---|---|---|---|
| 1 | `357 · promote` | when the port goes live (live is `be69c5135cc6`, port on `bots` `031c75e42259`) | **Fix 362 first, then promote both** |
| 2 | `361 · the solve` | how the solve becomes reachable (no research/solve frame in the 12.1 client; `CheckCast` reads its plan from `m_customArg`) | **Server-side fallback plan** |
| 3 | `361 · the loot click` | what settles why ~30 aimed right-clicks granted nothing | **Your own client on the live realm** |
| 4 | `362 · the defects` | which of the two find-lifecycle defects to fix | **Fix both** |
| 5 | `slice trap · stale seed` | a slice booting the host build's stale binary | **Traps registry + a guard** |
| 6 | `host · stale CDI spec` | the CDI spec blocking every `nvidia.com/gpu=all` client container | **You regenerate the spec, I verify** |
| 7 | `stack.sh · realmlist` | `stack.sh new` aborting before `slice_realmlist` (slice client joins the LIVE realm) | **Fix: always apply slice_realmlist** |
| 8 | `archeology · bots` | whether to wire archaeology into the bot framework | **Mint a bot item** |
| 9 | `next · work item` | what to work on after 357 | **362, then promote 357** |
| 10 | `arch-p3 · reap` | the 1 h slice, evidence committed, worktree clean | **Reap now** |

Round-2 actions, in the order taken: the answers recorded here and in the roadmap master (361's approach,
362's scope, the new bot item); `tools/stack/stack.sh`'s `slice_realmlist` made unconditional (answer 7)
and the stale-seed trap added to the registry with its guard (answer 5); the slice `arch-p3` reaped
(answer 10); item 362's two fixes handed to a slice (answers 1/4/9); the NVIDIA CDI spec regenerated by
the user, then a client container start verified (answer 6); the promote of 357 + 362 once 362 lands
(answers 1/9); and item 361's implementation left for after the promote, with the loot cause to be
settled on the live realm from the user's own client (answers 2/3).

### Review corrections (2026-10-07, after an external review of this landing)

Four things this record had wrong or too strong, corrected in place:

1. **The CDI path.** The command was written as `--output=/etc/cdi/nvidia.yaml`; the stale spec lives at
   **`/var/run/cdi/nvidia.yaml`** and `/etc/cdi/` holds none, so generating into `/etc/cdi` would have
   left a second `nvidia.com/gpu` spec beside the broken one. The user regenerated the right path
   (09:38) and it verifies: the spec now names `libnvidia-egl-wayland.so.1.1.24`, and
   `docker run --rm --device nvidia.com/gpu=all trinitycore/wowclient:local true` starts.
2. **"This 12.1 build ships no archaeology research/solve frame" overclaimed.** `/wth ui find` walks the
   *current* widget tree and WoW builds frames lazily, so 0 widgets named `olve` is not proof of
   absence. The grounded half stands (`CheckCast` needs `m_customArg`, which only the crafting payload
   `SpellCastRequest.Weight` fills, and that comes from the profession journal), so the honest state is
   **"not driven; the driving UI was not located"**, with opening the profession pane as the untested
   route. Item 361's text carries the same correction.
3. **The guard's oracle is a *stamp*, not the binary's bytes.** `ensure_slice_rev` compares the
   `--version` rev; item 150 already measured that a rebuild in place can keep a stale
   `revision_data.h`, so a match proves "not a seeded other revision", not "byte-for-byte this tree".
   Both the trap's narrative and the guard's own comment now say so — a `rev ok` is not a licence to
   skip a rebuild after an edit.
4. **The promote must *recreate*, not restart.** The new `local_sql_fixes/hotfixes` mount is attached
   only at container create, so a bare `docker restart` would leave the archaeology hotfixes SQL
   unmounted (the migrations apply at a boot, but the mount does not appear on one). The image rebuild a
   promote already performs forces the recreate, so `docker compose up -d` is the landing step; item
   357's and 361's roadmap text now say recreate.

Two review points were **not** acted on, with reasons: the suggestion to *additionally* refuse a launch
in `client.sh launch` — a refusal there would break the sanctioned `new --with-client --launch` flow, so
that entry point warns (`warn_slice_rev`, covered by the guard test's case 6) while `up` refuses; and the
push to reword the registry record's `why` field itself, since the machine summary is the hazard and the
caveat lives in the narrative `traps show` prints with it.

### The live client test: the Solve button, and the packet-field finding (2026-10-07, after the review)

The human ran the P3 acceptance **on the live realm** against image == live == bots `1fe5300f06c1` (a fresh
character, beside the older one):

- **P2 held up live**: the profession trainer's gossip works and the learned skills read back
  (`character_skills` 794 / 186 / 755 / 773, `character_spell` 80451 + 80664). The *tier* matters to the
  **client**: with only a seeded `character_skills` row the pane shows just the Survey button; after
  Apprentice Archaeology at Harrison Jones the archaeology **frame** appears — `Current Artifacts →
  Tol'vir` 45/45, `Sketch of a Desert Palace` with a **Solve** button. (Recorded on the item and in
  `docs/evidence/357-archeology/EVIDENCE.md`'s Reproduce: the trainer step belongs in any client-side
  acceptance.)
- **The Solve button plays the craft sound and changes nothing** — no animation, no error message; and
  `character_currency (4,401)` stays 45, `character_research_project (4,345)` stays active,
  `character_research_history` stays empty. That is a *silent* refusal: `spell_archaeology_solve::CheckCast`
  returns `SPELL_FAILED_DONT_REPORT` at three points, and the only one measurable from the DB — the third,
  `Player::CanSolveResearchProject` — is **clean** (skill 794, branch 7 enabled, current project 345, 45 of
  currency 401 == `RequiredWeight` 45). The skill tier is not a gate in code (`HasSkill` only).
- **The finding, and it corrects the review correction's "grounded half"**: the plan most likely never
  reaches the script. `Player.cpp:33060-33061` is the *only* place a cast request feeds the spell, and it
  does so from `CastRequest.Weight` and only when that list is non-empty; `SpellPackets.cpp:249-257` shows
  this client also sends `ExtraCurrencyCosts` (up to 5 × `{CurrencyID, Count}`) and `CraftingReagents`
  (up to 6 slot reagents), and **nothing in the tree consumes either**. The fragments are a *currency*
  (401) and `BuildSolvePlan` already models the keystone as a socket reagent (item 64397) — so the
  crafting-shaped payload that carries an archaeology plan is most likely the currency-cost list, and
  `Weight` is the wrong field for this client's Solve. (Consequence: stefalwow's solve very likely never
  worked against a real 12.1 client either — a merged feature with no client evidence.)
- **The decision that follows**: not a second validator and not a rewrite. Read the client's real payload
  (fragments from the currency costs, keystones from the crafting reagents), keep `Weight` authoritative
  when non-empty, keep `BuildSolvePlan` / `CanSolveResearchProject` as the only validator, **and** keep
  the server-chosen fallback for the case where the client sent nothing at all (bots, a plain `/cast`).
  One `TC_LOG_DEBUG` at each silent refusal names the gate and what the request carried — that line is
  what turns the hypothesis into a measurement on the next live attempt. Slice `ArchSolve361` was
  redirected with exactly this (message sent to `agent://ArchSolve361`, evidence line on item 361).
