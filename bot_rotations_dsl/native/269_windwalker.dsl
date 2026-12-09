strategy native
spec 269
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/leaving_monk.dsl

# step 0: 116705 Spear Hand Strike
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role == tank` is the same test the deleted switch used.
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(116705) and self_level >= 18 and ready(116705) and victim and in_combat and interruptible_caster -> cast 116705 victim
# An encounter's walking add (it walks to where it must not arrive): slowed, rooted or stunned before the damage.
when knows(116095) and ready(116095) and in_combat and victim and victim_walking_add and not target_aura(116095) -> cast 116095 victim
# step 1: 115203 Fortifying Brew
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(115203) and self_level >= 28 and ready(115203) and in_combat and self_deadly and not has_aura(115203) -> cast 115203 self
when knows(115203) and self_level >= 28 and ready(115203) and in_combat and self_hp_pct <= 35 -> cast 115203 self
# Item 855: plain priority from the patch-12.1.5 Windwalker priority (Method, Maxroll, Icy Veins).
# Crackling Jade Lightning is not a rotation rule. No repeat-cast gate: Mastery: Combo Strikes
# (115636) is a dummy aura with no spell script here, and Tiger Palm is the only chi generator.
# A talent rule is skipped by `knows(id)` unless the bot bought it. Chi is power(12) (DB2
# SpellPower costs: Blackout Kick 3, Rising Sun Kick 2, Fists of Fury 3, Spinning Crane Kick 2,
# Strike of the Windlord 2); Tiger Palm costs 50 energy and gives 2 chi.
# Touch of Death
when knows(322109) and ready(322109) and in_combat -> cast 322109
# Strike of the Windlord
when knows(392983) and ready(392983) and in_combat and power(12) >= 2 -> cast 392983
# Rising Sun Kick
when knows(107428) and ready(107428) and in_combat and power(12) >= 2 -> cast 107428
# Fists of Fury
when knows(113656) and ready(113656) and in_combat and power(12) >= 3 -> cast 113656
# Whirling Dragon Punch
when knows(152175) and ready(152175) and in_combat -> cast 152175
# Blackout Kick
when knows(100784) and ready(100784) and in_combat and power(12) >= 3 -> cast 100784
# Spinning Crane Kick: 3+ enemies within 8 yd only
when knows(101546) and ready(101546) and in_combat and enemies_within(8) >= 3 and power(12) >= 2 -> cast 101546
# Tiger Palm
when knows(100780) and ready(100780) and in_combat -> cast 100780
