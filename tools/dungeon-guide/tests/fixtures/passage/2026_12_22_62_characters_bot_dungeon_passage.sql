-- Passages of a dungeon guide: where a party on a keystone route walks past creatures it leaves standing or fights later, and by which
-- means, tried in the order of `ordinal`; with none left the creatures are pulled.
CREATE TABLE IF NOT EXISTS `bot_dungeon_passage` (
  `map_id` INT UNSIGNED NOT NULL,
  `difficulty_id` INT UNSIGNED NOT NULL COMMENT 'DifficultyID; 8 = Mythic Keystone',
  `route` INT UNSIGNED NOT NULL DEFAULT 0 COMMENT 'the named route (bot_dungeon_route), 0 = the route with no name',
  `passage` INT UNSIGNED NOT NULL,
  `before_pull` INT UNSIGNED NOT NULL COMMENT 'the route pull the passage leads to',
  `comment` VARCHAR(255) NOT NULL DEFAULT '',
  PRIMARY KEY (`map_id`, `difficulty_id`, `route`, `passage`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bots: the passages of a keystone route (dungeon guide)';
CREATE TABLE IF NOT EXISTS `bot_dungeon_passage_point` (
  `map_id` INT UNSIGNED NOT NULL,
  `difficulty_id` INT UNSIGNED NOT NULL,
  `route` INT UNSIGNED NOT NULL DEFAULT 0,
  `passage` INT UNSIGNED NOT NULL,
  `ordinal` INT UNSIGNED NOT NULL COMMENT 'the first point is where the party gathers, the last where the passage ends',
  `x` FLOAT NOT NULL,
  `y` FLOAT NOT NULL,
  `z` FLOAT NOT NULL,
  `jump` TINYINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '1 = reached by a jump from the point before it',
  PRIMARY KEY (`map_id`, `difficulty_id`, `route`, `passage`, `ordinal`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bots: the way of a passage';
CREATE TABLE IF NOT EXISTS `bot_dungeon_passage_spawn` (
  `map_id` INT UNSIGNED NOT NULL,
  `difficulty_id` INT UNSIGNED NOT NULL,
  `route` INT UNSIGNED NOT NULL DEFAULT 0,
  `passage` INT UNSIGNED NOT NULL,
  `spawn_id` BIGINT UNSIGNED NOT NULL,
  PRIMARY KEY (`map_id`, `difficulty_id`, `route`, `passage`, `spawn_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bots: the creatures a passage leads past';
CREATE TABLE IF NOT EXISTS `bot_dungeon_passage_means` (
  `map_id` INT UNSIGNED NOT NULL,
  `difficulty_id` INT UNSIGNED NOT NULL,
  `route` INT UNSIGNED NOT NULL DEFAULT 0,
  `passage` INT UNSIGNED NOT NULL,
  `ordinal` INT UNSIGNED NOT NULL COMMENT 'the order the means are tried in',
  `means` ENUM('walk','conceal','hold') NOT NULL COMMENT 'walk = the way is clear of every creature; conceal = a member casts spell_id over the party; hold = a member holds hold_spawn under a crowd control',
  `spell_id` INT UNSIGNED NOT NULL DEFAULT 0,
  `hold_spawn` BIGINT UNSIGNED NOT NULL DEFAULT 0,
  PRIMARY KEY (`map_id`, `difficulty_id`, `route`, `passage`, `ordinal`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Bots: the means of a passage in order of preference';

DELETE FROM `bot_dungeon_passage` WHERE `map_id`=2825;
DELETE FROM `bot_dungeon_passage_point` WHERE `map_id`=2825;
DELETE FROM `bot_dungeon_passage_spawn` WHERE `map_id`=2825;
DELETE FROM `bot_dungeon_passage_means` WHERE `map_id`=2825;
-- Den of Nalorakk, route "blood" (Warcraft Logs nMqTCFLx9XH31vG6#14). The route with no name fights both packs and has no passage.
INSERT INTO `bot_dungeon_passage` (`map_id`, `difficulty_id`, `route`, `passage`, `before_pull`, `comment`) VALUES
(2825, 8, 1, 1, 30, 'past the two Stormbound Mystics and the Ruthless Totemcaller below the stairs, over the barrier on the south side; never fought'),
(2825, 8, 1, 2, 32, 'through the causeway pack that is carried into Nalorakk later; one Shroud of Concealment');
INSERT INTO `bot_dungeon_passage_point` (`map_id`, `difficulty_id`, `route`, `passage`, `ordinal`, `x`, `y`, `z`, `jump`) VALUES
(2825, 8, 1, 1, 0, 4590, -4906, -16.4, 0),
(2825, 8, 1, 1, 1, 4602, -4912.3, -17.5, 0),
(2825, 8, 1, 1, 2, 4610, -4915, -19.1, 1),
(2825, 8, 1, 1, 3, 4620, -4918, -20.3, 0),
(2825, 8, 1, 1, 4, 4632, -4917, -22.3, 0),
(2825, 8, 1, 1, 5, 4643, -4914, -24.4, 0),
(2825, 8, 1, 2, 0, 4780, -4868, -42, 0),
(2825, 8, 1, 2, 1, 4798, -4868.5, -55.9, 0),
(2825, 8, 1, 2, 2, 4812, -4869, -55.7, 0),
(2825, 8, 1, 2, 3, 4816.5, -4865.3, -55.6, 0),
(2825, 8, 1, 2, 4, 4822, -4865.5, -55, 0),
(2825, 8, 1, 2, 5, 4835, -4861.5, -54.3, 0);
INSERT INTO `bot_dungeon_passage_spawn` (`map_id`, `difficulty_id`, `route`, `passage`, `spawn_id`) VALUES
(2825, 8, 1, 1, 11000468), (2825, 8, 1, 1, 11000452), (2825, 8, 1, 1, 11000493),
(2825, 8, 1, 2, 11000460), (2825, 8, 1, 2, 12197000), (2825, 8, 1, 2, 12197001), (2825, 8, 1, 2, 12197002), (2825, 8, 1, 2, 12197003);
-- The first way needs no ability. The second has only Shroud of Concealment: a party without a Rogue pulls the pack.
INSERT INTO `bot_dungeon_passage_means` (`map_id`, `difficulty_id`, `route`, `passage`, `ordinal`, `means`, `spell_id`, `hold_spawn`) VALUES
(2825, 8, 1, 1, 0, 'walk', 0, 0),
(2825, 8, 1, 1, 1, 'hold', 0, 11000493),
(2825, 8, 1, 2, 0, 'conceal', 114018, 0);
