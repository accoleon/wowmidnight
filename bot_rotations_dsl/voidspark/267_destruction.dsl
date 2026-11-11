strategy voidspark
spec 267
comment Voidspark Apl_Warlock_Destruction (spec 267, class 9): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Warlock_Destruction.cpp (spec 267, class 9) by
# `tools/voidspark-compiler --dsl --publish` (27 rules, all mapped; see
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
when (((((in_combat and victim) and knows(234153)) and self_hp_pct <= 50) and not (knows(104773) and ready(104773))) and not (knows(6789) and ready(6789))) and not (knows(108416) and ready(108416)) -> cast 234153 victim
# Howl of Terror (AoE fear)
when ((in_combat and knows(5484)) and ready(5484)) and (enemies_within(10) >= 2 and self_hp_pct <= 70) -> cast 5484
# Felhunter Devour Magic
when (in_combat and has_pet) and self_dispellable(1) -> pet_cast 17012 self
# Pet interrupt (Spell Lock/Axe Toss)
when (((in_combat and has_pet) and ((in_battleground or in_arena) and kick_target(1, 40))) or (((in_combat and has_pet) and not (in_battleground or in_arena)) and (interruptible_caster and interruptible_caster_guid == victim))) and (kick_target(in_battleground or in_arena, 40) and pet_has_spell(19647)) -> pet_cast 19647 kick_target(in_battleground or in_arena, 40)
# Pet interrupt (Spell Lock/Axe Toss)
when (((in_combat and has_pet) and ((in_battleground or in_arena) and kick_target(1, 40))) or (((in_combat and has_pet) and not (in_battleground or in_arena)) and (interruptible_caster and interruptible_caster_guid == victim))) and (kick_target(in_battleground or in_arena, 40) and not pet_has_spell(19647)) -> pet_cast 89766 kick_target(in_battleground or in_arena, 40)
# Mortal Coil (heal+horror)
when (((in_combat and knows(6789)) and ready(6789)) and victim) and self_hp_pct <= 40 -> cast 6789 victim
# Dark Pact (absorb 30-75%)
when (((in_combat and knows(108416)) and ready(108416)) and not (self_hp_pct < 30 or self_hp_pct > 75)) and attackers >= 1 -> cast 108416
# Soulstone (battle rez)
when (soulstone != 0 and ready(soulstone)) and dead_member(map_id) -> cast soulstone dead_member(map_id)
# Shadowfury (3+ surround stun)
when ((((in_combat and victim) and knows(30283)) and ready(30283)) and (enemies_within(8) >= 3 and self_hp_pct <= 70)) and victim_info -> cast_at 30283 at victim
# Shadowfury (3+ surround stun)
when (((in_combat and victim) and knows(30283)) and ready(30283)) and (enemies_within(8) >= 3 and self_hp_pct <= 70) -> cast 30283
# Summon Infernal
when ((((in_combat and victim) and knows(1122)) and ready(1122)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(10) >= 3)) and victim_info -> cast_at 1122 at victim
# Summon Infernal
when (((in_combat and victim) and knows(1122)) and ready(1122)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(10) >= 3) -> cast 1122
# Cataclysm (AoE + Immolate)
when ((((in_combat and victim) and knows(152108)) and ready(152108)) and (enemies_within(8) >= 2 or ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))))) and victim_info -> cast_at 152108 at victim
# Cataclysm (AoE + Immolate)
when (((in_combat and victim) and knows(152108)) and ready(152108)) and (enemies_within(8) >= 2 or ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) -> cast 152108
# Havoc (cleave secondary)
when (((in_combat and victim) and knows(80240)) and ready(80240)) and enemy_without_my_aura(80240, 30) -> cast 80240 enemy_without_my_aura(80240, 30)
# Immolate (refresh)
when ((((in_combat and victim) and immolate != 0) and ready(immolate)) and (not (target_aura(157736) or target_aura(immolate)) or target_aura_remaining(immolate) <= 4500)) and immolate -> cast immolate victim
# Channel Demonfire
when (((in_combat and victim) and knows(196447)) and ready(196447)) and ((target_aura(157736) or (not target_aura(157736) and target_aura(193541))) or ((not target_aura(157736) and not target_aura(193541)) and target_aura(348))) -> cast 196447 victim
# Dimensional Rift (talent)
when ((in_combat and victim) and knows(196586)) and ready(196586) -> cast 196586 victim
# Shadowburn (<=20%)
when (((in_combat and victim) and knows(17877)) and ready(17877)) and (not ((not victim_info or victim_max_hp <= 0) or victim_hp <= 0) and ((victim_hp * 100) / victim_max_hp) <= 20) -> cast 17877 victim
# Rain of Fire (3+ AoE)
when ((((in_combat and victim) and knows(5740)) and power(7) >= 3) and (aoe_preference or enemies_within(20) >= 3)) and victim_info -> cast_at 5740 at victim
# Rain of Fire (3+ AoE)
when (((in_combat and victim) and knows(5740)) and power(7) >= 3) and (aoe_preference or enemies_within(20) >= 3) -> cast 5740
# Chaos Bolt (2-shard spend)
when (((in_combat and victim) and knows(116858)) and ready(116858)) and power(7) >= 2 -> cast 116858 victim
# Conflagrate (apply Backdraft)
when (((in_combat and victim) and knows(17962)) and ready(17962)) and not has_aura(117828) -> cast 17962 victim
# Soul Fire (shard generator)
when ((in_combat and victim) and knows(6353)) and ready(6353) -> cast 6353 victim
# Incinerate (filler)
when ((in_combat and victim) and knows(29722)) and not (is_moving and not can_cast_while_moving(29722)) -> cast 29722 victim
# Idle
when is_alive -> noop
