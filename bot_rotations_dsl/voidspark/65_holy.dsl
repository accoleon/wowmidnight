strategy voidspark
spec 65
comment Voidspark Apl_Paladin_Holy (spec 65, class 2): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Paladin_Holy.cpp (spec 65, class 2) by
# `tools/voidspark-compiler --dsl --publish` (37 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_paladin.dsl

# Cancel heal — swap to lower target
when 0 -> cancel_cast
# Devotion Aura
when knows(465) and not has_aura(465) -> cast 465
# Lay on Hands (<=15%)
when (((knows(633) and ready(633)) and not (lowest_friend_guid != self_guid and target_aura(25771))) and not (lowest_friend_guid == self_guid and has_aura(25771))) and lowest_friend_hp_pct <= 15 -> cast 633 lowest_friend
# Divine Shield (panic)
when ((((in_combat and knows(642)) and ready(642)) and not has_aura(25771)) and self_hp_pct <= 15) and not ready(633) -> cast 642
# Word of Glory self (<=50%)
when ((knows(85673) and ready(85673)) and power(9) >= 3) and self_hp_pct <= 50 -> cast 85673 self
# Hand of Reckoning (peel)
when (((in_combat and knows(62124)) and ready(62124)) and self_hp_pct <= 40) and untaunted_enemy(40) -> cast 62124 untaunted_enemy(40)
# Rebuke (interrupt)
when (knows(96231) and ready(96231)) and kick_target(in_battleground or in_arena, 5) -> cast 96231 kick_target(in_battleground or in_arena, 5)
# Hammer of Justice (fb)
when ((knows(853) and ready(853)) and not ready(96231)) and kick_target(in_battleground or in_arena, 10) -> cast 853 kick_target(in_battleground or in_arena, 10)
# Blinding Light (3+ AoE)
when (knows(115750) and ready(115750)) and (enemies_within(10) >= 3 and self_hp_pct <= 50) -> cast 115750
# Divine Protection (<=45%)
when (((in_combat and knows(498)) and ready(498)) and not has_aura(498)) and self_hp_pct <= 45 -> cast 498
# Blessing of Protection
when (((knows(1022) and ready(1022)) and not (not lowest_friend_valid or lowest_friend_guid == self_guid)) and not target_aura(25771)) and lowest_friend_hp_pct <= 25 -> cast 1022 lowest_friend
# BoSac (tank <=30%)
when (((knows(6940) and ready(6940)) and self_hp_pct > 80) and not ((not group_tank or group_tank_max_hp <= 0) or group_tank_hp <= 0)) and ((group_tank_hp * 100) / group_tank_max_hp) <= 30 -> cast 6940 group_tank
# Beacon of Light (tank)
when (knows(53563) and group_tank) and not target_aura(53563) -> cast 53563 group_tank
# Beacon of Faith (2nd tank)
when (knows(156910) and group_members) and any(party_members, ((not (not alive or hp <= 0) and guid != self_guid) and not target_aura(53563)) and ((role == tank or role == dps) and not target_aura(156910))) -> cast 156910 first(party_members, not has_aura(156910))
# Aura Mastery
when ((in_combat and knows(31821)) and ready(31821)) and count(party_members, hp_pct <= 50) >= 2 -> cast 31821
# Avenging Wrath
when (((knows(384376) and ready(384376)) and 384376) or (not (knows(384376) and ready(384376)) and ((knows(31884) and ready(31884)) and 31884)) != 0 and count(party_members, hp_pct <= 60) >= 2) and (knows(384376) and ready(384376)) -> cast 384376
# Avenging Wrath
when (((knows(384376) and ready(384376)) and 384376) or (not (knows(384376) and ready(384376)) and ((knows(31884) and ready(31884)) and 31884)) != 0 and count(party_members, hp_pct <= 60) >= 2) and (knows(31884) and ready(31884)) -> cast 31884
# Holy Avenger
when (knows(105809) and ready(105809)) and count(party_members, hp_pct <= 70) >= 2 -> cast 105809
# Divine Toll
when (knows(304971) and ready(304971)) and count(party_members, hp_pct <= 70) >= 2 -> cast 304971 lowest_friend
# Tyr's Deliverance
when (knows(200652) and ready(200652)) and count(party_members, hp_pct <= 80) >= 3 -> cast 200652
# Beacon of Virtue (3+ wounded)
when ((knows(200025) and ready(200025)) and power(9) >= 3) and count(party_members, hp_pct <= 70) >= 3 -> cast 200025 lowest_friend
# Cleanse Toxins (poison/disease)
when ((knows(440013) and ready(440013)) and (dispel_disease_poison or (self_dispellable(3) or self_dispellable(4)))) and dispel_disease_poison -> cast 440013 dispel_disease_poison
# Cleanse Toxins (poison/disease)
when ((knows(440013) and ready(440013)) and (dispel_disease_poison or (self_dispellable(3) or self_dispellable(4)))) and (self_dispellable(3) or self_dispellable(4)) -> cast 440013 self
# Cleanse (dispel)
when ((knows(4987) and ready(4987)) and (dispel_magic_disease_poison or ((self_dispellable(1) or self_dispellable(3)) or self_dispellable(4)))) and dispel_magic_disease_poison -> cast 4987 dispel_magic_disease_poison
# Cleanse (dispel)
when ((knows(4987) and ready(4987)) and (dispel_magic_disease_poison or ((self_dispellable(1) or self_dispellable(3)) or self_dispellable(4)))) and ((self_dispellable(1) or self_dispellable(3)) or self_dispellable(4)) -> cast 4987 self
# Light of Dawn (2+ wounded)
when ((knows(85222) and ready(85222)) and power(9) >= 3) and count(party_members, hp_pct <= 75) >= 2 -> cast 85222
# Holy Shock (heal)
when (knows(20473) and ready(20473)) and lowest_friend_hp_pct < 100 -> cast 20473 lowest_friend
# Word of Glory (<=80%)
when ((knows(85673) and ready(85673)) and power(9) >= 3) and lowest_friend_hp_pct <= 80 -> cast 85673 lowest_friend
# Flash of Light (<=50%)
when knows(19750) and lowest_friend_hp_pct <= 50 -> cast 19750 lowest_friend
# Holy Light (<=85%)
when (knows(82326) and lowest_friend_hp_pct <= 85) and not (is_moving and not can_cast_while_moving(82326)) -> cast 82326 lowest_friend
# Judgment (filler)
when ((in_combat and victim) and (((knows(275773) and ready(275773)) and 275773) or (not (knows(275773) and ready(275773)) and ((knows(315867) and ready(315867)) and 315867))) or ((not (knows(275773) and ready(275773)) and not (knows(315867) and ready(315867))) and ((knows(20271) and ready(20271)) and 20271)) != 0) and (knows(275773) and ready(275773)) -> cast 275773 victim
# Judgment (filler)
when ((in_combat and victim) and (((knows(275773) and ready(275773)) and 275773) or (not (knows(275773) and ready(275773)) and ((knows(315867) and ready(315867)) and 315867))) or ((not (knows(275773) and ready(275773)) and not (knows(315867) and ready(315867))) and ((knows(20271) and ready(20271)) and 20271)) != 0) and (knows(315867) and ready(315867)) -> cast 315867 victim
# Judgment (filler)
when ((in_combat and victim) and (((knows(275773) and ready(275773)) and 275773) or (not (knows(275773) and ready(275773)) and ((knows(315867) and ready(315867)) and 315867))) or ((not (knows(275773) and ready(275773)) and not (knows(315867) and ready(315867))) and ((knows(20271) and ready(20271)) and 20271)) != 0) and (knows(20271) and ready(20271)) -> cast 20271 victim
# Holy Shock damage (filler)
when (((in_combat and count(party_members, hp_pct <= 92) == 0) and knows(20473)) and ready(20473)) and victim -> cast 20473 victim
# Hammer of Wrath (filler)
when (((((in_combat and count(party_members, hp_pct <= 92) == 0) and knows(24275)) and ready(24275)) and victim) and not ((not victim_info or victim_max_hp <= 0) or victim_hp <= 0)) and ((((victim_hp * 100) / victim_max_hp) <= 20 or has_aura(31884)) or has_aura(384376)) -> cast 24275 victim
# Crusader Strike (filler)
when (((in_combat and count(party_members, hp_pct <= 92) == 0) and knows(35395)) and ready(35395)) and victim -> cast 35395 victim
# Idle
when is_alive -> noop
