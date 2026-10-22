# 748-travel-grammar: the travel grammar in Zygor's data, and what the travel compiler made of it

Item 748's review, 2026-10-21, by the main session. The question was what grammar Zygor's travel data and
guides use, so the travel compiler can be generalised to it. The decisions it led to are recorded on item 748
(`tools/roadmap/roadmap show 748`). Item 776 covers using the guides' own ids.

## Inputs

- **Zygor LibRover data:** `ZygorGuidesViewer/Libs-Retail/LibRover-1.0/data_transit.lua` from the slice
  client (`$RUNTIME_ROOT/client/_retail_/Interface/AddOns/...`). Its sha256 starts `ced2991c9c62ba3c`, the same
  as `tools/travel-compiler/zygor-pin.json`.
- **Zygor guides:** `ZygorGuidesViewer/Guides-Retail/Leveling/*.lua`, same client.
- **Travel compiler:** `tools/travel-compiler/compile_travel.py` at this branch's `24b3a61`, run with
  `--out <dir>` and no `--db`.
  - **The default `--db` reads the LIVE world DB.** Only SELECTs ran; nothing was written.
  - The output differs a little from the committed edges file: 216 vs 218 `data_transit.lua` source lines
    compiled. The committed file was made against the slice DB.
- **Object and NPC names:** the slice-748 world DB (`compiled-transit-ref-names.tsv`).

## Files

| file | what it holds | made by |
|---|---|---|
| `transit-lines.json` | every `-to-`/`-x-` line in `data_transit.lua`: line number, mode, title, faction, template, source and destination zone, and the kind it compiled to (`DROPPED` if none) | `scripts/zgrammar.py` |
| `transit-lines-by-mode-and-title.txt` | those lines grouped by `{mode:}` and by what the title says to do (click portal / talk / walk / use / ride), with counts and up to 5 examples per class | `scripts/zgrammar.py` |
| `transit-drop-reasons-by-class.txt` | for each class, why its dropped lines were dropped | `scripts/zjoin.py` |
| `transit-by-expansion.txt` | compiled / no object at the spot / condition never true / other, per expansion block of the file | `scripts/by_section.py` + `scripts/sections.txt` (line ranges taken by hand from the file's section headers) |
| `compiler-dropped.tsv`, `compiler-report.md` | the compiler's own drop list and report from that run (all source files, not only transit) | `compile_travel.py` |
| `compiled-transit-edge-refs.tsv`, `compiled-transit-ref-names.tsv` | compiled transit edges of kind 1/2/4 (id, kind, ref type 1 creature / 2 object, ref id, title, source line), and each ref's name | parsed from the committed edges file; names from the slice DB |
| `compiled-name-vs-title.txt` | whether the chosen object or NPC's name shares a word with the route title; the mismatches are listed | `scripts/name_match.py` |
| `guide-travel-lines.txt` | the 1,925 guide lines whose verb is click/talk/use/walk/take/fly/ride/enter/jump/cast and that mention portal/teleport/boat/zeppelin/ship/tram/gateway/waystone/rift/flight/hearth or carry `\|fpath`/`\|ontaxi`/`\|noway` (`file:line:text`) | `grep` over the Leveling guides |
| `guide-travel-classes.txt` | those guide lines by verb, travel noun and directives, with one example each | `scripts/guide_classify.py` |

## Findings

1. **`{mode:PORTAL}` is Zygor's mode for any instant travel.** It's on 632 of 671 mode tags, and covers
   "Talk to <NPC>" lines (41) and creature rides like "Click the Tamed Larion". The rest are `SHIP` 31,
   `ZEPPELIN` 5, `TRAM` 1 and `_` 2.
2. **No LibRover line names an object or NPC id.** Each has only a position and the title text. The guides do
   name ids, e.g. `click Fel Portal##244466` (item 776).
3. **Fake routes.** 10 of 146 compiled titled transit edges picked something whose name doesn't match the title:
   - Darkmoon Strider ×2 for "Click the Portal Back" (L1563, L1602)
   - Torch ×2 (L2158, L2498)
   - Shipping Documents (L1247)
   - Rebel Cannon (L2684)

   Objects with no spell are accepted unverified (`compile_travel.py:213-218`), just like an NPC click whose
   spell has no teleport target (`:222-231`). The Darkmoon cause is world data: TrinityCore lacks the
   north-island "Portal Back" spawns (item 774).
4. **About 300 transit lines drop for "no object/NPC/trigger near the source".** For example Midnight 27 of
   30, Order halls 52 of 60, The War Within 25 of 36. Missing TrinityCore spawns are the likely main cause.
