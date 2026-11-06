strategy voidspark
spec 0
comment Voidspark tank rotation (warrior Protection): panic block, peel chain, mitigation, out-of-melee engages
hold_tank_swing 0
wait_for_attack_ms 0
out_of_melee_rotation 1

# The strategy's "any" row: its policy, and no rotation. Resolution walks `(voidspark, <spec>)` →
# `(voidspark, 0)` → the manager's own fallback, and a row with zero rules contributes the policy
# but never an empty rotation, so a spec this strategy does not cover still plays (from the fallback
# rotation) instead of a bot that casts nothing. Values are the live `bot_strategy` row verbatim.
