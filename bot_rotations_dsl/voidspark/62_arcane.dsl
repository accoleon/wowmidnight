strategy voidspark
spec 62
comment Voidspark Apl_Mage_Arcane (spec 62, class 8): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Mage_Arcane.cpp (spec 62, class 8) by
# `tools/voidspark-compiler --dsl --publish` (23 rules, all mapped; see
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
# Blink (escape melee)
when (knows(1953) and ready(1953)) and (self_hp_pct <= 35 and enemies_within(8) >= 1) -> cast 1953
# Counterspell (interrupt)
when (knows(2139) and ready(2139)) and kick_target(in_battleground or in_arena, 40) -> cast 2139 kick_target(in_battleground or in_arena, 40)
# Frost Nova (kite melee)
when (knows(122) and ready(122)) and enemies_within(8) >= 1 -> cast 122
# Polymorph (off-target CC)
when (knows(118) and ready(118)) and cc_target -> cast 118 cc_target
# Spellsteal (Magic buff)
when (((victim and knows(30449)) and ready(30449)) and power_pct(0) >= 35) and target_dispellable(1) -> cast 30449 victim
# Slow (melee debuff)
when ((((victim and knows(31589)) and ready(31589)) and victim_info) and not target_aura(31589)) and enemies_within(12) >= 1 -> cast 31589 victim
# Ice Floes (moving prep)
when ((((in_combat and knows(108839)) and ready(108839)) and is_moving) and not has_aura(108839)) and victim -> cast 108839
# Time Warp (boss)
when (((in_combat and knows(80353)) and ready(80353)) and not (((has_aura(57724) or has_aura(80354)) or has_aura(95809)) or has_aura(264689))) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 80353
# Touch of the Magi (window)
when (((victim and knows(321507)) and ready(321507)) and not (not victim_info or victim_hp <= 0)) and not target_aura(321507) -> cast 321507 victim
# Arcane Power (burst)
when ((victim and knows(12042)) and ready(12042)) and (aura_stacks(36032) >= 3 and power_pct(0) >= 40) -> cast 12042
# Presence of Mind (instant)
when ((victim and knows(205025)) and ready(205025)) and (has_aura(12042) or is_moving) -> cast 205025
# Shifting Power (CD compress)
when ((((victim and knows(314791)) and ready(314791)) and not has_aura(12042)) and not is_moving) and (((knows(12042) and not ready(12042)) or (knows(321507) and not ready(321507))) or (knows(12051) and not ready(12051))) -> cast 314791
# Evocation (<=30% mana)
when ((knows(12051) and ready(12051)) and not has_aura(12042)) and power_pct(0) <= 30 -> cast 12051
# Arcane Missiles (Clearcast)
when (victim and knows(5143)) and has_aura(263725) -> cast 5143 victim
# Arcane Explosion (3+ AoE)
when (victim and knows(1449)) and (enemies_within(10) >= 3 or (aoe_preference and enemies_within(10) >= 2)) -> cast 1449
# Arcane Barrage (spend 4)
when (((victim and knows(44425)) and ready(44425)) and aura_stacks(36032) >= 4) or ((((victim and knows(44425)) and ready(44425)) and aura_stacks(36032) < 4) and (power_pct(0) <= 35 and aura_stacks(36032) >= 1)) -> cast 44425 victim
# Nether Tempest (DoT refresh)
when ((victim and knows(114923)) and not (not victim_info or victim_hp <= 0)) and (not target_aura(114923) or target_aura_remaining(114923) <= 3000) -> cast 114923 victim
# Arcane Orb (charge gen)
when ((victim and knows(153626)) and ready(153626)) and aura_stacks(36032) < 4 -> cast 153626 victim
# Arcane Blast (build)
when ((victim and knows(30451)) and power_pct(0) > 20) and not (is_moving and not can_cast_while_moving(30451)) -> cast 30451 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
