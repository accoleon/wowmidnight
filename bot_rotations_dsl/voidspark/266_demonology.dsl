strategy voidspark
spec 266
comment Voidspark Apl_Warlock_Demonology (spec 266, class 9): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Warlock_Demonology.cpp (spec 266, class 9) by
# `tools/voidspark-compiler --dsl --publish` (28 rules, all mapped; see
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
# Howl of Terror (AoE fear)
when ((in_combat and knows(5484)) and ready(5484)) and (enemies_within(10) >= 2 and self_hp_pct <= 70) -> cast 5484
# Felhunter Devour Magic
when (in_combat and has_pet) and self_dispellable(1) -> pet_cast 17012 self
# Pet interrupt (Axe Toss/Spell Lock)
when (((in_combat and has_pet) and ((in_battleground or in_arena) and kick_target(1, 40))) or (((in_combat and has_pet) and not (in_battleground or in_arena)) and (interruptible_caster and interruptible_caster_guid == victim))) and pet_has_spell(19647) -> pet_cast 19647 kick_target(in_battleground or in_arena, 40)
# Pet interrupt (Axe Toss/Spell Lock)
when (((in_combat and has_pet) and ((in_battleground or in_arena) and kick_target(1, 40))) or (((in_combat and has_pet) and not (in_battleground or in_arena)) and (interruptible_caster and interruptible_caster_guid == victim))) and not pet_has_spell(19647) -> pet_cast 89766 kick_target(in_battleground or in_arena, 40)
# Mortal Coil (heal+horror)
when (((in_combat and knows(6789)) and ready(6789)) and victim) and self_hp_pct <= 40 -> cast 6789 victim
# Dark Pact (absorb 30-75%)
when (((in_combat and knows(108416)) and ready(108416)) and not (self_hp_pct < 30 or self_hp_pct > 75)) and attackers >= 1 -> cast 108416
# Soulstone (battle rez)
when (soulstone != 0 and ready(soulstone)) and dead_member_priority(map_id) -> cast soulstone dead_member_priority(map_id)
# Shadowfury (3+ surround stun)
when (((victim and knows(30283)) and ready(30283)) and (enemies_within(8) >= 3 and self_hp_pct <= 70)) and victim_info -> cast_at 30283 at victim
# Shadowfury (3+ surround stun)
when ((victim and knows(30283)) and ready(30283)) and (enemies_within(8) >= 3 and self_hp_pct <= 70) -> cast 30283
# Nether Portal (boss CD)
when ((((victim and knows(267217)) and ready(267217)) and power(7) >= 1) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) and victim_info -> cast_at 267217 at victim
# Nether Portal (boss CD)
when (((victim and knows(267217)) and ready(267217)) and power(7) >= 1) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 267217
# Summon Demonic Tyrant
when (victim and knows(265187)) and ready(265187) -> cast 265187 victim
# Grimoire: Felguard
when (victim and knows(111898)) and ready(111898) -> cast 111898 victim
# Summon Vilefiend
when (victim and knows(264119)) and ready(264119) -> cast 264119 victim
# Call Dreadstalkers
when ((victim and knows(104316)) and ready(104316)) and power(7) >= 2 -> cast 104316 victim
# Demonic Strength (Felguard)
when ((victim and knows(267171)) and ready(267171)) and has_pet -> cast 267171 victim
# Bilescourge Bombers
when ((((victim and knows(267211)) and ready(267211)) and power(7) >= 2) and (enemies_within(10) >= 2 or ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))))) and victim_info -> cast_at 267211 at victim
# Bilescourge Bombers
when (((victim and knows(267211)) and ready(267211)) and power(7) >= 2) and (enemies_within(10) >= 2 or ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) -> cast 267211
# Implosion (3+ AoE)
when ((victim and knows(196277)) and ready(196277)) and (aoe_preference or enemies_within(8) >= 3) -> cast 196277 victim
# Doom (talent refresh)
when (victim and knows(603)) and (not target_aura(603) or target_aura_remaining(603) <= 5000) -> cast 603 victim
# Soul Strike (Felguard nuke)
when ((victim and knows(264057)) and ready(264057)) and has_pet -> cast 264057 victim
# Demonbolt (Demonic Core proc)
when (victim and knows(264178)) and has_aura(264173) -> cast 264178 victim
# Power Siphon (build cores)
when (((victim and knows(264130)) and ready(264130)) and aura_stacks(264173) < 2) and in_combat -> cast 264130
# Hand of Gul'dan (imps)
when ((victim and knows(105174)) and ready(105174)) and power(7) >= 3 -> cast 105174 victim
# Shadow Bolt (filler)
when (victim and knows(686)) and not (is_moving and not can_cast_while_moving(686)) -> cast 686 victim
# Idle
when is_alive -> noop
