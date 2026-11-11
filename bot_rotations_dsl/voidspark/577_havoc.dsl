strategy voidspark
spec 577
comment Voidspark Apl_DemonHunter_Havoc (spec 577, class 12): imported rotation
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# Imported from Voidspark's Apl_DemonHunter_Havoc.cpp (spec 577, class 12) by
# `tools/voidspark-compiler --dsl --publish` (25 rules, all mapped; see
# build/voidspark/refusals.md for the family). From here this FILE is the source: tune it
# directly, then run the DSL compiler to regenerate the SQL. Re-import only when
# third-party-cores/Voidspark is updated.

include _shared/recovery.dsl
include _shared/leaving_demon_hunter.dsl

# Netherwalk (<=20%)
when ((in_combat and knows(196555)) and ready(196555)) and self_hp_pct <= (under_player_attack ? 40 : 20) -> cast 196555
# Blur (<=50%)
when ((in_combat and knows(198589)) and ready(198589)) and self_hp_pct <= 50 -> cast 198589
# Darkness (3+ wounded)
when ((knows(196718) and ready(196718)) and group_members) and count(party_members, (alive and max_hp > 0) and ((hp * 100) / max_hp) <= 60) >= 3 -> cast 196718
# Disrupt (interrupt)
when (knows(183752) and ready(183752)) and kick_target(in_battleground or in_arena, 10) -> cast 183752 kick_target(in_battleground or in_arena, 10)
# Fel Eruption (interrupt fb)
when (((victim and knows(211881)) and ready(211881)) and not ready(183752)) and interruptible_caster -> cast 211881 interruptible
# Chaos Nova (3+ AoE stun)
when (knows(179057) and ready(179057)) and enemies_within(8) >= 3 -> cast 179057
# Sigil of Misery (panic)
when (knows(207684) and ready(207684)) and (enemies_within(8) >= 3 and self_hp_pct <= 50) -> cast_at 207684 at self
# Vengeful Retreat (peel)
when ((in_combat and knows(198793)) and ready(198793)) and (self_hp_pct <= 40 and enemies_within(8) >= 2) -> cast 198793
# Metamorphosis
when ((victim and knows(191427)) and ready(191427)) and (((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) or enemies_within(10) >= 3) -> cast 191427
# The Hunt
when ((victim and knows(370965)) and ready(370965)) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000))) -> cast 370965 victim
# Essence Break
when ((victim and knows(258860)) and ready(258860)) and power(17) >= 80 -> cast 258860 victim
# Eye Beam (3+ AoE / boss)
when ((((victim and knows(198013)) and ready(198013)) and power(17) >= 30) and enemies_within(10) >= 3) or (((((victim and knows(198013)) and ready(198013)) and power(17) >= 30) and enemies_within(10) < 3) and ((victim_info and victim_max_hp >= 5000000) or (not (victim_info and victim_max_hp >= 5000000) and any(attackers, max_hp >= 5000000)))) -> cast 198013 victim
# Fel Barrage
when ((victim and knows(258925)) and ready(258925)) and enemies_within(15) >= 2 -> cast 258925
# Glaive Tempest (2+ AoE)
when (((victim and knows(342817)) and ready(342817)) and power(17) >= 30) and enemies_within(8) >= 2 -> cast 342817
# Sigil of Flame (2+ AoE)
when (((victim and knows(204596)) and ready(204596)) and enemies_within(10) >= 2) and victim_info -> cast_at 204596 at victim
# Sigil of Flame (2+ AoE)
when ((victim and knows(204596)) and ready(204596)) and enemies_within(10) >= 2 -> cast 204596
# Immolation Aura
when (victim and knows(258920)) and ready(258920) -> cast 258920
# Death Sweep (Meta)
when (((victim and has_aura(191427)) and knows(210152)) and ready(210152)) and power(17) >= 35 -> cast 210152
# Blade Dance (2+ AoE)
when ((((victim and not has_aura(191427)) and power(17) >= 35) and enemies_within(8) >= 2) and (knows(320402) and ready(320402))) or (((((victim and not has_aura(191427)) and power(17) >= 35) and enemies_within(8) >= 2) and not (knows(320402) and ready(320402))) and (knows(188499) and ready(188499))) -> cast blade_dance
# Annihilation (Meta)
when ((victim and has_aura(191427)) and knows(201427)) and power(17) >= 40 -> cast 201427 victim
# Chaos Strike (Fury>=40)
when (((victim and not has_aura(191427)) and knows(197125)) and ready(197125)) and power(17) >= 40 -> cast 197125 victim
# Fel Rush (gap close)
when ((victim and knows(195072)) and ready(195072)) and enemies_within(8) == 0 -> cast 195072 victim
# Throw Glaive (range)
when ((victim and knows(185123)) and ready(185123)) and enemies_within(8) == 0 -> cast 185123 victim
# Demon's Bite (generator)
when victim and knows(162243) -> cast 162243 victim
# Engage auto attack
when in_combat -> start_attack victim else current_target else attacker else nearby_enemy
