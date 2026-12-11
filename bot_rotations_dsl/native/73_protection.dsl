strategy native
spec 73
comment tank template (_templates/tank.dsl): Midnight 12.1.5 guides + SimulationCraft midnight APL
hold_tank_swing 0
out_of_melee_rotation 1

# Hand-maintained: this file is the source (there is no importer). It follows `_templates/tank.dsl`'s
# section order. Rage is stored x10: `power(1) >= 300` is 30 Rage.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_warrior.dsl

# Item 1033: Rallying Cry when Bot.Timeline.GroupCooldownMembers members are projected deadly, one per window (party claim); healers have the first call.
when knows(97462) and ready(97462) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 97462
# 1. Before the pull: Defensive Stance 386208 (lasts until cancelled; on self, its effects all target the
#    caster), then Battle Shout 6673.
when knows(386208) and not has_aura(386208) and ready(386208) -> cast 386208 self
when knows(6673) and any(party_members, hp_pct > 0 and distance <= 40 and not has_aura(6673)) and ready(6673) -> cast 6673

# 2. Taunts: own target, off target, then Challenging Shout 1161 on three loose enemies.
when in_combat and role == tank and target_loose and ready(taunt) -> cast taunt victim
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when in_combat and role == tank and knows(1161) and loose_enemies(10) >= 3 and ready(1161) -> cast 1161

# 3. Interrupt: Pummel 6552.
when in_combat and knows(6552) and ready(6552) and kick_target(in_battleground or in_arena, 5) -> cast 6552 kick_target(in_battleground or in_arena, 5)

# Item 1033: the wall on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold wall below.
when in_combat and knows(871) and self_deadly and not has_aura(871) and ready(871) -> cast 871
# 4. Defensives: Shield Wall 871; Impending Victory 202168 (10 Rage); Victory Rush 34428 on its proc 32216.
when in_combat and knows(871) and self_hp_pct <= 35 and not has_aura(871) and ready(871) -> cast 871
# Shield Wall on a boss-sized victim (ten times the bot's health or more) while taking its hits: at 75 percent health,
# or with both charges banked at 85 percent so the recharge is not wasted.
when in_combat and knows(871) and victim and attackers >= 1 and victim_max_hp >= max_hp * 10 and not has_aura(871) and not has_aura(12975) and (self_hp_pct <= 75 or (charges(871) >= 2 and self_hp_pct <= 85)) and ready(871) -> cast 871
when victim and knows(202168) and self_hp_pct <= 60 and power(1) >= 100 and ready(202168) -> cast 202168 victim
when victim and knows(34428) and has_aura(32216) and self_hp_pct <= 80 and ready(34428) -> cast 34428 victim

# 5. Active mitigation: Shield Block 2565 (30 Rage, buff 132404, 2 charges) against a melee attacker in reach, one
#    buff at a time (Shield Charge grants it too); Ignore Pain 190456 (35 Rage) as the overflow spender.
when in_combat and knows(2565) and melee_attackers_within(8) >= 1 and power(1) >= 300 and not has_aura(132404) and ready(2565) -> cast 2565
when in_combat and knows(190456) and attackers >= 1 and (power_pct(1) >= 80 or (power(1) >= 350 and self_hp_pct <= 70 and self_aura_remaining(190456) <= 1500)) and ready(190456) -> cast 190456

# 6. Short cooldowns: Demoralizing Shout 1160, Avatar 107574.
when in_combat and knows(1160) and enemies_within(10) >= 1 and ready(1160) -> cast 1160
when in_combat and knows(107574) and enemies_within(8) >= 1 and ready(107574) -> cast 107574

# 7. Ranged opener and gap closer: Charge 100 (8-25 yd), Heroic Throw 57755.
when victim and knows(100) and target_distance > 8 and target_distance <= 25 and ready(100) -> cast 100 victim
when victim and knows(57755) and target_distance > 8 and ready(57755) -> cast 57755 victim

# 8. AoE threat on a pack: Thunder Clap 6343 and Revenge 6572 above Shield Slam at 3+ enemies.
when in_combat and knows(6343) and enemies_within(8) >= 3 and ready(6343) -> cast 6343
when victim and knows(6572) and enemies_within(8) >= 3 and (has_aura(5302) or power(1) >= 400) and ready(6572) -> cast 6572 victim

# 10. Procs: Revenge! 5302 makes Revenge free.
when victim and knows(6572) and has_aura(5302) and ready(6572) -> cast 6572 victim

# 11. Core builders: Shield Charge 385952, Demolish 436358, Shield Slam 23922.
when victim and knows(385952) and ready(385952) -> cast 385952 victim
when victim and knows(436358) and ready(436358) -> cast 436358 victim
when victim and knows(23922) and ready(23922) -> cast 23922 victim

# 12. Execute 163201 (20%, 35% with Massacre 281001); Revenge as the Rage dump above 60 Rage.
when victim and knows(163201) and power(1) >= 200 and (target_hp_pct <= 20 or (knows(281001) and target_hp_pct <= 35)) and ready(163201) -> cast 163201 victim
when victim and knows(6572) and power(1) >= 600 and ready(6572) -> cast 6572 victim

# 13. Thunder Clap as single-target filler: it builds threat on everything near the tank.
when in_combat and knows(6343) and enemies_within(8) >= 1 and ready(6343) -> cast 6343

# 14. Filler: Devastate 20243 (passive once Devastator 236279 is bought - the walker skips a passive);
#     Slam 1464 as the low-level Rage dump before Revenge.
when victim and knows(20243) and ready(20243) -> cast 20243 victim
when victim and knows(1464) and not knows(6572) and power(1) >= 500 and ready(1464) -> cast 1464 victim

# 15. Swing.
when in_combat -> start_attack victim else current_target
