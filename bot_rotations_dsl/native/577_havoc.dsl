strategy native
spec 577
comment Havoc leveling priority (The Hunt > Felblade engage > Consuming Fire > Eye Beam > Blade Dance > Immolation Aura > Metamorphosis > Chaos Strike > Felblade > Throw Glaive)
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.
#
# The Icy Veins Havoc leveling priority, first match wins. The core grants the spells by level
# (the framework only picks talents), so every rule is gated on `knows(id)` - a level-10 Demon
# Hunter plays only what a level-10 Demon Hunter knows. `self_level` appears only where the level
# changes the rule itself (Blade Dance's 2+ enemies condition before level 15). Fury spenders wait
# on their cost (`self_power`) so the core never refuses them NO_POWER, and every targeted spell
# names the victim so none is cast without one. Metamorphosis' replacements (Annihilation 201427,
# Death Sweep 210152) are engine overrides of Chaos Strike / Blade Dance: the rule names the base
# spell the bot knows and the engine casts the override while the form lasts.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_demon_hunter.dsl

# Item 1033: Darkness when Bot.Timeline.GroupCooldownMembers members are projected deadly, one per window (party claim); healers have the first call.
when knows(196718) and ready(196718) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 196718
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
# Disrupt (183752): interrupt the victim's cast.
when knows(183752) and ready(183752) and victim and in_combat and interruptible_caster -> cast 183752 victim
# Item 1033: the wall on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold wall below.
when knows(198589) and ready(198589) and in_combat and self_deadly and not has_aura(198589) -> cast 198589 self
# Blur (198589): the defensive at low health.
when knows(198589) and ready(198589) and in_combat and self_hp_pct <= 35 -> cast 198589 self
# 1. The Hunt as often as possible (370965; DB2 also names 323639).
when knows(370965) and ready(370965) and victim and in_combat -> cast 370965 victim
when knows(323639) and ready(323639) and victim and in_combat -> cast 323639 victim
# 2. Felblade (232893) to engage: the victim is out of melee range (Felblade reaches 15 yd).
when knows(232893) and ready(232893) and victim and in_combat and target_distance > 5 and target_distance <= 15 -> cast 232893 victim
# 3. Consuming Fire (452487) / Abyssal Gaze (452497, 30 fury) while in Metamorphosis (162264).
when knows(452487) and ready(452487) and victim and in_combat and has_aura(162264) and target_distance <= 8 -> cast 452487 victim
when knows(452497) and ready(452497) and victim and in_combat and has_aura(162264) and target_distance <= 15 and self_power >= 30 -> cast 452497 victim
# 4. Eye Beam (198013, 30 fury) on cooldown: a 20 yd frontal beam.
when knows(198013) and ready(198013) and victim and in_combat and target_distance <= 15 and self_power >= 30 -> cast 198013 victim
# 5. Blade Dance (188499, 35 fury; Death Sweep 210152 in Metamorphosis) on cooldown from level 15;
#    before level 15 only when the victim has 2+ enemies within 8 yd (itself included).
when knows(188499) and ready(188499) and victim and in_combat and target_distance <= 8 and self_power >= 35 and self_level >= 15 -> cast 188499
when knows(188499) and ready(188499) and victim and in_combat and target_distance <= 8 and self_power >= 35 and target_enemies_within(8) >= 2 -> cast 188499
# 6. Immolation Aura (258920) on cooldown: an 8 yd aura around the bot that also builds fury.
when knows(258920) and ready(258920) and victim and in_combat and target_distance <= 8 -> cast 258920
# 7. Metamorphosis (191427) when Eye Beam and Blade Dance are both on cooldown: a leap onto the victim.
when knows(191427) and ready(191427) and victim and in_combat and target_distance <= 30 and cd_remaining(198013) > 0 and cd_remaining(188499) > 0 -> cast_at 191427 at victim
# 8. Chaos Strike (162794, 40 fury; Annihilation 201427 in Metamorphosis) whenever fury allows; the
#    base Chaos Strike (344862) is the same rule before the Havoc override is granted (level 10).
when knows(162794) and ready(162794) and victim and in_combat and target_distance <= 5 and self_power >= 40 -> cast 162794 victim
when knows(344862) and not knows(162794) and ready(344862) and victim and in_combat and target_distance <= 5 and self_power >= 40 -> cast 344862 victim
# 9. Felblade (232893) to generate fury.
when knows(232893) and ready(232893) and victim and in_combat and target_distance <= 15 -> cast 232893 victim
# Demon's Bite (344859): the fury builder below Felblade - fury does not regenerate in combat, and
#    Felblade alone cannot keep the spenders fed. The rule casts the button spell 344859, which
#    triggers the Havoc damage spell 162243; a direct 162243 cast is accepted and deals no damage.
#    Once the bot has Demon Blades (203555, a Havoc specialization spell) the core refuses 162243
#    SPELL_FAILED_CASTER_AURASTATE (SpellAuraRestrictions ExcludeCasterAuraSpell=203555): Demon
#    Blades replaces the button with a melee-swing proc (203796, damage and fury), so the builders
#    are then auto-attacks, Felblade and Immolation Aura.
when knows(344859) and not has_aura(203555) and ready(344859) and victim and in_combat and target_distance <= 5 -> cast 344859 victim
# 10. Throw Glaive (185123, 25 fury) only to pull from range: the victim out of melee reach.
when knows(185123) and ready(185123) and victim and in_combat and target_distance > 5 and target_distance <= 30 and self_power >= 25 -> cast 185123 victim
