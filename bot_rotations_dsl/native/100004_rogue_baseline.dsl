strategy native
spec 100004
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_rogue.dsl

# step 0: 1766 Kick
when knows(1766) and self_level >= 6 and ready(1766) and victim and in_combat and interruptible_caster -> cast 1766 victim
# step 1: 185311 Crimson Vial
when knows(185311) and self_level >= 8 and ready(185311) and in_combat and self_hp_pct <= 50 -> cast 185311 self
# step 2: 8676 Ambush - only from Stealth, the opener
when knows(8676) and self_level >= 7 and ready(8676) and victim and has_aura(1784) -> cast 8676 victim
# step 3: 315496 Slice and Dice - a finisher: spend 3+ combo points on it while the target is worth it
when knows(315496) and self_level >= 9 and ready(315496) and victim and in_combat and not own_aura_up(315496) and power(4) >= 3 and (victim_hp * 100) / victim_max_hp >= 40 -> cast 315496
# step 4: 196819 Eviscerate - at full combo points, or 2+ when the target is nearly dead
when knows(196819) and self_level >= 2 and ready(196819) and victim and in_combat and (power(4) >= max_power(4) or (power(4) >= 2 and (victim_hp * 100) / victim_max_hp <= 25)) -> cast 196819 victim
# step 5: 1752 Sinister Strike - the combo point builder
when knows(1752) and self_level >= 1 and ready(1752) and victim and in_combat and power(4) < max_power(4) -> cast 1752 victim
