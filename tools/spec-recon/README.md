# spec-recon

A class spec's rotation lists from a guide page, for the `wow-spec-recon` skill. Read-only: it prints, writes nothing.

```sh
T=tools/spec-recon/spec-recon
$T guide <file-or-url>                                  # the hero trees and builds the page offers
$T guide <file-or-url> --tree Totemic                   # all four tabs, the page's default build
$T guide <file-or-url> --tree Totemic --build "Mythic+" --tab aoe [--json]
```

`--tab` is `single`, `aoe`, `opener-single` or `opener-aoe`; `--tree` and `--build` match a name or part of it
(case-insensitive). The output starts with the source page, tree, build and the talent choices the build implies,
then per tab the numbered priority lines (a leading "Cast " dropped) with `(note: ...)` for each line's note, then the
tab's notes. `--json` prints the same with each line's spell ids and names.

A URL loads through `tools/lib/pageload.py` (plain fetch, then headless Firefox). When that fails the tool prints the
page error and its `--headed` hint, and says to save the page (File > Save Page As, HTML) into `docs/reference/` and
pass the file. Spell ids resolve to names through the client DB2 (`dev-tools/wowdb2`); with no client data a spell
reads `spell N`.

| page | what is read |
|---|---|
| Icy Veins | `rotation_build_0..3` (single target, AoE, single-target opener, AoE opener). A priority `<li>` is kept when every `rotation_line_preset-N_on\|off` and `rotation_line_talent-N_on\|off` class holds for the build: a build is a `rotation_preset_item`'s `data-preset` list under its `rotation_switch_preset-N` hero tree; talent names are the `rotation_switch_talent-N` labels. A line's note is its `<details><summary>` block or nested list; the tab's classed paragraphs and lists are the tab notes. |
| Wowhead | the guide markup string of `WH.markup.printHtml`. Tabs `Single-Target Priority`, `AoE Priority`, `Opener` (`Op-ST` / `Op-AoE`); the hero tree is the `Hero-*` radio option, the `[div display-options=...]` and `[li display-options=...]` expressions are evaluated against the tree, the opener style and the build; a build is the opener's potion option (the checked one by default). A line's tooltip marker (`[span class=tip tooltip=NAME]`) is matched to its `[tooltip name=NAME]` block by name. The tab's `... Notes` toggler list is printed as notes. |
| Method | `playstyleTab_N` per hero tree: the `Priority:` and `Opener:` lists, the "At two targets" paragraph and the page's Playstyle and Cooldowns prose as notes. The page has no builds and no AoE lists. |

The opener timelines (icon rows) of Icy Veins and Wowhead are not read; the numbered opener sequence is.

Tests: `python3 tools/tests/spec-recon.py` (fixtures trimmed from the saved pages in `tools/tests/spec-recon-fixtures/`).
