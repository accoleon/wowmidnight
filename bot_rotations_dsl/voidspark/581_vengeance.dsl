strategy voidspark
spec 581
comment Voidspark Apl_DemonHunter_Vengeance (spec 581, class 12): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_DemonHunter_Vengeance.cpp (spec 581, class 12) by
# `tools/voidspark-compiler --dsl --publish` (30 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_demon_hunter.dsl

# Torment (taunt)
when ((in_combat and knows(185245)) and ready(185245)) and untaunted_enemy -> cast 185245 untaunted
# Sigil of Chains (4+)
when ((knows(202138) and ready(202138)) and enemies_within(20) >= 4) and victim_info -> cast_at 202138 at victim
# Sigil of Chains (4+)
when (knows(202138) and ready(202138)) and enemies_within(20) >= 4 -> cast 202138
# Demon Spikes (mitigate)
when ((((((in_combat and demon_spikes) and ready(demon_spikes)) and (find_aura(demon_spikes) and self_aura_remaining(demon_spikes) <= 1000)) or (((((in_combat and demon_spikes) and ready(demon_spikes)) and not find_aura(demon_spikes)) and demon_spikes != 321028) and (find_aura(321028) and self_aura_remaining(321028) <= 1000))) or (((((in_combat and demon_spikes) and ready(demon_spikes)) and not find_aura(demon_spikes)) and demon_spikes == 321028) and (find_aura(203720) and self_aura_remaining(203720) <= 1000))) or ((((((in_combat and demon_spikes) and ready(demon_spikes)) and not find_aura(demon_spikes)) and demon_spikes == 321028) and not find_aura(203720)) or (((((in_combat and demon_spikes) and ready(demon_spikes)) and not find_aura(demon_spikes)) and demon_spikes != 321028) and not find_aura(321028)))) and demon_spikes -> cast demon_spikes
# Fiery Brand (boss/elite DR)
when ((victim and fiery_brand) and ready(fiery_brand)) and (self_hp_pct <= 70 or ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) -> cast fiery_brand victim
# Fel Devastation (heal/AoE)
when (((((victim and fel_devastation) and ready(fel_devastation)) and power(17) >= 50) and self_hp_pct <= 60) or (((((victim and fel_devastation) and ready(fel_devastation)) and power(17) >= 50) and self_hp_pct > 60) and attackers >= 3)) and fel_devastation -> cast fel_devastation
# Metamorphosis (<=35%)
when (((in_combat and knows(321068)) and 321068) and ready(321068)) and self_hp_pct <= 35 -> cast 321068
# Metamorphosis (<=35%)
when (((((in_combat and knows(321068)) or ((((in_combat and not knows(321068)) and knows(321067)) and not knows(187827)) or (((in_combat and not knows(321068)) and knows(321067)) and knows(187827)))) and 321068) and ready(321068)) and self_hp_pct <= 35) and knows(321067) -> cast 321067
# Metamorphosis (<=35%)
when (((((in_combat and knows(321068)) or ((((in_combat and not knows(321068)) and not knows(321067)) or ((in_combat and not knows(321068)) and knows(321067))) and knows(187827))) and 321068) and ready(321068)) and self_hp_pct <= 35) and knows(187827) -> cast 187827
# Darkness (<=50%)
when (knows(196718) and ready(196718)) and self_hp_pct <= 50 -> cast 196718
# Soul Barrier (<=60%)
when ((in_combat and knows(263648)) and ready(263648)) and self_hp_pct <= 60 -> cast 263648
# Bulk Extraction (<=60%)
when ((in_combat and knows(320341)) and ready(320341)) and self_hp_pct <= 60 -> cast 320341
# Disrupt (interrupt)
when (knows(183752) and ready(183752)) and kick_target(in_battleground or in_arena, 10) -> cast 183752 kick_target(in_battleground or in_arena, 10)
# Sigil of Silence (interrupt fb)
when ((knows(202137) and ready(202137)) and not ready(183752)) and kick_target(in_battleground or in_arena, 30) -> cast_at 202137 at kick
# Sigil of Misery (panic)
when (knows(207684) and ready(207684)) and (enemies_within(8) >= 4 and self_hp_pct <= 50) -> cast_at 207684 at self
# Elysian Decree (2+ AoE)
when (((victim and knows(306830)) and ready(306830)) and enemies_within(10) >= 2) and victim_info -> cast_at 306830 at victim
# Elysian Decree (2+ AoE)
when ((victim and knows(306830)) and ready(306830)) and enemies_within(10) >= 2 -> cast 306830
# The Hunt
when ((victim and knows(370965)) and ready(370965)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 370965 victim
# Soul Carver (boss)
when ((victim and knows(207407)) and ready(207407)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 207407 victim
# Sigil of Flame
when ((victim and sigil_of_flame) and ready(sigil_of_flame)) and victim_info -> cast_at sigil_of_flame at victim
# Sigil of Flame
when (victim and sigil_of_flame) and ready(sigil_of_flame) -> cast sigil_of_flame
# Throw Glaive (ranged tag)
when ((victim and throw_glaive) and ready(throw_glaive)) and enemies_within(8) == 0 -> cast throw_glaive victim
# Spirit Bomb (2+ AoE)
when (((victim and knows(247454)) and ready(247454)) and power(17) >= 40) and (aoe_preference or enemies_within(8) >= 2) -> cast 247454
# Soul Cleave (Pain>=30)
when ((victim and knows(228477)) and ready(228477)) and power(17) >= 30 -> cast 228477 victim
# Immolation Aura
when (victim and knows(258920)) and ready(258920) -> cast 258920
# Infernal Strike
when (((victim and knows(189110)) and ready(189110)) and (enemies_within(8) == 0 or enemies_within(8) >= 3)) and victim_info -> cast_at 189110 at victim
# Infernal Strike
when ((victim and knows(189110)) and ready(189110)) and (enemies_within(8) == 0 or enemies_within(8) >= 3) -> cast 189110
# Fracture (talent generator)
when (victim and knows(263642)) and ready(263642) -> cast 263642 victim
# Shear (generator)
when (victim and not knows(263642)) and knows(203783) -> cast 203783 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
