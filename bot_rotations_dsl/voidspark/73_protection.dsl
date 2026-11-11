strategy voidspark
spec 73
comment Voidspark tank rotation (warrior Protection): panic block, peel chain, mitigation, out-of-melee engages
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Warrior_Protection.cpp (spec 73, class 1) by
# `tools/voidspark-compiler --dsl --publish` (33 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_warrior.dsl

# Berserker Rage (anti-fear)
when (knows(18499) and ready(18499)) and (((has_mechanic(5) or has_mechanic(2)) or has_mechanic(24)) or has_mechanic(30)) -> cast 18499
# Shield Wall (<=25%)
when ((((in_combat and knows(871)) and ready(871)) and self_hp_pct <= 20) or ((((in_combat and knows(871)) and ready(871)) and self_hp_pct > 20) and ((enemies_within(10) >= 6 or fightable_attackers >= 4) and self_hp_pct <= 80))) or ((((((in_combat and knows(871)) and ready(871)) and self_hp_pct > 20) and not ((enemies_within(10) >= 6 or fightable_attackers >= 4) and self_hp_pct <= 80)) and self_hp_pct <= 35) and not (has_aura(12975) and fightable_attackers >= 4)) -> cast 871
# Last Stand (<=40%)
when (((in_combat and knows(12975)) and ready(12975)) and ((not has_aura(871) and fightable_attackers >= 4) and self_hp_pct <= 75)) or ((((in_combat and knows(12975)) and ready(12975)) and not ((not has_aura(871) and fightable_attackers >= 4) and self_hp_pct <= 75)) and self_hp_pct <= 40) -> cast 12975
# Pummel (interrupt)
when (knows(6552) and ready(6552)) and kick_target(in_battleground or in_arena, 5) -> cast 6552 kick_target(in_battleground or in_arena, 5)
# Storm Bolt (interrupt fb)
when ((((in_combat and victim) and knows(107570)) and ready(107570)) and not ready(6552)) and interruptible_caster -> cast 107570 interruptible
# Spell Reflection
when ((in_combat and knows(23920)) and ready(23920)) and interruptible_caster -> cast 23920
# Spell Block (talent)
when (((in_combat and knows(392966)) and ready(392966)) and not has_aura(23920)) and interruptible_caster -> cast 392966
# Taunt (threat-grab)
when ((in_combat and knows(355)) and ready(355)) and untaunted_enemy -> cast 355 untaunted
# Challenging Shout (4+)
when ((in_combat and knows(1161)) and ready(1161)) and count(alive_nearby_enemies, hp > 0) >= 4 -> cast 1161
# Intervene (peel low ally)
when (((knows(3411) and ready(3411)) and not ((not lowest_hp_on_map(map_id, unknown, 45) or not lowest_hp_on_map_online) or lowest_hp_on_map_hp <= 0)) and lowest_hp_on_map_guid != self_guid) and ((lowest_hp_on_map_hp * 100) / lowest_hp_on_map_max_hp) <= 30 -> cast 3411 lowest_hp_on_map(map_id, unknown, 45)
# Intercept (gap close)
when (((in_combat and victim) and knows(198304)) and ready(198304)) and enemies_within(8) == 0 -> cast 198304 victim
# Shield Block (mitigate)
when (((in_combat and knows(2565)) and ready(2565)) and power(1) >= 20) and not has_aura(2565) -> cast 2565
# Ignore Pain (rage)
when ((((((in_combat and knows(190456)) and ready(190456)) and not has_aura(190456)) and (fightable_attackers >= 4 or enemies_within(10) >= 6)) and power(1) >= 20) or (((((in_combat and knows(190456)) and ready(190456)) and not has_aura(190456)) and not (fightable_attackers >= 4 or enemies_within(10) >= 6)) and power(1) >= 40)) and self_hp_pct < 90 -> cast 190456
# Demoralizing Shout
when ((in_combat and knows(1160)) and ready(1160)) and attackers >= 1 -> cast 1160
# Victory Rush
when (((in_combat and victim) and not knows(202168)) and knows(34428)) and self_hp_pct <= 80 -> cast 34428 victim
# Impending Victory
when (((in_combat and victim) and knows(202168)) and ready(202168)) and self_hp_pct <= 70 -> cast 202168 victim
# Shockwave (3+ AoE stun)
when (((in_combat and victim) and knows(46968)) and ready(46968)) and (aoe_preference or enemies_within(10) >= 3) -> cast 46968
# Intimidating Shout (panic)
when (knows(5246) and ready(5246)) and (enemies_within(8) >= 2 and self_hp_pct <= 50) -> cast 5246
# Battle Shout (group buff)
when knows(6673) and not has_aura(6673) -> cast 6673
# Rallying Cry
when (knows(97462) and ready(97462)) and (((lowest_hp_on_map(map_id, unknown, 45) and lowest_hp_on_map_online) and lowest_hp_on_map_hp > 0) and ((lowest_hp_on_map_hp * 100) / lowest_hp_on_map_max_hp) <= 35) -> cast 97462
# Avatar
when (((in_combat and victim) and knows(107574)) and ready(107574)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or attackers >= 3) -> cast 107574
# Ravager
when ((((in_combat and victim) and knows(228920)) and ready(228920)) and (enemies_within(10) >= 2 or ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))))) and victim_info -> cast_at 228920 at victim
# Ravager
when (((in_combat and victim) and knows(228920)) and ready(228920)) and (enemies_within(10) >= 2 or ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) -> cast 228920 victim
# Champion's Spear
when ((((in_combat and victim) and knows(376079)) and ready(376079)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(8) >= 2)) and victim_info -> cast_at 376079 at victim
# Champion's Spear
when (((in_combat and victim) and knows(376079)) and ready(376079)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(8) >= 2) -> cast 376079 victim
# Shield Charge (gap close)
when (((in_combat and victim) and knows(385952)) and ready(385952)) and enemies_within(8) == 0 -> cast 385952 victim
# Execute (<=20%)
when (((in_combat and victim) and knows(163201)) and ready(163201)) and (not ((not victim_info or victim_max_hp <= 0) or victim_hp <= 0) and ((victim_hp * 100) / victim_max_hp) <= 20) -> cast 163201 victim
# Shield Slam
when ((in_combat and victim) and knows(23922)) and ready(23922) -> cast 23922 victim
# Thunder Clap
when ((in_combat and victim) and knows(6343)) and ready(6343) -> cast 6343
# Revenge (proc)
when ((in_combat and victim) and knows(6572)) and ready(6572) -> cast 6572 victim
# Heroic Throw (ranged)
when (((in_combat and victim) and knows(57755)) and ready(57755)) and enemies_within(5) == 0 -> cast 57755 victim
# Devastate (filler)
when (in_combat and victim) and knows(20243) -> cast 20243 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
