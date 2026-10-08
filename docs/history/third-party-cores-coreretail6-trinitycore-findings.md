# coreretail6/TrinityCore — reference findings (BalticCore's repo: the core is stock TrinityCore master, the TDB is a release asset)

**Requested:** 2026-10-03 — *"git clone https://github.com/coreretail6/TrinityCore into third-party-cores,
and analyze it. From my knowledge, the balticcores repack is essentially the coreretail6 fork of
trinitycore master, with BalticCores TDB. Check if my logic is true or a misunderstanding."*
**Mine:** `third-party-cores/coreretail6-TrinityCore/` — blobless clone (`--filter=blob:none`), **4.8 GB**
with the checkout; `master` + 17 tags, no other branch. Ignored by `.gitignore` (rule added by this change).
**Cross-checked against:** `third-party-cores/BalticCore-12.1.0.69587/` (the repack; mined 2026-10-03 in
`balticcore-findings.md`), our live `trinitycore/` clone (`origin/master` = `f222bdb0`, 2026-10-03) and the
GitHub API.
**Status:** read-only. Nothing copied into `trinitycore/`; the only writes are this file, the `.gitignore`
rule, and a correction note in `balticcore-findings.md`. The downloaded release asset is deleted (§5).
**Evidence convention.** Read facts vs `[INFERENCE]`, as in `balticcore-findings.md`.

---

## 1. Verdict on the hypothesis — true, with two corrections

**True.** coreretail6 *is* BalticCore, and the repack is that project's prebuilt Windows distribution. The
repo's own description says so verbatim:

> `TrinityCore Open Source MMO Framework (master = 12.X.X) + BalticCoresTDB (disable AutoUpdate in Config)`

with homepage `http://www.trinitycore.org /BalticCore: Discord was hacked and deleted...` (GitHub API,
`/repos/coreretail6/TrinityCore`). Account `coreretail6` owns exactly one repo; created 2023-07-28,
`pushed_at` 2026-09-04, 43 stars, 8 forks.

**Correction 1 — the "fork" is not modified.** Its `master` is, byte for byte, *upstream* TrinityCore master:

- `master` = **`bccf42d4ac6aefd80d5985119bb15a6e532858bd`** — "Core/PacketIO: Fixed SMSG_AURA_UPDATE
  structure", Shauren, **Thu Sep 3 2026** — an object that exists verbatim in our own upstream clone
  (`git cat-file` in `trinitycore/` resolves it). Same hash = same tree and same history; nothing added.
- Reachable from `master`: **0 commits authored by coreretail6**, and 0 *non-merge* commits by them anywhere
  in the repo; every fork-side commit is a GitHub "Sync fork" merge (*"Merge branch 'TrinityCore:master' into
  master"*).
- The only non-upstream *commits* in the whole repo are a 2024 lineage reachable solely from the
  `LoreWalkerTDB1105` tag (12 non-merge commits: Traesh's PR-30199 **Advanced Flying** implementation, a
  separate `spell_advanced_flying.cpp`) that the fork merged in Oct 2024 and that is not an ancestor of
  today's `master`. That is a **duplicate lineage, not a dropped fork feature**: advanced flying *is* in
  the current `master` as upstream's own implementation (`git grep -c ADV_FLY` over `src/` gives identical
  counts in fork `master` and our upstream `origin/master`; `SPELL_AURA_ADV_FLYING = 446` at
  `SpellAuraDefines.h:533`), and the PR's file exists in neither. `[INFERENCE]` the fork's `master` was
  eventually reset onto upstream, orphaning the older lineage. The decisive fact remains the hash identity;
  symbol/filename greps are not needed to settle it.

So "the coreretail6 fork of trinitycore master" is trinitycore master — no fork code. The repo adds **tags**
and **release assets**, not source.

**Correction 2 — the TDB is not in git.** It is distributed as a GitHub **release asset**:

| release | tag | assets (size) | published |
|---|---|---|---|
| "Release + LoreWalkerTDB 12.1" | `RetailCoreTDP1207` (target `master`) | `dev-enviroment.rar` 669 MB, `LoreWalkerTDB.rar` 206 MB | 2026-06-20, assets re-uploaded 2026-09-04/10 |
| "Release + LoreWalkerTDB 11.2.7" | `LoreWalkerTDB1127` | `dev-enviroment.rar` 1.16 GB, `LoreWalkerTDB.rar` 198 MB | 2025-12-21 |

The 17 tags (`BalticCoreTDB12.0.1`, `BalticCoreTDB12.0.5`, `LoreWalkerTDB1105…1127`, `RetailCoreTDB1027`,
`RetailCoreTDP1100/1102/1207`, `Release`, 2 × `untagged-*`) are **labels on upstream commits** — each tag
resolves to a commit dated on/before its tag, and all but the 2024 `LoreWalkerTDB1105` series are ancestors
of current `master`. Only two of them ever had a GitHub Release. **Branding drifts across the project's
lifetime**: internal DB header `TDB RetailCore` → asset name `LoreWalkerTDB` → repo description
`BalticCoresTDB` — same thing, three names.

---

## 2. The repack *is* that release, prebuilt — the matches

