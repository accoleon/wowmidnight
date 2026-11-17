strategy native
spec 268
comment tank template (_templates/tank.dsl): Midnight 12.1.5 guides + SimulationCraft midnight APL
hold_tank_swing 0
out_of_melee_rotation 1

# Hand-maintained: this file is the source (there is no importer). It follows `_templates/tank.dsl`'s
# section order. Energy (power 3) is not scaled.

include _shared/recovery.dsl
include _shared/leaving_monk.dsl

# 2. Taunts: own target, off target (Provoke 115546 is the class taunt).
when in_combat and role == tank and target_loose and ready(taunt) -> cast taunt victim
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted

# 3. Interrupt: Spear Hand Strike 116705; Leg Sweep 119381 on a pack.
when in_combat and knows(116705) and ready(116705) and kick_target(in_battleground or in_arena, 5) -> cast 116705 kick_target(in_battleground or in_arena, 5)
when in_combat and knows(119381) and attackers >= 3 and ready(119381) -> cast 119381

# Item 1033: the wall on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold wall below.
when in_combat and knows(115203) and self_deadly and not has_aura(115203) and ready(115203) -> cast 115203
when in_combat and knows(322507) and self_deadly and not has_aura(322507) and ready(322507) -> cast 322507
# 4. Defensives: Fortifying Brew 115203; Celestial Infusion 1241059 / Celestial Brew 322507; Expel Harm
#    322101 (15 Energy).
when in_combat and knows(115203) and self_hp_pct <= 35 and ready(115203) -> cast 115203
when in_combat and knows(1241059) and attackers >= 1 and self_hp_pct <= 70 and ready(1241059) -> cast 1241059
when in_combat and knows(322507) and attackers >= 1 and self_hp_pct <= 70 and ready(322507) -> cast 322507
when in_combat and knows(322101) and self_hp_pct <= 80 and power(3) >= 15 and ready(322101) -> cast 322101

# 5. Active mitigation: Purifying Brew 119582 on Heavy Stagger 124273, or on Moderate Stagger 124274 with
#    both charges; Black Ox Brew 115399 refills it.
when in_combat and knows(119582) and (has_aura(124273) or (has_aura(124274) and charges(119582) >= 2)) and ready(119582) -> cast 119582
when in_combat and knows(115399) and attackers >= 1 and charges(119582) == 0 and ready(115399) -> cast 115399

# 6. Short cooldowns: Invoke Niuzao 132578 on a big pack.
when in_combat and knows(132578) and attackers >= 4 and ready(132578) -> cast 132578

# 7. Ranged opener: Keg Smash 121253 (40 Energy, 15 yd).
when victim and knows(121253) and target_distance > 8 and power(3) >= 40 and ready(121253) -> cast 121253 victim

# 8. AoE threat on a pack: Exploding Keg 325153; Spinning Crane Kick 322729 at 3+ before Keg Smash is
#    bought, at 5+ after (Keg Smash and Breath of Fire carry the pack threat once they exist).
when in_combat and knows(325153) and enemies_within(8) >= 3 and ready(325153) -> cast_at 325153 at victim
when in_combat and knows(322729) and power(3) >= 25 and ((not knows(121253) and enemies_within(8) >= 3) or enemies_within(8) >= 5) and ready(322729) -> cast 322729

# 10. Procs: Blackout Combo 228563 is spent by Tiger Palm 100780.
when victim and knows(100780) and has_aura(228563) and power(3) >= 25 and ready(100780) -> cast 100780 victim

# 11. Core builders: Keg Smash, Blackout Kick 205523, Breath of Fire 115181, Chi Burst 123986.
when victim and knows(121253) and power(3) >= 40 and ready(121253) -> cast 121253 victim
when victim and knows(205523) and ready(205523) -> cast 205523 victim
when in_combat and knows(115181) and enemies_within(8) >= 1 and ready(115181) -> cast 115181
when victim and knows(123986) and ready(123986) -> cast 123986 victim

# 12. Execute: Touch of Death 322109.
when victim and knows(322109) and target_hp_pct <= 15 and ready(322109) -> cast 322109 victim

# 14. Filler: Tiger Palm with spare Energy, so Keg Smash is never starved.
when victim and knows(100780) and (power(3) >= 65 or (not knows(121253) and power(3) >= 25)) and ready(100780) -> cast 100780 victim

# 15. Swing.
when in_combat -> start_attack victim else current_target
