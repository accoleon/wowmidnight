strategy native
spec 254
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/leaving_hunter.dsl

# step 0: 147362 Counter Shot
when knows(147362) and self_level >= 18 and ready(147362) and victim and in_combat and interruptible_caster -> cast 147362 victim
# An encounter's walking add (it walks to where it must not arrive): slowed, rooted or stunned before the damage.
when knows(5116) and ready(5116) and in_combat and victim and victim_walking_add and not victim_slowed and not target_aura(5116) -> cast 5116 victim
# step 1: 109304 Exhilaration
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(109304) and self_level >= 10 and ready(109304) and in_combat and self_deadly and not has_aura(109304) -> cast 109304 self
when knows(109304) and self_level >= 10 and ready(109304) and in_combat and self_hp_pct <= 45 -> cast 109304 self
# step 2: 288613 Trueshot
when knows(288613) and self_level >= 10 and ready(288613) and in_combat and not own_aura_up(288613) and not weapon_imbued(288613) and not poison_class_up(288613) and not heal_not_needed(288613) and not dot_still_running(288613) -> cast 288613
# the Moonlight Chakram override 1264949 while its aura 1264946 is up (Trueshot or Takedown); the Trueshot rule above never matches while 288613 is up.
when knows(1264949) and ready(1264949) and in_combat and own_aura_up(1264946) -> cast 1264949
# step 3: 260243 Volley
when knows(260243) and self_level >= 10 and ready(260243) and in_combat and not own_aura_up(260243) and not weapon_imbued(260243) and not poison_class_up(260243) and not heal_not_needed(260243) and not dot_still_running(260243) -> cast 260243
# step 4: 212431 Explosive Shot
when knows(212431) and self_level >= 10 and ready(212431) and in_combat and not own_aura_up(212431) and not weapon_imbued(212431) and not poison_class_up(212431) and not heal_not_needed(212431) and not dot_still_running(212431) -> cast 212431
# step 5: 257620 Multi-Shot, on three or more enemies around the victim (Trick Shots); on fewer the single-target shots below deal more
when knows(257620) and target_enemies_within(10) >= 3 and self_level >= 10 and ready(257620) and in_combat and not own_aura_up(257620) and not weapon_imbued(257620) and not poison_class_up(257620) and not heal_not_needed(257620) and not dot_still_running(257620) -> cast 257620
# step 6: 53351 Kill Shot
when knows(53351) and self_level >= 42 and ready(53351) and in_combat and not own_aura_up(53351) and not weapon_imbued(53351) and not poison_class_up(53351) and not heal_not_needed(53351) and not dot_still_running(53351) -> cast 53351
# step 7: 257044 Rapid Fire
when knows(257044) and self_level >= 10 and ready(257044) and in_combat and not own_aura_up(257044) and not weapon_imbued(257044) and not poison_class_up(257044) and not heal_not_needed(257044) and not dot_still_running(257044) -> cast 257044
# step 8: 19434 Aimed Shot
when knows(19434) and self_level >= 10 and ready(19434) and in_combat and not own_aura_up(19434) and not weapon_imbued(19434) and not poison_class_up(19434) and not heal_not_needed(19434) and not dot_still_running(19434) -> cast 19434
# step 9: 2643 Multi-Shot, on three or more enemies around the victim (Trick Shots); on fewer the single-target shots below deal more
when knows(2643) and target_enemies_within(10) >= 3 and self_level >= 23 and ready(2643) and in_combat and not own_aura_up(2643) and not weapon_imbued(2643) and not poison_class_up(2643) and not heal_not_needed(2643) and not dot_still_running(2643) -> cast 2643
# step 10: 185358 Arcane Shot
when knows(185358) and self_level >= 10 and ready(185358) and in_combat and not own_aura_up(185358) and not weapon_imbued(185358) and not poison_class_up(185358) and not heal_not_needed(185358) and not dot_still_running(185358) -> cast 185358
# step 11: 56641 Steady Shot
when knows(56641) and self_level >= 10 and ready(56641) and in_combat and not own_aura_up(56641) and not weapon_imbued(56641) and not poison_class_up(56641) and not heal_not_needed(56641) and not dot_still_running(56641) -> cast 56641
