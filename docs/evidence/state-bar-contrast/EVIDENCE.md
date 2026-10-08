# State-bar decode failure: the transform is WoW's own `Contrast` CVar (60; default 50)

Slice `bargamma`, 2026-10-02. The chain under test:

    addon paints the cell in WoW's UI -> WoW backbuffer/swapchain -> winewayland -> sway
    (wlroots, WLR_RENDERER=vulkan, WLR_RENDER_DRM_DEVICE=/dev/dri/renderD128) -> grim
    (wlr-screencopy) -> PPM

Symptom: `./client.sh bargamma read` answered
`{"ok": false, "error": "unknown bar version 0 (this decoder speaks 1)"}`
because bar cell 3 - the constant header cell `(version=1, field_count=24, 0)` - was captured as
`(0,20,0)`: a dark-value transform maps `1 -> 0` and `24 -> 20`.

## Verdicts

1. **The compositor's own output path is faithful** (step A): a solid-colour background painted by
   sway/wlroots and screencopied by grim round-trips **pixel-exact** at three values.
2. **The transform is inside WoW's own output** (step B): the game's *own* `Screenshot()` PNG carries
   the same transformed cell 3 (`(0,20,0)`) as grim's capture of the same frame. Neither wine's
   presentation, wlr's client-buffer import, nor grim introduces it - it is already in WoW's
   backbuffer readback.
3. **Cause: the client CVar `Contrast`, which the slice's `Config.wtf` sets to 60 (default 50).**
   With `Contrast 50` the frame map is the **identity** (17-point known-grey ramp, exact) and the bar
   decodes: `{"version": 1, ..., "checksum_ok": true, ...}` with real field values.
4. The earlier two-point observation "fits a gamma exponent 2.4/2.2" was a **coincidence of two
   points**: the measured curve is a (near-linear) **contrast expansion about mid-grey** - gain
   ~1.035-1.045, pivot ~122-128 - that crushes dark values and clips at 255. It is not a gamma curve.

## Step A - compositor's own fill path (no game running)

`swaymsg 'output HEADLESS-1 bg #RRGGBB solid_color'`, then `grim -o HEADLESS-1`, pixel read at
`(640,360)` (a point the game never covers) with `grim -g "640,360 1x1" -t ppm` and ImageMagick:

| painted bg | captured |
|---|---|
| `#010800` | `(1, 8, 0)` |
| `#181818` | `(24, 24, 24)` |
| `#FFFFFF` | `(255, 255, 255)` |

Exact at all three. grim version in the container: `grim 1.10.1`.

Caveat (deliberate): a background fill does **not** exercise wlr's client-buffer import path, so
this alone does not exonerate the compositor for the *game's* surface; that is what step B tests.

## Step B - the game's own screenshot vs grim, same frame

In world, harness on (bar painted at 4 Hz). Lossless capture:
`/run SetCVar("screenshotFormat", "png")` then `/run Screenshot()` -> WoW writes
`/game/_retail_/Screenshots/WoWScrnShot_*.png` from **its own backbuffer**; `grim -o HEADLESS-1`
captures the same frame.

| cell | painted value | game's own PNG | grim output |
|---|---|---|---|
| 0 | `(255, 0, 255)` | `(255, 0, 255)` | `(255, 0, 255)` |
| 1 | `(0, 255, 255)` | `(0, 255, 255)` | `(0, 255, 255)` |
| 2 | `(255, 255, 0)` | `(255, 255, 0)` | `(255, 255, 0)` |
| 3 | `(1, 24, 0)` | **`(0, 20, 0)`** | **`(0, 20, 0)`** |

The game's own PNG already carries the transform -> the exponent/shift is upstream of presentation:
inside WoW's own output. (An earlier `.jpg` screenshot - the client's default `screenshotFormat` -
also showed cell 3 dark, but JPEG ringing makes 1-px cells unusable as evidence; hence the PNG.)

## The map, measured on a known grey ramp

`/run` created a `TOOLTIP`-strata frame (level 200, above the harness overlay) with 17 stripes of
`SetColorTexture(v/255,...)`; each stripe is 32 UI units = 28 px wide. Captured by *both* WoW's own
PNG and grim, which agree at every stripe.

| requested | Contrast 60 (game PNG) | Contrast 50 (game PNG) |
|---|---|---|
| 0 | 0 | 0 |
| 15 | 10 | 15 |
| 30 | 26 | 30 |
| 45 | 42 | 45 |
| 60 | 57 | 60 |
| 75 | 73 | 75 |
| 90 | 88 | 90 |
| 105 | 104 | 105 |
| 120 | 120 | 120 |
| 135 | 135 | 135 |
| 150 | 151 | 150 |
| 165 | 166 | 165 |
| 180 | 182 | 180 |
| 195 | 198 | 195 |
| 210 | 213 | 210 |
| 225 | 229 | 225 |
| 240 | 245 | 240 |

* Contrast 50: **identity at all 17 points**.
* Contrast 60: least-squares `out = 1.0345*in - 4.20` (pivot ~122, gain ~1.035), residuals <= 1 -
  a contrast expansion about mid-grey; `f(1) = 0` (clamped) and `f(24) = 20`, which is exactly the
  bar's broken header cell. Two *scene* pixels (not UI) also move with the CVar - 240 -> 245 and
  255 -> 255 - so the map applies to the **whole composited frame**, UI textures included.

## A/B/A on the CVar (live, no restart)

