-- ---------------------------------------------------------------------------
-- The Azure Vault (map 2515): the Book of Translocation's "Proceed onward."
-- gossip option did nothing (roadmap item 141).
--
-- Reported by the user 2026-09-27: interacting with a Book of Translocation shows the gossip
-- text "The runes in this book suggest it can take you to the top ring within the Crystal
-- Chambers." together with the option "Proceed onward.", and selecting it does nothing.
--
-- Identification (the two strings are the key - neither is in `npc_text`):
--   * the gossip body is `broadcast_text` 228162, referenced as `npc_text` 590026.BroadcastTextId0;
--   * `gossip_menu` links that text to MenuID 28961 and `creature_template_gossip` links menu
--     28961 to creature entry 194602 "Book of Translocation", so the object is a *creature* (13
--     are spawned on map 2515; the five that gossip - 194602/194712/194713/194714/194715 - each
--     have their own menu and their own "... take you to <place>." text);
--   * `gossip_menu_option` for menu 28961 is exactly one row: GossipOptionID 56056, OptionID 0,
--     'Proceed onward.', with GossipNpcOptionID / SpellID / ActionMenuID / ActionPoiID all empty
--     and `BoxMoney` 0 - an option with no action of any kind, which is why it does nothing.
--   The creature is spawned on every difficulty (`creature.spawnDifficulties` = '2,8,23,1'), has
--   AIName '' and ScriptName '', and spawn guid 9001868 sits at (-5304.111, 1189.597, 511.084) -
--   the room under Leymor, i.e. on no ring at all.
--
-- What "the top ring within the Crystal Chambers" is (client data, not invention): the Crystal
-- Chambers is the open shaft in the middle of the map, centred near (-5340, 1065). Below the room
-- that book stands in, the client's own navmesh (`data/mmaps/2515_*.mmtile`) has *four*
-- disconnected walkable surfaces, which is why the dungeon drops/teleports between them:
--     top ring     z 508..517, x -5413..-5243, y  977..1144   <- this fix's destination
--     middle ring  z 425..434, x -5421..-5250, y  989..1162
--     bottom ring  z 339..347, x -5387..-5267, y 1008..1126
--     shaft floor  z 158..175, x -5403..-5269, y 1001..1137   (Umbrelskul's arena)
-- The highest of the three rings is the top ring. Its centre - the walkable point nearest the
-- centroid of that platform's navmesh polygons - is (-5304.7, 1073.7, 508.8). The destination below
-- is the position of creature spawn 194712 at (-5303.22, 1075.58, 509.26): a *Book of
-- Translocation* the client itself placed on that ring (its text offers the middle ring), 1.7 yd
-- from the computed centre, and it carries the ring's own floor height rather than the navmesh's
-- slightly lower surface. The arrival faces the shaft centre (-5340, 1065), i.e. into the chamber.
--
-- The fix is pure world data: SmartAI on this one book plus one smart_scripts row, so the option
-- teleports the clicking *party* to the top ring (SMART_TARGET_INVOKER_PARTY = the invoker's group
-- members that are in the same map, or the invoker alone when solo). No spawn is moved and no
-- gossip row is changed, so the other four books' options and the dungeon's other gossip stay
-- exactly as they were.
--
-- Idempotent: the UPDATE is an absolute assignment and the DELETE+INSERT replaces the row.
-- ---------------------------------------------------------------------------

UPDATE `creature_template` SET `AIName` = 'SmartAI' WHERE `entry` = 194602;

DELETE FROM `smart_scripts` WHERE `entryorguid` = 194602 AND `source_type` = 0;
INSERT INTO `smart_scripts`
(`entryorguid`, `source_type`, `id`, `link`, `Difficulties`,
 `event_type`, `event_phase_mask`, `event_chance`, `event_flags`,
 `event_param1`, `event_param2`, `event_param3`, `event_param4`, `event_param5`, `event_param_string`,
 `action_type`, `action_param1`, `action_param2`, `action_param3`, `action_param4`, `action_param5`, `action_param6`, `action_param7`, `action_param_string`,
 `target_type`, `target_param1`, `target_param2`, `target_param3`, `target_param4`, `target_param_string`,
 `target_x`, `target_y`, `target_z`, `target_o`, `comment`)
VALUES
(194602, 0, 0, 0, '',
 62, 0, 100, 0,
 28961, 0, 0, 0, 0, '',
 62, 2515, 0, 0, 0, 0, 0, 0, '',
 16, 0, 0, 0, 0, '',
 -5303.22, 1075.58, 509.26, 3.4216,
 'Book of Translocation (top ring) - On Gossip Option 0 Selected - Teleport the invoker''s party to the top ring of the Crystal Chambers');
