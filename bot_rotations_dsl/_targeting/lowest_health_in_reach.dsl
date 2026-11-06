# Target block (roadmap item 810): the objective area's default - clear it from the outside in, one
# fight at a time. Rules only, first match wins; `engage` picks the victim, `rest` holds the bot
# still, and a block that matches nothing yields to the guide step (walk, wait, interact).
#
# Whatever is on the bot comes first: the attacker closest to dying among those in reach (the
# fewest swings to take one attacker off the bot), else the nearest.
when any(attackers, true) -> engage lowest_hp(attackers, distance <= reach + 5)
when any(attackers, true) -> engage nearest(attackers, true)
# Then the party's fight.
when any(party_fights, true) -> engage nearest(party_fights, true)
# Out of the fight and hurt: rest before the next pull (Recuperate is the rotation's recovery rule).
when not in_combat and self_hp_pct < 80 -> rest 80
when not in_combat and eating -> rest 95
when not in_combat and (self_mana_pct < 60 or drinking) -> rest mana 95
# Item 811: a ranged posture stands and pulls - whatever it can open on from where it stands
# (its stand-off, in sight) is taken from the edge of its pack before it takes a step; only when
# nothing is in range does it walk on. `in_range` is empty for melee, which walks in.
when any(in_range, true) -> engage edge(in_range, true)
# What stands in the way - in its aggro reach of the bot, or on the approach line - from the edge of
# its pack, so a camp is peeled from the outside.
when any(in_the_way, true) -> engage edge(in_the_way, true)
# The step's own objectives, from the edge of their pack.
when any(objectives, true) -> engage edge(objectives, true)
