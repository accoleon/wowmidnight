strategy voidspark
spec 71
comment Voidspark Apl_Warrior_Arms (spec 71, class 1): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Warrior_Arms.cpp (spec 71, class 1) by
# `tools/voidspark-compiler --dsl --publish` (28 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_warrior.dsl

# Berserker Rage (anti-fear)
when (knows(18499) and ready(18499)) and (((has_mechanic(5) or has_mechanic(2)) or has_mechanic(24)) or has_mechanic(30)) -> cast 18499
# Die by the Sword (<=35%)
when ((in_combat and knows(118038)) and ready(118038)) and self_hp_pct <= 35 -> cast 118038
# Pummel (interrupt)
when (knows(6552) and ready(6552)) and kick_target(in_battleground or in_arena, 5) -> cast 6552 kick_target(in_battleground or in_arena, 5)
# Storm Bolt (interrupt fb)
when ((((in_combat and victim) and knows(107570)) and ready(107570)) and not ready(6552)) and interruptible_caster -> cast 107570 interruptible
# Spell Reflection
when ((in_combat and knows(23920)) and ready(23920)) and interruptible_caster -> cast 23920
# Shockwave (3+ AoE stun)
when (((in_combat and victim) and knows(46968)) and ready(46968)) and (aoe_preference or enemies_within(10) >= 3) -> cast 46968
# Intimidating Shout (panic)
when (knows(5246) and ready(5246)) and (enemies_within(8) >= 2 and self_hp_pct <= 50) -> cast 5246
# Hamstring (slow)
when ((((knows(1715) and ready(1715)) and power(1) >= 30) and not (not hamstring_target or hamstring_target_hp <= 0)) and not target_aura(1715)) and ((in_battleground and hamstring_target != victim_info) or enemies_within(8) == 0) -> cast 1715 hamstring_target
# Battle Shout (group buff)
when knows(6673) and not has_aura(6673) -> cast 6673
# Rallying Cry
when (knows(97462) and ready(97462)) and (((lowest_hp_on_map(map_id, unknown, 45) and lowest_hp_on_map_online) and lowest_hp_on_map_hp > 0) and ((lowest_hp_on_map_hp * 100) / lowest_hp_on_map_max_hp) <= 35) -> cast 97462
# Intervene
when (((knows(3411) and ready(3411)) and not ((not lowest_hp_on_map(map_id, unknown, 45) or not lowest_hp_on_map_online) or lowest_hp_on_map_hp <= 0)) and lowest_hp_on_map_guid != self_guid) and ((lowest_hp_on_map_hp * 100) / lowest_hp_on_map_max_hp) <= 30 -> cast 3411 lowest_hp_on_map(map_id, unknown, 45)
# Ignore Pain
when (((in_combat and knows(190456)) and power(1) >= 40) and not has_aura(190456)) and self_hp_pct <= 60 -> cast 190456
# Victory Rush
when (((in_combat and victim) and not knows(202168)) and knows(34428)) and self_hp_pct <= 80 -> cast 34428 victim
# Impending Victory
when (((in_combat and victim) and knows(202168)) and ready(202168)) and self_hp_pct <= 70 -> cast 202168 victim
# Avatar
when (((in_combat and victim) and knows(107574)) and ready(107574)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(10) >= 3) -> cast 107574
# Thunderous Roar
when (((in_combat and victim) and knows(384318)) and ready(384318)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(12) >= 2) -> cast 384318
# Sweeping Strikes (2+)
when ((((in_combat and victim) and knows(260708)) and ready(260708)) and not has_aura(260708)) and (aoe_preference or enemies_within(8) >= 2) -> cast 260708
# Bladestorm (3+ AoE)
when (((in_combat and victim) and knows(227847)) and ready(227847)) and (aoe_preference or enemies_within(8) >= 3) -> cast 227847
# Warbreaker (2+ AoE)
when (((in_combat and victim) and knows(262161)) and ready(262161)) and enemies_within(10) >= 2 -> cast 262161
# Colossus Smash
when (((in_combat and victim) and not knows(262161)) and knows(167105)) and ready(167105) -> cast 167105 victim
# Execute (<=20%)
when ((((in_combat and victim) and knows(163201)) and ready(163201)) and power(1) >= 20) and (not ((not victim_info or victim_max_hp <= 0) or victim_hp <= 0) and ((victim_hp * 100) / victim_max_hp) <= 20) -> cast 163201 victim
# Mortal Strike (signature)
when ((in_combat and victim) and knows(12294)) and ready(12294) -> cast 12294 victim
# Overpower (proc)
when ((in_combat and victim) and knows(7384)) and ready(7384) -> cast 7384 victim
# Skullsplitter (rage gen)
when (((in_combat and victim) and knows(260643)) and ready(260643)) and power(1) <= 70 -> cast 260643 victim
# Rend (refresh bleed)
when (((in_combat and victim) and knows(388539)) and ready(388539)) and (not target_aura(388539) or target_aura_remaining(388539) <= 4500) -> cast 388539 victim
# Cleave (3+ AoE)
when ((((in_combat and victim) and knows(845)) and ready(845)) and power(1) >= 20) and (aoe_preference or enemies_within(8) >= 3) -> cast 845
# Slam (rage spender)
when ((in_combat and victim) and knows(1464)) and power(1) >= 20 -> cast 1464 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
