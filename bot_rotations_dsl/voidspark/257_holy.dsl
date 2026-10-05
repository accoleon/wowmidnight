strategy voidspark
spec 257
comment Voidspark Apl_Priest_Holy (spec 257, class 5): imported ladder
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_ladder 1

# Imported from Voidspark's Apl_Priest_Holy.cpp (spec 257, class 5) by
# `tools/voidspark-compiler --dsl --publish` (42 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

# Cancel heal — swap to lower target
when 0 -> cancel_cast
# Mass Resurrection (OOC)
when (((not in_combat and knows(212036)) and ready(212036)) and group_members) and count(party_members, alive and hp <= 0) >= 2 -> cast 212036
# Resurrection (OOC)
when ((not in_combat and knows(2006)) and ready(2006)) and dead_member(map_id) -> cast 2006 dead_member
# HW: Chastise (interrupt)
when (knows(88625) and ready(88625)) and kick_target(in_battleground or in_arena, 30) -> cast 88625 kick
# Psychic Scream (panic AoE)
when ((in_combat and knows(8122)) and ready(8122)) and (attackers >= 3 and self_hp_pct <= 50) -> cast 8122
# Leap of Faith (peel tank)
when ((((knows(73325) and ready(73325)) and not (not group_tank or group_tank_hp <= 0)) and group_tank_guid != self_guid) and group_tank_max_hp > 0) and ((group_tank_hp * 100) / group_tank_max_hp) <= 30 -> cast 73325 group_tank
# Fade (threat)
when (((in_combat and knows(586)) and ready(586)) and self_hp_pct <= 60) and attackers >= 1 -> cast 586
# Desperate Prayer (<=40%)
when (knows(19236) and ready(19236)) and self_hp_pct <= 40 -> cast 19236
# PW: Shield self (<=55%)
when ((((in_combat and knows(17)) and ready(17)) and self_hp_pct <= 55) and enemies_within(40) != 0) and not target_aura(6788) -> cast 17 self
# Purify / Purify Disease
when ((((not (not (knows(527) and ready(527)) and not (knows(440006) and ready(440006))) and (dispel_candidate(1) and (knows(527) and ready(527)))) or ((not (not (knows(527) and ready(527)) and not (knows(440006) and ready(440006))) and not (dispel_candidate(1) and (knows(527) and ready(527)))) and (dispel_candidate(3) and (knows(440006) and ready(440006))))) or (((not (not (knows(527) and ready(527)) and not (knows(440006) and ready(440006))) and not (dispel_candidate(1) and (knows(527) and ready(527)))) and not (dispel_candidate(3) and (knows(440006) and ready(440006)))) and ((knows(527) and ready(527)) and self_dispellable(1)))) or ((((not (not (knows(527) and ready(527)) and not (knows(440006) and ready(440006))) and not (dispel_candidate(1) and (knows(527) and ready(527)))) and not (dispel_candidate(3) and (knows(440006) and ready(440006)))) and not ((knows(527) and ready(527)) and self_dispellable(1))) and ((knows(440006) and ready(440006)) and self_dispellable(3)))) and ((knows(527) and ready(527)) and dispel_candidate(1)) -> cast 527 dispel_candidate
# Purify / Purify Disease
when ((((not (not (knows(527) and ready(527)) and not (knows(440006) and ready(440006))) and (dispel_candidate(1) and (knows(527) and ready(527)))) or ((not (not (knows(527) and ready(527)) and not (knows(440006) and ready(440006))) and not (dispel_candidate(1) and (knows(527) and ready(527)))) and (dispel_candidate(3) and (knows(440006) and ready(440006))))) or (((not (not (knows(527) and ready(527)) and not (knows(440006) and ready(440006))) and not (dispel_candidate(1) and (knows(527) and ready(527)))) and not (dispel_candidate(3) and (knows(440006) and ready(440006)))) and ((knows(527) and ready(527)) and self_dispellable(1)))) or ((((not (not (knows(527) and ready(527)) and not (knows(440006) and ready(440006))) and not (dispel_candidate(1) and (knows(527) and ready(527)))) and not (dispel_candidate(3) and (knows(440006) and ready(440006)))) and not ((knows(527) and ready(527)) and self_dispellable(1))) and ((knows(440006) and ready(440006)) and self_dispellable(3)))) and ((not (knows(527) and ready(527)) and (knows(440006) and ready(440006))) and dispel_candidate(3)) -> cast 440006 dispel_candidate
# Purify / Purify Disease
when ((((not (not (knows(527) and ready(527)) and not (knows(440006) and ready(440006))) and (dispel_candidate(1) and (knows(527) and ready(527)))) or ((not (not (knows(527) and ready(527)) and not (knows(440006) and ready(440006))) and not (dispel_candidate(1) and (knows(527) and ready(527)))) and (dispel_candidate(3) and (knows(440006) and ready(440006))))) or (((not (not (knows(527) and ready(527)) and not (knows(440006) and ready(440006))) and not (dispel_candidate(1) and (knows(527) and ready(527)))) and not (dispel_candidate(3) and (knows(440006) and ready(440006)))) and ((knows(527) and ready(527)) and self_dispellable(1)))) or ((((not (not (knows(527) and ready(527)) and not (knows(440006) and ready(440006))) and not (dispel_candidate(1) and (knows(527) and ready(527)))) and not (dispel_candidate(3) and (knows(440006) and ready(440006)))) and not ((knows(527) and ready(527)) and self_dispellable(1))) and ((knows(440006) and ready(440006)) and self_dispellable(3)))) and ((not (knows(527) and ready(527)) and not (knows(440006) and ready(440006))) and ((knows(527) and ready(527)) and self_dispellable(1))) -> cast 527 self
# Purify / Purify Disease
when ((((not (not (knows(527) and ready(527)) and not (knows(440006) and ready(440006))) and (dispel_candidate(1) and (knows(527) and ready(527)))) or ((not (not (knows(527) and ready(527)) and not (knows(440006) and ready(440006))) and not (dispel_candidate(1) and (knows(527) and ready(527)))) and (dispel_candidate(3) and (knows(440006) and ready(440006))))) or (((not (not (knows(527) and ready(527)) and not (knows(440006) and ready(440006))) and not (dispel_candidate(1) and (knows(527) and ready(527)))) and not (dispel_candidate(3) and (knows(440006) and ready(440006)))) and ((knows(527) and ready(527)) and self_dispellable(1)))) or ((((not (not (knows(527) and ready(527)) and not (knows(440006) and ready(440006))) and not (dispel_candidate(1) and (knows(527) and ready(527)))) and not (dispel_candidate(3) and (knows(440006) and ready(440006)))) and not ((knows(527) and ready(527)) and self_dispellable(1))) and ((knows(440006) and ready(440006)) and self_dispellable(3)))) and (((not (knows(527) and ready(527)) and not (knows(440006) and ready(440006))) and not ((knows(527) and ready(527)) and self_dispellable(1))) and ((knows(440006) and ready(440006)) and self_dispellable(3))) -> cast 440006 self
# Mass Dispel (raid)
when ((knows(32375) and ready(32375)) and count(party_members, dispellable(1)) >= 3) and count(party_members, dispellable(1)) > 0 -> cast_at 32375 at self
# Guardian Spirit (ally panic)
when (knows(47788) and ready(47788)) and lowest_friend_hp_pct <= 25 -> cast 47788 lowest_friend
# Divine Hymn (raid panic)
when (knows(64843) and ready(64843)) and count(party_members, hp_pct <= 50) >= 3 -> cast 64843
# HW: Salvation (4+ at <=50%)
when (knows(265202) and ready(265202)) and count(party_members, hp_pct <= 50) >= 4 -> cast 265202
# HW: Serenity (instant <=60%)
when (knows(2050) and ready(2050)) and lowest_friend_hp_pct <= 60 -> cast 2050 lowest_friend
# Apotheosis (Holy Word CDR)
when ((in_combat and knows(200183)) and ready(200183)) and count(party_members, hp_pct <= 75) >= 3 -> cast 200183
# PW: Life (<=35%)
when (knows(373481) and ready(373481)) and lowest_friend_hp_pct <= 35 -> cast 373481 lowest_friend
# Vampiric Embrace
when ((in_combat and knows(15286)) and ready(15286)) and count(party_members, hp_pct <= 75) >= 2 -> cast 15286
# Symbol of Hope (mana)
when (((knows(64901) and ready(64901)) and lowest_mana_caster) and (lowest_mana_caster_max_mana > 0 and ((lowest_mana_caster_mana * 100) / lowest_mana_caster_max_mana) <= 35)) or ((((knows(64901) and ready(64901)) and lowest_mana_caster) and not (lowest_mana_caster_max_mana > 0 and ((lowest_mana_caster_mana * 100) / lowest_mana_caster_max_mana) <= 35)) and (max_power(0) > 0 and power_pct(0) <= 35)) -> cast 64901
# Premonition of Piety
when (knows(438733) and ready(438733)) and count(party_members, hp_pct <= 80) >= 2 -> cast 438733
# Power Infusion
when ((((in_combat and knows(10060)) and ready(10060)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) or ((((in_combat and knows(10060)) and ready(10060)) and not ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) and count(party_members, hp_pct <= 92) == 0)) and prescience_target -> cast 10060 prescience_target
# Power Infusion
when ((((in_combat and knows(10060)) and ready(10060)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) or ((((in_combat and knows(10060)) and ready(10060)) and not ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) and count(party_members, hp_pct <= 92) == 0)) and not prescience_target -> cast 10060 self
# Renew (HoT refresh)
when (knows(139) and lowest_friend_hp_pct < 95) and (not target_aura(139) or target_aura_remaining(139) <= 3000) -> cast 139 lowest_friend
# Prayer of Mending (tank)
when ((knows(33076) and ready(33076)) and (not target_aura(33076) or target_aura_remaining(33076) <= 5000)) and group_tank -> cast 33076 group_tank
# Prayer of Mending (tank)
when ((knows(33076) and ready(33076)) and (not target_aura(33076) or target_aura_remaining(33076) <= 5000)) and not group_tank -> cast 33076 lowest_friend
# Flash Heal (<=50%)
when (knows(2061) and not ((max_power(0) > 0 and power_pct(0) <= 15) and lowest_friend_hp_pct > 35)) and lowest_friend_hp_pct <= 50 -> cast 2061 lowest_friend
# Binding Heal (<=65% other)
when (knows(32546) and not ((max_power(0) > 0 and power_pct(0) <= 15) and lowest_friend_hp_pct > 35)) and ((lowest_friend_hp_pct <= 65 and self_hp_pct <= 80) and lowest_friend_guid != self_guid) -> cast 32546 lowest_friend
# HW: Sanctify (raid spike)
when (knows(34861) and ready(34861)) and count(party_members, hp_pct <= 70) >= 3 -> cast 34861 lowest_friend
# Circle of Healing (3+ at 80%)
when ((knows(204883) and ready(204883)) and not ((max_power(0) > 0 and power_pct(0) <= 15) and lowest_friend_hp_pct > 35)) and count(party_members, hp_pct <= 80) >= 3 -> cast 204883 lowest_friend
# Prayer of Healing (3+ at 80%)
when (knows(596) and not ((max_power(0) > 0 and power_pct(0) <= 15) and lowest_friend_hp_pct > 35)) and count(party_members, hp_pct <= 80) >= 3 -> cast 596 lowest_friend
# Holy Nova (cleave heal+dmg)
when (knows(132157) and attackers >= 2) and count(party_members, hp_pct <= 92) >= 2 -> cast 132157
# Halo (raid heal)
when ((in_combat and knows(120517)) and ready(120517)) and count(party_members, hp_pct <= 85) >= 2 -> cast 120517
# Divine Star (cleave heal)
when ((in_combat and knows(110744)) and ready(110744)) and count(party_members, hp_pct <= 90) >= 2 -> cast 110744
# Heal (efficient filler)
when ((knows(2060) and lowest_friend_hp_pct <= 90) and not ((max_power(0) > 0 and power_pct(0) <= 15) and lowest_friend_hp_pct > 35)) and not (is_moving and not can_cast_while_moving(2060)) -> cast 2060 lowest_friend
# Empyreal Blaze (HF burst)
when (victim and knows(372616)) and ready(372616) -> cast 372616 victim
# Holy Fire (filler / CDR)
when ((victim and count(party_members, hp_pct <= 92) == 0) and knows(14914)) and ready(14914) -> cast 14914 victim
# SW: Pain (filler / CDR)
when ((victim and count(party_members, hp_pct <= 92) == 0) and knows(589)) and (not target_aura(589) or target_aura_remaining(589) <= 3000) -> cast 589 victim
# Smite (filler / CDR)
when ((victim and count(party_members, hp_pct <= 92) == 0) and knows(585)) and not (is_moving and not can_cast_while_moving(585)) -> cast 585 victim
# Idle
when is_alive -> noop
