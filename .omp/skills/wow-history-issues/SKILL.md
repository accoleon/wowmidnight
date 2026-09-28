---
name: wow-history-issues
description: Issues encountered and their resolutions (CASC read-only bind mount, official Docker wiki, client startup hang, remapped ports). Read when diagnosing startup, login or world-connection errors.
---

## Issues encountered & resolutions

### 1. CASC storage failed to open on a read-only bind mount (major)
**Symptom:** `mapextractor` printed
`Error opening casc storage '/wowclient/Data': FILE_NOT_FOUND` / `No locales detected`,
even though the client was complete and readable.

**Diagnosis:** ran the extractor under `strace` inside a throwaway container. The real
failure was:
```
openat(AT_FDCWD, "/wowclient/.build.info", O_RDWR) = -1 EROFS (Read-only file system)
```
CascLib opens `.build.info` with `O_RDWR` while probing for the build file. On a
`:ro` bind mount even opening an existing file for read-write returns `EROFS`, so CascLib
never finds the build file and reports `FILE_NOT_FOUND`.

**Fix:** use a **writable btrfs reflink (CoW) copy** of the client instead of a read-only
mount. `cp -a --reflink=auto <client>/.build.info <client>/Data client/` finished in
~0.24 s for 125 GB because the blocks are shared; `df` confirms no real space consumed.
The original Proton client is left untouched.

### 2. Official Docker wiki is only for 3.3.5
The published compose example uses `authserver`, `mysql:5.7` and mounts configs to
`/home/circleci/project/bin/check_install/etc`, none of which apply to master. Adapted to
`bnetserver`, MySQL 8.0, config at `/configs` passed via `-c`, data at `/trinity/data`.

### 3. Auto-updater prompt
`DBUpdater::Create` asks on stdin before creating a database. Because the init script
pre-creates the four schemas, the prompt is never reached; population runs non-interactively.

### 4. Client 12.1.0.69875 hung at startup via Burralis launcher (stale `wow_loader.dll`) (2026-09-20)
**Symptom:** the Burralis launcher (`Burralis Game Launcher.exe`, a non-Steam shortcut run
through Proton, prefix `compatdata/3631701727`) printed `Starting WoW client...` /
`Refreshing client data...` and then hung at `Waiting for game process...` (and, from the
UI, `Waiting for client initialization...`). `Wow.exe` was running but wrote no
`Logs/*.log`, opened no `Data/` files and made no network connections.

**Root cause:** `Wow.exe` statically imports `Wow_loader.dll` — the two are a matched
pair from the same client build. The 2026-09-20 `update-client.sh` refresh reflinked the
new `Wow.exe` (build 69875) but not `wow_loader.dll`, leaving the Sep 12 (69814-era)
loader in `./client/_retail_/`. The mismatched pair makes the client hang before it even
initialises logging, so the launcher's loader/injection handshake never completes.

**Fix:** reflink the live prefix's matching `wow_loader.dll`
(`compatdata/3138993175/.../World of Warcraft/_retail_/wow_loader.dll`, 41,009,360 bytes)
into `./client/_retail_/`, and teach `update-client.sh` to always reflink it alongside
`Wow.exe`. After the fix the launcher reached `[Version URL 1] Patching...` …
`Done :) You can login now.` and the client wrote fresh `Logs/` and loaded.

### 5. Remapped Midnight ports + Enter-World hang on `SMSG_CONNECT_TO` (2026-09-21)
**Context:** The Midnight stack had to run at the same time as a separate AzerothCore
WotLK stack (`/home/accoleon/WoWWrath/azerothcore-wotlk`) that already owned host ports
`3306`, `8081` and `8085`. Midnight's ports were remapped on the **host side** of
`docker-compose.yml` to `3307`/`8181`/`8185`, and `auth.realmlist.port` was set to `8185`.

**Symptom:** login and character-select worked, but clicking **Enter World** hung at ~70%
loading and the character never entered the world. `account.online` stayed `1` with no
`characters.online` row and no player in `account onlinelist`; the worldserver stayed idle
(~0.4% CPU) and logged nothing after the character-list opcodes.

**Root cause:** On Enter World, `WorldSession::SendConnectToInstance`
(`src/server/game/Handlers/CharacterHandler.cpp`) sends the client a `SMSG_CONNECT_TO`
telling it to reconnect to **`auth.realmlist.address` + `WorldServerPort`**. The client
obeyed and connected to `192.168.1.120:8085` — which after the remap was the *AzerothCore*
worldserver, not TrinityCore — so it hung waiting for a world session that never came. The
character-list connection had already used the realmlist port (8185), which is why only the
post-char-select step failed. The earlier `LoginREST` remap was the same class of bug: the
port the server **advertises/redirects to** must equal the port **published on the host**.

**Fix:** make each advertised port equal its published host port:
- `configs/worldserver.conf`: `WorldServerPort = 8185` (was `8085`) + compose `8185:8185`
- `configs/bnetserver.conf`: `LoginREST.Port = 8181` (was `8081`) + compose `8181:8181`
- `auth.realmlist.port = 8185` (was `8085`); container-internal `3306` stays via compose DNS `db:3306`

Verified: Midnight client enters world; AzerothCore client unaffected.

---

