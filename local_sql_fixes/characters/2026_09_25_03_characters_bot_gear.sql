--
-- Player bots (local): autogearing tables, compiled from the ZygorGuidesViewer
-- gear advisor (Data-Retail/Item-Statweights.lua).
--
-- The *data* (`bot_gear_ruleset`, `bot_gear_stat_weight`,
-- `bot_gear_itemtype_weight`) is compiled locally by
-- tools/gear-compiler/compile_gear.py and imported by
-- tools/gear-compiler/import-gear.sh. It is derived from licensed addon content
-- and is NOT committed; only these schemas plus the two hand-authored mapping
-- tables are.
--
--   bot_gear_ruleset         one row per spec the bot can score gear for
--   bot_gear_stat_weight     stat key -> weight
--   bot_gear_itemtype_weight item type key -> usability / level limit
--   bot_gear_stat_map        Zygor stat key -> TrinityCore ItemTemplate data
--   bot_gear_itemtype_map    Zygor item type key -> ItemClass/ItemSubClass
--
-- Spec ids follow the rotation convention (`bot_rotation`): a real
-- `ChrSpecialization` id, or `100000 + class` for the pre-specialization
-- ("before choosing spec") ruleset. `BotRotationMgr::GetRotationSpec` returns
-- exactly that id, so gear is scored for the same spec the rotation casts, and a
-- bot below level 10 is scored by the class's pre-spec ruleset.
--
-- Semantics the runtime must reproduce (see docs/bot-autogearing.md and
-- ZygorGuidesViewer/Item-ItemScore.lua + Item-Upgrades.lua):
--   * itemtype weight > 0 -> type usable from that character level on
--     (e.g. TH_AXE=20: two-handed axes unusable below 20);
--   * itemtype weight < 0 -> type is only acceptable until level -weight
--     (armor proficiency transition, e.g. CLOTH=-27 for a druid); the scoring
--     path additionally halves the score 10 levels past that point;
--   * an item type with no row is not usable at all;
--   * `primary_stat` is the class/spec primary stat (1 str, 2 agi, 3 int).
--
-- Idempotent: safe for the worldserver auto-updater to re-apply.

