strategy voidspark
spec 268
comment Voidspark Apl_Monk_Brewmaster (spec 268, class 10): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Monk_Brewmaster.cpp (spec 268, class 10) by
# `tools/voidspark-compiler --dsl --publish` (31 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_monk.dsl

# Fortifying Brew (<=30%)
when ((in_combat and knows(115203)) and ready(115203)) and self_hp_pct <= 30 -> cast 115203
# Celestial Brew (<=65% absorb)
when (((in_combat and knows(322507)) and ready(322507)) and not has_aura(322507)) and self_hp_pct <= 65 -> cast 322507
# Purifying Brew (clear stagger)
when (((in_combat and knows(119582)) and ready(119582)) and has_aura(124273)) or ((((in_combat and knows(119582)) and ready(119582)) and not has_aura(124273)) and (has_aura(124274) and self_hp_pct <= 75)) -> cast 119582
# Black Ox Brew (reset charges)
when (((in_combat and knows(115399)) and ready(115399)) and (not ready(119582) and (has_aura(124273) or has_aura(124274)))) or ((((in_combat and knows(115399)) and ready(115399)) and not (not ready(119582) and (has_aura(124273) or has_aura(124274)))) and (not ready(322507) and self_hp_pct <= 50)) -> cast 115399
# Zen Meditation (caster <=45%)
when (((in_combat and knows(115176)) and ready(115176)) and self_hp_pct <= 45) and interruptible_caster -> cast 115176
# Diffuse Magic (caster <=55%)
when (((in_combat and knows(122783)) and ready(122783)) and self_hp_pct <= 55) and interruptible_caster -> cast 122783
# Dampen Harm (boss/<=50%)
when (((in_combat and knows(122278)) and ready(122278)) and self_hp_pct <= 50) or ((((in_combat and knows(122278)) and ready(122278)) and self_hp_pct > 50) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) and self_hp_pct <= 75)) -> cast 122278
# Vivify (panic heal)
when (knows(116670) and ready(116670)) and self_hp_pct <= 25 -> cast 116670 self
# Expel Harm (<=80% self heal)
when ((knows(322101) and ready(322101)) and power(3) >= 15) and self_hp_pct <= 80 -> cast 322101
# Provoke (taunt)
when ((in_combat and knows(115546)) and ready(115546)) and untaunted_enemy -> cast 115546 untaunted
# Spear Hand Strike (interrupt)
when (((knows(116705) and ready(116705)) and ((in_battleground or in_arena) and kick_target(1, 5))) or (((knows(116705) and ready(116705)) and not (in_battleground or in_arena)) and (interruptible_caster and interruptible_caster_guid == victim))) and kick_target(in_battleground or in_arena, 5) -> cast 116705 kick_target(in_battleground or in_arena, 5)
# Paralysis (off-target caster)
when (((in_combat and knows(115078)) and ready(115078)) and not (not interruptible_caster or interruptible_caster_guid == victim)) and not ready(116705) -> cast 115078 interruptible
# Ring of Peace (panic peel)
when ((in_combat and knows(116844)) and ready(116844)) and (attackers >= 4 and self_hp_pct <= 40) -> cast_at 116844 at self
# Leg Sweep (3+ AoE stun)
when ((in_combat and knows(119381)) and ready(119381)) and attackers >= 3 -> cast 119381
# Detox (cleanse)
when (knows(218164) and ready(218164)) and ((dispel_candidate(3) or dispel_candidate(4)) or dispel_candidate(1)) -> cast 218164 dispel_disease_poison_magic
# Invoke Niuzao (boss/4+)
when ((victim and knows(132578)) and ready(132578)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or attackers >= 4) -> cast 132578
# Weapons of Order (CD)
when ((victim and knows(387184)) and ready(387184)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or attackers >= 3) -> cast 387184
# Invoke Xuen (boss CD)
when ((victim and knows(123904)) and ready(123904)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 123904
# Exploding Keg (3+/boss AoE)
when (((victim and knows(325153)) and ready(325153)) and (attackers >= 3 or ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))))) and victim_info -> cast_at 325153 at victim
# Exploding Keg (3+/boss AoE)
when ((victim and knows(325153)) and ready(325153)) and (attackers >= 3 or ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) -> cast 325153 victim
# Bonedust Brew (cleave)
when (((victim and knows(386276)) and ready(386276)) and (attackers >= 2 or ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))))) and victim_info -> cast_at 386276 at victim
# Bonedust Brew (cleave)
when ((victim and knows(386276)) and ready(386276)) and (attackers >= 2 or ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) -> cast_at 386276 at self
# Touch of Death (<=15% or HP-cap)
when ((((victim and knows(322109)) and ready(322109)) and not (not victim_info or victim_max_hp <= 0)) and ((victim_hp * 100) / victim_max_hp) <= 15) or (((((victim and knows(322109)) and ready(322109)) and not (not victim_info or victim_max_hp <= 0)) and ((victim_hp * 100) / victim_max_hp) > 15) and victim_max_hp <= max_hp) -> cast 322109 victim
# Keg Smash (priority + threat)
when ((victim and knows(121253)) and ready(121253)) and power(3) >= 40 -> cast 121253 victim
# Breath of Fire (DoT refresh)
when ((victim and knows(115181)) and ready(115181)) and (not target_aura(123725) or target_aura_remaining(123725) <= 3000) -> cast 115181 victim
# Rushing Jade Wind (2+ AoE)
when (((victim and knows(116847)) and ready(116847)) and attackers >= 2) and not has_aura(116847) -> cast 116847
# Spinning Crane Kick (3+ AoE)
when ((victim and knows(101546)) and power(3) >= 25) and (aoe_preference or attackers >= 3) -> cast 101546
# Blackout Kick (Chi spender)
when (victim and knows(205523)) and ready(205523) -> cast 205523 victim
# Rising Sun Kick
when (victim and knows(107428)) and ready(107428) -> cast 107428 victim
# Tiger Palm (filler / brew CDR)
when (victim and knows(100780)) and power(3) >= 25 -> cast 100780 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
