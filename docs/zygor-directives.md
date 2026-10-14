# Zygor step-line directives — catalogue (survey for item 508)

A Zygor step line is `<verb> <target>##<id>` followed by zero or more `|`
DIRECTIVES. `Parser.lua` splits the line on `|` (`Parser.lua:1895`) and dispatches
each chunk's first word as `cmd` (`Parser.lua:1908`); the rest (`params`) is
parsed per keyword. Nothing here is implemented — this is a survey so the
compiler's typed columns can be designed against the real vocabulary.

Line references are into the client addon
`client/_retail_/Interface/AddOns/ZygorGuidesViewer/` (`Parser.lua`, `Goal.lua`),
read from the runtime tree. Counts (columns **rows**/**guides**) are from
`routes.jsonl`, Leveling Guides only — see Part B for the command. The directive
and condition tables are therefore both the catalogue and the Part B tables,
sorted by count.

## PART A — the addon

### A1. Directive keywords (`|word` options)

Every explicit dispatcher keyword in `Parser.lua`, plus the steps that parse it.
`GOALTYPES` keys are a second family: any goal action (`|invehicle`,
`|scenariogoal`, `|q`, `|confirm`, `|walk`, ...) reaches the catch-all
`Parser.lua:2558` (`elseif GOALTYPES[cmd] and GOALTYPES[cmd].parse`) and is
covered by A3. Two `indoors` branches exist; the first (`Parser.lua:2231`,
waypoint flag) wins and the later one (`Parser.lua:2491`, `goal.is_indoors`) is
dead code.

| directive | Parser.lua | meaning | rows | guides |
|---|---|---|---|---|
| `goto`/`at`/`fly` | 2201 | set the step's map/floor + a coordinate (`Goal.lua:2603`) | 92004 | 627 |
| `only`/`if` | 2335 | visibility condition, or a bare race/class gate | 3778 | 294 |
| `sticky` | 2121/2420 | step/line stays active across later steps | 1188 | 1 |
| `c` | 2399 | force the line complete now | 981 | 188 |
| `complete`/`condition` | 2305 | custom completion condition (alias `condition`) | 975 | 216 |
| `future` | 2425 | quest may not be in the log yet; don't fail on it | 922 | 238 |
| `or` | 2472 | start/join an `or` group of alternative lines | 781 | 157 |
| `notravel` | 2234 | waypoint must not be travelled to normally | 749 | 151 |
| `noway` | 2411 | no waypoint at all, even with coords | 683 | 161 |
| `n` | 2397 | force the line not complete | 354 | 133 |
| `region` | 2229 | waypoint region hint | 332 | 15 |
| `next` | 2382 | jump target (label or `+N`) after this line | 266 | 75 |
| `usename` | 2546 | display/interact name override (`ParseID`, sets `useid`) | 177 | 38 |
| `noordinal` | 2543 | drop the counting ordinal from the text | 108 | 17 |
| `notinsticky` | 2498 | line is excluded from sticky logic | 56 | 32 |
| `noautoaccept` | 2533 | do not auto-accept while this line shows | 38 | 23 |
| `instant` | 2485 | instant-complete quest; use the title | 12 | 9 |
| `repeatable` | 2440 | quest may be repeated | 10 | 1 |
| `script` | 2315 | run the payload as Lua when the goal is entered | 3 | 3 |
| `tip` | 2446 | tooltip/tactic text (dungeon guides) | 2 | 2 |
| `noobsolete` | 2429 | never treat the quest/goal as obsolete | 1 | 1 |
| `noautogossip` | 2537 | do not auto-pick gossip | 1 | 1 |
| `indoors` | 2231 | waypoint is indoors (dead second branch at 2491) | 1 | 1 |
| `accountwide` | 2551 | completion check is account-wide | 0 | 0 |
| `autoacceptany` | 2525 | auto-accept any quest in the range | 0 | 0 |
| `autoscript`/`execute` | 2395 | run payload as a Lua action script | 0 | 0 |
| `autoturninany` | 2527 | auto-turn-in any quest in the range | 0 | 0 |
| `avoid` | 2286 | mobs/area to avoid on the waypoint | 0 | 0 |
| `blizztooltip` | 2522 | use the Blizzard tooltip | 0 | 0 |
| `blockstart`/`blockend` | 2156/2158 | named inclusion block boundaries | 0 | 0 |
| `buttonicon` | 2321 | which action-button icon to show | 0 | 0 |
| `countexpr` | 2324 | Lua expression supplying the count | 0 | 0 |
| `daily` | 2437 | quest is a daily | 0 | 0 |
| `debug` | 2507 | toggle parser debug (`on`) | 0 | 0 |
| `delay` | 2161 | linger N seconds after completing/becoming impossible | 0 | 0 |
| `direct` | 2415 | beeline waypoint within N yd, no travel planning | 0 | 0 |
| `forceuse` | 2554 | force the use action | 0 | 0 |
| `from` | 2286 | a location the waypoint avoids originating from | 0 | 0 |
| `gotonpc` | 2211 | waypoint to a named/role NPC (`vendor`, `repair`, ...) | 0 | 0 |
| `gotoontaxi` | 2417 | allow the goto to trigger while on a taxi | 0 | 0 |
| `grouprole` | 2370 | line is for a group role (`TANK or HEALER`) | 0 | 0 |
| `h`/`hide` | 2401 | hide the line once complete | 0 | 0 |
| `image` | 2460 | embedded image (commented out in the dispatcher) | 0 | 0 |
| `important` | 2423 | render with the important marker | 0 | 0 |
| `killcount` | 2488 | count non-quest kills by name | 0 | 0 |
| `label` | 2097 | name this step for `|next` jumps | 0 | 0 |
| `leechsteps` | 1924 | copy steps out of another guide | 0 | 0 |
| `macro` | 2319 | embedded macro body | 0 | 0 |
| `map` | 2112 | set the step's map/floor | 0 | 0 |
| `mapicon` | 2530 | override the map-marker icon | 0 | 0 |
| `meta` | 2013 | Lua table attached to guide/step/goal | 0 | 0 |
| `minizone` | 2227 | minizone waypoint hint | 0 | 0 |
| `model` | 2464 | model display for the step | 0 | 0 |
| `modeldisplay` | 2330 | model by display id | 0 | 0 |
| `modelnpc` | 2327 | model by NPC id | 0 | 0 |
| `more` | 2427 | gather more of the item than listed | 0 | 0 |
| `nohearth` | 2518 | no hearthstone use for this step | 0 | 0 |
| `nomodels` | 2468 | suppress model display | 0 | 0 |
| `nomovieskip` | 2510 | don't skip the movie | 0 | 0 |
| `nowayinzone` | 2413 | no waypoint if already in the zone | 0 | 0 |
| `opt` | 2403 | line is optional | 0 | 0 |
| `optional` | 2405 | skip when the optional-preference is on | 0 | 0 |
| `ordcount` | 2501 | count ordinal flag (marked unused) | 0 | 0 |
| `orlogic` | 2165 | Lua expression over an `or` group | 0 | 0 |
| `outdoors` | 2494 | clear the indoors flag | 0 | 0 |
| `override` | 2483 | line overrides the normal completion logic | 0 | 0 |
| `path` | 2237 | authored waypoint path (`follow;loop;ants;coords`) | 0 | 0 |
| `required` | 2407 | line is required (not skippable) | 0 | 0 |
| `shared_origin` | 2150 | shared route-origin id | 0 | 0 |
| `showtext` | 2443 | show the original quest/achievement text | 0 | 0 |
| `simulate` | 2504 | simulate the payload | 0 | 0 |
| `step` | 2051 | begin a new step block | 0 | 0 |
| `stickystart`/`stickystop` | 2028/2039 | open/close a named sticky span | 0 | 0 |
| `stickyif` | 2361 | sticky step gated by a condition | 0 | 0 |
| `template` | 2153 | apply a step template | 0 | 0 |
| `title` | 2101 | step title | 0 | 0 |
| `travelcfg` | 2513 | per-step travel config (field,value) | 0 | 0 |
| `travelfor` | 2118 | travel duration hint | 0 | 0 |
| `updatescript` | 2317 | Lua run each update to supply the count | 0 | 0 |
| `usebank` | 2540 | count banked items too | 0 | 0 |

Never observed in Leveling Guides; listed for completeness: `accountwide`,
`autoacceptany`, `autoscript`, `autoturninany`, `avoid`, `blizztooltip`,
`blockend`, `blockstart`, `buttonicon`, `condition`, `countexpr`, `daily`,
`debug`, `delay`, `direct`, `execute`, `fly`, `forceuse`, `from`, `gotonpc`,
`gotoontaxi`, `grouprole`, `h`, `hide`, `if`, `image`, `important`, `killcount`,
`label`, `leechsteps`, `macro`, `map`, `mapicon`, `meta`, `minizone`, `model`,
`modeldisplay`, `modelnpc`, `more`, `nohearth`, `nomodels`, `nomovieskip`,
`nowayinzone`, `opt`, `optional`, `ordcount`, `orlogic`, `outdoors`, `override`,
`path`, `required`, `shared_origin`, `showtext`, `simulate`, `step`, `stickyif`,
`stickystart`, `stickystop`, `template`, `title`, `travelcfg`, `travelfor`,
`updatescript`, `usebank`. (`at` and `condition` partly fold into `goto` and
`complete`.)

### A2. Condition-function environment

`Parser.ConditionEnv` (`Parser.lua:414`) is the sandbox `MakeCondition`
(`Parser.lua:1513`) compiles an `|only if` / `|complete` string against; a
condition string is Lua. Lookups are case-insensitive and fall back to `_G`
(`Parser.lua:1507`), and a bare function name with no `()` is called
(`Parser.lua:1530`). Below: name, `Parser.lua` line, arguments, return. Counts
are rows/guides calling `name(`. `playerchoice` (`Parser.lua:1304`) is commented
out and omitted.

| function | line | args -> returns | rows | guides |
|---|---|---|---|---|
| `completedq` | 593 | `(...ids/ranges)` -> true if any quest is completed | 1651 | 234 |
| `haveq` | 664 | `(...ids/ranges)` -> true if any is in the log | 1329 | 161 |
| `subzone` | 1340 | `(name)` -> true if the minimap subzone matches | 421 | 88 |
| `covenantfeature` | 1203 | `(name)` -> researched tier of a covenant feature | 252 | 58 |
| `curcount` | 798 | `(currencyId)` -> **currency** quantity, via `C_CurrencyInfo.GetCurrencyInfo` | 242 | 64 |
| `indoors` | 772 | `()` -> `IsIndoors()` | 242 | 55 |
| `itemcount` | 776 | `(...itemIds)` -> summed bag count | 191 | 35 |
| `zone` | 1345 | `(name)` -> true if the current map name matches | 114 | 46 |
| `hasbuff` | 544 | `(spell|texture, count)` -> true with `count` stacks | 81 | 24 |
| `rep` | 506 | `(faction)` -> friendship or standing value | 57 | 9 |
| `questpossible` | 1041 | `(id?)` -> quest in log / dialog open | 42 | 1 |
| `readyq` | 647 | `(...ids)` -> quest in log and complete | 32 | 14 |
| `hasfollower` | 870 | `(id)` -> garrison follower owned | 29 | 24 |
| `torghast` | 1276 | `(id|name)` -> Torghast door active | 27 | 1 |
| `achieved` | 700 | `(achieveId[,subId,current])` -> achievement/criteria done | 24 | 12 |
| `invehicle` | 1227 | `([id])` -> in any vehicle/taxi, or one with NPC id | 8 | 3 |
| `curmax` | 802 | `(currencyId)` -> currency maximum | 7 | 2 |
| `completedallq` | 623 | `(...ids)` -> true if every id is completed | 6 | 2 |
| `countremains` | 586 | `(questId,obj)` -> objective count remaining | 6 | 2 |
| `hasblueprint` | 873 | `(id|name, level)` -> garrison blueprint owned | 4 | 1 |
| `skill` | 526 | `(skillName)` -> profession skill level | 4 | 1 |
| `hasprof` | 537 | `(prof, minLevel)` -> profession skill held | 3 | 2 |
| `garrisonlvl` | 876 | `([level])` -> garrison level (or equals `level`) | 2 | 1 |
| `hasbuilding` | 862 | `(id|name[,level,state])` -> building state | 2 | 1 |
| `chromietime` | 1223 | `()` -> active Chromie-time id (>0) | 2 | 1 |
| `goalexists` | 1443 | `(questId,goalNum)` -> that quest objective exists | 2 | 2 |
| `dist` | 898 | `(map/x,y)` -> map distance to the point | 2 | 1 |
| `factionrenown` | 1216 | `(factionId)` -> major-faction renown level | 1 | 1 |
| `friend` | 514 | `(faction)` -> friendship value | 0 | 0 |
| `repval` | 517 | `(faction, base)` -> rep offset vs a standing | 0 | 0 |
| `skillmax` | 530 | `(skill)` -> profession skill cap | 0 | 0 |
| `raceclass` | 534 | `(token)` -> race/class match | 0 | 0 |
| `hasprofunscanned` | 540 | `(prof, min)` -> unscanned profession held | 0 | 0 |
| `havebuff` | 580 | alias of `hasbuff` | 0 | 0 |
| `isevent` | 583 | `(event)` -> `ZGV:FindEvent` | 0 | 0 |
| `countcompletedq` | 634 | `(...ids)` -> number of completed ids | 0 | 0 |
| `readyallq` | 656 | `(...ids)` -> every id ready | 0 | 0 |
| `haveallq` | 680 | `(...ids)` -> every id in log | 0 | 0 |
| `counthaveq` | 688 | `(...ids)` -> number in log | 0 | 0 |
| `achieveprogress` | 712 | `(achieveId[,subId])` -> progress count | 0 | 0 |
| `knowspell` | 735 | `(spellId)` -> `IsSpellKnown` | 0 | 0 |
| `haspet` | 738 | `(speciesId)` -> pet journal owns it | 0 | 0 |
| `petlevel` | 742 | `(speciesId)` -> cached pet battle level | 0 | 0 |
| `hastoy` | 745 | `(toyId)` -> `PlayerHasToy` | 0 | 0 |
| `thunderstage` | 748 | `()` -> island thunder stage | 0 | 0 |
| `thunderprogress` | 751 | `()` -> thunder progress percent | 0 | 0 |
| `hasmount` | 754 | `(mountId/spellId)` -> mount collected | 0 | 0 |
| `boosted` | 768 | `(boost)` -> character boosted state | 0 | 0 |
| `itembanked` | 785 | `(...itemIds)` -> banked item count | 0 | 0 |
| `normal_dung` | 807 | `([diff])` -> dungeon difficulty is normal | 0 | 0 |
| `heroic_dung` | 814 | `([diff])` -> heroic dungeon | 0 | 0 |
| `mythic_dung` | 821 | `([diff])` -> mythic/challenge dungeon | 0 | 0 |
| `lfr_raid` | 829 | `([diff])` -> LFR | 0 | 0 |
| `normal_raid` | 835 | `([diff])` -> normal raid | 0 | 0 |
| `heroic_raid` | 842 | `([diff])` -> heroic raid | 0 | 0 |
| `mythic_raid` | 849 | `([diff])` -> mythic raid | 0 | 0 |
| `dungeon_diff` | 859 | `(diff)` -> instance difficulty equals | 0 | 0 |
| `garrisonability` | 884 | `(name)` -> zone ability matches | 0 | 0 |
| `specialtalent` | 889 | `(id)` -> garrison talent researched | 0 | 0 |
| `specialtalentactive` | 893 | `(id)` -> talent researched and selected | 0 | 0 |
| `knowsrecipe` | 907 | `(spellId)` -> profession knows recipe | 0 | 0 |
| `grouprole` | 911 | `(role)` -> player's group role | 0 | 0 |
| `raiddiff` | 915 | `(name)` -> raid difficulty by name | 0 | 0 |
| `iswalking` | 927 | `()` -> not flying | 0 | 0 |
| `selected` | 930 | `(itemName)` -> quest reward chosen | 0 | 0 |
| `goaltype` | 938 | `(goal,data)` -> delegates to a goal's `iscomplete` | 0 | 0 |
| `flying` | 941 | `()` -> `IsFlying` | 0 | 0 |
| `knowstaxi` | 944 | `(name)` -> taxi node known | 0 | 0 |
| `ontaxi` | 948 | `()` -> on a taxi | 0 | 0 |
| `offtaxi` | 951 | `()` -> not on a taxi | 0 | 0 |
| `exists` | 954 | `()` -> the goal's quest data is known | 0 | 0 |
| `intutorial` | 961 | `()` -> boost tutorial scenario | 0 | 0 |
| `inscenario` | 964 | `(id?, name?)` -> in a scenario (optionally that one) | 0 | 0 |
| `scenariostage` | 979 | `(stage)` -> current scenario stage equals | 0 | 0 |
| `scenariogoal` | 984 | `(...criteriaIds)` -> a scenario criteria is present | 0 | 0 |
| `poiactive` | 998 | `(poiId)` -> area POI active | 0 | 0 |
| `hastitle` | 1001 | `(id)` -> title known | 0 | 0 |
| `invasion` | 1004 | `(id,map)` -> old area-POI invasion | 0 | 0 |
| `invasionmap` | 1007 | `(map)` -> map has an active threat | 0 | 0 |
| `areapoitime` | 1018 | `(id)` -> area POI seconds left | 0 | 0 |
| `areapoi` | 1021 | `(map,id)` -> area POI exists | 0 | 0 |
| `isdead` | 1026 | `()` -> dead or ghost | 0 | 0 |
| `Male` | 1030 | `()` -> player is male | 0 | 0 |
| `Female` | 1034 | `()` -> player is female | 0 | 0 |
| `incombat` | 1038 | `()` -> in combat lockdown | 0 | 0 |
| `questactive` | 1089 | `(...ids)` -> task quest active/timed | 0 | 0 |
| `storyactive` | 1115 | `(questId,mapId)` -> quest line available | 0 | 0 |
| `questonmap` | 1122 | `(maps, ...ids)` -> quest offered/live on a map | 0 | 0 |
| `activepet` | 1169 | `(id)` -> summoned battle pet species | 0 | 0 |
| `wakingcityon` | 1176 | `(mapId)` -> Ny'alotha entrance present | 0 | 0 |
| `jailer` | 1184 | `()` -> Eye of the Jailer level | 0 | 0 |
| `mawbuffs` | 1192 | `()` -> Maw buff count | 0 | 0 |
| `covenantrenown` | 1200 | `()` -> renown level | 0 | 0 |
| `covenantnetwork` | 1211 | `()` -> transport-network tier | 0 | 0 |
| `outvehicle` | 1244 | `()` -> not in a vehicle and not on a taxi | 0 | 0 |
| `warlockpet` | 1254 | `(id|name)` -> summoned pet matches | 0 | 0 |
| `weaponskill` | 1261 | `(name)` -> item-score weapon skill | 0 | 0 |
| `vignette` | 1265 | `(id)` -> vignette active on the map | 0 | 0 |
| `talentspent` | 1316 | `(tree)` -> talent points in a tree | 0 | 0 |
| `talentknown` | 1329 | `(id)` -> talent/spell known | 0 | 0 |
| `talentanyknown` | 1332 | `(...ids)` -> any talent known | 0 | 0 |
| `spellactive` | 1351 | `(spellId)` -> toggle spell active | 0 | 0 |
| `appearance` | 1357 | `(visualId)` -> transmog appearance collected | 0 | 0 |
| `language` | 1365 | `(skill)` -> language skill | 0 | 0 |
| `hardcore` | 1369 | `()` -> hardcore character | 0 | 0 |
| `selfmade` | 1377 | `()` -> self-made buff present | 0 | 0 |
| `pandariaremix` | 1381 | `()` -> Remix buff present | 0 | 0 |
| `widgetactive` | 1384 | `(widgetId,widgetSetId)` -> UI widget shown | 0 | 0 |
| `machinewave` | 1405 | `()` -> current Machine wave number | 0 | 0 |
| `guideflag` | 1413 | `(flag)` -> a guide flag was set | 0 | 0 |
| `nodailies` | 1417 | `(npcId)` -> target offers no dailies | 0 | 0 |
| `noweeklies` | 1430 | `(npcId)` -> target offers no weeklies | 0 | 0 |
| `reshiipoints` | 1454 | `()` -> Reshii trait currency spent | 0 | 0 |
| `equipped` | 1459 | `(itemId)` -> item equipped | 0 | 0 |
| `discountgold` | 1462 | `(faction, amount)` -> money covers a rep-discounted price | 0 | 0 |
| `traitknown` | 1480 | `(treeId,nodeId,entry)` -> trait node selection | 0 | 0 |
| `vaultextrataxis` | 1490 | `()` -> specific vault trait known | 0 | 0 |
| `clearquest` | 1494 | `(id)` -> autoscript helper: forget a completed quest | 0 | 0 |
| `clearallquests` | 1502 | `()` -> autoscript helper: forget all | 0 | 0 |

**In guide data but not a ConditionEnv function** (metatable `_G` fallback at
`Parser.lua:1507` or a `ZGV` method): `ZGV:GetReputation`/
`ZGV.GetReputation(...).friendRep` (`ZGV` method; the env's own equivalents are
`rep`/`friend`/`repval`), `ZGV.InPhase` (a `ZGV` method), and `_G.IsIndoors`
(`_G` member; the env function is `indoors`). No bare undefined function was
found; `not (`/`and (` are Lua operators.

### A3. Goal types (`Goal.lua`)

The leading verb selects a `GOALTYPES[action]`; `iscomplete` is what turns it
green (`Goal:IsComplete` at `Goal.lua:3605`). Types without `iscomplete` fall
through to the quest/achievement/scenario objective they are bound to
(`Goal.lua:3670`). Named the leading count as `1`; `##id` is the
NPC for interaction verbs, the item for get/collect/use, the quest for
accept/turnin.

| goal | Goal.lua | completes when |
|---|---|---|
| `talk` | 1552 | quest objective / NPC interaction (no own `iscomplete`) |
| `accept` | 1011 | quest completed already, or in the log (`quest.inlog`) |
| `turnin` | 1074 | rewarded, or in log with goals ready |
| `kill` | 793 | `|killcount` counter, else the bound quest objective |
| `click` | 2199 | quest objective / object use (no own `iscomplete`) |
| `use` | 1509 | quest objective / item use (no own `iscomplete`) |
| `collect` (=`get`) | 819/556 | bag/bank `C_Item.GetItemCount` reaches the count |
| `goto`/`at` | 2603/2696 | player is within the point's distance/zone |
| `q`/`quest` | 1184 | quest `|q id/obj` or `C_QuestLog.IsQuestFlaggedCompleted` |
| `countremains` | 1161 | `GetQuestObjectiveInfo` remaining count reaches 0 |
| `scenariostage` | 1372 | current stage moved past `n`, or scenario done |
| `scenariogoal` | 1396 | a scenario criteria is complete |
| `scenariostart`/`scenarioend` | 1353/1364 | in / no longer in a scenario |
| `invehicle`/`outvehicle` | 2116/2124 | `UnitInVehicle`/`UnitOnTaxi` state |
| `ontaxi`/`offtaxi` | 2132/2140 | `UnitOnTaxi` state |
| `havebuff`/`nobuff` | 2149/2187 | aura present/absent (`Goal.lua:2172`) |
| `clicknpc` | 2220 | quest objective (no own `iscomplete`) |
| `confirm` | 840 | the user clicked (`Goal.lua:849`) |

`curcount` is **not** a goal type — it is the A2 condition function at
`Parser.lua:798`, and its argument is a **currency id** (it returns
`C_CurrencyInfo.GetCurrencyInfo(curid).quantity`). `curmax` (`Parser.lua:802`)
returns the same record's `maxQuantity`.

## PART B — counts from our compile output

Command (from the repo root; `-I` isolates it, no site packages):

```bash
python3 -I /tmp/zygor_counts508.py /tmp/claude-1000/-home-accoleon-wowmidnight/1b4e9aa7-4fa9-4272-9ccd-4d2e5c44c85f/scratchpad/ids505/final/routes.jsonl
```

It filters `guide` to those starting with `Leveling Guides` (152 144 rows), counts
rows and distinct guides per Part-A directive (`|keyword` word-boundary) and per
Part-A condition function (`name(`). The two tables above are its output, sorted
by row count; the script is scratch, not committed.

Top 5 directives, rows/guides: `goto` 92004/627, `only` 3778/294, `sticky` 1188/1, `c` 981/188, `complete` 975/216.
Top 5 conditions: `completedq` 1651/234, `haveq` 1329/161, `subzone` 421/88, `covenantfeature` 252/58, `curcount` 242/64.

## PART C — what we do with each today

### Compiler (`tools/guide-compiler/compile_guides.py`)

The leveling parser is `parse_zygor_steps` (line 774); the dungeon parser
`parse_zygor_dungeon_steps` (line 1366). The SQL column list is in
`step_insert_sql` (line 2787) and `finish` (line 2604); `raw` is written only to
`routes.jsonl`, never to SQL. Item 505's markup cleaner is `split_zygor_name`
(line 2378) with `ZYP_NAME_COUNT_RE`/`ZYP_NAME_COVERED_RE`/`ZYP_BARE_Q_RE`.

| directive | becomes | where |
|---|---|---|
| `goto`/`at` | `coord_frame`/`coord_map`/`x`/`y` + `map_id`/`area_id`/`loc_source` (leveling); `world_x`/`world_y`/`floor`/`instance_map` (dungeon) | `parse_zygor_goto` 309, `apply_locations`, `ZYP_GOTO_RE` 55 |
| `only if`/`if` | a class lock in `bot_guide_class` when it names a known class, else dropped | `ZYP_ONLY_IF_RE` 1961, `derive_guide_classes` 1965 |
| `noway` | `no_walk` column | `parse_zygor_steps` 889/1590 |
| `invehicle` | `in_vehicle` column | 896 |
| `tip` | dungeon `tip` + `guide_text`; leveling only via leftover | 1522, `line_tip` 1007 |
| `grouprole` | dungeon `role` column | `line_roles` 996 |
| `scenariogoal`/`scenariostage` | dungeon `outcome_id` only (the stage number and criteria kind are lost) | `ZYP_OUTCOME_RE` 972, `.search` 1339 |
| `complete`/`condition` | dropped from SQL; may survive in `guide_text` if it landed in a name | `split_zygor_name` 2378 |
| `future` | dropped (no column) | — |
| `usename`/`useid` | dropped (no column) | — |
| `sticky` | dropped (no column) | — |
| `region`, `notravel`, `or`, `n`, `c`, `next`, `noordinal`, `notinsticky`, `noautoaccept`, `instant`, `repeatable`, `script`, `noobsolete`, `noautogossip`, `indoors` | dropped (no column; `next` includes only the guide-level `next=`) | — |
| `q` | `quest_id`/`objective_index` | `ZYP_QOBJ_RE` 54, `ZYP_QID_RE` 53 |

`|complete`/`|only if` payloads that are not a class/name therefore live only in
the JSONL `raw` audit field, or in `guide_text` when `split_zygor_name` kept the
name's leftover.

### Server (`bots` branch, `git -C trinitycore grep`)

`BotGuideStep` (`BotGuideMgr.h:66`) and the `CHAR_SEL_BOT_GUIDE_STEPS` SELECT
(`CharacterDatabase.cpp:985`) carry no currency, item-count, condition, `future`
or use-name column, so most conditions are invisible to the runtime.

| directive | server |
|---|---|
| quest completion (`completedq`, `haveq`, `q`) | server evaluates it: `bot->GetQuestStatus` / `IsQuestRewarded` (`BotQuestMgr.cpp:1176`, `:1353`; the earlier `:1157` cite was only a status-name string) |
| `sticky` / step active | server evaluates the effect through its step cursor, not a column (`BotQuestMgr.cpp:1718` conditional flattening) |
| `invehicle` | server evaluates it: `step.InVehicle` causes a skip (`BotQuestMgr.cpp:4258`; field `BotGuideMgr.h:101`, load `BotGuideMgr.cpp:617`) |
| `scenariogoal`/`scenariostage` | server loads `OutcomeId` (`BotGuideMgr.cpp:615`) but never reads it: **no equivalent** |
| `complete` (currency) | no guide column; API exists but unused for gating — `Player::GetCurrencyQuantity` (`Player.cpp:7555`, used at `BotArchaeologyMgr.cpp:164`) |
| `itemcount` | no guide column; API exists but unused for gating — `Player::GetItemCount` (`BotGearMgr.cpp:694`, `BotTravelMgr.cpp:1295`) |
| `future` | no equivalent |
| `usename`/`useid` | no equivalent |
| `only if` (class) | server evaluates it: `bot_guide_class` selects the guide (`BotGuideMgr.cpp:1131`, `:1145`) |
| `only if` (non-class) | no equivalent |
| scenario/goal types generally | unknown beyond `OutcomeId`; no `C_Scenario` equivalent found in `src/server/game/Bots` |

## PART D — proposal (design only)

Candidate typed columns for the directives that matter by count. Types are
`characters.bot_guide_step` DDL sketches; the "server query" is what could
evaluate the condition against live state.

| candidate column | directive(s) | type | server query | confidence |
|---|---|---|---|---|
| `condition_only_raw` | `only if` | `VARCHAR(255) NULL` | none generically; typed sub-columns below | high |
| `condition_complete_raw` | `complete`/`condition` | `VARCHAR(255) NULL` | none generically | high |
| `complete_currency_id` + `complete_currency_count` | `complete curcount(id)>=n` | `INT UNSIGNED` ×2 | `character_currency`: `SELECT quantity FROM character_currency WHERE guid=? AND currency=?` | high for `curcount` |
| `complete_item_id` + `complete_item_count` | `complete itemcount(id)>=n` | `INT UNSIGNED` ×2 | `item_instance` joined to the owner (`owner_guid`); also banking | high |
| `complete_quest_id` | `complete completedq/haveq/readyq` | `INT UNSIGNED NULL` | `character_queststatus_rewarded` / `character_queststatus` | high |
| `gate_future` | `future` | `TINYINT(1) NOT NULL DEFAULT 0` | none (compile-time relaxation of "must be in log") | high |
| `use_name` + `use_id` | `usename`/`useid` | `VARCHAR(120)` + `INT UNSIGNED` | none (display/parse override) | high |
| `scenario_goal_id` | `scenariogoal` | `INT UNSIGNED NULL` | no server scenario state found | medium |
| `scenario_stage` | `scenariostage` | `SMALLINT NULL` | no server scenario state found | medium |
| `in_vehicle` (exists) | `invehicle` | `TINYINT(1)` | `UnitInVehicle`/`UnitOnTaxi` at runtime | high |
| `only_if_class` / `only_if_race` / `only_if_faction` | `only if` | `TINYINT` ids | guide selection already does class | medium |
| `condition_only_raw` + a tiny typed parser | remainder of `only if` | `VARCHAR` | server-side Lua is not available; needs a C++ predicate vocabulary | low (design needed) |

Marked uncertain: `scenario_goal_id`/`scenario_stage` (no server-side scenario
API located), and any generic `condition_*_raw` evaluation (the addon conditions
are Lua; the server would need a small typed predicate language). A side table
`bot_guide_step_condition (step_id, kind, arg1, arg2, op)` keyed to the step is
the alternative to widening `bot_guide_step` for the condition families that do
not fit a single column.

### Unknown / open

- The addon-side meaning of the `|sticky`/`|or` reach (one guide, 1188 rows) was
  not traced into goal completion; it is a step-cursor concern, not a column.
- `curcount` in guide data uses real currency ids, but loot-currency versus
  honor/valor semantics are not distinguished by the addon.
- No server path evaluates `OutcomeId` or any scenario/stage state; whether a
  TrinityCore scenario API exists for it was not found in `src/server/game/Bots`.
