---
name: wow-spawn-recon
description: Creature behavior reconstruction - which abilities a creature casts, when, on whom and under what condition - from Warcraft Logs cast events (timing), the boss-mod addons and Mythic Dungeon Tools (ability lists), DB2 (spell facts), Wowhead and guides (notes), into a reviewed behavior spec and SmartAI drafts. Read before scripting a creature's abilities.
---

# spawn-recon: sources in, behavior spec + SmartAI drafts out

`tools/spawn-recon/spawn-recon` (uv script; `--help` per command). A sniff shows positions and the casts that
happened; no source shows a script's logic. This tool rebuilds the logic from what many real fights did, and says
how sure it is.

| source | gives |
|---|---|
| Warcraft Logs v2 (`~/.config/wcl.env`, never printed) | cast events per creature over many fights: first-cast delay, repeat interval, target (tank/random/self/ally), health % at cast, interrupted share |
| LittleWigs / BigWigs, DBM (client AddOns) | ability -> creature, mechanic, dispel, environmental cycles, gossip and widget ids |
| Ability lists | a dungeon from Mythic Dungeon Tools, LittleWigs and DBM-Party; a raid (a map Mythic Dungeon Tools does not list; boss-encounter creatures only, no trash) from the client journal (`JournalEncounterSection`, with its difficulty), the boss modules (`BigWigs_<Raid>`, `DBM-Raids-*`: creature ids, bars, gap timers) and EXBoss `EncounterData.lua` (also a column for dungeon bosses); spell facts from DB2 |
| DB2 (`dev-tools/wowdb2`) | cast time, cooldown, range, targets, effects, mechanic |
| Wowhead, guides (Icy Veins, Maxroll, Method, wow.gg) - loaded per Loading pages | ability text, player responses, priorities - notes only |
| `wow-video-recon` | yells, emotes, cast bars seen - cross-check |
| our world DB | current smart_scripts / ScriptName, the gap |

## Loading pages

Wowhead, Icy Veins, Maxroll and other guide pages load with a plain HTTP fetch first. A page the fetch cannot read
(a refusal or a challenge, such as Cloudflare on Icy Veins) loads in headless Firefox (`/usr/bin/firefox` over
WebDriver BiDi) with its own profile under `$RUNTIME_ROOT/cache/firefox-profile`, never the user's. `--headed`
shows the window for a challenge the headless browser cannot pass; the profile keeps the clearance. The browser
reads every tab pane of a tabbed guide; comment tabs are skipped (`--guide-comments` reads them). Pages are
rate-limited and cached; `--guide-html FILE` still reads a page saved from a browser.

## Pipeline

```bash
T=tools/spawn-recon/spawn-recon
$T sources <dungeon|--creature id> --map N   # abilities per creature, per source, the gap vs our DB
$T logs <dungeon> --map N [--difficulty raid-normal|dungeon-normal] [--reports K]
                                            # WCL casts -> timing tables, cached
$T spec <dungeon> --map N --out build/spawn-recon/<name>
                                            # behavior spec (json + md)
$T drafts --out build/spawn-recon/<name>    # smart_scripts.sql + skipped.sql
```

`sources <dungeon-or-raid> --map M [--encounter DungeonEncounterID]` prints the abilities per source with the
journal difficulty (`Mythic only`) and, for a raid, each encounter's creatures with the mismatches between BigWigs,
DBM and our world DB (`--target` / `--world-tsv`). `logs ... --difficulty raid-finder|raid-normal|raid-heroic|raid-mythic (a dungeon takes `dungeon-*`) [--encounter ID]
--reports K` reads K kills per raid encounter from Warcraft Logs (raid codes 1/3/4/5), timed from the fight start;
`mythic+` is a dungeon difficulty and `lfr` a raid one. `drafts` writes no SmartAI for a raid: a raid boss is a C++
script and the spec is its reference.

## The behavior spec

Per creature, per ability: spell id, trigger (in-combat timer, health %, on aggro, on death, aura/stack, ally),
first cast and repeat as min/median/p90 seconds with n, target, interruptible, range, the sources that agree, and
confidence. A difficulty's own numbers come from its own fights; Mythic+ timings are not Normal's. Review like
video-recon's spec: `confirmed` / `edited` per ability; re-running `spec` keeps the review.

## Drafts and slice adoption

`drafts` writes SmartAI rows (UPDATE_IC timers from the reviewed min/max, HEALTH_PCT, AGGRO, targets mapped to
SmartAI target types) with a comment citing n and sources; unreviewed or low-n abilities go to `skipped.sql`. A
slice adopts them in its own tree, in the creature's subject file, and checks them in a pull against the spec. A creature whose
logic needs state (phases, linked casts, energy) is a C++ script; the spec is its reference. The reviewed spec is
committed as `docs/reference/<dungeon>-behavior.md` +
`<dungeon>-behavior-spec.json` (a video-recon scene spec is `<scene>-spec.json`).

## Limits

Timings are statistics of what players saw, not the script; rare abilities need many fights; logs show no cast a
creature skipped; boss scripts keep using the boss mods and logs for phases.
