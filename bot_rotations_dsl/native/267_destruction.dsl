strategy native
spec 267
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 16 step(s), 1 condition row(s)) by
# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.
# From here this FILE is the source: tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never
# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.

include _shared/recovery.dsl

# step 0: 104773 Unending Resolve
when knows(104773) and self_level >= 4 and ready(104773) and in_combat and self_hp_pct <= 35 -> cast 104773 self
# step 1: 691 Summon Felhunter
when knows(691) and self_level >= 23 and ready(691) and in_combat and not own_aura_up(691) and not weapon_imbued(691) and not poison_class_up(691) and not heal_not_needed(691) and not dot_still_running(691) -> cast 691
# step 2: 688 Summon Imp
when knows(688) and self_level >= 3 and ready(688) and in_combat and not own_aura_up(688) and not weapon_imbued(688) and not poison_class_up(688) and not heal_not_needed(688) and not dot_still_running(688) -> cast 688
# step 3: 108503 Grimoire of Sacrifice
when knows(108503) and self_level >= 10 and ready(108503) and in_combat and not own_aura_up(108503) and not weapon_imbued(108503) and not poison_class_up(108503) and not heal_not_needed(108503) and not dot_still_running(108503) -> cast 108503
# step 4: 152108 Cataclysm
when knows(152108) and self_level >= 10 and ready(152108) and in_combat and not own_aura_up(152108) and not weapon_imbued(152108) and not poison_class_up(152108) and not heal_not_needed(152108) and not dot_still_running(152108) -> cast 152108
# step 5: 172 Corruption
when knows(172) and self_level >= 10 and ready(172) and in_combat and not own_aura_up(172) and not weapon_imbued(172) and not poison_class_up(172) and not heal_not_needed(172) and not dot_still_running(172) -> cast 172
# step 6: 686 Shadow Bolt
when knows(686) and self_level >= 1 and ready(686) and in_combat and not own_aura_up(686) and not weapon_imbued(686) and not poison_class_up(686) and not heal_not_needed(686) and not dot_still_running(686) -> cast 686
# step 7: 1122 Summon Infernal
when knows(1122) and self_level >= 10 and ready(1122) and in_combat and not own_aura_up(1122) and not weapon_imbued(1122) and not poison_class_up(1122) and not heal_not_needed(1122) and not dot_still_running(1122) -> cast 1122
# step 8: 442726 Malevolence
when knows(442726) and self_level >= 10 and ready(442726) and in_combat and not own_aura_up(442726) and not weapon_imbued(442726) and not poison_class_up(442726) and not heal_not_needed(442726) and not dot_still_running(442726) -> cast 442726
# step 9: 196447 Channel Demonfire
when knows(196447) and self_level >= 10 and ready(196447) and in_combat and not own_aura_up(196447) and not weapon_imbued(196447) and not poison_class_up(196447) and not heal_not_needed(196447) and not dot_still_running(196447) -> cast 196447
# step 10: 5740 Rain of Fire
when knows(5740) and self_level >= 10 and ready(5740) and in_combat and not own_aura_up(5740) and not weapon_imbued(5740) and not poison_class_up(5740) and not heal_not_needed(5740) and not dot_still_running(5740) -> cast 5740
# step 11: 1214467 Rain of Fire
when knows(1214467) and self_level >= 10 and ready(1214467) and in_combat and not own_aura_up(1214467) and not weapon_imbued(1214467) and not poison_class_up(1214467) and not heal_not_needed(1214467) and not dot_still_running(1214467) -> cast 1214467
# step 12: 6353 Soul Fire
when knows(6353) and self_level >= 10 and ready(6353) and in_combat and not own_aura_up(6353) and not weapon_imbued(6353) and not poison_class_up(6353) and not heal_not_needed(6353) and not dot_still_running(6353) -> cast 6353
# step 13: 17877 Shadowburn
when knows(17877) and self_level >= 10 and ready(17877) and in_combat and not own_aura_up(17877) and not weapon_imbued(17877) and not poison_class_up(17877) and not heal_not_needed(17877) and not dot_still_running(17877) -> cast 17877
# step 14: 17962 Conflagrate
when knows(17962) and self_level >= 10 and ready(17962) and in_combat and not own_aura_up(17962) and not weapon_imbued(17962) and not poison_class_up(17962) and not heal_not_needed(17962) and not dot_still_running(17962) -> cast 17962
# step 15: 116858 Chaos Bolt
when knows(116858) and self_level >= 10 and ready(116858) and in_combat and not own_aura_up(116858) and not weapon_imbued(116858) and not poison_class_up(116858) and not heal_not_needed(116858) and not dot_still_running(116858) -> cast 116858
