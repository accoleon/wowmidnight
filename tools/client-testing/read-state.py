#!/usr/bin/env python3
"""Decode the addon's encoded state bar out of a PPM the compositor captured for just that box.

The loop (roadmap item 243), as the user specified it:

    addon draws a static color matrix  ->  grim -g "<box>" -t ppm -  ->  this decoder  ->  JSON

`grim -g "0,0 16x1" -t ppm -` captures **only** the bar's bounding box rather than the frame, so the
cost is a tiny region copy, and PPM is used because it is a header plus raw RGB - no PNG encoder, no
`docker cp`, and **no channel-order ambiguity**: PPM is R,G,B by definition, which is exactly the trap
the shm-ring path has to fight (wlr-screencopy hands back XRGB/BGRA).

Bar layout (the spec the addon's Lua encoder must follow; one cell = one pixel):

    cell 0..2   magic, three cells whose channels differ   (255,  0,255) (  0,255,255) (255,255,  0)
    cell 3      (version, field_count, 0)
    cell 4      (sequence >> 8, sequence & 0xFF, 0xFF)     - the rolling frame counter
    cell 5      checksum: XOR of the value cells' three bytes each  (hi, lo, 0)
    cell 6..    one cell per field: (value >> 8, value & 0xFF, field_id)

The bar is ONE row of `BAR_CELLS` cells at the top-left (0,0) - a constant crop for the reader, no wrap
arithmetic for the encoder - and a field is **two bytes of datum plus an 8-bit id in one pixel**:
`(hi, lo, id)`.  Which id is which, and the affine convention that turns a raw cell into engineering
units (`value = raw * scale + offset`), are the `FIELDS` table below (decided 2026-09-29: broad
telemetry - player, position, target, auras, cooldowns, bags).  A cell is 16 bits, so it carries
**magnitudes, never ids**: a spell id does not fit (470057 > 65535), and coordinates therefore carry a
bias (x/y +17067 yd, z +2000 at 0.1 yd) - the Lua encoder applies the same transform, and the 16-bit
limit is why `x` comes back at 1-yd precision.  The three
magic cells are what make the read self-checking - a channel swap (R<->B) or any blending/scaling
turns them into different triples, so a decoder that sees the wrong magic reports the *capture* as
wrong instead of returning plausible numbers.  The checksum catches a partially painted or torn bar.

Usage:

    grim -g "0,0 16x1" -t ppm - | python3 tools/client-testing/read-state.py
    python3 tools/client-testing/read-state.py --from /tmp/bar.ppm --catalog health,x,y,z
    python3 tools/client-testing/read-state.py --selftest        # the wire format, Python + Lua
    python3 tools/client-testing/read-state.py --box        # the grim -g box the addon draws into

Exit 0 on a validated bar, 1 on a decode/validation failure (the reason goes to stderr), 2 when the
input is not a PPM.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

MAGIC = ((255, 0, 255), (0, 255, 255), (255, 255, 0))
VERSION = 1
HEADER_CELLS = 6

# The bar's geometry (decided 2026-09-29): ONE row, 1 px high, top-left corner at (0,0), so the reader's
# crop is a constant and neither encoder nor decoder needs wrap arithmetic.  The width follows from the
# catalog below; `BAR_BOX` is the single source for the `grim -g` box (the client.sh verb imports it).
# The addon must also keep UI scale at 1 and draw on the topmost strata, or the cells blend.
BAR_ORIGIN = (0, 0)
BAR_CELLS = HEADER_CELLS + 35  # the 35 fields of the broad catalog
BAR_BOX = f"{BAR_ORIGIN[0]},{BAR_ORIGIN[1]} {BAR_CELLS}x1"

# The catalog (decided 2026-09-29: broad telemetry — player, position, target, auras, cooldowns, bags).
# One cell is 16 bits, so it carries **magnitudes, never ids**: a spell id does not fit (470057 > 65535),
# and neither do negative numbers or gold.  The conventions that make each field exact are therefore part
# of the spec: `value = raw * scale + offset`, i.e. the decoder inverts them to engineering units, and
# the Lua encoder must apply the same affine transform.  `x`/`y` carry the +17067 yd bias because the map
# spans ±17067 and a cell is unsigned; `z` is biased by +2000 and scaled ×10 (0.1 yd, ample range).
FIELDS = {
    1:  ("health",        0.0,     1.0),
    2:  ("health_max",    0.0,     1.0),
    3:  ("power",         0.0,     1.0),
    4:  ("power_max",     0.0,     1.0),
    5:  ("x",        -17067.0,     1.0),
    6:  ("y",        -17067.0,     1.0),
    7:  ("z",         -2000.0,     0.1),
    8:  ("facing",        0.0,     0.01),
    9:  ("target_health", 0.0,     1.0),
    10: ("target_health_max", 0.0, 1.0),
    11: ("target_level",  0.0,     1.0),
    12: ("aura_count",    0.0,     1.0),
    13: ("aura_remaining", 0.0,    0.1),
    14: ("cooldown_a",    0.0,     0.1),
    15: ("cooldown_b",    0.0,     0.1),
    16: ("cooldown_c",    0.0,     0.1),
    17: ("cooldown_d",    0.0,     0.1),
    18: ("bag_free",      0.0,     1.0),
    19: ("bag_items",     0.0,     1.0),
    20: ("lfg_state",     0.0,     1.0),
    21: ("lfg_role_queued", 0.0,    1.0),
    22: ("lfg_role_drawn",  0.0,    1.0),
    23: ("lfg_seconds_left", 0.0,   1.0),
    24: ("lfg_dungeon_id",  0.0,    1.0),
    # The selected-frame group (roadmap item 347).  The frame is the one Modules/UIFrame.lua selects
    # (`/wth ui mouse|select <name>`): its rect in the pixels `client.sh move|click x y` takes, plus the
    # two answers that decide whether a click can possibly work - IsEnabled, and whether the frame is
    # the one holding the mouse focus.  All five magnitudes are 0..1280 / 0..720 / 0..1, so the affine
    # convention is the identity; a frame with no geometry (or an unreadable UI->screen factor) writes
    # field id 0, so `--wait-for ui_sel_enabled=1` can never be satisfied by a 6.7%-out coordinate.
    25: ("ui_sel_x",       0.0,    1.0),
    26: ("ui_sel_y",       0.0,    1.0),
    27: ("ui_sel_w",       0.0,    1.0),
    28: ("ui_sel_h",       0.0,    1.0),
    29: ("ui_sel_enabled", 0.0,    1.0),
    30: ("ui_sel_hover",   0.0,    1.0),
    # The Mythic+ state (C_ChallengeMode / C_ChatInfo): readable during a keystone, when no chat route
    # works.  mplus_map is nil outside a run, so it is field id 0 there.
    31: ("mplus_map",        0.0,    1.0),
    32: ("mplus_level",      0.0,    1.0),
    33: ("mplus_deaths",     0.0,    1.0),
    34: ("mplus_time_lost",  0.0,    1.0),
    35: ("chat_lockdown",    0.0,    1.0),
}
DEFAULT_CATALOG = {fid: name for fid, (name, _o, _s) in FIELDS.items()}

# What the Lua encoder's fixed vector must decode to (tools/client-testing/encoder-selftest.lua).
# Its action bar deliberately has an empty fourth slot, so `cooldown_d` never appears: the table
# pins the id-0 skip as well as the affine conventions (x at 1 yd, z at 0.1 yd).  `target_level` is
# absent for the other reason a field can be missing: the stub feeds it a 12.1 *secret* value, which
# the encoder must drop rather than compare (that mistake is what a real client caught on 2026-09-30),
# and `facing` is absent because its stub reader *raises* - the general shape of the same failure.
LUA_EXPECTED = {
    "health": 4321, "health_max": 5000, "power": 1234, "power_max": 2000,
    "x": 57, "y": -100, "z": -19.3,
    "target_health": 999, "target_health_max": 1000,
    "aura_count": 2, "aura_remaining": 3.5,
    "cooldown_a": 12.0, "cooldown_b": 0.0, "cooldown_c": 1.5,
    "bag_free": 41, "bag_items": 59, "lfg_state": 0,
    # The selected-frame group (item 347): encoder-selftest.lua loads the real Core.lua + UIFrame.lua,
    # pins a stub Button whose GetLeft/GetTop are nil and whose GetBoundsRect is 341,229,136,22 (the
    # mail-frame shape), and GetMouseFocus() returns it.  UIParent 768 / physical 720 -> factor 0.9375,
    # so x=341*0.9375=319.69, y=(768-(229+22))*0.9375=484.69, w=127.5, h=20.63 round to the values
    # below - and (383,495) is exactly the centre lfg-rect-selftest.lua verifies through GetTop, which
    # is the point: two geometry sources, one conversion.  The two flags are 1 (enabled, focus frame).
    "ui_sel_x": 320, "ui_sel_y": 485, "ui_sel_w": 128, "ui_sel_h": 21,
    "ui_sel_enabled": 1, "ui_sel_hover": 1,
    # The Mythic+ state: the stub's default is a running keystone (map 249, level 3, 1 death, 5 s lost,
    # chat messaging lockdown on).
    "mplus_map": 249, "mplus_level": 3, "mplus_deaths": 1, "mplus_time_lost": 5, "chat_lockdown": 1,
}
# The same stub run as `encoder-selftest.lua norun`: no keystone, so every mplus_* field is id 0 and
# absent (the stub keeps a finished run's level and deaths, as the client does); the lockdown flag is 0.
LUA_EXPECTED_NORUN = dict(
    {k: v for k, v in LUA_EXPECTED.items() if not k.startswith("mplus_") and k != "chat_lockdown"},
    chat_lockdown=0)


def parse_ppm(data: bytes):
    """Minimal P6 parser: returns (width, height, pixel-bytes)."""
    if not data.startswith(b"P6"):
        raise ValueError("not a PPM (P6) stream")
    fields, pos = [], 2
    while len(fields) < 3:
        while pos < len(data) and data[pos:pos + 1].isspace():
            pos += 1
        if data[pos:pos + 1] == b"#":
            while pos < len(data) and data[pos:pos + 1] != b"\n":
                pos += 1
            continue
        start = pos
        while pos < len(data) and not data[pos:pos + 1].isspace():
            pos += 1
        fields.append(int(data[start:pos]))
    pos += 1  # single whitespace after maxval
    width, height, maxval = fields
    if maxval != 255:
        raise ValueError(f"expected maxval 255, got {maxval}")
    pixels = data[pos:pos + width * height * 3]
    if len(pixels) != width * height * 3:
        raise ValueError(f"short pixel payload: {len(pixels)} of {width * height * 3} bytes")
    return width, height, pixels


def magic_ok(pixels: bytes) -> bool:
    """True when the first cells of a capture are the three magic triples."""
    cells = [tuple(pixels[i:i + 3]) for i in range(0, min(len(pixels), len(MAGIC) * 3), 3)]
    return cells == list(MAGIC)


def decode(pixels: bytes, catalog: dict | None = None):
    """Decode a validated bar -> dict; raises ValueError with the reason otherwise."""
    cells = [(pixels[i], pixels[i + 1], pixels[i + 2]) for i in range(0, len(pixels) - 2, 3)]
    if len(cells) < HEADER_CELLS + 1:
        raise ValueError(f"bar too short: {len(cells)} cell(s), need at least {HEADER_CELLS + 1}")
    for i, want in enumerate(MAGIC):
        if cells[i] != want:
            got = cells[i]
            swap = " (R and B look swapped - check the capture path, not the addon)" if got[::-1] == want else ""
            raise ValueError(f"magic cell {i}: expected {want}, got {got}{swap}")
    version, field_count, _ = cells[3]
    if version != VERSION:
        # A version of 0 is the signature of a *frame transform*, not a new encoder: the magic cells are
        # saturated and survive it, while the low bytes do not.  Measured 2026-10-02 - a client CVar
        # `Contrast` of 60 (neutral is 50) maps 1 -> 0 and 24 -> 20, so version 1 arrives as 0 (item 330).
        hint = (" - no encoder ever wrote 0: check that the client renders neutrally (WoW's `Contrast` "
                "must be 50, not 60; item 330)") if version == 0 else ""
        raise ValueError(f"unknown bar version {version} (this decoder speaks {VERSION}){hint}")
    sequence = (cells[4][0] << 8) | cells[4][1]
    if cells[4][2] != 0xFF:
        raise ValueError(f"sequence cell's B byte must be 0xFF, got {cells[4][2]}")
    values = cells[HEADER_CELLS:]
    checksum = 0
    for hi, lo, _ in values:
        checksum ^= hi ^ lo
    if checksum != cells[5][0]:
        raise ValueError(f"checksum mismatch: bar says {cells[5][0]}, cells compute {checksum}")
    if field_count and len(values) < field_count:
        raise ValueError(f"bar declares {field_count} field(s) but carries {len(values)}")
    names = catalog if catalog is not None else DEFAULT_CATALOG
    out = {}
    for hi, lo, field_id in values[:field_count or len(values)]:
        if field_id == 0:
            continue
        raw = (hi << 8) | lo
        name = names.get(field_id, f"id_{field_id}")
        if catalog is None and field_id in FIELDS:
            _n, offset, scale = FIELDS[field_id]
            value = round(raw * scale + offset, 2)
            out[name] = int(value) if scale == 1.0 else value
        else:
            out[name] = raw
    return {"version": version, "sequence": sequence, "checksum_ok": True,
            "field_count": field_count, "fields": out}


def build_bar(fields, sequence=0, version=VERSION, swap_rb=False, break_checksum=False, field_count=None):
    """The encoder half of the spec - used by the selftest, and the reference for the Lua addon."""
    cells = list(MAGIC)
    count = len(fields) if field_count is None else field_count
    cells.append((version, count, 0))
    cells.append(((sequence >> 8) & 0xFF, sequence & 0xFF, 0xFF))
    value_cells = [((v >> 8) & 0xFF, v & 0xFF, fid) for fid, v in fields]
    checksum = 0
    for hi, lo, _ in value_cells:
        checksum ^= hi ^ lo
    cells.append((checksum ^ (0xFF if break_checksum else 0), 0, 0))
    cells += value_cells
    flat = bytearray()
    for cell in cells:
        flat += bytes(cell[::-1] if swap_rb else cell)
    return flat


def selftest() -> int:
    fails = []

    def ppm(pixels, width=None, height=1):
        w = width or len(pixels) // 3
        return b"P6\n%d %d\n255\n" % (w, height) + bytes(pixels)

    fields = [(1, 4321), (2, 5000), (3, 1234), (14, 370)]      # health, health_max, power, cooldown_a raw
    bar = build_bar(fields, sequence=7)
    width, height, pixels = parse_ppm(ppm(bar))
    decoded = decode(pixels)
    if decoded["fields"] != {"health": 4321, "health_max": 5000, "power": 1234, "cooldown_a": 37.0}:
        fails.append(f"round-trip mismatch: {decoded['fields']}")
    if decoded["sequence"] != 7:
        fails.append(f"sequence mismatch: {decoded['sequence']}")
    if BAR_BOX != "0,0 41x1":
        fails.append(f"the grim box must stay the constant the addon draws into: {BAR_BOX}")

    # the affine conventions: a coordinate comes back in yards (x carries the +17067 bias at 1 yd,
    # z is 0.1-yd precise), which is the whole reason the catalog stores offset+scale and not raw
    x_raw = round(56.68 + 17067)             # what the Lua encoder writes for x = 56.68
    z_raw = round((-19.2691 + 2000) * 10)    # ... and for z = -19.2691
    xy = decode(parse_ppm(ppm(build_bar([(5, x_raw), (7, z_raw)])))[2])["fields"]
    if xy["x"] != 57:
        fails.append(f"x should decode to 57 yd at 1-yd precision, got {xy['x']}")
    if abs(xy["z"] - (-19.3)) > 0.051:
        fails.append(f"z should decode to -19.3 at 0.1-yd precision, got {xy['z']}")

    # the value/field packing, checked at both ends of the 16-bit range
    for fid, val in ((1, 0), (1, 65535), (2, 256)):
        one = decode(parse_ppm(ppm(build_bar([(fid, val)])))[2])
        got = list(one["fields"].values())[0]
        if got != val:
            fails.append(f"field {fid} value {val} decoded as {got}")

    # a channel-swapped capture must be *diagnosed*, not decoded into plausible numbers.  The wording is
    # asserted, not just the failure: the magic check runs before the version/sequence/checksum checks
    # precisely so this message is the one a caller sees, and a future reorder must not quietly
    # downgrade it to a checksum complaint (which would point at the addon instead of the capture path).
    try:
        decode(parse_ppm(ppm(build_bar(fields, swap_rb=True)))[2])
        fails.append("a red/blue-swapped bar was accepted")
    except ValueError as e:
        if "R and B look swapped - check the capture path, not the addon" not in str(e):
            fails.append(f"channel swap wording lost: {e}")

    # the magic check the pointer recovery uses: an intact bar passes, a black cursor over cell 0 does not
    good = parse_ppm(ppm(build_bar(fields)))[2]
    if not magic_ok(good):
        fails.append("magic_ok rejected an intact bar")
    if magic_ok(b"\x00\x00\x00" + good[3:]):
        fails.append("magic_ok accepted a covered magic cell")

    # a torn/partial paint must fail the checksum rather than return a wrong value
    try:
        decode(parse_ppm(ppm(build_bar(fields, break_checksum=True)))[2])
        fails.append("a bad checksum was accepted")
    except ValueError as e:
        if "checksum" not in str(e):
            fails.append(f"checksum failure not named: {e}")

    # a truncated bar and a non-PPM input are errors, not crashes
    for bad, why in ((ppm(build_bar(fields)[:9]), "short bar"), (b"not a ppm at all", "non-PPM")):
        try:
            if why == "non-PPM":
                parse_ppm(bad)
            else:
                decode(parse_ppm(bad)[2] if bad.startswith(b"P6") else bad)
            fails.append(f"{why} was accepted")
        except ValueError:
            pass

    # a bar captured with the wrong box width still decodes its header and reports the count
    two_rows = decode(parse_ppm(ppm(build_bar(fields), width=len(build_bar(fields)) // 3))[2])
    if two_rows["field_count"] != len(fields):
        fails.append(f"declared field count lost: {two_rows}")

    # The Lua half of the wire format.  The addon's Modules/Screen.lua carries its own literal of
    # this same table, so decode what it actually paints under a stubbed client instead of trusting
    # the two to stay in step.  No lua5.1 on PATH is a notice (the client slice is where the addon
    # really runs); a Lua that runs and disagrees is a failure.
    lua = shutil.which("lua5.1") or shutil.which("lua")
    lua_test = os.path.join(os.path.dirname(os.path.abspath(__file__)), "encoder-selftest.lua")
    if lua is None:
        print("note: no lua5.1/lua on PATH - the Lua encoder was not exercised", file=sys.stderr)
    elif not os.path.exists(lua_test):
        fails.append(f"the Lua encoder test is missing: {lua_test}")
    else:
        run = subprocess.run([lua, lua_test], capture_output=True)
        if run.returncode != 0:
            fails.append("the Lua encoder failed: "
                         + (run.stderr.decode(errors="replace").strip() or f"exit {run.returncode}"))
        else:
            lua_bar = decode(parse_ppm(run.stdout)[2])
            got = lua_bar["fields"]
            if got != LUA_EXPECTED:
                wrong = {k: (want, got[k]) for k, want in LUA_EXPECTED.items() if k in got and got[k] != want}
                fails.append("the Lua encoder's bar disagrees: "
                             f"wrong={wrong} missing={sorted(set(LUA_EXPECTED) - set(got))} "
                             f"extra={sorted(set(got) - set(LUA_EXPECTED))}")
            if lua_bar["field_count"] != len(FIELDS):
                fails.append(f"the Lua encoder declared {lua_bar['field_count']} field(s), expected {len(FIELDS)}")
        norun = subprocess.run([lua, lua_test, "norun"], capture_output=True)
        if norun.returncode != 0:
            fails.append("the Lua encoder (no keystone) failed: "
                         + (norun.stderr.decode(errors="replace").strip() or f"exit {norun.returncode}"))
        else:
            got = decode(parse_ppm(norun.stdout)[2])["fields"]
            if got != LUA_EXPECTED_NORUN:
                wrong = {k: (want, got[k]) for k, want in LUA_EXPECTED_NORUN.items() if k in got and got[k] != want}
                fails.append("the Lua encoder's no-keystone bar disagrees: "
                             f"wrong={wrong} missing={sorted(set(LUA_EXPECTED_NORUN) - set(got))} "
                             f"extra={sorted(set(got) - set(LUA_EXPECTED_NORUN))}")

    for f in fails:
        print("FAIL:", f, file=sys.stderr)
    print("selftest:", "ok" if not fails else f"{len(fails)} failure(s)")
    return 1 if fails else 0


def main() -> int:
    argv = sys.argv[1:]
    if "--selftest" in argv:
        return 0 if selftest() == 0 else 1
    if "--box" in argv:
        # the geometry, from the one place that defines it (`grim -g`).  client.sh imports this rather
        # than repeating the numbers, so the encoder, the decoder and the capture cannot drift apart.
        print(BAR_BOX)
        return 0
    data = b""
    catalog = None
    if "--check-magic" in argv:
        # exit 0 when the capture's magic cells are intact, 1 when they are not (the bar is covered, or
        # the client is mid-repaint), 2 when the input is not a PPM at all.  client.sh uses it to decide
        # whether the pointer sits on the bar.
        try:
            with open(argv[argv.index("--from") + 1], "rb") as fh:
                _, _, pixels = parse_ppm(fh.read())
        except (OSError, ValueError, IndexError):
            return 2
        return 0 if magic_ok(pixels) else 1
    if "--from" in argv:
        with open(argv[argv.index("--from") + 1], "rb") as fh:
            data = fh.read()
    else:
        data = sys.stdin.buffer.read()
    if "--catalog" in argv:
        catalog = {i + 1: n.strip() for i, n in enumerate(argv[argv.index("--catalog") + 1].split(","))}
    try:
        _, _, pixels = parse_ppm(data)
        print(json.dumps(decode(pixels, catalog)))
    except ValueError as e:
        print(json.dumps({"ok": False, "error": str(e)}))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
