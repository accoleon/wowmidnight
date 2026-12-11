strategy native
spec 262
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
# An encounter's walking add (it walks to where it must not arrive): slowed, rooted or stunned before the damage.
when knows(196840) and ready(196840) and in_combat and victim and victim_walking_add and not victim_slowed and not target_aura(196840) -> cast 196840 victim
# step 1: 108271 Astral Shift
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(108271) and self_level >= 42 and ready(108271) and in_combat and self_deadly and not has_aura(108271) -> cast 108271 self
when knows(108271) and self_level >= 42 and ready(108271) and in_combat and self_hp_pct <= 35 -> cast 108271 self
# step 2: 462854 Skyfury
when knows(462854) and self_level >= 16 and ready(462854) and any(party_members, hp_pct > 0 and distance <= 40 and not has_aura(462854)) and not weapon_imbued(462854) and not poison_class_up(462854) and not heal_not_needed(462854) and not dot_still_running(462854) -> cast 462854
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
# Flame Shock refresh, Stormkeeper, Maelstrom spenders, Lava Burst, then Lightning Bolt. SimulationCraft's midnight list keeps
# the single-target spenders up to two targets: Chain Lightning from 3 targets, Earthquake over Elemental Blast from 5.
# Spiritwalker's Grace (79206) on the move: Lightning Bolt, Lava Burst and the spenders are cast while moving for 15 s.
when knows(79206) and ready(79206) and in_combat and victim and is_moving and not has_aura(79206) -> cast 79206 self
when knows(470411) and ready(470411) and victim and in_combat and target_aura_remaining(188389) <= 5400 -> cast 470411 victim
when knows(191634) and ready(191634) and in_combat and not own_aura_up(191634) and not weapon_imbued(191634) and not poison_class_up(191634) and not heal_not_needed(191634) and not dot_still_running(191634) -> cast 191634
when knows(114050) and ready(114050) and in_combat and not own_aura_up(114050) and not weapon_imbued(114050) and not poison_class_up(114050) and not heal_not_needed(114050) and not dot_still_running(114050) -> cast 114050
when knows(443454) and ready(443454) and in_combat and not own_aura_up(443454) and not weapon_imbued(443454) and not poison_class_up(443454) and not heal_not_needed(443454) and not dot_still_running(443454) -> cast 443454
# The Maelstrom spenders go out under Master of the Elements (260734, the buff a Lava Burst leaves) or near the Maelstrom
# cap; otherwise Lava Burst comes first and opens the buff (SimulationCraft's midnight single-target list).
when knows(117014) and ready(117014) and in_combat and affordable(117014) and target_enemies_within(8) < 5 and (has_aura(260734) or max_power(11) - power(11) < 15) -> cast 117014
when knows(61882) and ready(61882) and in_combat and affordable(61882) and target_enemies_within(8) >= 5 and (has_aura(260734) or max_power(11) - power(11) < 15) -> cast 61882
when knows(462620) and ready(462620) and in_combat and affordable(462620) and target_enemies_within(8) >= 5 and (has_aura(260734) or max_power(11) - power(11) < 15) -> cast 462620
when knows(8042) and ready(8042) and in_combat and affordable(8042) and target_enemies_within(8) < 5 and (has_aura(260734) or max_power(11) - power(11) < 15) -> cast 8042
when knows(51505) and ready(51505) and in_combat and not has_aura(260734) -> cast 51505
when knows(188443) and ready(188443) and in_combat and target_enemies_within(10) >= 3 -> cast 188443
when knows(462757) and ready(462757) and in_combat and not own_aura_up(462757) and not weapon_imbued(462757) and not poison_class_up(462757) and not heal_not_needed(462757) and not dot_still_running(462757) -> cast 462757
when knows(188196) and ready(188196) and in_combat -> cast 188196
