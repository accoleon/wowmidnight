-- =============================================================================
-- Armor talent hotfixes (Sanctified Plates / Demon Skin / Enduring Torment)
-- =============================================================================
-- Aura 142 (SPELL_AURA_MOD_BASE_RESISTANCE_PCT) with MiscValue1 = 1 (physical).
--
-- ALSO REQUIRES core fix FIX_ARMOR_TALENT_TOTAL_PCT in SpellAuraEffects.cpp:
--   player physical armor % must apply via TOTAL_PCT (item armor is TOTAL_VALUE).
--   Install: python src/install_fix_armor_talent_total_pct.py
--   Or apply: high_prority/fix_armor_talent_total_pct.patch
-- Then rebuild + restart worldserver.
-- Safe to re-run (DELETE + INSERT).
-- =============================================================================

-- Sanctified Plates (402964) - 10% armor at effect index 2
DELETE FROM hotfixes.spell_effect WHERE `ID` = 1052151;
INSERT INTO hotfixes.spell_effect (`ID`, `EffectAura`, `DifficultyID`, `EffectIndex`, `Effect`, `EffectAmplitude`, `EffectAttributes`, `EffectAuraPeriod`, `EffectBonusCoefficient`, `EffectChainAmplitude`, `EffectChainTargets`, `EffectItemType`, `EffectMechanic`, `EffectPointsPerResource`, `EffectPosFacing`, `EffectRealPointsPerLevel`, `EffectTriggerSpell`, `BonusCoefficientFromAP`, `PvpMultiplier`, `Coefficient`, `Variance`, `ResourceCoefficient`, `GroupSizeBasePointsCoefficient`, `EffectBasePoints`, `ScalingClass`, `TargetNodeGraph`, `EffectMiscValue1`, `EffectMiscValue2`, `EffectRadiusIndex1`, `EffectRadiusIndex2`, `EffectSpellClassMask1`, `EffectSpellClassMask2`, `EffectSpellClassMask3`, `EffectSpellClassMask4`, `ImplicitTarget1`, `ImplicitTarget2`, `SpellID`, `VerifiedBuild`) VALUES
(1052151, 142, 0, 2, 6, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 1, 10, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 1, 0, 402964, 63906);

-- Demon Skin (219272) - 45% base at effect index 3 (script may scale by rank)
DELETE FROM hotfixes.spell_effect WHERE `ID` = 1104809;
INSERT INTO hotfixes.spell_effect (`ID`, `EffectAura`, `DifficultyID`, `EffectIndex`, `Effect`, `EffectAmplitude`, `EffectAttributes`, `EffectAuraPeriod`, `EffectBonusCoefficient`, `EffectChainAmplitude`, `EffectChainTargets`, `EffectItemType`, `EffectMechanic`, `EffectPointsPerResource`, `EffectPosFacing`, `EffectRealPointsPerLevel`, `EffectTriggerSpell`, `BonusCoefficientFromAP`, `PvpMultiplier`, `Coefficient`, `Variance`, `ResourceCoefficient`, `GroupSizeBasePointsCoefficient`, `EffectBasePoints`, `ScalingClass`, `TargetNodeGraph`, `EffectMiscValue1`, `EffectMiscValue2`, `EffectRadiusIndex1`, `EffectRadiusIndex2`, `EffectSpellClassMask1`, `EffectSpellClassMask2`, `EffectSpellClassMask3`, `EffectSpellClassMask4`, `ImplicitTarget1`, `ImplicitTarget2`, `SpellID`, `VerifiedBuild`) VALUES
(1104809, 142, 0, 3, 6, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1.29999995232, 0, 0, 0, 1, 45, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 1, 0, 219272, 63906);

-- Enduring Torment (453314) - fix broken aura 218 rows -> 133 / 142
DELETE FROM hotfixes.spell_effect WHERE `ID` IN (1155059, 1155060);
INSERT INTO hotfixes.spell_effect (`ID`, `EffectAura`, `DifficultyID`, `EffectIndex`, `Effect`, `EffectAmplitude`, `EffectAttributes`, `EffectAuraPeriod`, `EffectBonusCoefficient`, `EffectChainAmplitude`, `EffectChainTargets`, `EffectItemType`, `EffectMechanic`, `EffectPointsPerResource`, `EffectPosFacing`, `EffectRealPointsPerLevel`, `EffectTriggerSpell`, `BonusCoefficientFromAP`, `PvpMultiplier`, `Coefficient`, `Variance`, `ResourceCoefficient`, `GroupSizeBasePointsCoefficient`, `EffectBasePoints`, `ScalingClass`, `TargetNodeGraph`, `EffectMiscValue1`, `EffectMiscValue2`, `EffectRadiusIndex1`, `EffectRadiusIndex2`, `EffectSpellClassMask1`, `EffectSpellClassMask2`, `EffectSpellClassMask3`, `EffectSpellClassMask4`, `ImplicitTarget1`, `ImplicitTarget2`, `SpellID`, `VerifiedBuild`) VALUES
(1155059, 133, 0, 2, 6, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 1, 5, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 453314, 63906),
(1155060, 142, 0, 3, 6, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 1, 20, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 1, 0, 453314, 63906);

DELETE FROM hotfixes.hotfix_data WHERE `Id` IN (800017, 800018, 800020, 800021);
INSERT INTO hotfixes.hotfix_data (`Id`, `UniqueId`, `TableHash`, `RecordId`, `Status`, `VerifiedBuild`) VALUES
(800017, 800017, 4030871717, 1052151, 1, 63906),
(800018, 800018, 4030871717, 1104809, 1, 63906),
(800020, 800020, 4030871717, 1155059, 1, 63906),
(800021, 800021, 4030871717, 1155060, 1, 63906);
