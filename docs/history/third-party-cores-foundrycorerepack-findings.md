# stevebone/FoundryCoreRepack — reference findings (the StefalWoW fork's Windows repack: launcher + prebuilt binaries + SqlBase)

**Requested:** 2026-10-04 — *"add https://github.com/stevebone/FoundryCoreRepack as a third-party-core.
orchestrate investigation, it appears to contain the sql and launcher, to be used with the stefalwow core
(together, they are meant to be one core)."*
**Mine:** `third-party-cores/FoundryCoreRepack/` — depth-1 clone, branch `main`, HEAD
`cb2784a1d0ea809c9dddfa27132862f61a3ee764` ("Packages: added tc updates to date + v1 Motherlode dungeon",
2026-10-04), 48 MB (≈23 MB `.git`, 26 MB `packages/`), no tags/releases. Ignored by `.gitignore` (rule
added by this change); registered as the sixth entry of `wow_framework op=cores.*`
(`.omp/tools/lib/framework/wow_update_third_party_cores.ts`).
**Read at:** the checkout above; `packages/*.zip` exploded read-only to `/tmp/fcr-explode/`.
**Cross-checked against:** `third-party-cores/stefalwow/` (HEAD `def036739551866184e00bbd824f9262fe0d1dbd`,
2026-09-29), our `trinitycore/sql/updates/**` + `local_sql_fixes/**`, and the GitHub API for both repos.
**Status:** read-only mine. The only writes are this file, the `.gitignore` rule, the `CORES` entry + the
`five→six` counts in the tool, and the `wow-packaging` skill's layout note. Nothing was copied into
`trinitycore/`.
**Evidence convention.** Read facts vs `[INFERENCE]`, as in the sibling `third-party-cores-*.md` files.

---

## 1. Verdict on the framing — true, in effect

The user's reading is right: **the repack is the Windows distribution of `stevebone/StefalWoW`** — the same
author's Midnight 12.x TrinityCore fork — and the two together are one deliverable. But the repack carries
**no source of its own**: it is *launcher + prebuilt binaries + the fork's SQL/config overlay*. To build the
server you need the `stefalwow` source tree; this repo is how that build is shipped to Windows users.

Convergent evidence:

