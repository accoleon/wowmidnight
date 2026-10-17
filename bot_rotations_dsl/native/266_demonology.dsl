strategy native
spec 266
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 11 step(s), 1 condition row(s)) by
# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.
# From here this FILE is the source: tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never
# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.

include _shared/recovery.dsl

# step 0: 104773 Unending Resolve
when knows(104773) and self_level >= 4 and ready(104773) and in_combat and self_hp_pct <= 35 -> cast 104773 self
# step 1: 30146 Summon Felguard
when knows(30146) and self_level >= 10 and ready(30146) and in_combat and not own_aura_up(30146) and not weapon_imbued(30146) and not poison_class_up(30146) and not heal_not_needed(30146) and not dot_still_running(30146) -> cast 30146
# step 2: 691 Summon Felhunter
when knows(691) and self_level >= 23 and ready(691) and in_combat and not own_aura_up(691) and not weapon_imbued(691) and not poison_class_up(691) and not heal_not_needed(691) and not dot_still_running(691) -> cast 691
# step 3: 688 Summon Imp
when knows(688) and self_level >= 3 and ready(688) and in_combat and not own_aura_up(688) and not weapon_imbued(688) and not poison_class_up(688) and not heal_not_needed(688) and not dot_still_running(688) -> cast 688
# step 4: 264119 Summon Vilefiend
when knows(264119) and self_level >= 10 and ready(264119) and in_combat and not own_aura_up(264119) and not weapon_imbued(264119) and not poison_class_up(264119) and not heal_not_needed(264119) and not dot_still_running(264119) -> cast 264119
# step 5: 104316 Call Dreadstalkers
when knows(104316) and self_level >= 10 and ready(104316) and in_combat and not own_aura_up(104316) and not weapon_imbued(104316) and not poison_class_up(104316) and not heal_not_needed(104316) and not dot_still_running(104316) -> cast 104316
# step 6: 105174 Hand of Gul'dan
when knows(105174) and self_level >= 10 and ready(105174) and in_combat and not own_aura_up(105174) and not weapon_imbued(105174) and not poison_class_up(105174) and not heal_not_needed(105174) and not dot_still_running(105174) -> cast 105174
# step 7: 686 Shadow Bolt
when knows(686) and self_level >= 1 and ready(686) and in_combat and not own_aura_up(686) and not weapon_imbued(686) and not poison_class_up(686) and not heal_not_needed(686) and not dot_still_running(686) -> cast 686
# step 8: 265187 Summon Demonic Tyrant
when knows(265187) and self_level >= 10 and ready(265187) and in_combat and not own_aura_up(265187) and not weapon_imbued(265187) and not poison_class_up(265187) and not heal_not_needed(265187) and not dot_still_running(265187) -> cast 265187
# step 9: 264178 Demonbolt
when knows(264178) and self_level >= 10 and ready(264178) and in_combat and not own_aura_up(264178) and not weapon_imbued(264178) and not poison_class_up(264178) and not heal_not_needed(264178) and not dot_still_running(264178) -> cast 264178
# step 10: 264130 Power Siphon
when knows(264130) and self_level >= 10 and ready(264130) and in_combat and not own_aura_up(264130) and not weapon_imbued(264130) and not poison_class_up(264130) and not heal_not_needed(264130) and not dot_still_running(264130) -> cast 264130
