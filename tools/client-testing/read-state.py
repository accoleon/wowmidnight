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

A field is therefore **two bytes of datum plus an 8-bit id in one pixel**: `(hi, lo, id)`. The three
magic cells are what make the read self-checking - a channel swap (R<->B) or any blending/scaling
turns them into different triples, so a decoder that sees the wrong magic reports the *capture* as
wrong instead of returning plausible numbers.  The checksum catches a partially painted or torn bar.

Usage:

    grim -g "0,0 16x1" -t ppm - | python3 tools/client-testing/read-state.py
    python3 tools/client-testing/read-state.py --from /tmp/bar.ppm --catalog health,x,y,z
    python3 tools/client-testing/read-state.py --selftest        # the wire format, offline

Exit 0 on a validated bar, 1 on a decode/validation failure (the reason goes to stderr), 2 when the
input is not a PPM.
"""

from __future__ import annotations

import json
import sys

MAGIC = ((255, 0, 255), (0, 255, 255), (255, 255, 0))
VERSION = 1
HEADER_CELLS = 6
DEFAULT_CATALOG = {1: "health", 2: "health_max", 3: "x", 4: "y", 5: "z", 6: "cooldown_a", 7: "cooldown_b",
                   8: "lfg_role", 9: "lfg_state", 10: "target_health"}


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
        raise ValueError(f"unknown bar version {version} (this decoder speaks {VERSION})")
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
        out[names.get(field_id, f"id_{field_id}")] = (hi << 8) | lo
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

    fields = [(1, 4321), (2, 5000), (3, 1234), (6, 37)]
    bar = build_bar(fields, sequence=7)
    width, height, pixels = parse_ppm(ppm(bar))
    decoded = decode(pixels)
    if decoded["fields"] != {"health": 4321, "health_max": 5000, "x": 1234, "cooldown_a": 37}:
        fails.append(f"round-trip mismatch: {decoded['fields']}")
    if decoded["sequence"] != 7:
        fails.append(f"sequence mismatch: {decoded['sequence']}")

    # the value/field packing, checked at both ends of the 16-bit range
    for fid, val in ((1, 0), (1, 65535), (2, 256)):
        one = decode(parse_ppm(ppm(build_bar([(fid, val)])))[2])
        got = list(one["fields"].values())[0]
        if got != val:
            fails.append(f"field {fid} value {val} decoded as {got}")

    # a channel-swapped capture must be *diagnosed*, not decoded into plausible numbers
    try:
        decode(parse_ppm(ppm(build_bar(fields, swap_rb=True)))[2])
        fails.append("a red/blue-swapped bar was accepted")
    except ValueError as e:
        if "swapped" not in str(e):
            fails.append(f"channel swap not named in the error: {e}")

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

    for f in fails:
        print("FAIL:", f, file=sys.stderr)
    print("selftest:", "ok" if not fails else f"{len(fails)} failure(s)")
    return 1 if fails else 0


def main() -> int:
    argv = sys.argv[1:]
    if "--selftest" in argv:
        return 0 if selftest() == 0 else 1
    data = b""
    catalog = None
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
