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
# An encounter's walking add (it walks to where it must not arrive): slowed, rooted or stunned before the damage.
when knows(334275) and ready(334275) and in_combat and victim and victim_walking_add and not victim_slowed and not target_aura(334275) -> cast 334275 victim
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
# Agony and Corruption (Wither 445474) refresh from their auras; Unstable Affliction spends
# Soul Shards on one target; Seed of Corruption only on 3+ targets; Shadow Bolt fills.
when knows(980) and ready(980) and in_combat and target_aura_remaining(980) <= 5400 -> cast 980
when knows(172) and ready(172) and in_combat and target_aura_remaining(445474) <= 4000 and target_aura_remaining(146739) <= 4000 -> cast 172
# While the bot moves the cast-time spells (Unstable Affliction, Haunt, Shadow Bolt) cannot start: the instants
# fill - Agony and Wither refreshed early (inside their last 8 s) rather than the global cooldown going unused.
when is_moving and knows(980) and ready(980) and in_combat and target_aura_remaining(980) <= 8000 -> cast 980
when is_moving and knows(172) and ready(172) and in_combat and target_aura_remaining(445474) <= 8000 and target_aura_remaining(146739) <= 8000 -> cast 172
when knows(1259790) and ready(1259790) and in_combat and affordable(1259790) -> cast 1259790
when knows(48181) and ready(48181) and in_combat and not own_aura_up(48181) and not weapon_imbued(48181) and not poison_class_up(48181) and not heal_not_needed(48181) and not dot_still_running(48181) -> cast 48181
when knows(442726) and ready(442726) and in_combat and not own_aura_up(442726) and not weapon_imbued(442726) and not poison_class_up(442726) and not heal_not_needed(442726) and not dot_still_running(442726) -> cast 442726
when knows(205180) and ready(205180) and in_combat and not own_aura_up(205180) and not weapon_imbued(205180) and not poison_class_up(205180) and not heal_not_needed(205180) and not dot_still_running(205180) -> cast 205180
when knows(1257052) and ready(1257052) and in_combat and not own_aura_up(1257052) and not weapon_imbued(1257052) and not poison_class_up(1257052) and not heal_not_needed(1257052) and not dot_still_running(1257052) -> cast 1257052
when knows(27243) and ready(27243) and in_combat and affordable(27243) and target_enemies_within(10) >= 3 and not own_aura_up(27243) -> cast 27243
# Shadow Bolt's button: Drain Soul 198590 with the Drain Soul talent 388667, Malefic Grasp 1261153 while Darkglare is out
# (Malefic Grasp 1261149); the cast resolves the override.
when knows(686) and ready(686) and in_combat -> cast 686
