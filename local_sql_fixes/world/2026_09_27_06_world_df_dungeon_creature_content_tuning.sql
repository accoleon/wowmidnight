-- Roadmap item 128: Dragonflight normal-dungeon creatures resolve a max-level content tuning,
-- so every viewer below the cap is clamped up to level 70 (the client draws "Level ??", and the
-- damage multipliers are 1.0 - the creature hits a level-16 player with its level-70 damage).
--
-- Mechanism (observed live with `.bots scaling Quiver Shank 196102` in map 2515, The Azure Vault,
-- rev 880d1ba7317f):
--     Creature 'Conjured Lasher' (entry 196102, ...): spawn level 70, content tuning 2156
--       'Quiver' level 16 ... spawn tuning 2156 -> viewer tuning 2156, band [70..70] -> level 70,
--                                       hp x1.000, dmg x1.000, armor x1.000
--       'Shank'  level 15 ... level 70,  'Botwarrior' level 30 ... level 70
-- `Creature::ApplyLevelScaling` (Creature.cpp:3122) takes the tuning from the creature's own
-- `creature_template_difficulty` row for the map's difficulty before it ever looks at the map's
-- `MapDifficulty`; `GetLevelForTarget` (Creature.cpp:3230) then clamps the *viewer's* level into
-- that band. 2156/2157/2555 are the max-level tunings (MinLevel = MaxLevel = 70) and they carry no
-- `ConditionalContentTuning` redirect, so nothing rescues a low-level viewer.
--
-- The per-dungeon normal bands do exist and do redirect under Chromie Time (flags[0] bit 0):
--     ContentTuning 2939 The Azure Vault      [35..70]  -> 2912 [10..previous-expansion max]
--     ContentTuning 2940 Algeth'ar Academy    [45..70]  -> 2911 [10..previous-expansion max]
--     ContentTuning 2938 Uldaman: Legacy of Tyr [25..70] -> 2912 [10..previous-expansion max]
-- and TDB already uses exactly this shape for the fourth DF dungeon that has spawns
-- (Ruby Life Pools, map 2521: difficulty 1 -> 2548 [10..70] -> 2912). Three of the four dungeons
-- kept the max-level tuning instead (2451: 176 rows at 2555, 2515: 215 at 2156 + 3 at 2157,
-- 2526: 186 at 2157).
--
-- The player-facing numbers come out of the same projection: `Unit::DealDamageMods` scales the
-- creature's outgoing damage by `attacker->GetDamageMultiplierForTarget(victim)` (Unit.cpp:815) and
-- `Unit::DealDamage` divides the damage it takes by `victim->GetHealthMultiplierForTarget(attacker)`
-- (Unit.cpp:830), both of which are `GetLevelForTarget`-derived - so a correct band fixes the
-- damage the player takes as well as the level drawn.
--
-- Difficulty 2 (Heroic) has no row of its own for most of these creatures and reaches the tuning
-- through `DifficultyEntry(2)->FallbackDifficultyID = 1` (`CreatureTemplate::GetDifficulty`,
-- Creature.cpp:252). The tuning of the difficulty-1 row is therefore materialized as an explicit
-- difficulty-2 row first, so Heroic keeps exactly the values it resolves before this file runs
-- (2156/2157/2555) and only Normal changes. Idempotent: the INSERT is IGNORE-keyed on the
-- (Entry, DifficultyID) primary key and the UPDATE no longer matches once it has run.
--
-- Not touched: `creature_template_difficulty` rows for DIFFICULTY_NONE (0) - no creature here has a
-- spawn with difficulty 0 - and magic-tuner rows (81/1279) whose bands already scale to the viewer.

INSERT IGNORE INTO `creature_template_difficulty`
    (`Entry`, `DifficultyID`, `LevelScalingDeltaMin`, `LevelScalingDeltaMax`, `ContentTuningID`, `HealthScalingExpansion`,
     `HealthModifier`, `ManaModifier`, `ArmorModifier`, `DamageModifier`, `CreatureDifficultyID`, `TypeFlags`, `TypeFlags2`, `TypeFlags3`,
     `LootID`, `PickPocketLootID`, `SkinLootID`, `GoldMin`, `GoldMax`,
     `StaticFlags1`, `StaticFlags2`, `StaticFlags3`, `StaticFlags4`, `StaticFlags5`, `StaticFlags6`, `StaticFlags7`, `StaticFlags8`,
     `VerifiedBuild`)
SELECT d.`Entry`, 2, d.`LevelScalingDeltaMin`, d.`LevelScalingDeltaMax`, d.`ContentTuningID`, d.`HealthScalingExpansion`,
       d.`HealthModifier`, d.`ManaModifier`, d.`ArmorModifier`, d.`DamageModifier`, d.`CreatureDifficultyID`, d.`TypeFlags`, d.`TypeFlags2`, d.`TypeFlags3`,
       d.`LootID`, d.`PickPocketLootID`, d.`SkinLootID`, d.`GoldMin`, d.`GoldMax`,
       d.`StaticFlags1`, d.`StaticFlags2`, d.`StaticFlags3`, d.`StaticFlags4`, d.`StaticFlags5`, d.`StaticFlags6`, d.`StaticFlags7`, d.`StaticFlags8`,
       d.`VerifiedBuild`
FROM `creature_template_difficulty` d
JOIN `creature` c ON c.`id` = d.`Entry`
WHERE c.`map` IN (2515, 2526, 2451)
  AND d.`DifficultyID` = 1
  AND d.`ContentTuningID` IN (2156, 2157, 2555);

UPDATE `creature_template_difficulty` d
JOIN `creature` c ON c.`id` = d.`Entry`
SET d.`ContentTuningID` = CASE c.`map` WHEN 2515 THEN 2939 WHEN 2526 THEN 2940 WHEN 2451 THEN 2938 END
WHERE c.`map` IN (2515, 2526, 2451)
  AND d.`DifficultyID` = 1
  AND d.`ContentTuningID` IN (2156, 2157, 2555);
