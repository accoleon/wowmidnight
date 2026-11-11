strategy voidspark
spec 269
comment Voidspark Apl_Monk_Windwalker (spec 269, class 10): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Monk_Windwalker.cpp (spec 269, class 10) by
# `tools/voidspark-compiler --dsl --publish` (19 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_monk.dsl

# Touch of Karma (<=50%)
when ((in_combat and knows(122470)) and ready(122470)) and self_hp_pct <= 50 -> cast 122470 victim
# Fortifying Brew (<=30%)
when ((in_combat and knows(115203)) and ready(115203)) and self_hp_pct <= 30 -> cast 115203
# Diffuse Magic
when ((in_combat and knows(122783)) and ready(122783)) and any(own_auras, is_harmful and dispel_type == 1) -> cast 122783
# Expel Harm (<=60%)
when ((in_combat and knows(322101)) and ready(322101)) and self_hp_pct <= 60 -> cast 322101
# Spear Hand Strike (interrupt)
when (knows(116705) and ready(116705)) and kick_target(in_battleground or in_arena, 5) -> cast 116705 kick_target(in_battleground or in_arena, 5)
# Leg Sweep (3+ AoE stun)
when (knows(119381) and ready(119381)) and enemies_within(5) >= 3 -> cast 119381
# Ring of Peace (panic)
when (knows(116844) and ready(116844)) and (enemies_within(8) >= 3 and self_hp_pct <= 50) -> cast_at 116844 at self
# Storm, Earth, and Fire
when (((victim and not knows(152173)) and knows(137639)) and ready(137639)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(10) >= 2) -> cast 137639
# Invoke Xuen
when ((victim and knows(123904)) and ready(123904)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 123904 victim
# Touch of Death (<=15%/HP-cap)
when ((victim and knows(322109)) and ready(322109)) and ((not ((not victim_info or victim_max_hp <= 0) or victim_hp <= 0) and ((victim_hp * 100) / victim_max_hp) <= 15) or ((not ((not victim_info or victim_max_hp <= 0) or victim_hp <= 0) and ((victim_hp * 100) / victim_max_hp) > 15) and victim_max_hp <= max_hp)) -> cast 322109 victim
# Flying Serpent Kick (gap)
when ((victim and knows(101545)) and ready(101545)) and enemies_within(8) == 0 -> cast 101545 victim
# Whirling Dragon Punch
when ((victim and knows(152175)) and ready(152175)) and (not ready(107428) and not ready(113656)) -> cast 152175
# Fists of Fury
when (((victim and knows(113656)) and ready(113656)) and last_cast_spell_id != 113656) and power(12) >= 3 -> cast 113656
# Strike of the Windlord
when (victim and knows(392983)) and ready(392983) -> cast 392983
# Rising Sun Kick
when (((victim and knows(107428)) and ready(107428)) and last_cast_spell_id != 107428) and power(12) >= 2 -> cast 107428 victim
# Spinning Crane Kick (3+ AoE)
when (((victim and knows(101546)) and power(12) >= 2) and last_cast_spell_id != 101546) and (aoe_preference or enemies_within(8) >= 3) -> cast 101546
# Blackout Kick (combo strikes)
when (((victim and knows(100784)) and ready(100784)) and last_cast_spell_id != 100784) and power(12) >= 1 -> cast 100784 victim
# Tiger Palm (combo strikes)
when (victim and knows(100780)) and last_cast_spell_id != 100780 -> cast 100780 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
