# case-set coverage (items 682, 687)

- snapshot UTC: 2026-10-19T23:26:09Z (unix 1792452369)
- seed: 687
- cases: 431
- failure lines: planner-hop pairs parsed from `failure_lines.log`; cross-map (`BotQuestMgr.cpp:4194`) lines in the snapshot: 0 (**0 cross-map lines**), so class C comes from `guide_steps.tsv`, not from a log.
- guide steps carry no z: every guide-step destination has z = 0.0.
- faction codes: edge `faction` 0 = both, 1 = Alliance, 2 = Horde (`tools/travel-compiler/travel_data.py:21`, `travel_vocab.py:48`).

## By source

| source | target | cases |
|---|---|---|
| s1 | ~60 | 57 |
| s2 | ~450 | 374 |
| total |  | 431 |

## By faction

| source | Alliance | Horde |
|---|---|---|
| s2 | 371 | 3 |
| s1 | 57 | 0 |

## By level band

| source | 1-9 | 10-29 | 30-59 | 60-69 | 70-79 | 80-90 |
|---|---|---|---|---|---|---|
| s2 | 48 | 212 | 77 | 15 | 19 | 3 |
| s1 | 0 | 34 | 16 | 4 | 3 | 0 |

## Same-map vs cross-map

| source | same-map | cross-map |
|---|---|---|
| s2 | 213 | 161 |
| s1 | 40 | 17 |

## By start map

| map | cases |
|---|---|
| 0 | 54 |
| 1 | 65 |
| 530 | 7 |
| 609 | 18 |
| 654 | 24 |
| 870 | 92 |
| 1481 | 6 |
| 1643 | 3 |
| 2175 | 3 |
| 2222 | 7 |
| 2268 | 1 |
| 2444 | 151 |

## By dest map

| map | cases |
|---|---|
| 0 | 136 |
| 1 | 58 |
| 530 | 13 |
| 571 | 6 |
| 646 | 2 |
| 654 | 24 |
| 730 | 2 |
| 870 | 3 |
| 1116 | 29 |
| 1220 | 6 |
| 1481 | 6 |
| 1643 | 8 |
| 1904 | 3 |
| 2175 | 3 |
| 2444 | 126 |
| 2698 | 4 |
| 2731 | 2 |

## Failure classes (source 1)

| class | meaning | cases |
|---|---|---|
| A | Love-is-in-the-Air portals 411616/414929 (edge ids >= 0x80000000) | 14 |
| B | Valdrakken portals 420909/420910 | 7 |
| C | no mode crosses: Deepholm/Thaldraszus guides (label map 730/2512), first steps on 0/2444 | 12 |
| D | Darnassus portal 293894 | 6 |
| 677 | Ironforge loop: Meixiang, Nus, Etash, Loc x Blasted Lands steps 36/45 | 8 |
| other | remaining distinct (bot, hop) pairs | 12 |

Source 2 covers 146 of 146 bots, up to 2 steps each.

## Shortfall / fill

- source 1: 59 (target ~60); source 2: 374 (target ~450).
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s1: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s1: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- s2: skipped a case with an end on no zone/continent UiMap or a dest within 5 yd of its start
- fill: sources 1+2 gave 303 cases (< 510); 128 third-step source-2 cases (`s2-<bot>-3`, bots in guid order) were added, so source 2 has 374 cases instead of ~300
