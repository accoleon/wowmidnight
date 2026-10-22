strategy native
spec 265
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl

# out of combat: 691 Summon Felhunter in a party with a tank (Spell Lock 19647 marks a felhunter)
when knows(691) and self_level >= 23 and not in_combat and not is_moving and not movement_is_mounted and ready(691) and not has_aura(196099) and group_tank and not pet_has_spell(19647) -> cast 691
# out of combat: 697 Summon Voidwalker otherwise (Suffering 17735 marks a voidwalker)
when knows(697) and self_level >= 10 and not in_combat and not is_moving and not movement_is_mounted and ready(697) and not has_aura(196099) and not (group_tank and self_level >= 23) and (not has_pet or not pet_has_spell(17735)) -> cast 697

# step 0: 104773 Unending Resolve
when knows(104773) and self_level >= 4 and ready(104773) and in_combat and self_hp_pct <= 35 -> cast 104773 self
# step 3: 108503 Grimoire of Sacrifice
when knows(108503) and self_level >= 10 and ready(108503) and in_combat and not own_aura_up(108503) and not weapon_imbued(108503) and not poison_class_up(108503) and not heal_not_needed(108503) and not dot_still_running(108503) -> cast 108503
# step 4: 980 Agony
when knows(980) and self_level >= 10 and ready(980) and in_combat and not own_aura_up(980) and not weapon_imbued(980) and not poison_class_up(980) and not heal_not_needed(980) and not dot_still_running(980) -> cast 980
# step 5: 27243 Seed of Corruption
when knows(27243) and self_level >= 10 and ready(27243) and in_combat and not own_aura_up(27243) and not weapon_imbued(27243) and not poison_class_up(27243) and not heal_not_needed(27243) and not dot_still_running(27243) -> cast 27243
# step 6: 172 Corruption
when knows(172) and self_level >= 10 and ready(172) and in_combat and not own_aura_up(172) and not weapon_imbued(172) and not poison_class_up(172) and not heal_not_needed(172) and not dot_still_running(172) -> cast 172
# step 7: 1259790 Unstable Affliction
when knows(1259790) and self_level >= 10 and ready(1259790) and in_combat and not own_aura_up(1259790) and not weapon_imbued(1259790) and not poison_class_up(1259790) and not heal_not_needed(1259790) and not dot_still_running(1259790) -> cast 1259790
# step 8: 686 Shadow Bolt
when knows(686) and self_level >= 1 and ready(686) and in_combat and not own_aura_up(686) and not weapon_imbued(686) and not poison_class_up(686) and not heal_not_needed(686) and not dot_still_running(686) -> cast 686
# step 9: 48181 Haunt
when knows(48181) and self_level >= 10 and ready(48181) and in_combat and not own_aura_up(48181) and not weapon_imbued(48181) and not poison_class_up(48181) and not heal_not_needed(48181) and not dot_still_running(48181) -> cast 48181
# step 10: 442726 Malevolence
when knows(442726) and self_level >= 10 and ready(442726) and in_combat and not own_aura_up(442726) and not weapon_imbued(442726) and not poison_class_up(442726) and not heal_not_needed(442726) and not dot_still_running(442726) -> cast 442726
# step 11: 1257052 Dark Harvest
when knows(1257052) and self_level >= 10 and ready(1257052) and in_combat and not own_aura_up(1257052) and not weapon_imbued(1257052) and not poison_class_up(1257052) and not heal_not_needed(1257052) and not dot_still_running(1257052) -> cast 1257052
# step 12: 205180 Summon Darkglare
when knows(205180) and self_level >= 10 and ready(205180) and in_combat and not own_aura_up(205180) and not weapon_imbued(205180) and not poison_class_up(205180) and not heal_not_needed(205180) and not dot_still_running(205180) -> cast 205180
