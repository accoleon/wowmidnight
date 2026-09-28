-- ---------------------------------------------------------------------------
-- Roadmap item 126 (slice `prereqheads2`): the `prereq_missing` ledger closure for
-- the *live* rows of 2026-09-28 06:48 UTC (40 open rows / 86 hits,
-- `last_seen > NOW() - INTERVAL 3 HOUR`) - NOT APPLIED to the live DB.
--
-- The rows are triaged per chain head (item 108/112's convention): the head is the
-- quest each row's own `detail` names (`prerequisite quest N not rewarded`), and a
-- head that is itself a blocked successor is followed through the
-- `dependent previous quests ...` lists to the root. The 16 roots of this run and
-- their verdicts are dev-tools/quest-ledger/prereqheads2-heads.tsv; the fixture
-- that produced the before/after arms is dev-tools/quest-ledger/prereqheads2-seed.sql
-- and the evidence is stacks/prereqheads2/evidence.log. The world half of the
-- fixes is local_sql_fixes/world/2026_09_29_30_world_prereq_head_chain_givers.sql.
--
-- Two different things are done here, and **nothing else**:
--
--  (1) every live row gets its classification appended to `detail` and a decision,
--      so the triage is auditable without a second read of the world DB. The rows
--      are matched by (quest_id, reason='prereq_missing', fixed=0); the live rows
--      are all race 1 (class 1 and class 8) and the classification is per chain, not
--      per bot, so the race/class columns are not part of the key.
--
--  (2) exactly the cascade rows of the two heads whose remainder is dead in *this
--      world data* **and** which have no open work-item row of their own are closed
--      (`fixed=1`, decision `data_gap`): 28462's chain (its StartItem 12771 exists in
--      neither the client's Item/ItemSparse DB2 nor any loot table, so the quest can
--      never be started) and 28471's chain (the compiled route carries only an
--      `accept` + `turnin` for it - no leg obtains its source item 12842 from
--      creature 10738). Closing a successor changes no behaviour; the head's own
--      give-up row is what the controller checks.
--
-- Everything else stays **open on purpose**:
--   * the three cascades whose head has a *staged* spawn fix (25815/25884/25638) -
--     they close when the after arm shows the head rewarded, and a pre-emptive close
--     would hide the still-missing spawn;
--   * every head/row whose verdict is `route_artifact` or `needs_recheck` (25395's
--     exclusive-group prerequisite, 25854's travel-only failure, 25939's bare
--     `objective` step, 27385's guide order, 26127's un-rowed prerequisite 26327);
--   * every row whose head has its own open `bot_problematic_quests` row, which is
--     both the work item and what `RestoreGivenUpQuests` reads.
--
-- Idempotent: every statement matches `fixed=0`, and the detail append is guarded by
-- `detail NOT LIKE '%CLASSIFIED (item 126)%'`.
-- ---------------------------------------------------------------------------
USE characters;

-- (1a) the three staged spawn fixes: the head is a declared giver/ender with no spawn
--      row. Verdict fixed only after the after arm; rows deliberately left open.
UPDATE bot_problematic_quests SET decision='data_gap', detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 126): not a defect of this quest - it is the cascade of head 25815 "The Third Fleet", whose declared creature_queststarter *and* creature_questender 1239 "First Mate Fitzsimmons" has no world.creature row (and 1239 is 25816''s own starter, so 25815-25819 all hang off it). Staged spawn: local_sql_fixes/world/2026_09_29_30_world_prereq_head_chain_givers.sql (guid 397150 at 25815''s own POI blob -1 (-3796,-837,1)). Before arm reproduced: "giver 1239 not in range (guide point (-3794, -842) is 1 yd away)" then "cannot take the quest: prerequisite quest 25815 not rewarded (it is none)" (stacks/prereqheads2/evidence.log)') WHERE quest_id IN (25816,25817,25818,25819) AND reason='prereq_missing' AND fixed=0 AND detail NOT LIKE '%CLASSIFIED (item 126)%';

UPDATE bot_problematic_quests SET decision='data_gap', detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 126): cascade of head 25884 "Come Hell or High Water". 25884''s declared starter/ender 41344 "Rendel Firetongue" (also 27708''s starter) has no world.creature row; 27708''s ender 41341 "Erunak Stonespeaker" (also 25471''s starter) has none either. Staged spawns: local_sql_fixes/world/2026_09_29_30_world_prereq_head_chain_givers.sql (397151 Rendel on the route''s own accept point (-5138.3,3271.6,-118); 397152 Erunak on 27708''s turn-in point (-5138.9,3281.4,-118)). Before arm reproduced: "giver 41344 not in range (guide point (-5138, 3271) is 23 yd away)" then "cannot take the quest: prerequisite quest 25884 not rewarded (it is none)"; 25471/25334 re-hit as the cascade of 27708') WHERE quest_id IN (27708,25471,25334) AND reason='prereq_missing' AND fixed=0 AND detail NOT LIKE '%CLASSIFIED (item 126)%';

