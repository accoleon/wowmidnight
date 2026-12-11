strategy native
spec 100006
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_death_knight.dsl
# Death Strike 49998: the Death Knight's self-heal (25% of the damage taken in the last 5 s) on any spec,
# when hurt and the Runic Power is there.
when in_combat and victim and knows(49998) and self_hp_pct <= 60 and ready(49998) and affordable(49998) -> cast 49998 victim

# step 0: 49576 Death Grip
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role == tank` is the same test the deleted switch used.
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(49576) and self_level >= 5 and ready(49576) and in_combat and not own_aura_up(49576) and not weapon_imbued(49576) and not poison_class_up(49576) and not heal_not_needed(49576) and not dot_still_running(49576) -> cast 49576
# step 1: 316239 Rune Strike
when knows(316239) and self_level >= 1 and ready(316239) and in_combat and not own_aura_up(316239) and not weapon_imbued(316239) and not poison_class_up(316239) and not heal_not_needed(316239) and not dot_still_running(316239) -> cast 316239
# step 2: 43265 Death and Decay
when knows(43265) and self_level >= 3 and ready(43265) and in_combat and not own_aura_up(43265) and not weapon_imbued(43265) and not poison_class_up(43265) and not heal_not_needed(43265) and not dot_still_running(43265) -> cast 43265
# step 3: 47541 Death Coil
when knows(47541) and self_level >= 2 and ready(47541) and in_combat and not own_aura_up(47541) and not weapon_imbued(47541) and not poison_class_up(47541) and not heal_not_needed(47541) and not dot_still_running(47541) -> cast 47541
