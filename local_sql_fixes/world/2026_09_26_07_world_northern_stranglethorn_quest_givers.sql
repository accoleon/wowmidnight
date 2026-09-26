-- ---------------------------------------------------------------------------
-- Northern Stranglethorn: the four quest givers the guide walks to exist in
-- `creature_template` (npcflag 2, a `creature_queststarter` relation and a
-- `creature_questender` relation where applicable) but have NO row in
-- `world.creature`, so they can never be found and the chain heads they open
-- can never be accepted. Every successor behind them is a live
-- `characters.bot_problematic_quests` row of reason `prereq_missing` that no
-- bot-side change can clear - the prerequisite is not "not yet rewarded", it
-- cannot be *taken* at all:
--
--   head        successors (live prereq_missing rows)               hits in the live run
--   26729       26730, 26731                                        102
--   26742       26743                                               51
--   26745       26746, 26747                                        92
--   26749       26772, 26773, 26774, 26775, 26776                    145
--   (plus 26723, whose giver 43861 has the same gap: 26722/26724/26725/
--    26753/26754, 85 hits)
--   -- the counts are the ones the triage read on 2026-09-26 with
--      `last_seen > NOW() - INTERVAL 3 HOUR`, the live *process* run being a subset.
--
-- Evidence, one line per role - all measured on the live world DB [L] and the
-- guide the bots compile their routes from [G]
-- (client/_retail_/Interface/AddOns/ZygorGuidesViewer/Guides-Retail/...):
--
--   [L] world.creature_queststarter:  43885 -> 26729, 43885 -> 26730,
--                                     43886 -> 26742, 42736 -> 26745,
--                                     43884 -> 26746, 43884 -> 26749
--   [L] world.creature_template:      43884 Osborn Obnoticus / 43885 Emerine
--                                     Junis / 43886 Berrin Burnquill / 42736
--                                     Lashtail Hatchling, all npcflag 2
--   [L] world.creature:               SELECT COUNT(*) FROM creature WHERE id IN
--                                     (43884, 43885, 43886, 42736) -> 0 rows (no map)
--   [L] world.quest_poi -1 blob       (the giver's own position, per quest):
--                                     26729/26730 (-11299,-211,76),
--                                     26742 (-11345,-223,76),
--                                     26745/26746 (-11305,-189,76)
--   [G] the compiled accept steps     bot_guide_step `accept 26729` resolves to
--                                     (-11298,-211) and `accept 26742` to
--                                     (-11344,-224) - both within 1-2 yd of the POI
--                                     above, i.e. guide and client data agree
--   [L] live bot log                  the two failure shapes this produced:
--                                     "Bot 'Botwarrior' step 413 (accept) quest 26749:
--                                      giver 43884 not in range (guide point
--                                      (-11306, -187) is 2 yd away)"
--                                     "Bot 'Morlune' step 178 (accept) quest 26742:
--                                      giver 43886 not in range (guide point
--                                      (-11344, -224) is 0 yd away)"
--
-- The spawn row shape is copied from the camp's own working NPCs in the same
-- guid block (336818 `id` 469 Lieutenant Doren and 336820 `id` 739 Brother
-- Nimetz stand within 20 yd of three of these points and are the givers of
-- quests the bots already complete): spawntimesecs 120, PhaseId 0,
-- wander_distance 0, MovementType 0, npcflag/unit_flags NULL (inherit the
-- template's). The guids 397130-397133 are four rows of the free block
-- 397130-449999 (verified empty in both the live DB and a fresh reflink clone).
--
-- 42736 Lashtail Hatchling and 43884 Osborn Obnoticus share the -11305,-189
-- point: that is what the client data says (26745's and 26746's `-1` POI blobs
-- are identical), so the rows are not spread out to make them look tidier.
-- [INFERENCE] that the four NPCs are *permanent* spawns in retail rather than
-- scripted summons: no `smart_scripts` action and no `conditions` row in this
-- DB summons any of them (checked both), and `npcflag` 2 plus a starter
-- relation is the shape of a standing quest giver.
--
-- What is deliberately NOT here:
--   * quest 583 "Welcome to the Jungle" (PrevQuestID 26340 "The Hunt", whose
--     race mask 12261800583900083122 excludes every Alliance race while the
--     Alliance family of the same guide accepts 583 straight from Barnil
--     Stonepot 716): a *relation* question, not a spawn, and the bot-side half
--     of it is the controller patch that skips a successor whose prerequisite
--     is offered only to another race or class. Left to the user.
--   * quest 26723's giver 43861 (same "no spawn" gap, Duskwood guide): the same
--     one-line fix, added here too - `creature_queststarter` 43861 -> 26723 and
--     26724, `quest_poi` 26723 -1 blob (-10762,337,38), live log "Bot
--     'Jeremiah' step 172 (accept) quest 26723: giver 43861 not in range (guide
--     point (-10762, 336) is 0 yd away)".
--
-- All statements are idempotent: the DELETE removes exactly the guids the
-- INSERT adds, so re-applying the file (or editing it) is safe.
-- ---------------------------------------------------------------------------

DELETE FROM `creature` WHERE `guid` IN (397130, 397131, 397132, 397133, 397134);

INSERT INTO `creature`
(`guid`, `id`, `map`, `zoneId`, `areaId`, `spawnDifficulties`, `phaseUseFlags`, `PhaseId`, `PhaseGroup`, `terrainSwapMap`,
 `modelid`, `equipment_id`, `position_x`, `position_y`, `position_z`, `orientation`, `spawntimesecs`, `wander_distance`,
 `currentwaypoint`, `curHealthPct`, `MovementType`, `npcflag`, `unit_flags`, `ScriptName`, `StringId`, `VerifiedBuild`) VALUES
-- 26729/26730 "Water Elementals" / "You Can Take the Murloc Out of the Ocean...": Emerine Junis
(397130, 43885, 0, 0, 0, 0, 0, 0, 0, -1, 0, 1, -11299, -211, 76, 2.77507, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
-- 26742/26743 "Bloodscalp Insight" / "Sacred to the Bloodscalp": Berrin Burnquill
(397131, 43886, 0, 0, 0, 0, 0, 0, 0, -1, 0, 1, -11345, -223, 76, 2.77507, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
-- 26746/26749 "A Nose for This Sort of Thing" / "Priestess Thaalia": Osborn Obnoticus
(397132, 43884, 0, 0, 0, 0, 0, 0, 0, -1, 0, 1, -11305, -189, 76, 2.77507, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
-- 26745 "Favored Skull": Lashtail Hatchling (shares the point with 43884, see the header)
(397133, 42736, 0, 0, 0, 0, 0, 0, 0, -1, 0, 1, -11305, -189, 76, 2.77507, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0),
-- 26723/26724 "The Fate of Morbent Fel" / "The Lurking Lich": Sven Yorgen 43861 (Duskwood)
(397134, 43861, 0, 0, 0, 0, 0, 0, 0, -1, 0, 0, -10762, 337, 38, 2.77507, 120, 0, 0, NULL, 0, NULL, NULL, '', NULL, 0);
