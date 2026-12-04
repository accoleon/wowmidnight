# Leaving kit: Warrior (roadmap item 813), spliced into every Warrior spec row after
# `_shared/recovery.dsl`. `leaving` holds while the grab_and_go target block lets the bot walk away
# from what is still on it (after the grab, or a break-off from an attacker too strong to fight);
# `retreating` while the questing pack retreat walks it away from 2+ attackers.
# Either way: cut the damage taken when hurt, crowd-control what is in reach, drop combat when
# outnumbered or hurt, speed up, and cast nothing else (the last rule) - a damage spell would stop
# the walk and keep the fight going.
when (leaving or retreating) and in_combat and self_hp_pct < 50 and knows(118038) and ready(118038) -> cast 118038 self
when (leaving or retreating) and in_combat and self_hp_pct < 50 and knows(184364) and ready(184364) -> cast 184364 self
when (leaving or retreating) and in_combat and self_hp_pct < 40 and knows(871) and ready(871) -> cast 871 self
when (leaving or retreating) and in_combat and (attackers >= 2 or self_hp_pct < 50) and enemies_within(8) >= 1 and knows(5246) and ready(5246) -> cast 5246 attacker
when (leaving or retreating) and in_combat and enemies_within(12) >= 1 and knows(12323) and ready(12323) -> cast 12323 self
when (leaving or retreating) and in_combat and enemies_within(5) >= 1 and knows(1715) and ready(1715) -> cast 1715 attacker
when (leaving or retreating) and in_combat -> noop
