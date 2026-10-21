# travel compile report (item 521)

- source rows parsed (non-skipped): 5660; skipped rows: 66; parse errors: 1
- emitted edges: 2224 (after dedupe, 3 duplicates removed); gates: 369 edge references, 148 distinct
- two_way demoted because the reverse direction has no DB fact: 15

## By kind (parsed hint -> emitted kind)
| kind | parsed (by LibRover mode) | emitted |
|---|---|---|
| 1 portal | 636 | 143 |
| 2 spellclick | 0 | 5 |
| 3 areatrigger | 0 | 4 |
| 4 gossip | 0 | 1 |
| 5 ship | 31 | 31 |
| 6 zeppelin | 5 | 5 |
| 7 tram | 1 | 1 |
| 8 teleport spell | 60 | 31 |
| 9 item | 75 | 26 |
| 10 dungeon/raid entrance | 244 | 116 |
| 11 taxi | 4181 | 1439 |
| 12 border | 227 | 226 |
| 13 floorcrossing | 200 | 196 |

## Walk graph
| class | parsed | emitted | dropped |
|---|---|---|---|
| border | 227 | 227 | 0 |
| floorcrossing | 200 | 196 | 4 |
| indoorzones | 0 | 0 | 0 |
| region | 86 | 86 | 0 |
| greenborder | 162 | 225 | 0 |
| wall | 8 | 8 | 0 |
| zone_meta | 127 | 126 | 1 |
| floor | 1558 | 1558 | 0 |
| inn | 470 | 470 | 0 |
- greenborder: parsed = source rows, emitted = uimap pairs (0 duplicate pairs merged)
- edge endpoints with NULL uimap: 4 of 4391
- taxi rows with src_z set: 1431 of 1439 (positive-node taxi rows: 1431, of which src_z set: 1431; negative-node rows keeping NULL: 8)
- inns without an innkeeper spawn in the world DB: 263

## Match basis (emitted)
- gameobject: 172
- areatrigger: 89
- spell_target_position: 31
- transport unverified (no route name): 27
- item use-spell: 26
- transport by name: 10
- spellclick creature (click spell not in DB): 5
- spellclick creature: 1
- gossip creature: 1
- areatrigger chain: 1

## Dropped / skipped, by reason
- 1804  flight master has no spawn in the world DB
- 902  no LibTaxi flight-master row for node N
- 407  no gameobject/creature/areatrigger near source
- 120  flight master row has no npcid
- 101  gate is constant false: condition
- 55  spell has no spell_target_position
- 41  skipped: toy (out of v1)
- 23  no areatrigger/portal near the dungeon entrance
- 21  dungeon destination unresolved (0,0 and no areatrigger target)
- 19  zone unresolved
- 16  item has no use-spell in DB2 ItemEffect
- 15  portal fact near source, but its teleport target is elsewhere
- 15  skipped: unresolved alias (dungeon-floor link)
- 12  gossip option has no teleport/cast action
- 10  no matching gossip option
- 7  creature has no gossip menu
- 7  skipped: dynamic destination _HEARTH
- 7  gate is constant false: taxi cond_fun
- 6  TaxiNodes N not in DB2
- 4  custom taxi node N has no taxipoints row
- 3  item spell target position far from LibRover destination
- 3  skipped: initfunc (housing)
- 2  UiMap 8001 has no world rectangle (Player House)
- 2  spell target position far from LibRover destination
- 1  plain name is not a map

## World-DB gaps by class
| class | dropped |
|---|---|
| mechagon | 9 |
| mole-machine | 32 |
| unclassified | 3557 |
| walk-gate | 4 |
| walk-zone | 1 |

## Overlay rows applied
- none

## Zygor pin
- pinned: Zygor toc 9.6, nodes_version 728, 12 files match

## Content keys
- content_key collisions: 0
- keys shared by the faction variants of ONE source row (same src_line, not a collision): 1
  - a15b35ab91c54989: data_items.lua:96

## Dropped by kind and zone (top 40)
- 909  taxi / (anywhere)
- 142  taxi / Talador
- 100  taxi / Gorgrond
- 93  taxi / Zuldazar
- 90  taxi / Shadowmoon Valley D
- 75  taxi / Spires of Arak
- 75  taxi / Tiragarde Sound
- 72  taxi / Nagrand D
- 71  taxi / Tanaan Jungle
- 71  taxi / Highmountain
- 60  taxi / Stormheim
- 58  taxi / Nazjatar
- 55  taxi / Eredath
- 54  taxi / Kun-Lai Summit
- 53  taxi / The Jade Forest
- 48  taxi / Frostfire Ridge
- 48  taxi / Stormsong Valley
- 45  taxi / Krasarang Wilds
- 44  taxi / Drustvar
- 41  taxi / The Waking Shores
- 38  taxi / Revendreth
- 37  taxi / Ardenweald
- 36  taxi / Maldraxxus
- 33  taxi / Krokuun
- 32  taxi / Azsuna
- 32  taxi / Antoran Wastes
- 30  taxi / Valley of the Four Winds
- 30  taxi / The Azure Span
- 29  taxi / Nazmir
- 27  taxi / Vale of Eternal Blossoms
- 27  taxi / Suramar
- 26  portal / Dalaran L
- 26  portal / Suramar
- 20  taxi / Razorwind Shores
- 20  taxi / Vaults of Atal'Utek
- 20  taxi / Thaldraszus
- 19  taxi / Dread Wastes
- 18  portal / The Maw
- 16  taxi / Zereth Mortis
- 15  item / Dalaran

## Unparsed gate atoms (0 emitted gates; the gate stays closed at runtime)
One row per atom in unparsed.tsv (gate_id, first source line, the atom's text); conds of every source row: 0 carry one.

## Parse errors
- data_transit.lua:2804: cannot parse near 'and PlayerLevel() >= 45}': 'Suramar/0 57.98,86.60 -to- Suramar/0 36.79,45.21 {fac:H} {mode:PORTAL} {title_at'
