---
name: wow-history-issues
description: Resolved startup/login issues: CASC `:ro` bind mount, 3.3.5-only Docker wiki, DBUpdater stdin prompt, stale wow_loader.dll startup hang, remapped ports + SMSG_CONNECT_TO; read for login/startup/world-connection errors.
---

## Issues & resolutions

### 1. CASC storage failed to open on a `:ro` bind mount
**Symptom:** `mapextractor`: `Error opening casc storage '/wowclient/Data': FILE_NOT_FOUND` /
`No locales detected`.
**Diagnosis:** `strace`: `openat(AT_FDCWD, "/wowclient/.build.info", O_RDWR) = -1 EROFS (Read-only file
system)` - CascLib's `O_RDWR` build-file probe fails on `:ro`, so it reports
`FILE_NOT_FOUND`.
**Fix:** a **writable btrfs reflink (CoW) copy**, not a mount:
`cp -a --reflink=auto <client>/.build.info <client>/Data client/` (~0.24 s for 125 GB, blocks shared;
`df` shows 0 consumed).

### 2. Official Docker wiki is only for 3.3.5
`authserver`, `mysql:5.7`, configs at `/home/circleci/project/bin/check_install/etc` - none apply to
master; adapted: `bnetserver`, MySQL 8.0, `/configs` via `-c`, `/trinity/data`.

### 3. Auto-updater prompt
`DBUpdater::Create` asks on stdin before creating a database, but the init script pre-creates the four
schemas: the prompt is never reached, population is non-interactive.

### 4. Client 12.1.0.69875 startup hang (`wow_loader.dll`)
**Symptom:** the Burralis launcher (`Burralis Game Launcher.exe`, non-Steam Proton shortcut, prefix
`compatdata/3631701727`): `Starting WoW client...` / `Refreshing client data...`, then hung at
`Waiting for game process...` (UI: `Waiting for client initialization...`); `Wow.exe` ran but wrote no `Logs/*.log` or `Data/` files.
**Root cause:** `Wow.exe` statically imports `Wow_loader.dll` (a matched pair); the 2026-09-20
`update-client.sh` refresh reflinked build-69875 `Wow.exe` but not `wow_loader.dll`; the Sep 12
(69814-era) loader stayed in `./client/_retail_/`. The mismatch hangs the client before it initialises
logging.
**Fix:** reflink the live prefix's matching `wow_loader.dll`
(`compatdata/3138993175/.../World of Warcraft/_retail_/wow_loader.dll`, 41,009,360 bytes) into
`./client/_retail_/`, and make `update-client.sh` reflink it alongside `Wow.exe`; then `[Version URL 1] Patching...` …
`Done :) You can login now.`, fresh `Logs/`.

### 5. Remapped ports + Enter-World hang on `SMSG_CONNECT_TO` (2026-09-21)
**Context:** the AzerothCore stack keeps `3306`, `8081`, `8085`; `docker-compose.yml` remapped the host
side to `3307`/`8181`/`8185`.
**Symptom:** login and character select worked, but **Enter World** hung at ~70%:
`account.online` stayed `1`, no `characters.online` row, no `account onlinelist` player; worldserver
idle (~0.4% CPU), silent after the character-list opcodes.
**Root cause:** `WorldSession::SendConnectToInstance`
(`src/server/game/Handlers/CharacterHandler.cpp`) sends `SMSG_CONNECT_TO` with **`auth.realmlist.address`
+ `WorldServerPort`**; the client reached `192.168.1.120:8085` (after the remap the *AzerothCore*
worldserver, not TrinityCore) and hung. The character list had used the realmlist port (`8185`), so
only post-char-select failed.
**Fix:** advertised port = published host port: `WorldServerPort = 8185` (was `8085`,
`configs/worldserver.conf`, compose `8185:8185`); `LoginREST.Port = 8181` (was `8081`,
`configs/bnetserver.conf`, compose `8181:8181`); `auth.realmlist.port = 8185` (was `8085`); internal
`3306` via compose DNS `db:3306`.
Verified: enters world, AzerothCore unaffected.
