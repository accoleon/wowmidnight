---
name: wow-client-slice
description: The headless game client that runs inside a slice stack - how to create it, drive it with ./client.sh, point it at a slice or the live stack, and the traps (portal must be an IP literal, docker exec -i, i386 loader, prefix/tool coupling). Read when a bug needs the client's own view: the LFG ready popup, any UI/rendering/input path, or a client-server desync.
---

# The client slice, from an agent's seat

A slice with a client is a **whole game client in a container**: Xvfb 1280x720 on the shared GPU,
the stack's own Wine/Proton prefix, and a reflinked copy of the 126 GB game tree. It logs into the
slice's own bnetserver/worldserver, so a bug you can only *describe* today becomes one you can
*observe* (the motivating case: the Dungeon Finder ready popup drawing the wrong role - roadmap
item 88 - where `Server.log` shows the byte the server sent but only the client shows the text it
drew).

## Create and drive

```bash
./stack.sh new <name> --bots 2 --with-client     # worktree + DB clone + client (≈30 s; the client
                                                 # template snapshots itself once, 0 new bytes)
./client.sh <name> status
./client.sh <name> launch                        # writes portal + login.txt, starts the launcher, waits
                                                 # until the client holds the world socket (≈20 s)
./client.sh <name> enter-world                   # Return, then waits for characters.online (the DB)
./client.sh <name> shot --name lfg-open          # -> stacks/<name>/client-evidence/*.png
./client.sh <name> logs --which general --grep 'screen|LFG'
./client.sh <name> addon install                 # tools/client-testing/addons -> AddOns
./client.sh <name> addon dump                    # /wth dump + /reload, then prints the JSON dump
./client.sh <name> evidence <label>              # screenshot + client-log digest + server-side hints
./client.sh <name> display visible               # and let the human watch/drive it over VNC
./client.sh <name> vnc                           # the viewer command (127.0.0.1:5901+)
./stack.sh client <name> <op...>                 # the same driver, reached through stack.sh
```

Screenshots and clips are images **you can read**: `read stacks/<name>/client-evidence/<file>.png`.
Recordings come out as `.mp4` (`./client.sh <name> record --seconds 20`) for anything that only
shows in motion. Evidence survives `./stack.sh rm` (it is kept next to the logs).