| arm | `./client.sh bargamma read` | cell 3 raw (PPM) |
|---|---|---|
| `SetCVar("Contrast", 60)` | `{"ok": false, "error": "unknown bar version 0 (this decoder speaks 1)"}` | `(0, 20, 0)` |
| `SetCVar("Contrast", 50)` | `{"version": 1, "sequence": 1116, "checksum_ok": true, "field_count": 24, "fields": {"health_max": 3280, "power_max": 1605, "aura_count": 2, "bag_free": 155, "bag_items": 13, "lfg_state": 3, "lfg_role_queued": 4, "lfg_role_drawn": 2}}` | `(1, 24, 0)` |

Raw PPM cells (header removed) - `barcontrast60.ppm` / `barcontrast50.ppm` in this directory:

    @60: (255,0,255) (0,255,255) (255,255,0) (0,20,0) (0,77,255) (9,0,0)
    @50: (255,0,255) (0,255,255) (255,255,0) (1,24,0) (4,93,255) (14,0,0)

## Fix applied (a knob this slice owns: its own client tree copy)

`stacks/active/bargamma/client/_retail_/WTF/Config.wtf` line 18, `SET Contrast "60"` ->
`SET Contrast "50"`, then the client container restarted, relaunched and entered the world:

    $ ./client.sh bargamma restart && ./client.sh bargamma launch && ./client.sh bargamma enter-world
    in world: Amelia is online
    $ ./client.sh bargamma read
    {"version": 1, "sequence": 5, "checksum_ok": true, "field_count": 24, "fields":
     {"health_max": 3280, "power_max": 1605, "aura_count": 2, "bag_free": 155,
      "bag_items": 13, "lfg_state": 3, "lfg_role_queued": 4, "lfg_role_drawn": 2}}
    $ ./client.sh bargamma read
    {"version": 1, "sequence": 9, "checksum_ok": true, ...same fields...}

`bar-fixed.ppm` (30x1) raw: cell 3 = `(1, 24, 0)`, magic cells intact.

## Where the knob comes from (read-only peek; repo files NOT touched)

    client/_retail_/WTF/Config.wtf                        SET Contrast "60"
    stacks/client-template/client/_retail_/WTF/Config.wtf SET Contrast "60"

So this is a **project-wide client default** (the human's client tree and the slice template both
carry it). The durable fix belongs in the client template / `docker/client-entry.sh` (root repo) -
e.g. pin `Contrast` and `Brightness` for test clients, or make the pixel bridge fail loudly when a
client profile carries a non-neutral contrast. Not patched here; this slice's copy is the owned knob.

## Artifacts

Full-frame captures live in `stacks/active/bargamma/verify-evidence/` and are reaped with the stack;
sha256 below is the record. The small PPMs are committed beside this file.

| file | sha256 | what |
|---|---|---|
| barcontrast60.ppm | `450b68a7b5c7805c7f7699d838b1afb1e8c6c0d786187f9822fb3f3d4db7039e` | 6x1 grim capture (cells 0-5), `Contrast 60` (broken) |
| barcontrast50.ppm | `81d6447e74513f66ebeef6875f81e268b07b55cde3188dbcd3f15c82b014a3b9` | 6x1 grim capture (cells 0-5), `Contrast 50` (decodes) |
| bar-fixed.ppm | `54074f8dee9b97bf3663a4cf85774ba250828330681c26866295fd5b508b019e` | 30x1 bar after restart with persisted `Contrast 50` |
| grim-bar2.ppm | `3020653d173038d9d9da4415565bb035325e44f6a2ad0960990fa6677008b0e8` | 30x1 bar, mid-run capture |
| strip-*-contrast60/50.png | (351 B each, 30x1, lossless) | the bar row cropped out of the four full-frame captures above |
| game-png.png | `bb85c4927f13dcf770a05e50a872faaa0b386079e06976057fb4bce2cdb6ee63` | WoW's own `Screenshot()` PNG, `Contrast 60`, cell 3 `(0,20,0)` |
| grim-full2.png | `2e6b984be0541bb0a58c8b6dbc6fd538bd9f728868a3244c2e9d84f11733691d` | grim full frame, same moment, cell 3 `(0,20,0)` |
| ramp4-game.png | `1e05b9b648dd194c0bdaa2ef7a427eaed1478bf16265dba0f09ae7487dec049d` | grey ramp, `Contrast 60` |
| ramp4-grim.png | `dff428c3539cfd3d5c96e2fd9ee083a6102a5217441fae4894612d3867d95871` | grey ramp, grim, `Contrast 60` |
| contrast50-game.png | `09e69c5d96f77744d99e565f0d3663007055eb454fc6f7fde20cbf07cb4e0af8` | grey ramp + bar, `Contrast 50` (identity) |
| contrast50-grim.png | `5c9131b73b25279f0eeb02e89005d348601f6eea989f340d4b02499df5556fc1` | same, grim |
| grim-fixed.png | `491f0363273f6feaf07f678ba2e72611e18c371ad629025277b6822dc1f3634d` | grim full frame after the persisted fix |
| game-shot-161914.jpg | `cb51c4af35ecb5cf4b8eea40bd16dc4c153d59607493fe86ef56fec0577cc32a` | WoW default JPEG screenshot (lossy; ringing on 1-px cells) |

Step-A PPMs (`/tmp/px_*.ppm`, 1x1) and the exported sway background PNGs were consumed in place
inside the container; their readings are the table above.

## Landing note (2026-10-08, item 373)

Raised byte-identical from the release tree's top level, where it sat as
`trinitycore/evidence/state-bar-contrast-2026-10-02/README.md` - its slice branch (`slice/bargamma`) has
since been pruned, so that file was the only copy. Nothing else travelled with it: the PPMs and the
full-frame captures the sha256 table above cites were reaped with the stack
(`stacks/active/bargamma/verify-evidence/`), so **the table is their record, not a pointer to a file**.
