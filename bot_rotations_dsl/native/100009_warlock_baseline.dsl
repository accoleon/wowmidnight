strategy native
spec 100009
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/trinkets.dsl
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

# out of combat: 688 Summon Imp when there is no pet
when knows(688) and self_level >= 3 and not in_combat and not is_moving and not movement_is_mounted and ready(688) and not has_pet -> cast 688

# 104773 Unending Resolve when low
when knows(104773) and self_level >= 4 and ready(104773) and in_combat and self_hp_pct <= 35 -> cast 104773 self
# 234153 Drain Life when hurt (channelled; heals the bot)
when knows(234153) and self_level >= 9 and ready(234153) and in_combat and self_hp_pct <= 50 -> cast 234153
# 172 Corruption: the DoT is the triggered aura 146739, so the gate reads that aura
when knows(172) and self_level >= 2 and ready(172) and in_combat and target_aura_remaining(146739) <= 4000 -> cast 172
# step 0: 686 Shadow Bolt
when knows(686) and self_level >= 1 and ready(686) and in_combat and not own_aura_up(686) and not weapon_imbued(686) and not poison_class_up(686) and not heal_not_needed(686) and not dot_still_running(686) -> cast 686
