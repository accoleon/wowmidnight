strategy native
spec 253
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_hunter.dsl

# out of combat: 982 Revive Pet when no living pet is out (2.5 s cast, 35 focus; in combat the shots spend the focus first, so the pet stayed dead). With no dead pet the core refuses it SPELL_FAILED_BAD_TARGETS and 883 below calls the living one
when knows(982) and not in_combat and not is_moving and not movement_is_mounted and not has_pet and ready(982) -> cast 982
# out of combat: 883 Call Pet 1 when no living pet is out
when knows(883) and not in_combat and not movement_is_mounted and not has_pet and ready(883) -> cast 883
# out of combat: 136 Mend Pet on a hurt pet before the next pull
when knows(136) and not in_combat and has_pet and pet_hp_pct <= 80 and not find_pet_aura(136) and ready(136) -> cast 136

# step 0: 147362 Counter Shot
when knows(147362) and self_level >= 18 and ready(147362) and victim and in_combat and interruptible_caster -> cast 147362 victim
# step 1: 109304 Exhilaration
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(109304) and self_level >= 10 and ready(109304) and in_combat and self_deadly and not has_aura(109304) -> cast 109304 self
when knows(109304) and self_level >= 10 and ready(109304) and in_combat and self_hp_pct <= 45 -> cast 109304 self
# Survival of the Fittest 264735 (damage taken reduced for 6 s): on the bot's own deadly projection, and in a raid on the encounter's
# raid damage event (raid_cooldown_window).
when knows(264735) and ready(264735) and in_combat and not has_aura(264735) and (self_deadly or (group_members >= 10 and raid_cooldown_window)) -> cast 264735 self
# 136 Mend Pet on the pet at half health in combat
when knows(136) and in_combat and has_pet and pet_hp_pct <= 50 and not find_pet_aura(136) and ready(136) -> cast 136
# step 2: 982 Revive Pet
when knows(982) and self_level >= 10 and ready(982) and in_combat and not has_pet and not own_aura_up(982) and not weapon_imbued(982) and not poison_class_up(982) and not heal_not_needed(982) and not dot_still_running(982) -> cast 982
# step 3: 883 Call Pet 1
when knows(883) and self_level >= 10 and ready(883) and in_combat and not has_pet and not own_aura_up(883) and not weapon_imbued(883) and not poison_class_up(883) and not heal_not_needed(883) and not dot_still_running(883) -> cast 883
# step 4: 19574 Bestial Wrath
when knows(19574) and self_level >= 20 and ready(19574) and in_combat and not own_aura_up(19574) and not weapon_imbued(19574) and not poison_class_up(19574) and not heal_not_needed(19574) and not dot_still_running(19574) -> cast 19574
# 321530 Bloodshed: the pet's bleed on the victim (the shot's script makes the pet cast 321538), on cooldown
when knows(321530) and ready(321530) and in_combat and has_pet and victim -> cast 321530
# step 5: 1264359 Wild Thrash: the pet's area attack (35 Focus), its bonus from 2 enemies; on one target the Focus goes to Kill Command and Cobra Shot
when knows(1264359) and self_level >= 10 and ready(1264359) and in_combat and victim and target_enemies_within(8) >= 2 and not own_aura_up(1264359) and not weapon_imbued(1264359) and not poison_class_up(1264359) and not heal_not_needed(1264359) and not dot_still_running(1264359) -> cast 1264359
# step 6: 466930 Black Arrow
when knows(466930) and self_level >= 10 and ready(466930) and in_combat and not own_aura_up(466930) and not weapon_imbued(466930) and not poison_class_up(466930) and not heal_not_needed(466930) and not dot_still_running(466930) -> cast 466930
# step 7: 34026 Kill Command
when knows(34026) and self_level >= 10 and ready(34026) and in_combat and not own_aura_up(34026) and not weapon_imbued(34026) and not poison_class_up(34026) and not heal_not_needed(34026) and not dot_still_running(34026) -> cast 34026
# step 8: 217200 Barbed Shot
when knows(217200) and self_level >= 12 and ready(217200) and in_combat and not own_aura_up(217200) and not weapon_imbued(217200) and not poison_class_up(217200) and not heal_not_needed(217200) and not dot_still_running(217200) -> cast 217200
# step 9: 185358 Arcane Shot
when knows(185358) and self_level >= 10 and ready(185358) and in_combat and not own_aura_up(185358) and not weapon_imbued(185358) and not poison_class_up(185358) and not heal_not_needed(185358) and not dot_still_running(185358) -> cast 185358
# step 10: 56641 Steady Shot
when knows(56641) and self_level >= 10 and ready(56641) and in_combat and not own_aura_up(56641) and not weapon_imbued(56641) and not poison_class_up(56641) and not heal_not_needed(56641) and not dot_still_running(56641) -> cast 56641
