strategy native
spec 0
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
peel_taunt 1
out_of_melee_ladder 0

# The strategy's "any" row: its policy, and no ladder. Resolution walks `(native, <spec>)` ->
# `(native, 0)` -> refuse, and a row with zero rules contributes the policy but never an empty
# ladder, so a spec this strategy does not cover is unaffected by it. Values are the live
# `bot_strategy` row verbatim; imported 2026-09-30 by `emit_native_dsl.py --write-dsl`.
