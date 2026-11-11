strategy voidspark
spec 261
comment Voidspark Apl_Rogue_Subtlety (spec 261, class 4): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Rogue_Subtlety.cpp (spec 261, class 4) by
# `tools/voidspark-compiler --dsl --publish` (32 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_rogue.dsl

# Cloak of Shadows (magic emergency)
when ((in_combat and knows(31224)) and ready(31224)) and any(own_auras, is_harmful and dispel_type == 1) -> cast 31224
# Vanish (offensive/panic)
when ((in_combat and knows(1856)) and ready(1856)) and (has_aura(212283) or self_hp_pct <= (under_player_attack ? 40 : 25)) -> cast 1856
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
# Sap (OOC CC second target)
when (((not in_combat and knows(6770)) and ready(6770)) and (((has_aura(1784) or has_aura(115191)) or has_aura(115192)) or has_aura(185313))) and enemies_within(10) >= 2 -> cast 6770 victim
# Blind (panic CC)
when ((knows(2094) and ready(2094)) and attackers >= 2) and self_hp_pct <= 50 -> cast 2094 victim
# Stealth (OOC opener prep)
when (not in_combat and knows(1784)) and not (((has_aura(1784) or has_aura(115191)) or has_aura(115192)) or has_aura(185313)) -> cast 1784
# Garrote (stealth silence opener)
when (victim and knows(703)) and (((has_aura(1784) or has_aura(115191)) or has_aura(115192)) or has_aura(185313)) -> cast 703 victim
# Cheap Shot (stealth stun opener)
when ((victim and knows(1833)) and ready(1833)) and (((has_aura(1784) or has_aura(115191)) or has_aura(115192)) or has_aura(185313)) -> cast 1833 victim
# Shadowstrike (stealth CP gen)
when (((victim and knows(185438)) and ready(185438)) and power(4) < 5) and (((has_aura(1784) or has_aura(115191)) or has_aura(115192)) or has_aura(185313)) -> cast 185438 victim
# Tricks of the Trade
when ((knows(57934) and ready(57934)) and group_tank) and group_tank_guid != self_guid -> cast 57934 group_tank
# Smoke Bomb (3+ AoE)
when ((victim and knows(76577)) and ready(76577)) and attackers >= 3 -> cast 76577
# Shadowstep (gap close)
when (victim and shadowstep != 0) and enemies_within(8) == 0 -> cast shadowstep victim
# Symbols of Death
when (victim and knows(212283)) and ready(212283) -> cast 212283
# Shadow Blades
when ((victim and knows(121471)) and ready(121471)) and (has_aura(212283) or ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) -> cast 121471
# Shadow Dance
when ((victim and knows(185313)) and ready(185313)) and has_aura(212283) -> cast 185313
# Shuriken Tornado (2+ AoE)
when ((victim and knows(277925)) and ready(277925)) and enemies_within(15) >= 2 -> cast 277925
# Sepsis
when ((victim and knows(385408)) and ready(385408)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 385408 victim
# Marked for Death
when ((victim and knows(137619)) and ready(137619)) and power(4) <= 1 -> cast 137619 victim
# Echoing Reprimand
when ((victim and knows(385616)) and ready(385616)) and power(4) <= 2 -> cast 385616 victim
# Secret Technique (5 CP)
when ((victim and knows(280719)) and ready(280719)) and power(4) >= 5 -> cast 280719 victim
# Black Powder (3+ AoE 5 CP)
when ((victim and knows(319175)) and power(4) >= 5) and (aoe_preference or enemies_within(10) >= 3) -> cast 319175
# Eviscerate (5 CP finisher)
when ((victim and knows(196819)) and ready(196819)) and power(4) >= 5 -> cast 196819 victim
# Rupture (4 CP bleed refresh)
when ((victim and knows(1943)) and power(4) >= 4) and (not target_aura(1943) or target_aura_remaining(1943) <= 4500) -> cast 1943 victim
# Shuriken Storm (AoE gen)
when ((victim and shuriken_storm != 0) and power(4) < 5) and (aoe_preference or enemies_within(15) >= 2) -> cast shuriken_storm
# Gloomblade (filler)
when ((victim and knows(200758)) and power(4) < 5) and ready(200758) -> cast 200758 victim
# Backstab (filler)
when ((victim and not knows(200758)) and power(4) < 5) and knows(53) -> cast 53 victim
# Shuriken Toss (range filler)
when ((victim and knows(114014)) and power(4) < 5) and enemies_within(8) == 0 -> cast 114014 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
