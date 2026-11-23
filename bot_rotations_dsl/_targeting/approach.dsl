# Target block: approach - the way in to a step's action point among hostile creatures (a click, a use,
# a cast, boarding a vehicle). The target layer's lane planner (`BotTargetMgr`) walks the lane, makes
# its pullable creatures - those whose aggro reach covers the lane, standing alone - the `in_the_way`
# set, and raises `approach_hold` while a creature the bot must not fight (an elite while solo, a pack,
# one above its level) covers the lane ahead. Nothing outside the lane is pulled.
#
# Whatever is on the bot comes first: the attacker closest to dying in reach, else the nearest.
when any(attackers, true) -> engage lowest_hp(attackers, distance <= reach + 5)
when any(attackers, true) -> engage nearest(attackers, true)
when any(party_fights, true) -> engage nearest(party_fights, true)
# Out of the fight and hurt: rest to full before the next pull.
when not in_combat and self_hp_pct < 95 -> rest 95
when not in_combat and (self_mana_pct < 60 or drinking) -> rest ready
# Held: stand outside the reach until the creature moves off the lane.
when approach_hold -> noop
# The lane's blockers, one at a time from the edge, only out of combat and rested.
when not in_combat and any(in_the_way, true) -> engage edge(in_the_way, true)
