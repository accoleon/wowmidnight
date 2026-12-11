strategy native
spec 63
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

# The raid haste spell at a raid boss (at least 80 M maximum health; raid finder trash and adds stay under 50 M), while the
# bot carries no exhaustion aura: Sated 57724, Exhaustion 57723, Temporal Displacement 80354, Exhaustion 390435,
# Fatigued 264689, Insanity 95809. Only the group's raid haste caster casts it (`lust_caster`: the first of mage, shaman, evoker
# on the map, none while a member is exhausted), so one cast serves the raid.
when knows(80353) and ready(80353) and in_combat and lust_caster and victim and victim_max_hp >= 80000000 and not (has_aura(57724) or has_aura(57723) or has_aura(80354) or has_aura(390435) or has_aura(264689) or has_aura(95809)) -> cast 80353

include _shared/recovery.dsl
include _shared/trinkets.dsl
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
when knows(1459) and self_level >= 8 and ready(1459) and any(party_members, hp_pct > 0 and distance <= 40 and not has_aura(1459)) and not weapon_imbued(1459) and not poison_class_up(1459) and not heal_not_needed(1459) and not dot_still_running(1459) -> cast 1459
# Item 1317: pack rows - Blazing Barrier, Frost Nova (not with a living group tank) and Arcane Explosion when melee enemies reach the bot.
when knows(235313) and ready(235313) and in_combat and not has_aura(235313) and (melee_attackers_within(8) >= 1 or attackers >= 2 or self_hp_pct <= 80) -> cast 235313 self
when knows(122) and ready(122) and in_combat and not (group_tank and group_tank_hp > 0) and (melee_attackers_within(8) >= 2 or (melee_attackers_within(8) >= 1 and self_hp_pct <= 60)) -> cast 122 self
when knows(1449) and ready(1449) and in_combat and melee_attackers_within(10) >= 3 and self_mana_pct >= 15 -> cast 1449 self
# step 3: 2120 Flamestrike
when knows(2120) and self_level >= 12 and ready(2120) and in_combat and not own_aura_up(2120) and not weapon_imbued(2120) and not poison_class_up(2120) and not heal_not_needed(2120) and not dot_still_running(2120) -> cast 2120
# step 4: 1254851 Flamestrike
when knows(1254851) and self_level >= 12 and ready(1254851) and in_combat and not own_aura_up(1254851) and not weapon_imbued(1254851) and not poison_class_up(1254851) and not heal_not_needed(1254851) and not dot_still_running(1254851) -> cast 1254851
# step 5: 11366 Pyroblast
when knows(11366) and self_level >= 12 and ready(11366) and in_combat and not own_aura_up(11366) and not weapon_imbued(11366) and not poison_class_up(11366) and not heal_not_needed(11366) and not dot_still_running(11366) -> cast 11366
# step 6: 153561 Meteor
when knows(153561) and self_level >= 10 and ready(153561) and in_combat and not own_aura_up(153561) and not weapon_imbued(153561) and not poison_class_up(153561) and not heal_not_needed(153561) and not dot_still_running(153561) -> cast 153561
# step 7: 190319 Combustion
when knows(190319) and self_level >= 29 and ready(190319) and in_combat and not own_aura_up(190319) and not weapon_imbued(190319) and not poison_class_up(190319) and not heal_not_needed(190319) and not dot_still_running(190319) -> cast 190319
# step 8: 108853 Fire Blast
when knows(108853) and self_level >= 32 and ready(108853) and in_combat and not own_aura_up(108853) and not weapon_imbued(108853) and not poison_class_up(108853) and not heal_not_needed(108853) and not dot_still_running(108853) -> cast 108853
# Item 1317: Fire Blast (319836) until the level-32 Fire Blast 108853 replaces it; Arcane Explosion on two melee enemies.
when knows(319836) and not knows(108853) and ready(319836) and victim and in_combat -> cast 319836 victim
when knows(1449) and ready(1449) and in_combat and melee_attackers_within(10) >= 2 and self_mana_pct >= 40 -> cast 1449 self
# step 9: 2948 Scorch
when knows(2948) and self_level >= 13 and ready(2948) and in_combat and not own_aura_up(2948) and not weapon_imbued(2948) and not poison_class_up(2948) and not heal_not_needed(2948) and not dot_still_running(2948) -> cast 2948
# step 10: 431044 Frostfire Bolt
when knows(431044) and self_level >= 10 and ready(431044) and in_combat and not own_aura_up(431044) and not weapon_imbued(431044) and not poison_class_up(431044) and not heal_not_needed(431044) and not dot_still_running(431044) -> cast 431044
# step 11: 133 Fireball
when knows(133) and self_level >= 10 and ready(133) and in_combat and not own_aura_up(133) and not weapon_imbued(133) and not poison_class_up(133) and not heal_not_needed(133) and not dot_still_running(133) -> cast 133
