strategy native
spec 268
comment tank template (_templates/tank.dsl): Midnight 12.1.5 guides + SimulationCraft midnight APL
hold_tank_swing 0
out_of_melee_rotation 1

# Hand-maintained: this file is the source (there is no importer). It follows `_templates/tank.dsl`'s
# section order. Energy (power 3) is not scaled.

include _shared/recovery.dsl
include _shared/trinkets.dsl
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
# 4. Defensives: Fortifying Brew 115203; Celestial Infusion 1241059 / Celestial Brew 322507. Expel Harm
#    322101 sits below Keg Smash (section 9).
when in_combat and knows(115203) and self_hp_pct <= 35 and ready(115203) -> cast 115203
when in_combat and knows(1241059) and attackers >= 1 and self_hp_pct <= 70 and ready(1241059) -> cast 1241059
when in_combat and knows(322507) and attackers >= 1 and self_hp_pct <= 70 and ready(322507) -> cast 322507

# 5. Active mitigation: Purifying Brew 119582 on Heavy Stagger 124273 or Moderate Stagger 124274, and on
#    any Stagger once both charges are banked (a full bank wastes its recharge); Black Ox Brew 115399
#    refills it.
when in_combat and knows(119582) and (has_aura(124273) or has_aura(124274) or (has_aura(124275) and charges(119582) >= 2)) and ready(119582) -> cast 119582
when in_combat and knows(115399) and attackers >= 1 and charges(119582) == 0 and ready(115399) -> cast 115399

# 6. Short cooldowns: Invoke Niuzao 132578 on a big pack.
when in_combat and knows(132578) and attackers >= 4 and ready(132578) -> cast 132578

# 7. Keg Smash 121253 on cooldown (40 Energy, 15 yd): the pack threat, Shuffle and the Brew cooldowns.
#    Every Energy spender below keeps 40 Energy for it.
when victim and knows(121253) and power(3) >= 40 and ready(121253) -> cast 121253 victim

# 8. Breath of Fire 115181, then Blackout Kick 205523 (no Energy).
when in_combat and knows(115181) and enemies_within(8) >= 1 and ready(115181) -> cast 115181
when victim and knows(100780) and has_aura(228563) and (power(3) >= 65 or not knows(121253)) and ready(100780) -> cast 100780 victim
when victim and knows(205523) and ready(205523) -> cast 205523 victim

# 9. Exploding Keg 325153 on a pack; Expel Harm 322101 (15 Energy) above the Keg Smash reserve.
when in_combat and knows(325153) and enemies_within(8) >= 3 and ready(325153) -> cast_at 325153 at victim
when in_combat and knows(322101) and self_hp_pct <= 80 and (power(3) >= 55 or not knows(121253)) and ready(322101) -> cast 322101

# 10. Chi Burst 123986; execute: Touch of Death 322109.
when victim and knows(123986) and ready(123986) -> cast 123986 victim
when victim and knows(322109) and target_hp_pct <= 15 and ready(322109) -> cast 322109 victim

# 11. Filler with spare Energy (25 above the Keg Smash reserve): Spinning Crane Kick 322729 replaces
#     Tiger Palm 100780 at 8+ enemies; before Keg Smash is bought it is the pack filler at 3+.
when in_combat and knows(322729) and ((knows(121253) and power(3) >= 65 and enemies_within(8) >= 8) or (not knows(121253) and power(3) >= 25 and enemies_within(8) >= 3)) and ready(322729) -> cast 322729
when victim and knows(100780) and (power(3) >= 65 or (not knows(121253) and power(3) >= 25)) and ready(100780) -> cast 100780 victim

# 15. Swing.
when in_combat -> start_attack victim else current_target
