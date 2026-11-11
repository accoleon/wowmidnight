strategy voidspark
spec 64
comment Voidspark Apl_Mage_Frost (spec 64, class 8): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Mage_Frost.cpp (spec 64, class 8) by
# `tools/voidspark-compiler --dsl --publish` (27 rules, all mapped; see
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
# Cold Snap (reset Ice Block)
when ((in_combat and knows(235219)) and ready(235219)) and (self_hp_pct <= 25 and not ready(45438)) -> cast 235219
# Mirror Image (threat / boss)
when ((in_combat and knows(55342)) and ready(55342)) and (self_hp_pct <= 70 or ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) -> cast 55342
# Alter Time (snapshot HP)
when ((in_combat and knows(342245)) and ready(342245)) and (self_hp_pct >= 80 and not has_aura(342245)) -> cast 342245
# Ice Barrier (defensive)
when ((knows(11426) and ready(11426)) and not has_aura(11426)) and (in_combat and self_hp_pct <= 90) -> cast 11426
# Counterspell (interrupt)
when (knows(2139) and ready(2139)) and kick_target(in_battleground or in_arena, 40) -> cast 2139 kick_target(in_battleground or in_arena, 40)
# Frost Nova (root attackers)
when (((knows(122) and ready(122)) and attackers >= 1) and enemies_within(8) >= 1) and not (group_tank and group_tank_hp > 0) -> cast 122
# Ring of Frost (3+ approaching)
when (((victim and knows(113724)) and ready(113724)) and (enemies_within(20) >= 3 and enemies_within(8) == 0)) and victim_info -> cast_at 113724 at victim
# Ring of Frost (3+ approaching)
when ((victim and knows(113724)) and ready(113724)) and (enemies_within(20) >= 3 and enemies_within(8) == 0) -> cast 113724
# Cone of Cold (3+ melee)
when ((victim and knows(120)) and ready(120)) and enemies_within(8) >= 3 -> cast 120
# Polymorph (off-target CC, healer-pref)
when (knows(118) and ready(118)) and cc_target -> cast 118 cc_target
# Ice Floes (moving prep)
when ((((in_combat and knows(108839)) and ready(108839)) and is_moving) and not has_aura(108839)) and victim -> cast 108839
# Time Warp (boss)
when (((in_combat and knows(80353)) and ready(80353)) and not (((has_aura(57724) or has_aura(80354)) or has_aura(95809)) or has_aura(264689))) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 80353
# Icy Veins (burst)
when (((in_combat and knows(12472)) and ready(12472)) and victim) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(8) >= 3) -> cast 12472
# Frozen Orb (cooldown)
when ((victim and knows(84714)) and ready(84714)) and victim_info -> cast_at 84714 at victim
# Frozen Orb (cooldown)
when (victim and knows(84714)) and ready(84714) -> cast 84714
# Comet Storm
when ((victim and knows(153595)) and ready(153595)) and victim_info -> cast_at 153595 at victim
# Comet Storm
when (victim and knows(153595)) and ready(153595) -> cast 153595
# Ray of Frost (boss channel)
when ((victim and knows(205021)) and ready(205021)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 205021 victim
# Flurry (Brain Freeze)
when ((victim and knows(44614)) and ready(44614)) and has_aura(190446) -> cast 44614 victim
# Glacial Spike (5 Icicles)
when ((victim and knows(199786)) and ready(199786)) and aura_stacks(205473) >= 5 -> cast 199786 victim
# Ice Lance (FoF / Shatter)
when ((((victim and knows(30455)) and ready(30455)) and has_aura(44544)) or ((((victim and knows(30455)) and ready(30455)) and not has_aura(44544)) and target_aura(228358))) or (((((victim and knows(30455)) and ready(30455)) and not has_aura(44544)) and not target_aura(228358)) and (is_moving and not can_cast_while_moving(116))) -> cast 30455 victim
# Ebonbolt (BF generator)
when ((victim and knows(257537)) and ready(257537)) and not has_aura(190446) -> cast 257537 victim
# Blizzard (3+ targets)
when (((victim and knows(190356)) and ready(190356)) and (enemies_within(20) >= 3 or (aoe_preference and enemies_within(20) >= 2))) and victim_info -> cast_at 190356 at victim
# Blizzard (3+ targets)
when ((victim and knows(190356)) and ready(190356)) and (enemies_within(20) >= 3 or (aoe_preference and enemies_within(20) >= 2)) -> cast 190356
# Frostbolt (filler)
when (victim and knows(116)) and not (is_moving and not can_cast_while_moving(116)) -> cast 116 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
