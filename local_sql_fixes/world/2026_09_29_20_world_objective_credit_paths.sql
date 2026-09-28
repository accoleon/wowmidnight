-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_20_world_objective_credit_paths.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent (each DELETE removes exactly what its INSERT adds).
--
-- Roadmap: the live ledger's `objective_no_credit` bucket (111 open rows / 264 hits at
-- 2026-09-28 06:34; 18 rows seen in the previous 3 h). This file carries the *world
-- data* half of the two shapes that bucket is made of, and the spawn gap behind a
-- third:
--
--   A. a spawn-less MONSTER objective credited by a *click on the object the guide
--      sends the bot to* (roadmap item 99's `CreditGameObjectDeliveredObjective`);
--      here for quests 27693 and 28202.
--   B. a MONSTER objective whose creature the world simply never places, while the
--      client's own quest POI names the spots (quests 27795 / 27843 / 27849, the
--      Swamp of Sorrows "Stonard" kill objectives).
--   C. an ender the client's own POI places, and the world never spawned (48109 for
--      quest 28202, and the gameobject ender of 27693).
--
-- The controller half (slice objcredit2, BotQuestMgr.cpp) is what makes A reachable
-- and B walk: a quest whose `creature_queststarter` entry has no spawn anywhere now
-- falls through to its gameobject source instead of walking at a creature that cannot
-- exist, and a `kill` step whose entry is not within the 120 yd search radius - while
-- the bot already stands on the guide point - walks to the *nearest spawn of that
-- entry* instead of re-issuing the point it is standing on.
--
-- ===========================================================================
-- A1. Quest 27693 "The Warden's Game" (Badlands, Alliance) - 3 open rows / 5 hits
-- ===========================================================================
-- The objective is one MONSTER row, `quest_objectives` 267012 -> creature 46339
-- "Warden's Game Controller" (amount 1). 46339 has **no spawn anywhere**
-- (`SELECT COUNT(*) FROM creature WHERE id = 46339` = 0), no creature_template names
-- it in KillCredit1/KillCredit2, nothing summons it, and it is also the quest's
-- `creature_queststarter` - so the giver the bot walks to does not exist either.
--
-- What *does* exist, at exactly the point the guide's own accept and objective steps
-- carry, is the object the Warden's Game is played at:
--   world.gameobject:        206352 -> entry 206335 "Stone Slab", type 2 (QUESTGIVER),
--                            (-6964.6, -3445.2, 200.6) map 0 - and the guide's steps
--                            ("Badlands 50.26,54.28") resolve to (-6965, -3445).
--   world.gameobject_queststarter: 206335 -> 27693 (and 27885)
--   world.quest_poi/quest_poi_points for 27693: objective 0 at (-6840,-3470),
--                            turn-in (ObjectiveIndex 32) at (-6965,-3445) - the slab's
--                            own spot, as it is for the sibling quests the slab ends
--                            (27883's turn-in at (-6902,-3501), 27885's at (-6965,-3445)).
-- The slab carries a gossip menu (Data3 = 12172) but no script: AIName is '' and no
-- smart_scripts row exists for it, so `GameObject::Use` on it - what the guide's step
-- and a client's click both drive - credits nothing. Reproduced in slice objcredit2
-- (2026-09-28 07:0x):
--   Bot 'Furybot' step 76 (objective) quest 28202: ...      [the same shape, see A2]
--   Bot 'Levelbot' step 123 (accept) quest 27693: giver 46339 not in range
--   (guide point (-6964, -3445) is 39 yd away)
--
-- Fix: the established item-99 shape - `SMART_EVENT_GOSSIP_HELLO` (64) filter 1
-- (OnGossipHello only, i.e. `GameObject::Use`, not the spell-click `OnReportUse`)
-- with `SMART_ACTION_CALL_KILLEDMONSTER` (33) for the placeholder entry and
-- `SMART_TARGET_ACTION_INVOKER` (7), so the *script* grants the credit by entry and
-- the placeholder needs no spawn. Plus the turn-in relation the client's own POI
-- names: the slab ends 27693 as it already ends 27796/27883.
--
-- Deliberately *not* spawned: 46339 itself. It is the credit target, and the
-- controller gates its object path on "the entry has no spawn anywhere"
-- (`BotQuestMgr::GetSpawnlessMonsterObjectives`); a spawn would switch the bot to the
-- kill path, where a friendly controller bunny can never be killed.

UPDATE `gameobject_template` SET `AIName` = 'SmartGameObjectAI'
WHERE `entry` = 206335;

