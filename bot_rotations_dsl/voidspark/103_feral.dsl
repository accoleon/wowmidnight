strategy voidspark
spec 103
comment Voidspark Apl_Druid_Feral (spec 103, class 11): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_Druid_Feral.cpp (spec 103, class 11) by
# `tools/voidspark-compiler --dsl --publish` (34 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_druid.dsl

# Rebirth (battle rez)
when (knows(20484) and ready(20484)) and dead_member_priority(map_id) -> cast 20484 dead_member_priority(map_id)
# Survival Instincts (<=30%)
when ((in_combat and knows(61336)) and ready(61336)) and self_hp_pct <= 30 -> cast 61336
# Barkskin (<=60%)
when ((in_combat and knows(22812)) and ready(22812)) and self_hp_pct <= 60 -> cast 22812
# Renewal (<=40%)
when (knows(108238) and ready(108238)) and self_hp_pct <= 40 -> cast 108238
# Bear Form (panic bail)
when ((((knows(5487) and not has_aura(5487)) and (not movement_is_mounted and not movement_is_flying)) and self_hp_pct <= 25) and not (knows(61336) and ready(61336))) and not (knows(22812) and ready(22812)) -> cast 5487
# PS Regrowth (instant)
when (knows(8936) and has_aura(16974)) and self_hp_pct <= 80 -> cast 8936 self
# Regrowth (OOC <=35%)
when knows(8936) and (self_hp_pct <= 35 and not in_combat) -> cast 8936 self
# Cat Form
when ((knows(768) and not has_aura(768)) and (not movement_is_mounted and not movement_is_flying)) and not (has_aura(5487) and self_hp_pct <= 40) -> cast 768
# Mark of the Wild
when (knows(1126) and not in_combat) and not has_aura(1126) -> cast 1126 self
# Prowl (OOC stealth opener)
when (((knows(5215) and not in_combat) and not has_aura(5215)) and (not movement_is_mounted and not movement_is_flying)) and (victim or enemies_within(30) >= 1) -> cast 5215
# Rake (stealth opener)
when (victim and knows(1822)) and has_aura(5215) -> cast 1822 victim
# Skull Bash (interrupt)
when (knows(106839) and ready(106839)) and kick_target(in_battleground or in_arena, 13) -> cast 106839 kick_target(in_battleground or in_arena, 13)
# Maim (interrupt fallback)
when ((((victim and knows(22570)) and ready(22570)) and power(4) >= 1) and not (ready(106839) and knows(106839))) and kick_target(in_battleground or in_arena, 5) -> cast 22570 kick_target(in_battleground or in_arena, 5)
# Mighty Bash
when ((((victim and knows(5211)) and ready(5211)) and not (ready(106839) and knows(106839))) and (interruptible_caster or enemies_within(8) >= 1)) and interruptible_caster -> cast 5211 interruptible
# Mighty Bash
when (((victim and knows(5211)) and ready(5211)) and not (ready(106839) and knows(106839))) and (interruptible_caster or enemies_within(8) >= 1) -> cast 5211 victim
# Soothe (enrage)
when ((victim and knows(2908)) and ready(2908)) and target_dispellable(9) -> cast 2908 victim
# Innervate (healer mana)
when ((((knows(29166) and ready(29166)) and not (not lowest_mana_caster or lowest_mana_caster_hp <= 0)) and lowest_mana_caster_guid != self_guid) and lowest_mana_caster_max_mana > 0) and ((lowest_mana_caster_mana * 100) / lowest_mana_caster_max_mana) <= 30 -> cast 29166 lowest_mana_ally
# Tiger's Fury
when (((victim and knows(5217)) and ready(5217)) and has_aura(768)) and power(3) <= 50 -> cast 5217
# Berserk
when (((victim and knows(106951)) and ready(106951)) and has_aura(768)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(10) >= 3) -> cast 106951
# Incarnation: King of the Jungle
when (((victim and knows(102543)) and ready(102543)) and has_aura(768)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(10) >= 3) -> cast 102543
# Convoke the Spirits
when ((victim and knows(391528)) and ready(391528)) and (has_aura(106951) or has_aura(102543)) -> cast 391528 victim
# Feral Frenzy (5 CP gen)
when (((victim and knows(274837)) and ready(274837)) and has_aura(768)) and power(4) <= 1 -> cast 274837 victim
# Brutal Slash (2+ AoE)
when (((victim and knows(202028)) and ready(202028)) and has_aura(768)) and enemies_within(8) >= 2 -> cast 202028
# Thrash (2+ AoE bleed)
when (((victim and knows(106830)) and has_aura(768)) and not (not aoe_preference and enemies_within(8) < 2)) and (not target_aura(106830) or target_aura_remaining(106830) <= 4500) -> cast 106830
# Swipe (3+ targets)
when ((victim and knows(106785)) and has_aura(768)) and enemies_within(8) >= 3 -> cast 106785
# Primal Wrath (2+ AoE spend)
when ((((victim and knows(285381)) and ready(285381)) and has_aura(768)) and power(4) >= 5) and ((aoe_preference or attackers >= 2) or enemies_within(8) >= 2) -> cast 285381 victim
# Rip (5 CP refresh)
when (((victim and knows(1079)) and has_aura(768)) and power(4) >= 5) and (not target_aura(1079) or target_aura_remaining(1079) <= 7500) -> cast 1079 victim
# Rake (primary)
when ((victim and knows(1822)) and has_aura(768)) and (not target_aura(155722) or target_aura_remaining(155722) <= 4500) -> cast 1822 victim
# Rake (expand off-target)
when ((in_combat and knows(1822)) and has_aura(768)) and enemy_without_my_aura(155722, 8) -> cast 1822 enemy_without_my_aura(155722, 8)
# Moonfire (primary)
when ((victim and knows(155625)) and has_aura(768)) and (not target_aura(155625) or target_aura_remaining(155625) <= 4500) -> cast 155625 victim
# Moonfire (expand off-target)
when ((in_combat and knows(155625)) and has_aura(768)) and enemy_without_my_aura(155625, 30) -> cast 155625 enemy_without_my_aura(155625, 30)
# Ferocious Bite (5 CP spend)
when ((((victim and knows(22568)) and ready(22568)) and has_aura(768)) and power(4) >= 5) and not (not target_aura(1079) or target_aura_remaining(1079) <= 4500) -> cast 22568 victim
# Shred (filler)
when ((victim and knows(5221)) and has_aura(768)) and power(3) >= 40 -> cast 5221 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
