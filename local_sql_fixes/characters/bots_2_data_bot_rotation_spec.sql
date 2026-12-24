-- The class and specialization behind each `bot_rotation` spec id. 100000 + class is the rotation before a specialization is chosen.

DELETE FROM `bot_rotation_spec` WHERE `class` IN (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13);
INSERT INTO `bot_rotation_spec` (`class`, `spec_id`, `comment`) VALUES
(1, 72, 'warrior -> Fury'),
(2, 70, 'paladin -> Retribution'),
(3, 253, 'hunter -> Beast Mastery'),
(4, 259, 'rogue -> Assassination'),
(5, 258, 'priest -> Shadow'),
(6, 251, 'death knight -> Frost'),
(7, 262, 'shaman -> Elemental'),
(8, 64, 'mage -> Frost'),
(9, 265, 'warlock -> Affliction'),
(10, 269, 'monk -> Windwalker'),
(11, 103, 'druid -> Feral'),
(12, 577, 'demon hunter -> Havoc'),
(13, 1467, 'evoker -> Devastation');
