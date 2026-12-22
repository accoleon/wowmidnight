-- The member that conceals the party also turns the creatures away from its way, where the means names a spell and a point for it.
SET @c := (SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'bot_dungeon_passage_means' AND COLUMN_NAME = 'turn_spell');
SET @s := IF(@c = 0, 'ALTER TABLE `bot_dungeon_passage_means` ADD COLUMN `turn_spell` INT UNSIGNED NOT NULL DEFAULT 0 COMMENT ''cast on the walk by the concealing member at turn_x, turn_y, turn_z, 0 = none'', ADD COLUMN `turn_x` FLOAT NOT NULL DEFAULT 0, ADD COLUMN `turn_y` FLOAT NOT NULL DEFAULT 0, ADD COLUMN `turn_z` FLOAT NOT NULL DEFAULT 0', 'DO 0');
PREPARE stmt FROM @s;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- Den of Nalorakk, route "blood", the causeway pack: along the causeway's north edge, over the step in it, with the pack turned south by
-- Distract. The concealing Rogue has only its own Stealth, which a creature sees through from the front within a few yards.
UPDATE `bot_dungeon_passage_means` SET `turn_spell`=1725, `turn_x`=4815, `turn_y`=-4870.5, `turn_z`=-55.6 WHERE `map_id`=2825 AND `difficulty_id`=8 AND `route`=1 AND `passage`=2 AND `ordinal`=0;
DELETE FROM `bot_dungeon_passage_point` WHERE `map_id`=2825 AND `difficulty_id`=8 AND `route`=1 AND `passage`=2;
INSERT INTO `bot_dungeon_passage_point` (`map_id`, `difficulty_id`, `route`, `passage`, `ordinal`, `x`, `y`, `z`, `jump`) VALUES
(2825, 8, 1, 2, 0, 4780, -4868, -42, 0),
(2825, 8, 1, 2, 1, 4799, -4860, -54.8, 0),
(2825, 8, 1, 2, 2, 4811.5, -4855.5, -55.7, 0),
(2825, 8, 1, 2, 3, 4816.5, -4857.5, -56, 1),
(2825, 8, 1, 2, 4, 4821, -4859, -55.4, 0),
(2825, 8, 1, 2, 5, 4835, -4861.5, -54.3, 0);
