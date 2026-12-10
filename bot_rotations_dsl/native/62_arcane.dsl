strategy native
spec 62
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.
#
# Item 1143: the Midnight Arcane priority (SimulationCraft midnight mage_arcane.simc, Sunfury list) at the spells a
# level-22 Arcane Mage knows. Arcane Charges are power 16 (maximum 4); Arcane Blast builds one a cast, Arcane Barrage
# spends them all at the maximum (each charge adds the Arcane Charge 36032 damage stack). Arcane Missiles only on
# Clearcasting 263725 (79684: 12% from Arcane Blast, Arcane Barrage, Arcane Explosion, Arcane Missiles, Touch of the
# Magi). Touch of the Magi (grants 4 charges) right after a Barrage at zero charges; Arcane Orb below 3 charges;
# Arcane Explosion only with 3+ enemies inside its 10 yards and charges to build; Evocation below 10% mana; a Barrage
# at any charge count when mana runs under 15% or Arcane Blast is not castable (moving, out of mana).

# The raid haste spell at a raid boss (at least 80 M maximum health; raid finder trash and adds stay under 50 M), while the
# bot carries no exhaustion aura: Sated 57724, Exhaustion 57723, Temporal Displacement 80354, Exhaustion 390435,
# Fatigued 264689, Insanity 95809.
when knows(80353) and ready(80353) and in_combat and victim and victim_max_hp >= 80000000 and not (has_aura(57724) or has_aura(57723) or has_aura(80354) or has_aura(390435) or has_aura(264689) or has_aura(95809)) -> cast 80353

include _shared/recovery.dsl
include _shared/leaving_mage.dsl
#
# Conjured items (roadmap item 668, 471 Phase 4a): inside a rest, with no food or drink in the bags,
# conjure some - 190336 casts 116136 solo (Conjured Mana Pudding 80610, food and drink at once) and
# the recovery rules above then use it. Only inside a rest (user 2026-10-27): the rest holds the bot
# still for the 3 s cast.
when not in_combat and not is_moving and resting and enemies_within(15) == 0 and (carries(food) == 0 or carries(drink) == 0) and knows(190336) and ready(190336) -> cast 190336 self
#
# Party table (roadmap item 869, 471 Phase 4b): at an LFG run's first gather, before the first pull,
# place the Refreshment Table - in a group 190336 casts 167145 (GO 233282, 50 charges, party only),
# and the dungeon manager has each member take its Conjured Mana Bun 113509 from it. `first_gather`
# turns false once this bot has placed its object for the run, so the table goes down once per run.
when first_gather and not in_combat and not is_moving and enemies_within(15) == 0 and knows(190336) and ready(190336) -> cast 190336 self

# step 0: 2139 Counterspell
when knows(2139) and self_level >= 7 and ready(2139) and victim and in_combat and interruptible_caster -> cast 2139 victim
# An encounter's walking add (it walks to where it must not arrive): slowed, rooted or stunned before the damage.
when knows(31589) and ready(31589) and in_combat and victim and victim_walking_add and not victim_slowed and not target_aura(31589) -> cast 31589 victim
# step 1: 45438 Ice Block
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(45438) and self_level >= 10 and ready(45438) and in_combat and self_deadly and not has_aura(45438) -> cast 45438 self
when knows(45438) and self_level >= 10 and ready(45438) and in_combat and self_hp_pct <= 25 -> cast 45438 self
# step 2: 1459 Arcane Intellect
when knows(1459) and self_level >= 8 and ready(1459) and in_combat and not own_aura_up(1459) and not weapon_imbued(1459) and not poison_class_up(1459) and not heal_not_needed(1459) and not dot_still_running(1459) -> cast 1459

# Item 1317: pack rows - Prismatic Barrier, Frost Nova (not with a living group tank) and Arcane Explosion when melee enemies reach the bot.
when knows(235450) and ready(235450) and in_combat and not has_aura(235450) and (melee_attackers_within(8) >= 1 or attackers >= 2 or self_hp_pct <= 80) -> cast 235450 self
when knows(122) and ready(122) and in_combat and not (group_tank and group_tank_hp > 0) and (melee_attackers_within(8) >= 2 or (melee_attackers_within(8) >= 1 and self_hp_pct <= 60)) -> cast 122 self
when knows(1449) and ready(1449) and in_combat and melee_attackers_within(10) >= 3 and self_mana_pct >= 15 -> cast 1449 self

