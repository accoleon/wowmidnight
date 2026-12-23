-- ---------------------------------------------------------------------------
-- Northern Stranglethorn: the four quest givers the guide walks to exist in
-- `creature_template` (npcflag 2, a `creature_queststarter` relation and a
-- `creature_questender` relation where applicable) but have NO row in
-- `world.creature`, so they can never be found and the chain heads they open
-- can never be accepted. Every successor behind them is a live
-- `characters.bot_problematic_quests` row of reason `prereq_missing` that no
-- bot-side change can clear - the prerequisite is not "not yet rewarded", it
-- cannot be *taken* at all:
--   head        successors (live prereq_missing rows)               hits in the live run
--   26729       26730, 26731                                        102
--   26742       26743                                               51
--   26745       26746, 26747                                        92
--   26749       26772, 26773, 26774, 26775, 26776                    145
--   (plus 26723, whose giver 43861 has the same gap: 26722/26724/26725/
--    26753/26754, 85 hits)
--   -- the counts are the ones the triage read on 2026-09-26 with
--      `last_seen > NOW() - INTERVAL 3 HOUR`, the live *process* run being a subset.
-- Evidence, one line per role - all measured on the live world DB [L] and the
-- guide the bots compile their routes from [G]
-- (client/_retail_/Interface/AddOns/ZygorGuidesViewer/Guides-Retail/...):
--   [L] world.creature_queststarter:  43885 -> 26729, 43885 -> 26730,
--                                     43886 -> 26742, 42736 -> 26745,
--                                     43884 -> 26746, 43884 -> 26749
--   [L] world.creature_template:      43884 Osborn Obnoticus / 43885 Emerine
--                                     Junis / 43886 Berrin Burnquill / 42736
--                                     Lashtail Hatchling, all npcflag 2
--   [L] world.creature:               SELECT COUNT(*) FROM creature WHERE id IN
--                                     (43884, 43885, 43886, 42736) -> 0 rows (no map)
--   [L] world.quest_poi -1 blob       (the giver''Botwarrior''Morlune''s own working NPCs in the same
-- guid block (336818 `id` 469 Lieutenant Doren and 336820 `id` 739 Brother
-- Nimetz stand within 20 yd of three of these points and are the givers of
-- quests the bots already complete): spawntimesecs 120, PhaseId 0,
-- wander_distance 0, MovementType 0, npcflag/unit_flags NULL (inherit the
-- template''s and 26746''s giver 43861 (same "no spawn" gap, Duskwood guide): the same
--     one-line fix, added here too - `creature_queststarter` 43861 -> 26723 and
--     26724, `quest_poi` 26723 -1 blob (-10762,337,38), live log "Bot
--     'Jeremiah' step 172 (accept) quest 26723: giver 43861 not in range (guide
--     point (-10762, 336) is 0 yd away)".
-- All statements are idempotent: the DELETE removes exactly the guids the
-- INSERT adds, so re-applying the file (or editing it) is safe.
-- 26729/26730 "Water Elementals" / "You Can Take the Murloc Out of the Ocean...": Emerine Junis
-- 26742/26743 "Bloodscalp Insight" / "Sacred to the Bloodscalp": Berrin Burnquill
-- 26746/26749 "A Nose for This Sort of Thing" / "Priestess Thaalia": Osborn Obnoticus
-- 26745 "Favored Skull": Lashtail Hatchling (shares the point with 43884, see the header)
-- 26723/26724 "The Fate of Morbent Fel" / "The Lurking Lich": Sven Yorgen 43861 (Duskwood)

DELETE FROM `creature` WHERE `guid` IN (397130, 397131, 397132, 397133, 397134);
INSERT INTO `creature` (`guid`, `id`, `equipment_id`, `position_x`, `position_y`, `position_z`, `orientation`) VALUES
(397130, 43885, 1, -11299, -211, 76, 2.77507),
(397131, 43886, 1, -11345, -223, 76, 2.77507),
(397132, 43884, 1, -11305, -189, 76, 2.77507),
(397133, 42736, 1, -11305, -189, 76, 2.77507),
(397134, 43861, 0, -10762, 337, 38, 2.77507);
