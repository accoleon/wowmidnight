# Leaving kit: Mage (roadmap item 813), spliced into every Mage spec row after
# `_shared/recovery.dsl`. `leaving` holds while the grab_and_go target block lets the bot walk away
# from what is still on it (after the grab, or a break-off from an attacker too strong to fight):
# crowd-control what is in reach, drop combat when outnumbered or hurt, speed up, and cast nothing
# else (the last rule) - a damage spell would stop the walk and keep the fight going.
when leaving and in_combat and enemies_within(10) >= 1 and knows(122) and ready(122) -> cast 122 self
when leaving and in_combat and enemies_within(8) >= 1 and knows(31661) and ready(31661) -> cast 31661 attacker
when leaving and in_combat and (attackers >= 2 or self_hp_pct < 50) and knows(66) and ready(66) -> cast 66 self
when leaving and in_combat and knows(1953) and ready(1953) -> cast 1953 self
when leaving and in_combat -> noop
