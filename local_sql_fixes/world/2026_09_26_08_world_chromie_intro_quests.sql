-- ---------------------------------------------------------------------------
-- Chromie Time: the era intro quests ("Onward to Adventure" / "The Dragon Isles Await") are
-- handed to the character by the selection itself (Player::OfferChromieTimeIntroQuest, patch
-- 0089), so the offer needs no starter relation. These rows make the quests startable the
-- ordinary way as well - the client then draws Chromie as their giver once a quest was
-- abandoned or missed, which is how retail behaves.
--
-- Every quest id below exists in this world DB with the faction mask its side implies
-- (Alliance 6130900294268439629, Horde 12261800583900083122):
--
--   60891 A / 60887 H  Cataclysm                60125 A / 60126 H  Mists of Pandaria
--   60959 A / 60961 H  Burning Crusade          60969 A / 60968 H  Warlords of Draenor
--   60962 A / 60963 H  Wrath of the Lich King   60971 A / 60970 H  Legion
--   60545 A / 61874 H  Shadowlands              53370 A / 53372 H  Battle for Azeroth
--   65436 A / 65435 H  Dragonflight
--
-- The two Chromie NPCs are this DB's own: 167032 "Chromie" (Horde side, npcflag 3, spawned;
-- already the `npc_chromie_timewalking` script's host and the gossip menu 25426 vendor in
-- 2026_09_26_00_world_chromie_time.sql) and 58195 "Chromie" (Alliance side, npcflag 1,
-- spawned). 58195 gains UNIT_NPC_FLAG_QUESTGIVER (2) so the client draws the quest marker at
-- all; 167032 already carries it.
--
-- Idempotent: the DELETE removes exactly the (id, quest) pairs the INSERT adds.
-- ---------------------------------------------------------------------------

UPDATE `creature_template` SET `npcflag` = `npcflag` | 2 WHERE `entry` IN (58195, 167032);

DELETE FROM `creature_queststarter` WHERE `id` IN (58195, 167032) AND `quest` IN
(60891, 60959, 60962, 60125, 60969, 60971, 60545, 53370, 65436,
 60887, 60961, 60963, 60126, 60968, 60970, 61874, 53372, 65435);

INSERT INTO `creature_queststarter` (`id`, `quest`) VALUES
(58195, 60891),  -- Cataclysm, Alliance
(58195, 60959),  -- Burning Crusade, Alliance
(58195, 60962),  -- Wrath of the Lich King, Alliance
(58195, 60125),  -- Mists of Pandaria, Alliance
(58195, 60969),  -- Warlords of Draenor, Alliance
(58195, 60971),  -- Legion, Alliance
(58195, 60545),  -- Shadowlands, Alliance
(58195, 53370),  -- Battle for Azeroth, Alliance
(58195, 65436),  -- Dragonflight, Alliance
(167032, 60887), -- Cataclysm, Horde
(167032, 60961), -- Burning Crusade, Horde
(167032, 60963), -- Wrath of the Lich King, Horde
(167032, 60126), -- Mists of Pandaria, Horde
(167032, 60968), -- Warlords of Draenor, Horde
(167032, 60970), -- Legion, Horde
(167032, 61874), -- Shadowlands, Horde
(167032, 53372), -- Battle for Azeroth, Horde
(167032, 65435); -- Dragonflight, Horde
