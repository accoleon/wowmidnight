strategy native
spec 100008
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/trinkets.dsl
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

# step 0: 319836 Fire Blast
when knows(319836) and self_level >= 2 and ready(319836) and in_combat and not own_aura_up(319836) and not weapon_imbued(319836) and not poison_class_up(319836) and not heal_not_needed(319836) and not dot_still_running(319836) -> cast 319836
# step 1: 1459 Arcane Intellect
when knows(1459) and self_level >= 8 and ready(1459) and any(party_members, hp_pct > 0 and distance <= 40 and not has_aura(1459)) -> cast 1459 self
# step 2: 116 Frostbolt
when knows(116) and self_level >= 1 and ready(116) and in_combat and not own_aura_up(116) and not weapon_imbued(116) and not poison_class_up(116) and not heal_not_needed(116) and not dot_still_running(116) -> cast 116
# step 3: 1449 Arcane Explosion - only with an enemy inside its 10-yard radius (SpellEffect 281175, SpellRadius 13)
when knows(1449) and self_level >= 6 and ready(1449) and in_combat and enemies_within(10) >= 1 and not own_aura_up(1449) and not weapon_imbued(1449) and not poison_class_up(1449) and not heal_not_needed(1449) and not dot_still_running(1449) -> cast 1449
