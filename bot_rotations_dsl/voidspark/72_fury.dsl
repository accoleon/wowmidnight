strategy voidspark
spec 72
comment Voidspark Apl_Warrior_Fury (spec 72, class 1): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Warrior_Fury.cpp (spec 72, class 1) by
# `tools/voidspark-compiler --dsl --publish` (28 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_warrior.dsl

# Berserker Rage (anti-fear)
when (knows(18499) and ready(18499)) and (((has_mechanic(5) or has_mechanic(2)) or has_mechanic(24)) or has_mechanic(30)) -> cast 18499
# Enraged Regen (<=35%)
when ((in_combat and knows(184364)) and ready(184364)) and self_hp_pct <= 35 -> cast 184364
# Die by the Sword (<=45%)
when ((((in_combat and knows(118038)) and ready(118038)) and self_hp_pct <= 45) and not target_aura(184364)) and not target_aura(97462) -> cast 118038
# Pummel (interrupt)
when (knows(6552) and ready(6552)) and kick_target(in_battleground or in_arena, 5) -> cast 6552 kick_target(in_battleground or in_arena, 5)
# Storm Bolt (interrupt fb)
when ((((in_combat and victim) and knows(107570)) and ready(107570)) and not ready(6552)) and interruptible_caster -> cast 107570 interruptible
# Spell Reflection
when ((in_combat and knows(23920)) and ready(23920)) and interruptible_caster -> cast 23920
# Intimidating Shout (panic)
when (knows(5246) and ready(5246)) and (enemies_within(8) >= 2 and self_hp_pct <= 50) -> cast 5246
# Hamstring (slow)
when ((((knows(1715) and ready(1715)) and power(1) >= 30) and not (not hamstring_target or hamstring_target_hp <= 0)) and not target_aura(1715)) and ((in_battleground and hamstring_target != victim_info) or enemies_within(8) == 0) -> cast 1715 hamstring_target
# Battle Shout (group buff)
when knows(6673) and not has_aura(6673) -> cast 6673
# Rallying Cry
when ((knows(97462) and ready(97462)) and (((lowest_hp_on_map(map_id, unknown, 45) and lowest_hp_on_map_online) and lowest_hp_on_map_hp > 0) and ((lowest_hp_on_map_hp * 100) / lowest_hp_on_map_max_hp) <= 35)) or (((knows(97462) and ready(97462)) and not ((lowest_hp_on_map(map_id, unknown, 45) and lowest_hp_on_map_online) and lowest_hp_on_map_hp > 0)) and self_hp_pct <= 50) -> cast 97462
# Intervene
when (((knows(3411) and ready(3411)) and not ((not lowest_hp_on_map(map_id, unknown, 45) or not lowest_hp_on_map_online) or lowest_hp_on_map_hp <= 0)) and lowest_hp_on_map_guid != self_guid) and ((lowest_hp_on_map_hp * 100) / lowest_hp_on_map_max_hp) <= 30 -> cast 3411 lowest_hp_on_map(map_id, unknown, 45)
# Ignore Pain
when (((in_combat and knows(190456)) and power(1) >= 40) and not has_aura(190456)) and self_hp_pct <= 60 -> cast 190456
# Victory Rush
when (((in_combat and victim) and not knows(202168)) and knows(34428)) and self_hp_pct <= 80 -> cast 34428 victim
# Impending Victory
when (((in_combat and victim) and knows(202168)) and ready(202168)) and self_hp_pct <= 70 -> cast 202168 victim
# Recklessness
when (((in_combat and victim) and knows(1719)) and ready(1719)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(10) >= 3) -> cast 1719
# Avatar
when (((in_combat and victim) and knows(107574)) and ready(107574)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(10) >= 3) -> cast 107574
# Ravager
when ((((in_combat and victim) and knows(228920)) and ready(228920)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(10) >= 2)) and victim_info -> cast_at 228920 at victim
# Ravager
when (((in_combat and victim) and knows(228920)) and ready(228920)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(10) >= 2) -> cast 228920 victim
# Odyn's Fury
when ((in_combat and victim) and knows(385059)) and ready(385059) -> cast 385059
# Bladestorm (3+ AoE)
when (((in_combat and victim) and knows(46924)) and ready(46924)) and (aoe_preference or enemies_within(8) >= 3) -> cast 46924
# Rampage (Enrage)
when ((((in_combat and victim) and knows(184367)) and ready(184367)) and power(1) >= 80) and ((not find_aura(184361) or self_aura_remaining(184361) <= 1500) or power(1) >= 100) -> cast 184367 victim
# Execute (<=20%)
when (((in_combat and victim) and knows(5308)) and ready(5308)) and (not ((not victim_info or victim_max_hp <= 0) or victim_hp <= 0) and ((victim_hp * 100) / victim_max_hp) <= 20) -> cast 5308 victim
# Bloodbath
when ((in_combat and victim) and knows(335096)) and ready(335096) -> cast 335096 victim
# Bloodthirst
when (((in_combat and victim) and not knows(335096)) and knows(23881)) and ready(23881) -> cast 23881 victim
# Raging Blow
when ((in_combat and victim) and knows(85288)) and ready(85288) -> cast 85288 victim
# Onslaught
when (((in_combat and victim) and knows(315720)) and ready(315720)) and power(1) >= 30 -> cast 315720 victim
# Whirlwind (filler/AoE)
when ((in_combat and victim) and knows(190411)) and (enemies_within(8) >= 2 or power(1) >= 30) -> cast 190411
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
