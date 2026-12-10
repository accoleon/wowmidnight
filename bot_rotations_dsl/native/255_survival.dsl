strategy native
spec 255
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/leaving_hunter.dsl

# out of combat: 982 Revive Pet when no living pet is out (2.5 s cast, 35 focus; in combat the shots spend the focus first, so the pet stayed dead). With no dead pet the core refuses it SPELL_FAILED_BAD_TARGETS and 883 below calls the living one
when knows(982) and not in_combat and not is_moving and not movement_is_mounted and not has_pet and ready(982) -> cast 982
# out of combat: 883 Call Pet 1 when no living pet is out
when knows(883) and not in_combat and not movement_is_mounted and not has_pet and ready(883) -> cast 883
# out of combat: 136 Mend Pet on a hurt pet before the next pull
when knows(136) and not in_combat and has_pet and pet_hp_pct <= 80 and not find_pet_aura(136) and ready(136) -> cast 136

# step 0: 147362 Counter Shot
when knows(147362) and self_level >= 18 and ready(147362) and victim and in_combat and interruptible_caster -> cast 147362 victim
# An encounter's walking add (it walks to where it must not arrive): slowed, rooted or stunned before the damage.
when knows(5116) and ready(5116) and in_combat and victim and victim_walking_add and not victim_slowed and not target_aura(5116) -> cast 5116 victim
# step 1: 109304 Exhilaration
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(109304) and self_level >= 10 and ready(109304) and in_combat and self_deadly and not has_aura(109304) -> cast 109304 self
when knows(109304) and self_level >= 10 and ready(109304) and in_combat and self_hp_pct <= 45 -> cast 109304 self
# 136 Mend Pet on the pet at half health in combat
when knows(136) and in_combat and has_pet and pet_hp_pct <= 50 and not find_pet_aura(136) and ready(136) -> cast 136
# step 2: 982 Revive Pet
when knows(982) and self_level >= 10 and ready(982) and in_combat and not has_pet and not own_aura_up(982) and not weapon_imbued(982) and not poison_class_up(982) and not heal_not_needed(982) and not dot_still_running(982) -> cast 982
# step 3: 883 Call Pet 1
when knows(883) and self_level >= 10 and ready(883) and in_combat and not has_pet and not own_aura_up(883) and not weapon_imbued(883) and not poison_class_up(883) and not heal_not_needed(883) and not dot_still_running(883) -> cast 883
# step 4: 1250646 Takedown
when knows(1250646) and self_level >= 10 and ready(1250646) and in_combat and not own_aura_up(1250646) and not weapon_imbued(1250646) and not poison_class_up(1250646) and not heal_not_needed(1250646) and not dot_still_running(1250646) -> cast 1250646
# step 5: 259489 Kill Command
when knows(259489) and self_level >= 11 and ready(259489) and in_combat and not own_aura_up(259489) and not weapon_imbued(259489) and not poison_class_up(259489) and not heal_not_needed(259489) and not dot_still_running(259489) -> cast 259489
# step 6: 1261193 Boomstick
when knows(1261193) and self_level >= 10 and ready(1261193) and in_combat and not own_aura_up(1261193) and not weapon_imbued(1261193) and not poison_class_up(1261193) and not heal_not_needed(1261193) and not dot_still_running(1261193) -> cast 1261193
# step 7: 1251592 Flamefang Pitch
when knows(1251592) and self_level >= 10 and ready(1251592) and in_combat and not own_aura_up(1251592) and not weapon_imbued(1251592) and not poison_class_up(1251592) and not heal_not_needed(1251592) and not dot_still_running(1251592) -> cast 1251592
# step 8: 259495 Wildfire Bomb
when knows(259495) and self_level >= 20 and ready(259495) and in_combat and not own_aura_up(259495) and not weapon_imbued(259495) and not poison_class_up(259495) and not heal_not_needed(259495) and not dot_still_running(259495) -> cast 259495
# step 9: 186270 Raptor Strike
when knows(186270) and self_level >= 10 and ready(186270) and in_combat and not own_aura_up(186270) and not weapon_imbued(186270) and not poison_class_up(186270) and not heal_not_needed(186270) and not dot_still_running(186270) -> cast 186270
# step 10: 185358 Arcane Shot
when knows(185358) and self_level >= 10 and ready(185358) and in_combat and not own_aura_up(185358) and not weapon_imbued(185358) and not poison_class_up(185358) and not heal_not_needed(185358) and not dot_still_running(185358) -> cast 185358
# step 11: 56641 Steady Shot
when knows(56641) and self_level >= 10 and ready(56641) and in_combat and not own_aura_up(56641) and not weapon_imbued(56641) and not poison_class_up(56641) and not heal_not_needed(56641) and not dot_still_running(56641) -> cast 56641
