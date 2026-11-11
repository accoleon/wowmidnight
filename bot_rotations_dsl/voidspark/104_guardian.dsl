strategy voidspark
spec 104
comment Voidspark Apl_Druid_Guardian (spec 104, class 11): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Druid_Guardian.cpp (spec 104, class 11) by
# `tools/voidspark-compiler --dsl --publish` (24 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_druid.dsl

# Rebirth (battle rez)
when (knows(20484) and ready(20484)) and dead_member_priority(map_id) -> cast 20484 dead_member_priority(map_id)
# Bear Form
when (knows(5487) and not has_aura(5487)) and (not movement_is_mounted and not movement_is_flying) -> cast 5487
# Mark of the Wild
when (knows(1126) and not in_combat) and not has_aura(1126) -> cast 1126 self
# Growl (taunt)
when ((in_combat and knows(6795)) and ready(6795)) and untaunted_enemy -> cast 6795 untaunted
# Skull Bash (interrupt)
when (knows(106839) and ready(106839)) and kick_target(in_battleground or in_arena, 13) -> cast 106839 kick_target(in_battleground or in_arena, 13)
# Mighty Bash (interrupt fb)
when (((victim and knows(5211)) and ready(5211)) and not (ready(106839) and knows(106839))) and interruptible_caster -> cast 5211 interruptible
# Soothe (enrage)
when ((victim and knows(2908)) and ready(2908)) and target_dispellable(9) -> cast 2908 victim
# Stampeding Roar (panic)
when (knows(106898) and ready(106898)) and self_hp_pct <= 35 -> cast 106898
# Survival Instincts (<=35%)
when ((in_combat and knows(61336)) and ready(61336)) and self_hp_pct <= 35 -> cast 61336
# Renewal (<=40%)
when (knows(108238) and ready(108238)) and self_hp_pct <= 40 -> cast 108238
# Barkskin (<=60%)
when ((in_combat and knows(22812)) and ready(22812)) and self_hp_pct <= 60 -> cast 22812
# Rage of the Sleeper
when ((in_combat and knows(200851)) and ready(200851)) and (self_hp_pct <= 70 or ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) -> cast 200851
# Frenzied Regen (<=70%)
when (((in_combat and knows(22842)) and ready(22842)) and power(1) >= 10) and self_hp_pct <= 70 -> cast 22842
# Ironfur (active mit)
when ((((in_combat and knows(192081)) and ready(192081)) and power(1) >= 40) and attackers >= 1) and (not find_aura(192081) or self_aura_remaining(192081) <= 4000) -> cast 192081
# Innervate (healer mana)
when ((((knows(29166) and ready(29166)) and not (not lowest_mana_caster or lowest_mana_caster_hp <= 0)) and lowest_mana_caster_guid != self_guid) and lowest_mana_caster_max_mana > 0) and ((lowest_mana_caster_mana * 100) / lowest_mana_caster_max_mana) <= 30 -> cast 29166 lowest_mana_ally
# Incarnation: Guardian (boss)
when ((victim and knows(102558)) and ready(102558)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 102558
# Berserk (boss)
when ((victim and knows(50334)) and ready(50334)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 50334
# Moonfire (refresh)
when (victim and knows(8921)) and (not target_aura(8921) or target_aura_remaining(8921) <= 4000) -> cast 8921 victim
# Thrash (rage gen + AoE bleed)
when (victim and knows(77758)) and ready(77758) -> cast 77758
# Pulverize (3-stack DR)
when ((victim and knows(80313)) and ready(80313)) and aura_stacks(192090, victim) >= 3 -> cast 80313 victim
# Mangle
when (victim and knows(33917)) and ready(33917) -> cast 33917 victim
# Maul (rage spend)
when (((victim and knows(6807)) and ready(6807)) and power(1) >= 60) and self_hp_pct > 60 -> cast 6807 victim
# Swipe (filler)
when victim and knows(213771) -> cast 213771
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
