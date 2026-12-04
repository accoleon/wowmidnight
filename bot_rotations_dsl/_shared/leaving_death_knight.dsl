# Leaving kit: Death Knight (roadmap item 813), spliced into every Death Knight spec row after
# `_shared/recovery.dsl`. `leaving` holds while the grab_and_go target block lets the bot walk away
# from what is still on it (after the grab, or a break-off from an attacker too strong to fight);
# `retreating` while the questing pack retreat walks it away from 2+ attackers.
# Either way: cut the damage taken when hurt, crowd-control what is in reach, drop combat when
# outnumbered or hurt, speed up, and cast nothing else (the last rule) - a damage spell would stop
# the walk and keep the fight going.
when (leaving or retreating) and in_combat and self_hp_pct < 50 and knows(48792) and ready(48792) -> cast 48792 self
when (leaving or retreating) and in_combat and knows(108194) and ready(108194) -> cast 108194 attacker
when (leaving or retreating) and in_combat and knows(45524) and ready(45524) -> cast 45524 attacker
when (leaving or retreating) and in_combat and knows(212552) and ready(212552) -> cast 212552 self
when (leaving or retreating) and in_combat and not has_aura(48265) and knows(48265) and ready(48265) -> cast 48265 self
when (leaving or retreating) and in_combat -> noop
