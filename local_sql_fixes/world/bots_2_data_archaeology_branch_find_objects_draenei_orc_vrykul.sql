-- Archaeology: enable the Draenei / Orc / Vrykul branches (find objects + fragment loot).
-- Find GameObjects verified as chests with lock 1859 in gameobject_template; fragment currencies
-- from ResearchBranch.db2 CurrencyID (398/397/399); loot template IDs from gameobject_template.data1.
-- PROVISIONAL-FROM-FORK (evry/master-track/archaeology eb4525d6bf): the 5-9 fragments per find
-- yield matches the Cataclysm set and is a policy, not a 12.0.7 sample.
-- Ported from evry/master-track/archaeology eb4525d6bf.
-- Draenei
-- Orc
-- Vrykul

DELETE FROM `archaeology_research_branch` WHERE `researchBranchId` IN (2, 6, 27);
INSERT INTO `archaeology_research_branch` (`researchBranchId`, `findGameObjectId`) VALUES
(2, 207188),
(6, 207187),
(27, 207189);

DELETE FROM `gameobject_loot_template` WHERE `ItemType`=2 AND (`Entry`, `Item`) IN ((36019, 397), (36037, 398), (36054, 399));
INSERT INTO `gameobject_loot_template` (`Entry`, `ItemType`, `Item`, `MinCount`, `MaxCount`, `Comment`) VALUES
(36019, 2, 397, 5, 9, 'Orc Archaeology Fragments'),
(36037, 2, 398, 5, 9, 'Draenei Archaeology Fragments'),
(36054, 2, 399, 5, 9, 'Vrykul Archaeology Fragments');

UPDATE `gameobject_template` SET `ScriptName`='go_archaeology_find' WHERE `entry` IN (207187, 207188, 207189);
