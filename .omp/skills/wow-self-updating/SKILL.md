---
name: wow-self-updating
description: Self-updating scripts — TrinityCore code/image, image build, TDB content, client patch. Read when updating the stack.
---

## Self-updating

Four idempotent streams; only the client-patch stream touches `data/` (item 534: snapshot + stamp).

**One command for a client patch / core update: `tools/selfupdate/selfupdate [--dry-run] [--stop-live]`** - one
`ok|skip|do` line per step, safe to re-run: client refresh (skip when `./client` == the Steam build) -> extract
image (`trinitycore/trinitycore:extract-<build>` == the source ref, default `exp/mmapsfast535` = upstream + the fast
tools, else `build-trinitycore.sh --no-framework --rev <sha>`; item 535) -> extract (reflink snapshot
`data.pre-<old build>`, `mapextractor_fast -t 8`, incremental `mmaps_generator_fast` from the snapshot's
`mmaps/.inputs.tsv`, DB2 layout gate, `jdupes -B` dedupe, fs delta) ->
`stack.sh template --client-only`. It then prints the manual remainder: the bots rebase (`framework/work.sh rebase`
in the main checkout, then `publish`, the image build and promotion - no slice, no roadmap item; user 2026-10-20), `./update-client.sh --check` for lagging
constants, promotion, and an explicit `./stack.sh template` for the DB template.

### 1. TrinityCore code + image — `./update-trinitycore.sh`

```bash
./update-trinitycore.sh              # pull source + rebuild image, report only
./update-trinitycore.sh --restart    # ...then `docker compose up -d`
./update-trinitycore.sh --skip-build # fetch source only
```

1. `git fetch` + fast-forward `trinitycore/` to `origin/master` (aborts on local changes).
2. `./build-trinitycore.sh --tag trinitycore/trinitycore:local` → fresh image from the updated
   tree (`docker/Dockerfile.trinitycore`; BuildKit + ccache).
3. Prints source HEAD and the image's baked-in commit (`worldserver --version`), equal by
   construction.
4. Reads the TDB filenames the image expects from the worldserver binary, checks them under `tdb/`.
5. `--restart` recreates both containers (`docker compose up -d --force-recreate worldserver
   bnetserver`) so the new image is picked up and the auto-updater applies the new `sql/updates/*`
   (auth/characters/world/hotfixes); Compose tracks only the image *tag*, not its digest, so a plain
   `up` keeps the old container.

### 1b. Compile the server image — `./build-trinitycore.sh`

Defaults: Release, all cores, ccache on; flags `-j 16`, `--build-type Debug`, `--no-cache`,
`--tag my/tc:test`. Builds `docker/Dockerfile.trinitycore` against `trinitycore/`, tagging
`trinitycore/trinitycore:local` + `trinitycore/trinitycore:<short-commit>`.

### 2. TDB content release — `./update-tdb.sh`

```bash
./update-tdb.sh              # download latest TDB + repoint compose
./update-tdb.sh --reset-db   # + wipe ./mysql and auto-populate (DESTRUCTIVE)
```

1. Reads the expected `TDB_full_world_*.sql` / `TDB_full_hotfixes_*.sql` names from the image
   binary; branch prefix `1210` (= 12.1.x Midnight).
2. Newest `TDB<prefix>.*` tag from the GitHub releases API — downloads its `.7z` into `tdb/`
   (skipped if present), extracted with `7z`.
3. Edits the two `docker-compose.yml` bind mounts to the new filenames (backup
   `docker-compose.yml.bak`).
4. `--reset-db` prompts, stops the stack, moves `mysql/` to `mysql.bak.<timestamp>`, restarts so
   the empty DBs auto-populate from the new baseline.

**Important:** the full TDB imports only into an *empty* database; a running server gets content via
the image's incremental `sql/updates` (step 1) — `update-tdb.sh` is for a fresh world or a reset.

### Client patch updates

A retail client patch changes `dbc/maps/vmaps` — regenerate them (and the mmaps). The client lives
in a Steam Proton prefix (app id `3138993175`, `"World of Warcraft: Battle.net"`); the extractors
read `./client`, a **writable** btrfs reflink copy, because CascLib opens `.build.info` `O_RDWR`.

