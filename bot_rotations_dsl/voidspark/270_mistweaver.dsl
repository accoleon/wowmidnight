strategy voidspark
spec 270
comment Voidspark Apl_Monk_Mistweaver (spec 270, class 10): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Monk_Mistweaver.cpp (spec 270, class 10) by
# `tools/voidspark-compiler --dsl --publish` (34 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_monk.dsl

# Cancel heal — swap to lower target
when 0 -> cancel_cast
# Reawaken (in-combat battle rez)
when ((in_combat and knows(212051)) and ready(212051)) and dead_member(map_id) -> cast 212051 dead_member(map_id)
# Resuscitate (OOC rez)
when ((not in_combat and knows(115178)) and ready(115178)) and dead_member(map_id) -> cast 115178 dead_member(map_id)
# Revival (3+ at <=50%)
when (knows(115310) and ready(115310)) and count(party_members, hp_pct <= 50) >= 3 -> cast 115310
# Restoral (3+ at <=55%)
when (knows(388615) and ready(388615)) and count(party_members, hp_pct <= 55) >= 3 -> cast 388615
# Life Cocoon (<=30%)
when ((knows(116849) and ready(116849)) and lowest_friend_hp_pct <= 30) and not target_aura(116849) -> cast 116849 lowest_friend
# Fortifying Brew (<=35%)
when ((in_combat and knows(115203)) and ready(115203)) and self_hp_pct <= 35 -> cast 115203
# Diffuse Magic (<=60% caster)
when (((in_combat and knows(122783)) and ready(122783)) and self_hp_pct <= 60) and interruptible_caster -> cast 122783
# Zen Meditation (<=50% caster)
when (((in_combat and knows(115176)) and ready(115176)) and self_hp_pct <= 50) and interruptible_caster -> cast 115176
# Dampen Harm (<=60%)
when ((in_combat and knows(122278)) and ready(122278)) and self_hp_pct <= 60 -> cast 122278
# Spear Hand Strike (interrupt)
when (((knows(116705) and ready(116705)) and ((in_battleground or in_arena) and kick_target(1, 5))) or (((knows(116705) and ready(116705)) and not (in_battleground or in_arena)) and (interruptible_caster and interruptible_caster_guid == victim))) and kick_target(in_battleground or in_arena, 5) -> cast 116705 kick_target(in_battleground or in_arena, 5)
# Paralysis (off-target caster)
when (((in_combat and knows(115078)) and ready(115078)) and not (not interruptible_caster or interruptible_caster_guid == victim)) and not ready(116705) -> cast 115078 interruptible
# Ring of Peace (panic peel)
when ((in_combat and knows(116844)) and ready(116844)) and (attackers >= 4 and self_hp_pct <= 40) -> cast_at 116844 at self
# Leg Sweep (3+ AoE stun)
when ((in_combat and knows(119381)) and ready(119381)) and attackers >= 3 -> cast 119381
# Detox (dispel)
when ((knows(115450) and ready(115450)) and (dispel_magic_disease_poison or ((self_dispellable(1) or self_dispellable(3)) or self_dispellable(4)))) and dispel_magic_disease_poison -> cast 115450 dispel_magic_disease_poison
# Detox (dispel)
when ((knows(115450) and ready(115450)) and (dispel_magic_disease_poison or ((self_dispellable(1) or self_dispellable(3)) or self_dispellable(4)))) and ((self_dispellable(1) or self_dispellable(3)) or self_dispellable(4)) -> cast 115450 self
# Mana Tea (mana economy)
when (((knows(197908) and ready(197908)) and not has_aura(197908)) and (max_power(0) > 0 and power_pct(0) <= 70)) or ((((knows(197908) and ready(197908)) and not has_aura(197908)) and not (max_power(0) > 0 and power_pct(0) <= 70)) and count(party_members, hp_pct <= 70) >= 3) -> cast 197908
# Thunder Focus Tea (empower)
when (knows(116680) and ready(116680)) and lowest_friend_hp_pct <= 80 -> cast 116680
# Invoke Yu'lon (3+ at 70%)
when (knows(322118) and ready(322118)) and count(party_members, hp_pct <= 70) >= 3 -> cast 322118
# Invoke Chi-Ji (3+ at 75%)
when (knows(325197) and ready(325197)) and count(party_members, hp_pct <= 75) >= 3 -> cast 325197
# Enveloping Mist (<=60%)
when (knows(124682) and lowest_friend_hp_pct <= 60) and (not target_aura(124682) or target_aura_remaining(124682) <= 2000) -> cast 124682 lowest_friend
# Renewing Mist (HoT refresh)
when ((knows(115151) and ready(115151)) and lowest_friend_hp_pct < 95) and (not target_aura(119611) or target_aura_remaining(119611) <= 4000) -> cast 115151 lowest_friend
# Vivify (<=80%)
when knows(116670) and lowest_friend_hp_pct <= 80 -> cast 116670 lowest_friend
# Sheilun's Gift (3+ at 75%)
when (knows(399491) and ready(399491)) and count(party_members, hp_pct <= 75) >= 3 -> cast 399491 lowest_friend
# Refreshing Jade Wind (3+ 85%)
when (knows(196725) and ready(196725)) and count(party_members, hp_pct <= 85) >= 3 -> cast 196725
# Jadefire Stomp (2+ at 85%)
when (knows(388193) and ready(388193)) and count(party_members, hp_pct <= 85) >= 2 -> cast 388193
# Chi Burst (2+ at 80%)
when (knows(123986) and ready(123986)) and count(party_members, hp_pct <= 80) >= 2 -> cast 123986
# Chi Wave (<=85%)
when (knows(115098) and ready(115098)) and lowest_friend_hp_pct <= 85 -> cast 115098 lowest_friend
# Invoke Xuen (DPS, group full)
when (((in_combat and knows(123904)) and ready(123904)) and victim) and count(party_members, hp_pct <= 92) == 0 -> cast 123904
# Rising Sun Kick (filler)
when (((in_combat and count(party_members, hp_pct <= 92) == 0) and knows(107428)) and ready(107428)) and victim -> cast 107428 victim
# Blackout Kick (filler)
when (((in_combat and count(party_members, hp_pct <= 92) == 0) and knows(100784)) and ready(100784)) and victim -> cast 100784 victim
# Tiger Palm (filler)
when ((in_combat and count(party_members, hp_pct <= 92) == 0) and knows(100780)) and victim -> cast 100780 victim
# Soothing Mist (channel filler)
when ready(115175) and lowest_friend_hp_pct <= (in_combat ? 60 : 95) -> cast 115175 lowest_friend
# Idle
when is_alive -> noop
