-- Dragonflight normal-dungeon creatures resolve a max-level content tuning,
-- so every viewer below the cap is clamped up to level 70 (the client draws "Level ??", and the
-- damage multipliers are 1.0 - the creature hits a level-16 player with its level-70 damage).
-- Mechanism (observed live with `.bots scaling Quiver Shank 196102` in map 2515, The Azure Vault,
-- rev 880d1ba7317f):
-- Creature 'Conjured Lasher' (entry 196102, ...): spawn level 70, content tuning 2156
-- 'Quiver' level 16 ... spawn tuning 2156 -> viewer tuning 2156, band [70..70] -> level 70,
-- hp x1.000, dmg x1.000, armor x1.000
-- 'Shank' level 15 ... level 70, 'Botwarrior' level 30 ... level 70
-- `Creature::ApplyLevelScaling` (Creature.cpp:3122) takes the tuning from the creature's own
-- `creature_template_difficulty` row for the map's difficulty before it ever looks at the map's
-- `MapDifficulty`; `GetLevelForTarget` (Creature.cpp:3230) then clamps the *viewer's* level into
-- that band. 2156/2157/2555 are the max-level tunings (MinLevel = MaxLevel = 70) and they carry no
-- `ConditionalContentTuning` redirect, so nothing rescues a low-level viewer.
-- The per-dungeon normal bands do exist and do redirect under Chromie Time (flags[0] bit 0):
-- ContentTuning 2939 The Azure Vault [35..70] -> 2912 [10..previous-expansion max]
-- ContentTuning 2940 Algeth'ar Academy [45..70] -> 2911 [10..previous-expansion max]
-- ContentTuning 2938 Uldaman: Legacy of Tyr [25..70] -> 2912 [10..previous-expansion max]
-- and TDB already uses exactly this shape for the fourth DF dungeon that has spawns
-- (Ruby Life Pools, map 2521: difficulty 1 -> 2548 [10..70] -> 2912). Three of the four dungeons
-- kept the max-level tuning instead (2451: 176 rows at 2555, 2515: 215 at 2156 + 3 at 2157,
-- 2526: 186 at 2157).
-- The player-facing numbers come out of the same projection: `Unit::DealDamageMods` scales the
-- creature's outgoing damage by `attacker->GetDamageMultiplierForTarget(victim)` (Unit.cpp:815) and
-- `Unit::DealDamage` divides the damage it takes by `victim->GetHealthMultiplierForTarget(attacker)`
-- (Unit.cpp:830), both of which are `GetLevelForTarget`-derived - so a correct band fixes the
-- damage the player takes as well as the level drawn.
-- Difficulty 2 (Heroic) has no row of its own for most of these creatures and reaches the tuning
-- through `DifficultyEntry(2)->FallbackDifficultyID = 1` (`CreatureTemplate::GetDifficulty`,
-- Creature.cpp:252). The tuning of the difficulty-1 row is therefore materialized as an explicit
-- difficulty-2 row first, so Heroic keeps exactly the values it resolves before this file runs
-- (2156/2157/2555) and only Normal changes. Idempotent: the INSERT is IGNORE-keyed on the
-- (Entry, DifficultyID) primary key and the UPDATE no longer matches once it has run.
-- Not touched: `creature_template_difficulty` rows for DIFFICULTY_NONE (0) - no creature here has a
-- spawn with difficulty 0 - and magic-tuner rows (81/1279) whose bands already scale to the viewer.

