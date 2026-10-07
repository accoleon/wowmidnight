# Item 219 — the guide compiler's finder-row keying

**Commit `f59463b`** (root tooling): `tools/guide-compiler/compile_guides.py` +
its `README.md`; pinned by `dev-tools/wowdb2/tests/test_compilers.py::GuideKeyingTest`.

## The two defects (measured 2026-09-29)

Both are `tools/guide-compiler` defects: the compiler keys a dungeon body's
`bot_dungeon_guide.instance_map` from the client's `LFGDungeons` finder rows, and
that index admitted only `TypeID = 1` and compared names with a leading article
kept.

* `The Violet Hold` (Northrend) — the guide's 29 positional steps are on map 608,
  but `_norm_lfg_name` kept the leading article, so `"the violet hold"` matched
  only the Legion Timewalking rows on **1494** and never the `Violet Hold` entries
  on 608 this client also ships.
* `The Eye of Eternity` — the raid map **616** has **no `TypeID = 1` finder row at
  all** (its rows are `TypeID = 2`), so the name match fell through to the mage
  class-mount scenario on **1729**; the body's steps then read 103–104 yd outside
  1729's rectangle.

## The fix

* `_norm_lfg_name` strips a leading `the`/`a`/`an` (both sides of the compare).
* The finder index admits `TypeID = 2` (raid) beside `TypeID = 1` (dungeon), both
  with `MapID > 0`. When a name spans two maps the lowest `DifficultyID` wins —
  the original instance over its Timewalking clone (608 diff 1 over 1494 diff 12;
  616 diff 3 over 1729 diff 12).

## Recompile (`--kind routes --coverage --sql`)

`bot_dungeon_guide`: **289 rows / 198 maps** -> **293 rows / 214 maps**. 24 guide
rows moved, 4 guides gained a key, 0 lost. Every move is a raid leaving a
continent or a Timewalking clone for its own instance map:

| guide | before | after |
|---|---|---|
| Northrend Dungeons\\The Violet Hold | 1494 | **608** |
| Northrend Raids\\The Eye of Eternity | 1729 | **616** |
| Northrend Raids\\Icecrown Citadel | 571 | **631** |
| Northrend Raids\\Ulduar | 571 | **603** |
| Northrend Raids\\The Obsidian Sanctum | 571 | **615** |
| Northrend Raids\\The Ruby Sanctum | 571 | **724** |
| Northrend Raids\\Trial of the Crusader / Grand Crusader | 571 | **649** |
| Northrend Raids\\Vault of Archavon | 571 | **624** |
| Cataclysm Raids\\Dragon Soul / Firelands / Throne of the Four Winds | 1 | **967 / 720 / 754** |
| Cataclysm Raids\\Blackwing Descent | 2266 | **669** |
| Cataclysm Raids\\Baradin Hold | 732 | **757** |
| Outland Raids\\Black Temple / Serpentshrine Cavern | 530 | **564 / 548** |
| Pandaria Raids\\Heart of Fear / Mogu'shan Vaults / Siege of Orgrimmar / Throne of Thunder | 870 / 870 / 870 / 1064 | **1009 / 1008 / 1136 / 1098** |
| Draenor Raids\\Blackrock Foundry - Mythic / Hellfire Citadel - Mythic | 1116 | **1205 / 1448** |
| Dragonflight Raids\\Vault of the Incarnates | 2950 | **2522** |
| Battle for Azeroth Raids\\Ny'alotha, the Waking City (wings) | 2801 | **2217** |

Added (previously keyed to no map): `Cataclysm Raids\\The Bastion of Twilight`
(**671**), `Draenor Raids\\Highmaul - Mythic` (**1228**), `The War Within
Raids\\Nerub-Ar Palace` (**2657**), `The War Within Raids\\Liberation of
Undermine` (**2769**).

Compiler counters: `dungeon_zone_off_instance` **1352 -> 625** (a step read
against a rectangle that is not on its guide's instance map), `dungeon_no_map`
**15 -> 9**, `dungeon_kill_far` **2 -> 0**.

## Live re-import (user-authorized 2026-10-06)

`tools/guide-compiler/import-routes.sh` (schema re-apply + `routes.sql` import +
`bot_guide_map` band derivation), 5.5 s, worldserver up (not starting):

```
before: bot_dungeon_guide 289   bot_guide_step 171364   bot_instance_route 3812
after : bot_dungeon_guide 293   bot_guide_step 171807   bot_instance_route 3973
live keys: The Violet Hold -> 608, The Eye of Eternity -> 616,
           Icecrown Citadel -> 631, Ulduar -> 603, Dragon Soul -> 967
steps:     The Violet Hold 81 rows on map 608; The Eye of Eternity 22 rows on 616
```

`BotGuideMgr::Load()` is boot-only (`_loaded` guard), so the running worldserver
still holds the pre-import index; the corrected keys take effect on its next
restart.

## Test

`dev-tools/wowdb2/tests/test_compilers.py::GuideKeyingTest` — the article rule
plus the finder index against the real client data (dungeons **and** raids), run
by `./check.sh`'s full tier.
