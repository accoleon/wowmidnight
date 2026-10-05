strategy voidspark
spec 256
comment Voidspark Apl_Priest_Discipline (spec 256, class 5): imported ladder
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_ladder 1

# Imported from Voidspark's Apl_Priest_Discipline.cpp (spec 256, class 5) by
# `tools/voidspark-compiler --dsl --publish` (41 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

# Cancel heal — swap to lower target
when 0 -> cancel_cast
# Mass Resurrection (OOC)
when (((not in_combat and knows(212036)) and ready(212036)) and group_members) and count(party_members, alive and hp <= 0) >= 2 -> cast 212036
# Resurrection (OOC)
when ((not in_combat and knows(2006)) and ready(2006)) and dead_member(map_id) -> cast 2006 dead_member
# Pain Suppression (ally <=30%)
when (knows(33206) and ready(33206)) and lowest_friend_hp_pct <= 30 -> cast 33206 lowest_friend
# PW: Barrier (3+ at 50%)
when ((knows(62618) and ready(62618)) and count(party_members, hp_pct <= 50) >= 3) and group_tank -> cast 62618 group_tank
# PW: Barrier (3+ at 50%)
when ((knows(62618) and ready(62618)) and count(party_members, hp_pct <= 50) >= 3) and not group_tank -> cast 62618 self
# Desperate Prayer (self <=40%)
when (knows(19236) and ready(19236)) and self_hp_pct <= 40 -> cast 19236
# PW: Life (<=35%)
when (knows(373481) and ready(373481)) and lowest_friend_hp_pct <= 35 -> cast 373481 lowest_friend
# Leap of Faith (peel tank)
when ((((knows(73325) and ready(73325)) and not (not group_tank or group_tank_hp <= 0)) and group_tank_guid != self_guid) and group_tank_max_hp > 0) and ((group_tank_hp * 100) / group_tank_max_hp) <= 30 -> cast 73325 group_tank
# Fade (threat / DR)
when (((in_combat and knows(586)) and ready(586)) and self_hp_pct <= 55) and attackers >= 1 -> cast 586
# Vampiric Embrace
when ((in_combat and knows(15286)) and ready(15286)) and count(party_members, hp_pct <= 75) >= 2 -> cast 15286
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
# Silence (interrupt)
when (((knows(15487) and ready(15487)) and ((in_battleground or in_arena) and kick_target(1, 30))) or (((knows(15487) and ready(15487)) and not (in_battleground or in_arena)) and (interruptible_caster and interruptible_caster_guid == victim))) and kick_target(in_battleground or in_arena, 30) -> cast 15487 kick
# Psychic Scream (panic AoE)
when ((in_combat and knows(8122)) and ready(8122)) and (attackers >= 3 and self_hp_pct <= 50) -> cast 8122
# Rapture (free shields)
when (knows(47536) and ready(47536)) and count(party_members, hp_pct <= 70) >= 3 -> cast 47536 lowest_friend
# Evangelism (extend Atone)
when ((((knows(472433) and ready(472433)) or (not (knows(472433) and ready(472433)) and (knows(246287) and ready(246287)))) and 472433 != 0) and count(party_members, hp_pct <= 80) >= 3) and (knows(472433) and ready(472433)) -> cast 472433
# Spirit Shell (banked absorbs)
when (knows(109964) and ready(109964)) and count(party_members, hp_pct <= 85) >= 2 -> cast 109964
# Ultimate Penitence (burst)
when ((in_combat and knows(421453)) and ready(421453)) and count(party_members, hp_pct <= 60) >= 2 -> cast 421453 lowest_friend
# Boon of the Ascended
when ((in_combat and knows(325013)) and ready(325013)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or count(party_members, hp_pct <= 75) >= 2) -> cast 325013
# Power Infusion (DPS)
when ((((in_combat and knows(10060)) and ready(10060)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) or ((((in_combat and knows(10060)) and ready(10060)) and not ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) and count(party_members, hp_pct <= 92) == 0)) and prescience_target -> cast 10060 prescience_target
# Power Infusion (DPS)
when ((((in_combat and knows(10060)) and ready(10060)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) or ((((in_combat and knows(10060)) and ready(10060)) and not ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) and count(party_members, hp_pct <= 92) == 0)) and not prescience_target -> cast 10060 self
# Mindbender
when ((victim and knows(200174)) and ready(200174)) and in_combat -> cast 200174 victim
# Shadowfiend
when (((victim and knows(34433)) and ready(34433)) and not knows(200174)) and in_combat -> cast 34433 victim
# PW: Radiance (3+ at 90%)
when (knows(194509) and ready(194509)) and count(party_members, hp_pct <= 90) >= 3 -> cast 194509 lowest_friend
# PW: Shield (tank atonement)
when (((knows(17) and not (not group_tank or group_tank_hp <= 0)) and not target_aura(6788)) and not target_aura(17)) and (not target_aura(81749) or target_aura_remaining(81749) <= 4000) -> cast 17 group_tank
# PW: Shield (lowest atonement)
when ((knows(17) and lowest_friend_hp_pct < 95) and not target_aura(6788)) and (not target_aura(17) and (not target_aura(81749) or target_aura_remaining(81749) <= 4000)) -> cast 17 lowest_friend
# Penance (heal/dmg channel)
when (((knows(47540) and ready(47540)) and lowest_friend_hp_pct <= 80) or (((knows(47540) and ready(47540)) and lowest_friend_hp_pct > 80) and victim)) and lowest_friend_hp_pct <= 80 -> cast 47540 lowest_friend
# Penance (heal/dmg channel)
when (((knows(47540) and ready(47540)) and lowest_friend_hp_pct <= 80) or (((knows(47540) and ready(47540)) and lowest_friend_hp_pct > 80) and victim)) and lowest_friend_hp_pct > 80 -> cast 47540 victim
# Halo (AoE atone-feed)
when ((in_combat and knows(120517)) and ready(120517)) and (count(party_members, hp_pct <= 85) >= 2 or attackers >= 2) -> cast 120517
# Divine Star (cleave)
when ((in_combat and knows(110744)) and ready(110744)) and (count(party_members, hp_pct <= 90) >= 2 or attackers >= 2) -> cast 110744
# Mindgames
when (victim and knows(375901)) and ready(375901) -> cast 375901 victim
# Schism (424509)
when (victim and knows(424509)) and ready(424509) -> cast 424509 victim
# SW: Death (<=20% execute)
when (((victim and knows(32379)) and ready(32379)) and not (not victim_info or victim_max_hp <= 0)) and ((victim_hp * 100) / victim_max_hp) <= 20 -> cast 32379 victim
# Mind Blast
when (victim and knows(8092)) and ready(8092) -> cast 8092 victim
# SW: Pain (refresh, DoT)
when (victim and knows(589)) and (not target_aura(589) or target_aura_remaining(589) <= 3000) -> cast 589 victim
# Smite (atonement filler)
when (victim and knows(585)) and not (is_moving and not can_cast_while_moving(585)) -> cast 585 victim
# Idle
when is_alive -> noop
