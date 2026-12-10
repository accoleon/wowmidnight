strategy native
spec 252
comment Unholy Death Knight: Method 12.1.5 (Riders of the Apocalypse) single-target and AoE priority + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.
#
# Rules are first-match-wins. A spell the bot has not learned is false through `knows()`, so one list
# serves every level. Every rule that casts a spell with a cost carries `affordable(<id>)`: the bot can
# pay the cost now, with its own modifiers (Sudden Doom's Death Coil). Resources: `power(5)` is the
# ready-rune count, `power(6)` is Runic Power stored x10.
# Costs (SpellPower): Festering Strike 85948 2 runes; Outbreak 77575 / Army of the Dead 42650 / Putrefy
# 1247378 / Scourge Strike 55090 / Death and Decay 43265 / Soul Reaper 343294 1 rune; Death Coil 47541 /
# Epidemic 207317 / Necrotic Coil 1242174 / Graveyard 383269 30 Runic Power.
# Forbidden Knowledge: with the talent 1242158 known, Army of the Dead 42650 applies the 30 s window
# 1242223 (spell_dk_army_of_the_dead), whose linked auras override Death Coil 47541 with Necrotic Coil
# 1242174 and Epidemic 207317 with Graveyard 383269. The overrides are never learned (knows() is false),
# so the window rows gate on has_aura(1242223) and cast the base button; ready(), affordable() and the
# cast resolve the override.
# Raise Dead: the Unholy permanent ghoul is 46584 (SpecializationSpells, overrides 46585). Clawing
# Shadows 207311 replaces Scourge Strike 55090 (TraitDefinition OverridesSpellID): the 55090 rules cast
# it through the engine override. Festering Scythe 455397: its proc 458123 overrides Festering Strike
# 85948 with the Festering Scythe strike 458128, so the 85948 rule casts it.
# Auras: Virulent Plague 191587 (target), Sudden Doom 81340, Lesser Ghoul 1254252 stacks (self, up to
# 8), Dark Transformation 1233448 (the ghoul), Death and Decay 188290 (self, standing in it).

include _shared/recovery.dsl
include _shared/leaving_death_knight.dsl

# Item 1033: Anti-Magic Zone when Bot.Timeline.GroupCooldownMembers members are projected deadly, one per window (party claim); healers have the first call.
when knows(51052) and ready(51052) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 51052
# Taunt (a tank Death Knight only) and Mind Freeze 47528.
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role == tank` is the same test the deleted switch used.
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(47528) and self_level >= 10 and ready(47528) and victim and in_combat and interruptible_caster -> cast 47528 victim
# An encounter's walking add close to where it must not arrive: Death Grip pulls it back to the Death Knight, never onto
# the ranged stand (`walking_add_grip_target`); Chains of Ice slows the walking add the Death Knight fights.
when knows(49576) and ready(49576) and in_combat and walking_add_grip_target -> cast 49576 walking_add_grip_target
when knows(45524) and ready(45524) and affordable(45524) and in_combat and victim and victim_walking_add and not victim_slowed -> cast 45524 victim
# Icebound Fortitude 48792.
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(48792) and self_level >= 38 and ready(48792) and in_combat and self_deadly and not has_aura(48792) -> cast 48792 self
when knows(48792) and self_level >= 38 and ready(48792) and in_combat and self_hp_pct <= 35 -> cast 48792 self
# Death Strike 49998: the Death Knight's self-heal (25% of the damage taken in the last 5 s) on any spec,
# when hurt and the Runic Power is there.
when in_combat and victim and knows(49998) and self_hp_pct <= 60 and ready(49998) and affordable(49998) -> cast 49998 victim

# The permanent ghoul: out of combat while standing, and in combat when it died.
when knows(46584) and not has_pet and not in_combat and not is_moving and not movement_is_mounted and ready(46584) -> cast 46584
when knows(46584) and not has_pet and in_combat and ready(46584) -> cast 46584
when knows(46585) and not knows(46584) and in_combat and victim and ready(46585) -> cast 46585

# Single target and cooldowns.
when in_combat and victim and knows(77575) and not target_aura(191587) and ready(77575) and affordable(77575) -> cast 77575 victim
when in_combat and victim and knows(42650) and ready(42650) and affordable(42650) -> cast 42650
when in_combat and victim and knows(1233448) and has_pet and ready(1233448) -> cast 1233448
when in_combat and victim and knows(1247378) and charges(1247378) >= 2 and ready(1247378) and affordable(1247378) -> cast 1247378 victim
# Festering Scythe while its proc 458123 is up (the 85948 button casts 458128).
when in_combat and victim and knows(85948) and has_aura(458123) and ready(85948) and affordable(85948) -> cast 85948 victim
# Scourge Strike at 8 Lesser Ghoul stacks.
when in_combat and victim and knows(55090) and aura_stacks(1254252) >= 8 and ready(55090) and affordable(55090) -> cast 55090 victim

# AoE (2+ enemies at the target): Death and Decay when not standing in it, Soul Reaper; in the Forbidden
# Knowledge window Necrotic Coil (the 47541 button) up to 3 targets and Graveyard (the 207317 button) at
# 4+; outside it Epidemic at 3+ (SimulationCraft midnight deathknight_unholy.simc epidemic_prio), Death
# Coil with Sudden Doom below that.
when in_combat and victim and knows(43265) and target_enemies_within(8) >= 2 and enemies_within(8) >= 1 and not has_aura(188290) and ready(43265) and affordable(43265) -> cast 43265
when in_combat and victim and knows(343294) and target_enemies_within(8) >= 2 and ready(343294) and affordable(343294) -> cast 343294 victim
when in_combat and victim and knows(47541) and has_aura(1242223) and target_enemies_within(8) >= 2 and target_enemies_within(8) <= 3 and ready(47541) and affordable(47541) -> cast 47541 victim
when in_combat and victim and knows(207317) and has_aura(1242223) and target_enemies_within(8) >= 4 and ready(207317) and affordable(207317) -> cast 207317
when in_combat and victim and knows(207317) and not has_aura(1242223) and target_enemies_within(10) >= 3 and ready(207317) and affordable(207317) -> cast 207317
when in_combat and victim and knows(47541) and target_enemies_within(10) >= 2 and target_enemies_within(10) < 3 and has_aura(81340) and ready(47541) and affordable(47541) -> cast 47541 victim

# Single target spenders and builders: Necrotic Coil (the 47541 button) in the Forbidden Knowledge window.
when in_combat and victim and knows(47541) and has_aura(1242223) and ready(47541) and affordable(47541) -> cast 47541 victim
when in_combat and victim and knows(47541) and has_aura(81340) and ready(47541) and affordable(47541) -> cast 47541 victim
when in_combat and victim and knows(1247378) and find_pet_aura(1233448) and ready(1247378) and affordable(1247378) -> cast 1247378 victim
when in_combat and victim and knows(85948) and aura_stacks(1254252) == 0 and ready(85948) and affordable(85948) -> cast 85948 victim
when in_combat and victim and knows(55090) and aura_stacks(1254252) >= 1 and ready(55090) and affordable(55090) -> cast 55090 victim
when in_combat and victim and knows(47541) and ready(47541) and affordable(47541) -> cast 47541 victim
# Rune Strike 316239 (overridden by Festering Strike for Unholy) only before the builders are learned.
when in_combat and victim and knows(316239) and not knows(85948) and not knows(55090) and ready(316239) and affordable(316239) -> cast 316239 victim
