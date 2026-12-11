strategy native
spec 263
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

# The raid haste spell at a raid boss (at least 80 M maximum health; raid finder trash and adds stay under 50 M), while the
# bot carries no exhaustion aura: Sated 57724, Exhaustion 57723, Temporal Displacement 80354, Exhaustion 390435,
# Fatigued 264689, Insanity 95809. Only the group's raid haste caster casts it (`lust_caster`: the first of mage, shaman, evoker
# on the map, none while a member is exhausted), so one cast serves the raid.
when knows(2825) and ready(2825) and in_combat and lust_caster and victim and victim_max_hp >= 80000000 and not (has_aura(57724) or has_aura(57723) or has_aura(80354) or has_aura(390435) or has_aura(264689) or has_aura(95809)) -> cast 2825
when knows(32182) and ready(32182) and in_combat and lust_caster and victim and victim_max_hp >= 80000000 and not (has_aura(57724) or has_aura(57723) or has_aura(80354) or has_aura(390435) or has_aura(264689) or has_aura(95809)) -> cast 32182

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_shaman.dsl

# 8004 Healing Surge: the self-heal at low health, standing still (it has a cast time); ahead of the damage rules.
when knows(8004) and self_level >= 4 and ready(8004) and in_combat and self_hp_pct <= 50 and not is_moving -> cast 8004 self
# step 0: 57994 Wind Shear
when knows(57994) and self_level >= 12 and ready(57994) and victim and in_combat and interruptible_caster -> cast 57994 victim
# step 1: 108271 Astral Shift
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(108271) and self_level >= 42 and ready(108271) and in_combat and self_deadly and not has_aura(108271) -> cast 108271 self
when knows(108271) and self_level >= 42 and ready(108271) and in_combat and self_hp_pct <= 35 -> cast 108271 self
# step 2: 470057 Voltaic Blaze
when knows(470057) and self_level >= 10 and ready(470057) and victim and in_combat and target_aura(188389) and target_aura_remaining(188389) <= 6000 -> cast 470057 victim
# step 3: 470411 Flame Shock
when knows(470411) and self_level >= 10 and ready(470411) and victim and in_combat and not target_aura(188389) -> cast 470411 victim
# step 4: 462854 Skyfury
when knows(462854) and self_level >= 16 and ready(462854) and any(party_members, hp_pct > 0 and distance <= 40 and not has_aura(462854)) and not weapon_imbued(462854) and not poison_class_up(462854) and not heal_not_needed(462854) and not dot_still_running(462854) -> cast 462854
# step 5: 192106 Lightning Shield
when knows(192106) and self_level >= 9 and ready(192106) and in_combat and not own_aura_up(192106) and not weapon_imbued(192106) and not poison_class_up(192106) and not heal_not_needed(192106) and not dot_still_running(192106) -> cast 192106
# step 6: 33757 Windfury Weapon
# The gate's id is the *enchant* spell (334302 = SPELL_SHAMAN_WINDFURY_ENCHANTMENT), not the spell
# cast here: the client data carries no relation from 33757 to it (33757's only effect is a bare
# DUMMY, and `spell_shaman.cpp` is what casts the enchant), so the rotation names it (roadmap item
# 269). `weapon_imbued` reads that spell's own SPELL_EFFECT_ENCHANT_ITEM_TEMPORARY.
when knows(33757) and self_level >= 10 and ready(33757) and in_combat and not own_aura_up(33757) and not weapon_imbued(334302) and not poison_class_up(33757) and not heal_not_needed(33757) and not dot_still_running(33757) -> cast 33757
# step 7: 318038 Flametongue Weapon
# 334294 = SPELL_SHAMAN_FLAMETONGUE_WEAPON_ENCHANT, same reason as Windfury above.
when knows(318038) and self_level >= 10 and ready(318038) and in_combat and not own_aura_up(318038) and not weapon_imbued(334294) and not poison_class_up(318038) and not heal_not_needed(318038) and not dot_still_running(318038) -> cast 318038
# step 8: 444995 Surging Totem
when knows(444995) and self_level >= 10 and ready(444995) and in_combat and not own_aura_up(444995) and not weapon_imbued(444995) and not poison_class_up(444995) and not heal_not_needed(444995) and not dot_still_running(444995) -> cast 444995
# step 9: 384352 Doom Winds
when knows(384352) and self_level >= 10 and ready(384352) and in_combat and not own_aura_up(384352) and not weapon_imbued(384352) and not poison_class_up(384352) and not heal_not_needed(384352) and not dot_still_running(384352) -> cast 384352
# step 10: 187874 Crash Lightning
when knows(187874) and self_level >= 10 and ready(187874) and in_combat and not own_aura_up(187874) and not weapon_imbued(187874) and not poison_class_up(187874) and not heal_not_needed(187874) and not dot_still_running(187874) -> cast 187874
# step 11: 17364 Stormstrike
when knows(17364) and self_level >= 10 and ready(17364) and in_combat and not own_aura_up(17364) and not weapon_imbued(17364) and not poison_class_up(17364) and not heal_not_needed(17364) and not dot_still_running(17364) -> cast 17364
# step 12: 188196 Lightning Bolt
when knows(188196) and self_level >= 1 and ready(188196) and in_combat and not own_aura_up(188196) and not weapon_imbued(188196) and not poison_class_up(188196) and not heal_not_needed(188196) and not dot_still_running(188196) -> cast 188196
# step 13: 60103 Lava Lash
when knows(60103) and self_level >= 11 and ready(60103) and in_combat and not own_aura_up(60103) and not weapon_imbued(60103) and not poison_class_up(60103) and not heal_not_needed(60103) and not dot_still_running(60103) -> cast 60103
# step 14: 197214 Sundering
when knows(197214) and self_level >= 10 and ready(197214) and in_combat and not own_aura_up(197214) and not weapon_imbued(197214) and not poison_class_up(197214) and not heal_not_needed(197214) and not dot_still_running(197214) -> cast 197214
# step 15: 188443 Chain Lightning
when knows(188443) and self_level >= 24 and ready(188443) and in_combat and not own_aura_up(188443) and not weapon_imbued(188443) and not poison_class_up(188443) and not heal_not_needed(188443) and not dot_still_running(188443) -> cast 188443
# step 16: 196840 Frost Shock
when knows(196840) and self_level >= 17 and ready(196840) and in_combat and not own_aura_up(196840) and not weapon_imbued(196840) and not poison_class_up(196840) and not heal_not_needed(196840) and not dot_still_running(196840) -> cast 196840
