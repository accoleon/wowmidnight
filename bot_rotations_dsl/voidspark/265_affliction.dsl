strategy voidspark
spec 265
comment Voidspark Apl_Warlock_Affliction (spec 265, class 9): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Warlock_Affliction.cpp (spec 265, class 9) by
# `tools/voidspark-compiler --dsl --publish` (26 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_warlock.dsl
#
# Conjured items (roadmap item 668, 471 Phase 4a): inside a rest, with no healthstone in the bags,
# create one - 6201 casts 23517 (Healthstone 5512), which the in-combat healthstone rule uses. Only
# inside a rest (user 2026-10-27): the rest holds the bot still for the 3 s cast.
when not in_combat and not is_moving and resting and enemies_within(15) == 0 and carries(healthstone) == 0 and knows(6201) and ready(6201) -> cast 6201 self
#
# Soulwell (roadmap item 869, 471 Phase 4b): at an LFG run's first gather, before the first pull,
# create a Soulwell - 29893 (L47) places GO 303148 (party only), whose use-spell 34130 gives the
# member a Healthstone 5512; the dungeon manager has each member take one. `first_gather` turns
# false once this bot has placed its object for the run, so the well goes down once per run.
when first_gather and not in_combat and not is_moving and enemies_within(15) == 0 and knows(29893) and ready(29893) -> cast 29893 self

# Unending Resolve (<=30%)
when ((in_combat and knows(104773)) and ready(104773)) and self_hp_pct <= 30 -> cast 104773
# Drain Life (emergency)
when ((((victim and knows(234153)) and self_hp_pct <= 50) and not (knows(104773) and ready(104773))) and not (knows(6789) and ready(6789))) and not (knows(108416) and ready(108416)) -> cast 234153 victim
# Mortal Coil (heal+horror)
when (((in_combat and knows(6789)) and ready(6789)) and victim) and self_hp_pct <= 40 -> cast 6789 victim
# Howl of Terror (AoE fear)
when ((in_combat and knows(5484)) and ready(5484)) and (enemies_within(10) >= 2 and self_hp_pct <= 70) -> cast 5484
# Felhunter Devour Magic
when (in_combat and has_pet) and self_dispellable(1) -> pet_cast 17012 self
# Felhunter Spell Lock
when (((in_combat and has_pet) and ((in_battleground or in_arena) and kick_target(1, 40))) or (((in_combat and has_pet) and not (in_battleground or in_arena)) and (interruptible_caster and interruptible_caster_guid == victim))) and (kick_target(in_battleground or in_arena, 40) and pet_has_spell(19647)) -> pet_cast 19647 kick_target(in_battleground or in_arena, 40)
# Felhunter Spell Lock
when (((in_combat and has_pet) and ((in_battleground or in_arena) and kick_target(1, 40))) or (((in_combat and has_pet) and not (in_battleground or in_arena)) and (interruptible_caster and interruptible_caster_guid == victim))) and (kick_target(in_battleground or in_arena, 40) and not pet_has_spell(19647)) -> pet_cast 89766 kick_target(in_battleground or in_arena, 40)
# Dark Pact (absorb 30-75%)
when (((in_combat and knows(108416)) and ready(108416)) and not (self_hp_pct < 30 or self_hp_pct > 75)) and attackers >= 1 -> cast 108416
# Soulstone (battle rez)
when (soulstone != 0 and ready(soulstone)) and dead_member(map_id) -> cast soulstone dead_member(map_id)
# Dark Soul: Misery (burst CD)
when (((victim and knows(113860)) and ready(113860)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) and (not (not target_aura(980) or target_aura_remaining(980) <= 4000) and (corruption and not (not target_aura(corruption) or target_aura_remaining(corruption) <= 4000))) -> cast 113860
# Summon Darkglare (boss+dots)
when ((((victim and knows(205180)) and ready(205180)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) and corruption != 0) and ((not (not target_aura(980) or target_aura_remaining(980) <= 4000) and not (not target_aura(corruption) or target_aura_remaining(corruption) <= 4000)) and not (not target_aura(316099) or target_aura_remaining(316099) <= 4000)) -> cast 205180 victim
# Soul Rot (talent CD)
when ((victim and knows(236235)) and ready(236235)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(15) >= 2) -> cast 236235 victim
# Vile Taint (3+ AoE)
when ((((victim and knows(278350)) and ready(278350)) and power(7) >= 1) and enemies_within(10) >= 3) and victim_info -> cast_at 278350 at victim
# Vile Taint (3+ AoE)
when (((victim and knows(278350)) and ready(278350)) and power(7) >= 1) and enemies_within(10) >= 3 -> cast 278350
# Phantom Singularity
when (((victim and knows(205179)) and ready(205179)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(15) >= 2)) and victim_info -> cast_at 205179 at victim
# Phantom Singularity
when ((victim and knows(205179)) and ready(205179)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(15) >= 2) -> cast 205179
# Haunt (cooldown burst)
when ((((victim and knows(48181)) and ready(48181)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) and corruption != 0) and (not (not target_aura(980) or target_aura_remaining(980) <= 4000) and not (not target_aura(corruption) or target_aura_remaining(corruption) <= 4000)) -> cast 48181 victim
# Agony primary (refresh)
when (victim and knows(980)) and (not target_aura(980) or target_aura_remaining(980) <= 4000) -> cast 980 victim
# Corruption primary (refresh)
when ((victim and corruption != 0) and (not target_aura(corruption) or target_aura_remaining(corruption) <= 4000)) and corruption -> cast corruption victim
# Agony off-target spread
when (victim and knows(980)) and enemy_without_my_aura(980, 40) -> cast 980 enemy_without_my_aura(980, 40)
# Corruption off-target spread
when (victim and corruption != 0) and enemy_without_my_aura(corruption, 40) -> cast corruption enemy_without_my_aura(corruption, 40)
# Seed of Corruption (3+ AoE)
when ((victim and knows(27243)) and power(7) >= 1) and (aoe_preference or enemies_within(20) >= 3) -> cast 27243 victim
# Malefic Rapture (3+ shards)
when ((((victim and knows(324536)) and ready(324536)) and power(7) >= 3) and corruption != 0) and (not (not target_aura(980) or target_aura_remaining(980) <= 4000) and not (not target_aura(corruption) or target_aura_remaining(corruption) <= 4000)) -> cast 324536 victim
# Drain Soul (execute)
when (victim and knows(198590)) and (not ((not victim_info or victim_max_hp <= 0) or victim_hp <= 0) and ((victim_hp * 100) / victim_max_hp) <= 20) -> cast 198590 victim
# Shadow Bolt (filler)
when (victim and knows(686)) and not (is_moving and not can_cast_while_moving(686)) -> cast 686 victim
# Idle
when is_alive -> noop
