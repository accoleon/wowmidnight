strategy voidspark
spec 254
comment Voidspark Apl_Hunter_Marksmanship (spec 254, class 3): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Hunter_Marksmanship.cpp (spec 254, class 3) by
# `tools/voidspark-compiler --dsl --publish` (32 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_hunter.dsl

# Revive Pet
when (((not has_aura(155228) and pet_guid) and not has_pet) and knows(982)) and ready(982) -> cast 982
# Mend Pet (<=50%)
when ((has_pet and knows(136)) and ready(136)) and pet_hp_pct <= 50 -> cast 136
# Aspect of the Turtle (<=20%)
when ((in_combat and knows(186265)) and ready(186265)) and self_hp_pct <= (under_player_attack ? 40 : 20) -> cast 186265
# Survival of the Fittest
when ((in_combat and knows(264735)) and ready(264735)) and self_hp_pct <= 60 -> cast 264735
# Exhilaration (<=50%)
when ((in_combat and knows(109304)) and ready(109304)) and self_hp_pct <= 50 -> cast 109304
# Disengage (kite 2+ melee)
when ((in_combat and knows(781)) and ready(781)) and melee_attackers_within(8) >= 2 -> cast 781
# Feign Death (drop aggro)
when ((in_combat and knows(5384)) and ready(5384)) and (self_hp_pct <= 30 and attackers >= 1) -> cast 5384
# Misdirection (tank threat)
when ((knows(34477) and ready(34477)) and group_tank) and group_tank_guid != self_guid -> cast 34477 group_tank
# Counter Shot (interrupt)
when (knows(147362) and ready(147362)) and kick_target(in_battleground or in_arena, 40) -> cast 147362 kick_target(in_battleground or in_arena, 40)
# Binding Shot (3+ AoE)
when ((knows(109248) and ready(109248)) and enemies_within(15) >= 3) and victim_info -> cast_at 109248 at victim
# Binding Shot (3+ AoE)
when (knows(109248) and ready(109248)) and enemies_within(15) >= 3 -> cast 109248
# Tar Trap (slow)
when ((knows(187698) and ready(187698)) and (enemies_within(15) >= 2 and self_hp_pct <= 50)) and victim_info -> cast_at 187698 at victim
# Tar Trap (slow)
when (knows(187698) and ready(187698)) and (enemies_within(15) >= 2 and self_hp_pct <= 50) -> cast 187698
# Aspect of the Wild (boss)
when ((victim and knows(193530)) and ready(193530)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 193530
# Primal Rage (Bloodlust)
when ((((victim and has_pet) and knows(264667)) and ready(264667)) and not (((has_aura(57724) or has_aura(80354)) or has_aura(95809)) or has_aura(264689))) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 264667
# Trueshot (boss)
when ((victim and knows(288613)) and ready(288613)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 288613
# Harrier's Cry (boss haste)
when ((victim and knows(466904)) and ready(466904)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 466904
# Death Chakram
when (victim and knows(375891)) and ready(375891) -> cast 375891 victim
# Wailing Arrow
when ((victim and knows(392060)) and ready(392060)) and (enemies_within(20) >= 2 or kick_target(in_battleground or in_arena, 40)) -> cast 392060 victim
# Salvo (2+ AoE)
when ((victim and knows(400456)) and ready(400456)) and enemies_within(40) >= 2 -> cast 400456
# Volley (2+ AoE)
when (((victim and knows(260243)) and ready(260243)) and (aoe_preference or enemies_within(40) >= 2)) and victim_info -> cast_at 260243 at victim
# Volley (2+ AoE)
when ((victim and knows(260243)) and ready(260243)) and (aoe_preference or enemies_within(40) >= 2) -> cast 260243
# Explosive Shot (2+ AoE)
when ((victim and knows(212431)) and ready(212431)) and enemies_within(40) >= 2 -> cast 212431 victim
# Hunter's Mark (debuff)
when ((victim and knows(257284)) and ready(257284)) and not target_aura(257284) -> cast 257284 victim
# Kill Shot (<=20%)
when ((victim and knows(53351)) and ready(53351)) and (not ((not victim_info or victim_max_hp <= 0) or victim_hp <= 0) and ((victim_hp * 100) / victim_max_hp) <= 20) -> cast 53351 victim
# Rapid Fire
when (victim and knows(257044)) and ready(257044) -> cast 257044 victim
# Serpent Sting (refresh)
when (victim and knows(271788)) and (not target_aura(271788) or target_aura_remaining(271788) <= 4500) -> cast 271788 victim
# Arcane Shot (Precise Shots)
when (victim and knows(185358)) and has_aura(260242) -> cast 185358 victim
# Multi-Shot (2+ AoE)
when ((victim and knows(257620)) and power(2) >= 40) and (aoe_preference or attackers >= 2) -> cast 257620 victim
# Aimed Shot
when (((victim and knows(19434)) and ready(19434)) and power(2) >= 35) and not is_moving -> cast 19434 victim
# Steady Shot (filler)
when (victim and knows(56641)) and ready(56641) -> cast 56641 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
