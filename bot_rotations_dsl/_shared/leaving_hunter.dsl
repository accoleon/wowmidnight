# Leaving kit: Hunter (roadmap item 813), spliced into every Hunter spec row after
# `_shared/recovery.dsl`. `leaving` holds while the grab_and_go target block lets the bot walk away
# from what is still on it (after the grab, or a break-off from an attacker too strong to fight);
# `retreating` while the questing pack retreat walks it away from 2+ attackers.
# Either way: cut the damage taken when hurt, crowd-control what is in reach, drop combat when
# outnumbered or hurt, speed up, and cast nothing else (the last rule) - a damage spell would stop
# the walk and keep the fight going.
# Disengage leaps backward from the facing; the pack retreat runs facing away from the pack, so it is a leaving-only rule.
when (leaving or retreating) and in_combat and self_hp_pct < 50 and knows(109304) and ready(109304) -> cast 109304 self
when (leaving or retreating) and in_combat and (attackers >= 2 or self_hp_pct < 50) and knows(5384) and ready(5384) -> cast 5384 self
when (leaving or retreating) and in_combat and knows(5116) and ready(5116) -> cast 5116 attacker
when leaving and in_combat and enemies_within(5) >= 1 and knows(781) and ready(781) -> cast 781 self
when (leaving or retreating) and in_combat and knows(186257) and ready(186257) -> cast 186257 self
when (leaving or retreating) and in_combat -> noop
