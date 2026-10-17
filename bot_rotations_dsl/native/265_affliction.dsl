strategy native
spec 265
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 13 step(s), 1 condition row(s)) by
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
