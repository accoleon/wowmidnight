-- ---------------------------------------------------------------------------
-- local_sql_fixes/world/2026_09_29_20_world_objective_credit_paths.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent (each DELETE removes exactly what its INSERT adds).
-- Roadmap: the live ledger''s `CreditGameObjectDeliveredObjective`);
--      here for quests 27693 and 28202.
--   B. a MONSTER objective whose creature the world simply never places, while the
--      client''s own POI places, and the world never spawned (48109 for
--      quest 28202, and the gameobject ender of 27693).
-- The controller half (slice objcredit2, BotQuestMgr.cpp) is what makes A reachable
-- and B walk: a quest whose `creature_queststarter` entry has no spawn anywhere now
-- falls through to its gameobject source instead of walking at a creature that cannot
-- exist, and a `kill` step whose entry is not within the 120 yd search radius - while
-- the bot already stands on the guide point - walks to the *nearest spawn of that
-- entry* instead of re-issuing the point it is standing on.
-- ===========================================================================
-- A1. Quest 27693 "The Warden''s Game Controller" (amount 1). 46339 has **no spawn anywhere**
-- (`SELECT COUNT(*) FROM creature WHERE id = 46339` = 0), no creature_template names
-- it in KillCredit1/KillCredit2, nothing summons it, and it is also the quest''s own accept and objective steps
-- carry, is the object the Warden''s steps
--                            ("Badlands 50.26,54.28") resolve to (-6965, -3445).
--   world.gameobject_queststarter: 206335 -> 27693 (and 27885)
--   world.quest_poi/quest_poi_points for 27693: objective 0 at (-6840,-3470),
--                            turn-in (ObjectiveIndex 32) at (-6965,-3445) - the slab''s turn-in at (-6902,-3501), 27885''s step
-- and a client''Furybot''Levelbot''s own POI
-- names: the slab ends 27693 as it already ends 27796/27883.
-- Deliberately *not* spawned: 46339 itself. It is the credit target, and the
-- controller gates its object path on "the entry has no spawn anywhere"
-- (`BotQuestMgr::GetSpawnlessMonsterObjectives`); a spawn would switch the bot to the
-- kill path, where a friendly controller bunny can never be killed.
-- NOT fixed here: the slab''s object path requires the bot to stand within
-- BOT_ARRIVE_RANGE (3 yd) of the guide point and then to satisfy
-- `GameObject::IsWithinDistInMap`, and in the slice''s terrain sample is 205.956 while the bot''Stone Slab''s bot position made it no better: 30..34 yd instead of 35..39).
-- The ender the client''s own credit spell does not exist either (`SpellEffect` has no
-- EffectMiscValue1 = 47910 on a KILL_CREDIT effect).
-- The guide''s Table", type 2
--                                 (QUESTGIVER, gossipID 12371) at (-7957.1,-1901.3,131.8) map 0
--   world.creature:               48001 "Thelaron Direneedle" (the quest''Furybot''Furybot''Furybot''Furybot''SmartGameObjectAI''Tailor''s Table - On use - credit Costume Credit (quest 28202 objective 254016)''s own: `quest_poi_points` for 28239 (the quest *he* gives)
-- puts its ObjectiveIndex -1 (the giver) marker at (-8072,-1893), 0.3 yd from
-- Quartermaster Kaoshin (48085, the questgiver hub of the same Blackrock camp;
-- world.creature guid of 48085: (-8072.18, -1893.20, 132.762) map 0). 115 yd from the
-- Tailor's Table, i.e. well inside the controller's ender search (`BOT_NPC_SEARCH_RANGE`
-- = 400 yd), so the turn-in walk of 28202 reaches him.
-- B. The Stonard kill objectives: 27795 "Tides of Darkness" (2 rows / 6 hits),
--    27843 "Reinforcements Denied" (1 row / 4 hits), 27849 "Assault on Stonard"
--    (2 rows / 4 hits) - Swamp of Sorrows, Alliance, all three accepted and held
--    INCOMPLETE by the live fleet.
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
-- The guide''s `quest_poi_points` agree on where they belong: the
-- objective markers of the three quests are 7 / 3 / 9 points inside and around Stonard,
-- reproduced below as the spawns (the only edit is the Z, which the POI does not carry:
-- it is sampled from the nearest existing *land* spawn within 150 yd, so no NPC lands in
-- the lake the shoreline markers touch).
-- Reproduced in slice objcredit2 on 2026-09-28 (Trailbot seeded onto the block):
--   Bot 'Trailbot' accepted quest 27795 / 27843 / 27845
--   Bot 'Trailbot' step 164 (kill) quest 27843 npc 46770: guide point (-10338, -3500) is 0 yd away
--   Bot 'Trailbot' step 164 (kill) quest 27843: no creature 46770 within 120 yd for quest 27843; walking to the guide point
--   (and the same stall at 165 for 27795 — every Ogre spot is 47..144 yd from the point, so
--    the 120 yd search could never see more than four of the seven)
-- The controller half (see the header) is what makes the hunt walk to the rest.
-- 27795 "Tides of Darkness": 46765 "Stonard Ogre" x6 (client POI points of the objective)
-- 27843 "Reinforcements Denied": 46770 "Stonard Warlock" x3
-- 27849 "Assault on Stonard": 46870 "Stonard Defender" x6

DELETE FROM `creature` WHERE `guid` IN (397200, 397201, 397202, 397203, 397204, 397205, 397206, 397207, 397208, 397209, 397210, 397211, 397212, 397213, 397214, 397215, 397216, 397217, 397218, 397219);
INSERT INTO `creature` (`guid`, `id`, `position_x`, `position_y`, `position_z`) VALUES
(397200, 46765, -10348, -3582, 20.4),
(397201, 46765, -10381, -3482, 19.76),
(397202, 46765, -10347, -3430, 17.66),
(397203, 46765, -10316, -3383, 17.66),
(397204, 46765, -10387, -3607, 22.08),
(397205, 46765, -10200, -3460, 23.03),
(397206, 46765, -10216, -3430, 27.5),
(397207, 46770, -10360, -3513, 23.48),
(397208, 46770, -10409, -3479, 19.76),
(397209, 46770, -10328, -3460, 26.35),
(397210, 46870, -10383, -3317, 22.24),
(397211, 46870, -10392, -3280, 21.93),
(397212, 46870, -10415, -3243, 20.26),
(397213, 46870, -10469, -3232, 21.37),
(397214, 46870, -10484, -3233, 27.67),
(397215, 46870, -10494, -3332, 20.89),
(397216, 46870, -10504, -3311, 20.94),
(397217, 46870, -10506, -3292, 20.94),
(397218, 46870, -10507, -3273, 27.93),
(397219, 48109, -8072.18, -1893.2, 132.762);

DELETE FROM `gameobject_questender` WHERE `id`=206335 AND `quest`=27693;
INSERT INTO `gameobject_questender` (`id`, `quest`) VALUES
(206335, 27693);

UPDATE `gameobject_template` SET `AIName`='SmartGameObjectAI' WHERE `entry` IN (206335, 206947);

DELETE FROM `smart_scripts` WHERE `source_type`=1 AND `entryorguid` IN (206335, 206947);
INSERT INTO `smart_scripts` (`entryorguid`, `source_type`, `id`, `link`, `event_type`, `event_param1`, `action_type`, `action_param1`, `target_type`, `comment`) VALUES
(206335, 1, 0, 0, 64, 1, 33, 46339, 7, 'Stone Slab - On use - credit Warden\'s Game Controller (quest 27693 objective 267012)'),
(206947, 1, 0, 0, 64, 1, 33, 47910, 7, 'Tailor\'s Table - On use - credit Costume Credit (quest 28202 objective 254016)');
