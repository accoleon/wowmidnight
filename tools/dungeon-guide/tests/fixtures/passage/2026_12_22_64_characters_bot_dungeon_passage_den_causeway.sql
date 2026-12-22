-- Den of Nalorakk, route "blood", the causeway passage: down the middle of the stairs, whose north corner has no navmesh to walk on from, then
-- along the north edge, and a jump over the gap in its navmesh onto the part that leads on. Distract turns the pack to the south-west.
UPDATE `bot_dungeon_passage_means` SET `turn_x`=4811, `turn_y`=-4871, `turn_z`=-55.7 WHERE `map_id`=2825 AND `difficulty_id`=8 AND `route`=1 AND `passage`=2 AND `ordinal`=0;
DELETE FROM `bot_dungeon_passage_point` WHERE `map_id`=2825 AND `difficulty_id`=8 AND `route`=1 AND `passage`=2;
INSERT INTO `bot_dungeon_passage_point` (`map_id`, `difficulty_id`, `route`, `passage`, `ordinal`, `x`, `y`, `z`, `jump`) VALUES
(2825, 8, 1, 2, 0, 4780, -4868, -42, 0),
(2825, 8, 1, 2, 1, 4798, -4868.5, -55.9, 0),
(2825, 8, 1, 2, 2, 4800, -4864.3, -55.9, 0),
(2825, 8, 1, 2, 3, 4811.5, -4855.5, -55.7, 0),
(2825, 8, 1, 2, 4, 4818.8, -4860.9, -55.4, 1),
(2825, 8, 1, 2, 5, 4835, -4861.5, -54.3, 0);
