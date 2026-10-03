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
