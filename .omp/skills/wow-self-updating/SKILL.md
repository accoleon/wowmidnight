---
name: wow-self-updating
description: The self-updating scripts (TrinityCore code/image, image build, TDB content, client patch). Read when updating the stack.
---

## Self-updating

Helper scripts cover the independent update streams. All are idempotent and safe to
re-run; none of them touch `data/`. `./build-trinitycore.sh` compiles the server image,
`./update-trinitycore.sh` orchestrates source-update + rebuild, `./update-tdb.sh` handles
TDB content releases, and `./update-client.sh` covers the game client itself.

### 1. TrinityCore code + image — `./update-trinitycore.sh`

```bash
./update-trinitycore.sh              # git pull source + rebuild local image, report only
./update-trinitycore.sh --restart    # ...then `docker compose up -d`
./update-trinitycore.sh --skip-build # only fetch source, don't rebuild
```

It delegates compilation to `./build-trinitycore.sh`, which uses
`docker/Dockerfile.trinitycore` (the CircleCI-equivalent two-stage build). See
*What was done → 1b* for the build details.

What `update-trinitycore.sh` does:
1. `git fetch` + fast-forward `trinitycore/` to `origin/master` (aborts on local changes).
2. Runs `./build-trinitycore.sh --tag trinitycore/trinitycore:local` to compile the
   updated tree into a fresh image (BuildKit + ccache make rebuilds fast).
3. Prints the source HEAD and the image's baked-in commit (`worldserver --version`);
   with a local build these match by construction (no more Docker Hub lag).
4. Reads the TDB filenames expected by the image out of the worldserver binary and
   checks they exist under `tdb/`.
5. With `--restart`, recreates the two server containers
   (`docker compose up -d --force-recreate worldserver bnetserver`) so they pick up the
   new image and the worldserver auto-updater applies the new `sql/updates/*` queries
   (auth/characters/world/hotfixes). The force-recreate matters because Compose only
   tracks the image *tag*, not its digest, so a plain `up` would leave the old container
   running after a rebuild.

### 1b. Compile the server image — `./build-trinitycore.sh`

```bash
./build-trinitycore.sh                       # Release, all cores, ccache on
./build-trinitycore.sh -j 16                # limit parallel jobs
./build-trinitycore.sh --build-type Debug   # debug build
./build-trinitycore.sh --no-cache            # ignore Docker layer cache
./build-trinitycore.sh --tag my/tc:test     # custom tag
```

Builds `docker/Dockerfile.trinitycore` against the current `trinitycore/` working tree
and tags both `trinitycore/trinitycore:local` and `trinitycore/trinitycore:<short-commit>`.
Because `docker-compose.yml` also declares a `build:` stanza, `docker compose build` and
`docker compose up --build` are equivalent ways to (re)build the image.

### 2. TDB content release — `./update-tdb.sh`

```bash
./update-tdb.sh              # download latest matching TDB, extract, update compose
./update-tdb.sh --reset-db   # ...then wipe ./mysql and auto-populate (DESTRUCTIVE)
```

What it does:
1. Reads the expected `TDB_full_world_*.sql` / `TDB_full_hotfixes_*.sql` names from the
   image binary and derives the branch prefix (currently `1210` = 12.1.x Midnight).
2. Queries the GitHub releases API for the newest `TDB<prefix>.*` tag and downloads its
   `.7z` into `tdb/` (skipped if already present).
3. Extracts with `7z` and edits the two bind mounts in `docker-compose.yml` to the new
   filenames (backup written to `docker-compose.yml.bak`).
4. `--reset-db` prompts for confirmation, stops the stack, moves `mysql/` to
   `mysql.bak.<timestamp>`, and starts it again so the empty DBs are auto-populated
   from the new baseline.

**Important:** the full TDB is only imported when a database is *empty*. A running
server receives new content through the image's incremental `sql/updates` (step 1), so you
normally only use `update-tdb.sh` when standing up a fresh world or deliberately resetting.

### Client patch updates

A retail client patch changes `dbc/maps/vmaps`; regenerate them (and the mmaps) afterwards.
The client lives in a Steam Proton prefix (app id `3138993175`,
`"World of Warcraft: Battle.net"`); the extractors read `./client`, a **writable** btrfs
reflink copy of it (required because CascLib opens `.build.info` `O_RDWR` and the tools
must not touch the live game install).

```bash
./update-client.sh --check          # show live vs ./client build, change nothing
./update-client.sh --test           # reflink Data/ + Wow.exe, then smoke-test CASC
./extract-client-data.sh            # re-extract dbc/maps/vmaps + regenerate mmaps
```

`update-client.sh` reflinks (`cp -a --reflink=always`) the whole `Data/` store from the
prefix into `./client/Data`, plus `.build.info`, `_retail_/Wow.exe`, its required
`_retail_/wow_loader.dll` (they must match; see *Issues* #4) and the root launcher/db
files. Because it is copy-on-write, all unchanged 125 GB stays physically
shared with the live client — only metadata and changed blocks are new. Local launcher
customisations under `_retail_/` (e.g. `Burralis Game Launcher.exe`, `login.txt`) are
left untouched. The script prints `btrfs filesystem du` and a `filefrag` sample so the
shared-extent behaviour is visible.

---

