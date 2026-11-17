strategy native
spec 64
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/leaving_mage.dsl
#
# Conjured items (roadmap item 668, 471 Phase 4a): inside a rest, with no food or drink in the bags,
# conjure some - 190336 casts 116136 solo (Conjured Mana Pudding 80610, food and drink at once) and
# the recovery rules above then use it. Only inside a rest (user 2026-10-27): the rest holds the bot
# still for the 3 s cast.
when not in_combat and not is_moving and resting and enemies_within(15) == 0 and (carries(food) == 0 or carries(drink) == 0) and knows(190336) and ready(190336) -> cast 190336 self
#
# Party table (roadmap item 869, 471 Phase 4b): at an LFG run's first gather, before the first pull,
# place the Refreshment Table - in a group 190336 casts 167145 (GO 233282, 50 charges, party only),
# and the dungeon manager has each member take its Conjured Mana Bun 113509 from it. `first_gather`
# turns false once this bot has placed its object for the run, so the table goes down once per run.
when first_gather and not in_combat and not is_moving and enemies_within(15) == 0 and knows(190336) and ready(190336) -> cast 190336 self

# step 0: 2139 Counterspell
when knows(2139) and self_level >= 7 and ready(2139) and victim and in_combat and interruptible_caster -> cast 2139 victim
# step 1: 45438 Ice Block
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(45438) and self_level >= 10 and ready(45438) and in_combat and self_deadly and not has_aura(45438) -> cast 45438 self
when knows(45438) and self_level >= 10 and ready(45438) and in_combat and self_hp_pct <= 25 -> cast 45438 self
# step 2: 30455 Ice Lance
when knows(30455) and self_level >= 10 and ready(30455) and victim and in_combat and has_aura(44544) and aura_stacks(44544) >= 2 -> cast 30455 victim
# step 3: 1459 Arcane Intellect
when knows(1459) and self_level >= 8 and ready(1459) and in_combat and not own_aura_up(1459) and not weapon_imbued(1459) and not poison_class_up(1459) and not heal_not_needed(1459) and not dot_still_running(1459) -> cast 1459
# step 4: 205021 Ray of Frost
when knows(205021) and self_level >= 10 and ready(205021) and in_combat and not own_aura_up(205021) and not weapon_imbued(205021) and not poison_class_up(205021) and not heal_not_needed(205021) and not dot_still_running(205021) -> cast 205021
# step 5: 84714 Frozen Orb
when knows(84714) and self_level >= 10 and ready(84714) and in_combat and not own_aura_up(84714) and not weapon_imbued(84714) and not poison_class_up(84714) and not heal_not_needed(84714) and not dot_still_running(84714) -> cast 84714
# step 6: 190356 Blizzard
when knows(190356) and self_level >= 12 and ready(190356) and victim and in_combat and target_enemies_within(10) >= 2 -> cast 190356 victim
# step 7: 199786 Glacial Spike
when knows(199786) and self_level >= 10 and ready(199786) and victim and in_combat and has_aura(1222865) -> cast 199786 victim
# step 8: 116 Frostbolt
when knows(116) and self_level >= 1 and ready(116) and in_combat and not own_aura_up(116) and not weapon_imbued(116) and not poison_class_up(116) and not heal_not_needed(116) and not dot_still_running(116) -> cast 116
# step 9: 44614 Flurry
when knows(44614) and self_level >= 19 and ready(44614) and in_combat and not own_aura_up(44614) and not weapon_imbued(44614) and not poison_class_up(44614) and not heal_not_needed(44614) and not dot_still_running(44614) -> cast 44614
