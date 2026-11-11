strategy voidspark
spec 70
comment Voidspark Apl_Paladin_Retribution (spec 70, class 2): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Paladin_Retribution.cpp (spec 70, class 2) by
# `tools/voidspark-compiler --dsl --publish` (30 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_paladin.dsl

# Devotion Aura
when knows(465) and not has_aura(465) -> cast 465
# Lay on Hands (<=15%)
when (((in_combat and knows(633)) and ready(633)) and not has_aura(25771)) and self_hp_pct <= 15 -> cast 633 self
# Divine Shield (panic)
when (((in_combat and knows(642)) and ready(642)) and not has_aura(25771)) and (self_hp_pct <= 15 and not ready(633)) -> cast 642
# Word of Glory (self heal)
when (knows(85673) and power(9) >= 3) and self_hp_pct <= 50 -> cast 85673 self
# Hand of Reckoning (peel)
when (((knows(62124) and ready(62124)) and not ((not lowest_hp_on_map(map_id, healer, 45) or not lowest_hp_on_map_online) or lowest_hp_on_map_hp <= 0)) and ((lowest_hp_on_map_hp * 100) / lowest_hp_on_map_max_hp) <= 50) and untaunted_enemy(40) -> cast 62124 untaunted_enemy(40)
# Rebuke (interrupt)
when (knows(96231) and ready(96231)) and kick_target(in_battleground or in_arena, 5) -> cast 96231 kick_target(in_battleground or in_arena, 5)
# Hammer of Justice (fb)
when (((victim and knows(853)) and ready(853)) and not ready(96231)) and hammer_of_justice_target -> cast 853 hammer_of_justice_target
# Blinding Light (3+ AoE)
when (knows(115750) and ready(115750)) and (enemies_within(10) >= 3 and self_hp_pct <= 50) -> cast 115750
# Shield of Vengeance
when ((in_combat and knows(184662)) and ready(184662)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or attackers >= 1) -> cast 184662
# Divine Protection (<=50%)
when (((in_combat and ((knows(403876) and ready(403876)) and 403876) or (not (knows(403876) and ready(403876)) and ((knows(498) and ready(498)) and 498)) != 0) and not (has_aura(403876) or has_aura(498))) and self_hp_pct <= 50) and (knows(403876) and ready(403876)) -> cast 403876
# Divine Protection (<=50%)
when (((in_combat and ((knows(403876) and ready(403876)) and 403876) or (not (knows(403876) and ready(403876)) and ((knows(498) and ready(498)) and 498)) != 0) and not (has_aura(403876) or has_aura(498))) and self_hp_pct <= 50) and (knows(498) and ready(498)) -> cast 498
# Blessing of Sacrifice (tank)
when ((((knows(6940) and ready(6940)) and self_hp_pct > 50) and group_tank) and group_tank_hp > 0) and ((group_tank_hp * 100) / group_tank_max_hp) <= 35 -> cast 6940 group_tank
# Blessing of Protection
when ((((((knows(1022) and ready(1022)) and lowest_hp_on_map(map_id, unknown, 45)) and lowest_hp_on_map_online) and lowest_hp_on_map_hp > 0) and lowest_hp_on_map_role != tank) and ((lowest_hp_on_map_hp * 100) / lowest_hp_on_map_max_hp) <= 25) and not target_aura(25771) -> cast 1022 lowest_hp_on_map(map_id, unknown, 45)
# Judgment
when (victim and (((knows(315867) and ready(315867)) and 315867) or (not (knows(315867) and ready(315867)) and ((knows(275773) and ready(275773)) and 275773))) or ((not (knows(315867) and ready(315867)) and not (knows(275773) and ready(275773))) and ((knows(20271) and ready(20271)) and 20271)) != 0) and (knows(315867) and ready(315867)) -> cast 315867 victim
# Judgment
when (victim and (((knows(315867) and ready(315867)) and 315867) or (not (knows(315867) and ready(315867)) and ((knows(275773) and ready(275773)) and 275773))) or ((not (knows(315867) and ready(315867)) and not (knows(275773) and ready(275773))) and ((knows(20271) and ready(20271)) and 20271)) != 0) and (knows(275773) and ready(275773)) -> cast 275773 victim
# Judgment
when (victim and (((knows(315867) and ready(315867)) and 315867) or (not (knows(315867) and ready(315867)) and ((knows(275773) and ready(275773)) and 275773))) or ((not (knows(315867) and ready(315867)) and not (knows(275773) and ready(275773))) and ((knows(20271) and ready(20271)) and 20271)) != 0) and (knows(20271) and ready(20271)) -> cast 20271 victim
# Avenging Wrath
when (((victim and not knows(231895)) and ((knows(384376) and ready(384376)) and 384376) or (not (knows(384376) and ready(384376)) and ((knows(31884) and ready(31884)) and 31884)) != 0) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(10) >= 3)) and (knows(384376) and ready(384376)) -> cast 384376
# Avenging Wrath
when (((victim and not knows(231895)) and ((knows(384376) and ready(384376)) and 384376) or (not (knows(384376) and ready(384376)) and ((knows(31884) and ready(31884)) and 31884)) != 0) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(10) >= 3)) and (knows(31884) and ready(31884)) -> cast 31884
# Crusade
when ((victim and knows(231895)) and ready(231895)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(10) >= 3) -> cast 231895
# Final Reckoning
when (((victim and knows(343721)) and ready(343721)) and power(9) >= 3) and victim_info -> cast_at 343721 at victim
# Final Reckoning
when ((victim and knows(343721)) and ready(343721)) and power(9) >= 3 -> cast 343721 victim
# Execution Sentence
when ((victim and knows(343527)) and ready(343527)) and power(9) >= 3 -> cast 343527 victim
# Hammer of Wrath
when ((victim and knows(24275)) and ready(24275)) and ((((not ((not victim_info or victim_max_hp <= 0) or victim_hp <= 0) and ((victim_hp * 100) / victim_max_hp) <= 20) or has_aura(31884)) or has_aura(384376)) or has_aura(231895)) -> cast 24275 victim
# Wake of Ashes
when ((victim and knows(255937)) and ready(255937)) and power(9) <= 2 -> cast 255937 victim
# Divine Storm (2+ targets)
when (((victim and knows(53385)) and ready(53385)) and power(9) >= 3) and ((aoe_preference or attackers >= 2) or enemies_within(8) >= 2) -> cast 53385
# Templar's Verdict
when ((victim and knows(85256)) and ready(85256)) and power(9) >= 3 -> cast 85256 victim
# Blade of Justice
when (victim and knows(184575)) and ready(184575) -> cast 184575 victim
# Crusader Strike
when (victim and ((knows(342348) and ready(342348)) and 342348) or (not (knows(342348) and ready(342348)) and ((knows(35395) and ready(35395)) and 35395)) != 0) and (knows(342348) and ready(342348)) -> cast 342348 victim
# Crusader Strike
when (victim and ((knows(342348) and ready(342348)) and 342348) or (not (knows(342348) and ready(342348)) and ((knows(35395) and ready(35395)) and 35395)) != 0) and (knows(35395) and ready(35395)) -> cast 35395 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
