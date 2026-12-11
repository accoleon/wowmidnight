strategy native
spec 259
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_rogue.dsl

# step 0: 1766 Kick
when knows(1766) and self_level >= 6 and ready(1766) and victim and in_combat and interruptible_caster -> cast 1766 victim
# step 1: 5277 Evasion
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(5277) and self_level >= 21 and ready(5277) and in_combat and self_deadly and not has_aura(5277) -> cast 5277 self
when knows(5277) and self_level >= 21 and ready(5277) and in_combat and self_hp_pct <= 35 -> cast 5277 self
# step 2: 2823 Deadly Poison
when knows(2823) and self_level >= 13 and ready(2823) and in_combat and not own_aura_up(2823) and not weapon_imbued(2823) and not poison_class_up(2823) and not heal_not_needed(2823) and not dot_still_running(2823) -> cast 2823
# step 3: 381664 Amplifying Poison
when knows(381664) and self_level >= 10 and ready(381664) and in_combat and not own_aura_up(381664) and not weapon_imbued(381664) and not poison_class_up(381664) and not heal_not_needed(381664) and not dot_still_running(381664) -> cast 381664
# step 4: 8679 Wound Poison
when knows(8679) and self_level >= 23 and ready(8679) and in_combat and not own_aura_up(8679) and not weapon_imbued(8679) and not poison_class_up(8679) and not heal_not_needed(8679) and not dot_still_running(8679) -> cast 8679
# step 5: 315584 Instant Poison
when knows(315584) and self_level >= 10 and ready(315584) and in_combat and not own_aura_up(315584) and not weapon_imbued(315584) and not poison_class_up(315584) and not heal_not_needed(315584) and not dot_still_running(315584) -> cast 315584
# step 6: 381637 Atrophic Poison
when knows(381637) and self_level >= 10 and ready(381637) and in_combat and not own_aura_up(381637) and not weapon_imbued(381637) and not poison_class_up(381637) and not heal_not_needed(381637) and not dot_still_running(381637) -> cast 381637
# step 7: 5761 Numbing Poison
when knows(5761) and self_level >= 54 and ready(5761) and in_combat and not own_aura_up(5761) and not weapon_imbued(5761) and not poison_class_up(5761) and not heal_not_needed(5761) and not dot_still_running(5761) -> cast 5761
# step 8: 3408 Crippling Poison
when knows(3408) and self_level >= 10 and ready(3408) and in_combat and not own_aura_up(3408) and not weapon_imbued(3408) and not poison_class_up(3408) and not heal_not_needed(3408) and not dot_still_running(3408) -> cast 3408
# step 9: 360194 Deathmark
when knows(360194) and self_level >= 10 and ready(360194) and in_combat and not own_aura_up(360194) and not weapon_imbued(360194) and not poison_class_up(360194) and not heal_not_needed(360194) and not dot_still_running(360194) -> cast 360194
# step 10: 385627 Kingsbane
when knows(385627) and self_level >= 10 and ready(385627) and in_combat and not own_aura_up(385627) and not weapon_imbued(385627) and not poison_class_up(385627) and not heal_not_needed(385627) and not dot_still_running(385627) -> cast 385627
# step 11: 196819 Eviscerate
when knows(196819) and self_level >= 10 and ready(196819) and in_combat and power(4) >= max_power(4) - 1 and not own_aura_up(196819) and not weapon_imbued(196819) and not poison_class_up(196819) and not heal_not_needed(196819) and not dot_still_running(196819) -> cast 196819
# step 12: 315496 Slice and Dice
when knows(315496) and self_level >= 9 and ready(315496) and in_combat and power(4) >= max_power(4) - 1 and not own_aura_up(315496) and not weapon_imbued(315496) and not poison_class_up(315496) and not heal_not_needed(315496) and not dot_still_running(315496) -> cast 315496
# step 13: 1943 Rupture
when knows(1943) and self_level >= 13 and ready(1943) and in_combat and power(4) >= max_power(4) - 1 and not own_aura_up(1943) and not weapon_imbued(1943) and not poison_class_up(1943) and not heal_not_needed(1943) and not dot_still_running(1943) -> cast 1943
# step 14: 8676 Ambush
when knows(8676) and self_level >= 7 and ready(8676) and in_combat and not own_aura_up(8676) and not weapon_imbued(8676) and not poison_class_up(8676) and not heal_not_needed(8676) and not dot_still_running(8676) -> cast 8676
# step 15: 703 Garrote
when knows(703) and self_level >= 11 and ready(703) and in_combat and not own_aura_up(703) and not weapon_imbued(703) and not poison_class_up(703) and not heal_not_needed(703) and not dot_still_running(703) -> cast 703
# step 16: 1247227 Crimson Tempest
when knows(1247227) and self_level >= 10 and ready(1247227) and victim and in_combat and power(4) >= max_power(4) - 1 and target_enemies_within(10) >= 2 -> cast 1247227 victim
# step 17: 51723 Fan of Knives
when knows(51723) and self_level >= 19 and ready(51723) and in_combat and not own_aura_up(51723) and not weapon_imbued(51723) and not poison_class_up(51723) and not heal_not_needed(51723) and not dot_still_running(51723) -> cast 51723
# step 18: 1752 Sinister Strike
when knows(1752) and self_level >= 10 and ready(1752) and in_combat and not own_aura_up(1752) and not weapon_imbued(1752) and not poison_class_up(1752) and not heal_not_needed(1752) and not dot_still_running(1752) -> cast 1752
# step 19: 185565 Poisoned Knife
when knows(185565) and self_level >= 29 and ready(185565) and in_combat and not own_aura_up(185565) and not weapon_imbued(185565) and not poison_class_up(185565) and not heal_not_needed(185565) and not dot_still_running(185565) -> cast 185565
