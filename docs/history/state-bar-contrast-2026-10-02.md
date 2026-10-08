# Item 330 — the state-bar decode failure was the client's `Contrast` CVar (60, not neutral 50)

2026-10-02. Found on slice `simpcli`, root-caused and fixed on slice `bargamma`, whose own 155-line
record is now this repo's evidence set **`docs/evidence/state-bar-contrast/`** — raised out of the
release tree's top level on 2026-10-08 (item 373), after the branch that carried it (**`slice/bargamma`**
@ `beb01cb48a`) had been pruned; the raw PPM strips and full-frame captures its sha256 table names were
reaped with the stack — then landed in the root-repo tooling and accepted on a fresh slice.

## Symptom

`./client.sh <slice> read` — the one op that reads item 243's encoded state bar — answered
`{"ok": false, "error": "unknown bar version 0 (this decoder speaks 1)"}`, deterministically over 10+
captures, on a client whose geometry was exact (`window_rect` 1280×720 at 0,0). The bar's three magic
cells were pixel-exact and a painted `VERSION = 123` read back as 123, so the addon and the decoder
were both current; only **dark** values were wrong: header cell 3, painted `(1, 24, 0)`, arrived as
`(0, 20, 0)` — `1 → 0`, `24 → 20`. Item 243's record already owed a live re-verify for exactly this
(`lfgroleacc` had seen a version-0 bar), and item 328's diff left `bar_capture()` byte-identical.

## The chain, and where the transform is *not*

    addon paints the cell in WoW's UI -> WoW backbuffer/swapchain -> winewayland -> sway
    (wlroots, WLR_RENDERER=vulkan, WLR_RENDER_DRM_DEVICE=/dev/dri/renderD128) -> grim
    (wlr-screencopy) -> PPM

Two verdicts, each isolating one link:

1. **The compositor's own output path is faithful.** A solid-colour background painted by sway
   (`swaymsg 'output HEADLESS-1 bg #RRGGBB solid_color'`) and screencopied by grim came back
   pixel-exact at `#010800`, `#181818` and `#FFFFFF`. grim in the container is 1.10.1.
2. **The transform is inside WoW's own output.** With the bar painted, the game's *own*
   `Screenshot()` PNG (`/run SetCVar("screenshotFormat","png")` + `/run Screenshot()`, i.e. WoW's
   backbuffer readback, written before wine or wlroots ever see the frame) carried **the same**
   `(0, 20, 0)` header cell as grim's capture of the same frame. Wine's presentation, wlroots'
   client-buffer import and grim are each exonerated in turn.

A caveat the slice stated deliberately: a background fill does not exercise wlr's client-buffer
import for the *game's* surface, which is why verdict 2 (the game's own PNG) is the one that
convicts, not verdict 1 alone.

## The map: a contrast expansion, not a gamma curve

A `TOOLTIP`-strata frame (level 200, above the harness overlay) painted 17 grey stripes,
`SetColorTexture(v/255, …)`, 32 UI units = 28 px each, captured by both instruments, which agreed at
every stripe:

| requested | `Contrast 60` | `Contrast 50` |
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

* `Contrast 50` is the **identity at all 17 points**.
* `Contrast 60` least-squares fits `out = 1.0345·in − 4.20` (pivot ≈122, gain ≈1.035, residuals ≤ 1):
  `f(1) = 0` (clamped) and `f(24) = 20` — exactly the bar's broken header cell. Two *scene* pixels also
  move with the CVar (240 → 245, 255 → 255), so the map applies to the **whole composited frame**, UI
  textures included — which is why every colour-based oracle over a capture was affected, not just the
  bar.
* An earlier two-point reading ("fits a gamma exponent 2.4/2.2") was a **coincidence of two points**;
  it is not a gamma curve.

A/B/A on the live client, no restart needed:

| arm | `read` | cell 3 |
|---|---|---|
| `SetCVar("Contrast", 60)` | `{"ok": false, "error": "unknown bar version 0 …"}` | `(0, 20, 0)` |
| `SetCVar("Contrast", 50)` | `{"version": 1, "sequence": 1116, "checksum_ok": true, "field_count": 24, "fields": {…real values…}}` | `(1, 24, 0)` |

## The fix, and where it landed

The knob is a **project-wide client default**, not a slice accident: the base client tree
(`client/_retail_/WTF/Config.wtf`) *and* `stacks/client-template/client/_retail_/WTF/Config.wtf` both
carry `SET Contrast "60"`, and it is the only non-neutral rendering CVar there (no `Brightness`,
`Gamma` or `sRGB` line).

