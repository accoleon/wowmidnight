-- Archaeology: provisional branch-keystone loot on the Cataclysm six-branch find objects.
-- Keystone identity comes from ResearchBranch.db2 ItemID; quantity is one. Fossil (branch 3) has
-- ItemID 0, so it has no keystone row.
-- PROVISIONAL-FROM-FORK (evry/master-track/archaeology 24a970f7c7): the 7% drop chance is a
-- reference-backed guess, NOT a retail-configured percentage.
-- One-line fuse once an authoritative rate exists:
--   UPDATE `gameobject_loot_template`
--   SET `Chance` = <retail>
--   WHERE `Comment` LIKE '%provisional keystone%';
-- Ported from evry/master-track/archaeology 24a970f7c7.

DELETE FROM `gameobject_loot_template` WHERE `ItemType`=0 AND (`Entry`, `Item`) IN ((28434, 52843), (35546, 63128), (35827, 63127), (36055, 64396), (36056, 64397));
INSERT INTO `gameobject_loot_template` (`Entry`, `ItemType`, `Item`, `Chance`, `Comment`) VALUES
(28434, 0, 52843, 7, 'Dwarf Rune Stone (provisional keystone chance)'),
(35546, 0, 63128, 7, 'Troll Tablet (provisional keystone chance)'),
(35827, 0, 63127, 7, 'Highborne Scroll (provisional keystone chance)'),
(36055, 0, 64396, 7, 'Nerubian Obelisk (provisional keystone chance)'),
(36056, 0, 64397, 7, 'Tol\'vir Hieroglyphic (provisional keystone chance)');
