-- local_sql_fixes/world/2026_09_29_20_world_objective_credit_paths.sql
-- Applied by the worldserver auto-updater at boot (filename + hash tracked);
-- every statement is idempotent (each DELETE removes exactly what its INSERT adds).
-- A. a spawn-less MONSTER objective credited by a *click on the object the guide
-- sends the bot to*;
-- here for quests 27693 and 28202.
-- B. a MONSTER objective whose creature the world simply never places, while the
-- client's own quest POI names the spots (quests 27795 / 27843 / 27849, the
-- Swamp of Sorrows "Stonard" kill objectives).
-- C. an ender the client's own POI places, and the world never spawned (48109 for
-- quest 28202, and the gameobject ender of 27693).
-- The controller half (slice objcredit2, BotQuestMgr.cpp) is what makes A reachable
-- and B walk: a quest whose `creature_queststarter` entry has no spawn anywhere now
-- falls through to its gameobject source instead of walking at a creature that cannot
-- exist, and a `kill` step whose entry is not within the 120 yd search radius - while
-- the bot already stands on the guide point - walks to the *nearest spawn of that
-- entry* instead of re-issuing the point it is standing on.
-- A1. Quest 27693 "The Warden's Game" (Badlands, Alliance) - 3 open rows / 5 hits
-- The objective is one MONSTER row, `quest_objectives` 267012 -> creature 46339
-- "Warden's Game Controller" (amount 1). 46339 has **no spawn anywhere**
-- (`SELECT COUNT(*) FROM creature WHERE id = 46339` = 0), no creature_template names
-- it in KillCredit1/KillCredit2, nothing summons it, and it is also the quest's
-- `creature_queststarter` - so the giver the bot walks to does not exist either.
-- What *does* exist, at exactly the point the guide's own accept and objective steps
-- carry, is the object the Warden's Game is played at:
-- world.gameobject: 206352 -> entry 206335 "Stone Slab", type 2 (QUESTGIVER),
-- (-6964.6, -3445.2, 200.6) map 0 - and the guide's steps
-- ("Badlands 50.26,54.28") resolve to (-6965, -3445).
-- world.gameobject_queststarter: 206335 -> 27693 (and 27885)
-- world.quest_poi/quest_poi_points for 27693: objective 0 at (-6840,-3470),
-- turn-in (ObjectiveIndex 32) at (-6965,-3445) - the slab's
-- own spot, as it is for the sibling quests the slab ends
-- (27883's turn-in at (-6902,-3501), 27885's at (-6965,-3445)).
-- The slab carries a gossip menu (Data3 = 12172) but no script: AIName is '' and no
-- smart_scripts row exists for it, so `GameObject::Use` on it - what the guide's step
-- and a client's click both drive - credits nothing. Reproduced in slice objcredit2
--:
-- Bot 'Furybot' step 76 (objective) quest 28202:... [the same shape, see A2]
-- Bot 'Levelbot' step 123 (accept) quest 27693: giver 46339 not in range
-- (guide point (-6964, -3445) is 39 yd away)
-- Deliberately *not* spawned: 46339 itself. It is the credit target, and the
-- controller gates its object path on "the entry has no spawn anywhere"
-- (`BotQuestMgr::GetSpawnlessMonsterObjectives`); a spawn would switch the bot to the
-- kill path, where a friendly controller bunny can never be killed.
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
-- The ender the client's own turn-in POI (-6965,-3445) names; the slab already starts
-- the quest, and ends 27796/27883 of the same series.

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
