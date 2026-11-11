strategy voidspark
spec 1473
comment Voidspark Apl_Evoker_Augmentation (spec 1473, class 13): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Evoker_Augmentation.cpp (spec 1473, class 13) by
# `tools/voidspark-compiler --dsl --publish` (26 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_evoker.dsl

# Hover (cast-while-moving)
when (((in_combat and knows(358267)) and ready(358267)) and not has_aura(358267)) and is_moving -> cast 358267
# Renewing Blaze (<=60%)
when ((in_combat and knows(374348)) and ready(374348)) and self_hp_pct <= 60 -> cast 374348
# Obsidian Scales (<=50%)
when ((in_combat and knows(363916)) and ready(363916)) and self_hp_pct <= 50 -> cast 363916
# Verdant Embrace (<=55%)
when (knows(360995) and ready(360995)) and self_hp_pct <= 55 -> cast 360995 self
# Emerald Blossom (self <=50%)
when (knows(365261) and ready(365261)) and self_hp_pct <= 50 -> cast 365261 self
# Zephyr (caster <=55%)
when (((in_combat and knows(374227)) and ready(374227)) and self_hp_pct <= 55) and interruptible_caster -> cast 374227
# Emerald Communion (OOC)
when (((knows(370960) and ready(370960)) and not in_combat) and max_power(0) > 0) and (power_pct(0) <= 35 or self_hp_pct <= 50) -> cast 370960
# Quell (interrupt)
when (((knows(351338) and ready(351338)) and ((in_battleground or in_arena) and kick_target(1, 30))) or (((knows(351338) and ready(351338)) and not (in_battleground or in_arena)) and (interruptible_caster and interruptible_caster_guid == victim))) and kick_target(in_battleground or in_arena, 30) -> cast 351338 kick_target(in_battleground or in_arena, 30)
# Sleep Walk (off-target)
when (((in_combat and knows(360806)) and ready(360806)) and not (not interruptible_caster or interruptible_caster_guid == victim)) and not ready(351338) -> cast 360806 interruptible
# Rescue (peel ally <=25%)
when ((((knows(370665) and ready(370665)) and not ((not lowest_hp_on_map(map_id, unknown, 45) or not lowest_hp_on_map_online) or lowest_hp_on_map_hp <= 0)) and lowest_hp_on_map_max_hp > 0) and lowest_hp_on_map_guid != self_guid) and ((lowest_hp_on_map_hp * 100) / lowest_hp_on_map_max_hp) <= 25 -> cast 370665 lowest_hp_on_map(map_id, unknown, 45)
# Cauterizing Flame (cleanse)
when (knows(374251) and ready(374251)) and dispel_disease_poison -> cast 374251 dispel_disease_poison
# Time Dilation (tank <=45%)
when (((knows(357170) and ready(357170)) and not (not group_tank or group_tank_hp <= 0)) and group_tank_max_hp > 0) and ((group_tank_hp * 100) / group_tank_max_hp) <= 45 -> cast 357170 group_tank
# Source of Magic (caster)
when (((knows(369459) and ready(369459)) and not (not lowest_mana_caster or lowest_mana_caster_hp <= 0)) and lowest_mana_caster_guid != self_guid) and not target_aura(369459) -> cast 369459 lowest_mana_ally
# Blessing of the Bronze
when knows(364342) and not has_aura(364342) -> cast 364342
# Fury of the Aspects (boss)
when (((in_combat and knows(390386)) and ready(390386)) and not (((has_aura(57724) or has_aura(80354)) or has_aura(95809)) or has_aura(264689))) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 390386
# Ebon Might (refresh)
when (knows(395152) and ready(395152)) and (not find_aura(395152) or self_aura_remaining(395152) <= 4000) -> cast 395152
# Prescience (best DPS)
when ((knows(410089) and ready(410089)) and prescience_target) and (not target_aura(410089) or target_aura_remaining(410089) <= 4000) -> cast 410089 prescience_target
# Blistering Scales (tank)
when ((knows(360827) and ready(360827)) and not (not group_tank or group_tank_hp <= 0)) and (not target_aura(360827) or target_aura_remaining(360827) <= 5000) -> cast 360827 group_tank
# Breath of Eons (boss/3+)
when ((victim and knows(403631)) and ready(403631)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or attackers >= 3) -> cast 403631 victim
# Time Skip (boss CD reset)
when ((victim and knows(404977)) and ready(404977)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 404977
# Upheaval (3+ AoE)
when ((victim and knows(396286)) and ready(396286)) and (enemies_within(10) >= 3 or ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) -> cast 396286 victim
# Eruption (Essence spend)
when (((victim and knows(395160)) and ready(395160)) and has_aura(392268)) or ((((victim and knows(395160)) and ready(395160)) and not has_aura(392268)) and power(19) >= 3) -> cast 395160 victim
# Disintegrate (Essence sink)
when ((victim and knows(356995)) and ready(356995)) and power(19) >= 4 -> cast 356995 victim
# Living Flame (filler)
when victim and knows(361469) -> cast 361469 victim
# Azure Strike (filler)
when (victim and knows(362969)) and ready(362969) -> cast 362969 victim
# Idle
when is_alive -> noop
