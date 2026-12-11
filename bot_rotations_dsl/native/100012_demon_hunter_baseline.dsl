strategy native
spec 100012
comment Demon Hunter before a specialization (levels 8-9): Chaos Strike on the victim whenever fury allows
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.
#
# A Demon Hunter starts at level 8 with two combat attacks: Chaos Strike (344862, 40 fury; the
# engine casts Annihilation 201427 in its place while Metamorphosis applies) and Demon's Bite
# (344859), the fury builder (fury does not regenerate in combat, PowerType 17 RegenCombat 0).
# The spender waits on its cost, so it is never refused NO_POWER; the builder fills the gap.
# Every rule is gated on `knows(id)`: the core grants the spells by level, the rotation never does.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_demon_hunter.dsl

when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
# Chaos Strike: melee, 40 fury.
when knows(344862) and ready(344862) and victim and in_combat and target_distance <= 5 and self_power >= 40 -> cast 344862 victim
# Demon's Bite: melee, builds the fury Chaos Strike spends.
when knows(344859) and ready(344859) and victim and in_combat and target_distance <= 5 -> cast 344859 victim
