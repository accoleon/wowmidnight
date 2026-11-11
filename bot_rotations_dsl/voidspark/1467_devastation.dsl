strategy voidspark
spec 1467
comment Voidspark Apl_Evoker_Devastation (spec 1467, class 13): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Evoker_Devastation.cpp (spec 1467, class 13) by
# `tools/voidspark-compiler --dsl --publish` (30 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_evoker.dsl

# Hover (cast-while-moving)
when (((in_combat and knows(358267)) and ready(358267)) and not has_aura(358267)) and is_moving -> cast 358267
# Obsidian Scales (<=50%)
when ((in_combat and knows(363916)) and ready(363916)) and self_hp_pct <= 50 -> cast 363916
# Renewing Blaze (<=60%)
when ((in_combat and knows(374348)) and ready(374348)) and self_hp_pct <= 60 -> cast 374348
# Verdant Embrace (<=55%)
when (knows(360995) and ready(360995)) and self_hp_pct <= 55 -> cast 360995 self
# Emerald Blossom (self <=50%)
when (knows(365261) and ready(365261)) and self_hp_pct <= 50 -> cast 365261 self
# Zephyr (caster <=55%)
when (((in_combat and knows(374227)) and ready(374227)) and self_hp_pct <= 55) and interruptible_caster -> cast 374227
# Emerald Communion (OOC heal)
when (((knows(370960) and ready(370960)) and not in_combat) and max_power(0) > 0) and (power_pct(0) <= 30 or self_hp_pct <= 50) -> cast 370960
# Quell (interrupt)
when (((knows(351338) and ready(351338)) and ((in_battleground or in_arena) and kick_target(1, 30))) or (((knows(351338) and ready(351338)) and not (in_battleground or in_arena)) and (interruptible_caster and interruptible_caster_guid == victim))) and kick_target(in_battleground or in_arena, 30) -> cast 351338 kick_target(in_battleground or in_arena, 30)
# Sleep Walk (off-target CC)
when (((in_combat and knows(360806)) and ready(360806)) and not (not interruptible_caster or interruptible_caster_guid == victim)) and not ready(351338) -> cast 360806 interruptible
# Tail Swipe (3+ knockback)
when ((in_combat and knows(368970)) and ready(368970)) and (attackers >= 3 and self_hp_pct <= 50) -> cast 368970
# Wing Buffet (2+ knockback)
when (((in_combat and knows(357214)) and ready(357214)) and not ready(368970)) and (attackers >= 2 and self_hp_pct <= 60) -> cast 357214
# Rescue (peel ally <=25%)
when ((((knows(370665) and ready(370665)) and not ((not lowest_hp_on_map(map_id, unknown, 45) or not lowest_hp_on_map_online) or lowest_hp_on_map_hp <= 0)) and lowest_hp_on_map_max_hp > 0) and lowest_hp_on_map_guid != self_guid) and ((lowest_hp_on_map_hp * 100) / lowest_hp_on_map_max_hp) <= 25 -> cast 370665 lowest_hp_on_map(map_id, unknown, 45)
# Cauterizing Flame (cleanse)
when (knows(374251) and ready(374251)) and dispel_disease_poison -> cast 374251 dispel_disease_poison
# Source of Magic (caster)
when (((knows(369459) and ready(369459)) and not (not lowest_mana_caster or lowest_mana_caster_hp <= 0)) and lowest_mana_caster_guid != self_guid) and not target_aura(369459) -> cast 369459 lowest_mana_ally
# Fury of the Aspects (boss)
when (((in_combat and knows(390386)) and ready(390386)) and not (((has_aura(57724) or has_aura(80354)) or has_aura(95809)) or has_aura(264689))) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 390386
# Dragonrage (burst CD)
when ((victim and knows(375087)) and ready(375087)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or attackers >= 3) -> cast 375087
# Tip the Scales (free max)
when (((victim and knows(370553)) and ready(370553)) and has_aura(375087)) or ((((victim and knows(370553)) and ready(370553)) and not has_aura(375087)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) -> cast 370553
# Time Spiral (group bail)
when ((in_combat and knows(374968)) and ready(374968)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) and self_hp_pct <= 50) -> cast 374968
# Eternity Surge (empower)
when (victim and knows(359073)) and ready(359073) -> cast 359073 victim
# Fire Breath (empower)
when (victim and knows(382266)) and ready(382266) -> cast 382266
# Firestorm (2+ AoE)
when (((victim and knows(368847)) and ready(368847)) and enemies_within(15) >= 2) and victim_info -> cast_at 368847 at victim
# Firestorm (2+ AoE)
when ((victim and knows(368847)) and ready(368847)) and enemies_within(15) >= 2 -> cast 368847 victim
# Deep Breath (3+ AoE)
when (((victim and knows(357210)) and ready(357210)) and enemies_within(15) >= 3) and victim_info -> cast_at 357210 at victim
# Deep Breath (3+ AoE)
when ((victim and knows(357210)) and ready(357210)) and enemies_within(15) >= 3 -> cast 357210 victim
# Pyre (3+ AoE spend)
when ((victim and knows(357211)) and power(19) >= 2) and (enemies_within(15) >= 3 or (aoe_preference and enemies_within(15) >= 2)) -> cast 357211 victim
# Shattering Star
when ((victim and knows(233269)) and ready(233269)) and (not target_aura(233269) or target_aura_remaining(233269) <= 1500) -> cast 233269 victim
# Disintegrate (3 essence)
when (((victim and knows(356995)) and ready(356995)) and not (is_moving and not can_cast_while_moving(356995))) and power(19) >= 3 -> cast 356995 victim
# Azure Strike
when (victim and knows(362969)) and ready(362969) -> cast 362969 victim
# Living Flame (filler)
when victim and knows(361469) -> cast 361469 victim
# Idle
when is_alive -> noop
