---
name: wow-self-updating
description: Self-updating scripts — TrinityCore code/image, image build, TDB content, client patch and data extraction, third-party reference cores. Read when updating the stack or the third-party cores.
---

## Self-updating

Four idempotent streams; only the client-patch stream touches `data/` (a new `data-<build>` + `data/BUILD` stamp).
Each script documents itself: run it with `--help` (or `--check` / `--dry-run`) rather than copying its
flags here.

**One command for a client patch / core update: `tools/selfupdate/selfupdate [--dry-run] [--stop-live]`** -
one `ok|skip|do|stop` line per step, safe to re-run: fetch upstream -> client refresh (the full refresh on a
new build; an addon-only refresh when only the Steam client's addons differ) -> core gate -> wowdb2 tables ->
extractor image -> extract -> `stack.sh template --client-only` (the same addon rule for the template). When an extract is due
the core gate stops (exit 3) until `origin/master` knows the client build (a `build_info` row) and `bots`
sits on `origin/master`; the bots rebase is `framework/work.sh rebase` in the main checkout (no slice, no
roadmap item), then re-run. The tables step regenerates `dev-tools/wowdb2/wowdb2/tables.py` from `bots`' own
DataStores headers, so the extract's layout gate checks the new client against the rebased core. It then
prints the manual remainder: `publish`, the framework image build, committing a regenerated `wowdb2/wowdb2/tables.py`,
`./update-client.sh --check` for lagging build-specific constants, promotion, and an explicit
`./stack.sh template` for the DB template.

### 1. TrinityCore code + image — `./update-trinitycore.sh`

Fast-forwards `trinitycore/` to `origin/master` (aborts on local changes), rebuilds the image with
`./build-trinitycore.sh` (`docker/Dockerfile.trinitycore`; BuildKit + ccache), prints the source HEAD and
the image's baked-in commit (equal by construction) and checks the TDB filenames the image expects
under `tdb/`. `--skip-build` fetches only; `--restart` recreates both server containers so the new image
is picked up and the auto-updater applies the new `sql/updates/*` (Compose tracks the image *tag*, not
its digest, so a plain `up` keeps the old container). `--restart` is a live restart: the main session
only, with the restart procedure in `docs/operations.md`. It reports `bots` drift; `--rebase-bots`
rebases; `--no-framework` builds vanilla upstream.

### 1b. Compile the server image — `./build-trinitycore.sh`

Builds `docker/Dockerfile.trinitycore` against `trinitycore/`, tagging `trinitycore/trinitycore:local`
and `trinitycore/trinitycore:<short-commit>`. Flags: `--help`.

### 2. TDB content release — `./update-tdb.sh`

Reads the expected `TDB_full_world_*.sql` / `TDB_full_hotfixes_*.sql` names from the image binary
(branch prefix `1210` = 12.1.x Midnight), downloads the newest matching release into `tdb/`, and repoints
the two compose bind mounts (backup `docker-compose.yml.bak`). `--reset-db` is **destructive** (moves
`mysql/` aside and repopulates).

The full TDB imports only into an *empty* database; a running server gets content from the image's
incremental `sql/updates` (step 1) — `update-tdb.sh` is for a fresh world or a reset.

### 3. Third-party reference cores — `tools/framework/framework cores pull`

The only way to update `third-party-cores/`. It knows each checkout's upstream and branch, including
the **nested module repo `azerothcore-wotlk/modules/mod-playerbots`**, which a git loop over
`third-party-cores/*/` misses. It also writes the `.pull-log.jsonl` ledger that `cores mine` reads.
`cores status` fetches and reports without changing anything.

The checkouts and their upstreams are the `CORES` list in
`tools/framework/lib/wow_update_third_party_cores.ts`. `third-party-cores/CataclysmPreservationProject` is The
Cataclysm Preservation Project's TrinityCore (4.3.4, `master`, blob:none): the Cataclysm-era instance scripts,
boss scripts and their spawn-group / SmartAI SQL (`sql/old/custom`, `sql/updates/world/4.3.4`) that TrinityCore
master lacks for the Cataclysm dungeons. `third-party-cores/wow-midnight-server` is RomanKern89's TrinityCore 12.0.7
server (`main`, full history): its `bots/src/pbot_*` fake-player bots are socket-less `Player` objects on the same
client generation as ours, read for comparison and never built.

### Versions and rollback - `tools/versions/versions`

`client`, `data` and `stacks/client-template/client` are links to per-build directories (`client-<build>`,
`data-<build>`). `update-client.sh`, `extract-client-data.sh` and `stack.sh template --client-only` write a
new build into its own directory and flip the link; the previous build stays whole. A **version**
(`$RUNTIME_ROOT/versions/<id>.json`) names what live ran: the three builds, the server image (tagged
`trinitycore/trinitycore:version-<id>`), the `bots` sha and a reflink copy of the live datadir
(`mysql-<id>`). `selfupdate --stop-live` takes one before a client patch, an extract or a bots rebase
(`--no-version` skips it). The newest two versions are kept, plus the one live runs; `prune` deletes every
build directory none of them uses.

```bash
tools/versions/versions status                    # links, live image/bots, versions
tools/versions/versions rollback <id> --dry-run   # the plan
tools/versions/versions rollback <id>             # stop live, keep the state being left as a new version, flip
                                                  # the links, retag :local, restore the datadir, reset bots (newer
                                                  # tip -> hold/rollback-<sha>), publish the bundle (skipped when bots lacks
                                                  # origin/master; a failed publish only warns), start, watch
```

A rollback is a live restart (main session, with the user's go-ahead). Rolling forward is `rollback` to the
version the rollback printed.

### Client patch updates

A retail client patch changes `dbc/maps/vmaps` — regenerate them (and the mmaps). The client lives in a
Steam Proton prefix (app id `3138993175`); the extractors read `./client`, a **writable** btrfs reflink
copy, because CascLib opens `.build.info` `O_RDWR` (a `:ro` mount fails with `FILE_NOT_FOUND`).

```bash
./update-client.sh --check          # live vs ./client build + addon drift, data/BUILD, the client-template build,
                                    # WowTestHarness Interface, wowdb2 tables; changes nothing
./update-client.sh --test           # reflink Data/ + AddOns/ + Wow.exe, smoke-test CASC
./update-client.sh --addons-only    # same build: refresh only _retail_/Interface/AddOns/ from the Steam client
./extract-client-data.sh --help     # skip when data/BUILD == the client build; else a new data-<build>, extract, dedupe
./stack.sh template --client-only   # refresh only the client template (reflink; skip when the build matches)
```

`update-client.sh` reflinks (`cp -a --reflink=always`) `Data/`, `_retail_/Interface/AddOns/`,
`.build.info`, `_retail_/Wow.exe` **and its matching `_retail_/wow_loader.dll`** (a mismatched pair hangs
the client before it initialises logging), and the root launcher/db files into `./client`; CoW keeps the
unchanged 125 GB shared with the live client.

`Data/` and the addon tree are replaced **wholesale** — the live client is the authority, and
`./client` carries no addon of its own (it is the extraction source and the base a slice's client is
cloned from). The test addon `WowTestHarness` is **per-slice** (`stack.sh install_client_addons` /
`./client.sh <slice> addon install`; the `wow-client-slice` skill), never in `./client`. Other `_retail_/`
customisations (`Burralis Game Launcher.exe`, `login.txt`, `WTF/`) stay untouched.

An addon change without a client patch is caught by `selfupdate`: step 1 compares `./client`'s AddOns tree
with the Steam client's (path, size, mtime) and runs `update-client.sh --addons-only`; step 6 compares
`stacks/client-template/client`'s with `./client`'s and refreshes only the template's addons. Neither takes a
version or stops live.

### Extraction rules

- **`data/BUILD`** is written by `extract-client-data.sh` on success (`key=value`; only `build=` is read,
  so `printf 'build=<N>\n' > data/BUILD` works). The other keys record the extractor image/rev, mmaps mode
  and snapshot.
- **The extractor image** is `trinitycore/trinitycore:extract-<build>`, built by
  `tools/selfupdate/vanilla-image.sh` (`--help`); the framework `:local` image is the old core right after
  a core update, so it is never the extractor.
- **The extract ref must sit on the current `origin/master`** (a core update changes map_extractor and the
  DB2 structures). When `merge-base <ref> origin/master` is not `origin/master`, the image build rebases
  the ref's own commits onto it in a scratch worktree (`$REBASE_SCRATCH`; the trinitycore checkout, its
  HEAD and `bots` are never touched) and builds from the result: the new branch `<ref>-on-<upstream
  short>`, with the fork push command printed, never run (the recipe is in `wow-packaging`). A conflict
  aborts, removes the scratch worktree, lists the paths and exits 1: rebase the ref by hand or in a
  slice. `--check` / `--print-rev` rebase nothing and report `base: current | needs rebase onto <sha> |
  rebased -> <sha>`.
- **Layout gate.** After stage 1, `wowdb2 check` over `data/dbc/enUS` gates the stamp; it covers the
  tables in `tables.py`, which `selfupdate` regenerates from `bots` before it extracts (or `--skip-layout-gate`).
- **Live safety.** Extraction refuses while a container mounts `data/` unless `--stop-live` (stops
  `wowmidnight-worldserver` only). Per-stage stamps `data/.stage.<build>.<n>` let a re-run resume;
  `--force` redoes everything; `--full` forces a full mmaps build over the incremental default.