- `README.md`: *"The core is based on the public TrinityCore fork: https://github.com/stevebone/StefalWoW"*.
- `worldserver.exe` embeds build paths under `M:\wow\dev\src\StefalWoW\` and the string `StefalWoW` appears
  **322×** (bnetserver **150×**) while `FoundryCore` appears **0×**; the embedded revision
  `TrinityCore rev. 33d5265bc037 2026-10-04 10:43:37 +0200 (master branch) (Windows, AMD64, Release, Static)`
  resolves to StefalWoW `33d5265bc037ec554dee42e8ccd33d8fd6a63b16`, a *"Merge branch 'TrinityCore_master'"*
  commit timestamped to the second.
- `git ls-files` = **9 tracked files** (launcher, README, `.bat`, manifest, 5 zips); `find` for
  `*.cpp/*.h/*.hpp/*.c/*.cs` over the checkout and over every zip member = **0**.
- Same owner: `stevebone` (GitHub user `750058`). FCR is a standalone repo (`fork:false`), not a GitHub
  fork of StefalWoW; StefalWoW itself is a fork of `TrinityCore/TrinityCore`.

## 2. Repo identity and the packages

| field | `stevebone/FoundryCoreRepack` | `stevebone/StefalWoW` |
|---|---|---|
| description | `YATCR - Yet Another TrinityCore Repack` | `Forked from TrinityCore Open Source MMO Framework (Midnight 12.x)` |
| created / pushed | 2026-08-19 / 2026-10-04 | 2024-06-16 / 2026-10-04 |
| stars / forks | 3 / 1 | 10 / 4 |
| default branch | `main` | `master` |
| licence (API) | **null** | **gpl-2.0** |
| language | PowerShell | C++ |
| `fork` | false | true (parent `TrinityCore/TrinityCore`) |
| releases / tags | 0 / 0 | — |

`packages/` = five prebuilt Windows archives (SHA-256 in §3):

| zip | contents |
|---|---|
| `WorldServer.zip` 9.3 M | `worldserver.exe` + `worldserver.conf` + `worldserver.conf.d/*.conf` (11 files) |
| `BnetServer.zip` 1.3 M | `bnetserver.exe` + `bnetserver.conf` |
| `ServerLib.zip` 4.3 M | OpenSSL 3.3.1 (`libcrypto/libssl-3-x64.dll`), `libmysql.dll` (MySQL 9.7.1 client), `libmysql.lib`, a fork shim `openssl_ed25519.dll`, `bnetserver.{cert,key}.pem` |
| `Extractors.zip` 5.3 M | `mapextractor.exe`, `vmap4extractor.exe`, `vmap4assembler.exe`, `mmaps_generator.exe` (+ OpenSSL DLLs) |
| `SqlBase.zip` 4.8 M | the fork's whole `Sql/` tree (§5) |

The shipped `worldserver.conf` is a trimmed stock template (131 active keys, **all** present upstream); the
fork delta is entirely in `worldserver.conf.d/`. Its overlay exposes the fork-only subsystems that have no
upstream TrinityCore equivalent:

- **Housing** (`Housing.conf`, 8 keys: `Housing.Enable{Buy,Delete,Move}House`, neighbourhoods, tutorials).
- **Warband** (`Custom.conf` `Warband.StarterScenes.*` + `Sql/custom/{auth,characters,hotfixes}/Warband/`).
- **SocialClub / Trading Post** (`Social.conf` `Club.StreamHistory.*`, `Guild.Rename.*` +
  `Sql/custom/{characters,hotfixes}/SocialClub/`, `TradingPostClubFinder/`; the SQL header says ported from
  *RolePlay_Master*).
- **Support** tickets/bugs/suggestions; **AuctionHouseBot** (138 keys).
- **Followship bots** (`FollowshipBots.conf`, 43 keys) with a **separate `followship` database**
  (`FollowshipDatabaseInfo = "127.0.0.1;3307;trinity;trinity;followship"`) and **Followship GenAI**
  (`GenAI.conf`, 29 keys) pointing at a local llama.cpp server (`Provider=3`, `Port=8080`,
  `Endpoint=v1/chat/completions`, `Model=Qwen3-4B-Q4_K_M.gguf`).

Zip hashes: `BnetServer` `1f0d102c…`, `Extractors` `be2ef53f…`, `ServerLib` `f79313cd…`, `SqlBase`
`e2ea035a…`, `WorldServer` `bf3d8187…` (full digests in the session record).

## 3. The launcher (`FoundryCoreRepack.ps1`)

One 1522-line PowerShell script (sha256 `a99ffd416369dafa890da9176b38f59cc67344645d3d7ed6c64e792b2826ea3e`),
entered through `StartRepackNoAdminRights.bat:2`
(`powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0FoundryCoreRepack.ps1"`). Function map:

| function (lines) | role |
|---|---|
| `Write-Log` 32–78 · `Read-HostLog` 80–94 · `Show-Banner` 96–112 | logging / input / banner |
| `Read-Config` 114–130 · `Write-Config` 132–151 | `repack.conf` state (`ServerDataSetup`, `GenAISetup`, `GenAIEnable`) |
| `Download-File` 153–207 | HEAD-for-size + `Invoke-WebRequest`, 3 retries |
| `Parse-Manifest` 209–266 · `Compare-Manifest` 268–311 | INI manifest → section maps; NEW/CHANGED by version **string inequality** |
| `Get-SqlRelativePath` 313–347 | GitHub-raw-aware target path for `[sql]` URLs |
| `Invoke-PreExtractionHook` 349–374 | deletes existing `Sql/` and `Dep\mysql` before (re)extract |
| `Download-ZipFiles` 376–417 · `Download-SqlFiles` 419–444 · `Download-OtherFiles` 446–467 | per-section download + `Expand-Archive` |
| `Get-GdriveFileId` 469–488 · `Download-ParallelChunks` 490–670 · `Download-GdriveFile` 672–810 · `Download-GdriveFiles` 812–852 | Google-Drive downloader: 4 KB HTML-confirm detect, `uuid` scrape, `confirm=t&uuid=`, cookie propagation, HTTP-Range 4-chunk parallel download for files ≥10 MB |
| `Download-DataFiles` 854–920 | `[data]` entries with `[datamirror]` fallback |
| `Setup-GenAI` 922–1004 | optional llama.cpp download + flips `Followship.Bots.GenAI.Enabled = 0→1` in `GenAI.conf` |
| `Ensure-MySQLRunning` 1299–1356 | starts bundled `Dep\mysql\bin\mysqld.exe`, polls `mysql.exe -u root -proot -e "SELECT 1;"` |
| main 1006–1522 | install-vs-update, manifest compare, script self-update, changed-file download, data setup, GenAI, server menu, server-ops menu |

Notable mechanics / quirks:

- **Self-update:** if the remote `[script] FoundryCoreRepack` version ≠ the local `$scriptVersion`, it
  downloads `FoundryCoreRepack.ps1.new` and `Move-Item`s it over the running script, then exits for restart
  (lines 1077–1102).
- **Update model:** opaque `DDMMYYYY-NN` version tokens compared only for inequality; removals are never
  detected (only remote ids are iterated). The `[datamirror]` fallback is consulted for `[data]` ids only —
  `[datamirror] mysql` is dead config because `[gdrive]` has no mirror path (`[INFERENCE]`).
- **No SQL import:** the only MySQL-client calls are the `SELECT 1;` readiness probe; `SqlBase.zip` is
  expanded to `Sql/` and applying it is left to the user / the core's own updater.
- **Windows-only:** `.bat` entry, PowerShell 5.1+, every payload is a PE `.exe`/`.dll`, Windows path
  separators, `Start-Process`/`Get-Process mysqld`. **Verdict: reference-only** for our Linux/Docker stack —
  our `docker compose` + `stack.sh` + worldserver flow supersedes its install/update/start duties. The only
  reusable *ideas* are the single-file manifest + token-equality update model and per-artifact mirror
  fallback (design-level, not code).
- **Security-relevant (factual, not accusations):** execution-policy bypass; downloads and **runs** remote
  executables (extractors, servers, MySQL, llama) and overwrites its own running script; **no integrity
  verification** (no `sha256`/`Get-FileHash`/signature check — artifacts are trusted via HTTPS only);
  plaintext `root:root` DB credentials; sources are third-party hosts (raw.githubusercontent, github,
  drive.google.com, pcloud, dropbox).

## 4. The packages — binaries carry no source

Both servers are PE32+ x64 compiled artifacts; the embedded build identity and revision resolve to StefalWoW
(§1). No `.cpp/.h` in the checkout or in any zip. `ServerLib`/`Extractors` are the Windows runtime DLLs and
client-data extractors a repack user runs locally; the only interesting non-OS-specific item is the
fork-specific `openssl_ed25519.dll` shim (bnet Ed25519 auth on Windows; `[INFERENCE]`).

## 5. The SQL (`SqlBase.zip`) — the fork's `sql/` tree, two exceptions

Inventory: `custom/` 220 files / 38.8 MB · `updates/` 63 `.sql` (227 KB) · `base/` 5 dumps / 1.86 MB ·
`setup/` 2. Base dumps are plain `mysqldump 8.0.46` output; `custom/` is feature/zone-organised (world 200
files, hotfixes 7, characters 9, auth 4). Named systems: ChromieTime, SkyRiding, Warband, SocialClub,
TradingPost, Archeology (17 files), Delves, FSB/Followship, Events (Brewfest/Winterveil), per-class fixes,
and per-zone `world/World/**` (BFA/Zandalar 8.6 MB, BrokenIsles 7.7 MB, DragonIsles, EasternKingdoms,
Kalimdor, Midnight/Silvermoon, Pandaria, Zandalar/TheMotherlode).

### 5.1 Lineage — it *is* stefalwow's `sql/`, CRLF-exported

| tree | FCR | stefalwow | common | CR-normalised identical | differ | FCR-only | stef-only |
|---|---|---|---|---|---|---|---|
| `custom/` | 220 | 216 | 216 | **216** | **0** | **4** | 0 |
| `base/` | 6 | 6 | 6 | **6** | 0 | 0 | 0 |
| `updates/` | 64 | 52 | 52 | **52** | **0** | **12** | 0 |

Raw sha256 differs 0/216 only because FCR is **CRLF** and stefalwow **LF**; `diff -rq --strip-trailing-cr`
reports no differing file. **The only genuinely-new SQL vs stefalwow is 16 files:** the 4-file
**The Motherlode!!** set (`custom/world/World/Zandalar/TheMotherlode/*`, 282 KB — matches the HEAD commit
message; absent from stefalwow) and **12 recent `world/master` updates** (2026-09-28 → 2026-10-03). No new
ChromieTime/Warband/SocialClub/etc. content — those are byte-identical to stefalwow's. Newest files:
`updates/world/master/2026_10_03_03_world.sql`; newest dated custom `2026_09_17_03` (Archeology).

### 5.2 Relation to *our* tree

Our `trinitycore/sql/updates` and FCR's `updates` share the same update-ID stream: 59 common relative
paths, all CR-insensitively identical; FCR-only vs ours = 4 (`followship/2026_09_29_00_followship.sql` +
`2026_10_03_01/02/03_world.sql` hunter spell scripts); ours-only = 60 files (2026-09-23 → 2026-10-04).
`[INFERENCE]` both descend from the same upstream "tc updates" feed and ours is ahead after 2026-10-03.
**Chromie Time is already covered here** (`local_sql_fixes/world/2026_09_26_00_world_chromie_time.sql`
header: ported from this fork's `Systems/ChromieTime_world.sql`, re-verified against build 12.1.0.69875).

### 5.3 Port candidates vs our repo-tracked SQL

Counter-check = `grep -rli` over our `trinitycore/sql/**` + `local_sql_fixes/**`; `0` means **no tracked
file** carries the literal — the live DB (seeded from TDB) is *not* covered, and that is the confirming
step for every row.

| # | candidate | FCR file(s) | tracked-SQL hit | confirming check remaining |
|---|---|---|---|---|
| 1 | **Archeology system** | `Systems/Archeology/*` (17 f) + `characters|hotfixes/Archeology_*` | 0 | live DB `SHOW TABLES LIKE 'archaeology%'`; core schema/DB2 wiring |
| 2 | **The Motherlode!! (v1, map 1594)** | `World/Zandalar/TheMotherlode/*` (4 f, FCR-only even vs stefalwow) | entrance trigger only | live DB map-1594 spawns/loot; the fork's boss/instance **C++** |
| 3 | **Warband** | `auth/characters/hotfixes/Warband/*` + `world/Systems/Warband` | 0 | live `warband_*` tables + C++ support |
| 4 | **SocialClub** | `characters/SocialClub` + `hotfixes/SocialClub` | 0 | live `social_club*` tables |
| 5 | **Trading Post** | `characters/TradingPostClubFinder` + `world/Systems/TradingPost` | 0 | live `trading_post*`/club-finder tables |
| 6 | **Skyriding tables** | `hotfixes/SkyRiding/Tables.sql` + 2 | 0 | live `drive_*` tables |
| 7 | **Delves** (Atal'Aman/The Shadow Enclave) | `world/Delves/*` + `hotfixes/Delves/*` | partial (tracker/LFG entrance) | live `delves_season` + map-2962 spawns; C++ `instance_atal_aman_delve` |
| 8 | **World events** (Brewfest/Winterveil) | `Events/Brewfest/Brewfest_1.sql` 1.08 MB + Winterveil | 0 | live event spawn rows / `game_event` times |
| 9 | **Bulk zone spawn dumps** | BFA/Zandalar 8.6 MB, BrokenIsles 7.7 MB, DragonIsles, Pandaria | partial/incidental | live `creature`/`gameobject` counts per map |
| 10 | **FCR-only updates** | `followship/2026_09_29_00` + 3 hunter-spell world files | 0 (in SQL *and* our src) | inert without the fork's C++ script bindings + FSB DB |

**[INFERENCE]** our live world DB may already hold zone spawns/loot from the upstream TDB base even where no
repo file carries them, so #9 (and the loot half of #2) must not be called a gap on tracked-SQL absence
alone.

## 6. Licence

`README.md` claims *"released under the GPL-2.0 license. See [COPYING](COPYING)"*, but **no `COPYING`/`LICENSE`
exists** in the checkout or in any zip, and the GitHub API reports `license: null`. StefalWoW **is** GPL-2.0
with a real `COPYING`. The SQL files carry **no licence header** (the few `Source:` comments are informal:
`SkyRiding.sql` → *TrinityCore Master (Retail)*; three class files → *RetailCore && DoomCore && StefalWoW*;
Archeology → *Ported from evry/master-track/archaeology … PROVISIONAL-FROM-FORK*). Repackaging GPL-2.0-derived
binaries without the licence text or a source offer is the classic repack compliance gap — an observation,
not legal advice.

## 7. What this means for us

- **The core is the `stefalwow` mine** (already held and mined); this repack adds no source.
- **The SQL is stefalwow's `sql/`, refreshed CRLF, plus 16 new files** — of which the only content the
  stefalwow mine did not already carry is **The Motherlode!!** (4 files, map 1594) and 12 recent world
  updates. So this mine's marginal SQL value over `stefalwow` is small and specific.
- **The genuine values** are: (a) the fork's **config overlay** describing the subsystems StefalWoW adds
  (Housing, Warband, SocialClub/TradingPost, Support, Followship bots + GenAI) — useful as *what the fork
  expects*, for the StefalWoW findings; and (b) the **port-candidate list in §5.3**, which is where any work
  would start (each needs the live-DB confirming check before it is a real gap).
- **The launcher is reference-only** — Windows-bound; its design is superseded by our Docker flow.

**Next steps (recommendation).** Treat §5.3 as the candidate list; the two with the strongest
"tracked-SQL absent (likely also live-absent)" signal and an in-repo reason to want them are **Archeology**
(item 1) and **Warband** (item 3), with **The Motherlode!!** (item 2) following only if the fork's boss C++
exists to port. Each is a `local_sql_fixes/` migration authored from the FCR file + a `wow_slice` acceptance
run, exactly like the TDB spawn-port pipeline (`tools/tdb-port`). Nothing here is scheduled until the user
picks a target.

---

## 8. Outcome — the mine was dropped (2026-10-04)

The follow-up audit the same day found the §7 reading was *stale in FCR's favour*: the `stefalwow`
mirror was fast-forwarded `def0367395 -> 33d5265bc037` (the revision FCR's `worldserver.exe` embeds),
so the held mine now carries FCR's entire 16-file "new" delta — the four Motherlode SQL files *and* the
Motherlode boss/instance C++ (`src/server/scripts/Custom/Zandalar/TheMotherlode/`) — and every config key
FCR's overlay names (`Warband.StarterScenes.*`, `Club.StreamHistory.*`, `Guild.Rename.*`) is defined in
stefalwow's own `worldserver.conf.dist`. FCR therefore has **no unique content at all**: its `SqlBase` is
stefalwow's `sql/`, its binaries carry no source, and its launcher is Windows-bound (superseded by our
Docker flow). The read-only mine was deleted and dropped from `wow_framework`'s `cores` registry the same
day; the port source for roadmap item 342 is the **`stefalwow` mine**, and this file stays as the record
of the dropped mine and its §5.3 candidate map.
