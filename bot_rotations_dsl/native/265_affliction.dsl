strategy native
spec 265
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/leaving_warlock.dsl
#
# Conjured items (roadmap item 668, 471 Phase 4a): inside a rest, with no healthstone in the bags,
# create one - 6201 casts 23517 (Healthstone 5512), which the in-combat healthstone rule uses. Only
# inside a rest (user 2026-10-27): the rest holds the bot still for the 3 s cast.
when not in_combat and not is_moving and resting and enemies_within(15) == 0 and carries(healthstone) == 0 and knows(6201) and ready(6201) -> cast 6201 self
#
# Soulwell (roadmap item 869, 471 Phase 4b): at an LFG run's first gather, before the first pull,
# create a Soulwell - 29893 (L47) places GO 303148 (party only), whose use-spell 34130 gives the
# member a Healthstone 5512; the dungeon manager has each member take one. `first_gather` turns
# false once this bot has placed its object for the run, so the well goes down once per run.
when first_gather and not in_combat and not is_moving and enemies_within(15) == 0 and knows(29893) and ready(29893) -> cast 29893 self

# out of combat: 691 Summon Felhunter in a party (a tank, or a group in an instance) (pet_is_summon_of: the pet is already a felhunter)
when knows(691) and self_level >= 23 and not in_combat and not is_moving and not movement_is_mounted and ready(691) and not has_aura(196099) and (group_tank or (is_in_instance and group_members >= 2)) and not pet_is_summon_of(691) -> cast 691
# out of combat: 688 Summon Imp in a party (a tank, or a group in an instance: group_tank is a living tank only) below Felhunter's level (the Voidwalker's taunt and area Consuming Shadows pull creatures off the tank)
when knows(688) and not (knows(691) and self_level >= 23) and not in_combat and not is_moving and not movement_is_mounted and ready(688) and not has_aura(196099) and (group_tank or (is_in_instance and group_members >= 2)) and not pet_is_summon_of(688) -> cast 688
# out of combat: 697 Summon Voidwalker out of a party (pet_is_summon_of: the pet is already a voidwalker)
when knows(697) and self_level >= 10 and not in_combat and not is_moving and not movement_is_mounted and ready(697) and not has_aura(196099) and not (group_tank or (is_in_instance and group_members >= 2)) and not pet_is_summon_of(697) -> cast 697

# step 0: 104773 Unending Resolve
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(104773) and self_level >= 4 and ready(104773) and in_combat and self_deadly and not has_aura(104773) -> cast 104773 self
when knows(104773) and self_level >= 4 and ready(104773) and in_combat and self_hp_pct <= 35 -> cast 104773 self
# step 3: 108503 Grimoire of Sacrifice
when knows(108503) and self_level >= 10 and ready(108503) and in_combat and has_pet and not has_aura(196099) -> cast 108503
# step 4: 980 Agony
when knows(980) and self_level >= 10 and ready(980) and in_combat and not own_aura_up(980) and not weapon_imbued(980) and not poison_class_up(980) and not heal_not_needed(980) and not dot_still_running(980) -> cast 980
# step 5: 27243 Seed of Corruption
when knows(27243) and self_level >= 10 and ready(27243) and in_combat and not own_aura_up(27243) and not weapon_imbued(27243) and not poison_class_up(27243) and not heal_not_needed(27243) and not dot_still_running(27243) -> cast 27243
# step 6: 172 Corruption (the DoT is the triggered aura 146739)
when knows(172) and self_level >= 10 and ready(172) and in_combat and target_aura_remaining(146739) <= 4000 -> cast 172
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
