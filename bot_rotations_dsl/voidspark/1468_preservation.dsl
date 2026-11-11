strategy voidspark
spec 1468
comment Voidspark Apl_Evoker_Preservation (spec 1468, class 13): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Evoker_Preservation.cpp (spec 1468, class 13) by
# `tools/voidspark-compiler --dsl --publish` (31 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_evoker.dsl

# Cancel heal — swap to lower target
when 0 -> cancel_cast
# Resurrection (OOC)
when ((not in_combat and knows(361227)) and ready(361227)) and dead_member(map_id) -> cast 361227 dead_member(map_id)
# Mass Return (combat rez)
when ((in_combat and knows(361178)) and ready(361178)) and dead_member(map_id) -> cast 361178 dead_member(map_id)
# Renewing Blaze (<=60%)
when ((in_combat and knows(374348)) and ready(374348)) and self_hp_pct <= 60 -> cast 374348
# Obsidian Scales (<=50%)
when ((in_combat and knows(363916)) and ready(363916)) and self_hp_pct <= 50 -> cast 363916
# Hover (cast-while-moving)
when (((in_combat and knows(358267)) and ready(358267)) and not has_aura(358267)) and is_moving -> cast 358267
# Emerald Communion (OOC)
when (((knows(370960) and ready(370960)) and not in_combat) and max_power(0) > 0) and (power_pct(0) <= 35 or self_hp_pct <= 50) -> cast 370960
# Quell (interrupt)
when (((knows(351338) and ready(351338)) and ((in_battleground or in_arena) and kick_target(1, 30))) or (((knows(351338) and ready(351338)) and not (in_battleground or in_arena)) and (interruptible_caster and interruptible_caster_guid == victim))) and kick_target(in_battleground or in_arena, 30) -> cast 351338 kick_target(in_battleground or in_arena, 30)
# Sleep Walk (off-target)
when (((in_combat and knows(360806)) and ready(360806)) and not (not interruptible_caster or interruptible_caster_guid == victim)) and not ready(351338) -> cast 360806 interruptible
# Naturalize (dispel)
when ((knows(360823) and ready(360823)) and (dispel_magic_poison or (self_dispellable(1) or self_dispellable(4)))) and dispel_magic_poison -> cast 360823 dispel_magic_poison
# Naturalize (dispel)
when ((knows(360823) and ready(360823)) and (dispel_magic_poison or (self_dispellable(1) or self_dispellable(4)))) and (self_dispellable(1) or self_dispellable(4)) -> cast 360823 self
# Cauterizing Flame (cleanse)
when (knows(374251) and ready(374251)) and dispel_disease_poison -> cast 374251 dispel_disease_poison
# Time Dilation (tank <=45%)
when (((knows(357170) and ready(357170)) and not (not group_tank or group_tank_hp <= 0)) and group_tank_max_hp > 0) and ((group_tank_hp * 100) / group_tank_max_hp) <= 45 -> cast 357170 group_tank
# Rescue (peel ally <=25%)
when ((((knows(370665) and ready(370665)) and not ((not lowest_hp_on_map(map_id, unknown, 45) or not lowest_hp_on_map_online) or lowest_hp_on_map_hp <= 0)) and lowest_hp_on_map_max_hp > 0) and lowest_hp_on_map_guid != self_guid) and ((lowest_hp_on_map_hp * 100) / lowest_hp_on_map_max_hp) <= 25 -> cast 370665 lowest_hp_on_map(map_id, unknown, 45)
# Blessing of the Bronze (buff)
when knows(364342) and not has_aura(364342) -> cast 364342
# Zephyr (group magic DR)
when ((in_combat and knows(374227)) and ready(374227)) and count(party_members, hp_pct <= 70) >= 3 -> cast 374227
# Fury of the Aspects (boss)
when (((in_combat and knows(390386)) and ready(390386)) and not (((has_aura(57724) or has_aura(80354)) or has_aura(95809)) or has_aura(264689))) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 390386
# Stasis (bank pre-burst)
when ((in_combat and knows(370537)) and ready(370537)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) and count(party_members, hp_pct <= 95) <= 1) -> cast 370537
# Rewind (3+ at <=30%)
when (knows(363534) and ready(363534)) and count(party_members, hp_pct <= 30) >= 3 -> cast 363534
# Time Spiral (group bail)
when ((in_combat and knows(374968)) and ready(374968)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) and count(party_members, hp_pct <= 50) >= 2) -> cast 374968
# Spiritbloom (2+ at 65%)
when (knows(367226) and ready(367226)) and count(party_members, hp_pct <= 65) >= 2 -> cast 367226 lowest_friend
# Dream Breath (3+ at 80%)
when (knows(355936) and ready(355936)) and count(party_members, hp_pct <= 80) >= 3 -> cast 355936
# Echo (preload)
when (knows(364343) and ready(364343)) and lowest_friend_hp_pct <= 75 -> cast 364343 lowest_friend
# Reversion (HoT refresh)
when (knows(366155) and lowest_friend_hp_pct < 95) and (not target_aura(366155) or target_aura_remaining(366155) <= 3000) -> cast 366155 lowest_friend
# Verdant Embrace (<=60%)
when (knows(360995) and ready(360995)) and lowest_friend_hp_pct <= 60 -> cast 360995 lowest_friend
# Lifebind (heal share)
when (knows(373270) and ready(373270)) and count(party_members, hp_pct <= 80) >= 2 -> cast 373270 lowest_friend
# Emerald Blossom (2+ at 80%)
when (knows(355913) and ready(355913)) and count(party_members, hp_pct <= 80) >= 2 -> cast 355913 lowest_friend
# Living Flame (heal lowest)
when knows(361469) and lowest_friend_hp_pct <= 90 -> cast 361469 lowest_friend
# Disintegrate (DPS filler)
when (((victim and count(party_members, hp_pct <= 92) == 0) and knows(356995)) and ready(356995)) and power(19) >= 3 -> cast 356995 victim
# Living Flame (DPS filler)
when (victim and count(party_members, hp_pct <= 92) == 0) and knows(361469) -> cast 361469 victim
# Idle
when is_alive -> noop
