# set-v1 coverage (item 682)

- snapshot UTC: 2026-10-18T06:42:10Z (unix 1792305730)
- seed: 682
- cases: 510
- failure lines: planner-hop pairs parsed from `failure_lines.log`; cross-map (`BotQuestMgr.cpp:4194`) lines in the snapshot: 0 (**0 cross-map lines**), so class C comes from `guide_steps.tsv`, not from a log.
- guide steps carry no z: every guide-step destination has z = 0.0.
- faction codes: edge `faction` 0 = both, 1 = Alliance, 2 = Horde (`tools/travel-compiler/travel_data.py:21`, `travel_vocab.py:48`).

## By source

| source | target | cases |
|---|---|---|
| s1 | ~60 | 57 |
| s2 | ~300 | 297 |
| s3g | ~120 | 120 |
| s3e | ~30 | 36 |
| total |  | 510 |

## By faction

| source | Alliance | Horde |
|---|---|---|
| s2 | 295 | 2 |
| s1 | 57 | 0 |
| s3g | 60 | 60 |
| s3e | 17 | 19 |

## By level band

| source | 1-9 | 10-29 | 30-59 | 60-69 | 70-79 | 80-90 |
|---|---|---|---|---|---|---|
| s2 | 37 | 148 | 96 | 13 | 0 | 3 |
| s1 | 0 | 31 | 20 | 6 | 0 | 0 |
| s3g | 0 | 24 | 24 | 24 | 24 | 24 |
| s3e | 0 | 0 | 0 | 0 | 0 | 36 |

## Same-map vs cross-map

| source | same-map | cross-map |
|---|---|---|
| s2 | 190 | 107 |
| s1 | 43 | 14 |
| s3g | 2 | 118 |
| s3e | 9 | 27 |

## By start map

| map | cases |
|---|---|
| 0 | 90 |
| 1 | 64 |
| 369 | 2 |
| 530 | 15 |
| 571 | 10 |
| 609 | 16 |
| 646 | 1 |
| 654 | 16 |
| 732 | 1 |
| 870 | 83 |
| 974 | 1 |
| 1116 | 16 |
| 1175 | 1 |
| 1220 | 9 |
| 1479 | 1 |
| 1481 | 5 |
| 1642 | 11 |
| 1643 | 22 |
| 1669 | 1 |
| 1718 | 5 |
| 1763 | 1 |
| 1860 | 1 |
| 2081 | 1 |
| 2175 | 3 |
| 2222 | 9 |
| 2268 | 1 |
| 2297 | 1 |
| 2444 | 111 |
| 2548 | 1 |
| 2552 | 4 |
| 2739 | 1 |
| 2785 | 6 |

## By dest map

| map | cases |
|---|---|
| 0 | 115 |
| 1 | 126 |
| 230 | 1 |
| 369 | 3 |
| 530 | 7 |
| 554 | 1 |
| 555 | 1 |
| 571 | 7 |
| 646 | 1 |
| 654 | 16 |
| 725 | 1 |
| 730 | 3 |
| 870 | 11 |
| 1043 | 1 |
| 1064 | 1 |
| 1116 | 13 |
| 1220 | 12 |
| 1481 | 5 |
| 1544 | 1 |
| 1642 | 7 |
| 1643 | 20 |
| 1669 | 1 |
| 1904 | 2 |
| 2127 | 1 |
| 2175 | 2 |
| 2215 | 1 |
| 2222 | 30 |
| 2235 | 2 |
| 2363 | 1 |
| 2444 | 109 |
| 2454 | 2 |
| 2548 | 1 |
| 2552 | 2 |
| 2694 | 2 |
| 2739 | 1 |

## Edge kind x faction (intended cases, edge ids)

| kind | name | Alliance | Horde |
|---|---|---|---|
| 1 | portal | 5, 154 | 32, 38 |
| 2 | spellclick | 1, 189 | 1, 95 |
| 3 | areatrigger | 92, 202 | 78, 92 |
| 4 | gossip | 48, 101 | 82, 170 |
| 5 | ship | 205, 215 | 213, 223 |
| 6 | zeppelin | **MISS** | 192, 196 |
| 7 | tram | 201 | 201 |
| 8 | teleport spell | 233, 251 | 247, 248 |
| 9 | item | 386, 397 | 388, 393 |
| 10 | dungeon/raid entrance | 299, 331 | 302, 319 |

Misses (no edge of that kind usable by that faction with a destination): kind 6 Alliance. A miss is listed, not a failure.

## Failure classes (source 1)

| class | meaning | cases |
|---|---|---|
| A | Love-is-in-the-Air portals 411616/414929 (edge ids >= 0x80000000) | 14 |
| B | Valdrakken portals 420909/420910 | 7 |
| C | no mode crosses: Deepholm/Thaldraszus guides (label map 730/2512), first steps on 0/2444 | 12 |
| D | Darnassus portal 293894 | 6 |
| 677 | Ironforge loop: Meixiang, Nus, Etash, Loc x Blasted Lands steps 36/45 | 8 |
| other | remaining distinct (bot, hop) pairs | 10 |

Source 2 covers 146 of 146 bots, up to 2 steps each.

## Shortfall / fill

- source 1: 57 (target ~60); source 3 guide starts: 120 (target ~120); edge kind x faction: 36 (target ~30); source 2: 297 (target ~300).
- fill: sources 1+2+3 gave 469 cases (< 510); 41 third-step source-2 cases (`s2-<bot>-3`, bots in guid order) were added, so source 2 has 297 cases instead of ~300
