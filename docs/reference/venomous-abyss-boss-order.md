# The Venomous Abyss (map 3004): boss order per difficulty

The order in which groups kill the eight bosses, per difficulty, and the order the instance script enforces.
Sources: the raid guides below, and the kill order from Warcraft Logs reports (zone 53), whose method, sample
and per-report exceptions are in `docs/evidence/i1385/wcl/README.md` ("Order per difficulty") and `order.json`.

| boss | DungeonEncounter | JournalEncounter | journal order |
|---|---|---|---|
| Nek'zali | 3470 | 2888 | 1 |
| Entombed Sentinels | 3445 | 2874 | 2 |
| The Lost Explorers | 3497 | 2894 | 3 |
| Vashnik | 3455 | 2882 | 4 |
| Sszorak | 3420 | 2871 | 5 |
| The Twin Fangs | 3421 | 2887 | 6 |
| The Coiled Altar | 3429 | 2883 | 7 |
| Ula'tek | 3492 | 2895 | 8 |

## Raid Finder (difficulty 17): four separate runs

Each wing is its own queue (LFGDungeons row) and its own instance, holding only that wing's two bosses. A
player queues the wings in any order; a wing is complete when its second boss dies.

| LFGDungeons | wing | first boss | second boss | in-wing order held in logs |
|---|---|---|---|---|
| 3316 | The Soulcoilers | Nek'zali | The Twin Fangs | 32 of 34 |
| 3317 | The Essence of Venom | Entombed Sentinels | Vashnik | 35 of 36 |
| 3318 | The Serpent Warren | The Lost Explorers | Sszorak | 30 of 30 |
| 3319 | The Tomb of Ula'tek | The Coiled Altar | Ula'tek | 35 of 36 |

The wing pairing matches the kill pairs in the logs (both bosses killed in the same report: 126/128, 100/105,
82/83, 107/109 for the four wings). Across wings the order is the queue order, so no cross-wing precedence
holds (40-60% either way).

The LFGDungeons `FinalEncounterID` in DB2 is wrong for these rows: 3316 names Nek'zali (2888) and 3317-3319
name Entombed Sentinels (2874). `LFGMgr` reads that field to decide that a dungeon is finished.

## Normal, Heroic and Mythic (difficulties 14, 15, 16): one run

One instance holds all eight bosses.

1. **Nek'zali** first. It opens both branches and The Coiled Altar.
2. **Two branches, in either order**: Entombed Sentinels -> Vashnik, and The Lost Explorers -> Sszorak. The
   Entombed Sentinels branch goes first in 88% of normal, 72% of heroic and 65% of mythic runs. On mythic, 5 of
   59 runs interleave the branches (The Lost Explorers -> Entombed Sentinels -> Vashnik -> Sszorak).
3. **The Twin Fangs** after all four branch bosses; no run in the sample breaks this.
4. **The Coiled Altar -> Ula'tek**: The Coiled Altar always comes before Ula'tek, and opens once Nek'zali is
   dead, not only after The Twin Fangs. Most groups kill it after The Twin Fangs (normal 52 of 53, heroic 95 of
   99); on mythic 18 of 46 runs kill The Coiled Altar before The Twin Fangs, most of them straight after
   Nek'zali.

Most common full sequences:

| difficulty | sequence | runs |
|---|---|---|
| Normal | Nek'zali, Entombed Sentinels, Vashnik, The Lost Explorers, Sszorak, The Twin Fangs, The Coiled Altar, Ula'tek | 43 of 58 |
| Normal | Nek'zali, The Lost Explorers, Sszorak, Entombed Sentinels, Vashnik, The Twin Fangs, The Coiled Altar, Ula'tek | 5 of 58 |
| Heroic | Nek'zali, Entombed Sentinels, Vashnik, The Lost Explorers, Sszorak, The Twin Fangs, The Coiled Altar, Ula'tek | 65 of 107 |
| Heroic | Nek'zali, The Lost Explorers, Sszorak, Entombed Sentinels, Vashnik, The Twin Fangs, The Coiled Altar, Ula'tek | 26 of 107 |
| Mythic | Nek'zali, Entombed Sentinels, Vashnik, The Lost Explorers, Sszorak, The Twin Fangs, The Coiled Altar, Ula'tek | 13 of 69 |
| Mythic | Nek'zali, The Coiled Altar, Ula'tek, The Lost Explorers, Sszorak, Entombed Sentinels, Vashnik, The Twin Fangs | 10 of 69 |

The guides state the Normal route as Nek'zali, the two branches, The Twin Fangs, The Coiled Altar, Ula'tek
and do not mention the early Coiled Altar.

## What the instance script enforces

`instance_the_venomous_abyss.cpp`, `RequirementsMet`:

| boss | script requires | retail order (logs) |
|---|---|---|
| Entombed Sentinels, The Lost Explorers | nothing | Nek'zali |
| Vashnik | nothing | Entombed Sentinels |
| Sszorak | nothing | The Lost Explorers |
| The Twin Fangs | Entombed Sentinels, Vashnik, The Lost Explorers, Sszorak | the same |
| The Coiled Altar | The Twin Fangs | Nek'zali |
| Ula'tek | The Twin Fangs | The Coiled Altar |

The script's single-instance gates also apply in a raid finder wing instance, where the other wings' bosses
are never killed: wing 3316 cannot reach The Twin Fangs and wing 3319 cannot reach The Coiled Altar or Ula'tek.

## Sources

- https://warcraft.wiki.gg/wiki/Venomous_Abyss
- https://expcarry.com/venomous-abyss-raid-overview-wow-midnight
- https://wowcoach.gg/blog/wow-midnight-season-2-venomous-abyss-prep
- Warcraft Logs API v2, zone 53, difficulties 1 (Raid Finder), 3 (Normal), 4 (Heroic), 5 (Mythic):
  `docs/evidence/i1385/wcl/order.json`, `wings.json`
