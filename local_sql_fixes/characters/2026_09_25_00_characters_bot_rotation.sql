CREATE TABLE IF NOT EXISTS `bot_rotation_spec` (
  `class`   tinyint unsigned NOT NULL,
  `spec_id` int unsigned     NOT NULL,
  `comment` varchar(64)      NOT NULL DEFAULT '',
  PRIMARY KEY (`class`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

DELETE FROM `bot_rotation_spec`;
INSERT INTO `bot_rotation_spec` (`class`, `spec_id`, `comment`) VALUES
( 1,   72, 'warrior -> Fury'),
( 2,   70, 'paladin -> Retribution'),
( 3,  253, 'hunter -> Beast Mastery'),
( 4,  259, 'rogue -> Assassination'),
( 5,  258, 'priest -> Shadow'),
( 6,  251, 'death knight -> Frost'),
( 7,  262, 'shaman -> Elemental'),
( 8,   64, 'mage -> Frost'),
( 9,  265, 'warlock -> Affliction'),
(10,  269, 'monk -> Windwalker'),
(11,  103, 'druid -> Feral'),
(12,  577, 'demon hunter -> Havoc'),
(13, 1467, 'evoker -> Devastation');

CREATE TABLE IF NOT EXISTS `character_bot_rotation` (
  `guid`     bigint unsigned NOT NULL,
  `spec_id`  int unsigned    NOT NULL DEFAULT 0,
  `strategy` varchar(32)     NOT NULL DEFAULT '',
  PRIMARY KEY (`guid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
