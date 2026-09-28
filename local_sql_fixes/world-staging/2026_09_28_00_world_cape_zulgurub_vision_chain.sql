-- ---------------------------------------------------------------------------
-- local_sql_fixes/world-staging/2026_09_28_00_world_cape_zulgurub_vision_chain.sql
--
-- Roadmap item 84: "a chain of five fresh rows in the same Cape family", triaged the way
-- item 108/112 did it (the head table `dev-tools/quest-ledger/item112-heads.tsv`, the
-- `prereq_missing` sections of AGENTS.md).  STAGED - not applied to the live DB; applied by
-- hand to the slice and verified there (dev-tools/quest-ledger/item84-evidence.log).
-- Every statement is idempotent.
--
-- THE FIVE ROWS.  `characters.bot_problematic_quests`, reason `prereq_missing`, `fixed = 0`,
-- race 1 class 1, guide 'The Cape of Stranglethorn (10-70)' [L read 2026-09-28 02:20 UTC]:
--
--   26810  oc 4  first_seen 2026-09-27 03:59:16  last_seen 12:40:51  decision undecided
--   26811  oc 5  first_seen 2026-09-27 04:00:05  last_seen 12:40:52  decision undecided
--   26812  oc 5  first_seen 2026-09-27 04:07:24  last_seen 12:50:04  decision undecided
--   26813  oc 5  first_seen 2026-09-27 04:07:24  last_seen 12:50:04  decision undecided
--   26814  oc 5  first_seen 2026-09-27 04:07:25  last_seen 12:50:04  decision undecided
--
--     detail 26810: "prerequisite quest 26809 not rewarded (it is incomplete); ... this route
--                    already gave up on 26809 (ledger row 'objective_no_credit')"
--     detail 26811: "prerequisite quest 26810 not rewarded (it is incomplete); ..."
--     detail 26812: "prerequisite quest 26811 not rewarded (it is none); ... and 26811 was
--                    skipped with it"
--     detail 26813: "prerequisite quest 26812 ...";  detail 26814: "prerequisite quest 26813 ..."
--
-- THE CHAIN, from `quest_template_addon.PrevQuestID` [L]:
--
--   26819 Akiris by the Bundle -> 26808 Maywiki -> 26809 Backdoor Dealings ->
--   26810 Eliminate the Outcast -> 26811 Through the Troll Hole -> 26812 High Priestess Jeklik ->
--   26813 Plunging Into Zul'Gurub -> 26814 High Priest Venoxis
--
-- So the five rows are one cascade whose root is 26819.  The *head with its own give-up row*
-- is 26809 (`objective_no_credit`, 4 oc) and, right behind it, 26810 (`objective_no_credit`,
-- 1 oc) is the head of the 26811-26814 cascade.
--
-- 26809 IS ALREADY CREDITED ON THE CURRENT DATA - its live rows are stale.  The compiled route
-- the live bots run now carries the guide's own click line,
--
--   21940  21  click  26809  gameobject 204361  (54.2,31.4 zone 'The Cape of Stranglethorn')
--
-- and the totem it names is spawned (guid 201131 at (-13343.4,-32.9097,22.3791) - the world
-- point the step's own coordinate resolves to; the transform is the client's
-- `UiMapAssignment` for area 5287: x = -15147.9 + (1-y%)*2631.2, y = -1837.5 + (1-x%)*3945.83).
-- The controller credits both of 26809's spawn-less MONSTER objectives by using it
-- (`BotQuestMgr::CreditGameObjectDeliveredObjective`, reached from DoClick - roadmap item 99's
-- path).  Verbatim from the slice run (one bot, route index 53 = the `turnin 26808` row, the
-- three predecessor rewards seeded):
--
--   Bot 'Levelbot' step 59 (click) quest 26809: walking to gameobject 'Totem of Hir'eek' (entry 204361) to click for quest 26809 (52 yd away)
--   Bot 'Levelbot' used gameobject 'Totem of Hir'eek' (entry 204361) for quest 26809 (its MONSTER objective has no spawn)
--   Bot 'Levelbot' credited spawn-less objective 43252 of quest 26809 by using gameobject 'Totem of Hir'eek' (entry 204361)
--   Bot 'Levelbot' credited spawn-less objective 43245 of quest 26809 by using gameobject 'Totem of Hir'eek' (entry 204361)
--   Bot 'Levelbot' credited the spawn-less objective of quest 26809 with gameobject 'Totem of Hir'eek' (entry 204361): objective total 0 -> 2
--   Bot 'Levelbot' turned in quest 26809 (quest level 26, bot level 26, 3600 xp)
--
-- The rows were recorded between 03:59 and 12:50 on 2026-09-27; the DB template the slices
-- clone (snapshotted 2026-09-26 10:05) has no `click 26809` row at all (697 Cape steps vs the
-- live 735), i.e. they predate the route re-import that added the `click` lines (roadmap item
-- 103's compiler half).  Nothing to fix for 26809; its cascade is closed in the ledger with
-- those lines as the proof.
--
-- WHAT IS STILL MISSING (all measured on the live world DB, identical in the slice) [L]:
--
--   * 26810 "Eliminate the Outcast" - objective 265759 is MONSTER 43245 "Zanzil the Outcast":
--       world.creature         0 rows for 43245 (no spawn anywhere)
--       creature_template      KillCredit1 = KillCredit2 = 0; the client data's only relevant
--                              spell is a *summon* (SpellEffect row 80388 -> spell 80811
--                              "Backdoor Dealings: Summon Zanzil", SPELL_EFFECT_SUMMON 28,
--                              EffectMiscValue1 43245) and no server-side row casts it
--                              (smart_scripts / event_scripts / creature_summon_groups /
--                              spell_script_names - all 0 rows)
--       bot_guide_step         the route carries *no* `kill 43245` step: the compiler turned
--                              Zygor's line into `objective 26810 1` (route index 73,
--                              (61.09,44.06)), and an `objective` step never hunts a MONSTER
--                              objective (BotQuestMgr::DoHint: "the following kill step does the
--                              actual work").  Its own paths are a priced gossip NPC, the
--                              quest's item, a GAMEOBJECT objective, a talk-to, a *scripted*
--                              gameobject within 60 yd of the point (FindObjectiveGameObject)
--                              and an area trigger - none exists there.  Verbatim, the row's
--                              own cause:
--
--   Bot 'Levelbot' step 73 (objective) quest 26810: no gossip NPC with a priced option within 60 yd of the objective point for quest 26810
--   Bot 'Levelbot' step 73 (objective) quest 26810: no scripted gameobject within 60 yd of the objective point for quest 26810 (its MONSTER objective has no spawn, so the interaction the guide names is missing from this data)
--   Bot 'Levelbot' giving up on quest 26810 after 3 rewind(s) with no objective progress (objective total 0): the ledger row is 'objective_no_credit'; moving past its steps
--   Bot 'Levelbot' step 75 (accept) quest 26811: cannot take the quest: prerequisite quest 26810 not rewarded (it is incomplete); ...
--   Bot 'Levelbot' skipping quest 26811 as well: its prerequisite 26810 was given up on for this route
--
--   * 26811 "Through the Troll Hole" / 26813 "Plunging Into Zul'Gurub" - objectives 254283 /
--     265261 are MONSTER 43253 "Troll Hole Credit" / 43321 "Plunging into ZG Credit" (credit
--     placeholders, 0 spawns).  What credits them is using the object the guide's own click
--     line names (`click 26811##204386` id 21961, `click 26813##204386` id 21969 - the same
--     entry at two points), and that object does not exist in this world:
--       world.gameobject      0 rows for 204386 "Zanzil's Portal" (gameobject_template type 10
--                             GOOBER, autoClose 3000, no spell, no quest, no AIName)
--     `DoClick` walks to the step's own point, searches 120 yd, finds nothing and hands the
--     step back to its hint handling - so the object, not the objective, is the gap.
--
--   * 26812 "High Priestess Jeklik" / 26814 "High Priest Venoxis" - objectives 267606 / 267293
--     are MONSTER 43257 / 43323, real creatures the route's own `kill 43257` (id 21965) and
--     `kill 43323` (id 21974) steps hunt by entry, and `world.creature` has 0 spawns for both.
--     They are also the *starters* of their own quests (creature_queststarter 43257 -> 26812,
--     43323 -> 26814).  Verified on the slice with the two actors *spawned* at the guide's own
--     points: the chain still does not complete, for two controller reasons that this file
--     therefore does not try to fix (see NOT HERE) -
--
--   Bot 'Levelbot' step 84/382 (kill) quest 0 npc 43257: no coordinate
--   Bot 'Levelbot' step 84 (kill) quest 0: no creature 43257 within 120 yd for quest 26812; walking to the guide point
--   Bot 'Levelbot' step 84 (kill) timed out after 240000 ms, skipping     # the approach to a spawn 1 400 yd away spends the whole KillTimeout
--   Bot 'Levelbot' step 85/382 (objective) quest 26812 npc 0: guide point (-12219, -1466) is 288 yd away
--   Bot 'Levelbot' step 85 (objective) quest 26812: objective hint reached, nothing left to credit   # standing on her spawn; an objective step does not hunt
--   Bot 'Levelbot' retrying quest 26812 objectives (step 85, objective, attempt 1)   # the rewind cannot target step 84: its `quest_id` is NULL
--   ... (3 attempts) ...
--   Bot 'Levelbot' giving up on quest 26812 after 3 rewind(s) with no objective progress (objective total 0): the ledger row is 'objective_no_credit'; moving past its steps
--
--   * the ender.  creature_questender has Maywiki 44084 for 26808, 26809 and 26814 and
--     *nothing* for 26810, 26811, 26812 and 26813, so those four have no NPC to be handed in
--     at (the route's `turnin 26810/26811/26812/26813` rows all have coord NULL and carry the
--     quest's own title as `npc_name` - the compiler could not resolve an ender either).
--     [INFERENCE] Maywiki is their ender: he is the ender of both neighbours in the chain
--     (26809 and 26814), he is the starter of 26810, and warcraft.wiki.gg/wiki/Through_the_Troll_Hole
--     says "If you become lost or need to return to Zul'Gurub, speak with Maywiki at the
--     Explorers' League Digsite".  Verified: with the relation in place the bot's own
--     `turnin` of 26810 and 26811 completes (item84-evidence.log).
--
-- WHAT THIS FILE ADDS, AND WHY IN THIS SHAPE.  The item-99 precedent (Kurzen Cage,
-- local_sql_fixes/world/2026_09_27_01_*.sql) plus the item-121 spawn shape
-- (2026_09_26_07_*.sql): the object the chain's own route names, at the points the route
-- names, crediting the chain's placeholder objectives on use - one use credits whichever of
-- them is active, exactly like the cage's one use credits its three prisoners.
--
--   1. three spawns of 204386 "Zanzil's Portal" (guids 397150-397152): the two points the
--      guide's own click lines name, plus 26814's objective point (where no object exists and
--      no actor can be killed - see NOT HERE).  Ground height measured from the worldserver
--      itself (`.bots teleport <bot> <x> <y>` -> ResolveGroundHeight):
--        26811 (61.2,44.3 Cape frame)         -> (-13682.3,-306.5,  z 8.0)
--        26813 (77.9,44.4 Northern frame)      -> (-12230.3,-1450.2, z 131.0)
--        26814 objective (84.1,36.9 Northern) -> (-12025.3,-1704.4, z 39.3)
--   2. `AIName = 'SmartGameObjectAI'` on 204386 plus five smart_scripts rows on the
--      gameobject: SMART_EVENT_GOSSIP_HELLO (64) filter 1, SMART_ACTION_CALL_KILLEDMONSTER
--      (33) on SMART_TARGET_ACTION_INVOKER (7) crediting 43245, 43253, 43257, 43321, 43323.
--      Event 64 filter 1 is the hook `GameObject::Use(player)` raises for *every* gameobject
--      type (GameObject.cpp:2620ff calls `AI()->OnGossipHello(playerUser)` before the type
--      switch), which is what the bot's `go->Use(bot)` runs - the path the cage file documents.
--      SmartAI is per *entry*, so all three spawns carry all five actions; crediting an entry
--      only moves an *active* quest's objective, which is what makes one object deliver the
--      whole chain wherever the bot meets it.
--   3. the four missing ender relations, at Maywiki (see [INFERENCE] above).
--
--   [SUBSTITUTE] 43245/43257/43323 are the quests' real actors, not credit placeholders, so
--   "the object's use credits them" is not the retail mechanic for 26810/26812/26814 (a player
--   kills them where they stand).  It is the object-credit shape the controller can execute on
--   *this* route, and it is one uniform rule for all five rows.  See NOT HERE for the faithful
--   alternative and what it still needs.
--
-- PROVING QUERIES (the ones that settle each row; all were run against the live DB and the
-- slice, identical results):
--
--   -- the five rows and their details
--   SELECT quest_id, occurrences, decision, LEFT(detail,120) FROM bot_problematic_quests
--    WHERE reason='prereq_missing' AND fixed=0
--      AND guide_key LIKE '%The Cape of Stranglethorn%' ORDER BY quest_id;
--
--   -- 1. the dead objective (item 112's query 1): all-zero => nothing can credit it
--   SELECT qo.ID, qo.ObjectID,
--          (SELECT COUNT(*) FROM creature c WHERE c.id=qo.ObjectID)                     AS spawns,
--          (SELECT COUNT(*) FROM creature_template ct WHERE ct.KillCredit1=qo.ObjectID
--                 OR ct.KillCredit2=qo.ObjectID)                                       AS killcredit,
--          (SELECT COUNT(*) FROM smart_scripts ss WHERE ss.action_type IN (12,33)
--                 AND ss.action_param1=qo.ObjectID)                                    AS scripted,
--          (SELECT COUNT(*) FROM event_scripts es WHERE es.command IN (8,10)
--                 AND es.datalong=qo.ObjectID)                                         AS event_script,
--          (SELECT COUNT(*) FROM creature_summon_groups csg WHERE csg.entry=qo.ObjectID) AS summon_group
--     FROM quest_objectives qo
--    WHERE qo.QuestID IN (26809,26810,26811,26812,26813,26814) AND qo.Type=0;
--   -- live 2026-09-28: 43252/43245/43253/43257/43321/43323 all 0/0/0/0/0
--
--   -- 2. the object the guide's own click line names has no spawn
--   SELECT g.id, (SELECT COUNT(*) FROM gameobject g2 WHERE g2.id=g.id) FROM gameobject_template g
--    WHERE g.id IN (204361,204386);
--   -- live 2026-09-28: 204361 -> 1 (guid 201131), 204386 -> 0
--
--   -- 3. the route's own steps for the chain (a NULL coordinate on a turnin is an ender the
--   --    compiler could not resolve; a NULL quest_id on a kill row is why the rewind misses it)
--   SELECT id, step_order, action, quest_id, gameobject_id, npc_id, coord_map, x, y
--     FROM bot_guide_step
--    WHERE guide='Leveling Guides\\Classic (1-70)\\Eastern Kingdoms\\The Cape of Stranglethorn (10-70)'
--      AND (quest_id BETWEEN 26808 AND 26814 OR gameobject_id IN (204361,204386) OR npc_id IN (43257,43323))
--    ORDER BY step_order, id;
--
--   -- 4. the missing relations
--   SELECT 'starter' k, quest, id FROM creature_queststarter WHERE quest BETWEEN 26808 AND 26814
--    UNION ALL SELECT 'ender', quest, id FROM creature_questender WHERE quest BETWEEN 26808 AND 26814;
--   -- live 2026-09-28: starters 26808/26809/26810/26812/26814, enders 26808/26809/26814 only
--
--   -- 5. after applying this file: the three spawns, the five credit rows, the four enders
--   SELECT (SELECT COUNT(*) FROM gameobject WHERE id=204386) portals,
--          (SELECT COUNT(*) FROM smart_scripts WHERE entryorguid=204386 AND source_type=1) credits,
--          (SELECT COUNT(*) FROM creature_questender WHERE quest BETWEEN 26810 AND 26813) enders,
--          (SELECT AIName FROM gameobject_template WHERE entry=204386) ainame;
--
-- NOT HERE:
--   * no spawn for 43245 / 43257 / 43323 (the actors).  Two reasons: spawning 43245 would
--     disable the object path for 26810 (`GetSpawnlessMonsterObjectives` is empty once the
--     entry has a spawn), and the two actors the route *does* hunt cannot be reached by it -
--     step 84/93 (`kill 43257` / `kill 43323`, both `quest_id` NULL and `coord` NULL) spend the
--     whole 240 s KillTimeout walking to the spawn, are skipped, and the only rewind target
--     left is the sibling `objective` step, which does not hunt.  Making the actors killable
--     needs the controller half (the rewind must consider the quest's own kill/mob steps that
--     carry no quest id - the same "Zygor puts the quest id on the sibling line" rule
--     `SkipSatisfiedSteps` already applies), which is a C++ change and out of this item's
--     data-only scope.
--   * no new guide line (`kill 43245`, `use 60374`): the compiled route is data produced by
--     tools/guide-compiler, and re-importing a zone to add one line is out of scope.  If the
--     parent prefers the retail shape, that line + the 43245 spawn + the rewind fix above is
--     the change, and the portal's 43245 action should then go.
--   * nothing about 26809 - it needs no data change (its credit is in the route already).
--
-- All statements are idempotent: every DELETE removes exactly what the INSERT below adds, and
-- the AIName/relations UPDATEs are value idempotent.
-- ---------------------------------------------------------------------------

-- 0. an earlier revision of this file spawned 43257/43323 at those points (guids 397152,
--    397153 of `creature`); they are removed again because a spawned actor disables the
--    object path (`GetSpawnlessMonsterObjectives` is empty once the entry has a spawn) and
--    the route cannot kill them anyway (see NOT HERE).  Idempotent.

DELETE FROM `creature` WHERE `guid` IN (397152, 397153);

-- 1. the object the route's own click lines name, at the points the route names --------------

DELETE FROM `gameobject` WHERE `guid` IN (397150, 397151, 397152);

INSERT INTO `gameobject`
(`guid`, `id`, `map`, `zoneId`, `areaId`, `spawnDifficulties`, `phaseUseFlags`, `PhaseId`, `PhaseGroup`, `terrainSwapMap`,
 `position_x`, `position_y`, `position_z`, `orientation`, `rotation0`, `rotation1`, `rotation2`, `rotation3`,
 `spawntimesecs`, `animprogress`, `state`, `ScriptName`, `StringId`, `VerifiedBuild`) VALUES
-- 26811 "Through the Troll Hole": the point of `click 26811##204386` (route index 80, 61.2,44.3)
(397150, 204386, 0, 0, 0, 0, 0, 0, 0, -1, -13682.3, -306.5, 8.0, 0, 0, 0, 0, 1, 120, 255, 1, '', NULL, 0),
-- 26813 "Plunging Into Zul'Gurub" + 26812's objective point: 26813's own click point is
-- (-12230.3,-1450.2) and 26812's objective (route index 85) is (-12219.4,-1466.6); one spawn
-- at the objective point is 13-20 yd from both (the click step searches 120 yd, the objective
-- step 60 yd), and it is the point the bot is standing on when 26812's step runs
(397151, 204386, 0, 0, 0, 0, 0, 0, 0, -1, -12219.4, -1466.6, 130.6, 0, 0, 0, 0, 1, 120, 255, 1, '', NULL, 0),
-- 26814 "High Priest Venoxis": its objective point (route index 94, 84.1,36.9) - the guide
-- names no object here and the actor cannot be killed on this route (see NOT HERE)
(397152, 204386, 0, 0, 0, 0, 0, 0, 0, -1, -12025.3, -1704.4, 39.3, 0, 0, 0, 0, 1, 120, 255, 1, '', NULL, 0);

-- 2. what using it credits (the Kurzen Cage shape, item 99) ---------------------------------

UPDATE `gameobject_template` SET `AIName` = 'SmartGameObjectAI'
WHERE `entry` = 204386;

DELETE FROM `smart_scripts` WHERE `entryorguid` = 204386 AND `source_type` = 1 AND `id` BETWEEN 0 AND 4;

INSERT INTO `smart_scripts`
(`entryorguid`, `source_type`, `id`, `link`, `Difficulties`, `event_type`, `event_phase_mask`,
 `event_chance`, `event_flags`, `event_param1`, `event_param2`, `event_param3`, `event_param4`, `event_param5`,
 `action_type`, `action_param1`, `action_param2`, `action_param3`, `target_type`, `comment`) VALUES
(204386, 1, 0, 0, '', 64, 0, 100, 0, 1, 0, 0, 0, 0, 33, 43245, 0, 0, 7, 'Zanzil''s Portal - On use - credit Zanzil the Outcast (quest 26810 objective 265759)'),
(204386, 1, 1, 0, '', 64, 0, 100, 0, 1, 0, 0, 0, 0, 33, 43253, 0, 0, 7, 'Zanzil''s Portal - On use - credit Troll Hole Credit (quest 26811 objective 254283)'),
(204386, 1, 2, 0, '', 64, 0, 100, 0, 1, 0, 0, 0, 0, 33, 43257, 0, 0, 7, 'Zanzil''s Portal - On use - credit High Priestess Jeklik (quest 26812 objective 267606)'),
(204386, 1, 3, 0, '', 64, 0, 100, 0, 1, 0, 0, 0, 0, 33, 43321, 0, 0, 7, 'Zanzil''s Portal - On use - credit Plunging into ZG Credit (quest 26813 objective 265261)'),
(204386, 1, 4, 0, '', 64, 0, 100, 0, 1, 0, 0, 0, 0, 33, 43323, 0, 0, 7, 'Zanzil''s Portal - On use - credit High Priest Venoxis (quest 26814 objective 267293)');

-- 3. the four missing enders (26810-26813 -> Maywiki 44084; see [INFERENCE] above) -----------

DELETE FROM `creature_questender` WHERE `id` = 44084 AND `quest` IN (26810, 26811, 26812, 26813);

INSERT INTO `creature_questender` (`id`, `quest`) VALUES
(44084, 26810),
(44084, 26811),
(44084, 26812),
(44084, 26813);
