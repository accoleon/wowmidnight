strategy voidspark
spec 259
comment Voidspark Apl_Rogue_Assassination (spec 259, class 4): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Rogue_Assassination.cpp (spec 259, class 4) by
# `tools/voidspark-compiler --dsl --publish` (29 rules, all mapped; see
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
# Stealth (OOC opener prep)
when (not in_combat and knows(1784)) and not ((has_aura(1784) or has_aura(115191)) or has_aura(115192)) -> cast 1784
# Garrote (stealth opener)
when (victim and knows(703)) and ((has_aura(1784) or has_aura(115191)) or has_aura(115192)) -> cast 703 victim
# Tricks of the Trade
when ((knows(57934) and ready(57934)) and group_tank) and group_tank_guid != self_guid -> cast 57934 group_tank
# Smoke Bomb (3+ AoE)
when ((victim and knows(76577)) and ready(76577)) and attackers >= 3 -> cast 76577
# Shadowstep (gap close)
when (victim and shadowstep != 0) and enemies_within(8) == 0 -> cast shadowstep victim
# Deathmark
when ((victim and knows(360194)) and ready(360194)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 360194 victim
# Vendetta
when (((victim and not knows(360194)) and knows(79140)) and ready(79140)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 79140 victim
# Kingsbane (Nature DoT CD)
when ((victim and knows(385627)) and ready(385627)) and ((target_aura(1943) and target_aura_remaining(1943) >= 4000) or ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) -> cast 385627 victim
# Indiscriminate Carnage (AoE prelude)
when ((victim and knows(381802)) and ready(381802)) and enemies_within(10) >= 3 -> cast 381802
# Sepsis
when ((victim and knows(385408)) and ready(385408)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 385408 victim
# Marked for Death
when ((victim and knows(137619)) and ready(137619)) and power(4) <= 1 -> cast 137619 victim
# Echoing Reprimand
when ((victim and knows(385616)) and ready(385616)) and power(4) <= 2 -> cast 385616 victim
# Shiv (poison amp)
when ((victim and knows(5938)) and ready(5938)) and target_aura(1943) -> cast 5938 victim
# Slice and Dice (refresh)
when ((victim and knows(315496)) and power(4) >= 4) and (not find_aura(315496) or self_aura_remaining(315496) <= 5000) -> cast 315496
# Garrote (refresh bleed)
when (victim and knows(703)) and (not target_aura(703) or target_aura_remaining(703) <= 4500) -> cast 703 victim
# Rupture (refresh 4 CP)
when ((victim and knows(1943)) and power(4) >= 4) and (not target_aura(1943) or target_aura_remaining(1943) <= 4500) -> cast 1943 victim
# Envenom (5 CP spend)
when ((victim and knows(32645)) and ready(32645)) and power(4) >= 5 -> cast 32645 victim
# Fan of Knives (AoE gen + spread)
when (((victim and knows(51723)) and ready(51723)) and power(4) < 5) and enemies_within(10) >= 2 -> cast 51723
# Mutilate (filler)
when (victim and power(4) < 5) and knows(1329) -> cast 1329 victim
# Poisoned Knife (ranged filler)
when ((victim and knows(185565)) and power(4) < 5) and enemies_within(8) == 0 -> cast 185565 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
