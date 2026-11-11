# Leaving kit: Druid (roadmap item 813), spliced into every Druid spec row after
# `_shared/recovery.dsl`. `leaving` holds while the grab_and_go target block lets the bot walk away
# from what is still on it (after the grab, or a break-off from an attacker too strong to fight):
# crowd-control what is in reach, drop combat when outnumbered or hurt, speed up, and cast nothing
# else (the last rule) - a damage spell would stop the walk and keep the fight going.
when leaving and in_combat and attackers == 1 and knows(339) and ready(339) -> cast 339 attacker
when leaving and in_combat and knows(1850) and ready(1850) -> cast 1850 self
when leaving and in_combat -> noop
