# Leaving kit: Warlock (roadmap item 813), spliced into every Warlock spec row after
# `_shared/recovery.dsl`. `leaving` holds while the grab_and_go target block lets the bot walk away
# from what is still on it (after the grab, or a break-off from an attacker too strong to fight);
# `retreating` while the questing pack retreat walks it away from 2+ attackers.
# Either way: cut the damage taken when hurt, crowd-control what is in reach, drop combat when
# outnumbered or hurt, speed up, and cast nothing else (the last rule) - a damage spell would stop
# the walk and keep the fight going.
when (leaving or retreating) and in_combat and self_hp_pct < 50 and knows(104773) and ready(104773) -> cast 104773 self
when (leaving or retreating) and in_combat and (attackers >= 2 or self_hp_pct < 50) and enemies_within(10) >= 1 and knows(5484) and ready(5484) -> cast 5484 self
when (leaving or retreating) and in_combat and attackers == 1 and knows(5782) and ready(5782) -> cast 5782 attacker
when (leaving or retreating) and in_combat -> noop
