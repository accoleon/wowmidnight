strategy native
spec 0
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0
# Roadmap item 810: the target block each situation of the target layer plays (`_targeting/`); a
# spec file may map its own. A strategy without a mapping plays the default strategy's.
target objective_area lowest_health_in_reach
target travelling avoid_unless_caught
target grinding lowest_health_in_reach
target grab_and_go grab_and_go
target approach approach

# The strategy's "any" row: its policy, and no rotation. Resolution walks `(native, <spec>)` ->
# `(native, 0)` -> refuse, and a row with zero rules contributes the policy but never an empty
# rotation, so a spec this strategy does not cover is unaffected by it. This file is
# hand-maintained (there is no importer).
