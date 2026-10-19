# case-set coverage (items 682, 687)

- snapshot UTC: 2026-10-19T22:52:14Z (unix 1792450334)
- seed: 687
- cases: 402
- failure lines: planner-hop pairs parsed from `failure_lines.log`; cross-map (`BotQuestMgr.cpp:4194`) lines in the snapshot: 0 (**0 cross-map lines**), so class C comes from `guide_steps.tsv`, not from a log.
- guide steps carry no z: every guide-step destination has z = 0.0.
- faction codes: edge `faction` 0 = both, 1 = Alliance, 2 = Horde (`tools/travel-compiler/travel_data.py:21`, `travel_vocab.py:48`).

## By source

| source | target | cases |
|---|---|---|
| s1 | ~60 | 53 |
| s2 | ~450 | 349 |
| total |  | 402 |

## By faction

| source | Alliance | Horde |
|---|---|---|
| s2 | 346 | 3 |
| s1 | 53 | 0 |

## By level band

| source | 1-9 | 10-29 | 30-59 | 60-69 | 70-79 | 80-90 |
|---|---|---|---|---|---|---|
| s2 | 48 | 187 | 77 | 15 | 19 | 3 |
| s1 | 0 | 27 | 20 | 3 | 3 | 0 |

## Same-map vs cross-map

| source | same-map | cross-map |
|---|---|---|
| s2 | 203 | 146 |
| s1 | 34 | 19 |

## By start map

| map | cases |
|---|---|
| 0 | 49 |
| 1 | 66 |
| 530 | 6 |
| 609 | 18 |
| 654 | 24 |
| 870 | 93 |
| 1481 | 6 |
| 1643 | 3 |
| 2175 | 3 |
| 2222 | 7 |
| 2268 | 1 |
| 2444 | 126 |

## By dest map

| map | cases |
|---|---|
| 0 | 146 |
| 1 | 57 |
| 530 | 11 |
| 571 | 6 |
| 646 | 3 |
| 654 | 24 |
| 730 | 3 |
| 870 | 3 |
| 1116 | 3 |
| 1220 | 9 |
| 1460 | 1 |
| 1481 | 6 |
| 1643 | 8 |
| 1904 | 3 |
| 2175 | 3 |
| 2444 | 110 |
| 2698 | 4 |
| 2731 | 2 |

## Failure classes (source 1)

| class | meaning | cases |
|---|---|---|
| A | Love-is-in-the-Air portals 411616/414929 (edge ids >= 0x80000000) | 14 |
| B | Valdrakken portals 420909/420910 | 5 |
| C | no mode crosses: Deepholm/Thaldraszus guides (label map 730/2512), first steps on 0/2444 | 12 |
| D | Darnassus portal 293894 | 6 |
| 677 | Ironforge loop: Meixiang, Nus, Etash, Loc x Blasted Lands steps 36/45 | 8 |
| other | remaining distinct (bot, hop) pairs | 10 |

Source 2 covers 146 of 146 bots, up to 2 steps each.

## Shortfall / fill

- source 1: 55 (target ~60); source 2: 349 (target ~450).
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
- fill: sources 1+2 gave 282 cases (< 510); 120 third-step source-2 cases (`s2-<bot>-3`, bots in guid order) were added, so source 2 has 349 cases instead of ~300
