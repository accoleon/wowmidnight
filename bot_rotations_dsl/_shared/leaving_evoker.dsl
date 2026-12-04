# Leaving kit: Evoker (roadmap item 813), spliced into every Evoker spec row after
# `_shared/recovery.dsl`. `leaving` holds while the grab_and_go target block lets the bot walk away
# from what is still on it (after the grab, or a break-off from an attacker too strong to fight);
# `retreating` while the questing pack retreat walks it away from 2+ attackers.
# Either way: cut the damage taken when hurt, crowd-control what is in reach, drop combat when
# outnumbered or hurt, speed up, and cast nothing else (the last rule) - a damage spell would stop
# the walk and keep the fight going.
when (leaving or retreating) and in_combat and self_hp_pct < 60 and knows(363916) and ready(363916) -> cast 363916 self
when (leaving or retreating) and in_combat and enemies_within(8) >= 1 and knows(368970) and ready(368970) -> cast 368970 self
when (leaving or retreating) and in_combat and enemies_within(10) >= 1 and knows(357214) and ready(357214) -> cast 357214 self
when (leaving or retreating) and in_combat and knows(358385) and ready(358385) -> cast 358385 attacker
when (leaving or retreating) and in_combat and knows(358267) and ready(358267) -> cast 358267 self
when (leaving or retreating) and in_combat -> noop
