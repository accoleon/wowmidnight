strategy native
spec 104
comment tank template (_templates/tank.dsl): Midnight 12.1.5 guides + SimulationCraft midnight APL
hold_tank_swing 0
out_of_melee_rotation 1

# Hand-maintained: this file is the source (there is no importer). It follows `_templates/tank.dsl`'s
# section order. Rage is stored x10: `power(1) >= 400` is 40 Rage.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_druid.dsl

# 1. Form and buff: Mark of the Wild 1126 out of combat in caster form; Bear Form 5487 in combat and in
#    an instance (Bear Form and Mangle are learned at 8, before the spec).
when not in_combat and knows(1126) and not has_aura(5487) and any(party_members, hp_pct > 0 and distance <= 40 and not has_aura(1126)) and ready(1126) -> cast 1126 self
when (in_combat or is_in_instance) and knows(5487) and not has_aura(5487) and ready(5487) -> cast 5487

# 2. Taunts: own target, off target (Growl 6795 is the class taunt).
when in_combat and role == tank and target_loose and ready(taunt) -> cast taunt victim
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted

# 3. Interrupt: Skull Bash 106839 (charges in from 13 yd).
when in_combat and knows(106839) and ready(106839) and kick_target(in_battleground or in_arena, 13) -> cast 106839 kick_target(in_battleground or in_arena, 13)

# Item 1033: the wall on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold wall below.
when in_combat and knows(61336) and self_deadly and not has_aura(22812) and not has_aura(61336) and ready(61336) -> cast 61336
when in_combat and knows(22812) and self_deadly and not has_aura(61336) and not has_aura(22812) and ready(22812) -> cast 22812 self
# 4. Defensives: Survival Instincts 61336 never on top of Barkskin 22812; Barkskin on a pack or when hurt;
#    Frenzied Regeneration 22842 (10 Rage).
when in_combat and knows(61336) and self_hp_pct <= 35 and not has_aura(22812) and not has_aura(61336) and ready(61336) -> cast 61336
when in_combat and knows(22812) and (attackers >= 2 or self_hp_pct <= 70) and ready(22812) -> cast 22812 self
when in_combat and knows(22842) and self_hp_pct <= 60 and power(1) >= 100 and not has_aura(22842) and ready(22842) -> cast 22842

# 5. Active mitigation: Ironfur 192081 (40 Rage) is the Rage spender while hit: its applications stack, so every
#    40 Rage goes into another one.
when in_combat and knows(192081) and (attackers >= 1 or enemies_within(8) >= 1) and power(1) >= 400 and ready(192081) -> cast 192081

# 6. Short cooldowns: Berserk 50334 / Incarnation 102558, Lunar Beam 204066.
when in_combat and knows(50334) and enemies_within(8) >= 1 and ready(50334) -> cast 50334
when in_combat and knows(102558) and enemies_within(8) >= 1 and ready(102558) -> cast 102558
when in_combat and knows(204066) and enemies_within(8) >= 1 and ready(204066) -> cast 204066

# 7. Ranged opener: Moonfire 8921 (debuff 164812) on a mob out of melee.
when victim and knows(8921) and target_distance > 8 and not target_aura(164812) and ready(8921) -> cast 8921 victim

# 8. AoE threat on a pack: Thrash 77758, Swipe 213764 at 3+ enemies.
when in_combat and knows(77758) and enemies_within(8) >= 3 and ready(77758) -> cast 77758
when in_combat and knows(213764) and enemies_within(8) >= 3 and not ready(77758) and ready(213764) -> cast 213764

# 9. Upkeep: the Thrash bleed 192090 to 3 stacks and refreshed; Moonfire's debuff 164812.
when victim and knows(77758) and enemies_within(8) >= 1 and (target_aura_stacks(192090) < 3 or target_aura_remaining(192090) <= 3000) and ready(77758) -> cast 77758
when victim and knows(8921) and not target_aura(164812) and ready(8921) -> cast 8921 victim

# 10. Procs: Gore 93622 resets Mangle; Galactic Guardian 213708 makes Moonfire free and stronger.
when victim and knows(33917) and has_aura(93622) and ready(33917) -> cast 33917 victim
when victim and knows(8921) and has_aura(213708) and ready(8921) -> cast 8921 victim

# 11. Core builders: Thrash and Mangle 33917 on cooldown.
when in_combat and knows(77758) and enemies_within(8) >= 1 and ready(77758) -> cast 77758
when victim and knows(33917) and ready(33917) -> cast 33917 victim

# 12. Spender: Maul 6807 - only on the Rage cap (Ironfur takes the Rage in melee), or above 40 before Ironfur is bought.
when victim and knows(6807) and (power_pct(1) >= 90 or (power(1) >= 400 and not knows(192081))) and ready(6807) -> cast 6807 victim

# 14. Filler: Swipe.
when in_combat and knows(213764) and enemies_within(8) >= 1 and ready(213764) -> cast 213764

# 15. Swing.
when in_combat -> start_attack victim else current_target