| fact | in `BalticCore-12.1.0.69587/` | in the repo |
|---|---|---|
| conf templates | `worldserver.conf.dist`, `bnetserver.conf.dist` | **byte-identical** to `src/server/{worldserver,bnetserver}/*.conf.dist` at fork `master` (`diff -q` clean) |
| compiled translation units | `worldserver.pdb` names 1301 files under `src/**/*.cpp` | every one is a file in fork `master`; the single mismatch is the **build-generated** `src/server/scripts/gen_scriptloader/static/scriptloader.cpp` → **no custom source file** |
| build tree | PDB paths `C:\TC\TrinityCore-master\TrinityCore-master\src\…`, `C:/TC/build/…` | a **ZIP download** of a `TrinityCore-master` tree; no `.git`, hence the banner `rev. unknown 1970-01-01 … (Archived branch)` |
| allowed build | folder name `BalticCore-12.1.0.69587` | fork `master` contains *"Core: Updated allowed build to 12.1.0.69587"* (`109cdecb84`, its direct parent) |
| DB updater | `Updates.EnableDatabases = 0`, `Updates.AutoSetup = 0` | description: *"(disable AutoUpdate in Config)"*; the TDB README opens *"Be sure to disable autoupdates to the Databases in the config!"* |
| database | `world.version` row = `('TrinityCore rev. unknown 1970-01-01 00:00:00 +0000 (Archived branch) (Windows, AMD64, RelWithDebInfo, Static)','unknown','TDB RetailCore',22111)` | **byte-identical row** inside the release asset's `world.sql` |
| branding | no `baltic`/`lorewalker`/`retailcore` string in `worldserver.exe` | a straight upstream build; the only URLs in the binary are `trinitycore.org` / `github.com/TrinityCore/TrinityCore` |

