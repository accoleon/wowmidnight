strategy native
spec 260
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/leaving_rogue.dsl

# step 0: 1766 Kick
when knows(1766) and self_level >= 6 and ready(1766) and victim and in_combat and interruptible_caster -> cast 1766 victim
# step 1: 5277 Evasion
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(5277) and self_level >= 21 and ready(5277) and in_combat and self_deadly and not has_aura(5277) -> cast 5277 self
when knows(5277) and self_level >= 21 and ready(5277) and in_combat and self_hp_pct <= 35 -> cast 5277 self
# step 2: 8679 Wound Poison
when knows(8679) and self_level >= 23 and ready(8679) and in_combat and not own_aura_up(8679) and not weapon_imbued(8679) and not poison_class_up(8679) and not heal_not_needed(8679) and not dot_still_running(8679) -> cast 8679
# step 3: 315584 Instant Poison
when knows(315584) and self_level >= 10 and ready(315584) and in_combat and not own_aura_up(315584) and not weapon_imbued(315584) and not poison_class_up(315584) and not heal_not_needed(315584) and not dot_still_running(315584) -> cast 315584
# step 4: 381637 Atrophic Poison
when knows(381637) and self_level >= 10 and ready(381637) and in_combat and not own_aura_up(381637) and not weapon_imbued(381637) and not poison_class_up(381637) and not heal_not_needed(381637) and not dot_still_running(381637) -> cast 381637
# step 5: 5761 Numbing Poison
when knows(5761) and self_level >= 54 and ready(5761) and in_combat and not own_aura_up(5761) and not weapon_imbued(5761) and not poison_class_up(5761) and not heal_not_needed(5761) and not dot_still_running(5761) -> cast 5761
# step 6: 3408 Crippling Poison
when knows(3408) and self_level >= 10 and ready(3408) and in_combat and not own_aura_up(3408) and not weapon_imbued(3408) and not poison_class_up(3408) and not heal_not_needed(3408) and not dot_still_running(3408) -> cast 3408
# step 7: 1214909 Roll the Bones
when knows(1214909) and self_level >= 19 and ready(1214909) and in_combat and not own_aura_up(1214909) and not weapon_imbued(1214909) and not poison_class_up(1214909) and not heal_not_needed(1214909) and not dot_still_running(1214909) -> cast 1214909
# step 8: 8676 Ambush
when knows(8676) and self_level >= 7 and ready(8676) and in_combat and not own_aura_up(8676) and not weapon_imbued(8676) and not poison_class_up(8676) and not heal_not_needed(8676) and not dot_still_running(8676) -> cast 8676
# step 9: 13877 Blade Flurry
when knows(13877) and self_level >= 13 and ready(13877) and in_combat and not own_aura_up(13877) and not weapon_imbued(13877) and not poison_class_up(13877) and not heal_not_needed(13877) and not dot_still_running(13877) -> cast 13877
# step 10: 1277933 Preparation
when knows(1277933) and self_level >= 10 and ready(1277933) and in_combat and not own_aura_up(1277933) and not weapon_imbued(1277933) and not poison_class_up(1277933) and not heal_not_needed(1277933) and not dot_still_running(1277933) -> cast 1277933
# step 11: 13750 Adrenaline Rush
when knows(13750) and self_level >= 10 and ready(13750) and in_combat and not own_aura_up(13750) and not weapon_imbued(13750) and not poison_class_up(13750) and not heal_not_needed(13750) and not dot_still_running(13750) -> cast 13750
# step 12: 271877 Blade Rush
when knows(271877) and self_level >= 10 and ready(271877) and in_combat and not own_aura_up(271877) and not weapon_imbued(271877) and not poison_class_up(271877) and not heal_not_needed(271877) and not dot_still_running(271877) -> cast 271877
# step 13: 315341 Between the Eyes
when knows(315341) and self_level >= 17 and ready(315341) and in_combat and power(4) >= max_power(4) - 1 and not own_aura_up(315341) and not weapon_imbued(315341) and not poison_class_up(315341) and not heal_not_needed(315341) and not dot_still_running(315341) -> cast 315341
# step 14: 196819 Eviscerate
when knows(196819) and self_level >= 10 and ready(196819) and in_combat and power(4) >= max_power(4) - 1 and not own_aura_up(196819) and not weapon_imbued(196819) and not poison_class_up(196819) and not heal_not_needed(196819) and not dot_still_running(196819) -> cast 196819
# step 15: 51690 Killing Spree
when knows(51690) and self_level >= 10 and ready(51690) and in_combat and not own_aura_up(51690) and not weapon_imbued(51690) and not poison_class_up(51690) and not heal_not_needed(51690) and not dot_still_running(51690) -> cast 51690
# step 16: 185763 Pistol Shot
when knows(185763) and self_level >= 12 and ready(185763) and in_combat and not own_aura_up(185763) and not weapon_imbued(185763) and not poison_class_up(185763) and not heal_not_needed(185763) and not dot_still_running(185763) -> cast 185763
# step 17: 193315 Sinister Strike
when knows(193315) and self_level >= 10 and ready(193315) and in_combat and not own_aura_up(193315) and not weapon_imbued(193315) and not poison_class_up(193315) and not heal_not_needed(193315) and not dot_still_running(193315) -> cast 193315
