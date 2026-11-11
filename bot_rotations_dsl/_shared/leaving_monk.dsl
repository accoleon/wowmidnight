# Leaving kit: Monk (roadmap item 813), spliced into every Monk spec row after
# `_shared/recovery.dsl`. `leaving` holds while the grab_and_go target block lets the bot walk away
# from what is still on it (after the grab, or a break-off from an attacker too strong to fight):
# crowd-control what is in reach, drop combat when outnumbered or hurt, speed up, and cast nothing
# else (the last rule) - a damage spell would stop the walk and keep the fight going.
when leaving and in_combat and (attackers >= 2 or self_hp_pct < 50) and enemies_within(6) >= 1 and knows(119381) and ready(119381) -> cast 119381 self
when leaving and in_combat and attackers == 1 and knows(115078) and ready(115078) -> cast 115078 attacker
when leaving and in_combat and knows(109132) and ready(109132) -> cast 109132 self
when leaving and in_combat -> noop