**Conclusion:** the repack = *the author's own dev environment* — their prebuilt binaries (from a
`TrinityCore-master` ZIP, so the revision string is stripped), their TDB dump loaded into a portable WAMP,
their extracted `dbc/maps/vmaps/mmaps`, plus BlizzCMS/SQLyog. The **core half is unmodified upstream**
(the repack binary is only 115 commits behind today's upstream `master`, `bccf42d4..f222bdb0`); the
**product is the TDB**.

### 2.1 The TDB itself

`LoreWalkerTDB.rar` → plain SQL: `world.sql` 957 MB, `hotfixes.sql` 365 MB, `characters_trigger_events.sql`,
`auth_trigger_events.sql`, and `README.txt` (a hand-maintained **content-progress ledger** — campaign /
sidequest / dungeon / raid status from Classic through Midnight, incl. *"custom mechanic"* items such as the
Founder's Point housing plots). It is a **full dump** (base schema included), which is why the repack's DB
carries schema our applied SQL never creates: `scene_template.RTComment`,
`playerchoice.ForceDontShowChoicesAsList`, the plural `ui_map_quest*_lines` — all present as `CREATE TABLE`
lines **inside `world.sql`** (verified). They are TDB payload, *not* fork C++.

---

## 3. What this means for us

- **The core is worth nothing to us.** It is stock upstream and behind our current `origin/master`
  (`bccf42d4..f222bdb0` = **115 commits**); no patch, no feature, nothing to diff.
- **The DB is the real product** — a hand-curated content DB on a *carried* (multi-build, updater-off)
  lineage. Same value judgement as `balticcore-findings.md`: **bulk content for maps/quests our TDB 1210 is
  thin on**, to be diffed row-by-row against build 69933, never applied wholesale.
- **Correction to `balticcore-findings.md` §4.1:** the columns/tables it called "fork-only, no reader in our
  tree" are (a) in the **TDB dump's own schema**, and (b) `ForceDontShowChoicesAsList` and
  `player_factionchange_items` **do** exist upstream, in `sql/old/…` — archived SQL the updater never
  applies, which our `bots` branch **prunes** (that is why the earlier filesystem grep missed them).
  The *"not portable"* verdict stands; the evidence line is corrected.

| candidate | size | verdict |
|---|---|---|
| The C++ core / "fork" | 0 unique commits in `master` | **not portable** — stock upstream, 115 commits behind us |
| `world.sql` content (quests/campaigns/spawns, Midnight→Classic) | 957 MB dump | **needs validation** — per-table, per-`VerifiedBuild` diff against TDB 1210.26091 before anything reaches `local_sql_fixes/` |
| `hotfixes.sql` | 365 MB dump | **needs validation** — expect multi-build accumulation (see `balticcore-findings.md` §4.2); filter to 69933 first |
| TDB-only schema (`RTComment`, `ForceDontShowChoicesAsList`, `ui_map_quest_lines`, …) | few columns/tables | **not portable** — no reader in our core; inert columns, dead tables |
| `dev-enviroment.rar` (prebuilt Windows binaries) | 669 MB | **not portable** — Windows/RelWithDebInfo, and identical to what upstream builds produce |

---

## 3.1 Mining the TDB itself (loaded 2026-10-03)

The release's `world.sql` (957 MB) and `hotfixes.sql` (365 MB) were loaded into a throwaway `mysql:8.2`
(§4) and compared with the live `wowmidnight-db` (TDB **1210.26091**). Both sides are at
`VerifiedBuild 69497`.

**Headline deltas — the mine is a spawn/content DB, not a quest DB:**

| table | mine | live | delta |
|---|---:|---:|---:|
| `creature` | 694 400 | 262 654 | **+431 746** |
| `gameobject` | 197 116 | 103 960 | +93 156 |
| `smart_scripts` | 802 049 | 55 319 | +746 730 |
| `creature_loot_template` | 3 084 290 | 311 417 | +2 772 873 |
| `gameobject_loot_template` | 124 437 | 18 793 | +105 644 |
| `npc_vendor` | 170 098 | 49 887 | +120 211 |
| `conditions` | 30 058 | 17 417 | +12 641 |
| `creature_queststarter` | 27 785 | 12 815 | +14 970 |
| `creature_template` | 231 125 | 227 633 | +3 492 (old-build rows) |
| `quest_template` | 48 848 | 48 464 | +384 |
| `quest_template_addon` | 104 806 | 15 616 | +89 190 (fan-out, not content) |

**The live DB is not trimmed — the surplus is genuinely private.** The official dump
(`tdb/TDB_full_world_1210.26091_2026_09_09.sql`) holds **262 623** `creature` rows; live has 262 654
(TDB + our 31 fixes). The mine's 694 400 therefore is its author's own aggregation, not a restoration of
anything our import step dropped.

**Guid space (the mechanical obstacle).** 284 922 rows are ≥ 1e8 (max guid **3 000 234 513**); 409 478 are
below 1e8, of which **231 943 share a guid with ours** — a naive import collides, so every low-guid row
needs a fresh guid. The ≥ 1e8 subset never collides (our max is 99 000 001) but is off-convention (TDB's
space ends at 99 000 000).

**Templates.** The mine's spawns reference 79 713 distinct `creature_template` entries (ours: 28 979).
Only **442** of them have no `creature_template` row in our DB, so a spawn port is overwhelmingly
"place templates we already have" — 51 561 of the mine's spawned entries exist in our DB and are simply
never placed.

**Where it is dense** (names from the client's `Map.db2`, not from guessing):

| map | name (expansion) | mine | live | delta |
|---|---|---:|---:|---:|
| 2444 | **Dragon Isles** (DF) | 38 634 | 2 837 | +35 797 |
| 1116 | Draenor (WoD) | 46 626 | 1 361 | +45 265 |
| 2222 | The Shadowlands (SL) | 45 185 | 893 | +44 292 |
| 870 | Pandaria (MoP) | 36 842 | ≲559 | ≈+36 300 |
| 1642 | Zandalar (BfA) | 33 599 | 3 | +33 596 |
| 1643 | Kul Tiras (BfA) | 35 836 | 2 595 | +33 241 |
| 1220 | Broken Isles (Legion) | 33 189 | 868 | +32 321 |
| 2601 | Khaz Algar (TWW) | 12 146 | 43 | +12 103 |
| 2548 | (TWW-era) | 7 345 | 0 | +7 345 |
| 2552 | Khaz Algar, Surface (TWW) | 5 800 | 3 153 | +2 647 |
| 2454 | (TWW-era) | 4 321 | 347 | +3 974 |
| 2570 | (TWW-era) | 3 294 | 49 | +3 245 |

**A port's real footprint is not just the spawn rows** — the entry-level tables are global, so porting
them changes every existing spawn of that entry too. Measured for the collision-free (≥ 1e8) subset:

| zone | spawns | templates | `creature_addon` | `smart_scripts` (by entry) | `creature_loot` (by entry) | `creature_queststarter` | `npc_vendor` |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2444 Dragon Isles | 38 248 | 5 229 | 4 390 | 10 877 | 72 107 | 918 | 4 708 |
| 2601 Khaz Algar | 12 132 | 1 888 | 66 | 1 079 | 39 184 | 627 | 1 529 |

**Provenance caveat.** 229 004 of the 284 922 high-guid rows carry `VerifiedBuild = 0` (ours: 189 980 of
262 654 are also 0, so that alone is not proof of bad data — but it is consistent with a machine import).
Positions have never been checked against build 69933.

**Note.** `balticcore-findings.md` identified its maps "by their top creatures"; four of those labels are
wrong and are corrected here from the client's `Map.db2`: 2444 = Dragon Isles (not Isle of Dorn),
2222 = The Shadowlands (not Argus), 1643 = Kul Tiras (not Tiragarde Sound), 1220 = Broken Isles (not
Suramar).

### Next steps (recommendation)

1. **Do not bulk-import.** 431 k spawns of unknown provenance plus 2.8 M loot rows would rewrite our
   world DB and cannot be validated by reading.
2. **Pilot: spawns + `creature_addon` only, one zone, high-guid subset** — 2444 Dragon Isles (38 248 rows,
   collision-free, no entry-level tables touched, so nothing existing changes behaviour). Ship it as a
   `local_sql_fixes/world/` migration (new id from `tools/sql-migration next`) and let a `wow_slice` stack
   own the acceptance run: spawns visible in-client, `DBErrors.log` clean, no guid collisions with our
   low-guid space. If the zone reads correctly, extend to 2601 Khaz Algar; only then consider the
   entry-level tables (scripts/loot/vendors), which need a per-entry diff first.
3. **Skip `hotfixes.sql` and the quest tables.** The hotfix dump is 16 client builds of accumulation
   (identical counts at 69497, see `balticcore-findings.md` §4.2); `quest_template` is +384 rows and
   `quest_template_addon` is a legacy fan-out.

---

### 3.2 Pilot executed — the Dragon Isles spawn pack (2026-10-03)

Recommendation 2 above was run end to end. The artifact is
`local_sql_fixes/world/2026_10_03_03_world_dragon_isles_spawn_pack.sql` — **5,107,941 bytes, sha1
`f252fe0cba42ddaacfc244a445bf5d2b4f06e2a8`, 79 statements**, 37,262 `creature` rows + 4,341
`creature_addon` rows in the guid block **99000002..99037263**, all map 2444. Nothing entry-level is
touched, so no existing spawn changes behaviour, and the file's own exact-range DELETE is the rollback.

**Derivation** (all numbers measured against the loaded mine, then frozen in the file's header):

| step | rows |
|---|---:|
| `creature` rows with map = 2444 and guid ≥ 100000000 in the mine | 38 248 |
| − 13 entries with **no `creature_template` row in our DB** (197830, dropped by the official TDB, plus the fork-custom 9000004, 9100131, 9100206, 9100331, 9100337, 9100341, 9100348, 9100349, 9100350, 9100351, 9100533, 191379) | −115 |
| − position = the map origin (`\|x\|,\|y\| < 2` — an unset placeholder; 35 entries, and our own map-2444 rows have none) | −139 |
| − entry + position already spawned by our DB | −408 |
| − duplicates of another row of the same set at the same entry + position | −324 |
| **= ported spawns** (plus the 4,341 `creature_addon` rows of those guids) | **37 262** |

**Normalisation — to the engine's own load-time autofix.** A foreign set trips our LOAD ERROR rules, and
the engine's answer to each is to *repair the value in memory and log a line*. The pilot measured every
line and pre-applied exactly the repair the engine writes, so the port adds zero `DBErrors` lines:

| rule (`ObjectMgr::LoadCreatures`) | rows | value written into the file |
|---|---:|---|
| `MovementType`=1 with `wander_distance`=0 | 79 | `MovementType`=0 (`replace by idle movement type`) |
| `unit_flags` / `unit_flags2` outside `UNIT_FLAG_ALLOWED` (`0x2002340`) / `UNIT_FLAG2_ALLOWED` (`0x4034823`) | 194 / 32 | masked (the fork's bits are not in our allowed set) |
| `UNIT_FLAG2_FEIGN_DEATH` with no `IMMUNE_TO_PC\|IMMUNE_TO_NPC` on the row *or our template* | 22 | flag cleared |
| `terrainSwapMap` 0 (`cannot be used on spawn map` for 2444) | 24 | −1 |
| `modelid` absent from our `creature_model_info` ∪ `creature_template_model` store | 15 | 0 |
| `equipment_id` absent from our `creature_equip_template` for that entry | 15 | 0 |
| `curHealthPct` with `RegenHealth` set on our template | 2 | NULL (100 does **not** silence it — the branch logs again) |
| (run 1 only) `spawnDifficulties` naming difficulties map 2444 lacks; foreign `PhaseId`/`PhaseGroup`; `MovementType`=0 with `wander_distance`≠0 | 189 / 2 936 / 1 | `'0'`; 0; 0 |

The recipe is reusable and now a skill: `skill://wow-spawn-port-normalization` (mask derivation, the
predicate table, the trap that the template side must be read from *our* DB — it changed 4 of the 22
FEIGN_DEATH rows).

**Acceptance — three fresh `wow_slice` stacks, the file applied by the real updater** (`sql/custom/world`):

| run | stack | result |
|---|---|---|
| 1 | `spawnpack-acc` | v1: applied, but 300,071 table rows → `Loaded 299958 creatures` — **113 silently skipped** (entries we lack) + 4 error classes |
| 2 | `spawnpack-acc2` | v2: `Loaded 299916 creatures`, no subtraction; the run-1 classes gone; 368 further autofix lines in 7 classes (+15 `equipment_id`, whose message names the Entry, so a guid grep cannot see it) |
| 3 | `spawnpack-acc3` | v4: `>> Applying update "2026_10_03_03_world_dragon_isles_spawn_pack.sql" 'F252FE0'`; the recorded hash `F252FE0CBA42DDAACFC244A445BF5D2B4F06E2A8` equals the file's sha1; `>> Loaded 299916 creatures in 724 ms`; **all nine class predicates 0**, on both boots; `grep "GUID: 99[0-9]{6}"` → **0**; the only 99xxxxxx line in `DBErrors` is the pre-existing pit-fix row 99000001, outside the block; second boot (`down`/`up`) re-applies nothing and the counts stay 37,262 / 4,341 / 40,099 / 299,916 |

**In-client (run 2).** Screenshots at the densest cluster (−1858.5 6960.8 167: 97 rows within 60 yards —
Grasstail Butterfly ×22, Slumberous Nymph ×18, Butterfly ×15) show the critter swarm plus
`Scaleswarm Guardian` nameplates with the chat line `Changed Channel: [1. General - Bel'ameth]`; guid
99000002 shows the zone text `The Azure Span / Upper Frostlands`. So the positions are real places.

**Verdict.** The spawn layer of this TDB is **portable data** — the pilot cost one 5 MB file, one
offline normalisation pass, and three slice runs (~23 min of stack time); nothing existing changes, and
the entry-level tables (scripts/loot/vendors) keep their `needs validation` verdict untouched. The
extension is 2601 Khaz Algar (12,132 high-guid spawns, 1,888 entries, only 66 `creature_addon` rows) —
see roadmap item 335.

---

### 3.3 The spawn port is now a tool (`tools/tdb-port`), and it reproduces the pilot exactly

The pilot's pipeline was hand-run; it is now one implementation, `tools/tdb-port/tdb-port` (+
`README.md`, `tests/selftest.sh`), with the mine as the only state:

| verb | what it does |
|---|---|
| `mine up\|down\|status\|import-world --dump P` | attach the loaded mine (the kept 2026-10-03 volume, else `tdb-port-mine`), or bootstrap a fresh one from the release asset's `world.sql` |
| `plan --map N [--json]` | builds the row set in the mine and reports the derivation (counts per exclusion class, entries, guid block) |
| `emit --map N --out P [--label L]` | plan + normalise + assert + `mysqldump` + header; **refuses** on any failed assertion |
| `check --map N` | the assertions alone |
| `verify --map N` | plan + stage, then diff against the pilot's frozen tables when the mine still has them |
| `entries plan\|emit --maps N,M [--label L]` | the entry-level half (§3.4): the loot/vendor/queststarter/text/smart_scripts content of the entries a spawn port *placed*, restricted to the keys our DB lacks; `plan` writes nothing |
| `--guid-scope hi\|hi+low` | `hi` (default) = the dump's `guid >= 1e8` rows, the pilot's rule; `hi+low` = also its low-guid rows, renumbered (§3.4) |

It encrypts nothing: what the pilot established by hand, the tool re-derives and asserts.  Every
number below is this session's re-run.

| map | base rows | − no template | − origin | − already spawned | − intra-set dup | **ported** | entries | block |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| 2444 Dragon Isles | 38 248 | 115 | 139 | 408 | 324 | **37 262** | 5 229 | 99000002..99037263 |
| 2601 Khaz Algar | 12 132 | 96 | 0 | 0 | 148 | **11 888** | 1 888 | 99037264..99049151 (after the 2444 port lands) |

`verify --map 2444` → **`diff_vs_pilot: {}`** and no assertion findings: all 28 `creature` columns over
37 262 rows and all 15 `creature_addon` columns over 4 341 rows are identical to the accepted file's
staging tables, and the four derivation counts are 115/139/408/324 exactly.  `emit --map 2444` writes
5 108 570 B (79 inserts + 2 exact-range DELETEs) which, loaded into a scratch schema beside the shipped
`local_sql_fixes/world/2026_10_03_03_world_dragon_isles_spawn_pack.sql`, differs in **0 rows of both
tables** and 0 guids (the 629 extra bytes are the header's own derivation lines and mysqldump chunk
rounding).  The emitted header prints the *rewrite* counts, which are larger than the run-1 `DBErrors`
counts the pilot's header quotes (`spawnDifficulties` 25 871 vs 189, `PhaseId` 2 835 vs 2 936): those
were the lines the engine logged, these are the rows changed.

Three traps the tool now encodes, each found by a wrong intermediate result in this session:

* **`unit_flags` NULL means "no immunity."**  `ObjectMgr.cpp:2407` is
  `!data.unit_flags.has_value() || !(*data.unit_flags & IMMUNE_TO_PC|IMMUNE_TO_NPC)`, so the SQL must be
  `unit_flags IS NULL OR (unit_flags & 0x300) = 0`; the plain form is NULL for every row and left the
  22 FEIGN_DEATH rows un-normalised.
* **A `row_number()` inside `INSERT … SELECT … JOIN` numbers the *joined result*.**  Doing that while
  copying `creature_addon` re-ranks the 4 341 addon rows within their own subset and attaches
  mounts/auras/emotes to the wrong creatures (silent, and invisible to DBErrors).  The tool builds one
  explicit `(old_guid, new_guid)` map from the spawn set and joins *both* tables through it.
* **The block's first guid is `base`, so the window is `base - 1 + row_number()`** — the header's
  `DELETE … BETWEEN base AND base+n-1` is asserted against the plan rather than typed twice.

Also pinned: the `modelid` membership test is the **union** of `creature_model_info.DisplayID` and the
display ids `creature_template_model` references (`ObjectMgr.cpp:697` synthesises a store entry for
each, so both count), and an entry above `0x7FFFFF` would be truncated by the 23-bit creature-guid
packing and is excluded rather than ported.

### 3.4 The entry-level half and the guid scope (2026-10-08)

The spawn pack alone leaves the ported creatures mute.  The five tables that give them loot, a vendor
list, a quest offer, text and a script are keyed by creature **entry**, and 96 % of the entries in a
zone's rows are entries we already spawn elsewhere (measured in §3.1) — appending them would silently
change the world.  The tool gained a second half, `entries`, whose scope is the *placed* set: the
entries our `creature` table has on those maps **inside the ported guid block** (an entry spawned
outside the block is never touched).  Applied to the live zones 2444 + 2601 it emits
`local_sql_fixes/world/2026_10_08_01_world_dragon_isles_khaz_algar_entry_content.sql`
(8 974 252 B, 175 statements) — and the counts are the whole argument for the "keys we lack" rule:

| table | rows for the placed entries | inserted | dropped (reason) |
|---|---:|---:|---|
| `creature_loot_template` | 107 393 | **106 943** | `loot_item_missing` 450 |
| `npc_vendor` | 5 842 | **4 419** | `vendor_extendedcost_missing` 1 398, `vendor_playercondition_missing` 12, `key_we_have` 11, `vendor_item_missing` 2 |
| `creature_queststarter` | 1 521 | **1 459** | `duplicate_key` 37, `key_we_have` 21, `quest_missing` 4 |
| `creature_text` | 137 | **136** | `key_we_have` 1 (`text_broadcast_zeroed` 66 repaired to 0/0/0/1) |
| `smart_scripts` | 11 479 | **11 008** | `action_spell` 356, `action_creature` 48, `target_creature_guid` 31, `action_text` 30, `key_we_have` 2, `action_scene` 1, `target_invoker` 1, `unknown_target` 1, `unused_action` 1 |

Every drop is a row the core rejects or mis-loads at load time (`SmartScriptMgr::IsEventValid`,
`SmartAIMgr::IsSpellValid`, `ObjectMgr::LoadCreatureText`), so the port adds no `DBErrors` line.  The
same file carries the template repairs the new content needs to load clean — `AIName = 'SmartAI'` for
3 158 scripted entries, `npcflag |= 2` for 668 queststarters, `npcflag |= 128` for 229 vendors,
`creature_template_difficulty.LootID = Entry` for 2 691 looted entries — as idempotent
`UPDATE … JOIN`s, and every `INSERT` is preceded by an exact-key `DELETE` of exactly the rows it
inserts (verified: a second apply on the scratch schema leaves all five counts unchanged).

The second decision, `--guid-scope hi+low`, widens the spawn half from the dump's `guid >= 1e8` rows to
its low-guid rows too.  On the six maps item 335 names, every guid the two DBs share on a map is the
identical row (same entry, same position — the mine's TDB is a snapshot of, or successor to, ours), so
the scope is implemented as "take a low-guid row unless we already have that exact row", and it is
~3× the spawns:

| map | candidates | − no template | − origin | − already spawned | − intra-set dup | **ported** | entries |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1642 Zandalar | 33 598 | 43 | 0 | 1 | 191 | **33 363** | 3 675 |
| 1643 Kul Tiras | 35 813 | 28 | 23 | 1 037 | 577 | **34 148** | 3 519 |
| 1220 Broken Isles | 32 834 | 297 | 14 | 344 | 90 | **32 089** | 4 808 |
| 1116 Draenor | 46 365 | 95 | 0 | 661 | 295 | **45 314** | 5 126 |
| 2222 Shadowlands | 45 142 | 236 | 12 | 322 | 352 | **44 220** | 4 820 |
| 870 Pandaria | 36 331 | 146 | 15 | 4 | 32 | **36 134** | 3 729 |

**225 268** spawns (vs 87 228 for the same six maps under `hi`), which is the whole
"later maps" backlog of item 335 in one measured batch.  The 845 rows whose entry has no
`creature_template` row here are still dropped rather than ported: porting `creature_template` (and the
`creature_template_difficulty` / `creature_template_model` rows it needs to be visible) is the one
piece of the 2026-10-08 decision set not yet implemented.

#### The acceptance run, and what it changed (2026-10-08, `wow_slice` `EntryAccept`)

The first version of that file included `smart_scripts` and was falsified by the boot it was supposed
to pass: the updater applied it (sha1 `e223e16c…` in `updates`), the server reached `World
initialized`, every row count was present, the second boot re-applied nothing and the DB-error profile
was byte-identical — but `DBErrors.log` carried **9 795 lines** matching the acceptance regex, of
which 8 870 named entries the file itself had inserted (7 992 `SmartAIMgr`, 878
`creature_loot_template`).  Two causes, both now fixed in the tool:

| defect | the core's rule | what the port does now |
|---|---|---|
| 763 loot rows + more named items that do not exist (e.g. `Item 2003`, then `19707-19715`) | `ObjectMgr::LoadItemTemplates` (ObjectMgr.cpp:3358) builds the runtime store from `ItemSparse` **∩** `Item` (both DB2, plus the `hotfixes` merge) — `Item.db2` alone is not the store | the item filter is the intersection: `loot_item_missing` 450 → **1 328** rows dropped, `vendor_item_missing` 2 → 12 |
| 7 203 `Link Event N not found or invalid` | `FindLinkedEvent` (SmartScriptMgr.cpp:487) requires the linked row's `event_type` to be `SMART_EVENT_LINK` (61); `FindLinkedSourceEvent` requires a LINK row to have a source | a fixed-point prune of the link graph: `link_dangling` **7 151**, `link_orphan` 22, leaving 3 832 of 11 479 rows — rows that `ProcessAction` would have skipped at runtime anyway |

What is left over is the core's *nag* families (an executed row that still logs, e.g.
`SMART_ACTION_CALL_KILLEDMONSTER` whose target entry has a killcredit spell: 831 lines) and rules that
need the DB2 stores plus `SMART_SCRIPT_TYPE_MASK` (`SPELL_EFFECT_KILL_CREDIT` target faults, 498;
waypoint paths, deprecated event flags, event types the script type does not allow).  Matching the
port's "zero new DBErrors" standard for `smart_scripts` therefore means re-implementing
`SmartAIMgr::IsEventValid` / `IsActionValid` / `IsTargetValid` — so the landing ships the four content
tables plus their template flags (`npcflag |= 2` for 668, `|= 128` for 229, `difficulty.LootID = Entry`
for 2 691) and leaves `smart_scripts` to a follow-up item, with `--skip-smart-scripts` in the tool so
the omission is explicit and self-documented in the emitted header.

#### The second acceptance round: the repairs the pilot never hit (2026-10-08, `LandAccept`)

With `smart_scripts` out of the package the same slice run re-checked the rest and came back with four
PASS and a 29-line partial: **27 × `disallowed unit_flags3 …, removing incorrect flag`**
(`ObjectMgr.cpp:2431` masks the column with `UNIT_FLAG3_ALLOWED` = 0x014DE0B6; the mine's Draenor and
Pandaria rows carried 0x100000, i.e. `UNIT_FLAG3_ALLOW_INTERACTION_WHILE_IN_COMBAT`), **1 ×
`invalid animation tier (7)`** (`LoadCreatureAddons` zeroes `animTier >= AnimTier::Max` = 5), and one
`equipment_id 1 not found in table creature_equip_template` for entry 101097 that is **pre-existing** —
our own live row (guid 397135, map 1107) carries `equipment_id 1` and live has no
`creature_equip_template` row for that entry, while the mine's 101097 rows carry `equipment_id 0`, so
the port had nothing to repair and the line appears with or without it.

The emitter now mirrors the rest of the `creature`/`creature_addon` autofix set — `unit_flags3` masked,
`mount`, `StandState`, `AnimTier`, `SheathState` — behind the same assertion mechanism (23 assertions
per pack, the profile and the addon columns each checked to be 0 after the UPDATEs).  Adding the
`mount` rule immediately caught a second, worse bug in the tool itself: the display-id store
(`sCreatureDisplayInfoStore`, the `CreatureDisplayInfo` DB2) was intersected with the *string* column
values `Db.rows` returns, so the set was silently empty and the rule zeroed 15 real mounts the server
accepts.  That is the failure mode the acceptance exists to catch: an over-normalisation is invisible
in `DBErrors.log`, and only the file-versus-database comparison ("the pack's own non-zero `mount` rows
must still be non-zero in the DB") surfaces it — which is why claim 4 of the re-run is written that
way.

Two corrections came out of reviewing the tool against its own claims, not from a boot:

* **`verify --map 2444` had become vacuous.**  The plan excludes a candidate whose entry+position our DB
  already spawns, and since the pilot went live on 2026-10-03 that set includes the pilot's own 37 262
  rows - so `verify` diffed 0 rows against 0 and its `diff_vs_pilot: {}` proved nothing (it was cited as
  a regression check for the normalisations added later, which it was not).  The exclusion now counts
  only *pre-existing* rows (`guid < PORT_GUID_MIN`): `verify --map 2444` reports 37 262 rows again and
  still `diff_vs_pilot: {}`.
* **The vendor bonus rule was blanket where the core is per-id.**  `npc_vendor.BonusListIDs` in the mine
  is a `mediumtext` holding SQL `NULL`, `''` or the literal string `(NULL)`, so a "non-empty means it
  has a bonus list" test read 77 644 ordinary rows as bonus rows, and the six-map plan dropped **24 306
  of 28 322** vendor rows with nothing in `DBErrors` to show for it (the live zones never had such a
  row, so the rule had never been exercised).  The core ignores a vendor row only when one of its bonus
  lists resolves empty (`ItemBonusMgr::GetItemBonuses` = `ItemBonus.db2`'s `ParentItemBonusListID` set,
  `ObjectMgr.cpp:9936-9942`), so the port validates the ids instead: the six maps keep **27 192** vendor
  rows and the residual drops are ordinary reference failures.

#### The six maps' entry content, and two more repairs the boot taught (2026-10-08)

With the spawn packs live, `entries --maps 1642,1643,1220,1116,2222,870` produces the six maps' own
entry-level package: **557 506** loot, **27 192** vendor, **5 373** queststarter and **10 110**
`creature_text` rows plus the template flags (file 08, 38.9 MB, 601 193 statements' worth of rows).
Two more rounds of the same lesson - the engine repairs in memory and the port must write what it
writes - came out of its two acceptance runs:

* **raw enum sentinels in `creature_text`.**  The mine's rows carry `SoundPlayType = 255` and
  `TextRange = 255` (and eleven `Language` ids that are not in `Languages.db2`); `CreatureTextMgr`
  (`:90-129`) resets each and *keeps* the row, so the first emission produced 1 057 ERROR lines
  (457 PlayType + 584 TextRange + 11 Language + 5 loot).  The port now writes the engine's own reset
  value - and reads those columns in its projection, which the first fix forgot to do, so the rewrite
  silently never ran until the file-level check caught it.
* **a loot group's explicit chances must total <= 101 %.**  `LootGroup::Verify` (`LootMgr.cpp:576-586`)
  logs per group, and a group only exists when `groupid > 0 && type != Reference`
  (`LootTemplate::AddEntry`, `:623`).  Grouping every row by `(Entry, GroupId)` instead flags 88 groups
  in the *live* DB whose log has none; the exact condition gives 0 there and exactly the 5 groups the
  six maps tripped (1 012 rows), which the port now drops rather than emit.

The re-run is clean: 3 514 DBErrors lines, 611 shapes, **0 attributable** to file 08 - and the diff
against the previous run's census removes exactly the 1 057 lines and adds none.  Both files are live.

## 4. Re-mine recipe

```bash
cd third-party-cores
git clone --filter=blob:none https://github.com/coreretail6/TrinityCore.git coreretail6-TrinityCore

# core identity: does master exist upstream, unmodified?
git -C coreretail6-TrinityCore rev-parse origin/master          # bccf42d4… == an upstream TrinityCore commit
git -C ../trinitycore cat-file -t <that-hash>                    # "commit" in OUR clone => same object

# fork-side history (expect: only Sync-fork merges; the 2024 AdvancedFlying PR dropped)
git -C coreretail6-TrinityCore log --all --not origin/master --format='%h %an %s'
git -C coreretail6-TrinityCore tag -l --format='%(refname:short) %(objectname:short)'

# the TDB distribution (release asset, not git)
curl -sL https://api.github.com/repos/coreretail6/TrinityCore/releases | grep -E '"name"|browser_download'
curl -sSL -o LoreWalkerTDB.rar \
  https://github.com/coreretail6/TrinityCore/releases/download/RetailCoreTDP1207/LoreWalkerTDB.rar
7z l LoreWalkerTDB.rar                                   # world.sql / hotfixes.sql / *_trigger_events.sql / README.txt
7z e -so LoreWalkerTDB.rar LoreWalkerTDB/world.sql | grep -a -m1 -E 'INSERT INTO .version.'

# load the dump for mining (mysql:8.2 = the version in the dump's header)
7z x -y -oLoreWalkerTDB LoreWalkerTDB.rar
docker run -d --name lorewalker-mysql -e MYSQL_ROOT_PASSWORD=x -p 127.0.0.1:33124:3306 mysql:8.2 \
  --skip-log-bin --lower-case-table-names=1 --max-allowed-packet=1G --skip-ssl --mysqlx=0 --innodb-buffer-pool-size=1G
docker exec -i lorewalker-mysql mysql -uroot -px -e 'CREATE DATABASE world; CREATE DATABASE hotfixes;'
docker exec -i lorewalker-mysql mysql -uroot -px --max_allowed_packet=1G world    < LoreWalkerTDB/world.sql
docker exec -i lorewalker-mysql mysql -uroot -px --max_allowed_packet=1G hotfixes < LoreWalkerTDB/hotfixes.sql

# Fast path (2026-10-03, after the §3.2 pilot): that loaded DB is still on disk in the volume
# `893c564326a4c067cb104ed2d9219079cdddbc1f19ae70f86e71065f7d15ea21`; the container was removed, so
# re-attaching it costs seconds and skips the 957 MB import (the dumps stay in /var/tmp/lorewalker/):
#   docker run -d --name lorewalker-mysql -e MYSQL_ROOT_PASSWORD=x -p 127.0.0.1:33124:3306 \
#     -v 893c564326a4c067cb104ed2d9219079cdddbc1f19ae70f86e71065f7d15ea21:/var/lib/mysql mysql:8.2 \
#     --skip-log-bin --lower-case-table-names=1 --max-allowed-packet=1G --skip-ssl --mysqlx=0 --innodb-buffer-pool-size=1G

# compare against the live DB (read-only; creds/port from configs/worldserver.conf)
docker exec wowmidnight-db mysql -utrinity -ptrinity -N -B -e \
  'select map, count(*), sum(guid>=100000000) from world.creature group by 1 order by 2 desc'

# binary provenance: which source tree built the repack's worldserver.exe?
strings -n 6 BalticCore-12.1.0.69587/worldserver.pdb \
  | grep -oiE 'src[\\/](common|server)[\\/][A-Za-z0-9_./\\-]+\.cpp' | tr '\\' '/' | tr 'A-Z' 'a-z' | sort -u \
  > /tmp/pdb-src.txt
git -C coreretail6-TrinityCore ls-tree -r --name-only origin/master -- src \
  | grep -iE '\.cpp$' | tr 'A-Z' 'a-z' | sort -u > /tmp/fork-src.txt
comm -23 /tmp/pdb-src.txt /tmp/fork-src.txt                # only the generated scriptloader.cpp
```

## 5. Teardown

`/var/tmp/baltic/LoreWalkerTDB.rar` (the downloaded asset) was deleted after the analysis; the clone stays as
a reference mine and is `.gitignore`d (`/third-party-cores/coreretail6-TrinityCore/`). Nothing else was
created.

The mine is attached on demand, not left running: `tools/tdb-port mine up` (re-attaches whichever of
`tdb-port-mine` / the 2026-10-03 volume named in §4 exists) and `tools/tdb-port mine down`.  Its
**loaded DB volume** is kept together with `/var/tmp/lorewalker/` (`LoreWalkerTDB.rar` + the extracted
dumps + the derivation scratch SQL), so a port — or `tdb-port verify --map 2444`, which diffs against
the pilot's frozen `_newc`/`_newa` tables — starts from the loaded mine instead of re-importing
957 MB.  Drop both with
`docker volume rm 893c564326a4c067cb104ed2d9219079cdddbc1f19ae70f86e71065f7d15ea21 && rm -rf /var/tmp/lorewalker`
if the space is wanted back; `mine import-world --dump /var/tmp/lorewalker/LoreWalkerTDB/world.sql`
rebuilds it.

---

## 6. What is worth keeping (asked 2026-10-03)

**`third-party-cores/coreretail6-TrinityCore/` — the clone buys the tags, not the code.** Its `master`
is upstream's own commit, byte for byte, with 0 coreretail6-authored commits and every fork-side commit
a "Sync fork" merge (§1), so the 4.8 GB checkout contains no source we do not already have.  The TDB is
not in git at all — it is a **release asset** (`RetailCoreTDP1207` → `LoreWalkerTDB.rar`; older
lineages `LoreWalkerTDB1127` = 11.2.7, `LoreWalkerTDB1105`, both for clients we do not run).  What the
clone does carry that the release page does not is the **tag → upstream revision** mapping (which core
revision each TDB was authored against) and the orphaned 2024 AdvancedFlying lineage, which upstream
has anyway.  Keep it as that index or drop it — it is `.gitignore`d and re-creatable in seconds when a
new release appears (`git clone --filter=blob:none --no-checkout`), and deleting it must **not** lose
the dump: `/var/tmp/lorewalker/LoreWalkerTDB/world.sql` (or the asset itself) is the payload, and
`tools/tdb-port mine import-world` reloads it into a fresh volume.

**`third-party-cores/BalticCore-12.1.0.69587/` (33 GB) — its SQL is the same TDB, one generation
behind: nothing extra to mine.**  The repack's `UniServerZ/core/mysql/data/` datadir is the same "TDB
RetailCore" snapshot the release asset ships: the per-map spawn counts match the mine's *to the row*
(map 2444 = 386 low-guid + 38 248 high-guid, map 2601 = 14 + 12 132 — exactly what `tools/tdb-port`
counts today), both carry the same client build (max `VerifiedBuild` 69497), and the totals agree
within one row (694 399 in the datadir, against our live 262 654 + the mine's 431 746 = 694 400).
Measured against ours it is the *older* side: a legacy `creature_loot_template.Reference` column, 7
`areatrigger_create_properties` columns missing, and four tables (`player_factionchange_items`,
`spell_scripts`, `ui_map_quests`, `ui_map_quest_lines`) our binary has no reader for; its `hotfixes`
DB is 16 client builds of accumulation whose counts at the build we run already match ours
(`balticcore-findings.md` §4.1–4.2).  Its non-SQL content is the client data of build **69587**
(`dbc/`, `maps/`, `vmaps/`, `mmaps/`, ~30 GB) — older than the 69933 client this stack runs.  Its
core is stock upstream master (§1), so there is no fork fix in it either.  **Verdict: delete the
repack** (the ~30 GB of client data is the bulk, and the SQL is a copy of an older asset).  Deletion
is a human call — nothing in this repo reads it; `balticcore-findings.md` §3/§4/§5 keeps the mount
recipe if it is ever wanted back.

**The releases' other asset, `dev-enviroment.rar` (669 MB on `RetailCoreTDP1207`, 1.16 GB on
`LoreWalkerTDB1127`), is another prebuilt Windows server bundle, not source or SQL.**  A ranged fetch of
its first 3 MB (`curl -r 0-3000000`) lists its leading entries — `dev-enviroment/bnetserver.exe`,
`bnetserver.conf`, `bnetserver.pdb`, the client binaries and the same `Account Creation.txt` the repack
ships — i.e. the same distribution tree as `BalticCore-12.1.0.69587/`, and it holds no `sql/` (the repo
has no source tree in git either, §1).  Nothing there is newer than our core (their build is
`12.1.0.69587`; the stack runs 69933), so it adds no fix.  Recorded so a future session does not spend
669 MB finding that out again.
