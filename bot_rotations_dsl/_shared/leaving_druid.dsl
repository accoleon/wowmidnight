# Leaving kit: Druid (roadmap item 813), spliced into every Druid spec row after
# `_shared/recovery.dsl`. `leaving` holds while the grab_and_go target block lets the bot walk away
# from what is still on it (after the grab, or a break-off from an attacker too strong to fight);
# `retreating` while the questing pack retreat walks it away from 2+ attackers.
# Either way: cut the damage taken when hurt, crowd-control what is in reach, drop combat when
# outnumbered or hurt, speed up, and cast nothing else (the last rule) - a damage spell would stop
# the walk and keep the fight going.
when (leaving or retreating) and in_combat and self_hp_pct < 70 and knows(22812) and ready(22812) -> cast 22812 self
when (leaving or retreating) and in_combat and attackers == 1 and knows(339) and ready(339) -> cast 339 attacker
when (leaving or retreating) and in_combat and knows(1850) and ready(1850) -> cast 1850 self
when (leaving or retreating) and in_combat -> noop
