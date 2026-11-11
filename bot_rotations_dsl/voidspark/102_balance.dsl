strategy voidspark
spec 102
comment Voidspark Apl_Druid_Balance (spec 102, class 11): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Druid_Balance.cpp (spec 102, class 11) by
# `tools/voidspark-compiler --dsl --publish` (33 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_druid.dsl

# Rebirth (battle rez)
when (knows(20484) and ready(20484)) and dead_member_priority(map_id) -> cast 20484 dead_member_priority(map_id)
# Barkskin (<=50%)
when ((in_combat and knows(22812)) and ready(22812)) and self_hp_pct <= 50 -> cast 22812
# Renewal (<=40%)
when (knows(108238) and ready(108238)) and self_hp_pct <= 40 -> cast 108238
# Regrowth (<=30% deep panic)
when (((knows(8936) and self_hp_pct <= 30) and not (knows(108238) and ready(108238))) and not (knows(22812) and ready(22812))) and not (is_moving and not can_cast_while_moving(8936)) -> cast 8936 self
# Typhoon (peel)
when (knows(132469) and ready(132469)) and (enemies_within(15) >= 2 and self_hp_pct <= 50) -> cast 132469
# Moonkin Form
when (knows(24858) and not has_aura(24858)) and (not movement_is_mounted and not movement_is_flying) -> cast 24858
# Mark of the Wild
when (knows(1126) and not in_combat) and not has_aura(1126) -> cast 1126 self
# Solar Beam (interrupt)
when ((knows(78675) and ready(78675)) and kick_target(in_battleground or in_arena, 40)) and kick_target_guid -> cast_at 78675 at kick
# Mighty Bash (interrupt fb)
when ((((victim and knows(5211)) and ready(5211)) and not (ready(78675) and knows(78675))) and (interruptible_caster or enemies_within(8) >= 1)) and interruptible_caster -> cast 5211 interruptible
# Mighty Bash (interrupt fb)
when (((victim and knows(5211)) and ready(5211)) and not (ready(78675) and knows(78675))) and (interruptible_caster or enemies_within(8) >= 1) -> cast 5211 victim
# Soothe (enrage)
when ((victim and knows(2908)) and ready(2908)) and target_dispellable(9) -> cast 2908 victim
# Innervate (healer mana)
when ((((knows(29166) and ready(29166)) and not (not lowest_mana_caster or lowest_mana_caster_hp <= 0)) and lowest_mana_caster_guid != self_guid) and lowest_mana_caster_max_mana > 0) and ((lowest_mana_caster_mana * 100) / lowest_mana_caster_max_mana) <= 30 -> cast 29166 lowest_mana_ally
# Nature's Vigil (boss)
when ((victim and knows(124974)) and ready(124974)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 124974
# Incarnation
when ((victim and knows(102560)) and ready(102560)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(40) >= 3) -> cast 102560
# Celestial Alignment
when ((victim and knows(194223)) and ready(194223)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(40) >= 3) -> cast 194223
# Warrior of Elune
when ((victim and knows(202425)) and ready(202425)) and not has_aura(202425) -> cast 202425
# Force of Nature (treants)
when ((victim and knows(205636)) and ready(205636)) and victim_info -> cast_at 205636 at victim
# Force of Nature (treants)
when (victim and knows(205636)) and ready(205636) -> cast 205636 victim
# Fury of Elune
when ((victim and knows(202770)) and ready(202770)) and victim_info -> cast_at 202770 at victim
# Fury of Elune
when (victim and knows(202770)) and ready(202770) -> cast 202770 victim
# Starfall (2+ AoE)
when (((victim and knows(191034)) and ready(191034)) and power(8) >= 50) and (aoe_preference or enemies_within(40) >= 2) -> cast 191034
# Stellar Flare (DoT)
when (victim and knows(202347)) and (not target_aura(202347) or target_aura_remaining(202347) <= 4000) -> cast 202347 victim
# Sunfire (primary)
when (victim and knows(93402)) and (not target_aura(93402) or target_aura_remaining(93402) <= 4000) -> cast 93402 victim
# Moonfire (primary)
when (victim and knows(8921)) and (not target_aura(8921) or target_aura_remaining(8921) <= 4000) -> cast 8921 victim
# Sunfire (expand off-tgt)
when (in_combat and knows(93402)) and enemy_without_my_aura(93402, 40) -> cast 93402 enemy_without_my_aura(93402, 40)
# Moonfire (expand off-tgt)
when (in_combat and knows(8921)) and enemy_without_my_aura(8921, 40) -> cast 8921 enemy_without_my_aura(8921, 40)
# Full Moon
when (victim and knows(274283)) and ready(274283) -> cast 274283 victim
# Half Moon
when (victim and knows(274282)) and ready(274282) -> cast 274282 victim
# New Moon
when (victim and knows(274281)) and ready(274281) -> cast 274281 victim
# Starsurge (spend)
when ((((victim and knows(78674)) and ready(78674)) and power(8) >= 30) and not (is_moving and not can_cast_while_moving(78674))) and (enemies_within(40) <= 1 or ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) -> cast 78674 victim
# Starfire (lunar/cleave)
when (((((victim and knows(194153)) and ready(194153)) and not (is_moving and not can_cast_while_moving(194153))) and has_aura(48518)) or (((((victim and knows(194153)) and ready(194153)) and not (is_moving and not can_cast_while_moving(194153))) and not has_aura(48518)) and enemies_within(40) >= 2)) or ((((((victim and knows(194153)) and ready(194153)) and not (is_moving and not can_cast_while_moving(194153))) and not has_aura(48518)) and enemies_within(40) < 2) and not knows(190984)) -> cast 194153 victim
# Wrath (solar build)
when (victim and knows(190984)) and not (is_moving and not can_cast_while_moving(190984)) -> cast 190984 victim
# Idle
when is_alive -> noop
