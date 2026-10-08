# Live verification: the one-headless-client refactor

Slice `simpcli`, created with `./stack.sh new simpcli --with-client --launch` from
`/home/accoleon/wowmidnight` on 2026-10-02. The stack is reaped after this; this file and the
artifacts beside it travel on the branch `slice/simpcli` and are the only record.

**Host requirement: none.** `stack.sh new --with-client` did not ask for a host Wayland socket or
any host device; it completed from this shell in 37.4 s and `--launch` reached the character list.

## 1. `./client.sh simpcli status`

```
  container: running   portal: 127.0.0.1
  compositor: 48 globals, ipc ok - headless, socket wayland-1
  seat     : [{"name":"seat0","capabilities":2,"focus":5,"devices":[{"identifier":"0:0:wlr_virtual_keyboard_v1",...
  inputs   : 1 device(s) - no /dev/input; client-inputd holds the keyboard capability
  inputd   : ready  1280x720
  geometry : exact - undecorated and exactly 1280x720 at 0,0, so captures are trustworthy
  sockets  : 8181 8185   (1119 bnet, 8181 LoginREST, 8185 world - a live 8185 means the character list)
  screen   :    launcher log: /home/accoleon/wowmidnight/stacks/active/simpcli/client-state/launcher.log
```

- `container: running` OK, `compositor: … ipc ok - headless, socket wayland-1` OK, `inputd: ready` OK,
  `geometry: exact` OK.
- NOTE: `screen:` prints the *game-screen name* (`screen_now` greps `Switching to screen="…"` out of
  `_retail_/Logs/General.log`), which is empty while the client runs because that log is 0 bytes
  until exit; the resolution `1280x720` actually appears on the `inputd` line (and in `geometry`).

## 2. The seat is keyboard-only

`docker exec wow-simpcli-client sh -c 'export SWAYSOCK=$(ls -t /state/xdg/sway-ipc.* | head -1); swaymsg -t get_seats'`

```
    "name": "seat0",
    "capabilities": 2,                 <-- wl_seat: POINTER=1, KEYBOARD=2  => keyboard only
    "devices": [ { "identifier": "0:0:wlr_virtual_keyboard_v1", "name": "wlr_virtual_keyboard_v1", "type": "keyboard", ... } ]
```

`swaymsg -t get_inputs` -> exactly one device, the virtual keyboard (`0:0:wlr_virtual_keyboard_v1`);
zero real devices. `docker exec wow-simpcli-client sh -c 'ls /dev/input'` ->
`ls: cannot access '/dev/input': No such file or directory` (exit 2). The `status` `seat:` line above
shows the same `capabilities: 2` (the old value was 3 = pointer|keyboard).

## 3. Nothing from the host is bound

`docker inspect wow-simpcli-client --format '{{json .Mounts}}'` -> exactly five binds and no
`/run/user/*/wayland-*`:

```
/game            <- stacks/active/simpcli/client                           rw
/prefix          <- stacks/active/simpcli/client-prefix                    rw
/state           <- stacks/active/simpcli/client-state                     rw
/etc/sway/config <- etc/sway/config                                        ro
/usr/share/steam/compatibilitytools.d/proton-cachyos-slr -> same path      ro
```

`--format '{{json .Config.Env}}'` contains `WAYLAND_DISPLAY=wayland-1`, `XDG_RUNTIME_DIR=/state/xdg`,
`PROTON_ENABLE_WAYLAND=1`; there is no `CLIENT_HOST_*` variable.
`--format '{{json .HostConfig.Devices}}'` -> `null` (no device nodes).
`--format '{{json .HostConfig.DeviceCgroupRules}}'` -> `null`; the read-only binds are
`proton-cachyos-slr` and `etc/sway/config` only — neither `/dev/input` nor `/run/udev` appears in any
bind or cgroup rule.

## 4. Pixels