Landed in the root repo, at the one point every slice passes through:

* **`client.sh launch` forces `wtf_set Contrast 50`** on every launch, exactly as it already forces
  `wtf_set GxMaximize 1` (`client.sh:447-453`). A slice whose tree predates this is repaired by its
  next launch, and a slice's client tree is a reflinked copy, so the write never reaches the base
  tree the human's own client may use — which is why the base trees were deliberately **left alone**:
  the tooling owns the *test* client's neutrality, not the user's own setting.
  The `60` itself reads as addon drift rather than a preference, which is the argument for forcing the
  value at launch instead of trusting the tree: `EllesmereUI_PartyMode.lua` raises `contrast` by 14 while
  its dim-lights mode is on (`SetCVar("contrast", savedContrast + 14)`) and restores the saved value on
  exit, and the account's saved variables carry `["Contrast"] = "60"` — so any client killed (or still
  running) with that mode on persists the raised value, and a *live* client can re-acquire it mid-run.
* **`read-state.py` annotates the failure**: a version of `0` is not a version any encoder wrote, so
  the decoder now appends the cause to its error (`… no encoder ever wrote 0: check that the client
  renders neutrally (WoW's \`Contrast\` must be 50, not 60; item 330)`). Host-side check: a
  `build_bar()` frame passed through the measured curve yields that message, while the unshifted bar
  still round-trips (`--selftest` green).
* `docs/traps.md` and `.omp/skills/wow-client-slice/SKILL.md` carry the trap and the two instruments
  that settled it, so "measure a known ramp before suspecting the capture path" is the next reader's
  first move.

## Acceptance

The landed fix, on a **fresh slice** whose client tree came straight from the template — so it carried
the non-neutral value — and with no manual edit anywhere (slice `barfix`, branch `slice/barfix`,
evidence committed as `0b76946b09`):

| step | command | result |
|---|---|---|
| 1 | `grep -n 'SET Contrast' stacks/active/barfix/client/_retail_/WTF/Config.wtf` | `16:SET Contrast "60"` — before anything launched |
| 2 | `./client.sh barfix launch --wait 300` | `logged in - the client holds a world socket (:8185)`, sockets `1119 8181 8185`, 21.9 s |
| 3 | the same grep again | `170:SET Contrast "50"` — **`launch` rewrote it**; no hand-edited `Config.wtf`, no `/run SetCVar` in the run |
| 4 | `./client.sh barfix enter-world` | `in world: Amelia is online` |
| 5 | `./client.sh barfix read` ×3 | `{"version": 1, "sequence": 19, "checksum_ok": true, "field_count": 24, "fields": {…real values…}}`, then `sequence` 25 and 33 — **the item-330 symptom is gone**, fields identical |
| 6 | `./client.sh barfix shot --name barfix-verify`; `./client.sh barfix status` | 1280×720 8-bit RGB PNG; `inputd: ready`, `geometry: exact`, `in world: Amelia/17` — the CVar write disturbed nothing |

## The second defect this acceptance found: `read --wait-for` could not match a top-level key

`read --wait-for field_count=24` — the obvious way to say "wait until the bar declares 24 fields" —
never matched, because `bar_json_matches` searched only the decode's `fields` dict while `field_count`
is a top-level key; it sat there until the 20 s timeout, which is the *silent* failure mode (a caller
cannot tell "the bar is not ready" from "that name can never match"). Fixed in the same landing: a
name is looked up in `fields` first and then among the decode's scalars (`version`, `sequence`,
`checksum_ok`, `field_count`), and an `{"ok": false, …}` decode — or unreadable input — counts as "not
a decode at all", so the poll keeps running rather than satisfying itself. Accepted on slice `waitfor`
 (branch `slice/waitfor`, evidence committed as `96fbbe32a5`):

| command | exit | wall | output |
|---|---|---|---|
| `read --wait-for field_count=24` | 0 | 0.188 s | the version-1 decode (the old code timed out after 20 s) |
| `read --wait-for field_count=99 --timeout 4` | 1 | 4.564 s | `read --wait-for field_count=99 timed out after 4s` — a wrong value must not false-match |
| `read --wait-for lfg_role_drawn=2` | 0 | 0.179 s | the pre-existing path, unchanged |
| `read --wait-for checksum_ok=1`, `--wait-for version=1` | 0 | ≈0.18 s each | the other two new scalars |
