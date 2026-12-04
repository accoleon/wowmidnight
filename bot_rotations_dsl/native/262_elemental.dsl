strategy native
spec 262
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/leaving_shaman.dsl

# 8004 Healing Surge: the self-heal at low health, standing still (it has a cast time); ahead of the damage rules.
when knows(8004) and self_level >= 4 and ready(8004) and in_combat and self_hp_pct <= 50 and not is_moving -> cast 8004 self
# step 0: 57994 Wind Shear
when knows(57994) and self_level >= 12 and ready(57994) and victim and in_combat and interruptible_caster -> cast 57994 victim
# step 1: 108271 Astral Shift
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(108271) and self_level >= 42 and ready(108271) and in_combat and self_deadly and not has_aura(108271) -> cast 108271 self
when knows(108271) and self_level >= 42 and ready(108271) and in_combat and self_hp_pct <= 35 -> cast 108271 self
# step 2: 462854 Skyfury
when knows(462854) and self_level >= 16 and ready(462854) and in_combat and not own_aura_up(462854) and not weapon_imbued(462854) and not poison_class_up(462854) and not heal_not_needed(462854) and not dot_still_running(462854) -> cast 462854
# step 3: 192106 Lightning Shield
when knows(192106) and self_level >= 9 and ready(192106) and in_combat and not own_aura_up(192106) and not weapon_imbued(192106) and not poison_class_up(192106) and not heal_not_needed(192106) and not dot_still_running(192106) -> cast 192106
# step 4: 318038 Flametongue Weapon
# The gate's id is the *enchant* spell (334294 = SPELL_SHAMAN_FLAMETONGUE_WEAPON_ENCHANT), not the
# spell cast here: the client data carries no relation from 318038 to it (318038's only effect is a
# bare DUMMY, and `spell_shaman.cpp` is what casts the enchant), so the rotation names it
# (roadmap item 269). `weapon_imbued` reads that spell's own SPELL_EFFECT_ENCHANT_ITEM_TEMPORARY.
when knows(318038) and self_level >= 10 and ready(318038) and in_combat and not own_aura_up(318038) and not weapon_imbued(334294) and not poison_class_up(318038) and not heal_not_needed(318038) and not dot_still_running(318038) -> cast 318038
# step 5: 462757 Thunderstrike Ward
when knows(462757) and self_level >= 10 and ready(462757) and in_combat and not own_aura_up(462757) and not weapon_imbued(462757) and not poison_class_up(462757) and not heal_not_needed(462757) and not dot_still_running(462757) -> cast 462757
# step 6: 114050 Ascendance
when knows(114050) and self_level >= 50 and ready(114050) and in_combat and not own_aura_up(114050) and not weapon_imbued(114050) and not poison_class_up(114050) and not heal_not_needed(114050) and not dot_still_running(114050) -> cast 114050
# step 7: 188443 Chain Lightning
when knows(188443) and self_level >= 24 and ready(188443) and in_combat and not own_aura_up(188443) and not weapon_imbued(188443) and not poison_class_up(188443) and not heal_not_needed(188443) and not dot_still_running(188443) -> cast 188443
# step 8: 188196 Lightning Bolt
when knows(188196) and self_level >= 1 and ready(188196) and in_combat and not own_aura_up(188196) and not weapon_imbued(188196) and not poison_class_up(188196) and not heal_not_needed(188196) and not dot_still_running(188196) -> cast 188196
# step 9: 470411 Flame Shock
when knows(470411) and self_level >= 10 and ready(470411) and victim and in_combat and not target_aura(188389) -> cast 470411 victim
# step 10: 191634 Stormkeeper
when knows(191634) and self_level >= 10 and ready(191634) and in_combat and not own_aura_up(191634) and not weapon_imbued(191634) and not poison_class_up(191634) and not heal_not_needed(191634) and not dot_still_running(191634) -> cast 191634
# step 11: 51505 Lava Burst
when knows(51505) and self_level >= 11 and ready(51505) and in_combat and not own_aura_up(51505) and not weapon_imbued(51505) and not poison_class_up(51505) and not heal_not_needed(51505) and not dot_still_running(51505) -> cast 51505
# step 12: 61882 Earthquake
when knows(61882) and self_level >= 10 and ready(61882) and in_combat and not own_aura_up(61882) and not weapon_imbued(61882) and not poison_class_up(61882) and not heal_not_needed(61882) and not dot_still_running(61882) -> cast 61882
# step 13: 462620 Earthquake
when knows(462620) and self_level >= 10 and ready(462620) and in_combat and not own_aura_up(462620) and not weapon_imbued(462620) and not poison_class_up(462620) and not heal_not_needed(462620) and not dot_still_running(462620) -> cast 462620
# step 14: 443454 Ancestral Swiftness
when knows(443454) and self_level >= 10 and ready(443454) and in_combat and not own_aura_up(443454) and not weapon_imbued(443454) and not poison_class_up(443454) and not heal_not_needed(443454) and not dot_still_running(443454) -> cast 443454
# step 15: 117014 Elemental Blast
when knows(117014) and self_level >= 10 and ready(117014) and in_combat and not own_aura_up(117014) and not weapon_imbued(117014) and not poison_class_up(117014) and not heal_not_needed(117014) and not dot_still_running(117014) -> cast 117014
# step 16: 8042 Earth Shock
when knows(8042) and self_level >= 10 and ready(8042) and in_combat and not own_aura_up(8042) and not weapon_imbued(8042) and not poison_class_up(8042) and not heal_not_needed(8042) and not dot_still_running(8042) -> cast 8042