`./client.sh simpcli shot --name headless-verify` ->
`stacks/active/simpcli/client-evidence/20261002-090341-headless-verify.png  (1280x720 1.34908MB)`
`identify`: `PNG 1280x720 1280x720+0+0 8-bit sRGB`.
The frame is the client's own screen at the character list: the Warband character list on the right
(Rayna, Andra, Kath, Amelia, Chana), the rendered character in the middle, the `Enter World` button.
Not black, no decoration band. (Saved here as `1-character-list.png`.)
Note: the shot verb warns the harness overlay is on (`launch` default); it was not painted in this
frame, and its box is anchored at (4,-26), i.e. below the state bar's row 0.

## 5. Keyboard reaches the game

`./client.sh simpcli enter-world`:
```
=== Enter World ===
injected
  in world: Amelia is online
```
`status` then reports `in world : Amelia/17` and `sockets : 8181 8185`.
`./client.sh simpcli shot --name after-enter-world` -> `20261002-090401-after-enter-world.png`
(1280x720): the in-world game (Delver's Season, The Stockade quest log, action bars, minimap) with the
WowTestHarness role overlay at top-left. Saved here as `5-in-world.png`.
The second `key Return` was not needed: `enter-world` already moved the character from the character
list into the world (the precondition "if the client is at the character list" is false).

## 6. addon dump + read + record

`./client.sh simpcli addon dump` -> full JSON (truncated here), saved as `6-addon-dump.json`:
`{"addon":"WowTestHarness", "client":{"build":"69933","version":"12.1.0",...}, "counts":{"events":3,"probes":2,"seq":5,...}}`

`./client.sh simpcli read` prints JSON but does NOT decode the bar:
```
  geometry : undecorated and exactly 1280x720 at 0,0 - coordinates are exact
{"ok": false, "error": "unknown bar version 0 (this decoder speaks 1)"}
```
Deterministic across 10+ captures. The bar's three magic cells are captured pixel-exact
(`0,0: (255,0,255)`, `1,0: (0,255,255)`, `2,0: (255,255,0)`), and the addon's version byte really is 1:
setting `local VERSION = 123` in the slice's `Screen.lua` and `/reload`ing made `read` answer
`unknown bar version 123`, i.e. the client runs the file on disk. But the same cell painted with
`{1, 24, 0}` is *captured* as `(0,20,0)` — the headless capture is not 8-bit-faithful for dark values,
so version 1 lands as 0 (and a painted `#FIELDS = 24` reads 20). This is a **capture-fidelity
regression**, not a stale addon: compositor geometry is exact (`window_rect` 1280x720 at 0,0, scale 1,
`border: none`), and a marker value 123 survives. Item FAILS as "the pixel bridge still works".

## 7. record

`./client.sh simpcli record --seconds 5` -> `20261002-090839-recording.mp4 (1.2M)`.
`ffprobe`: `codec_name=h264`, `width=1280`, `height=720`, `nb_frames=74`, `duration=4.866667`.
Saved here as `7-recording.mp4`.

## 8. `wow_client` tool

`wow_client op=status slice=simpcli` printed the same status block as item 1.
`wow_client op=shot slice=simpcli ['--name','wow-client-tool']` ->
`/home/accoleon/wowmidnight/stacks/active/simpcli/client-evidence/20261002-090852-wow-client-tool.png (1280x720 755582B)`.
Both work — the tool is a pass-through to `client.sh`.

## Workarounds

- `swaymsg` inside the container needs `SWAYSOCK` exported (`/state/xdg/sway-ipc.0.68.sock`); the
  status verb does this, bare `docker exec … swaymsg` does not.
- To diagnose item 6 I edited only the slice-local copy of `Modules/Screen.lua`
  (`stacks/active/simpcli/client/...`) and restored it byte-identical afterwards; root-repo `tools/**`
  was never touched.

## Landing note (2026-10-08, item 373)

Raised byte-identical from the release tree's top level (`trinitycore/verify-evidence/`). The paragraph
above says the artifacts travel on the branch `slice/simpcli` - **that branch has since been pruned**, so
this file and its companion are the record now: the 367 KB `6-addon-dump.json` (item 6's addon dump,
11201 lines) is archived at
`stacks/evidence-archive-20261008-treedocs/docs/evidence/simpcli-verify/6-addon-dump.json`
(`76adcec722397556f7fb832c9fdc4789`; the row is in the sibling `RAW-WINDOWS.md`), and the prose is the
conclusion.
