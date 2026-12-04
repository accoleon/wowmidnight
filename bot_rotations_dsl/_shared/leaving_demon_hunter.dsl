# Leaving kit: Demon Hunter (roadmap item 813), spliced into every Demon Hunter spec row after
# `_shared/recovery.dsl`. `leaving` holds while the grab_and_go target block lets the bot walk away
# from what is still on it (after the grab, or a break-off from an attacker too strong to fight);
# `retreating` while the questing pack retreat walks it away from 2+ attackers.
# Either way: cut the damage taken when hurt, crowd-control what is in reach, drop combat when
# outnumbered or hurt, speed up, and cast nothing else (the last rule) - a damage spell would stop
# the walk and keep the fight going.
when (leaving or retreating) and in_combat and self_hp_pct < 60 and knows(198589) and ready(198589) -> cast 198589 self
when (leaving or retreating) and in_combat and (attackers >= 2 or self_hp_pct < 50) and enemies_within(8) >= 1 and knows(179057) and ready(179057) -> cast 179057 self
when (leaving or retreating) and in_combat and attackers == 1 and knows(217832) and ready(217832) -> cast 217832 attacker
when (leaving or retreating) and in_combat -> noop