Display modes (`./client.sh <name> display headless|visible|host|wayland`, switching recreates the
stack's game containers):

| mode | what it is | use |
|---|---|---|
| `headless` (default) | Xvfb only | agent-only verification: `shot`, `record`, `key/type/click`, `enter-world` |
| `visible` | Xvfb **+ x11vnc** on `127.0.0.1:5901+` | agent drives, human watches over VNC - watching only, not playing |
| `host` | a real window on the host's X display (`:0`) | human plays through XWayland; the agent can still screenshot that window and inject input |
| `wayland` | a **native surface on the host compositor**, no X server in the container | **the human plays here**: no VNC, no XWayland hop. wine's `winewayland.drv` presents straight to KWin |

In `wayland` mode the client holds sockets to the host's `wayland-0` and the game's D3D12 swapchain
reaches the compositor over dma-buf; but **the agent has no pixels and no input** there (Wayland
forbids reading another surface or injecting events), so `shot|record|key|type|click|enter-world`
refuse with an explanation - read `status`, `logs`, `addon dump` and the server side instead. The
human presses Enter World themselves.

To drive the client against the **live** stack instead of its own slice:
`./client.sh <name> launch --portal 192.168.1.120` (the client container reaches the host's published
ports; the live stack has the 20-bot fleet and any real players).

## Readiness: do NOT trust the client's own Logs

While the client runs, most of its `Logs/*.log` are still **0 bytes** - only `gx.log`, `Hotfix.log`
and `cpu.log` are written as it goes; the rest (`Aurora.log`, `General.log`, `Client.log`,
`Connection.log`) are flushed only at exit. Measured 2026-09-28: a client sitting at the slice's
character list, holding live sockets to 1119/8181/8185, had all four empty - which is exactly what
made an earlier `client.sh` report "did not reach character select" for a client that had.

Read readiness from what actually flushes:

* **logged in / character list**: the client holds a world socket -
  `docker exec -i wow-<slice>-client ss -tnp | grep Wow.exe | grep :8185` (this is what
  `client.sh launch` waits for; it took ~20 s);
* **in world**: `characters.online = 1` for a character on the client's game account
  (`CLIENT_ACCOUNT_ID` in the slice's `.env`) - what `client.sh enter-world` waits for;
* the servers' own logs (`docker logs wow-<slice>-bnetserver`, `stacks/<slice>/logs/worldserver/Server.log`,
  which do flush) - e.g. `[Player: <name> Player-1-..., Account: <id>]` lines from the client's session;
* a screenshot (`./client.sh <name> shot`), which is ground truth for "what is on screen".

## The addressing rule (this is the trap)

The client's battle.net port (1119) is **TLS with the dev-wildcard certificate**, and that handshake
only completes when the portal is an **IP literal**: with a hostname the client sends SNI and the
handshake is dropped - `Aurora.log` ends at `Fatal error while logging in result="1016"` and the
bnetserver logs `SSL Handshake failed stream truncated`. So the client container shares
**bnetserver's network namespace** (`network_mode: service:bnetserver`) and everything it talks to is
loopback:

| knob | value | where |
|---|---|---|
| client `SET portal` | `127.0.0.1` | `stacks/<name>/client/_retail_/WTF/Config.wtf` |
| `LoginREST.ExternalAddress` / `LocalAddress` | `127.0.0.1` | `stacks/<name>/configs/bnetserver.conf` |
| `auth.realmlist.address` / `port` | `wow-<name>-worldserver` / `8185` | the slice's own auth DB (the world session is plain TCP, so a name is fine - the shared netns resolves it) |

## Other traps (each cost a cycle)

* **`docker exec` needs `-i`** in this container: without it stdin is `/dev/null` and wine's spawned
  helpers segfault in libc (`exit 139`). `client.sh` always passes it.
* **The prefix is not relocatable**: `system32` holds ~600 symlinks *into the Wine tool directory*
  (including `kernel32.dll`), so the tool must be mounted at its original path
  (`/usr/share/steam/compatibilitytools.d/proton-cachyos-slr`).
* **That tool needs glibc ≥ 2.38** - the image base is trixie for this reason (bookworm dies on
  `ntdll.so` with `GLIBC_2.38 not found`).
* **i386 libs are required** (`libc6:i386`): wine starts 32-bit helpers, else every invocation fails
  with `/lib/ld-linux.so.2: could not open`.
* **`WINEDLLOVERRIDES=d3d12,d3d12core,dxgi,d3d11,d3d9=n,b` + `DXVK_ENABLE_NVAPI=1`** are what make the
  prefix's native vkd3d-proton/DXVK DLLs win; the Proton setup script that normally installs them is
  not in this path.
* **The launcher's consent keys** (`HKCU\Software\Burralis\Launcher`, three values) live in the
  reflinked prefix; a *fresh* prefix makes the launcher block on a prompt and exit on a closed stdin.
* **Character select never auto-enters** the world: `enter-world` (one Return) is required.
* **The launcher exits ~3 s after spawning `Wow.exe`** - treat its exit as "patches applied", not as
  readiness; readiness is `Logs/General.log` reaching `Switching to screen="CharacterSelect"`.

## A worked verification (item 88: the popup role) - **solved, patch 0189**

The answer, so nobody re-walks it: the popup's line comes from `GetLFGProposal()`'s role, which the
client fills from the `Me` seat of `SMSG_LFG_PROPOSAL_UPDATE`. **That packet's three header bits
belong *after* the member records** - with them before (TC's 7.x-era layout) the client reads the
member array one byte early, so every `Players[].Roles` it sees is really the previous seat's flag
byte and the popup's role is always `NONE` (drawn "Damage" by the client's own fallback, whatever
the server sends). With the bits moved, the same field is the client's `PLAYER_ROLE_*` **mask**
(leader 0x01, tank 0x02, healer 0x04, damage 0x08), *not* a role id. Both measured here with:

1. `/wth overlay` (the addon's on-screen readout, `Modules/Overlay.lua`) - the proposal tuple, every
   member's role string and the drawn label in one screenshot. The drawn text alone cannot tell
   `NONE` from `DAMAGER`, which is what made the earlier rounds ambiguous.
2. A throwaway server-side override of the proposal's per-member `Roles`/flag bytes (a file the
   handler read) - one distinct byte per seat then reads back its role, which is how the byte ->
   string map and the bit placement were pinned down.

The rest of this section is the method that got there:

1. `.bots dungeon plan` / `status` on the slice's console -> the role the finder holds and the byte
   the server sends (`lfg` logger: `SMSG_LFG_PROPOSAL_UPDATE[...] roles: finder 0x.., sent 0x..`).
2. `./client.sh <name> launch && ./client.sh <name> enter-world`.
3. In-game: open the Dungeon Finder (or let a bot queue you), wait for the ready popup.
4. `./client.sh <name> addon dump` -> the addon's JSON carries `GetLFGProposal()`'s roles for every
   member next to the **drawn** text of the popup's fontstrings; `./client.sh <name> shot` shows the
   popup itself.
5. Compare queued role <-> packet byte <-> drawn string. That is the only place the client's answer
   exists.

`tools/client-testing/addons/WowTestHarness/README.md` documents the dump's JSON schema.
