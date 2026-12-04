# Leaving kit: Rogue (roadmap item 813), spliced into every Rogue spec row after
# `_shared/recovery.dsl`. `leaving` holds while the grab_and_go target block lets the bot walk away
# from what is still on it (after the grab, or a break-off from an attacker too strong to fight);
# `retreating` while the questing pack retreat walks it away from 2+ attackers.
# Either way: cut the damage taken when hurt, crowd-control what is in reach, drop combat when
# outnumbered or hurt, speed up, and cast nothing else (the last rule) - a damage spell would stop
# the walk and keep the fight going.
when (leaving or retreating) and in_combat and (attackers >= 2 or self_hp_pct < 60) and enemies_within(5) >= 1 and knows(5277) and ready(5277) -> cast 5277 self
when (leaving or retreating) and in_combat and attackers == 1 and enemies_within(5) >= 1 and knows(1776) and ready(1776) -> cast 1776 attacker
when (leaving or retreating) and in_combat and (attackers >= 2 or self_hp_pct < 50) and knows(1856) and ready(1856) -> cast 1856 self
when (leaving or retreating) and in_combat and attackers == 1 and knows(2094) and ready(2094) -> cast 2094 attacker
when (leaving or retreating) and in_combat and knows(2983) and ready(2983) -> cast 2983 self
when (leaving or retreating) and in_combat -> noop
