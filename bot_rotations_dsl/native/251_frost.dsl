strategy native
spec 251
comment Frost Death Knight: Method 12.1.5 single-target and AoE priority (Maxroll for what Method lacks) + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.
#
# Rules are first-match-wins. A spell the bot has not learned is false through `knows()`, so one list
# serves every level. Every rule that casts a spell with a cost carries `affordable(<id>)`: the bot can
# pay the cost now, with its own modifiers (Rime's free Howling Blast). Resources: `power(5)` is the
# ready-rune count, `power(6)` is Runic Power stored x10 (`power(6) >= 750` is 75 Runic Power).
# Costs (SpellPower): Obliterate 49020 / Frostscythe 207230 / Reaper's Mark 439843 2 runes; Howling
# Blast 49184 / Remorseless Winter 196770 / Rune Strike 316239 1 rune; Frost Strike 49143 / Glacial
# Advance 194913 35 Runic Power; Breath of Sindragosa 1249658 60 Runic Power.
# Buffs: Pillar of Frost 51271, Killing Machine 51124, Rime 59052, Frostbane 455993; target debuffs:
# Frost Fever 55095, Razorice 51714.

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

# Cooldowns. Remorseless Winter right before Pillar of Frost (or on its own while Pillar is not
# learned) and on more than one target.
when in_combat and victim and knows(196770) and enemies_within(8) >= 1 and (ready(51271) or not knows(51271) or target_enemies_within(8) >= 2) and ready(196770) and affordable(196770) -> cast 196770
when in_combat and victim and knows(51271) and enemies_within(8) >= 1 and ready(51271) -> cast 51271
# Frostwyrm's Fury right after Pillar.
when in_combat and victim and knows(279302) and has_aura(51271) and ready(279302) -> cast 279302
# Empower Rune Weapon at 2 charges, or with Breath of Sindragosa ready and under 60 Runic Power.
when in_combat and victim and knows(47568) and (charges(47568) >= 2 or (knows(1249658) and ready(1249658) and power(6) < 600)) and ready(47568) -> cast 47568
# Breath of Sindragosa only inside Pillar.
when in_combat and victim and knows(1249658) and has_aura(51271) and ready(1249658) and affordable(1249658) -> cast 1249658
when in_combat and victim and knows(439843) and ready(439843) and affordable(439843) -> cast 439843 victim

# AoE (3+ enemies at the target).
when in_combat and victim and knows(49143) and target_enemies_within(8) >= 3 and has_aura(455993) and ready(49143) and affordable(49143) -> cast 49143 victim
when in_combat and victim and knows(207230) and target_enemies_within(8) >= 3 and has_aura(51124) and ready(207230) and affordable(207230) -> cast 207230 victim
when in_combat and victim and knows(49184) and target_enemies_within(10) >= 3 and (has_aura(59052) or not target_aura(55095)) and ready(49184) and affordable(49184) -> cast 49184 victim
when in_combat and victim and knows(194913) and target_enemies_within(8) >= 3 and (power(6) >= 750 or has_aura(51271)) and ready(194913) and affordable(194913) -> cast 194913
# Frost Strike takes Glacial Advance's place while Glacial Advance is not learned (below its level): the
# Runic Power is spent instead of capping.
when in_combat and victim and knows(49143) and not knows(194913) and target_enemies_within(8) >= 3 and (power(6) >= 750 or has_aura(51271)) and ready(49143) and affordable(49143) -> cast 49143 victim
when in_combat and victim and knows(207230) and target_enemies_within(8) >= 3 and ready(207230) and affordable(207230) -> cast 207230 victim
when in_combat and victim and knows(49143) and target_enemies_within(8) >= 3 and ready(49143) and affordable(49143) -> cast 49143 victim

# Single target.
# Obliterate at 2 Killing Machine stacks.
when in_combat and victim and knows(49020) and aura_stacks(51124) >= 2 and ready(49020) and affordable(49020) -> cast 49020 victim
# Frost Strike at 1 rune or less, or at 5 Razorice stacks on the target.
when in_combat and victim and knows(49143) and (power(5) <= 1 or target_aura_stacks(51714) >= 5) and ready(49143) and affordable(49143) -> cast 49143 victim
# Obliterate with Killing Machine.
when in_combat and victim and knows(49020) and has_aura(51124) and ready(49020) and affordable(49020) -> cast 49020 victim
# Howling Blast with Rime (free: Rime sets its cost -100 %).
when in_combat and victim and knows(49184) and has_aura(59052) and ready(49184) and affordable(49184) -> cast 49184 victim
# Frost Strike at 75 Runic Power or more, or inside Pillar.
when in_combat and victim and knows(49143) and (power(6) >= 750 or has_aura(51271)) and ready(49143) and affordable(49143) -> cast 49143 victim
# Empower Rune Weapon under 35 Runic Power.
when in_combat and victim and knows(47568) and power(6) < 350 and ready(47568) -> cast 47568
when in_combat and victim and knows(49020) and ready(49020) and affordable(49020) -> cast 49020 victim
# Rune Strike 316239 is the builder only before Obliterate is learned.
when in_combat and victim and knows(316239) and not knows(49020) and ready(316239) and affordable(316239) -> cast 316239 victim
when in_combat and victim and knows(49143) and ready(49143) and affordable(49143) -> cast 49143 victim
# Raise Dead 46585 (the temporary ghoul).
when in_combat and victim and knows(46585) and ready(46585) -> cast 46585
