strategy native
spec 250
comment tank template (_templates/tank.dsl): Midnight 12.1.5 guides + SimulationCraft midnight APL
hold_tank_swing 0
out_of_melee_rotation 1

# Hand-maintained: this file is the source (there is no importer). It follows `_templates/tank.dsl`'s
# section order. Runic Power is stored x10: `power(6) >= 450` is 45 Runic Power; `power(5)` is the
# ready-rune count. Every rule that casts a spell with a cost carries `affordable(<id>)`: the bot can
# pay the cost now, with its own modifiers (Crimson Scourge's free Death and Decay, Improved Death
# Strike). Costs (SpellPower): Marrowrend 195182 / Reaper's Mark 439843 2 runes; Heart Strike 206930 /
# Death and Decay 43265 / Death's Caress 195292 / Rune Strike 316239 1 rune; Death Strike 49998 45 and
# Death Coil 47541 30 Runic Power; Blood Boil 50842 and Consumption 1263824 free.

include _shared/recovery.dsl
include _shared/leaving_death_knight.dsl

# Item 1033: Anti-Magic Zone when Bot.Timeline.GroupCooldownMembers members are projected deadly, one per window (party claim); healers have the first call.
when knows(51052) and ready(51052) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 51052
# 2. Taunts: own target, off target (Dark Command 56222 is the class taunt), Death Grip 49576 while the
#    taunt is down, Gorefiend's Grasp 108199 on three loose enemies.
when in_combat and role == tank and target_loose and ready(taunt) -> cast taunt victim
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when in_combat and role == tank and knows(49576) and untaunted_enemy(30) and not ready(taunt) and ready(49576) -> cast 49576 untaunted
# An encounter's walking add close to where it must not arrive: Death Grip pulls it back to the Death Knight, never onto
# the ranged stand (`walking_add_grip_target`).
when knows(49576) and ready(49576) and in_combat and walking_add_grip_target -> cast 49576 walking_add_grip_target
when in_combat and role == tank and knows(108199) and loose_enemies(15) >= 3 and ready(108199) -> cast 108199

# 3. Interrupt: Mind Freeze 47528.
when in_combat and knows(47528) and ready(47528) and kick_target(in_battleground or in_arena, 15) -> cast 47528 kick_target(in_battleground or in_arena, 15)

# Item 1033: the wall on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold wall below.
when in_combat and knows(48792) and self_deadly and not has_aura(55233) and not has_aura(48792) and ready(48792) -> cast 48792
when in_combat and knows(55233) and self_deadly and not has_aura(48792) and not has_aura(55233) and ready(55233) -> cast 55233
# 4. Defensives: Icebound Fortitude 48792 never on top of Vampiric Blood 55233; Vampiric Blood on a pack
#    or when hurt; Death Strike 49998 (45 Runic Power) as the heal.
when in_combat and knows(48792) and self_hp_pct <= 35 and not has_aura(55233) and ready(48792) -> cast 48792
when in_combat and knows(55233) and (attackers >= 2 or self_hp_pct <= 60) and not has_aura(48792) and ready(55233) -> cast 55233
when victim and knows(49998) and self_hp_pct <= 60 and power(6) >= 450 and ready(49998) and affordable(49998) -> cast 49998 victim

# 5. Active mitigation: Bone Shield 195181 at 5+ stacks through Marrowrend 195182; Death Strike before
#    Runic Power caps.
when victim and knows(195182) and (aura_stacks(195181) < 5 or self_aura_remaining(195181) <= 3000) and ready(195182) and affordable(195182) -> cast 195182 victim
when victim and knows(49998) and power(6) >= 450 and max_power(6) - power(6) <= 200 and ready(49998) and affordable(49998) -> cast 49998 victim

# 6. Short cooldowns: Dancing Rune Weapon 49028, Reaper's Mark 439843, Consumption 1263824 (not while
#    the Dancing Rune Weapon buff 81256 is up: rank III is cast after it ends).
when in_combat and knows(49028) and enemies_within(8) >= 1 and ready(49028) -> cast 49028
when victim and knows(439843) and ready(439843) and affordable(439843) -> cast 439843 victim
when victim and knows(1263824) and enemies_within(8) >= 1 and not has_aura(81256) and ready(1263824) -> cast 1263824 victim

# 7. Ranged opener: Death's Caress 195292, Death Coil 47541 (30 Runic Power) before it is learned.
when victim and knows(195292) and target_distance > 8 and ready(195292) and affordable(195292) -> cast 195292 victim
when victim and knows(47541) and not knows(195292) and target_distance > 8 and power(6) >= 300 and ready(47541) and affordable(47541) -> cast 47541 victim

# 8. AoE threat on a pack: Blood Boil 50842 above Heart Strike at 3+ enemies.
when in_combat and knows(50842) and enemies_within(10) >= 3 and ready(50842) -> cast 50842

# 9. Upkeep: Death and Decay 43265 (buff 188290) under the tank, free on Crimson Scourge 81141; Blood
#    Plague 55078 through Blood Boil, and Blood Boil before its 2 charges cap.
when in_combat and knows(43265) and enemies_within(8) >= 1 and (not has_aura(188290) or has_aura(81141)) and ready(43265) and affordable(43265) -> cast 43265
when victim and knows(50842) and enemies_within(10) >= 1 and (not target_aura(55078) or charges(50842) >= 2) and ready(50842) -> cast 50842 victim

# 10. Spender before the builder: Death Strike at 75 Runic Power or more.
when victim and knows(49998) and power(6) >= 750 and ready(49998) and affordable(49998) -> cast 49998 victim

# 11. Core builder: Heart Strike 206930, Rune Strike 316239 before it is bought.
when victim and knows(206930) and ready(206930) and affordable(206930) -> cast 206930 victim
when victim and knows(316239) and not knows(206930) and ready(316239) and affordable(316239) -> cast 316239 victim


# 14. Filler: Blood Boil's last charge.
when in_combat and knows(50842) and enemies_within(10) >= 1 and ready(50842) -> cast 50842

# 15. Swing.
when in_combat -> start_attack victim else current_target
