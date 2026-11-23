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
when not in_combat and self_hp_pct < 80 -> rest ready
when not in_combat and (self_mana_pct < 60 or drinking) -> rest ready
# A pull is one creature, or one with at most one neighbour (`pack`: hostile creatures within
# Bot.Target.PackRadius of it), taken out of combat: a lone mob at the edge first, wherever the bot
# would otherwise open on a pack. Item 811: a ranged posture stands and pulls what it can open on from
# where it stands (its stand-off, in sight); `in_range` is empty for melee, which walks in.
when any(in_range, pack <= 1) -> engage edge(in_range, pack <= 1)
# What stands in the way - in its aggro reach of the bot, or on the approach line.
when not in_combat and any(in_the_way, pack <= 1) -> engage edge(in_the_way, pack <= 1)
# The step's own objectives.
when not in_combat and any(objectives, pack <= 1) -> engage edge(objectives, pack <= 1)
# Only packs left: rested to full first, then from the edge of the pack, so a camp is peeled from
# the outside.
when not in_combat and self_hp_pct < 95 -> rest 95
when any(in_range, true) -> engage edge(in_range, true)
when not in_combat and any(in_the_way, true) -> engage edge(in_the_way, true)
when not in_combat and any(objectives, true) -> engage edge(objectives, true)
