strategy native
spec 102
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/leaving_druid.dsl

# step 0: 106839 Skull Bash
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role == tank` is the same test the deleted switch used.
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(106839) and self_level >= 26 and ready(106839) and victim and in_combat and interruptible_caster -> cast 106839 victim
# step 1: 22812 Barkskin
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(22812) and self_level >= 10 and ready(22812) and in_combat and self_deadly and not has_aura(22812) -> cast 22812 self
when knows(22812) and self_level >= 10 and ready(22812) and in_combat and self_hp_pct <= 35 -> cast 22812 self
# step 2: 1126 Mark of the Wild
when knows(1126) and self_level >= 9 and ready(1126) and in_combat and not own_aura_up(1126) and not weapon_imbued(1126) and not poison_class_up(1126) and not heal_not_needed(1126) and not dot_still_running(1126) -> cast 1126
# step 3: 24858 Moonkin Form
when knows(24858) and self_level >= 10 and ready(24858) and in_combat and not own_aura_up(24858) and not weapon_imbued(24858) and not poison_class_up(24858) and not heal_not_needed(24858) and not dot_still_running(24858) -> cast 24858
# step 4: 93402 Sunfire
when knows(93402) and self_level >= 23 and ready(93402) and in_combat and not own_aura_up(93402) and not weapon_imbued(93402) and not poison_class_up(93402) and not heal_not_needed(93402) and not dot_still_running(93402) -> cast 93402
# step 5: 205636 Force of Nature
when knows(205636) and self_level >= 10 and ready(205636) and in_combat and not own_aura_up(205636) and not weapon_imbued(205636) and not poison_class_up(205636) and not heal_not_needed(205636) and not dot_still_running(205636) -> cast 205636
# step 6: 8921 Moonfire
when knows(8921) and self_level >= 10 and ready(8921) and in_combat and not own_aura_up(8921) and not weapon_imbued(8921) and not poison_class_up(8921) and not heal_not_needed(8921) and not dot_still_running(8921) -> cast 8921
# step 7: 194223 Celestial Alignment
when knows(194223) and self_level >= 10 and ready(194223) and in_combat and not own_aura_up(194223) and not weapon_imbued(194223) and not poison_class_up(194223) and not heal_not_needed(194223) and not dot_still_running(194223) -> cast 194223
# step 8: 194153 Starfire
when knows(194153) and self_level >= 10 and ready(194153) and in_combat and not own_aura_up(194153) and not weapon_imbued(194153) and not poison_class_up(194153) and not heal_not_needed(194153) and not dot_still_running(194153) -> cast 194153
# step 9: 190984 Wrath
when knows(190984) and self_level >= 10 and ready(190984) and in_combat and not own_aura_up(190984) and not weapon_imbued(190984) and not poison_class_up(190984) and not heal_not_needed(190984) and not dot_still_running(190984) -> cast 190984
# step 10: 202770 Fury of Elune
when knows(202770) and self_level >= 10 and ready(202770) and in_combat and not own_aura_up(202770) and not weapon_imbued(202770) and not poison_class_up(202770) and not heal_not_needed(202770) and not dot_still_running(202770) -> cast 202770
# step 11: 1233346 Solar Eclipse
when knows(1233346) and self_level >= 10 and ready(1233346) and in_combat and not own_aura_up(1233346) and not weapon_imbued(1233346) and not poison_class_up(1233346) and not heal_not_needed(1233346) and not dot_still_running(1233346) -> cast 1233346
# step 12: 191034 Starfall
when knows(191034) and self_level >= 15 and ready(191034) and in_combat and not own_aura_up(191034) and not weapon_imbued(191034) and not poison_class_up(191034) and not heal_not_needed(191034) and not dot_still_running(191034) -> cast 191034
# step 13: 78674 Starsurge
when knows(78674) and self_level >= 12 and ready(78674) and in_combat and not own_aura_up(78674) and not weapon_imbued(78674) and not poison_class_up(78674) and not heal_not_needed(78674) and not dot_still_running(78674) -> cast 78674
# step 14: 391528 Convoke the Spirits
when knows(391528) and self_level >= 48 and ready(391528) and in_combat and not own_aura_up(391528) and not weapon_imbued(391528) and not poison_class_up(391528) and not heal_not_needed(391528) and not dot_still_running(391528) -> cast 391528
# step 15: 88747 Wild Mushroom
when knows(88747) and self_level >= 10 and ready(88747) and in_combat and not own_aura_up(88747) and not weapon_imbued(88747) and not poison_class_up(88747) and not heal_not_needed(88747) and not dot_still_running(88747) -> cast 88747
# step 16: 274281 New Moon
when knows(274281) and self_level >= 10 and ready(274281) and in_combat and not own_aura_up(274281) and not weapon_imbued(274281) and not poison_class_up(274281) and not heal_not_needed(274281) and not dot_still_running(274281) -> cast 274281