# Cooldowns: Arcane Surge on cooldown; Touch of the Magi at zero charges (it grants 4) inside Arcane Surge 365362 or with
# Arcane Surge more than 30 s away (actions.cooldowns: touch_of_the_magi,if=...&(buff.arcane_surge.up|cooldown.arcane_surge.remains>30)).
when knows(365350) and ready(365350) and in_combat and victim -> cast 365350 victim
when knows(321507) and ready(321507) and in_combat and victim and power(16) == 0 and (has_aura(365362) or not knows(365350) or cd_remaining(365350) > 30000) -> cast 321507 victim
# Sunfury single target (SimulationCraft midnight mage_arcane.simc, actions.sunfury): Arcane Salvo 1242974 (2 stacks per
# Arcane Blast, 1 per Arcane Orb, 4 per Prismatic Bolt, 20 at most) adds 3 percent Arcane Barrage damage per stack, a
# 1 percent per stack chance of Prismatic Bolt, and with Glorious Incandescence one Meteorite per 8 stacks. Arcane Blast
# at 4 Arcane Charges fills until the Salvo is full; Arcane Missiles spends Clearcasting 263725 below 12 stacks.
# Arcane Soul 451038 (after Arcane Surge ends): every Arcane Barrage grants Clearcasting and Arcane Charges and keeps the
# Salvo, so Arcane Barrage is cast for as long as it is up (actions.sunfury: arcane_barrage,if=buff.arcane_soul.up).
when knows(44425) and ready(44425) and in_combat and victim and has_aura(451038) -> cast 44425 victim
when knows(5143) and ready(5143) and in_combat and victim and has_aura(263725) and aura_stacks(1242974) < 12 -> cast 5143 victim
# Prismatic Bolt (the Arcane Blast button while Prismatic Bolt! 1295942 is up: the cast resolves the override).
when knows(30451) and has_aura(1295942) and ready(30451) and in_combat and victim -> cast 30451 victim
# Arcane Barrage at the maximum Arcane Charges with a full Salvo (25 stacks with the Sunfury talents), or with Clearcasting and 12+ stacks; with 9+ stacks when
# Touch of the Magi is ready (the Barrage empties the charges Touch of the Magi refills); with any charge when mana is under
# 15 percent.
when knows(44425) and ready(44425) and in_combat and victim and max_power(16) > 0 and power(16) >= max_power(16) and (aura_stacks(1242974) >= 25 or (has_aura(263725) and aura_stacks(1242974) >= 12)) -> cast 44425 victim
when knows(44425) and ready(44425) and in_combat and victim and power(16) >= 1 and aura_stacks(1242974) > 8 and knows(321507) and ready(321507) -> cast 44425 victim
when knows(44425) and ready(44425) and in_combat and victim and power(16) >= 1 and self_mana_pct < 15 -> cast 44425 victim
# Evocation below 10 percent mana (level 27).
when knows(12051) and ready(12051) and in_combat and self_mana_pct < 10 -> cast 12051 self
# Charge builders ahead of Arcane Blast: Arcane Orb below 3 charges, Arcane Explosion with 3+ enemies within 10 yards.
when knows(153626) and ready(153626) and in_combat and victim and power(16) < 3 -> cast 153626 victim
when knows(1449) and ready(1449) and in_combat and enemies_within(10) >= 3 and power(16) < max_power(16) -> cast 1449 self
# Item 1317: two melee enemies on the bot with mana to spare: Arcane Explosion.
when knows(1449) and ready(1449) and in_combat and melee_attackers_within(10) >= 2 and self_mana_pct >= 40 -> cast 1449 self
# Arcane Blast: the builder and the filler.
when knows(30451) and ready(30451) and in_combat and victim -> cast 30451 victim
# Arcane Blast not castable (moving, out of mana): Arcane Barrage with any charge, else Fire Blast, else Arcane Explosion on an enemy within 10 yards.
when knows(44425) and ready(44425) and in_combat and victim and power(16) >= 1 -> cast 44425 victim
when knows(319836) and ready(319836) and victim and in_combat -> cast 319836 victim
when knows(1449) and ready(1449) and in_combat and enemies_within(10) >= 1 -> cast 1449 self
