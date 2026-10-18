# Item 561: Wow.exe RE feasibility (2026-10-17)

Parent: item 559 (agent-driven client drive/read without OCR). Client build 12.1.0.69933.

## Material (local only, never committed; **deleted 2026-10-17** per the user's "Delete all")

Was `/home/accoleon/wowmidnight-runtime/re-dumps/561/`; a revisit re-dumps the current build with the
slice route in the evidence notes below. Contents were: `image-{charlist,world}.bin`, `image-world-fixed.exe`
(sha256 in `sha256.txt`, verified after the move out of the reaped `re561` stack), `ghidra/` (project
`wow561`, 1.2 GB, partial auto-analysis), `scripts/` (`strs.py` strings+VA, `xref.py` rip-relative and
absolute xrefs with the `.pdata` function, `dis.py` capstone, `emu.py` unicorn tracer, `obf.py`
obfuscation sample, `Decomp561.java` Ghidra post-script). Dump route and measures: slice evidence
`docs/evidence/re-dump-561/NOTES.md` on `bots` (8323de6942).

## Results

| question | result |
|---|---|
| plaintext share of `.text` | **100%** at the character list and in world (entropy 6.75 vs 8.00 on disk); decryption is not lazy |
| Ghidra headless (12.1.2) | import OK; full auto-analysis **timed out at 7000 s** (234,114 `.pdata` functions, 62 MB `.text`), partial DB saved and usable with `-noanalysis` post-scripts |
| symbols | none, but rich anchors: RTTI, `WowGetRawTypeName<...>` strings, source paths (`FrameScript_Object.cpp`, `NetClient.cpp`, `WowConnection`), Lua 5.1.4 banner |
| obfuscation | jump-over-junk insertion + call-next tricks in **~6% of functions (~23% of `.text` bytes)** (4000-function sample); selective: `RunScript` and the tail of the execute path are protected |
| `RunScript` handler | `0x140fb707e` (refs to `"RunScript"` / `"Usage: RunScript(text)"`); registered by name from `0x140fbb6f0` |
| taint gate | `0x14054f430` (`"%s: %s"` taint message + Lua error), ~75 callers: the shared protected-API check |
| `FrameScript_Execute` | **candidate `0x140560670`** `(code, name, taint)`: clean prologue, called from the `RunScript` handler with the script text; context fetched through TLS slot index global `0x144a8f188` (value 0) via `0x14396c1b0`; Ghidra mis-decompiles it (marks `0x143916650` no-return) |
| Lua state | **not pinned**: lives behind the TLS context / heap, not a static pointer; needs a live process, not a dump |
| Lua core | `~0x14054f430-0x14057ccca` (panic handler `0x14057c500`, installed in `0x14057c540`); Lua C API around `0x1439xxxxx` |
| packet path | `WowConnection::StartConnect` `0x141d0ccf0` located (log strings); send/recv not pinned (no opcode names in the binary, no `CMSG_`/`SMSG_` strings) |
| `wow_loader.dll` | Blizzard's matched runtime decryptor/anti-tamper (statically imported, `.eid`/`.eidsig`), **not** an injection point we own |
| free hook found on the way | `-gamescript` / `-gamescriptFile` command-line options: "Lua code run once in-game" (glue variants too) |

## Go/no-go: **no-go**

Decisions 2026-10-17 (user, verbatim): verdict 'No-go, close 561 (Recommended)'; material 'Delete all'.

An injected-DLL local-socket Lua REPL + client packet hook is *feasible* (the code is plaintext in
memory, the execute entry is findable from the `RunScript` string in minutes, and the Burralis launcher
already patches this image in memory), but it does not pay for itself here:

- **What it would add over `.wth` (item 560)** is small: `.wth` already runs secure fixed actions and
  reads any addon-visible state as one JSON line in `Server.log`, with no binary dependence. The REPL's
  only gain is arbitrary untainted Lua, and the taint gate (`0x14054f430`) means even an injected call
  must forge the taint context in TLS correctly.
- **Packet visibility** is the server's job: item 562 (opcode trace) sees every CMSG/SMSG with names,
  while the client side has no opcode names and the send path is not pinned.
- **Per-build upkeep**: the client moved 69814 -> 69875 -> 69933 within about a month. Each build needs
  a re-dump (one slice, ~10 min) + a pattern rescan (minutes, if the clean `FrameScript_Execute`
  prologue pattern survives); when the protected parts shift, ~1-2 h of RE, plus an injection vector
  (a Wine DLL override proxy) whose interaction with the anti-tamper is untested. Estimate: **~0.5-2 h
  per client build**, and a stale offset crashes the client rather than failing cleanly.
- **Risk**: an injected DLL in a process guarded by an anti-tamper loader is the one route that can
  break the client harness outright; `.wth` cannot.

A 'go' would become its own item; nothing is minted for a no-go. Revisit only if `.wth` hits a wall that
needs arbitrary untainted Lua or client-only state. The `-gamescript` option is the zero-RE fallback for
startup-time Lua.