UPDATE bot_problematic_quests SET decision='data_gap', detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 126): cascade of head 25638 "A Desperate Plea". 25638 has no creature_queststarter at all: it is started by gameobject_queststarter 25638 -> 203128 "Broken Bottle" (type 2), whose world.gameobject row count is 0; its ender 40105 "Erunak Stonespeaker" is also unspawned, and the quest has no objectives at all. Staged spawns: local_sql_fixes/world/2026_09_29_30_world_prereq_head_chain_givers.sql (397170 the bottle at the route''s own accept point (-4581.1,3489.9,-99); 397153 Erunak at the turn-in point (-4895.4,3772.6,-149))') WHERE quest_id=25794 AND reason='prereq_missing' AND fixed=0 AND detail NOT LIKE '%CLASSIFIED (item 126)%';

-- (1b) heads whose root is the route/cursor, not the world data
UPDATE bot_problematic_quests SET decision='route_artifact', detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 126): the head 25395 "The Stolen Keg" is not blocked by world data - its giver 41075 "Mountaineer Rhaine" is spawned, its ITEM objective 55209 comes out of the spawned chest 203151, and the *route''s own first block* (index 1-4) accepts and turns in 26137, which is the quest 25395''s exclusive group (26137/28565) needs. The live rows are bots that joined the Wetlands guide *past* index 1: the group gate is then a Structural refusal (`quest_declined`) with no rewind, so the prerequisite stays unrewarded for that bot for the rest of the pass (seen in the before arm: bot 9 seeded at index 1 completed 26137 -> 25395 -> 25770). Left open: the controller/route half is item 112''s own open "prerequisite offered only to another race/class" class, not this world data') WHERE quest_id IN (25770,25721,25727,25733,25777,25780) AND reason='prereq_missing' AND fixed=0 AND detail NOT LIKE '%CLASSIFIED (item 126)%';

UPDATE bot_problematic_quests SET decision='route_artifact', detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 126): the head 25854 "I''ll Call Him Bitey" is not blocked by world data. Its ITEM objective (56058 x6) comes out of the six Wobbling Raptor Egg chests (entry 203264) standing on the guide''s own collect point; the before arm looted them ("looted gameobject ''Wobbling Raptor Egg'' (entry 203264) for item 56058 of quest 25854", objective 4/6) from a bot parked there. The live row is the head''s own `objective_unreachable` - the walk never arrived (174 yd short after 240 s) - i.e. travel/mmap, not a data gap') WHERE quest_id=25855 AND reason='prereq_missing' AND fixed=0 AND detail NOT LIKE '%CLASSIFIED (item 126)%';

UPDATE bot_problematic_quests SET decision='route_artifact', detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 126): cascade of head 25939 "For Peat''s Sake". The head''s MONSTER objective 265486 (creature 41628 "Marsh Fire Bunny") has 78 spawns, the nearest 6.8 yd from the guide''s own objective point (-3076.8,-2850.2) - the world can deliver it. What cannot is the *step shape*: the guide''s block is accept / `objective` / turnin with no kill leg, and DoHint never hunts a MONSTER objective from an `objective` step (it walks to the hint and advances). A controller/route change, not this world data') WHERE quest_id=26196 AND reason='prereq_missing' AND fixed=0 AND detail NOT LIKE '%CLASSIFIED (item 126)%';

UPDATE bot_problematic_quests SET decision='route_artifact', detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 126): cascade of head 27385 "Uncle Carlin", whose own row is `quest_declined` for its dependent previous quests 27392/27384 ("Pamela''s Doll" chain) - the guide''s own step order, not this world data') WHERE quest_id=27386 AND reason='prereq_missing' AND fixed=0 AND detail NOT LIKE '%CLASSIFIED (item 126)%';

-- (1c) heads whose deliverer is present and whose give-up is a budget/progress matter
UPDATE bot_problematic_quests SET decision='data_gap', detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 126): cascade of head 25726 "A Dumpy Job", whose ITEM objective 55234 ("Dumpy Level") drops from Silty Oozeling 41145 (18 spawns, nearest 9.5 yd from the guide''s collect point, 25% QuestRequired) - the drop source is in the world; the head''s own row is `objective_no_credit` "objective total 0 after 240000 ms", i.e. the step budget, not a data gap. Left open: no world-data artifact can close it') WHERE quest_id=25734 AND reason='prereq_missing' AND fixed=0 AND detail NOT LIKE '%CLASSIFIED (item 126)%';

UPDATE bot_problematic_quests SET decision='data_gap', detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 126): cascade of head 25849 "When Archaeology Attacks". Its ITEM objective (56083 x20) drops 100% from Living Fossil 41388 (20 spawns, nearest 1.3 yd from the guide''s own point) and from Sarltooth 44226; the head''s own row is `objective_no_credit` "objective total 11 after 240000 ms" - the bot was *making progress* when the step budget expired. Not a world-data gap; left open') WHERE quest_id IN (26189,26195) AND reason='prereq_missing' AND fixed=0 AND detail NOT LIKE '%CLASSIFIED (item 126)%';