DELETE FROM `creature_template_difficulty` WHERE `DifficultyID`=2 AND `Entry` IN (190517, 194602, 194618, 194712, 194713, 194714, 194715, 195432, 195434, 195564, 195569, 195638, 196205, 196211, 196693, 197081, 197643, 198422, 199545);
INSERT INTO `creature_template_difficulty` (`Entry`, `DifficultyID`, `LevelScalingDeltaMin`, `LevelScalingDeltaMax`, `ContentTuningID`, `HealthScalingExpansion`, `HealthModifier`, `CreatureDifficultyID`, `TypeFlags`, `TypeFlags2`, `StaticFlags1`, `StaticFlags3`, `VerifiedBuild`) VALUES
(190517, 2, 0, 0, 2156, 9, 1, 218713, 1627390992, 117440534, 0, 0, 47187),
(194602, 2, 0, 0, 2156, 9, 1, 222835, 1610612752, 117440582, 0, 33554432, 47187),
(194618, 2, 0, 0, 2156, 9, 1, 222851, 1610612752, 117440582, 0, 33554432, 47187),
(194712, 2, 0, 0, 2156, 9, 1, 222945, 1610612752, 117440582, 0, 33554432, 47187),
(194713, 2, 0, 0, 2156, 9, 1, 222946, 1610612752, 117440582, 0, 33554432, 47187),
(194714, 2, 0, 0, 2156, 9, 1, 222947, 1610612752, 117440582, 0, 33554432, 47187),
(194715, 2, 0, 0, 2156, 9, 1, 222948, 1610612752, 117440582, 0, 33554432, 47187),
(195432, 2, 0, 0, 2156, 9, 1, 223672, 1610612752, 117440582, 0, 33554432, 47187),
(195434, 2, 0, 0, 2156, 9, 1, 223674, 1610612752, 117440582, 0, 33554432, 47187),
(195564, 2, 0, 0, 2157, 9, 1, 223805, 1610612752, 117440518, 0, 0, 47187),
(195569, 2, 0, 0, 2157, 9, 1, 223810, 1610612752, 117440518, 536870912, 0, 47187),
(195638, 2, 0, 0, 2156, 9, 1, 223883, 16778240, 16, 0, 0, 47187),
(196205, 2, 0, 0, 2156, 9, 1, 224473, 16778240, 16, 0, 0, 47187),
(196211, 2, 0, 0, 2156, 9, 1, 224479, 16778240, 16, 536871168, 0, 47187),
(196693, 2, 0, 0, 2157, 9, 1, 224973, 1610612752, 117440710, 0, 33554432, 47187),
(197081, 2, 2, 2, 2156, 9, 100, 225367, 4, 0, 0, 0, 47187),
(197643, 2, 0, 0, 2156, 9, 1, 225989, 0, 128, 536871168, 33554432, 47187),
(198422, 2, 0, 0, 2156, 9, 1, 226798, 1627390992, 117440534, 0, 0, 47187),
(199545, 2, 0, 0, 2156, 9, 1, 227993, 1610612752, 117440582, 0, 33554432, 47187);
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=184018 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=184019 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=184020 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=184022 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=184107 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=184124 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=184130 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=184131 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=184132 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=184134 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=184300 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=184301 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=184319 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=184331 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=184335 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=184422 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=184580 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=184581 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=184582 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=186107 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=186420 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=186465 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=189649 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=191311 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=191459 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=191910 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=191911 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=193299 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=193530 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=193554 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=193777 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=195343 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=195344 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=195508 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2938 WHERE `Entry`=195511 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=187287 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=189667 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=189668 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=191610 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=191932 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=191933 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=191935 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=191936 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=192680 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=192864 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=193033 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=195416 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=195564 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=195569 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=195587 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=196044 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=196045 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=196200 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=196202 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=196203 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=196576 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=196577 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=196671 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=196694 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=196798 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=196864 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=196865 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=196866 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=196868 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=196869 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=196947 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=196974 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=196977 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=196978 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=196979 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=196981 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=197219 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=197398 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=197406 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=197802 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=197882 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=197904 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=197905 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2940 WHERE `Entry`=199677 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2939 WHERE `Entry`=190517 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2939 WHERE `Entry`=194602 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2939 WHERE `Entry`=194618 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2939 WHERE `Entry`=194712 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2939 WHERE `Entry`=194713 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2939 WHERE `Entry`=194714 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2939 WHERE `Entry`=194715 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2939 WHERE `Entry`=195432 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2939 WHERE `Entry`=195434 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2939 WHERE `Entry`=195638 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2939 WHERE `Entry`=196205 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2939 WHERE `Entry`=196211 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2939 WHERE `Entry`=196693 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2939 WHERE `Entry`=197081 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2939 WHERE `Entry`=197643 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2939 WHERE `Entry`=198422 AND `DifficultyID`=1;
UPDATE `creature_template_difficulty` SET `ContentTuningID`=2939 WHERE `Entry`=199545 AND `DifficultyID`=1;
