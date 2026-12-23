-- ---------------------------------------------------------------------------
-- The Azure Vault (map 2515): the Book of Translocation''Proceed onward.''2,8,23,1''s own navmesh (`data/mmaps/2515_*.mmtile`) has *four*
-- disconnected walkable surfaces, which is why the dungeon drops/teleports between them:
--     top ring     z 508..517, x -5413..-5243, y  977..1144   <- this fix''s arena)
-- The highest of the three rings is the top ring. Its centre - the walkable point nearest the
-- centroid of that platform''s own floor height rather than the navmesh''s group
-- members that are in the same map, or the invoker alone when solo). No spawn is moved and no
-- gossip row is changed, so the other four books' options and the dungeon's other gossip stay
-- exactly as they were.
-- Idempotent: the UPDATE is an absolute assignment and the DELETE+INSERT replaces the row.

DELETE FROM `smart_scripts` WHERE `entryorguid`=194602 AND `source_type`=0;
INSERT INTO `smart_scripts` (`entryorguid`, `source_type`, `id`, `link`, `event_type`, `event_param1`, `action_type`, `action_param1`, `action_param_string`, `target_type`, `target_param_string`, `target_x`, `target_y`, `target_z`, `target_o`, `comment`) VALUES
(194602, 0, 0, 0, 62, 28961, 62, 2515, '', 16, '', -5303.22, 1075.58, 509.26, 3.4216, 'Book of Translocation (top ring) - On Gossip Option 0 Selected - Teleport the invoker\'s party to the top ring of the Crystal Chambers');
