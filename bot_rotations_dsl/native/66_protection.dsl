strategy native
spec 66
comment tank template (_templates/tank.dsl): Midnight 12.1.5 guides + SimulationCraft midnight APL
hold_tank_swing 0
out_of_melee_rotation 1

# Hand-maintained: this file is the source (there is no importer). It follows `_templates/tank.dsl`'s
# section order. Holy Power (power 9) is not scaled: Shield of the Righteous and Word of Glory cost 3.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_paladin.dsl

# 1. Devotion Aura 465 stays up in and out of combat: the paladin aura is a permanent self-buff that a
#    death or a cancelled aura removes, and nothing else in this rotation recasts it.
when knows(465) and ready(465) and not has_aura(465) -> cast 465 self

# 2. Taunts: own target, off target (Hand of Reckoning 62124 is the class taunt).
when in_combat and role == tank and target_loose and ready(taunt) -> cast taunt victim
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted

# 3. Interrupt: Rebuke 96231; Avenger's Shield 31935 silences a caster while Rebuke is on cooldown.
when in_combat and knows(96231) and ready(96231) and kick_target(in_battleground or in_arena, 5) -> cast 96231 kick_target(in_battleground or in_arena, 5)
when in_combat and knows(31935) and not ready(96231) and ready(31935) and kick_target(in_battleground or in_arena, 30) -> cast 31935 kick_target(in_battleground or in_arena, 30)

# 4. Defensives by severity: Lay on Hands 633, Divine Shield 642 once Lay on Hands is spent, Guardian of
#    Ancient Kings 86659, Ardent Defender 31850 (never both walls at once), Word of Glory 85673 - free
#    with Shining Light 327510.
when in_combat and knows(633) and self_hp_pct <= 20 and ready(633) -> cast 633 self
when in_combat and knows(642) and self_hp_pct <= 15 and not ready(633) and ready(642) -> cast 642
# Item 1033: the wall on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold wall below.
when in_combat and knows(86659) and self_deadly and not has_aura(86659) and not has_aura(31850) and ready(86659) -> cast 86659
when in_combat and knows(31850) and self_deadly and not has_aura(31850) and not has_aura(86659) and ready(31850) -> cast 31850
when in_combat and knows(86659) and self_hp_pct <= 35 and not has_aura(31850) and ready(86659) -> cast 86659
when in_combat and knows(31850) and self_hp_pct <= 50 and not has_aura(86659) and ready(31850) -> cast 31850
when in_combat and knows(85673) and ((has_aura(327510) and self_hp_pct <= 80) or (power(9) >= 3 and self_hp_pct <= 50)) and ready(85673) -> cast 85673 self

# 5. Active mitigation: Shield of the Righteous 53600 (buff 132403) at 3 Holy Power when the buff runs
#    out, at 5 so it never caps, or free with Divine Purpose 223819.
when in_combat and knows(53600) and attackers >= 1 and (has_aura(223819) or (power(9) >= 3 and (self_aura_remaining(132403) <= 2000 or power(9) >= 5))) and ready(53600) -> cast 53600

# 6. Short cooldowns: Avenging Wrath 31884 / Sentinel 389539, Divine Toll 375576 at 2 Holy Power or less.
when in_combat and knows(31884) and enemies_within(10) >= 1 and ready(31884) -> cast 31884
when in_combat and knows(389539) and enemies_within(10) >= 1 and ready(389539) -> cast 389539
when victim and knows(375576) and power(9) <= 2 and ready(375576) -> cast 375576 victim

# 7. Ranged opener: Avenger's Shield 31935, Judgment 275779.
when victim and knows(31935) and target_distance > 8 and ready(31935) -> cast 31935 victim
when victim and knows(275779) and target_distance > 8 and ready(275779) -> cast 275779 victim

# 8. AoE threat on a pack: Avenger's Shield bounces at 2+ enemies.
when victim and knows(31935) and enemies_within(10) >= 2 and ready(31935) -> cast 31935 victim

# 9. Upkeep: Consecration 26573 (ground aura 188370) under the tank.
when in_combat and knows(26573) and enemies_within(8) >= 1 and not has_aura(188370) and ready(26573) -> cast 26573

# 11. Core builders: Judgment 275779, Avenger's Shield 31935, Blessed Hammer 204019, Hammer of the
#     Righteous 53595, Crusader Strike 35395 before either is bought.
when victim and knows(275779) and ready(275779) -> cast 275779 victim
when victim and knows(31935) and ready(31935) -> cast 31935 victim
when in_combat and knows(204019) and enemies_within(8) >= 1 and ready(204019) -> cast 204019
when victim and knows(53595) and ready(53595) -> cast 53595 victim
when victim and knows(35395) and not knows(204019) and not knows(53595) and ready(35395) -> cast 35395 victim

# 14. Filler: Consecration.
when in_combat and knows(26573) and enemies_within(8) >= 1 and ready(26573) -> cast 26573

# 15. Swing.
when in_combat -> start_attack victim else current_target
