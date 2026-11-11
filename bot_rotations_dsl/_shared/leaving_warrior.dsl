# Leaving kit: Warrior (roadmap item 813), spliced into every Warrior spec row after
# `_shared/recovery.dsl`. `leaving` holds while the grab_and_go target block lets the bot walk away
# from what is still on it (after the grab, or a break-off from an attacker too strong to fight):
# crowd-control what is in reach, drop combat when outnumbered or hurt, speed up, and cast nothing
# else (the last rule) - a damage spell would stop the walk and keep the fight going.
when leaving and in_combat and (attackers >= 2 or self_hp_pct < 50) and enemies_within(8) >= 1 and knows(5246) and ready(5246) -> cast 5246 attacker
when leaving and in_combat and enemies_within(12) >= 1 and knows(12323) and ready(12323) -> cast 12323 self
when leaving and in_combat and enemies_within(5) >= 1 and knows(1715) and ready(1715) -> cast 1715 attacker
when leaving and in_combat -> noop
