# quest-audit

Finds the quest objectives of the leveling guides that a questing bot cannot credit, before a bot reaches them.
Offline: `dump` reads the tables through `tools/observe/observe <target> db` (SELECT only) and a few
client DB2 tables; `check` and `route` read the files. No server action, no model call.

```sh
tools/quest-audit/quest-audit dump live DIR                      # the tables of live (or a slice) as TSV
tools/quest-audit/quest-audit check --from-dir DIR               # every guide, ranked by blocked objectives
tools/quest-audit/quest-audit check --from-dir DIR --source zygor --guide "Zul'Aman" --certain
tools/quest-audit/quest-audit check --from-dir DIR --quest 86711 # one quest in every guide that accepts it
tools/quest-audit/quest-audit route --from-dir DIR --race human --source zygor --details
```

`--target NAME` in place of `--from-dir` dumps to a temporary directory first. `--json` prints every finding.
`check --details` prints the findings of all guides. In a worktree without client data give `--dbc` (or
`$WOWDB2_DATA_DIR`), and `--tc-src` when `trinitycore/src` is elsewhere. Exit 0: the audit ran (findings or
not); 2: bad input, a failed query or an unfinished dump.

## Reading the output

Columns: `stops` objectives and quests with a certain finding the controller does not get past by itself, `certain`
all with a certain finding, `possible` those with only possible findings, `quests` the quests the guide accepts.

- **certain**: no row of the dumped tables and no number in `src/server/scripts` can be the source.
- **possible**: the evidence line ends with the reason: the id stands in a C++ script (file and line), a creature,
  object or quest runs one, a spell has the effect but nothing available casts it (an item whose use
  casts it needs a source of its own), or the kind's own doubt below.
  Script numbers are compared as bare numbers, so an unrelated constant with the same value also makes a finding
  `possible`. Without the script directory every finding is `possible`.
- **[mechanic_skip]**: the controller credits this objective itself (`UncreditableObjectives`), so the bot passes; the
  content is still missing.
- **`--player`** (`check`, `route`): what stops a player at a game client. The controller's own credits are no source:
  `stops` counts the `[mechanic_skip]` objectives too, and two more credits become findings, marked with their name:
  `[interacting]` (a kill credit for talking to the objective's friendly creature) and `[spawnless_objective]` (a click on
  an unscripted object credits an objective whose creature is spawned nowhere). In `--json`, `bot_credit` names it.
- Optional and hidden-optional objectives are not judged. Objective types the audit has no rule for (currency,
  reputation, criteria trees, pet battles, labels) are counted in the `not checked` line.

## Defect kinds

| kind | reported when | how it can be wrong |
|---|---|---|
| `target_no_spawn` | the credit creature, its KillCredit creatures, the talk target or the object (also the owner of the credit script or spell, or the guide row's object) has no spawn and no summon source; also when the row's object stands on other maps only | a C++ summon that builds the entry from a variable; a spawn a game event or phase brings is counted as there |
| `kill_target_friendly` | every live creature that credits the kill or drops the item is friendly to the guide's faction | a reputation, a force-reaction aura or SmartAI action 2 turns it (`possible`); on an unspawned target it is a side note (`possible`): the controller credits a friendly objective creature by interacting |
| `kill_target_no_tuning` | the kill target has ContentTuningID 0 on every difficulty | always `possible`: the kill credits, only the level is off |
| `item_no_source` | no loot, vendor, start item, quest reward, spell, SmartAI or event script gives the item | loot by a script function; an item sold for another currency or found in fishing, mail or container loot is `possible` |
| `item_source_no_spawn` | the item has sources, none of them spawned or summoned | as `target_no_spawn` |
| `chest_no_loot` | the client lists the item on a chest whose loot ids are 0 or have no row for it | the item also comes from a source only a script knows |
| `credit_no_source` | no kill, KillCredit1/2, SmartAI action 33, cast kill-credit spell, spell click, object use or event script gives the credit | a `use` or `cast` row may start a script (`possible`); a script may use a computed entry |
| `gossip_no_flag` | the row works through an NPC's gossip and neither the template nor a spawn has the gossip flag | a C++ script or aura sets the flag |
| `gossip_no_menu` | the guide names an option and the NPC has no menu with options | a script sends the menu |
| `gossip_option_missing` | none of the NPC's options (submenus included) has the option id or text the guide names | menus with placeholder ids and no option text in the guide row are `possible`; a reworded text |
| `areatrigger_no_trigger` | an exploration quest without `areatrigger_involvedrelation` and completion script or spell; an enter/exit objective whose area trigger is not spawned | a spell creates the area trigger (`possible` when create properties exist) |
| `progress_bar_no_source` | every contributing objective of the bar is blocked | the weights are not added up: a bar whose remaining parts cannot fill it is not reported |
| `no_guide_row` | no row of the guide works on a required objective | the objective completes on the way; a row in another guide or under a variant quest of the same title is `possible` |
| `quest_missing` | the accepted quest has no `quest_template` row | - |
| `prerequisite_undelivered` | PrevQuestID, or every quest whose NextQuestID leads here, is not turned in earlier in the guide or in a guide that leads to it | a class quest, a quest that completes by itself, one another guide or a later row delivers is `possible`; an exclusive group counts as delivered with one member |

## The reference

`--reference-dir DIR` takes LoreWalker exports of the same tables (`<table>.tsv` or `lw_<table>.tsv`; a header line,
extra columns allowed, an empty file for no rows) and marks each finding: `fillable: <table> <rows>`,
`not in the exports`, `unknown: <table> not exported`, or `not a data gap`. An export filtered to some entries says
`not in the exports` for all others. Chest loot is matched by the loot id and by the chest's own entry.

## The route

`route` follows `BotGuideMgr`: `bot_guide_map` by priority with chain members in chain order, class rows, level bands,
the content's minimum level, unsafe (dead) guides last, then `bot_guide_next`. It is an estimate where the server asks
the bot: levels are counted from turn-ins (`--turnins-per-level`) and ding rows, `condition_valid` is not evaluated
(such guides are marked), the bot is assumed to reach every start map, and Chromie Time guides are never followed.
`--start-guide` and `--level` begin the walk elsewhere.

## Not seen

Phases, the `conditions` table, unit flags (an immune target), `disables`, a creature that stands only on another map
than the guide row, distances and routes, drop chances, amounts that outnumber the spawns, sequenced objectives, quests
that need an event completion flag without having an objective, and rewards or items a script removes. A source counts
when it exists; whether it fires at the right moment is not checked.

Tests: `tools/quest-audit/tests/selftest.sh` (a sqlite-backed fake observe; the fixture world holds diagnosed stalls).
