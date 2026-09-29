---
name: wow-self-updating
description: Self-updating scripts — TrinityCore code/image, image build, TDB content, client patch. Read when updating the stack.
---

## Self-updating

Four idempotent streams; none touch `data/`.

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
./update-client.sh --check          # live vs ./client build, change nothing
./update-client.sh --test           # reflink Data/ + Wow.exe, smoke-test CASC
./extract-client-data.sh            # re-extract dbc/maps/vmaps, regenerate mmaps
```

`update-client.sh` reflinks (`cp -a --reflink=always`) `Data/`, `.build.info`, `_retail_/Wow.exe` +
matching `_retail_/wow_loader.dll` (`skill://wow-history-issues`) and the root launcher/db files into
`./client/Data`; CoW keeps the unchanged 125 GB shared with the live client, and `_retail_/`
customisations (`Burralis Game Launcher.exe`, `login.txt`) stay untouched.
It prints `btrfs filesystem du` and a `filefrag` sample.

---
