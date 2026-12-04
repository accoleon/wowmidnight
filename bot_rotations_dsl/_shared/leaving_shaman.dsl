# Leaving kit: Shaman (roadmap item 813), spliced into every Shaman spec row after
# `_shared/recovery.dsl`. `leaving` holds while the grab_and_go target block lets the bot walk away
# from what is still on it (after the grab, or a break-off from an attacker too strong to fight);
# `retreating` while the questing pack retreat walks it away from 2+ attackers.
# Either way: cut the damage taken when hurt, crowd-control what is in reach, drop combat when
# outnumbered or hurt, speed up, and cast nothing else (the last rule) - a damage spell would stop
# the walk and keep the fight going.
when (leaving or retreating) and in_combat and self_hp_pct < 60 and knows(108271) and ready(108271) -> cast 108271 self
when (leaving or retreating) and in_combat and knows(2484) and ready(2484) -> cast 2484 self
when (leaving or retreating) and in_combat and knows(196840) and ready(196840) -> cast 196840 attacker
when (leaving or retreating) and in_combat and not has_aura(2645) and knows(2645) and ready(2645) -> cast 2645 self
when (leaving or retreating) and in_combat -> noop
