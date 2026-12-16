# The Twin Fangs (DungeonEncounter 3421): ability timing references

Sources for when The Twin Fangs' abilities and the Submerge intermission happen, per difficulty. Our boss script is
`boss_twin_fangs` in `src/server/scripts/QuelThalas/TheVenomousAbyss/boss_the_venomous_abyss.cpp`; the
retail guide's mechanics are `twin-fangs-guide.md`.

## Viserio Cooldowns (wowutils)

<https://wowutils.com/viserio-cooldowns/guides/the-venomous-abyss/the-twin-fangs> - a cooldown-planning timeline,
**Mythic only** (the page's notes are labelled Mythic; it names no patch or update date). Read through
`tools/research` (findings: `$RUNTIME_ROOT/research/20261216T084650Z-read-https-wowutils-com-viserio-cooldown/findings.md`).
The chart's icon positions are not machine-readable in the fetched page; the times below are the ones its text
states.

| ability | Mythic times (m:ss) | page note |
|---|---|---|
| Venomous Emergence (window opens) | 0:36, 3:11, 5:46 | circles and Stir the Depths about 10 s after the spawn hit |
| second window | 1:37, 4:12 | after the Feast |
| Submerge (Sanguine Storm intermission) | 2:16, 4:51 | about 18 s of movement |
| Ravenous Feast (left / right / centre soak) | 1:01-1:05, 2:02-2:06, 3:36-3:40, 4:37-4:41, 6:11-6:15, 7:12-7:16 | three strikes per Feast |

Structure: one long phase; the serpents submerge after every second window; the loop is about 2:35
(Submerge 2:16 -> 4:51; Emergence 0:36 -> 3:11 -> 5:46). Mythic: a Feast strike that hits fewer than four players
hits the whole raid at full strength. No timings for raid finder, normal or heroic.

## Warcraft Logs

Raid finder, normal and heroic timings come from Warcraft Logs through `tools/wcl-ref` and `tools/lib/wcl.py`; the
stored kills are `wcl/3421-*`. Thirty cached fights (10 per difficulty: the longest wipes and kills, 305-566 s, 15-30
players) give the table below. Submerge 1308556 logs no event; the submerge is the emergence (Sanguine Storm 1306872
and the Vile Flood 1294293 begincast, within 0.1 s of each other) minus 6 s, and the twins' energy logged on their
casts confirms it.

| | first submerge (n=10) | second submerge (n=7) | energy fill | first set: Deluge / Stone Breaker / Emergence / Ichor / Stir / Feast / set length |
|---|---|---|---|---|
| raid finder | 162.5-162.6 | 350.0-350.1 | 0.614/s | 10 / 27.5 / 41.25 / 50 / 58.75 / 71.25 / 76.25 |
| normal | 162.5-162.6 | 350.0-350.1 | 0.612/s | as raid finder |
| heroic | 143.9-144.5 | 313.9-314.0 | 0.696/s | 8.9 / 25.0, 28.0, 31.0 / 36.7 / 44.4 / 52.2 / 63.3 / 67.75 |

- The times hold to 0.1 s over kills and wipes at any boss health: energy fills at a fixed rate per difficulty.
- Energy stays at 100 through the emergence's Sanguine Storm and Vile Flood and refills from 0 when the sets resume,
  19 s after the emergence: second submerge = emergence + 19 + one fill (raid finder and normal 350.0, heroic 314.0).
- The third full energy is no submerge but the enrage: Vexhul gains Caustic Rain 1308801 and Ithraz a 600 s Sanguine
  Storm 1313532, each hitting the whole raid every 3 s (normal 541.3 s, heroic 487.2 s).
- Uncoiled Wrath 1308583 has no event in any of the 30 fights. Coiling Ichor logs as 1290809, cast 3 s after its
  begincast.
