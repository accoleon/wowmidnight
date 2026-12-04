# Leaving kit: Priest (roadmap item 813), spliced into every Priest spec row after
# `_shared/recovery.dsl`. `leaving` holds while the grab_and_go target block lets the bot walk away
# from what is still on it (after the grab, or a break-off from an attacker too strong to fight);
# `retreating` while the questing pack retreat walks it away from 2+ attackers.
# Either way: cut the damage taken when hurt, crowd-control what is in reach, drop combat when
# outnumbered or hurt, speed up, and cast nothing else (the last rule) - a damage spell would stop
# the walk and keep the fight going.
when (leaving or retreating) and in_combat and self_hp_pct < 50 and knows(19236) and ready(19236) -> cast 19236 self
when (leaving or retreating) and in_combat and not has_aura(17) and knows(17) and ready(17) -> cast 17 self
when (leaving or retreating) and in_combat and (attackers >= 2 or self_hp_pct < 50) and enemies_within(8) >= 1 and knows(8122) and ready(8122) -> cast 8122 self
when (leaving or retreating) and in_combat and knows(586) and ready(586) -> cast 586 self
when (leaving or retreating) and in_combat and not has_aura(121557) and knows(121536) and ready(121536) -> cast 121536 self
when (leaving or retreating) and in_combat -> noop
