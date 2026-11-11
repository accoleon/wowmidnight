strategy voidspark
spec 264
comment Voidspark Apl_Shaman_Restoration (spec 264, class 7): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Shaman_Restoration.cpp (spec 264, class 7) by
# `tools/voidspark-compiler --dsl --publish` (33 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_shaman.dsl

# Cancel heal — swap to lower target
when 0 -> cancel_cast
# Ancestral Spirit (rez OOC)
when (not in_combat and knows(2008)) and dead_member(map_id) -> cast 2008 dead_member(map_id)
# Bloodlust/Heroism (boss)
when (((in_combat and bloodlust) and ready(bloodlust)) and not (((has_aura(57724) or has_aura(80354)) or has_aura(95809)) or has_aura(264689))) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast bloodlust
# Earth Shield (tank buff)
when (knows(974) and group_tank) and (not target_aura(974) or target_aura_remaining(974) <= 30000) -> cast 974 group_tank
# Astral Shift (<=50%)
when ((in_combat and knows(108271)) and ready(108271)) and self_hp_pct <= 50 -> cast 108271
# Stone Bulwark (<=70%)
when ((in_combat and knows(108270)) and ready(108270)) and self_hp_pct <= 70 -> cast 108270
# Spiritwalker's Grace
when ((in_combat and knows(79206)) and ready(79206)) and (is_moving and count(party_members, hp_pct <= 75) >= 1) -> cast 79206
# Wind Shear (interrupt)
when (knows(57994) and ready(57994)) and kick_target(in_battleground or in_arena, 30) -> cast 57994 kick_target(in_battleground or in_arena, 30)
# Capacitor Totem (3+ AoE)
when (knows(192058) and ready(192058)) and enemies_within(8) >= 3 -> cast 192058
# Hex (off-target CC)
when ((knows(51514) and ready(51514)) and in_combat) and cc_target -> cast 51514 cc_target
# Earth Elemental (panic tank)
when (((in_combat and knows(198103)) and ready(198103)) and not ((group_tank and group_tank_hp > 0) and ((group_tank_hp * 100) / group_tank_max_hp) > 30)) and (attackers >= 1 or (group_tank and ((group_tank_hp * 100) / group_tank_max_hp) <= 30)) -> cast 198103
# Tremor Totem (anti-fear)
when (((in_combat and knows(8143)) and ready(8143)) and ((has_mechanic(5) or has_mechanic(10)) or has_mechanic(1))) or ((((in_combat and knows(8143)) and ready(8143)) and not ((has_mechanic(5) or has_mechanic(10)) or has_mechanic(1))) and ((group_has_mechanic(5, map_id) or group_has_mechanic(10, map_id)) or group_has_mechanic(1, map_id))) -> cast 8143
# Mana Tide Totem
when ((knows(16191) and ready(16191)) and (max_power(0) > 0 and power_pct(0) <= 35)) or ((((knows(16191) and ready(16191)) and not (max_power(0) > 0 and power_pct(0) <= 35)) and lowest_mana_caster) and (lowest_mana_caster_max_mana > 0 and ((lowest_mana_caster_mana * 100) / lowest_mana_caster_max_mana) <= 35)) -> cast 16191
# Ascendance (3+ wounded)
when (knows(114052) and ready(114052)) and count(party_members, hp_pct <= 60) >= 3 -> cast 114052
# Spirit Link Totem (emergency)
when (knows(98008) and ready(98008)) and count(party_members, hp_pct <= 30) >= 2 -> cast 98008
# Healing Tide Totem (panic)
when (knows(108280) and ready(108280)) and count(party_members, hp_pct <= 60) >= 3 -> cast 108280
# Earthen Wall Totem (panic)
when (knows(198838) and ready(198838)) and count(party_members, hp_pct <= 80) >= 2 -> cast 198838
# Purify Spirit (dispel)
when ((knows(77130) and ready(77130)) and (dispel_magic_curse or (self_dispellable(1) or self_dispellable(2)))) and dispel_magic_curse -> cast 77130 dispel_magic_curse
# Purify Spirit (dispel)
when ((knows(77130) and ready(77130)) and (dispel_magic_curse or (self_dispellable(1) or self_dispellable(2)))) and (self_dispellable(1) or self_dispellable(2)) -> cast 77130 self
# Cleanse Spirit (curse, fallback)
when (((knows(440012) and not knows(77130)) and ready(440012)) and (dispel_curse or self_dispellable(2))) and dispel_curse -> cast 440012 dispel_curse
# Cleanse Spirit (curse, fallback)
when (((knows(440012) and not knows(77130)) and ready(440012)) and (dispel_curse or self_dispellable(2))) and self_dispellable(2) -> cast 440012 self
# Water Shield (self-buff)
when knows(52127) and not has_aura(52127) -> cast 52127 self
# Healing Surge (<=50%)
when knows(8004) and lowest_friend_hp_pct <= 50 -> cast 8004 lowest_friend
# Riptide (HoT spam priority)
when ((knows(61295) and ready(61295)) and lowest_friend_hp_pct < 95) and (not target_aura(61295) or target_aura_remaining(61295) <= 3000) -> cast 61295 lowest_friend
# Healing Stream Totem
when ((in_combat and knows(5394)) and ready(5394)) and not has_aura(5394) -> cast 5394
# Wellspring (3+ at 80%)
when (knows(197995) and ready(197995)) and count(party_members, hp_pct <= 80) >= 3 -> cast_at 197995 at self
# Healing Wave (filler)
when (knows(77472) and lowest_friend_hp_pct <= 90) and not (is_moving and not can_cast_while_moving(77472)) -> cast 77472 lowest_friend
# Healing Rain (3+ at 85%)
when (knows(73920) and ready(73920)) and count(party_members, hp_pct <= 85) >= 3 -> cast_at 73920 at self
# Chain Heal (2+ at 75%)
when knows(1064) and count(party_members, hp_pct <= 75) >= 2 -> cast 1064 lowest_friend
# Flame Shock (DPS filler)
when (((in_combat and count(party_members, hp_pct <= 92) == 0) and knows(188389)) and victim) and (not target_aura(188389) or target_aura_remaining(188389) <= 4000) -> cast 188389 victim
# Lava Burst (DPS filler)
when (((((in_combat and count(party_members, hp_pct <= 92) == 0) and knows(51505)) and ready(51505)) and victim) and has_aura(77762)) or ((((((in_combat and count(party_members, hp_pct <= 92) == 0) and knows(51505)) and ready(51505)) and victim) and not has_aura(77762)) and not is_moving) -> cast 51505 victim
# Lightning Bolt (DPS filler)
when ((in_combat and count(party_members, hp_pct <= 92) == 0) and knows(188196)) and victim -> cast 188196 victim
# Idle
when is_alive -> noop
