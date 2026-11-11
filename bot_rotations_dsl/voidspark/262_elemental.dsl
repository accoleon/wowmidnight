strategy voidspark
spec 262
comment Voidspark Apl_Shaman_Elemental (spec 262, class 7): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Shaman_Elemental.cpp (spec 262, class 7) by
# `tools/voidspark-compiler --dsl --publish` (33 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_shaman.dsl

# Ancestral Spirit (rez OOC)
when (not in_combat and knows(2008)) and dead_member(map_id) -> cast 2008 dead_member(map_id)
# Earth Shield (self)
when knows(974) and not has_aura(974) -> cast 974 self
# Astral Shift (<=40%)
when ((in_combat and knows(108271)) and ready(108271)) and self_hp_pct <= 40 -> cast 108271
# Stone Bulwark Totem
when ((in_combat and knows(108270)) and ready(108270)) and self_hp_pct <= 70 -> cast 108270
# Healing Surge (<=40% self)
when knows(8004) and self_hp_pct <= 40 -> cast 8004 self
# Thunderstorm (panic peel)
when (((victim and knows(51490)) and ready(51490)) and not is_in_instance) and (enemies_within(10) >= 2 and self_hp_pct <= 55) -> cast 51490
# Wind Shear (interrupt)
when (knows(57994) and ready(57994)) and kick_target(in_battleground or in_arena, 30) -> cast 57994 kick_target(in_battleground or in_arena, 30)
# Capacitor Totem (3+ AoE)
when (knows(192058) and ready(192058)) and enemies_within(8) >= 3 -> cast 192058
# Hex (off-target CC)
when (knows(51514) and ready(51514)) and cc_target -> cast 51514 cc_target
# Purge (Magic dispel)
when (victim and knows(370)) and target_dispellable(1) -> cast 370 victim
# Cleanse Spirit
when ((((knows(51886) and ready(51886)) and dispel_candidate(1)) or (((knows(51886) and ready(51886)) and not dispel_candidate(1)) and dispel_candidate(2))) or ((((knows(51886) and ready(51886)) and not dispel_candidate(1)) and not dispel_candidate(2)) and (self_dispellable(1) or self_dispellable(2)))) and dispel_magic_curse -> cast 51886 dispel_magic_curse
# Cleanse Spirit
when (((knows(51886) and ready(51886)) and dispel_candidate(1)) or (((knows(51886) and ready(51886)) and not dispel_candidate(1)) and dispel_candidate(2))) or ((((knows(51886) and ready(51886)) and not dispel_candidate(1)) and not dispel_candidate(2)) and (self_dispellable(1) or self_dispellable(2))) -> cast 51886 self
# Spirit Link Totem
when ((knows(98008) and ready(98008)) and not ((not lowest_hp_on_map(map_id, unknown, 45) or not lowest_hp_on_map_online) or lowest_hp_on_map_hp <= 0)) and ((lowest_hp_on_map_hp * 100) / lowest_hp_on_map_max_hp) <= 30 -> cast 98008
# Healing Stream Totem
when ((knows(5394) and ready(5394)) and not has_aura(5394)) and in_combat -> cast 5394
# Spiritwalker's Grace
when ((in_combat and knows(79206)) and ready(79206)) and is_moving -> cast 79206
# Bloodlust/Heroism (boss)
when (((((in_combat and bloodlust) and ready(bloodlust)) and not (((has_aura(57724) or has_aura(80354)) or has_aura(95809)) or has_aura(264689))) and not group_members) or (((((in_combat and bloodlust) and ready(bloodlust)) and not (((has_aura(57724) or has_aura(80354)) or has_aura(95809)) or has_aura(264689))) and group_members) and not any(party_members, (guid != self_guid and is_casting) and ((((spell_id == 2825 or spell_id == 32182) or spell_id == 80353) or spell_id == 264667) or spell_id == 178207)))) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast bloodlust
# Fire Elemental
when (((victim and knows(198067)) and not knows(192249)) and ready(198067)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 198067
# Storm Elemental
when ((victim and knows(192249)) and ready(192249)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 192249
# Ascendance
when ((victim and knows(114050)) and ready(114050)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 114050
# Liquid Magma Totem
when ((victim and knows(192222)) and ready(192222)) and enemies_within(20) >= 2 -> cast 192222
# Lava Burst (Lava Surge proc)
when ((victim and knows(51505)) and ready(51505)) and has_aura(77762) -> cast 51505 victim
# Flame Shock (refresh)
when (victim and knows(188389)) and (not target_aura(188389) or target_aura_remaining(188389) <= 4000) -> cast 188389 victim
# Stormkeeper
when (victim and knows(191634)) and ready(191634) -> cast 191634
# Frost Shock (Icefury)
when ((victim and knows(196840)) and ready(196840)) and has_aura(210714) -> cast 196840 victim
# Icefury
when (victim and knows(210714)) and ready(210714) -> cast 210714 victim
# Elemental Blast (90 maelstr)
when ((victim and knows(117014)) and ready(117014)) and power(11) >= 90 -> cast 117014 victim
# Chain Lightning (3+ AoE)
when ((victim and knows(188443)) and not (is_moving and not can_cast_while_moving(188443))) and (aoe_preference or enemies_within(20) >= 3) -> cast 188443 victim
# Earthquake (3+ AoE)
when ((((victim and knows(61882)) and ready(61882)) and power(11) >= 60) and (aoe_preference or enemies_within(20) >= 3)) and victim_info -> cast_at 61882 at victim
# Earthquake (3+ AoE)
when (((victim and knows(61882)) and ready(61882)) and power(11) >= 60) and (aoe_preference or enemies_within(20) >= 3) -> cast 61882 victim
# Earth Shock (60 maelstr)
when ((victim and knows(8042)) and ready(8042)) and power(11) >= 60 -> cast 8042 victim
# Lava Burst (hardcast)
when ((victim and knows(51505)) and ready(51505)) and not (is_moving and not can_cast_while_moving(51505)) -> cast 51505 victim
# Lightning Bolt (filler)
when (victim and knows(188196)) and not (is_moving and not can_cast_while_moving(188196)) -> cast 188196 victim
# Idle
when is_alive -> noop
