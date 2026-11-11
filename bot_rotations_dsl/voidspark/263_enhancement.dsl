strategy voidspark
spec 263
comment Voidspark Apl_Shaman_Enhancement (spec 263, class 7): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Shaman_Enhancement.cpp (spec 263, class 7) by
# `tools/voidspark-compiler --dsl --publish` (31 rules, all mapped; see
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
# Healing Surge (MW self)
when (knows(8004) and aura_stacks(344179) >= 5) and self_hp_pct <= 60 -> cast 8004 self
# Wind Shear (interrupt)
when (knows(57994) and ready(57994)) and kick_target(in_battleground or in_arena, 30) -> cast 57994 kick_target(in_battleground or in_arena, 30)
# Capacitor Totem (3+ AoE)
when (knows(192058) and ready(192058)) and enemies_within(8) >= 3 -> cast 192058
# Hex (off-target CC)
when ((knows(51514) and ready(51514)) and aura_stacks(344179) >= 5) and cc_target -> cast 51514 cc_target
# Purge (Magic dispel)
when ((victim and knows(370)) and aura_stacks(344179) >= 5) and target_dispellable(1) -> cast 370 victim
# Cleanse Spirit (Curse)
when (((knows(51886) and ready(51886)) and dispel_candidate(2)) or (((knows(51886) and ready(51886)) and not dispel_candidate(2)) and self_dispellable(2))) and dispel_curse -> cast 51886 dispel_curse
# Cleanse Spirit (Curse)
when ((knows(51886) and ready(51886)) and dispel_candidate(2)) or (((knows(51886) and ready(51886)) and not dispel_candidate(2)) and self_dispellable(2)) -> cast 51886 self
# Spirit Link Totem
when ((knows(98008) and ready(98008)) and not ((not lowest_hp_on_map(map_id, unknown, 45) or not lowest_hp_on_map_online) or lowest_hp_on_map_hp <= 0)) and ((lowest_hp_on_map_hp * 100) / lowest_hp_on_map_max_hp) <= 30 -> cast 98008
# Healing Stream Totem
when ((in_combat and knows(5394)) and ready(5394)) and not has_aura(5394) -> cast 5394
# Bloodlust/Heroism (boss)
when (((in_combat and bloodlust) and ready(bloodlust)) and not (((has_aura(57724) or has_aura(80354)) or has_aura(95809)) or has_aura(264689))) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast bloodlust
# Ascendance
when ((victim and knows(114051)) and ready(114051)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 114051
# Feral Spirit
when ((victim and knows(51533)) and ready(51533)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(10) >= 3) -> cast 51533
# Doom Winds
when ((victim and knows(384352)) and ready(384352)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 384352
# Primordial Wave
when (victim and knows(375982)) and ready(375982) -> cast 375982 victim
# Feral Lunge (gap close)
when (((victim and knows(196884)) and ready(196884)) and victim_info) and (((((victim_info_x - self_pos_x) * (victim_info_x - self_pos_x)) + ((victim_info_y - self_pos_y) * (victim_info_y - self_pos_y))) + ((victim_info_z - self_pos_z) * (victim_info_z - self_pos_z))) > 64 and ((((victim_info_x - self_pos_x) * (victim_info_x - self_pos_x)) + ((victim_info_y - self_pos_y) * (victim_info_y - self_pos_y))) + ((victim_info_z - self_pos_z) * (victim_info_z - self_pos_z))) <= 625) -> cast 196884 victim
# Flame Shock
when (victim and knows(188389)) and (not target_aura(188389) or target_aura_remaining(188389) <= 4000) -> cast 188389 victim
# Elemental Blast (MW)
when ((victim and knows(117014)) and ready(117014)) and aura_stacks(344179) >= 5 -> cast 117014 victim
# Chain Lightning (MW 2+)
when ((victim and knows(188443)) and aura_stacks(344179) >= 5) and (aoe_preference or enemies_within(20) >= 2) -> cast 188443 victim
# Lightning Bolt (MW)
when (victim and knows(188196)) and aura_stacks(344179) >= 5 -> cast 188196 victim
# Stormstrike
when (victim and knows(17364)) and ready(17364) -> cast 17364 victim
# Crash Lightning (2+ AoE)
when ((victim and knows(187874)) and ready(187874)) and (aoe_preference or enemies_within(8) >= 2) -> cast 187874
# Lava Lash
when (victim and knows(60103)) and ready(60103) -> cast 60103 victim
# Sundering (2+ AoE)
when ((victim and knows(197214)) and ready(197214)) and enemies_within(10) >= 2 -> cast 197214
# Fire Nova (3+ AoE)
when ((victim and knows(333974)) and ready(333974)) and enemies_within(12) >= 3 -> cast 333974
# Ice Strike
when (victim and knows(342240)) and ready(342240) -> cast 342240 victim
# Frost Shock (filler)
when victim and knows(196840) -> cast 196840 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
