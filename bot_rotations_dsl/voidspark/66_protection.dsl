strategy voidspark
spec 66
comment Voidspark Apl_Paladin_Protection (spec 66, class 2): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Paladin_Protection.cpp (spec 66, class 2) by
# `tools/voidspark-compiler --dsl --publish` (31 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_paladin.dsl

# Devotion Aura
when knows(465) and not has_aura(465) -> cast 465
# Lay on Hands (<=15%)
when ((knows(633) and ready(633)) and not has_aura(25771)) and self_hp_pct <= 15 -> cast 633 self
# Divine Shield (panic)
when ((((in_combat and knows(642)) and ready(642)) and not has_aura(25771)) and self_hp_pct <= 15) and not ready(633) -> cast 642
# Word of Glory (self heal)
when ((power(9) >= 3 and self_hp_pct <= 35) and ((knows(315921) and ready(315921)) and 315921) or (not (knows(315921) and ready(315921)) and ((knows(85673) and ready(85673)) and 85673)) != 0) and (knows(315921) and ready(315921)) -> cast 315921 self
# Word of Glory (self heal)
when ((power(9) >= 3 and self_hp_pct <= 35) and ((knows(315921) and ready(315921)) and 315921) or (not (knows(315921) and ready(315921)) and ((knows(85673) and ready(85673)) and 85673)) != 0) and (knows(85673) and ready(85673)) -> cast 85673 self
# Hand of Reckoning (taunt)
when ((in_combat and knows(62124)) and ready(62124)) and untaunted_enemy -> cast 62124 untaunted
# Rebuke (interrupt)
when (knows(96231) and ready(96231)) and kick_target(in_battleground or in_arena, 5) -> cast 96231 kick_target(in_battleground or in_arena, 5)
# Hammer of Justice (fb)
when (((victim and knows(853)) and ready(853)) and not ready(96231)) and kick_target(in_battleground or in_arena, 10) -> cast 853 kick_target(in_battleground or in_arena, 10)
# Ardent Defender (<=30%)
when ((in_combat and knows(31850)) and ready(31850)) and self_hp_pct <= 30 -> cast 31850
# Guardian of Ancient Kings
when ((in_combat and knows(86659)) and ready(86659)) and self_hp_pct <= 50 -> cast 86659
# Divine Protection (<=60%)
when (((in_combat and knows(498)) and ready(498)) and not has_aura(498)) and self_hp_pct <= 60 -> cast 498
# Aegis of Light
when ((((in_combat and ((knows(353367) and ready(353367)) and 353367) or (not (knows(353367) and ready(353367)) and ((knows(358934) and ready(358934)) and 358934)) != 0) and group_members) or ((in_combat and ((knows(353367) and ready(353367)) and 353367) or (not (knows(353367) and ready(353367)) and ((knows(358934) and ready(358934)) and 358934)) != 0) and not group_members)) and (count(party_members, not ((not alive or max_hp <= 0) or hp <= 0) and ((hp * 100) / max_hp) <= 60) >= 2 and self_hp_pct <= 70)) and (knows(353367) and ready(353367)) -> cast 353367
# Aegis of Light
when ((((in_combat and ((knows(353367) and ready(353367)) and 353367) or (not (knows(353367) and ready(353367)) and ((knows(358934) and ready(358934)) and 358934)) != 0) and group_members) or ((in_combat and ((knows(353367) and ready(353367)) and 353367) or (not (knows(353367) and ready(353367)) and ((knows(358934) and ready(358934)) and 358934)) != 0) and not group_members)) and (count(party_members, not ((not alive or max_hp <= 0) or hp <= 0) and ((hp * 100) / max_hp) <= 60) >= 2 and self_hp_pct <= 70)) and (knows(358934) and ready(358934)) -> cast 358934
# Aura Mastery
when ((in_combat and knows(31821)) and ready(31821)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) and self_hp_pct <= 70) -> cast 31821
# BoSac (low ally)
when ((((((knows(6940) and ready(6940)) and self_hp_pct > 70) and lowest_hp_on_map(map_id, unknown, 45)) and lowest_hp_on_map_online) and lowest_hp_on_map_max_hp > 0) and ((lowest_hp_on_map_hp * 100) / lowest_hp_on_map_max_hp) <= 30) and lowest_hp_on_map_guid != self_guid -> cast 6940 lowest_hp_on_map(map_id, unknown, 45)
# Blessing of Protection
when ((((((knows(1022) and ready(1022)) and lowest_hp_on_map(map_id, unknown, 45)) and lowest_hp_on_map_role != tank) and lowest_hp_on_map_online) and lowest_hp_on_map_hp > 0) and ((lowest_hp_on_map_hp * 100) / lowest_hp_on_map_max_hp) <= 25) and not target_aura(25771) -> cast 1022 lowest_hp_on_map(map_id, unknown, 45)
# Avenging Wrath
when ((victim and ((knows(384376) and ready(384376)) and 384376) or (not (knows(384376) and ready(384376)) and ((knows(31884) and ready(31884)) and 31884)) != 0) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or attackers >= 3)) and (knows(384376) and ready(384376)) -> cast 384376
# Avenging Wrath
when ((victim and ((knows(384376) and ready(384376)) and 384376) or (not (knows(384376) and ready(384376)) and ((knows(31884) and ready(31884)) and 31884)) != 0) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or attackers >= 3)) and (knows(31884) and ready(31884)) -> cast 31884
# Moment of Glory
when ((victim and knows(327193)) and ready(327193)) and attackers >= 3 -> cast 327193
# Shield of the Righteous
when ((victim and knows(53600)) and ready(53600)) and power(9) >= 3 -> cast 53600
# Avenger's Shield
when (victim and knows(31935)) and ready(31935) -> cast 31935 victim
# Judgment
when (victim and (((knows(275779) and ready(275779)) and 275779) or (not (knows(275779) and ready(275779)) and ((knows(315867) and ready(315867)) and 315867))) or ((not (knows(275779) and ready(275779)) and not (knows(315867) and ready(315867))) and ((knows(20271) and ready(20271)) and 20271)) != 0) and (knows(275779) and ready(275779)) -> cast 275779 victim
# Judgment
when (victim and (((knows(275779) and ready(275779)) and 275779) or (not (knows(275779) and ready(275779)) and ((knows(315867) and ready(315867)) and 315867))) or ((not (knows(275779) and ready(275779)) and not (knows(315867) and ready(315867))) and ((knows(20271) and ready(20271)) and 20271)) != 0) and (knows(315867) and ready(315867)) -> cast 315867 victim
# Judgment
when (victim and (((knows(275779) and ready(275779)) and 275779) or (not (knows(275779) and ready(275779)) and ((knows(315867) and ready(315867)) and 315867))) or ((not (knows(275779) and ready(275779)) and not (knows(315867) and ready(315867))) and ((knows(20271) and ready(20271)) and 20271)) != 0) and (knows(20271) and ready(20271)) -> cast 20271 victim
# Eye of Tyr (2+ AoE)
when ((victim and knows(387174)) and ready(387174)) and enemies_within(8) >= 2 -> cast 387174
# Hammer of Wrath
when (((victim and knows(24275)) and ready(24275)) and not ((not victim_info or victim_max_hp <= 0) or victim_hp <= 0)) and ((((victim_hp * 100) / victim_max_hp) <= 20 or has_aura(31884)) or has_aura(384376)) -> cast 24275 victim
# Consecration (maintain)
when ((in_combat and ((knows(327980) and ready(327980)) and 327980) or (not (knows(327980) and ready(327980)) and ((knows(26573) and ready(26573)) and 26573)) != 0) and (not has_aura(327980) and not has_aura(26573))) and (knows(327980) and ready(327980)) -> cast 327980
# Consecration (maintain)
when ((in_combat and ((knows(327980) and ready(327980)) and 327980) or (not (knows(327980) and ready(327980)) and ((knows(26573) and ready(26573)) and 26573)) != 0) and (not has_aura(327980) and not has_aura(26573))) and (knows(26573) and ready(26573)) -> cast 26573
# Blessed Hammer
when (victim and knows(204019)) and ready(204019) -> cast 204019
# Hammer of the Righteous
when ((victim and not knows(204019)) and knows(53595)) and ready(53595) -> cast 53595 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