CREATE TABLE IF NOT EXISTS `bot_gear_ruleset` (
  `spec_id`            INT UNSIGNED     NOT NULL,
  `class`              TINYINT UNSIGNED NOT NULL,
  -- Zygor's ruleset index: 1..4 = the class's specializations in OrderIndex
  -- order, 5 = "before choosing spec" (compiled to `100000 + class`).
  `spec_index`         TINYINT UNSIGNED NOT NULL,
  `spec_name`          VARCHAR(32)      NOT NULL DEFAULT '',
  `primary_stat`       TINYINT UNSIGNED NOT NULL DEFAULT 0,
  -- Score of an unweighted white stat (armor/DPS when the ruleset has no
  -- explicit weight) = lowest positive stat weight * 0.1.
  `white_score_weight` FLOAT            NOT NULL DEFAULT 0,
  `enabled`            TINYINT UNSIGNED NOT NULL DEFAULT 1,
  PRIMARY KEY (`spec_id`),
  KEY `idx_bot_gear_ruleset_class` (`class`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `bot_gear_stat_weight` (
  `spec_id`  INT UNSIGNED NOT NULL,
  `stat_key` VARCHAR(32)  NOT NULL,
  `weight`   FLOAT        NOT NULL,
  PRIMARY KEY (`spec_id`, `stat_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `bot_gear_itemtype_weight` (
  `spec_id`  INT UNSIGNED NOT NULL,
  `item_key` VARCHAR(16)  NOT NULL,
  `weight`   FLOAT        NOT NULL,
  PRIMARY KEY (`spec_id`, `item_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Zygor stat key -> TrinityCore data. `source` says where the runtime reads the
-- value from; `item_mod_type` is the `ITEM_MOD_*` id for `source = 'item_mod'`
-- (0 = the key has no direct item stat and is fed from another source).
CREATE TABLE IF NOT EXISTS `bot_gear_stat_map` (
  `stat_key`      VARCHAR(32)      NOT NULL,
  `source`        VARCHAR(16)      NOT NULL,
  `item_mod_type` SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  `comment`       VARCHAR(64)      NOT NULL DEFAULT '',
  PRIMARY KEY (`stat_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

DELETE FROM `bot_gear_stat_map`;
INSERT INTO `bot_gear_stat_map` (`stat_key`, `source`, `item_mod_type`, `comment`) VALUES
('STRENGTH',               'item_mod',  4, 'ITEM_MOD_STRENGTH'),
('AGILITY',                'item_mod',  3, 'ITEM_MOD_AGILITY'),
('INTELLECT',              'item_mod',  5, 'ITEM_MOD_INTELLECT'),
('STAMINA',                'item_mod',  7, 'ITEM_MOD_STAMINA'),
('CRIT',                   'item_mod', 32, 'ITEM_MOD_CRIT_RATING'),
('HASTE',                  'item_mod', 36, 'ITEM_MOD_HASTE_RATING'),
('MASTERY',                'item_mod', 49, 'ITEM_MOD_MASTERY_RATING'),
('VERSATILITY',            'item_mod', 40, 'ITEM_MOD_VERSATILITY'),
('ATTACK_POWER',           'item_mod', 38, 'ITEM_MOD_ATTACK_POWER'),
('SPELL_POWER',            'item_mod', 45, 'ITEM_MOD_SPELL_POWER'),
('LIFESTEAL',              'item_mod',  0, 'no ITEM_MOD on this branch; weight is inert'),
('ARMOR',                  'armor',     0, 'ItemTemplate::Armor'),
('DAMAGE_PER_SECOND',      'dps',       0, 'dmg_min1/dmg_max1 + Delay'),
('DAMAGE_PER_SECOND_OFFHAND','dps_offhand', 0, 'off-hand weapon DPS'),
('EMPTY_SOCKET_DOMINATION','socket',    0, 'socketColor_1..3'),
('EMPTY_SOCKET_PRISMATIC', 'socket',    0, 'socketColor_1..3');

-- Zygor item type key -> ItemClass/ItemSubClass/InventoryType. `inventory_type`
-- 0 means "any" (the runtime only matches the subclass); MISCARM is an off-hand
-- frill, i.e. armor/miscellaneous in the holdable slot.
CREATE TABLE IF NOT EXISTS `bot_gear_itemtype_map` (
  `item_key`       VARCHAR(16)      NOT NULL,
  `item_class`     TINYINT UNSIGNED NOT NULL,
  `item_subclass`  SMALLINT UNSIGNED NOT NULL,
  `inventory_type` TINYINT UNSIGNED NOT NULL DEFAULT 0,
  `comment`        VARCHAR(48)      NOT NULL DEFAULT '',
  PRIMARY KEY (`item_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

DELETE FROM `bot_gear_itemtype_map`;
INSERT INTO `bot_gear_itemtype_map` (`item_key`, `item_class`, `item_subclass`, `inventory_type`, `comment`) VALUES
('CLOTH',      4, 1,  0, 'ITEM_SUBCLASS_ARMOR_CLOTH'),
('LEATHER',    4, 2,  0, 'ITEM_SUBCLASS_ARMOR_LEATHER'),
('MAIL',       4, 3,  0, 'ITEM_SUBCLASS_ARMOR_MAIL'),
('PLATE',      4, 4,  0, 'ITEM_SUBCLASS_ARMOR_PLATE'),
('SHIELD',     4, 6,  0, 'ITEM_SUBCLASS_ARMOR_SHIELD'),
('MISCARM',    4, 0, 23, 'armor/misc off-hand (INVTYPE_HOLDABLE)'),
('AXE',        2, 0,  0, 'ITEM_SUBCLASS_WEAPON_AXE (1h)'),
('TH_AXE',     2, 1,  0, 'ITEM_SUBCLASS_WEAPON_AXE2'),
('MACE',       2, 4,  0, 'ITEM_SUBCLASS_WEAPON_MACE (1h)'),
('TH_MACE',    2, 5,  0, 'ITEM_SUBCLASS_WEAPON_MACE2'),
('SWORD',      2, 7,  0, 'ITEM_SUBCLASS_WEAPON_SWORD (1h)'),
('TH_SWORD',   2, 8,  0, 'ITEM_SUBCLASS_WEAPON_SWORD2'),
('DAGGER',     2, 15, 0, 'ITEM_SUBCLASS_WEAPON_DAGGER'),
('FIST',       2, 13, 0, 'ITEM_SUBCLASS_WEAPON_FIST_WEAPON'),
('WARGLAIVE',  2, 9,  0, 'ITEM_SUBCLASS_WEAPON_WARGLAIVES'),
('TH_POLE',    2, 6,  0, 'ITEM_SUBCLASS_WEAPON_POLEARM'),
('TH_STAFF',   2, 10, 0, 'ITEM_SUBCLASS_WEAPON_STAFF'),
('BOW',        2, 2,  0, 'ITEM_SUBCLASS_WEAPON_BOW'),
('GUN',        2, 3,  0, 'ITEM_SUBCLASS_WEAPON_GUN'),
('CROSSBOW',   2, 18, 0, 'ITEM_SUBCLASS_WEAPON_CROSSBOW'),
('WAND',       2, 19, 0, 'ITEM_SUBCLASS_WEAPON_WAND');
