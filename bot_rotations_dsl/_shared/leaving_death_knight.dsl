# Leaving kit: Death Knight (roadmap item 813), spliced into every Death Knight spec row after
# `_shared/recovery.dsl`. `leaving` holds while the grab_and_go target block lets the bot walk away
# from what is still on it (after the grab, or a break-off from an attacker too strong to fight):
# crowd-control what is in reach, drop combat when outnumbered or hurt, speed up, and cast nothing
# else (the last rule) - a damage spell would stop the walk and keep the fight going.
when leaving and in_combat and knows(108194) and ready(108194) -> cast 108194 attacker
when leaving and in_combat and knows(45524) and ready(45524) -> cast 45524 attacker
when leaving and in_combat and knows(212552) and ready(212552) -> cast 212552 self
when leaving and in_combat -> noop
