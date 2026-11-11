strategy voidspark
spec 63
comment Voidspark Apl_Mage_Fire (spec 63, class 8): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Mage_Fire.cpp (spec 63, class 8) by
# `tools/voidspark-compiler --dsl --publish` (22 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_mage.dsl
#
# Conjured items (roadmap item 668, 471 Phase 4a): inside a rest, with no food or drink in the bags,
# conjure some - 190336 casts 116136 solo (Conjured Mana Pudding 80610, food and drink at once) and
# the recovery rules above then use it. Only inside a rest (user 2026-10-27): the rest holds the bot
# still for the 3 s cast.
when not in_combat and not is_moving and resting and enemies_within(15) == 0 and (carries(food) == 0 or carries(drink) == 0) and knows(190336) and ready(190336) -> cast 190336 self
#
# Party table (roadmap item 869, 471 Phase 4b): at an LFG run's first gather, before the first pull,
# place the Refreshment Table - in a group 190336 casts 167145 (GO 233282, 50 charges, party only),
# and the dungeon manager has each member take its Conjured Mana Bun 113509 from it. `first_gather`
# turns false once this bot has placed its object for the run, so the table goes down once per run.
when first_gather and not in_combat and not is_moving and enemies_within(15) == 0 and knows(190336) and ready(190336) -> cast 190336 self

# Ice Block (panic <=20% / <=40% PvP)
when ((in_combat and knows(45438)) and ready(45438)) and self_hp_pct <= (under_player_attack ? 40 : 20) -> cast 45438
# Mirror Image (threat / boss)
when ((in_combat and knows(55342)) and ready(55342)) and (self_hp_pct <= 70 or ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) -> cast 55342
# Alter Time (snapshot HP)
when ((in_combat and knows(342245)) and ready(342245)) and (self_hp_pct >= 80 and not has_aura(342245)) -> cast 342245
# Counterspell (interrupt)
when (knows(2139) and ready(2139)) and kick_target(in_battleground or in_arena, 40) -> cast 2139 kick_target(in_battleground or in_arena, 40)
# Frost Nova (kite melee)
when (knows(122) and ready(122)) and enemies_within(8) >= 1 -> cast 122
# Dragon's Breath (2+ AoE)
when ((victim and knows(31661)) and ready(31661)) and enemies_within(12) >= 2 -> cast 31661
# Blast Wave (2+ AoE)
when ((victim and knows(157981)) and ready(157981)) and enemies_within(8) >= 2 -> cast 157981
# Polymorph (off-target CC)
when (knows(118) and ready(118)) and cc_target -> cast 118 cc_target
# Ice Floes (moving prep)
when ((((in_combat and knows(108839)) and ready(108839)) and is_moving) and not has_aura(108839)) and victim -> cast 108839
# Time Warp (boss)
when (((in_combat and knows(80353)) and ready(80353)) and not (((has_aura(57724) or has_aura(80354)) or has_aura(95809)) or has_aura(264689))) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 80353
# Combustion (burst window)
when ((victim and knows(190319)) and ready(190319)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(8) >= 3) -> cast 190319
# Meteor (boss / 2+ AoE)
when (((victim and knows(153561)) and ready(153561)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(8) >= 2)) and victim_info -> cast_at 153561 at victim
# Meteor (boss / 2+ AoE)
when ((victim and knows(153561)) and ready(153561)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(8) >= 2) -> cast 153561
# Flamestrike (HS + 3 AoE)
when (((victim and knows(2120)) and has_aura(48108)) and (enemies_within(8) >= 3 or (aoe_preference and enemies_within(8) >= 2))) and victim_info -> cast_at 2120 at victim
# Flamestrike (HS + 3 AoE)
when ((victim and knows(2120)) and has_aura(48108)) and (enemies_within(8) >= 3 or (aoe_preference and enemies_within(8) >= 2)) -> cast 2120
# Pyroblast (Hot Streak)
when (victim and knows(11366)) and has_aura(48108) -> cast 11366 victim
# Fire Blast (HU -> HS)
when (((((victim and knows(108853)) and ready(108853)) and not has_aura(48108)) and not (knows(190319) and not has_aura(190319))) or (((((victim and knows(108853)) and ready(108853)) and not has_aura(48108)) and (knows(190319) and not has_aura(190319))) and not (cd_remaining(190319) > 0 and cd_remaining(190319) <= 20000))) and has_aura(48107) -> cast 108853 victim
# Phoenix Flames (build HU)
when ((victim and knows(257541)) and ready(257541)) and not has_aura(48108) -> cast 257541 victim
# Living Bomb (DoT refresh)
when ((victim and knows(44457)) and ready(44457)) and (not target_aura(44457) or target_aura_remaining(44457) <= 3000) -> cast 44457 victim
# Scorch (execute / moving)
when (victim and knows(2948)) and ((not ((not victim_info or victim_max_hp <= 0) or victim_hp <= 0) and ((victim_hp * 100) / victim_max_hp) <= 30) or is_moving) -> cast 2948 victim
# Fireball (filler)
when (victim and knows(133)) and not (is_moving and not can_cast_while_moving(133)) -> cast 133 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
