strategy native
spec 103
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/trinkets.dsl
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
when knows(1126) and self_level >= 9 and ready(1126) and any(party_members, hp_pct > 0 and distance <= 40 and not has_aura(1126)) and not weapon_imbued(1126) and not poison_class_up(1126) and not heal_not_needed(1126) and not dot_still_running(1126) -> cast 1126
# step 3: 768 Cat Form
when knows(768) and self_level >= 10 and ready(768) and in_combat and not own_aura_up(768) and not weapon_imbued(768) and not poison_class_up(768) and not heal_not_needed(768) and not dot_still_running(768) -> cast 768
# step 4: 5217 Tiger's Fury
when knows(5217) and self_level >= 10 and ready(5217) and in_combat and not own_aura_up(5217) and not weapon_imbued(5217) and not poison_class_up(5217) and not heal_not_needed(5217) and not dot_still_running(5217) -> cast 5217
# step 5: 1822 Rake
when knows(1822) and self_level >= 10 and ready(1822) and in_combat and not own_aura_up(1822) and not weapon_imbued(1822) and not poison_class_up(1822) and not heal_not_needed(1822) and not dot_still_running(1822) -> cast 1822
# step 6: 106951 Berserk
when knows(106951) and self_level >= 10 and ready(106951) and in_combat and not own_aura_up(106951) and not weapon_imbued(106951) and not poison_class_up(106951) and not heal_not_needed(106951) and not dot_still_running(106951) -> cast 106951
# step 7: 1244258 Chomp
when knows(1244258) and self_level >= 10 and ready(1244258) and in_combat and not own_aura_up(1244258) and not weapon_imbued(1244258) and not poison_class_up(1244258) and not heal_not_needed(1244258) and not dot_still_running(1244258) -> cast 1244258
# step 8: 285381 Primal Wrath
when knows(285381) and self_level >= 10 and ready(285381) and victim and in_combat and target_enemies_within(10) >= 2 -> cast 285381 victim
# step 9: 1079 Rip
when knows(1079) and self_level >= 21 and ready(1079) and in_combat and not own_aura_up(1079) and not weapon_imbued(1079) and not poison_class_up(1079) and not heal_not_needed(1079) and not dot_still_running(1079) -> cast 1079
# step 10: 1249752 Waiting for Energy
when knows(1249752) and self_level >= 10 and ready(1249752) and in_combat and not own_aura_up(1249752) and not weapon_imbued(1249752) and not poison_class_up(1249752) and not heal_not_needed(1249752) and not dot_still_running(1249752) -> cast 1249752
# step 11: 22568 Ferocious Bite
when knows(22568) and self_level >= 7 and ready(22568) and in_combat and not own_aura_up(22568) and not weapon_imbued(22568) and not poison_class_up(22568) and not heal_not_needed(22568) and not dot_still_running(22568) -> cast 22568
# step 12: 274837 Feral Frenzy
when knows(274837) and self_level >= 10 and ready(274837) and in_combat and not own_aura_up(274837) and not weapon_imbued(274837) and not poison_class_up(274837) and not heal_not_needed(274837) and not dot_still_running(274837) -> cast 274837
# step 13: 1243807 Frantic Frenzy
when knows(1243807) and self_level >= 10 and ready(1243807) and in_combat and not own_aura_up(1243807) and not weapon_imbued(1243807) and not poison_class_up(1243807) and not heal_not_needed(1243807) and not dot_still_running(1243807) -> cast 1243807
# step 14: 391528 Convoke the Spirits
when knows(391528) and self_level >= 48 and ready(391528) and in_combat and not own_aura_up(391528) and not weapon_imbued(391528) and not poison_class_up(391528) and not heal_not_needed(391528) and not dot_still_running(391528) -> cast 391528
# step 15: 8921 Moonfire
when knows(8921) and self_level >= 10 and ready(8921) and in_combat and not own_aura_up(8921) and not weapon_imbued(8921) and not poison_class_up(8921) and not heal_not_needed(8921) and not dot_still_running(8921) -> cast 8921
# step 16: 213764 Swipe
when knows(213764) and self_level >= 10 and ready(213764) and victim and in_combat and target_enemies_within(10) >= 2 -> cast 213764 victim
# step 17: 5221 Shred
when knows(5221) and self_level >= 5 and ready(5221) and in_combat and not own_aura_up(5221) and not weapon_imbued(5221) and not poison_class_up(5221) and not heal_not_needed(5221) and not dot_still_running(5221) -> cast 5221