-- NOT fixed here: the slab's own *spawn* (guid 206352, z = 200.632) is not where a
-- click can reach it. The controller's object path requires the bot to stand within
-- BOT_ARRIVE_RANGE (3 yd) of the guide point and then to satisfy
-- `GameObject::IsWithinDistInMap`, and in the slice's verification run the seeded bot
-- ended at (-6964.64, -3445.39, **228.05**) - 22 yd above the object, because the
-- resolved point's terrain sample is 205.956 while the bot's own ground there is 228.05
-- - so it paced ("walking to gameobject 'Stone Slab' (entry 206335) for quest 27693
-- (30 yd away)" / 32 / 33 / 34 / 32 / 30, never in range) and the credit was NOT
-- observed. The script below is in place, the *accept* now works (the unspawned-giver
-- fallback above), and the ender relation is added; what is still open is where the
-- object and the bot actually are - one spawn-height / guide-point-sample question,
-- deliberately left unfixed rather than guessed (a z of 205.956 written from the first
-- run's bot position made it no better: 30..34 yd instead of 35..39).

DELETE FROM `smart_scripts` WHERE `entryorguid` = 206335 AND `source_type` = 1 AND `id` BETWEEN 0 AND 0;

INSERT INTO `smart_scripts`
(`entryorguid`, `source_type`, `id`, `link`, `Difficulties`, `event_type`, `event_phase_mask`,
 `event_chance`, `event_flags`, `event_param1`, `event_param2`, `event_param3`, `event_param4`, `event_param5`,
 `action_type`, `action_param1`, `action_param2`, `action_param3`, `target_type`, `comment`) VALUES
(206335, 1, 0, 0, '', 64, 0, 100, 0, 1, 0, 0, 0, 0, 33, 46339, 0, 0, 7, 'Stone Slab - On use - credit Warden''s Game Controller (quest 27693 objective 267012)');

-- The ender the client's own turn-in POI (-6965,-3445) names; the slab already starts
-- the quest, and ends 27796/27883 of the same series.
DELETE FROM `gameobject_questender` WHERE `id` = 206335 AND `quest` = 27693;

INSERT INTO `gameobject_questender` (`id`, `quest`, `VerifiedBuild`) VALUES
(206335, 27693, 0);

-- ===========================================================================
-- A2. Quest 28202 "A Perfect Costume" (Burning Steppes, Alliance) - 1 row / 1 hit
-- ===========================================================================
-- Objective: one MONSTER row 254016 -> creature 47910 "Costume Credit" (amount 1).
-- 47910 has no spawn anywhere and no KillCredit mapping, so nothing can be killed for
-- it; the client's own credit spell does not exist either (`SpellEffect` has no
-- EffectMiscValue1 = 47910 on a KILL_CREDIT effect).
--
-- The guide's objective step ("Burning Steppes 45.45,46.35" -> (-7958.8,-1897.2))
-- stands 4.4 yd from the object the costume is made at:
--   world.gameobject:             212040 -> entry 206947 "Tailor's Table", type 2
--                                 (QUESTGIVER, gossipID 12371) at (-7957.1,-1901.3,131.8) map 0
--   world.creature:               48001 "Thelaron Direneedle" (the quest's starter) at 0.1 yd
--   world.quest_poi_points 28202: giver (-7952,-1927), objective 0 (-7957,-1901),
--                                 turn-in (-7959,-1897)
-- The table has no script (AIName ''), so using it credited nothing. Reproduced
-- verbatim in slice objcredit2 on 2026-09-28 07:03:49:
--   Bot 'Furybot' step 76 (objective) quest 28202: no gossip NPC with a priced option within 60 yd of the objective point for quest 28202
--   Bot 'Furybot' step 76 (objective) quest 28202: no scripted gameobject within 60 yd of the objective point for quest 28202 (its MONSTER objective has no spawn, so the interaction the guide names is missing from this data)
--   Bot 'Furybot' step 76 (objective) quest 28202: objective hint reached, nothing left to credit
--   Bot 'Furybot' step 81 (turnin) quest 28202: objectives still pending (objective total 0)
--   Known quest defect hit again (quest 28202, reason objective_no_credit, race 1, class 1): objective total 0 at the give-up after 3 rewind(s); objective 254016 (creature 47910) ...
--
-- Fix: the same SmartAI shape as A1.

UPDATE `gameobject_template` SET `AIName` = 'SmartGameObjectAI'
WHERE `entry` = 206947;

DELETE FROM `smart_scripts` WHERE `entryorguid` = 206947 AND `source_type` = 1 AND `id` BETWEEN 0 AND 0;

INSERT INTO `smart_scripts`
(`entryorguid`, `source_type`, `id`, `link`, `Difficulties`, `event_type`, `event_phase_mask`,
 `event_chance`, `event_flags`, `event_param1`, `event_param2`, `event_param3`, `event_param4`, `event_param5`,
 `action_type`, `action_param1`, `action_param2`, `action_param3`, `target_type`, `comment`) VALUES
(206947, 1, 0, 0, '', 64, 0, 100, 0, 1, 0, 0, 0, 0, 33, 47910, 0, 0, 7, 'Tailor''s Table - On use - credit Costume Credit (quest 28202 objective 254016)');

-- ===========================================================================
-- C. John J. Keeshan (48109), the ender of 28202 (and 28203/28204/28205)
-- ===========================================================================
-- `creature_questender` 48109 -> 28202/28203/28204/28205 and
-- `creature_queststarter` 48109 -> 28239/28254/28265, but the world spawns 48109
-- **nowhere** (`SELECT COUNT(*) FROM creature WHERE id = 48109` = 0): the reward of
-- 28202 can never be handed in, and the quests he gives have no giver (the live
-- ledger already carries `quest_declined` rows for 28239 — "cannot take the quest",
-- seen again on 2026-09-28 07:03 in the same run).
--
-- The spot is the client's own: `quest_poi_points` for 28239 (the quest *he* gives)
-- puts its ObjectiveIndex -1 (the giver) marker at (-8072,-1893), 0.3 yd from
-- Quartermaster Kaoshin (48085, the questgiver hub of the same Blackrock camp;
-- world.creature guid of 48085: (-8072.18, -1893.20, 132.762) map 0). 115 yd from the
-- Tailor's Table, i.e. well inside the controller's ender search (`BOT_NPC_SEARCH_RANGE`
-- = 400 yd), so the turn-in walk of 28202 reaches him.

DELETE FROM `creature`
WHERE `guid` = 397219;

INSERT INTO `creature`
(`guid`, `id`, `map`, `zoneId`, `areaId`, `spawnDifficulties`, `phaseUseFlags`, `PhaseId`, `PhaseGroup`, `terrainSwapMap`,
 `modelid`, `equipment_id`, `position_x`, `position_y`, `position_z`, `orientation`, `spawntimesecs`, `wander_distance`,
 `currentwaypoint`, `curHealthPct`, `MovementType`, `npcflag`, `unit_flags`, `ScriptName`, `StringId`, `VerifiedBuild`) VALUES
(397219, 48109, 0, 0, 0, '0', 0, 0, 0, -1, 0, 0, -8072.18, -1893.20, 132.762, 0, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0);

-- ===========================================================================
-- B. The Stonard kill objectives: 27795 "Tides of Darkness" (2 rows / 6 hits),
--    27843 "Reinforcements Denied" (1 row / 4 hits), 27849 "Assault on Stonard"
--    (2 rows / 4 hits) - Swamp of Sorrows, Alliance, all three accepted and held
--    INCOMPLETE by the live fleet.
-- ===========================================================================
-- Each objective is a MONSTER row naming a creature the world never places:
--   27795 -> 266917,      creature 46765 "Stonard Ogre"      amount 6
--   27843 -> 267562,      creature 46770 "Stonard Warlock"     amount 3
--   27849 -> 266963,      creature 46870 "Stonard Defender"    amount 6
-- For all three: `SELECT COUNT(*) FROM creature WHERE id IN (46765,46770,46870)` = 0,
-- no creature_template names them in KillCredit1/KillCredit2, no `creature_summon_groups`
-- row and no smart_scripts summons them - while the *rest* of the garrison is spawned
-- (46166 "Stonard Warrior" 28 spawns, 46748/46749, 46189) and every one of the three
-- carries a complete combat SmartAI (46765 casts 4955, 46770 casts 11939/9613/11980,
-- 46870 casts 15496/79878), i.e. the AI is there and only the spawns are lost.
--
-- The guide's own `kill` steps ("kill 6 Stonard Ogre |q 27795/1 |goto Swamp of Sorrows/0
-- 56.6,48" etc.) and the client's `quest_poi_points` agree on where they belong: the
-- objective markers of the three quests are 7 / 3 / 9 points inside and around Stonard,
-- reproduced below as the spawns (the only edit is the Z, which the POI does not carry:
-- it is sampled from the nearest existing *land* spawn within 150 yd, so no NPC lands in
-- the lake the shoreline markers touch).
--
-- Reproduced in slice objcredit2 on 2026-09-28 (Trailbot seeded onto the block):
--   Bot 'Trailbot' accepted quest 27795 / 27843 / 27845
--   Bot 'Trailbot' step 164 (kill) quest 27843 npc 46770: guide point (-10338, -3500) is 0 yd away
--   Bot 'Trailbot' step 164 (kill) quest 27843: no creature 46770 within 120 yd for quest 27843; walking to the guide point
--   (and the same stall at 165 for 27795 — every Ogre spot is 47..144 yd from the point, so
--    the 120 yd search could never see more than four of the seven)
-- The controller half (see the header) is what makes the hunt walk to the rest.

DELETE FROM `creature` WHERE `guid` BETWEEN 397200 AND 397218;

INSERT INTO `creature`
(`guid`, `id`, `map`, `zoneId`, `areaId`, `spawnDifficulties`, `phaseUseFlags`, `PhaseId`, `PhaseGroup`, `terrainSwapMap`,
 `modelid`, `equipment_id`, `position_x`, `position_y`, `position_z`, `orientation`, `spawntimesecs`, `wander_distance`,
 `currentwaypoint`, `curHealthPct`, `MovementType`, `npcflag`, `unit_flags`, `ScriptName`, `StringId`, `VerifiedBuild`) VALUES
-- 27795 "Tides of Darkness": 46765 "Stonard Ogre" x6 (client POI points of the objective)
(397200, 46765, 0, 0, 0, '0', 0, 0, 0, -1, 0, 0, -10348.0, -3582.0,  20.40, 0, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
(397201, 46765, 0, 0, 0, '0', 0, 0, 0, -1, 0, 0, -10381.0, -3482.0,  19.76, 0, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
(397202, 46765, 0, 0, 0, '0', 0, 0, 0, -1, 0, 0, -10347.0, -3430.0,  17.66, 0, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
(397203, 46765, 0, 0, 0, '0', 0, 0, 0, -1, 0, 0, -10316.0, -3383.0,  17.66, 0, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
(397204, 46765, 0, 0, 0, '0', 0, 0, 0, -1, 0, 0, -10387.0, -3607.0,  22.08, 0, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
(397205, 46765, 0, 0, 0, '0', 0, 0, 0, -1, 0, 0, -10200.0, -3460.0,  23.03, 0, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
(397206, 46765, 0, 0, 0, '0', 0, 0, 0, -1, 0, 0, -10216.0, -3430.0,  27.50, 0, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
-- 27843 "Reinforcements Denied": 46770 "Stonard Warlock" x3
(397207, 46770, 0, 0, 0, '0', 0, 0, 0, -1, 0, 0, -10360.0, -3513.0,  23.48, 0, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
(397208, 46770, 0, 0, 0, '0', 0, 0, 0, -1, 0, 0, -10409.0, -3479.0,  19.76, 0, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
(397209, 46770, 0, 0, 0, '0', 0, 0, 0, -1, 0, 0, -10328.0, -3460.0,  26.35, 0, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
-- 27849 "Assault on Stonard": 46870 "Stonard Defender" x6
(397210, 46870, 0, 0, 0, '0', 0, 0, 0, -1, 0, 0, -10383.0, -3317.0,  22.24, 0, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
(397211, 46870, 0, 0, 0, '0', 0, 0, 0, -1, 0, 0, -10392.0, -3280.0,  21.93, 0, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
(397212, 46870, 0, 0, 0, '0', 0, 0, 0, -1, 0, 0, -10415.0, -3243.0,  20.26, 0, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
(397213, 46870, 0, 0, 0, '0', 0, 0, 0, -1, 0, 0, -10469.0, -3232.0,  21.37, 0, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
(397214, 46870, 0, 0, 0, '0', 0, 0, 0, -1, 0, 0, -10484.0, -3233.0,  27.67, 0, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
(397215, 46870, 0, 0, 0, '0', 0, 0, 0, -1, 0, 0, -10494.0, -3332.0,  20.89, 0, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
(397216, 46870, 0, 0, 0, '0', 0, 0, 0, -1, 0, 0, -10504.0, -3311.0,  20.94, 0, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
(397217, 46870, 0, 0, 0, '0', 0, 0, 0, -1, 0, 0, -10506.0, -3292.0,  20.94, 0, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
(397218, 46870, 0, 0, 0, '0', 0, 0, 0, -1, 0, 0, -10507.0, -3273.0,  27.93, 0, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0);