```bash
./update-client.sh --check          # live vs ./client build + addon drift, plus data/BUILD, the client-template
                                    # build, WowTestHarness Interface, wowdb2 tables; changes nothing
./update-client.sh --test           # reflink Data/ + AddOns/ + Wow.exe, smoke-test CASC
./extract-client-data.sh            # skip when data/BUILD == the client build; else snapshot, extract, dedupe
./extract-client-data.sh --help     # --image --no-snapshot --no-dedupe --force --full --skip-layout-gate --stop-live --dry-run
./stack.sh template --client-only   # refresh only the client template (reflink; skip when the build matches)
```

`update-client.sh` reflinks (`cp -a --reflink=always`) `Data/`, `_retail_/Interface/AddOns/`,
`.build.info`, `_retail_/Wow.exe` + matching `_retail_/wow_loader.dll` (the `wow-history-issues` skill)
and the root launcher/db files into `./client`; CoW keeps the unchanged 125 GB shared with the live
client.

`Data/` and the addon tree are replaced **wholesale** — the live client is the authority, so an addon
it gained, updated or removed is reflected here on the next run, and an addon tree the source does not
have is removed from the copy. Nothing is overlaid: `./client` carries no addon of its own, because
this tree is the *user's* copy (the extraction source and the base a slice's client is cloned from).
The test addon `WowTestHarness` is **per-slice** — `stack.sh install_client_addons` / `./client.sh
<slice> addon install` copy `tools/client-testing/addons` into a *slice's* `Interface/AddOns`
(the `wow-client-slice` skill), never into `./client`. `--check` reports the two addon counts and the
`+added -removed` delta an update would apply. Other `_retail_/` customisations (`Burralis Game
Launcher.exe`, `login.txt`) stay untouched — `./client/_retail_/WTF/` in particular, so the
account/saved-variables state survives a refresh. It prints `btrfs filesystem du` and a `filefrag`
sample.

---

**`data/BUILD` stamp** (written by `extract-client-data.sh` on success; `key=value`, only `build=` is read, a bare
number works too): `build=70391`, `previous_build=`, `extractor_image=`, `extractor_image_id=`, `extractor_rev=`, `extractor_base=` (upstream sha the extractor source sits on), `extractor_tools=`,
`mmaps_mode=` (incremental|full|stock), `mmaps_prev=`, `mmaps_incremental=reused=N built=M`, `layout_gate=`, `extracted=`, `snapshot=`. Write one by
hand with `printf 'build=70391\n' > data/BUILD`. The default extractor image is `extract-<build>`
(`vanilla-image.sh [--ref REF] [--vanilla]`; the framework `:local` image is the old core after a core update).
**Base rule (item 534 gap 11):** the extract ref must sit on the current `origin/master` (a core update changes
map_extractor + the DB2 structures). When `merge-base <ref> origin/master` != origin/master, the image build rebases the ref's
own commits onto origin/master in a scratch worktree (`$REBASE_SCRATCH`, default `<runtime>/mmapbench/rebase-<ref>-<up>`;
the trinitycore checkout, its HEAD and `bots` are never touched) and builds from the result. Decision: the original ref stays
untouched; the result is the NEW branch `<ref>-on-<upstream short>` (reused while the ref sha is unchanged, so the image
check stays idempotent) and the fork push command is printed, never run (`GIT_SSH_COMMAND='ssh -i ~/.ssh/id_ed25519
-o IdentitiesOnly=yes' git -C trinitycore push git@github.com:accoleon/TrinityCore.git <branch>`). A conflict aborts the
rebase, removes the scratch worktree, lists the conflicting paths and exits 1: rebase the ref by hand / in a slice.
`--check` / `--print-rev` rebase nothing and report `base: current | needs rebase onto <sha> | rebased -> <sha>`
(`needs rebase` counts as not current, so `selfupdate` plans the image step).
`extract-client-data.sh --dry-run` predicts `mmaps=` from what the snapshot will contain (data/mmaps/.inputs.tsv when the
snapshot is taken now, the existing snapshot's sidecar when it is kept), matching the real run.
Stage 1 clears `dbc/ gt/ cameras/` first (upstream never overwrites them); stage 4 `--incremental` digests cover changed
Map.db2/LiquidType rows, parent maps, .map/.vmtile/.vmo (G9), so changed maps regenerate; `--full` forces a full build.
After stage 1 `wowdb2 check` over `data/dbc/enUS` gates the stamp (it covers the tables in `tables.py`, not every store;
regenerate with `gen_tables.py` after a core update, or `--skip-layout-gate`). Extraction refuses while a container
mounts `data/` unless `--stop-live` (stops `wowmidnight-worldserver` only). Per-stage stamps
`data/.stage.<build>.<n>` let a re-run resume; `--force` redoes everything.
