strategy native
spec 62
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
# step 2: 1459 Arcane Intellect
when knows(1459) and self_level >= 8 and ready(1459) and in_combat and not own_aura_up(1459) and not weapon_imbued(1459) and not poison_class_up(1459) and not heal_not_needed(1459) and not dot_still_running(1459) -> cast 1459
# step 3: 44425 Arcane Barrage
when knows(44425) and self_level >= 11 and ready(44425) and in_combat and not own_aura_up(44425) and not weapon_imbued(44425) and not poison_class_up(44425) and not heal_not_needed(44425) and not dot_still_running(44425) -> cast 44425
# step 4: 321507 Touch of the Magi
when knows(321507) and self_level >= 10 and ready(321507) and in_combat and not own_aura_up(321507) and not weapon_imbued(321507) and not poison_class_up(321507) and not heal_not_needed(321507) and not dot_still_running(321507) -> cast 321507
# step 5: 365350 Arcane Surge
when knows(365350) and self_level >= 10 and ready(365350) and in_combat and not own_aura_up(365350) and not weapon_imbued(365350) and not poison_class_up(365350) and not heal_not_needed(365350) and not dot_still_running(365350) -> cast 365350
# step 6: 5143 Arcane Missiles
when knows(5143) and self_level >= 13 and ready(5143) and in_combat and not own_aura_up(5143) and not weapon_imbued(5143) and not poison_class_up(5143) and not heal_not_needed(5143) and not dot_still_running(5143) -> cast 5143
# step 7: 153626 Arcane Orb
when knows(153626) and self_level >= 10 and ready(153626) and in_combat and not own_aura_up(153626) and not weapon_imbued(153626) and not poison_class_up(153626) and not heal_not_needed(153626) and not dot_still_running(153626) -> cast 153626
# step 8: 12051 Evocation
when knows(12051) and self_level >= 27 and ready(12051) and in_combat and not own_aura_up(12051) and not weapon_imbued(12051) and not poison_class_up(12051) and not heal_not_needed(12051) and not dot_still_running(12051) -> cast 12051
# step 9: 1295924 Prismatic Bolt
when knows(1295924) and self_level >= 10 and ready(1295924) and in_combat and not own_aura_up(1295924) and not weapon_imbued(1295924) and not poison_class_up(1295924) and not heal_not_needed(1295924) and not dot_still_running(1295924) -> cast 1295924
# step 10: 1449 Arcane Explosion - only with an enemy inside its 10-yard radius (SpellEffect 281175, SpellRadius 13)
when knows(1449) and self_level >= 6 and ready(1449) and in_combat and enemies_within(10) >= 1 and not own_aura_up(1449) and not weapon_imbued(1449) and not poison_class_up(1449) and not heal_not_needed(1449) and not dot_still_running(1449) -> cast 1449
# step 11: 30451 Arcane Blast
when knows(30451) and self_level >= 10 and ready(30451) and in_combat and not own_aura_up(30451) and not weapon_imbued(30451) and not poison_class_up(30451) and not heal_not_needed(30451) and not dot_still_running(30451) -> cast 30451
