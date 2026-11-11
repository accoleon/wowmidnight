strategy voidspark
spec 250
comment Voidspark Apl_DeathKnight_Blood (spec 250, class 6): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_DeathKnight_Blood.cpp (spec 250, class 6) by
# `tools/voidspark-compiler --dsl --publish` (27 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_death_knight.dsl

# Raise Ally (battle rez)
when (knows(61999) and ready(61999)) and dead_member_priority(map_id) -> cast 61999 dead_member_priority(map_id)
# Dark Command (taunt)
when ((in_combat and knows(56222)) and ready(56222)) and untaunted_enemy -> cast 56222 untaunted
# Death Grip (pull add)
when (knows(49576) and ready(49576)) and untaunted_enemy(40) -> cast 49576 untaunted_enemy(40)
# Gorefiend's Grasp (4+ AoE)
when ((knows(108199) and ready(108199)) and enemies_within(20) >= 4) and victim_info -> cast_at 108199 at victim
# Gorefiend's Grasp (4+ AoE)
when (knows(108199) and ready(108199)) and enemies_within(20) >= 4 -> cast 108199
# Mind Freeze (interrupt)
when (knows(47528) and ready(47528)) and kick_target(in_battleground or in_arena, 15) -> cast 47528 kick_target(in_battleground or in_arena, 15)
# Asphyxiate (interrupt fb)
when (((victim and knows(108194)) and ready(108194)) and not ready(47528)) and interruptible_caster -> cast 108194 interruptible
# Icebound Fortitude (<=35%)
when ((in_combat and knows(48792)) and ready(48792)) and self_hp_pct <= 35 -> cast 48792
# Vampiric Blood (<=50%)
when ((in_combat and knows(55233)) and ready(55233)) and self_hp_pct <= 50 -> cast 55233
# AMS (incoming cast)
when ((in_combat and knows(48707)) and ready(48707)) and interruptible_caster -> cast 48707
# Lichborne
when (((in_combat and knows(49039)) and ready(49039)) and not has_aura(49039)) and self_hp_pct <= 60 -> cast 49039
# Anti-Magic Zone (boss)
when ((victim and knows(51052)) and ready(51052)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast_at 51052 at self
# Rune Tap (<=70%)
when ((in_combat and knows(194679)) and ready(194679)) and self_hp_pct <= 70 -> cast 194679
# Death Strike (heal/cap)
when (((victim and knows(49998)) and ready(49998)) and power(6) >= 45) and (self_hp_pct <= 75 or power(6) >= 100) -> cast 49998 victim
# Blooddrinker (heal channel)
when ((victim and knows(206931)) and ready(206931)) and self_hp_pct <= 70 -> cast 206931 victim
# Consumption
when ((victim and knows(274156)) and ready(274156)) and (enemies_within(10) >= 2 or self_hp_pct <= 60) -> cast 274156
# Dancing Rune Weapon
when ((victim and knows(49028)) and ready(49028)) and ((((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or attackers >= 2) or self_hp_pct <= 60) -> cast 49028
# Bonestorm
when (((victim and knows(194844)) and ready(194844)) and power(6) >= 100) and enemies_within(8) >= 2 -> cast 194844
# Tombstone
when ((victim and knows(219809)) and ready(219809)) and (find_aura(195181) and aura_stacks(195181) >= 5) -> cast 219809
# Marrowrend (Bone Shield<=4)
when (((victim and knows(195182)) and ready(195182)) and not find_aura(195181)) or ((((victim and knows(195182)) and ready(195182)) and find_aura(195181)) and (aura_stacks(195181) <= 4 or self_aura_remaining(195181) <= 6000)) -> cast 195182 victim
# Death and Decay (2+ AoE)
when (((victim and knows(43265)) and ready(43265)) and ((aoe_preference or attackers >= 2) or enemies_within(8) >= 2)) and victim_info -> cast_at 43265 at victim
# Death and Decay (2+ AoE)
when ((victim and knows(43265)) and ready(43265)) and ((aoe_preference or attackers >= 2) or enemies_within(8) >= 2) -> cast 43265
# Blood Boil (refresh disease)
when ((victim and knows(50842)) and ready(50842)) and (not target_aura(195621) or target_aura_remaining(195621) <= 4000) -> cast 50842
# Blood Boil
when (victim and knows(50842)) and ready(50842) -> cast 50842
# Death's Caress (ranged)
when (((victim and knows(195292)) and ready(195292)) and victim_info) and (((victim_info_x - self_pos_x) * (victim_info_x - self_pos_x)) + ((victim_info_y - self_pos_y) * (victim_info_y - self_pos_y))) > 64 -> cast 195292 victim
# Heart Strike (filler)
when victim and knows(206930) -> cast 206930 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