UPDATE bot_problematic_quests SET decision='data_gap', detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 126): cascade of head 25864 "Dinosaur Crisis". Its MONSTER objective 267076 names 41414 "Highland Raptor Kill Credit", which has no spawn by design: creature_template 41400 "Highland Razormaw" (35 spawns, nearest 9.6 yd) and 41401 "Highland Scytheclaw" (21) both carry KillCredit1 = 41414, so the credit is deliverable. The head''s own row is `objective_no_credit` "objective total 2 at the give-up after 3 rewind(s)" - partial progress and then the give-up path, not a data gap') WHERE quest_id=25865 AND reason='prereq_missing' AND fixed=0 AND detail NOT LIKE '%CLASSIFIED (item 126)%';

UPDATE bot_problematic_quests SET decision='data_gap', detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 126): cascade of head 27371 "What I Do Best". Its MONSTER objective 251708 (creature 45444 "Death''s Step Miscreation") has 13 spawns, the nearest 0.4 yd from the guide''s kill point; the head''s own rows are `objective_no_credit` (1 of 5) and `step_kills_bot` ("died 3 time(s) at this step") - a fight/travel matter, not a missing spawn') WHERE quest_id=27369 AND reason='prereq_missing' AND fixed=0 AND detail NOT LIKE '%CLASSIFIED (item 126)%';

-- (1d) needs recheck: the head's own blocker is not visible in this window
UPDATE bot_problematic_quests SET decision='needs_recheck', detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 126): cascade of head 26127 "The Twilight''s Hammer Revealed", whose own `PrevQuestID` is 26327 (Mountaineer Stormpike''s breadcrumb, starter 1071 spawned) - 26327 has *no* row in this window, so the rows cannot be read as a data verdict: 26127''s own `objective_no_credit` row was written while the quest was not on the bot''s log ("objective progress 0 for quest 26127 (killing entry 42154)" against 25 spawned Twilight Converts)') WHERE quest_id IN (26128,26139) AND reason='prereq_missing' AND fixed=0 AND detail NOT LIKE '%CLASSIFIED (item 126)%';

-- (1e) dead in this world data, but the head has (or lacks) its own work item
UPDATE bot_problematic_quests SET decision='data_gap', detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 126): cascade of head 25657 "Dah, Nunt... Dah, Nunt...". Two gaps, and a spawn alone fixes neither: its declared starter *and* ender 46338 "Budd" has no world.creature row, and its own MONSTER objective 267548 (creature 41057 "Gnaws") has no spawn, no KillCredit1/2 mapping, no smart_scripts/event_scripts delivery and no `kill` leg in the route - the guide''s step for it is a bare `objective`. Left open: the head''s own row is the work item') WHERE quest_id=27699 AND reason='prereq_missing' AND fixed=0 AND detail NOT LIKE '%CLASSIFIED (item 126)%';

UPDATE bot_problematic_quests SET decision='data_gap', detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 126): cascade of head 28632 "Fresh From The Hills", whose ITEM objective (item 64662 "Pure Glacier Ice" x7) has no row in creature_loot_template, gameobject_loot_template, reference_loot_template, spell_loot_template or any quest reward column - the item exists in client data and nowhere in this world. Not fixable with this data (the head''s own `no_drop_source` row stays open as the work item)') WHERE quest_id=28628 AND reason='prereq_missing' AND fixed=0 AND detail NOT LIKE '%CLASSIFIED (item 126)%';

-- (2) the two chains whose remainder is dead in this data and which have no head row of
--     their own to carry the work item - closed, like item 112's dead heads
UPDATE bot_problematic_quests SET fixed=1, decision='data_gap', detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 126): the chain head 28462 "Winterfall Firewater" cannot be started by anything in this world - its StartItem 12771 exists in neither Item.db2 nor ItemSparse.db2 (dev-tools/wowdb2 item 12771) and in no loot table of this DB, so the item that starts the quest cannot be obtained. Closing the successor changes no behaviour; 28462 has no give-up row of its own (a later item''s work item)') WHERE quest_id IN (28464,28467,28469,28470) AND reason='prereq_missing' AND fixed=0 AND detail NOT LIKE '%CLASSIFIED (item 126)%';

UPDATE bot_problematic_quests SET fixed=1, decision='data_gap', detail=CONCAT(LEFT(detail,700),' | ','CLASSIFIED (item 126): the chain head 28471 "The Final Piece" is item-started (StartItem 12842, which is also its objective item) and its source creature 10738 "High Chief Winterfall" *is* spawned (1 row, 3.5 yd from the guide''s own accept point 6514.6,-3264.1) - but the compiled route carries only `accept` + `turnin` for it (bot_guide_step index 16-17), no kill/collect leg that would obtain the source item, so the accept step can never be satisfied (bot has no such item). A route/compile gap, not a spawn: closing the cascade changes no behaviour; 28471 has no give-up row of its own') WHERE quest_id IN (28472,28479,28513,28534,28518,28535,28519,28536,28537,28848) AND reason='prereq_missing' AND fixed=0 AND detail NOT LIKE '%CLASSIFIED (item 126)%';

SELECT quest_id, reason, fixed, decision, LEFT(detail,60) AS detail_head FROM bot_problematic_quests
 WHERE reason='prereq_missing' AND fixed=0 ORDER BY quest_id;
