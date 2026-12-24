-- What the gear advisor's keys are in the core's data. bot_gear_stat_map: a stat key, `source` where the runtime reads it from,
-- `item_mod_type` the ITEM_MOD_* id of an item stat (0: none). bot_gear_itemtype_map: an item type key, inventory_type 0 for any.
-- The weights are compiled by tools/gear-compiler and imported by import-gear.sh.

DELETE FROM `bot_gear_itemtype_map` WHERE `item_key` IN ('AXE', 'BOW', 'CLOTH', 'CROSSBOW', 'DAGGER', 'FIST', 'GUN', 'LEATHER', 'MACE', 'MAIL', 'MISCARM', 'PLATE', 'SHIELD', 'SWORD', 'TH_AXE', 'TH_MACE', 'TH_POLE', 'TH_STAFF', 'TH_SWORD', 'WAND', 'WARGLAIVE');
INSERT INTO `bot_gear_itemtype_map` (`item_key`, `item_class`, `item_subclass`, `inventory_type`, `comment`) VALUES
('AXE', 2, 0, 0, 'ITEM_SUBCLASS_WEAPON_AXE (1h)'),
('BOW', 2, 2, 0, 'ITEM_SUBCLASS_WEAPON_BOW'),
('CLOTH', 4, 1, 0, 'ITEM_SUBCLASS_ARMOR_CLOTH'),
('CROSSBOW', 2, 18, 0, 'ITEM_SUBCLASS_WEAPON_CROSSBOW'),
('DAGGER', 2, 15, 0, 'ITEM_SUBCLASS_WEAPON_DAGGER'),
('FIST', 2, 13, 0, 'ITEM_SUBCLASS_WEAPON_FIST_WEAPON'),
('GUN', 2, 3, 0, 'ITEM_SUBCLASS_WEAPON_GUN'),
('LEATHER', 4, 2, 0, 'ITEM_SUBCLASS_ARMOR_LEATHER'),
('MACE', 2, 4, 0, 'ITEM_SUBCLASS_WEAPON_MACE (1h)'),
('MAIL', 4, 3, 0, 'ITEM_SUBCLASS_ARMOR_MAIL'),
('MISCARM', 4, 0, 23, 'armor/misc off-hand (INVTYPE_HOLDABLE)'),
('PLATE', 4, 4, 0, 'ITEM_SUBCLASS_ARMOR_PLATE'),
('SHIELD', 4, 6, 0, 'ITEM_SUBCLASS_ARMOR_SHIELD'),
('SWORD', 2, 7, 0, 'ITEM_SUBCLASS_WEAPON_SWORD (1h)'),
('TH_AXE', 2, 1, 0, 'ITEM_SUBCLASS_WEAPON_AXE2'),
('TH_MACE', 2, 5, 0, 'ITEM_SUBCLASS_WEAPON_MACE2'),
('TH_POLE', 2, 6, 0, 'ITEM_SUBCLASS_WEAPON_POLEARM'),
('TH_STAFF', 2, 10, 0, 'ITEM_SUBCLASS_WEAPON_STAFF'),
('TH_SWORD', 2, 8, 0, 'ITEM_SUBCLASS_WEAPON_SWORD2'),
('WAND', 2, 19, 0, 'ITEM_SUBCLASS_WEAPON_WAND'),
('WARGLAIVE', 2, 9, 0, 'ITEM_SUBCLASS_WEAPON_WARGLAIVES');

DELETE FROM `bot_gear_stat_map` WHERE `stat_key` IN ('AGILITY', 'ARMOR', 'ATTACK_POWER', 'CRIT', 'DAMAGE_PER_SECOND', 'DAMAGE_PER_SECOND_OFFHAND', 'EMPTY_SOCKET_DOMINATION', 'EMPTY_SOCKET_PRISMATIC', 'HASTE', 'INTELLECT', 'LIFESTEAL', 'MASTERY', 'SPELL_POWER', 'STAMINA', 'STRENGTH', 'VERSATILITY');
INSERT INTO `bot_gear_stat_map` (`stat_key`, `source`, `item_mod_type`, `comment`) VALUES
('AGILITY', 'item_mod', 3, 'ITEM_MOD_AGILITY'),
('ARMOR', 'armor', 0, 'ItemTemplate::Armor'),
('ATTACK_POWER', 'item_mod', 38, 'ITEM_MOD_ATTACK_POWER'),
('CRIT', 'item_mod', 32, 'ITEM_MOD_CRIT_RATING'),
('DAMAGE_PER_SECOND', 'dps', 0, 'dmg_min1/dmg_max1 + Delay'),
('DAMAGE_PER_SECOND_OFFHAND', 'dps_offhand', 0, 'off-hand weapon DPS'),
('EMPTY_SOCKET_DOMINATION', 'socket', 0, 'socketColor_1..3'),
('EMPTY_SOCKET_PRISMATIC', 'socket', 0, 'socketColor_1..3'),
('HASTE', 'item_mod', 36, 'ITEM_MOD_HASTE_RATING'),
('INTELLECT', 'item_mod', 5, 'ITEM_MOD_INTELLECT'),
('LIFESTEAL', 'item_mod', 0, 'no ITEM_MOD on this branch; weight is inert'),
('MASTERY', 'item_mod', 49, 'ITEM_MOD_MASTERY_RATING'),
('SPELL_POWER', 'item_mod', 45, 'ITEM_MOD_SPELL_POWER'),
('STAMINA', 'item_mod', 7, 'ITEM_MOD_STAMINA'),
('STRENGTH', 'item_mod', 4, 'ITEM_MOD_STRENGTH'),
('VERSATILITY', 'item_mod', 40, 'ITEM_MOD_VERSATILITY');
