-- Archaeology: branch find GameObjects and fragment-currency loot (Cataclysm six-branch set).
-- The find GameObjects and their loot-template identities are retail client/world data; the
-- fragment currencies come from ResearchBranch.db2 CurrencyID.
-- PROVISIONAL-FROM-FORK (evry/master-track/archaeology cb60da9643): the 5-9 fragments per find
-- yield is a reference-backed policy, not a 12.0.7 retail sample.
-- Ported from evry/master-track/archaeology cb60da9643.
-- Dwarf
-- Fossil
-- Night Elf
-- Nerubian
-- Tol'vir
-- Troll

DELETE FROM `archaeology_research_branch` WHERE `researchBranchId` IN (1, 3, 4, 5, 7, 8);
INSERT INTO `archaeology_research_branch` (`researchBranchId`, `findGameObjectId`) VALUES
(1, 204282),
(3, 206836),
(4, 203071),
(5, 203078),
(7, 207190),
(8, 202655);

DELETE FROM `gameobject_loot_template` WHERE `Entry`=35733;
DELETE FROM `gameobject_loot_template` WHERE `ItemType`=2 AND (`Entry`, `Item`) IN ((28434, 384), (35546, 385), (35827, 394), (36055, 400), (36056, 401));
INSERT INTO `gameobject_loot_template` (`Entry`, `ItemType`, `Item`, `MinCount`, `MaxCount`, `Comment`) VALUES
(28434, 2, 384, 5, 9, 'Dwarf Archaeology Fragments'),
(35546, 2, 385, 5, 9, 'Troll Archaeology Fragments'),
(35733, 2, 393, 5, 9, 'Fossil Archaeology Fragments'),
(35827, 2, 394, 5, 9, 'Night Elf Archaeology Fragments'),
(36055, 2, 400, 5, 9, 'Nerubian Archaeology Fragments'),
(36056, 2, 401, 5, 9, 'Tol\'vir Archaeology Fragments');

UPDATE `gameobject_template` SET `Data1`=35546, `ScriptName`='go_archaeology_find' WHERE `entry`=202655;
UPDATE `gameobject_template` SET `Data1`=35827, `ScriptName`='go_archaeology_find' WHERE `entry`=203071;
UPDATE `gameobject_template` SET `ScriptName`='go_archaeology_find' WHERE `entry` IN (203078, 204282, 207190);
UPDATE `gameobject_template` SET `Data1`=35733, `ScriptName`='go_archaeology_find' WHERE `entry`=206836;
