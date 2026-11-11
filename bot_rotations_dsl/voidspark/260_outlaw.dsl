strategy voidspark
spec 260
comment Voidspark Apl_Rogue_Outlaw (spec 260, class 4): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Rogue_Outlaw.cpp (spec 260, class 4) by
# `tools/voidspark-compiler --dsl --publish` (27 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_rogue.dsl

# Cloak of Shadows (magic emergency)
when ((in_combat and knows(31224)) and ready(31224)) and any(own_auras, is_harmful and dispel_type == 1) -> cast 31224
# Vanish (panic <=25%)
when ((in_combat and knows(1856)) and ready(1856)) and (self_hp_pct <= 25 and attackers >= 1) -> cast 1856
# Evasion (<=40%)
when ((in_combat and knows(5277)) and ready(5277)) and self_hp_pct <= 40 -> cast 5277
# Crimson Vial (<=60%)
when ((in_combat and knows(185311)) and ready(185311)) and self_hp_pct <= 60 -> cast 185311
# Feint (<=60% DR)
when ((in_combat and knows(1966)) and ready(1966)) and self_hp_pct <= 60 -> cast 1966
# Kick (interrupt)
when (knows(1766) and ready(1766)) and kick_target(in_battleground or in_arena, 5) -> cast 1766 kick_target(in_battleground or in_arena, 5)
# Kidney Shot (interrupt fb)
when ((((victim and knows(408)) and ready(408)) and power(4) >= 5) and not ready(1766)) and interruptible_caster -> cast 408 victim
# Blind (panic CC)
when ((knows(2094) and ready(2094)) and attackers >= 2) and self_hp_pct <= 50 -> cast 2094 victim
# Stealth (OOC opener)
when (not in_combat and knows(1784)) and not ((has_aura(1784) or has_aura(115191)) or has_aura(115192)) -> cast 1784
# Ambush (stealth opener)
when ((victim and knows(8676)) and ready(8676)) and ((has_aura(1784) or has_aura(115191)) or has_aura(115192)) -> cast 8676 victim
# Tricks of the Trade
when ((knows(57934) and ready(57934)) and group_tank) and group_tank_guid != self_guid -> cast 57934 group_tank
# Smoke Bomb (3+ AoE)
when ((victim and knows(76577)) and ready(76577)) and attackers >= 3 -> cast 76577
# Grappling Hook (gap close)
when (((victim and knows(195457)) and ready(195457)) and enemies_within(8) == 0) and victim_info -> cast_at 195457 at victim
# Grappling Hook (gap close)
when ((victim and knows(195457)) and ready(195457)) and enemies_within(8) == 0 -> cast 195457
# Adrenaline Rush
when ((victim and knows(13750)) and ready(13750)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(10) >= 3) -> cast 13750
# Killing Spree
when ((victim and knows(51690)) and ready(51690)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 51690 victim
# Blade Rush
when ((victim and knows(271877)) and ready(271877)) and (enemies_within(8) == 0 or enemies_within(10) >= 2) -> cast 271877
# Sepsis
when ((victim and knows(385408)) and ready(385408)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 385408 victim
# Marked for Death
when ((victim and knows(137619)) and ready(137619)) and power(4) <= 1 -> cast 137619 victim
# Echoing Reprimand
when ((victim and knows(385616)) and ready(385616)) and power(4) <= 2 -> cast 385616 victim
# Roll the Bones (5 CP refresh)
when (((((victim and roll_the_bones != 0) and power(4) >= 5) and count(own_auras, ((((spell_id == 193356 or spell_id == 193357) or spell_id == 193358) or spell_id == 193359) or spell_id == 199600) or spell_id == 199603) == 0) or ((((victim and roll_the_bones != 0) and power(4) >= 5) and count(own_auras, ((((spell_id == 193356 or spell_id == 193357) or spell_id == 193358) or spell_id == 193359) or spell_id == 199600) or spell_id == 199603) != 0) and count(own_auras, ((((spell_id == 193356 or spell_id == 193357) or spell_id == 193358) or spell_id == 193359) or spell_id == 199600) or spell_id == 199603) < 2)) or (((((victim and roll_the_bones != 0) and power(4) >= 5) and count(own_auras, ((((spell_id == 193356 or spell_id == 193357) or spell_id == 193358) or spell_id == 193359) or spell_id == 199600) or spell_id == 199603) != 0) and count(own_auras, ((((spell_id == 193356 or spell_id == 193357) or spell_id == 193358) or spell_id == 193359) or spell_id == 199600) or spell_id == 199603) >= 2) and any(own_auras, (((((spell_id == 193356 or spell_id == 193357) or spell_id == 193358) or spell_id == 193359) or spell_id == 199600) or spell_id == 199603) and remaining_ms <= 6000))) and roll_the_bones != 0 -> cast roll_the_bones
# Blade Flurry (2+ AoE)
when (((victim and knows(13877)) and ready(13877)) and not has_aura(13877)) and (aoe_preference or enemies_within(8) >= 2) -> cast 13877
# Between the Eyes (5 CP finisher)
when ((victim and knows(315341)) and ready(315341)) and power(4) >= 5 -> cast 315341 victim
# Dispatch (5 CP spend)
when ((victim and knows(2098)) and ready(2098)) and power(4) >= 5 -> cast 2098 victim
# Pistol Shot (Opportunity)
when ((victim and knows(185763)) and power(4) < 5) and has_aura(195627) -> cast 185763 victim
# Sinister Strike (filler)
when (victim and power(4) < 5) and knows(193315) -> cast 193315 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
