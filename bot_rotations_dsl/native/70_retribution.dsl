strategy native
spec 70
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/leaving_paladin.dsl

# 1. Devotion Aura 465 stays up in and out of combat: the paladin aura is a permanent self-buff that a
#    death or a cancelled aura removes, and nothing else in this rotation recasts it.
when knows(465) and ready(465) and not has_aura(465) -> cast 465 self

# step 0: 96231 Rebuke
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role == tank` is the same test the deleted switch used.
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(96231) and self_level >= 27 and ready(96231) and victim and in_combat and interruptible_caster -> cast 96231 victim
# An encounter's walking add (it walks to where it must not arrive): slowed, rooted or stunned before the damage.
when knows(853) and ready(853) and in_combat and victim and victim_walking_add and not target_aura(853) -> cast 853 victim
# step 1: 498 Divine Protection
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(498) and self_level >= 26 and ready(498) and in_combat and self_deadly and not has_aura(498) -> cast 498 self
when knows(498) and self_level >= 26 and ready(498) and in_combat and self_hp_pct <= 35 -> cast 498 self
# Solo self-heals: Lay on Hands 633 on the bot at 20% health (not under Forbearance 25771), then Word of Glory 85673 on
# the bot at 50% health with 3 Holy Power, ahead of the Templar's Verdict 85256 / Divine Storm 53385 spenders.
when in_combat and knows(633) and self_hp_pct <= 20 and not has_aura(25771) and ready(633) -> cast 633 self
when in_combat and knows(85673) and self_hp_pct <= 50 and power(9) >= 3 and ready(85673) -> cast 85673 self
# step 2: 31884 Avenging Wrath
when knows(31884) and self_level >= 10 and ready(31884) and in_combat and not own_aura_up(31884) and not weapon_imbued(31884) and not poison_class_up(31884) and not heal_not_needed(31884) and not dot_still_running(31884) -> cast 31884
# step 3: 343527 Execution Sentence
when knows(343527) and self_level >= 10 and ready(343527) and in_combat and not own_aura_up(343527) and not weapon_imbued(343527) and not poison_class_up(343527) and not heal_not_needed(343527) and not dot_still_running(343527) -> cast 343527
# step 4: 255937 Wake of Ashes
when knows(255937) and self_level >= 10 and ready(255937) and in_combat and not own_aura_up(255937) and not weapon_imbued(255937) and not poison_class_up(255937) and not heal_not_needed(255937) and not dot_still_running(255937) -> cast 255937
# step 5: 85256 Templar's Verdict
when knows(85256) and self_level >= 10 and ready(85256) and in_combat and not own_aura_up(85256) and not weapon_imbued(85256) and not poison_class_up(85256) and not heal_not_needed(85256) and not dot_still_running(85256) -> cast 85256
# step 6: 53385 Divine Storm
when knows(53385) and self_level >= 10 and ready(53385) and in_combat and not own_aura_up(53385) and not weapon_imbued(53385) and not poison_class_up(53385) and not heal_not_needed(53385) and not dot_still_running(53385) -> cast 53385
# step 7: 184575 Blade of Justice
when knows(184575) and self_level >= 19 and ready(184575) and in_combat and not own_aura_up(184575) and not weapon_imbued(184575) and not poison_class_up(184575) and not heal_not_needed(184575) and not dot_still_running(184575) -> cast 184575
# step 8: 375576 Divine Toll
when knows(375576) and self_level >= 10 and ready(375576) and in_combat and not own_aura_up(375576) and not weapon_imbued(375576) and not poison_class_up(375576) and not heal_not_needed(375576) and not dot_still_running(375576) -> cast 375576
# step 9: 20271 Judgment
when knows(20271) and self_level >= 10 and ready(20271) and in_combat and not own_aura_up(20271) and not weapon_imbued(20271) and not poison_class_up(20271) and not heal_not_needed(20271) and not dot_still_running(20271) -> cast 20271
# step 10: 35395 Crusader Strike
when knows(35395) and self_level >= 1 and ready(35395) and in_combat and not own_aura_up(35395) and not weapon_imbued(35395) and not poison_class_up(35395) and not heal_not_needed(35395) and not dot_still_running(35395) -> cast 35395
