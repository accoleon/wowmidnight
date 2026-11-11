strategy voidspark
spec 251
comment Voidspark Apl_DeathKnight_Frost (spec 251, class 6): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_DeathKnight_Frost.cpp (spec 251, class 6) by
# `tools/voidspark-compiler --dsl --publish` (27 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_death_knight.dsl

# Raise Ally (battle rez)
when (knows(61999) and ready(61999)) and dead_member_priority(map_id) -> cast 61999 dead_member_priority(map_id)
# Icebound Fortitude (<=35%)
when ((in_combat and knows(48792)) and ready(48792)) and self_hp_pct <= 35 -> cast 48792
# AMS (incoming cast)
when ((in_combat and knows(48707)) and ready(48707)) and interruptible_caster -> cast 48707
# Lichborne
when (((in_combat and knows(49039)) and ready(49039)) and not has_aura(49039)) and self_hp_pct <= 60 -> cast 49039
# Death Strike (Dark Succor)
when (((victim and knows(49998)) and ready(49998)) and has_aura(178819)) and self_hp_pct <= 85 -> cast 49998 victim
# Death Strike (<=70% heal)
when (((victim and knows(49998)) and ready(49998)) and power(6) >= 45) and self_hp_pct <= 70 -> cast 49998 victim
# Mind Freeze (interrupt)
when (knows(47528) and ready(47528)) and kick_target(in_battleground or in_arena, 15) -> cast 47528 kick_target(in_battleground or in_arena, 15)
# Asphyxiate (interrupt fb)
when (((victim and knows(108194)) and ready(108194)) and not ready(47528)) and interruptible_caster -> cast 108194 interruptible
# Death Grip (peel)
when ((knows(49576) and ready(49576)) and interruptible_caster) and interruptible_caster_guid != victim -> cast 49576 interruptible
# Chains of Ice
when ((((victim and knows(45524)) and ready(45524)) and victim_info) and not target_aura(45524)) and enemies_within(8) == 0 -> cast 45524 victim
# Anti-Magic Zone (boss)
when ((victim and knows(51052)) and ready(51052)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast_at 51052 at self
# Pillar of Frost
when ((victim and knows(51271)) and ready(51271)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(10) >= 3) -> cast 51271
# Frostwyrm's Fury
when ((victim and knows(279302)) and ready(279302)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(10) >= 3) -> cast 279302
# Breath of Sindragosa
when (((victim and knows(152279)) and ready(152279)) and power(6) >= 50) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 152279 victim
# Obliteration
when ((victim and knows(281238)) and ready(281238)) and has_aura(51271) -> cast 281238
# Empower Rune Weapon
when ((victim and knows(47568)) and ready(47568)) and (has_aura(51271) or power(6) <= 30) -> cast 47568
# Horn of Winter
when ((victim and knows(57330)) and ready(57330)) and power(6) <= 50 -> cast 57330
# Remorseless Winter
when (victim and knows(196770)) and ready(196770) -> cast 196770
# Glacial Advance (2+ AoE)
when ((victim and knows(194913)) and power(6) >= 30) and (aoe_preference or enemies_within(15) >= 2) -> cast 194913 victim
# Howling Blast (Rime)
when (victim and knows(49184)) and has_aura(59057) -> cast 49184 victim
# Frost Fever (refresh)
when (victim and knows(49184)) and (not target_aura(195621) or target_aura_remaining(195621) <= 4000) -> cast 49184 victim
# Obliterate (KM proc)
when (victim and knows(49020)) and has_aura(51128) -> cast 49020 victim
# Frost Strike (cap-spend)
when ((victim and knows(49143)) and ready(49143)) and power(6) >= 80 -> cast 49143 victim
# Obliterate
when (victim and knows(49020)) and ready(49020) -> cast 49020 victim
# Frost Strike (RP filler)
when ((victim and knows(49143)) and ready(49143)) and power(6) >= 25 -> cast 49143 victim
# Howling Blast (filler)
when (victim and knows(49184)) and ready(49184) -> cast 49184 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
