# The Twin Fangs (DungeonEncounter 3421): submerge and ability timings from Warcraft Logs

Source: 30 retail fights (10 raid finder, 10 normal, 10 heroic), chosen from the fight lists already in the Warcraft Logs response cache: per difficulty the 3 longest wipes, the 4 longest kills and 3 fights of 175-320 s, one fight per report. One query per fight: `events(dataType: Casts, hostilityType: Enemies, includeResources: true)` (every enemy begincast/cast with the caster's energy), plus `fights(fightIDs)` for size and health. Scripts: `analyze.py`, `submerge_edge.py`, `report.py` in this directory; raw per-fight data in `results.json`.

## How the submerge is measured

- Submerge 1308556 has **no event in the logs** (0 events of any type in 4 fights checked with `filterExpression: "ability.id in (1308556)"`); the twins simply stop acting. The anchor is the emergence: Ithraz's Sanguine Storm 1306872 cast and Vexhul's Vile Flood 1294293 begincast, which land on the same 0.1 s. The submerge is taken as emergence - 6 s (our script's gap).
- The bosses carry **energy** (classResources type 3, max 100) on every cast, so the fill is visible directly. Vexhul's readings ride on Eternal Venom 1290336 casts it is credited with, so it has many samples: in raid finder/normal its energy reads 99 at up to 162.41 s and 100 from 162.76 s (earliest), heroic 98 at 143.83 s and 100 from 145.35 s; that brackets the energy cap at 162.5 s (raid finder/normal) and ~144.5 s (heroic).
- Energy stays at 100 through the submerge and the 18 s Sanguine Storm/Vile Flood, then reads 0 at ~188 s (Vexhul 0 at 188.12 s in A32JKL97CbmBWTwP#7) and refills at the same rate. Linear fits of Ithraz's readings per cycle (integer-floored, so a fit's 100-crossing reads ~1 s late) are in the per-fight blocks.

## Findings against boss_twin_fangs (EnergyFillMs 162500, SetsAfterSubmerge 19 s, 76 s sets, energy reset at SUBMERGE_END)

1. **First submerge, raid finder and normal: 162.5 s is right.** 20/20 fights emerge at 168.46-168.59 s (submerge 162.5 s); Vexhul's energy reads 99 at up to 162.41 s and 100 from 162.76 s. Identical to 0.1 s across kills and wipes ending at 0.95-24.86 % health, 15-30 players: a fixed-rate energy fill (0.615/s), not tied to health or casts.
2. **First submerge, heroic: 144.5 s, not 162.5 s.** 10/10 fights emerge at 149.88-150.50 s (median 150.46); energy fills at 0.6956/s (100 in ~144 s, 1.125x the normal rate). The script uses 162.5 s on every difficulty, so on heroic it submerges ~18 s late.
3. **Second submerge is late-starting on retail; ours is 19 s early.** Retail energy holds at 100 through the 18 s Sanguine Storm/Vile Flood and only restarts from 0 when the sets resume (Vexhul 0 at 188.12 s; Ithraz cycle-2 fit crosses 0 at ~188 s normal, ~170.6 s heroic). Second submerge: 350.0 s raid finder/normal (n=14), 314.0 s heroic (n=7) = emergence + 19 + 162.5 (or + 19 + 144.5). The script resets energy at SUBMERGE_END and refills at once, giving 168.5 + 162.5 = 331 s.
4. **The third energy cap is the enrage, not a submerge.** In the two fights that reached it with both twins alive (A32JKL97CbmBWTwP#7 normal, 4FPYv9xTKHgcLfrM#16 heroic), the energy hit 100 (Ithraz 100 at 540.57 s / 486.5 s) and the twins applied Caustic Rain 1308801 (Vexhul) and Sanguine Storm 1313532 (Ithraz, 600 s aura) at 541.3 s / 487.2 s, with raid-wide 1308835/1313533 every 3 s. No Sanguine Storm 1306872 cast and no emergence followed within 23-25 s. The script has no such enrage and would submerge a third time.
5. **Heroic set timings are the normal ones divided by ~1.125** (the energy-rate ratio), except Stone Breaker: Caustic Deluge 8.9 s (script 10), Stone Breaker 25.0/28.0/31.0 s (script 27.5/31/34.5; 3.0 s apart instead of 3.5), Venomous Emergence 36.7 s (41), Coiling Ichor 44.4 s (50), Stir the Depths 52.2 s (58.5), Ravenous Feast 63.3 s (71), set period 67.75 s (76). After the emergence the sets resume after the same 19 s (Caustic Deluge at emergence + 27.9 s, Stone Breaker at emergence + 44.0 s).
6. **Raid finder/normal set offsets match within 0.25 s**: Caustic Deluge 10.0, Stone Breaker 27.5/31.0/34.5, Venomous Emergence 41.25 (script 41), Coiling Ichor 50.0, Stir the Depths 58.75 (script 58.5), Ravenous Feast 71.25 (script 71), set period 76.25 s (script 76), post-emergence sets at + 19 s.
7. **Not seen in these logs:** Submerge 1308556 (no event of any type) and Uncoiled Wrath 1308583 (0 events, including HzcDCymXxA63jk47#8 where Ithraz died at 530.34 s). Coiling Ichor is cast as 1290809 (begincast, cast 3 s later).

## Table

| fight | difficulty | result (boss % at end) | duration s | players | emergence(s) s | submerge(s) s (= emergence - 6) | energy fill rate /s (Ithraz, cycle 1) | enrage (Caustic Rain 1308801 + Sanguine Storm 1313532) |
|---|---|---|---|---|---|---|---|---|
| WjYyJCp9gXqdRm1n#8 | raid-finder | wipe (10.35) | 510.0 | 25 | 168.50, 356.00 | 162.50, 350.00 | 0.6153 | - |
| bzZCMWHjfyv1p9hB#13 | raid-finder | wipe (24.86) | 480.9 | 25 | 168.50, 356.10 | 162.50, 350.10 | 0.612 | - |
| K8YxXFgCZWw2cA3P#10 | raid-finder | wipe (1.08) | 475.8 | 25 | 168.50, 356.00 | 162.50, 350.00 | 0.6155 | - |
| YXAtHNZMrKpmwDzk#6 | raid-finder | kill (0.01) | 501.5 | 24 | 168.50, 356.10 | 162.50, 350.10 | 0.6133 | - |
| b1vQV8acfzpW6jnx#9 | raid-finder | kill (0.01) | 450.7 | 25 | 168.50, 356.00 | 162.50, 350.00 | 0.6142 | - |
| z4PYvngBFXxKfZJ9#19 | raid-finder | kill (0.01) | 449.0 | 25 | 168.50, 356.10 | 162.50, 350.10 | 0.6123 | - |
| aPLMH7xADjg1JB2r#14 | raid-finder | kill (0.01) | 441.2 | 25 | 168.50, 356.10 | 162.50, 350.10 | 0.6136 | - |
| RPLxn3HbtaMAZTcg#7 | raid-finder | wipe (26.39) | 319.6 | 25 | 168.50 | 162.50 | 0.6155 | - |
| aZvACfgMB32thFwY#12 | raid-finder | kill (0.01) | 319.5 | 25 | 168.50 | 162.50 | 0.6124 | - |
| qJghbZf3FC26KWny#20 | raid-finder | wipe (22) | 317.1 | 25 | 168.60 | 162.60 | 0.6111 | - |
| A32JKL97CbmBWTwP#7 | normal | wipe (0.95) | 566.1 | 29 | 168.50, 356.00 | 162.50, 350.00 | 0.6154 | 541.32 |
| dKXQCVMFxL7bNrgf#59 | normal | wipe (4.89) | 527.3 | 25 | 168.50, 356.00 | 162.50, 350.00 | 0.6133 | - |
| hL4aBnKfRZDYvx2y#21 | normal | wipe (19.03) | 467.0 | 22 | 168.50, 356.10 | 162.50, 350.10 | 0.6153 | - |
| HzcDCymXxA63jk47#8 | normal | kill (0.01) | 563.3 | 27 | 168.50, 356.10 | 162.50, 350.10 | 0.6104 | - |
| qvpR8afWNKBADg9m#1 | normal | kill (0.01) | 560.1 | 28 | 168.50, 356.00 | 162.50, 350.00 | 0.6117 | - |
| cGgjT4yWKJCpwMLx#5 | normal | kill (0.01) | 532.4 | 26 | 168.50, 356.00 | 162.50, 350.00 | 0.6138 | - |
| 2YdvzJGxRB3DTk6P#25 | normal | kill (0.01) | 503.5 | 21 | 168.50, 356.00 | 162.50, 350.00 | 0.612 | - |
| C16ZgzW82xT4DK3X#37 | normal | kill (0.01) | 317.7 | 25 | 168.60 | 162.60 | 0.6122 | - |
| v7ZwRarphg6xWKnF#23 | normal | kill (0.01) | 312.5 | 24 | 168.50 | 162.50 | 0.612 | - |
| wzQx3mBqGJycbYN8#28 | normal | kill (0.01) | 305.3 | 20 | 168.50 | 162.50 | 0.612 | - |
| 4FPYv9xTKHgcLfrM#16 | heroic | wipe (9.14) | 509.6 | 30 | 150.50, 320.00 | 144.50, 314.00 | 0.6962 | 487.23 |
| AgRqCbT8pcdBGznX#64 | heroic | wipe (8.94) | 509.2 | 21 | 150.50, 320.00 | 144.50, 314.00 | 0.6959 | - |
| XWCmwrZ3qMHRPTJD#83 | heroic | wipe (6.87) | 506.4 | 30 | 150.50, 320.00 | 144.50, 314.00 | 0.6956 | - |
| T39wyHdYvPLpJMRG#27 | heroic | kill (0.01) | 465.6 | 30 | 150.50, 319.90 | 144.50, 313.90 | 0.6954 | - |
| zTGbYnLQkBJftRXa#33 | heroic | kill (0.01) | 457.0 | 24 | 150.50, 319.90 | 144.50, 313.90 | 0.6968 | - |
| hqkbHAyGnJQ2Wmz1#21 | heroic | kill (0.01) | 453.9 | 15 | 150.40, 320.00 | 144.40, 314.00 | 0.6961 | - |
| pzwCA3TgqbPaG7ZB#123 | heroic | kill (0.01) | 450.8 | 26 | 150.50, 319.90 | 144.50, 313.90 | 0.6954 | - |
| V3CRwpDGBrhYLjqy#8 | heroic | kill (0.01) | 315.2 | 28 | 149.90 | 143.90 | 0.6959 | - |
| nBxVdfJN9126yT3K#84 | heroic | kill (0.01) | 313.8 | 24 | 150.40 | 144.40 | 0.6953 | - |
| G2C8MTQv96p7FtXR#141 | heroic | kill (0.01) | 313.4 | 30 | 150.30 | 144.30 | 0.6955 | - |

## Summary per difficulty

- raid-finder submerge 1: n=10, range 162.50-162.60 s, median 162.50 s
- raid-finder submerge 2: n=7, range 350.00-350.10 s, median 350.10 s
- raid-finder Ithraz energy fill rate: median 0.6137/s over 25 cycle fits (100 / rate = 162.9 s)
  - Caustic Deluge first: median 10.00 s (range 9.98-10.01, n=10)
  - Stone Breaker (begincast) first: median 27.52 s (range 27.46-27.57, n=10)
  - Venomous Emergence first: median 41.27 s (range 41.21-41.29, n=10)
  - Coiling Ichor (begincast) first: median 50.01 s (range 49.99-50.05, n=10)
  - Stir the Depths first: median 58.77 s (range 58.71-58.80, n=10)
  - Ravenous Feast (begincast) first: median 71.26 s (range 71.23-71.29, n=10)
  - Sanguine Storm first: median 168.53 s (range 168.46-168.55, n=10)
  - Vile Flood (begincast) first: median 168.52 s (range 168.46-168.56, n=10)

- normal submerge 1: n=10, range 162.50-162.60 s, median 162.50 s
- normal submerge 2: n=7, range 350.00-350.10 s, median 350.00 s
- normal Ithraz energy fill rate: median 0.6123/s over 27 cycle fits (100 / rate = 163.3 s)
  - Caustic Deluge first: median 9.99 s (range 9.92-10.02, n=10)
  - Stone Breaker (begincast) first: median 27.48 s (range 27.45-27.54, n=10)
  - Venomous Emergence first: median 41.23 s (range 41.19-41.29, n=10)
  - Coiling Ichor (begincast) first: median 49.98 s (range 49.93-50.03, n=10)
  - Stir the Depths first: median 58.73 s (range 58.70-58.80, n=10)
  - Ravenous Feast (begincast) first: median 71.23 s (range 71.19-71.28, n=10)
  - Sanguine Storm first: median 168.50 s (range 168.46-168.59, n=10)
  - Vile Flood (begincast) first: median 168.50 s (range 168.44-168.57, n=10)

- heroic submerge 1: n=10, range 143.90-144.50 s, median 144.50 s
- heroic submerge 2: n=7, range 313.90-314.00 s, median 314.00 s
- heroic Ithraz energy fill rate: median 0.6956/s over 27 cycle fits (100 / rate = 143.8 s)
  - Caustic Deluge first: median 8.88 s (range 8.35-8.92, n=10)
  - Stone Breaker (begincast) first: median 25.01 s (range 24.47-25.05, n=10)
  - Venomous Emergence first: median 36.65 s (range 36.10-36.70, n=10)
  - Coiling Ichor (begincast) first: median 44.44 s (range 43.90-44.51, n=10)
  - Stir the Depths first: median 52.24 s (range 51.71-52.29, n=10)
  - Ravenous Feast (begincast) first: median 63.33 s (range 62.76-63.39, n=10)
  - Sanguine Storm first: median 150.46 s (range 149.88-150.50, n=10)
  - Vile Flood (begincast) first: median 150.46 s (range 149.89-150.50, n=10)

## Per-fight timelines (seconds from the pull; ability start = begincast where the ability has one, else cast)

### WjYyJCp9gXqdRm1n#8 - raid-finder, wipe, 510.0 s, 25 players, boss health at end 10.35%

```
Caustic Deluge 1289192       10.01 86.25 197.52 273.76 385.04 461.28
                             intervals [76.24, 111.27, 76.24, 111.28, 76.24]
Stone Breaker (begincast) 1288538 27.52 31.00 34.52 103.78 107.27 110.78 215.03 218.53 222.02 291.27 294.76 298.26 402.53 406.02 409.55 478.79 482.29 485.79
                             intervals [3.48, 3.52, 69.26, 3.49, 3.51, 104.25, 3.5, 3.49, 69.25, 3.49, 3.5, 104.27, 3.49, 3.53, 69.24, 3.5, 3.5]
Venomous Emergence 1291404   41.29 117.58 228.78 305.03 416.29 492.52
                             intervals [76.29, 111.2, 76.25, 111.26, 76.23]
Coiling Ichor (begincast) 1290809 50.05 126.24 237.52 313.76 425.05 501.29
                             intervals [76.19, 111.28, 76.24, 111.29, 76.24]
Stir the Depths 1290956      58.76 135.04 246.28 322.53 433.82
                             intervals [76.28, 111.24, 76.25, 111.29]
Ravenous Feast (begincast) 1290516 71.27 147.51 258.77 335.02 446.32
                             intervals [76.24, 111.26, 76.25, 111.3]
Sanguine Storm 1306872       168.53 356.04
                             intervals [187.51]
Vile Flood (begincast) 1294293 168.53 356.05
                             intervals [187.52]
emergence 168.50: Ithraz last cast [151.75, 1290516], last energy reading [151.75, 92]; Vexhul last energy <100 [156.37, 96], first 100 [162.82, 100]
emergence 356.00: Ithraz last cast [339.27, 1290516], last energy reading [339.27, 93]; Vexhul last energy <100 [348.33, 99], first 100 [350.33, 100]
Ithraz energy cycle 1: 0.6153/s, fit 0 at 1.5 s, fit 100 at 164.1 s (samples [29.01, 17] .. [151.75, 92])
Ithraz energy cycle 2: 0.6152/s, fit 0 at 188.3 s, fit 100 at 350.9 s (samples [216.52, 17] .. [339.27, 93])
Ithraz energy cycle 3: 0.6127/s, fit 0 at 375.9 s, fit 100 at 539.1 s (samples [404.05, 17] .. [504.29, 79])
```

### bzZCMWHjfyv1p9hB#13 - raid-finder, wipe, 480.9 s, 25 players, boss health at end 24.86%

```
Caustic Deluge 1289192       10.00 87.62 197.56 273.80 385.11 461.33
                             intervals [77.62, 109.94, 76.24, 111.31, 76.22]
Stone Breaker (begincast) 1288538 27.57 31.04 34.54 103.77 107.27 110.76 215.04 218.53 222.03 291.32 294.81 298.30 402.59 406.08 409.59 478.86
                             intervals [3.47, 3.5, 69.23, 3.5, 3.49, 104.28, 3.49, 3.5, 69.29, 3.49, 3.49, 104.29, 3.49, 3.51, 69.27]
Venomous Emergence 1291404   41.27 117.52 228.80 305.06
                             intervals [76.25, 111.28, 76.26]
Coiling Ichor (begincast) 1290809 50.03 126.25 237.56 313.80
                             intervals [76.22, 111.31, 76.24]
Stir the Depths 1290956      58.80 135.03 246.33 322.56
                             intervals [76.23, 111.3, 76.23]
Ravenous Feast (begincast) 1290516 71.29 147.52 258.81 335.05 446.33
                             intervals [76.23, 111.29, 76.24, 111.28]
Vile Flood (begincast) 1294293 168.52 356.06
                             intervals [187.54]
Sanguine Storm 1306872       168.54 356.06
                             intervals [187.52]
emergence 168.50: Ithraz last cast [151.78, 1290516], last energy reading [151.78, 92]; Vexhul last energy <100 [162.41, 99], first 100 [162.76, 100]
emergence 356.10: Ithraz last cast [339.3, 1290516], last energy reading [339.3, 93]; Vexhul last energy <100 [349.36, 99], first 100 None
Ithraz energy cycle 1: 0.6120/s, fit 0 at 0.9 s, fit 100 at 164.3 s (samples [29.03, 17] .. [151.78, 92])
Ithraz energy cycle 2: 0.6126/s, fit 0 at 187.9 s, fit 100 at 351.2 s (samples [216.56, 17] .. [339.3, 93])
Ithraz energy cycle 3: 0.6130/s, fit 0 at 376.1 s, fit 100 at 539.2 s (samples [388.69, 8] .. [480.37, 64])
```

### K8YxXFgCZWw2cA3P#10 - raid-finder, wipe, 475.8 s, 25 players, boss health at end 1.08%

```
Caustic Deluge 1289192       9.98 86.23 197.50 273.77 385.09 461.32
                             intervals [76.25, 111.27, 76.27, 111.32, 76.23]
Stone Breaker (begincast) 1288538 27.46 30.97 34.46 103.72 107.22 110.70 215.01 218.52 222.03 291.26 294.75 298.27 402.57 406.09 409.59
                             intervals [3.51, 3.49, 69.26, 3.5, 3.48, 104.31, 3.51, 3.51, 69.23, 3.49, 3.52, 104.3, 3.52, 3.5]
Venomous Emergence 1291404   41.21 117.47 228.76 305.01 416.31
                             intervals [76.26, 111.29, 76.25, 111.3]
Coiling Ichor (begincast) 1290809 49.99 126.21 237.51 313.75 425.05
                             intervals [76.22, 111.3, 76.24, 111.3]
Stir the Depths 1290956      58.71 134.98 246.26 322.53 433.83
                             intervals [76.27, 111.28, 76.27, 111.3]
Ravenous Feast (begincast) 1290516 71.24 147.48 258.77 335.01 446.31
                             intervals [76.24, 111.29, 76.24, 111.3]
Sanguine Storm 1306872       168.46 356.01
                             intervals [187.55]
Vile Flood (begincast) 1294293 168.46 356.02
                             intervals [187.56]
emergence 168.50: Ithraz last cast [160.43, 1295115], last energy reading [160.43, 98]; Vexhul last energy <100 [160.38, 98], first 100 [166.69, 100]
emergence 356.00: Ithraz last cast [339.28, 1290516], last energy reading [339.28, 93]; Vexhul last energy <100 [347.82, 98], first 100 [350.37, 100]
Ithraz energy cycle 1: 0.6155/s, fit 0 at 1.5 s, fit 100 at 164.0 s (samples [28.97, 17] .. [160.43, 98])
Ithraz energy cycle 2: 0.6131/s, fit 0 at 188.0 s, fit 100 at 351.1 s (samples [204.18, 10] .. [339.28, 93])
Ithraz energy cycle 3: 0.6185/s, fit 0 at 376.4 s, fit 100 at 538.1 s (samples [379.48, 2] .. [457.57, 50])
```

### YXAtHNZMrKpmwDzk#6 - raid-finder, kill, 501.5 s, 24 players, boss health at end 0.01%

```
Caustic Deluge 1289192       10.00 86.27 197.54 273.78 385.08 461.31
                             intervals [76.27, 111.27, 76.24, 111.3, 76.23]
Stone Breaker (begincast) 1288538 27.52 31.02 34.53 103.77 107.29 110.78 215.06 218.55 222.06 291.30 294.80 298.31 402.59 406.10 409.59 478.82 482.33 485.82
                             intervals [3.5, 3.51, 69.24, 3.52, 3.49, 104.28, 3.49, 3.51, 69.24, 3.5, 3.51, 104.28, 3.51, 3.49, 69.23, 3.51, 3.49]
Venomous Emergence 1291404   41.26 117.50 228.82 305.05 416.34 492.56
                             intervals [76.24, 111.32, 76.23, 111.29, 76.22]
Coiling Ichor (begincast) 1290809 50.01 126.25 237.57 313.81 425.07
                             intervals [76.24, 111.32, 76.24, 111.26]
Stir the Depths 1290956      58.78 135.02 246.30 322.57 433.85
                             intervals [76.24, 111.28, 76.27, 111.28]
Ravenous Feast (begincast) 1290516 71.25 147.53 258.78 335.05 446.34
                             intervals [76.28, 111.25, 76.27, 111.29]
Sanguine Storm 1306872       168.54 356.08
                             intervals [187.54]
Vile Flood (begincast) 1294293 168.56 356.09
                             intervals [187.53]
emergence 168.50: Ithraz last cast [151.77, 1290516], last energy reading [151.77, 92]; Vexhul last energy <100 [161.76, 99], first 100 [166.22, 100]
emergence 356.10: Ithraz last cast [339.28, 1290516], last energy reading [339.28, 93]; Vexhul last energy <100 [346.18, 97], first 100 [352.81, 100]
Ithraz energy cycle 1: 0.6133/s, fit 0 at 0.9 s, fit 100 at 164.0 s (samples [14.01, 8] .. [151.77, 92])
Ithraz energy cycle 2: 0.6144/s, fit 0 at 188.0 s, fit 100 at 350.8 s (samples [192.21, 3] .. [339.28, 93])
Ithraz energy cycle 3: 0.6122/s, fit 0 at 376.0 s, fit 100 at 539.4 s (samples [380.37, 3] .. [487.33, 68])
```

### b1vQV8acfzpW6jnx#9 - raid-finder, kill, 450.7 s, 25 players, boss health at end 0.01%

```
Caustic Deluge 1289192       10.00 86.26 197.54 273.80 385.08
                             intervals [76.26, 111.28, 76.26, 111.28]
Stone Breaker (begincast) 1288538 27.52 31.03 34.53 103.77 107.27 110.74 215.04 218.53 222.03 291.27 294.77 298.28 402.61 406.09 409.60
                             intervals [3.51, 3.5, 69.24, 3.5, 3.47, 104.3, 3.49, 3.5, 69.24, 3.5, 3.51, 104.33, 3.48, 3.51]
Venomous Emergence 1291404   41.24 117.52 228.81 305.03 416.35
                             intervals [76.28, 111.29, 76.22, 111.32]
Coiling Ichor (begincast) 1290809 50.03 126.27 237.53 313.79 425.09
                             intervals [76.24, 111.26, 76.26, 111.3]
Stir the Depths 1290956      58.77 134.99 246.32 322.56 433.85
                             intervals [76.22, 111.33, 76.24, 111.29]
Ravenous Feast (begincast) 1290516 71.27 147.50 258.82 335.05
                             intervals [76.23, 111.32, 76.23]
Sanguine Storm 1306872       168.49 356.04
                             intervals [187.55]
Vile Flood (begincast) 1294293 168.50 356.04
                             intervals [187.54]
emergence 168.50: Ithraz last cast [151.76, 1290516], last energy reading [151.76, 92]; Vexhul last energy <100 [161.75, 99], first 100 [166.75, 100]
emergence 356.00: Ithraz last cast [339.29, 1290516], last energy reading [339.29, 93]; Vexhul last energy <100 [349.03, 99], first 100 [351.78, 100]
Ithraz energy cycle 1: 0.6142/s, fit 0 at 1.2 s, fit 100 at 164.0 s (samples [3.83, 1] .. [151.76, 92])
Ithraz energy cycle 2: 0.6137/s, fit 0 at 188.1 s, fit 100 at 351.0 s (samples [216.54, 17] .. [339.29, 93])
Ithraz energy cycle 3: 0.6299/s, fit 0 at 376.9 s, fit 100 at 535.7 s (samples [404.12, 17] .. [428.09, 32])
```

### z4PYvngBFXxKfZJ9#19 - raid-finder, kill, 449.0 s, 25 players, boss health at end 0.01%

```
Caustic Deluge 1289192       10.01 86.26 197.54 273.78 385.10
                             intervals [76.25, 111.28, 76.24, 111.32]
Stone Breaker (begincast) 1288538 27.52 31.03 34.54 103.79 107.28 110.78 215.04 218.54 222.03 291.30 294.79 298.29 402.57 406.06 409.57
                             intervals [3.51, 3.51, 69.25, 3.49, 3.5, 104.26, 3.5, 3.49, 69.27, 3.49, 3.5, 104.28, 3.49, 3.51]
Venomous Emergence 1291404   41.27 117.51 228.80 305.04 416.32
                             intervals [76.24, 111.29, 76.24, 111.28]
Coiling Ichor (begincast) 1290809 50.00 126.24 237.54 313.81
                             intervals [76.24, 111.3, 76.27]
Stir the Depths 1290956      58.77 135.04 246.29 322.58 433.83
                             intervals [76.27, 111.25, 76.29, 111.25]
Ravenous Feast (begincast) 1290516 71.25 147.52 258.80 335.04
                             intervals [76.27, 111.28, 76.24]
Sanguine Storm 1306872       168.51 356.07
                             intervals [187.56]
Vile Flood (begincast) 1294293 168.51 356.07
                             intervals [187.56]
emergence 168.50: Ithraz last cast [151.78, 1290516], last energy reading [151.78, 92]; Vexhul last energy <100 [160.38, 98], first 100 [164.77, 100]
emergence 356.10: Ithraz last cast [339.3, 1290516], last energy reading [339.3, 93]; Vexhul last energy <100 [343.69, 96], first 100 None
Ithraz energy cycle 1: 0.6123/s, fit 0 at 0.9 s, fit 100 at 164.2 s (samples [4.82, 2] .. [151.78, 92])
Ithraz energy cycle 2: 0.6144/s, fit 0 at 188.2 s, fit 100 at 350.9 s (samples [195.34, 4] .. [339.3, 93])
```

### aPLMH7xADjg1JB2r#14 - raid-finder, kill, 441.2 s, 25 players, boss health at end 0.01%

```
Caustic Deluge 1289192       9.99 86.24 197.52 273.76 385.04
                             intervals [76.25, 111.28, 76.24, 111.28]
Stone Breaker (begincast) 1288538 27.53 31.04 34.51 103.76 107.26 110.77 215.03 218.51 222.03 291.29 294.77 298.26
                             intervals [3.51, 3.47, 69.25, 3.5, 3.51, 104.26, 3.48, 3.52, 69.26, 3.48, 3.49]
Venomous Emergence 1291404   41.27 117.51 228.76 304.99 416.31
                             intervals [76.24, 111.25, 76.23, 111.32]
Coiling Ichor (begincast) 1290809 50.03 126.26 237.52 313.76
                             intervals [76.23, 111.26, 76.24]
Stir the Depths 1290956      58.77 135.00 246.27 322.53 433.81
                             intervals [76.23, 111.27, 76.26, 111.28]
Ravenous Feast (begincast) 1290516 71.26 147.50 258.77 335.03
                             intervals [76.24, 111.27, 76.26]
Sanguine Storm 1306872       168.50 356.06
                             intervals [187.56]
Vile Flood (begincast) 1294293 168.50 356.06
                             intervals [187.56]
emergence 168.50: Ithraz last cast [151.76, 1290516], last energy reading [151.76, 92]; Vexhul last energy <100 [162.0, 99], first 100 [164.08, 100]
emergence 356.10: Ithraz last cast [339.28, 1290516], last energy reading [339.28, 93]; Vexhul last energy <100 [349.21, 99], first 100 [351.47, 100]
Ithraz energy cycle 1: 0.6136/s, fit 0 at 1.2 s, fit 100 at 164.1 s (samples [3.94, 1] .. [151.76, 92])
Ithraz energy cycle 2: 0.6147/s, fit 0 at 188.2 s, fit 100 at 350.9 s (samples [216.51, 17] .. [339.28, 93])
```

### RPLxn3HbtaMAZTcg#7 - raid-finder, wipe, 319.6 s, 25 players, boss health at end 26.39%

```
Caustic Deluge 1289192       10.00 86.24 197.55 273.79
                             intervals [76.24, 111.31, 76.24]
Stone Breaker (begincast) 1288538 27.49 30.98 34.49 103.74 107.25 110.75 215.05 218.56 222.06 291.28 294.79 298.28
                             intervals [3.49, 3.51, 69.25, 3.51, 3.5, 104.3, 3.51, 3.5, 69.22, 3.51, 3.49]
Venomous Emergence 1291404   41.23 117.50 228.81 305.05
                             intervals [76.27, 111.31, 76.24]
Coiling Ichor (begincast) 1290809 50.01 126.24 237.54 313.77
                             intervals [76.23, 111.3, 76.23]
Stir the Depths 1290956      58.76 135.01 246.30
                             intervals [76.25, 111.29]
Ravenous Feast (begincast) 1290516 71.23 147.50 258.78
                             intervals [76.27, 111.28]
Sanguine Storm 1306872       168.54
                             intervals []
Vile Flood (begincast) 1294293 168.54
                             intervals []
emergence 168.50: Ithraz last cast [151.75, 1290516], last energy reading [151.75, 92]; Vexhul last energy <100 [161.27, 99], first 100 [167.45, 100]
Ithraz energy cycle 1: 0.6155/s, fit 0 at 1.5 s, fit 100 at 164.0 s (samples [28.99, 17] .. [151.75, 92])
Ithraz energy cycle 2: 0.6117/s, fit 0 at 187.8 s, fit 100 at 351.2 s (samples [216.56, 17] .. [316.78, 79])
```

### aZvACfgMB32thFwY#12 - raid-finder, kill, 319.5 s, 25 players, boss health at end 0.01%

```
Caustic Deluge 1289192       10.00 86.23 197.54 273.77
                             intervals [76.23, 111.31, 76.23]
Stone Breaker (begincast) 1288538 27.52 31.00 34.53 103.74 107.24 110.73 215.03 218.50 221.99 291.27 294.77 298.27
                             intervals [3.48, 3.53, 69.21, 3.5, 3.49, 104.3, 3.47, 3.49, 69.28, 3.5, 3.5]
Venomous Emergence 1291404   41.23 117.52 228.81 305.00
                             intervals [76.29, 111.29, 76.19]
Coiling Ichor (begincast) 1290809 50.00 126.24 237.51
                             intervals [76.24, 111.27]
Stir the Depths 1290956      58.75 135.00 246.29
                             intervals [76.25, 111.29]
Ravenous Feast (begincast) 1290516 71.26 147.52 258.77
                             intervals [76.26, 111.25]
Vile Flood (begincast) 1294293 168.52
                             intervals []
Sanguine Storm 1306872       168.52
                             intervals []
emergence 168.50: Ithraz last cast [151.77, 1290516], last energy reading [151.77, 92]; Vexhul last energy <100 [152.31, 93], first 100 [163.23, 100]
Ithraz energy cycle 1: 0.6124/s, fit 0 at 0.9 s, fit 100 at 164.2 s (samples [3.08, 1] .. [151.77, 92])
Ithraz energy cycle 2: 0.6167/s, fit 0 at 188.3 s, fit 100 at 350.5 s (samples [216.52, 17] .. [296.32, 67])
```

### qJghbZf3FC26KWny#20 - raid-finder, wipe, 317.1 s, 25 players, boss health at end 22%

```
Caustic Deluge 1289192       9.99 86.26 197.58 273.85
                             intervals [76.27, 111.32, 76.27]
Stone Breaker (begincast) 1288538 27.51 31.01 34.51 103.78 107.27 110.76 215.07 218.57 222.07 291.33 294.82 298.32
                             intervals [3.5, 3.5, 69.27, 3.49, 3.49, 104.31, 3.5, 3.5, 69.26, 3.49, 3.5]
Venomous Emergence 1291404   41.27 117.52 228.81 305.08
                             intervals [76.25, 111.29, 76.27]
Coiling Ichor (begincast) 1290809 50.00 126.25 237.59 313.84
                             intervals [76.25, 111.34, 76.25]
Stir the Depths 1290956      58.79 135.01 246.35
                             intervals [76.22, 111.34]
Ravenous Feast (begincast) 1290516 71.27 147.51 258.85
                             intervals [76.24, 111.34]
Sanguine Storm 1306872       168.55
                             intervals []
Vile Flood (begincast) 1294293 168.55
                             intervals []
emergence 168.60: Ithraz last cast [151.76, 1290516], last energy reading [151.76, 92]; Vexhul last energy <100 [161.59, 99], first 100 [165.58, 100]
Ithraz energy cycle 1: 0.6111/s, fit 0 at 0.7 s, fit 100 at 164.4 s (samples [29.02, 17] .. [151.76, 92])
Ithraz energy cycle 2: 0.6145/s, fit 0 at 188.2 s, fit 100 at 351.0 s (samples [216.57, 17] .. [316.85, 79])
```

### A32JKL97CbmBWTwP#7 - normal, wipe, 566.1 s, 29 players, boss health at end 0.95%

```
Caustic Deluge 1289192       9.98 86.19 197.48 273.76 385.02 461.28
                             intervals [76.21, 111.29, 76.28, 111.26, 76.26]
Stone Breaker (begincast) 1288538 27.46 30.95 34.45 103.72 107.23 110.73 214.97 218.47 221.97 291.23 294.74 298.22 402.55 406.06 409.55 478.78 482.27 485.77
                             intervals [3.49, 3.5, 69.27, 3.51, 3.5, 104.24, 3.5, 3.5, 69.26, 3.51, 3.48, 104.33, 3.51, 3.49, 69.23, 3.49, 3.5]
Venomous Emergence 1291404   41.21 117.44 228.74 305.00 416.27 492.53
                             intervals [76.23, 111.3, 76.26, 111.27, 76.26]
Coiling Ichor (begincast) 1290809 49.97 126.22 237.47 313.75 425.05 501.26
                             intervals [76.25, 111.25, 76.28, 111.3, 76.21]
Stir the Depths 1290956      58.70 135.01 246.25 322.51 433.78 510.05
                             intervals [76.31, 111.24, 76.26, 111.27, 76.27]
Ravenous Feast (begincast) 1290516 71.23 147.47 258.75 334.98 446.26 522.55
                             intervals [76.24, 111.28, 76.23, 111.28, 76.29]
Vile Flood (begincast) 1294293 168.50 356.02
                             intervals [187.52]
Sanguine Storm 1306872       168.50 356.02
                             intervals [187.52]
emergence 168.50: Ithraz last cast [151.75, 1290516], last energy reading [151.75, 92]; Vexhul last energy <100 [152.12, 93], first 100 [167.32, 100]
emergence 356.00: Ithraz last cast [339.22, 1290516], last energy reading [339.22, 93]; Vexhul last energy <100 [348.62, 99], first 100 [354.59, 100]
Ithraz energy cycle 1: 0.6154/s, fit 0 at 1.5 s, fit 100 at 164.0 s (samples [28.97, 17] .. [151.75, 92])
Ithraz energy cycle 2: 0.6148/s, fit 0 at 188.2 s, fit 100 at 350.9 s (samples [191.79, 2] .. [339.22, 93])
Ithraz energy cycle 3: 0.6101/s, fit 0 at 375.7 s, fit 100 at 539.6 s (samples [380.18, 3] .. [540.57, 100])
enrage at 541.32 s: Vexhul Caustic Rain 1308801 and Ithraz Sanguine Storm 1313532 (600 s), raid-wide 1308835/1313533 every 3 s; no Sanguine Storm 1306872 cast, no submerge
```

### dKXQCVMFxL7bNrgf#59 - normal, wipe, 527.3 s, 25 players, boss health at end 4.89%

```
Caustic Deluge 1289192       9.97 86.22 197.52 273.76 385.04 461.30
                             intervals [76.25, 111.3, 76.24, 111.28, 76.26]
Stone Breaker (begincast) 1288538 27.48 30.98 34.48 103.71 107.23 110.72 215.02 218.50 221.99 291.28 294.81 298.27 402.56 406.05 409.56 478.80 482.30 485.80
                             intervals [3.5, 3.5, 69.23, 3.52, 3.49, 104.3, 3.48, 3.49, 69.29, 3.53, 3.46, 104.29, 3.49, 3.51, 69.24, 3.5, 3.5]
Venomous Emergence 1291404   41.22 117.47 228.76 305.02 416.30 492.54
                             intervals [76.25, 111.29, 76.26, 111.28, 76.24]
Coiling Ichor (begincast) 1290809 49.98 126.20 237.50 313.77 425.05 501.31
                             intervals [76.22, 111.3, 76.27, 111.28, 76.26]
Stir the Depths 1290956      58.73 135.02 246.28 322.53 433.84 510.08
                             intervals [76.29, 111.26, 76.25, 111.31, 76.24]
Ravenous Feast (begincast) 1290516 71.23 147.45 258.76 335.02 446.30 522.55
                             intervals [76.22, 111.31, 76.26, 111.28, 76.25]
Sanguine Storm 1306872       168.47 356.03
                             intervals [187.56]
Vile Flood (begincast) 1294293 168.47 356.03
                             intervals [187.56]
emergence 168.50: Ithraz last cast [151.71, 1290516], last energy reading [151.71, 92]; Vexhul last energy <100 [160.85, 98], first 100 [166.94, 100]
emergence 356.00: Ithraz last cast [339.28, 1290516], last energy reading [339.28, 93]; Vexhul last energy <100 [345.77, 97], first 100 None
Ithraz energy cycle 1: 0.6133/s, fit 0 at 1.1 s, fit 100 at 164.1 s (samples [29.05, 17] .. [151.71, 92])
Ithraz energy cycle 2: 0.6130/s, fit 0 at 187.9 s, fit 100 at 351.0 s (samples [216.51, 17] .. [339.28, 93])
Ithraz energy cycle 3: 0.6127/s, fit 0 at 376.0 s, fit 100 at 539.2 s (samples [404.07, 17] .. [526.81, 92])
```

### hL4aBnKfRZDYvx2y#21 - normal, wipe, 467.0 s, 22 players, boss health at end 19.03%

```
Caustic Deluge 1289192       10.01 86.27 197.54 273.77 385.08 461.33
                             intervals [76.26, 111.27, 76.23, 111.31, 76.25]
Stone Breaker (begincast) 1288538 27.51 31.02 34.52 103.76 107.26 110.77 215.04 218.53 222.04 291.27 294.77 298.27 402.60 406.09 409.58
                             intervals [3.51, 3.5, 69.24, 3.5, 3.51, 104.27, 3.49, 3.51, 69.23, 3.5, 3.5, 104.33, 3.49, 3.49]
Venomous Emergence 1291404   41.29 117.52 228.78 305.02 416.34
                             intervals [76.23, 111.26, 76.24, 111.32]
Coiling Ichor (begincast) 1290809 50.03 126.27 237.53 313.79 425.10
                             intervals [76.24, 111.26, 76.26, 111.31]
Stir the Depths 1290956      58.80 135.01 246.31 322.54 433.86
                             intervals [76.21, 111.3, 76.23, 111.32]
Ravenous Feast (begincast) 1290516 71.25 147.52 258.79 335.05 446.36
                             intervals [76.27, 111.27, 76.26, 111.31]
Sanguine Storm 1306872       168.53 356.05
                             intervals [187.52]
Vile Flood (begincast) 1294293 168.53 356.06
                             intervals [187.53]
emergence 168.50: Ithraz last cast [151.77, 1290516], last energy reading [151.77, 92]; Vexhul last energy <100 [160.16, 98], first 100 [163.97, 100]
emergence 356.10: Ithraz last cast [339.29, 1290516], last energy reading [339.29, 93]; Vexhul last energy <100 [349.17, 99], first 100 [354.92, 100]
Ithraz energy cycle 1: 0.6153/s, fit 0 at 1.5 s, fit 100 at 164.0 s (samples [29.04, 17] .. [151.77, 92])
Ithraz energy cycle 2: 0.6130/s, fit 0 at 188.2 s, fit 100 at 351.3 s (samples [191.86, 2] .. [339.29, 93])
Ithraz energy cycle 3: 0.6230/s, fit 0 at 376.5 s, fit 100 at 537.1 s (samples [379.93, 2] .. [450.62, 46])
```

### HzcDCymXxA63jk47#8 - normal, kill, 563.3 s, 27 players, boss health at end 0.01%

```
Caustic Deluge 1289192       10.01 86.26 197.53 273.77 385.10 461.36
                             intervals [76.25, 111.27, 76.24, 111.33, 76.26]
Stone Breaker (begincast) 1288538 27.50 31.02 34.49 103.74 107.25 110.74 215.04 218.53 222.03 291.29 294.81 298.30 402.60 406.10 409.60 478.84 482.34 485.84
                             intervals [3.52, 3.47, 69.25, 3.51, 3.49, 104.3, 3.49, 3.5, 69.26, 3.52, 3.49, 104.3, 3.5, 3.5, 69.24, 3.5, 3.5]
Venomous Emergence 1291404   41.24 117.50 228.78 305.02 416.34 492.61
                             intervals [76.26, 111.28, 76.24, 111.32, 76.27]
Coiling Ichor (begincast) 1290809 50.02 126.23 237.54 313.77 425.07 501.33
                             intervals [76.21, 111.31, 76.23, 111.3, 76.26]
Stir the Depths 1290956      58.73 135.03 246.31 322.56 433.88 510.10
                             intervals [76.3, 111.28, 76.25, 111.32, 76.22]
Ravenous Feast (begincast) 1290516 71.24 147.50 258.75 335.03 446.33 522.60
                             intervals [76.26, 111.25, 76.28, 111.3, 76.27]
Vile Flood (begincast) 1294293 168.53 356.07
                             intervals [187.54]
Sanguine Storm 1306872       168.54 356.07
                             intervals [187.53]
emergence 168.50: Ithraz last cast [151.77, 1290516], last energy reading [151.77, 92]; Vexhul last energy <100 [161.93, 99], first 100 [162.85, 100]
emergence 356.10: Ithraz last cast [339.3, 1290516], last energy reading [339.3, 93]; Vexhul last energy <100 [343.89, 96], first 100 [351.94, 100]
Ithraz energy cycle 1: 0.6104/s, fit 0 at 0.6 s, fit 100 at 164.4 s (samples [5.06, 3] .. [151.77, 92])
Ithraz energy cycle 2: 0.6129/s, fit 0 at 188.0 s, fit 100 at 351.2 s (samples [216.54, 17] .. [339.3, 93])
Ithraz energy cycle 3: 0.6118/s, fit 0 at 375.9 s, fit 100 at 539.4 s (samples [404.1, 17] .. [526.83, 92])
```

### qvpR8afWNKBADg9m#1 - normal, kill, 560.1 s, 28 players, boss health at end 0.01%

```
Caustic Deluge 1289192       10.02 86.22 197.53 273.79 385.09 461.32
                             intervals [76.2, 111.31, 76.26, 111.3, 76.23]
Stone Breaker (begincast) 1288538 27.49 30.99 34.51 103.75 107.25 110.75 215.04 218.52 222.04 291.29 294.79 298.28 402.56 406.04 409.55 478.80 482.32 485.81
                             intervals [3.5, 3.52, 69.24, 3.5, 3.5, 104.29, 3.48, 3.52, 69.25, 3.5, 3.49, 104.28, 3.48, 3.51, 69.25, 3.52, 3.49]
Venomous Emergence 1291404   41.23 117.48 228.75 305.03 416.31 492.60
                             intervals [76.25, 111.27, 76.28, 111.28, 76.29]
Coiling Ichor (begincast) 1290809 49.97 126.23 237.52 313.77 425.05 501.32
                             intervals [76.26, 111.29, 76.25, 111.28, 76.27]
Stir the Depths 1290956      58.73 134.99 246.30 322.54 433.85 510.08
                             intervals [76.26, 111.31, 76.24, 111.31, 76.23]
Ravenous Feast (begincast) 1290516 71.23 147.48 258.78 335.02 446.31 522.58
                             intervals [76.25, 111.3, 76.24, 111.29, 76.27]
Sanguine Storm 1306872       168.47 356.04
                             intervals [187.57]
Vile Flood (begincast) 1294293 168.47 356.04
                             intervals [187.57]
emergence 168.50: Ithraz last cast [151.75, 1290516], last energy reading [151.75, 92]; Vexhul last energy <100 [160.72, 98], first 100 [166.71, 100]
emergence 356.00: Ithraz last cast [339.27, 1290516], last energy reading [339.27, 93]; Vexhul last energy <100 [349.73, 99], first 100 [350.55, 100]
Ithraz energy cycle 1: 0.6117/s, fit 0 at 0.7 s, fit 100 at 164.2 s (samples [29.01, 17] .. [151.75, 92])
Ithraz energy cycle 2: 0.6123/s, fit 0 at 187.8 s, fit 100 at 351.1 s (samples [192.74, 3] .. [339.27, 93])
Ithraz energy cycle 3: 0.6111/s, fit 0 at 375.8 s, fit 100 at 539.5 s (samples [404.07, 17] .. [541.02, 100])
```

### cGgjT4yWKJCpwMLx#5 - normal, kill, 532.4 s, 26 players, boss health at end 0.01%

```
Caustic Deluge 1289192       10.00 86.26 197.52 273.75 385.09 461.31
                             intervals [76.26, 111.26, 76.23, 111.34, 76.22]
Stone Breaker (begincast) 1288538 27.54 31.02 34.53 103.78 107.28 110.80 215.01 218.52 222.02 291.25 294.75 298.26 402.58 406.09 409.58 478.82 482.32 485.82
                             intervals [3.48, 3.51, 69.25, 3.5, 3.52, 104.21, 3.51, 3.5, 69.23, 3.5, 3.51, 104.32, 3.51, 3.49, 69.24, 3.5, 3.5]
Venomous Emergence 1291404   41.26 117.51 228.75 305.00 416.33 492.56
                             intervals [76.25, 111.24, 76.25, 111.33, 76.23]
Coiling Ichor (begincast) 1290809 50.01 126.28 237.53 313.75 425.07 501.32
                             intervals [76.27, 111.25, 76.22, 111.32, 76.25]
Stir the Depths 1290956      58.80 135.02 246.26 322.52 433.84 510.07
                             intervals [76.22, 111.24, 76.26, 111.32, 76.23]
Ravenous Feast (begincast) 1290516 71.27 147.50 258.76 335.02 446.30
                             intervals [76.23, 111.26, 76.26, 111.28]
Sanguine Storm 1306872       168.52 356.04
                             intervals [187.52]
Vile Flood (begincast) 1294293 168.52 356.04
                             intervals [187.52]
emergence 168.50: Ithraz last cast [151.76, 1290516], last energy reading [151.76, 92]; Vexhul last energy <100 [162.21, 99], first 100 [166.52, 100]
emergence 356.00: Ithraz last cast [339.27, 1290516], last energy reading [339.27, 93]; Vexhul last energy <100 [346.1, 97], first 100 [353.3, 100]
Ithraz energy cycle 1: 0.6138/s, fit 0 at 1.2 s, fit 100 at 164.1 s (samples [4.84, 2] .. [151.76, 92])
Ithraz energy cycle 2: 0.6121/s, fit 0 at 187.9 s, fit 100 at 351.2 s (samples [216.51, 17] .. [339.27, 93])
Ithraz energy cycle 3: 0.6143/s, fit 0 at 376.1 s, fit 100 at 538.9 s (samples [404.09, 17] .. [506.55, 80])
```

### 2YdvzJGxRB3DTk6P#25 - normal, kill, 503.5 s, 21 players, boss health at end 0.01%

```
Caustic Deluge 1289192       9.98 86.22 197.53 273.75 385.07 461.30
                             intervals [76.24, 111.31, 76.22, 111.32, 76.23]
Stone Breaker (begincast) 1288538 27.48 30.98 34.50 103.73 107.23 110.73 215.02 218.52 222.02 291.28 294.77 298.28 402.57 406.08 409.57 478.83 482.32 485.82
                             intervals [3.5, 3.52, 69.23, 3.5, 3.5, 104.29, 3.5, 3.5, 69.26, 3.49, 3.51, 104.29, 3.51, 3.49, 69.26, 3.49, 3.5]
Venomous Emergence 1291404   41.24 117.48 228.76 305.03 416.33 492.54
                             intervals [76.24, 111.28, 76.27, 111.3, 76.21]
Coiling Ichor (begincast) 1290809 49.99 126.25 237.50 313.74 425.06 501.33
                             intervals [76.26, 111.25, 76.24, 111.32, 76.27]
Stir the Depths 1290956      58.78 135.03 246.28 322.52 433.83
                             intervals [76.25, 111.25, 76.24, 111.31]
Ravenous Feast (begincast) 1290516 71.28 147.48 258.78 335.02 446.33
                             intervals [76.2, 111.3, 76.24, 111.31]
Vile Flood (begincast) 1294293 168.49 356.04
                             intervals [187.55]
Sanguine Storm 1306872       168.50 356.04
                             intervals [187.54]
emergence 168.50: Ithraz last cast [151.73, 1290516], last energy reading [151.73, 92]; Vexhul last energy <100 [158.43, 97], first 100 [163.5, 100]
emergence 356.00: Ithraz last cast [339.27, 1290516], last energy reading [339.27, 93]; Vexhul last energy <100 [346.81, 97], first 100 [350.66, 100]
Ithraz energy cycle 1: 0.6120/s, fit 0 at 0.8 s, fit 100 at 164.2 s (samples [28.98, 17] .. [151.73, 92])
Ithraz energy cycle 2: 0.6139/s, fit 0 at 188.1 s, fit 100 at 351.0 s (samples [192.74, 3] .. [339.27, 93])
Ithraz energy cycle 3: 0.6121/s, fit 0 at 375.9 s, fit 100 at 539.3 s (samples [404.07, 17] .. [487.32, 68])
```

### C16ZgzW82xT4DK3X#37 - normal, kill, 317.7 s, 25 players, boss health at end 0.01%

```
Caustic Deluge 1289192       10.02 86.27 197.60 273.82
                             intervals [76.25, 111.33, 76.22]
Stone Breaker (begincast) 1288538 27.53 31.02 34.53 103.75 107.25 110.76 215.10 218.59 222.08 291.33 294.83 298.34
                             intervals [3.49, 3.51, 69.22, 3.5, 3.51, 104.34, 3.49, 3.49, 69.25, 3.5, 3.51]
Venomous Emergence 1291404   41.26 117.52 228.84 305.11
                             intervals [76.26, 111.32, 76.27]
Coiling Ichor (begincast) 1290809 50.01 126.26 237.59
                             intervals [76.25, 111.33]
Stir the Depths 1290956      58.78 135.04 246.34
                             intervals [76.26, 111.3]
Ravenous Feast (begincast) 1290516 71.25 147.51 258.83
                             intervals [76.26, 111.32]
Vile Flood (begincast) 1294293 168.57
                             intervals []
Sanguine Storm 1306872       168.59
                             intervals []
emergence 168.60: Ithraz last cast [151.77, 1290516], last energy reading [151.77, 92]; Vexhul last energy <100 [153.38, 94], first 100 [165.55, 100]
Ithraz energy cycle 1: 0.6122/s, fit 0 at 0.9 s, fit 100 at 164.2 s (samples [29.05, 17] .. [151.77, 92])
Ithraz energy cycle 2: 0.6124/s, fit 0 at 188.0 s, fit 100 at 351.3 s (samples [216.61, 17] .. [299.84, 68])
```

### v7ZwRarphg6xWKnF#23 - normal, kill, 312.5 s, 24 players, boss health at end 0.01%

```
Caustic Deluge 1289192       9.92 86.19 197.43 273.69
                             intervals [76.27, 111.24, 76.26]
Stone Breaker (begincast) 1288538 27.45 30.93 34.45 103.70 107.19 110.69 214.95 218.47 221.97 291.23 294.73 298.21
                             intervals [3.48, 3.52, 69.25, 3.49, 3.5, 104.26, 3.52, 3.5, 69.26, 3.5, 3.48]
Venomous Emergence 1291404   41.19 117.42 228.71 304.96
                             intervals [76.23, 111.29, 76.25]
Coiling Ichor (begincast) 1290809 49.93 126.19 237.47
                             intervals [76.26, 111.28]
Stir the Depths 1290956      58.73 134.95 246.25
                             intervals [76.22, 111.3]
Ravenous Feast (begincast) 1290516 71.19 147.42 258.71
                             intervals [76.23, 111.29]
Vile Flood (begincast) 1294293 168.44
                             intervals []
Sanguine Storm 1306872       168.46
                             intervals []
emergence 168.50: Ithraz last cast [151.69, 1290516], last energy reading [151.69, 92]; Vexhul last energy <100 None, first 100 None
Ithraz energy cycle 1: 0.6120/s, fit 0 at 0.8 s, fit 100 at 164.2 s (samples [28.95, 17] .. [151.69, 92])
Ithraz energy cycle 2: 0.6114/s, fit 0 at 187.8 s, fit 100 at 351.4 s (samples [216.47, 17] .. [299.74, 68])
```

### wzQx3mBqGJycbYN8#28 - normal, kill, 305.3 s, 20 players, boss health at end 0.01%

```
Caustic Deluge 1289192       9.98 86.20 197.49 273.72
                             intervals [76.22, 111.29, 76.23]
Stone Breaker (begincast) 1288538 27.47 30.96 34.45 103.73 107.21 110.70 214.97 218.49 221.98 291.23 294.72 298.22
                             intervals [3.49, 3.49, 69.28, 3.48, 3.49, 104.27, 3.52, 3.49, 69.25, 3.49, 3.5]
Venomous Emergence 1291404   41.21 117.45 228.72
                             intervals [76.24, 111.27]
Coiling Ichor (begincast) 1290809 49.96 126.23 237.50
                             intervals [76.27, 111.27]
Stir the Depths 1290956      58.72 134.97 246.25
                             intervals [76.25, 111.28]
Ravenous Feast (begincast) 1290516 71.21 147.45 258.73
                             intervals [76.24, 111.28]
Sanguine Storm 1306872       168.47
                             intervals []
Vile Flood (begincast) 1294293 168.47
                             intervals []
emergence 168.50: Ithraz last cast [151.71, 1290516], last energy reading [151.71, 92]; Vexhul last energy <100 [161.78, 99], first 100 [165.46, 100]
Ithraz energy cycle 1: 0.6120/s, fit 0 at 0.8 s, fit 100 at 164.2 s (samples [28.96, 17] .. [151.71, 92])
Ithraz energy cycle 2: 0.6114/s, fit 0 at 187.8 s, fit 100 at 351.4 s (samples [216.48, 17] .. [299.72, 68])
```

### 4FPYv9xTKHgcLfrM#16 - heroic, wipe, 509.6 s, 30 players, boss health at end 9.14%

```
Caustic Deluge 1289192       8.92 76.67 178.37 246.16 347.86 415.60
                             intervals [67.75, 101.7, 67.79, 101.7, 67.74]
Stone Breaker (begincast) 1288538 25.03 28.03 31.04 92.78 95.77 98.79 194.49 197.49 200.49 262.27 265.28 268.27 363.96 366.97 369.97 431.74 434.73 437.74
                             intervals [3.0, 3.01, 61.74, 2.99, 3.02, 95.7, 3.0, 3.0, 61.78, 3.01, 2.99, 95.69, 3.01, 3.0, 61.77, 2.99, 3.01]
Venomous Emergence 1291404   36.66 104.46 206.15 273.95 375.62 443.38
                             intervals [67.8, 101.69, 67.8, 101.67, 67.76]
Coiling Ichor (begincast) 1290809 44.45 112.24 213.93 281.71 383.40 451.19
                             intervals [67.79, 101.69, 67.78, 101.69, 67.79]
Stir the Depths 1290956      52.27 120.05 221.72 289.54 391.20 458.97
                             intervals [67.78, 101.67, 67.82, 101.66, 67.77]
Ravenous Feast (begincast) 1290516 63.35 131.13 232.81 300.60 402.29 470.06
                             intervals [67.78, 101.68, 67.79, 101.69, 67.77]
Vile Flood (begincast) 1294293 150.47 319.97
                             intervals [169.5]
Sanguine Storm 1306872       150.48 319.99
                             intervals [169.51]
emergence 150.50: Ithraz last cast [135.39, 1290516], last energy reading [135.39, 93]; Vexhul last energy <100 [136.51, 94], first 100 None
emergence 320.00: Ithraz last cast [304.86, 1290516], last energy reading [304.86, 93]; Vexhul last energy <100 [305.68, 94], first 100 [317.81, 100]
Ithraz energy cycle 1: 0.6962/s, fit 0 at 1.3 s, fit 100 at 144.9 s (samples [26.54, 17] .. [135.39, 93])
Ithraz energy cycle 2: 0.6967/s, fit 0 at 170.7 s, fit 100 at 314.3 s (samples [195.99, 17] .. [304.86, 93])
Ithraz energy cycle 3: 0.6895/s, fit 0 at 339.1 s, fit 100 at 484.2 s (samples [365.47, 18] .. [486.5, 100])
enrage at 487.23 s: Vexhul Caustic Rain 1308801 and Ithraz Sanguine Storm 1313532 (600 s), raid-wide 1308835/1313533 every 3 s; no Sanguine Storm 1306872 cast, no submerge
```

### AgRqCbT8pcdBGznX#64 - heroic, wipe, 509.2 s, 21 players, boss health at end 8.94%

```
Caustic Deluge 1289192       8.91 76.68 178.37 246.16 347.85 415.65
                             intervals [67.77, 101.69, 67.79, 101.69, 67.8]
Stone Breaker (begincast) 1288538 25.01 28.02 31.02 92.77 95.77 98.78 194.49 197.51 200.49 262.27 265.27 268.27 363.98 366.99 369.99 431.75 434.77 437.77
                             intervals [3.01, 3.0, 61.75, 3.0, 3.01, 95.71, 3.02, 2.98, 61.78, 3.0, 3.0, 95.71, 3.01, 3.0, 61.76, 3.02, 3.0]
Venomous Emergence 1291404   36.68 104.44 206.16 273.93 375.67 443.43
                             intervals [67.76, 101.72, 67.77, 101.74, 67.76]
Coiling Ichor (begincast) 1290809 44.45 112.22 213.95 281.72 383.41 451.21
                             intervals [67.77, 101.73, 67.77, 101.69, 67.8]
Stir the Depths 1290956      52.26 120.06 221.74 289.54 391.23 459.00
                             intervals [67.8, 101.68, 67.8, 101.69, 67.77]
Ravenous Feast (begincast) 1290516 63.34 131.11 232.82 300.62 402.31 470.11
                             intervals [67.77, 101.71, 67.8, 101.69, 67.8]
Vile Flood (begincast) 1294293 150.47 319.96
                             intervals [169.49]
Sanguine Storm 1306872       150.47 319.96
                             intervals [169.49]
emergence 150.50: Ithraz last cast [135.38, 1290516], last energy reading [135.38, 93]; Vexhul last energy <100 None, first 100 [149.27, 100]
emergence 320.00: Ithraz last cast [304.88, 1290516], last energy reading [304.88, 93]; Vexhul last energy <100 None, first 100 [319.39, 100]
Ithraz energy cycle 1: 0.6959/s, fit 0 at 1.2 s, fit 100 at 144.9 s (samples [26.52, 17] .. [135.38, 93])
Ithraz energy cycle 2: 0.6957/s, fit 0 at 170.6 s, fit 100 at 314.4 s (samples [195.99, 17] .. [304.88, 93])
Ithraz energy cycle 3: 0.6956/s, fit 0 at 339.7 s, fit 100 at 483.4 s (samples [365.49, 18] .. [474.35, 94])
```

### XWCmwrZ3qMHRPTJD#83 - heroic, wipe, 506.4 s, 30 players, boss health at end 6.87%

```
Caustic Deluge 1289192       8.91 76.72 178.40 246.16 347.87 415.68
                             intervals [67.81, 101.68, 67.76, 101.71, 67.81]
Stone Breaker (begincast) 1288538 25.05 28.06 31.11 92.83 95.85 98.84 194.51 197.52 200.53 262.30 265.32 268.30 364.00 367.00 370.00 431.80 434.82 437.80
                             intervals [3.01, 3.05, 61.72, 3.02, 2.99, 95.67, 3.01, 3.01, 61.77, 3.02, 2.98, 95.7, 3.0, 3.0, 61.8, 3.02, 2.98]
Venomous Emergence 1291404   36.70 104.47 206.17 273.95 375.70 443.44
                             intervals [67.77, 101.7, 67.78, 101.75, 67.74]
Coiling Ichor (begincast) 1290809 44.51 112.26 213.94 281.74 383.44 451.22
                             intervals [67.75, 101.68, 67.8, 101.7, 67.78]
Stir the Depths 1290956      52.29 120.08 221.76 289.53 391.26 459.03
                             intervals [67.79, 101.68, 67.77, 101.73, 67.77]
Ravenous Feast (begincast) 1290516 63.39 131.14 232.84 300.66 402.36 470.10
                             intervals [67.75, 101.7, 67.82, 101.7, 67.74]
Sanguine Storm 1306872       150.50 319.98
                             intervals [169.48]
Vile Flood (begincast) 1294293 150.50 319.98
                             intervals [169.48]
emergence 150.50: Ithraz last cast [135.42, 1290516], last energy reading [135.42, 93]; Vexhul last energy <100 [143.83, 98], first 100 [150.02, 100]
emergence 320.00: Ithraz last cast [304.89, 1290516], last energy reading [304.89, 93]; Vexhul last energy <100 [309.1, 96], first 100 [319.7, 100]
Ithraz energy cycle 1: 0.6956/s, fit 0 at 1.3 s, fit 100 at 145.1 s (samples [26.68, 17] .. [135.42, 93])
Ithraz energy cycle 2: 0.6957/s, fit 0 at 170.7 s, fit 100 at 314.4 s (samples [196.01, 17] .. [304.89, 93])
Ithraz energy cycle 3: 0.6889/s, fit 0 at 339.2 s, fit 100 at 484.3 s (samples [365.51, 18] .. [486.97, 100])
```

### T39wyHdYvPLpJMRG#27 - heroic, kill, 465.6 s, 30 players, boss health at end 0.01%

```
Caustic Deluge 1289192       8.90 76.68 178.38 246.13 347.87 415.62
                             intervals [67.78, 101.7, 67.75, 101.74, 67.75]
Stone Breaker (begincast) 1288538 25.02 28.02 31.02 92.79 95.79 98.79 194.48 197.48 200.48 262.25 265.25 268.26 363.97 366.99 369.98 431.74 434.74 437.75
                             intervals [3.0, 3.0, 61.77, 3.0, 3.0, 95.69, 3.0, 3.0, 61.77, 3.0, 3.01, 95.71, 3.02, 2.99, 61.76, 3.0, 3.01]
Venomous Emergence 1291404   36.70 104.45 206.17 273.93 375.62 443.42
                             intervals [67.75, 101.72, 67.76, 101.69, 67.8]
Coiling Ichor (begincast) 1290809 44.46 112.23 213.94 281.69 383.40 451.17
                             intervals [67.77, 101.71, 67.75, 101.71, 67.77]
Stir the Depths 1290956      52.26 120.04 221.74 289.53 391.20 458.98
                             intervals [67.78, 101.7, 67.79, 101.67, 67.78]
Ravenous Feast (begincast) 1290516 63.33 131.11 232.81 300.61 402.28
                             intervals [67.78, 101.7, 67.8, 101.67]
Sanguine Storm 1306872       150.46 319.94
                             intervals [169.48]
Vile Flood (begincast) 1294293 150.46 319.94
                             intervals [169.48]
emergence 150.50: Ithraz last cast [135.38, 1290516], last energy reading [135.38, 93]; Vexhul last energy <100 [143.28, 98], first 100 [148.69, 100]
emergence 319.90: Ithraz last cast [312.1, 1295115], last energy reading [312.1, 98]; Vexhul last energy <100 [311.52, 98], first 100 [319.11, 100]
Ithraz energy cycle 1: 0.6954/s, fit 0 at 1.2 s, fit 100 at 145.0 s (samples [26.52, 17] .. [135.38, 93])
Ithraz energy cycle 2: 0.6933/s, fit 0 at 170.5 s, fit 100 at 314.7 s (samples [195.97, 17] .. [312.1, 98])
Ithraz energy cycle 3: 0.6945/s, fit 0 at 339.6 s, fit 100 at 483.6 s (samples [365.47, 18] .. [454.18, 80])
```

### zTGbYnLQkBJftRXa#33 - heroic, kill, 457.0 s, 24 players, boss health at end 0.01%

```
Caustic Deluge 1289192       8.84 76.63 178.33 246.18 347.81 415.57
                             intervals [67.79, 101.7, 67.85, 101.63, 67.76]
Stone Breaker (begincast) 1288538 24.98 27.97 30.99 92.75 95.75 98.75 194.47 197.53 200.46 262.23 265.22 268.24 363.95 366.95 369.95 431.70 434.70 437.71
                             intervals [2.99, 3.02, 61.76, 3.0, 3.0, 95.72, 3.06, 2.93, 61.77, 2.99, 3.02, 95.71, 3.0, 3.0, 61.75, 3.0, 3.01]
Venomous Emergence 1291404   36.63 104.43 206.13 273.88 375.59 443.37
                             intervals [67.8, 101.7, 67.75, 101.71, 67.78]
Coiling Ichor (begincast) 1290809 44.42 112.23 213.88 281.66 383.39
                             intervals [67.81, 101.65, 67.78, 101.73]
Stir the Depths 1290956      52.23 119.97 221.69 289.46 391.15
                             intervals [67.74, 101.72, 67.77, 101.69]
Ravenous Feast (begincast) 1290516 63.30 131.08 232.78 300.62 402.25
                             intervals [67.78, 101.7, 67.84, 101.63]
Sanguine Storm 1306872       150.46 319.91
                             intervals [169.45]
Vile Flood (begincast) 1294293 150.46 319.92
                             intervals [169.46]
emergence 150.50: Ithraz last cast [135.35, 1290516], last energy reading [135.35, 93]; Vexhul last energy <100 [140.29, 96], first 100 None
emergence 319.90: Ithraz last cast [304.83, 1290516], last energy reading [304.83, 93]; Vexhul last energy <100 [307.26, 95], first 100 None
Ithraz energy cycle 1: 0.6968/s, fit 0 at 1.4 s, fit 100 at 144.9 s (samples [26.49, 17] .. [135.35, 93])
Ithraz energy cycle 2: 0.6915/s, fit 0 at 170.0 s, fit 100 at 314.6 s (samples [195.97, 18] .. [304.83, 93])
Ithraz energy cycle 3: 0.6930/s, fit 0 at 339.4 s, fit 100 at 483.7 s (samples [365.45, 18] .. [439.21, 69])
```

### hqkbHAyGnJQ2Wmz1#21 - heroic, kill, 453.9 s, 15 players, boss health at end 0.01%

```
Caustic Deluge 1289192       8.87 76.65 178.41 246.16 347.83 415.61
                             intervals [67.78, 101.76, 67.75, 101.67, 67.78]
Stone Breaker (begincast) 1288538 25.00 28.01 31.01 92.78 95.75 98.75 194.50 197.50 200.49 262.27 265.28 268.28 363.96 366.96 369.98 431.74 434.73 437.73
                             intervals [3.01, 3.0, 61.77, 2.97, 3.0, 95.75, 3.0, 2.99, 61.78, 3.01, 3.0, 95.68, 3.0, 3.02, 61.76, 2.99, 3.0]
Venomous Emergence 1291404   36.64 104.47 206.16 273.96 375.61 443.37
                             intervals [67.83, 101.69, 67.8, 101.65, 67.76]
Coiling Ichor (begincast) 1290809 44.46 112.19 213.93 281.73 383.43 451.18
                             intervals [67.73, 101.74, 67.8, 101.7, 67.75]
Stir the Depths 1290956      52.26 120.05 221.73 289.55 391.22
                             intervals [67.79, 101.68, 67.82, 101.67]
Ravenous Feast (begincast) 1290516 63.33 131.09 232.85 300.62 402.27
                             intervals [67.76, 101.76, 67.77, 101.65]
Sanguine Storm 1306872       150.45 319.98
                             intervals [169.53]
Vile Flood (begincast) 1294293 150.45 319.98
                             intervals [169.53]
emergence 150.40: Ithraz last cast [135.37, 1290516], last energy reading [135.37, 93]; Vexhul last energy <100 [136.25, 94], first 100 None
emergence 320.00: Ithraz last cast [304.89, 1290516], last energy reading [304.89, 93]; Vexhul last energy <100 [307.4, 95], first 100 None
Ithraz energy cycle 1: 0.6961/s, fit 0 at 1.3 s, fit 100 at 144.9 s (samples [26.52, 17] .. [135.37, 93])
Ithraz energy cycle 2: 0.6914/s, fit 0 at 170.0 s, fit 100 at 314.7 s (samples [196.0, 18] .. [304.89, 93])
Ithraz energy cycle 3: 0.6931/s, fit 0 at 339.5 s, fit 100 at 483.8 s (samples [365.48, 18] .. [439.24, 69])
```

### pzwCA3TgqbPaG7ZB#123 - heroic, kill, 450.8 s, 26 players, boss health at end 0.01%

```
Caustic Deluge 1289192       8.88 76.65 178.35 246.15 347.83 415.60
                             intervals [67.77, 101.7, 67.8, 101.68, 67.77]
Stone Breaker (begincast) 1288538 25.02 28.04 31.03 92.80 95.79 98.80 194.48 197.48 200.47 262.27 265.25 268.25 363.95 366.95 369.95 431.71 434.71 437.71
                             intervals [3.02, 2.99, 61.77, 2.99, 3.01, 95.68, 3.0, 2.99, 61.8, 2.98, 3.0, 95.7, 3.0, 3.0, 61.76, 3.0, 3.0]
Venomous Emergence 1291404   36.66 104.46 206.14 273.91 375.62 443.37
                             intervals [67.8, 101.68, 67.77, 101.71, 67.75]
Coiling Ichor (begincast) 1290809 44.43 112.22 213.90 281.73 383.40
                             intervals [67.79, 101.68, 67.83, 101.67]
Stir the Depths 1290956      52.23 120.03 221.72 289.51 391.19
                             intervals [67.8, 101.69, 67.79, 101.68]
Ravenous Feast (begincast) 1290516 63.36 131.14 232.82 300.59 402.28
                             intervals [67.78, 101.68, 67.77, 101.69]
Sanguine Storm 1306872       150.47 319.93
                             intervals [169.46]
Vile Flood (begincast) 1294293 150.47 319.93
                             intervals [169.46]
emergence 150.50: Ithraz last cast [135.39, 1290516], last energy reading [135.39, 93]; Vexhul last energy <100 [137.81, 94], first 100 [145.35, 100]
emergence 319.90: Ithraz last cast [304.86, 1290516], last energy reading [304.86, 93]; Vexhul last energy <100 [312.0, 98], first 100 [318.03, 100]
Ithraz energy cycle 1: 0.6954/s, fit 0 at 1.3 s, fit 100 at 145.1 s (samples [26.54, 17] .. [135.39, 93])
Ithraz energy cycle 2: 0.6956/s, fit 0 at 170.6 s, fit 100 at 314.4 s (samples [195.99, 17] .. [304.86, 93])
Ithraz energy cycle 3: 0.6933/s, fit 0 at 339.5 s, fit 100 at 483.7 s (samples [365.46, 18] .. [439.22, 69])
```

### V3CRwpDGBrhYLjqy#8 - heroic, kill, 315.2 s, 28 players, boss health at end 0.01%

```
Caustic Deluge 1289192       8.35 76.10 177.82 245.59
                             intervals [67.75, 101.72, 67.77]
Stone Breaker (begincast) 1288538 24.47 27.46 30.46 92.23 95.23 98.23 193.92 196.94 199.93 261.69 264.69 267.70
                             intervals [2.99, 3.0, 61.77, 3.0, 3.0, 95.69, 3.02, 2.99, 61.76, 3.0, 3.01]
Venomous Emergence 1291404   36.10 103.91 205.60 273.38
                             intervals [67.81, 101.69, 67.78]
Coiling Ichor (begincast) 1290809 43.90 111.69 213.37 281.14
                             intervals [67.79, 101.68, 67.77]
Stir the Depths 1290956      51.71 119.46 221.16 288.94
                             intervals [67.75, 101.7, 67.78]
Ravenous Feast (begincast) 1290516 62.76 130.53 232.28 300.02
                             intervals [67.77, 101.75, 67.74]
Sanguine Storm 1306872       149.88
                             intervals []
Vile Flood (begincast) 1294293 149.89
                             intervals []
emergence 149.90: Ithraz last cast [134.79, 1290516], last energy reading [134.79, 93]; Vexhul last energy <100 [135.95, 94], first 100 [148.42, 100]
Ithraz energy cycle 1: 0.6959/s, fit 0 at 0.7 s, fit 100 at 144.4 s (samples [25.97, 17] .. [134.79, 93])
Ithraz energy cycle 2: 0.6961/s, fit 0 at 170.1 s, fit 100 at 313.8 s (samples [195.47, 17] .. [304.26, 93])
```

### nBxVdfJN9126yT3K#84 - heroic, kill, 313.8 s, 24 players, boss health at end 0.01%

```
Caustic Deluge 1289192       8.82 76.59 178.25 246.04
                             intervals [67.77, 101.66, 67.79]
Stone Breaker (begincast) 1288538 24.91 27.93 30.91 92.71 95.70 98.70 194.35 197.38 200.40 262.15 265.18 268.17
                             intervals [3.02, 2.98, 61.8, 2.99, 3.0, 95.65, 3.03, 3.02, 61.75, 3.03, 2.99]
Venomous Emergence 1291404   36.58 104.36 206.03 273.83
                             intervals [67.78, 101.67, 67.8]
Coiling Ichor (begincast) 1290809 44.37 112.14 213.81 281.58
                             intervals [67.77, 101.67, 67.77]
Stir the Depths 1290956      52.16 119.96 221.62 289.42
                             intervals [67.8, 101.66, 67.8]
Ravenous Feast (begincast) 1290516 63.26 131.02 232.69 300.49
                             intervals [67.76, 101.67, 67.8]
Sanguine Storm 1306872       150.37
                             intervals []
Vile Flood (begincast) 1294293 150.37
                             intervals []
emergence 150.40: Ithraz last cast [135.31, 1290516], last energy reading [135.31, 93]; Vexhul last energy <100 [136.19, 94], first 100 [147.16, 100]
Ithraz energy cycle 1: 0.6953/s, fit 0 at 1.1 s, fit 100 at 144.9 s (samples [26.42, 17] .. [135.31, 93])
Ithraz energy cycle 2: 0.6962/s, fit 0 at 170.6 s, fit 100 at 314.2 s (samples [196.06, 17] .. [304.74, 93])
```

### G2C8MTQv96p7FtXR#141 - heroic, kill, 313.4 s, 30 players, boss health at end 0.01%

```
Caustic Deluge 1289192       8.81 76.55 178.26 246.01
                             intervals [67.74, 101.71, 67.75]
Stone Breaker (begincast) 1288538 24.91 27.91 30.89 92.68 95.68 98.67 194.35 197.36 200.35 262.16 265.15 268.14
                             intervals [3.0, 2.98, 61.79, 3.0, 2.99, 95.68, 3.01, 2.99, 61.81, 2.99, 2.99]
Venomous Emergence 1291404   36.56 104.36 206.00 273.81
                             intervals [67.8, 101.64, 67.81]
Coiling Ichor (begincast) 1290809 44.33 112.12 213.78 281.56
                             intervals [67.79, 101.66, 67.78]
Stir the Depths 1290956      52.12 119.97 221.59 289.36
                             intervals [67.85, 101.62, 67.77]
Ravenous Feast (begincast) 1290516 63.23 131.00 232.68 300.45
                             intervals [67.77, 101.68, 67.77]
Sanguine Storm 1306872       150.34
                             intervals []
Vile Flood (begincast) 1294293 150.34
                             intervals []
emergence 150.30: Ithraz last cast [135.27, 1290516], last energy reading [135.27, 93]; Vexhul last energy <100 [136.71, 94], first 100 [149.18, 100]
Ithraz energy cycle 1: 0.6955/s, fit 0 at 1.1 s, fit 100 at 144.9 s (samples [26.42, 17] .. [135.27, 93])
Ithraz energy cycle 2: 0.6957/s, fit 0 at 170.5 s, fit 100 at 314.2 s (samples [195.87, 17] .. [304.72, 93])
```

