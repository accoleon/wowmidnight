# Leaving kit: Paladin (roadmap item 813), spliced into every Paladin spec row after
# `_shared/recovery.dsl`. `leaving` holds while the grab_and_go target block lets the bot walk away
# from what is still on it (after the grab, or a break-off from an attacker too strong to fight);
# `retreating` while the questing pack retreat walks it away from 2+ attackers.
# Either way: cut the damage taken when hurt, crowd-control what is in reach, drop combat when
# outnumbered or hurt, speed up, and cast nothing else (the last rule) - a damage spell would stop
# the walk and keep the fight going.
when (leaving or retreating) and in_combat and enemies_within(10) >= 1 and knows(853) and ready(853) -> cast 853 attacker
when (leaving or retreating) and in_combat and (attackers >= 2 or self_hp_pct < 50) and knows(642) and ready(642) -> cast 642 self
when (leaving or retreating) and in_combat and knows(190784) and ready(190784) -> cast 190784 self
when (leaving or retreating) and in_combat -> noop
