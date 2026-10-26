# Target block (roadmap item 810): travelling - start no fight on the way. Something that aggroes is
# outrun (mounted, or leashed) and only fought once it has caught the bot: still in melee after
# `Bot.Target.CaughtMs`, or the bot is dazed, rooted or slowed below its pace. A fight the bot opened
# itself (a quest mob beside the road, below) is caught by definition.
when caught -> engage lowest_hp(attackers, distance <= reach + 5)
when caught -> engage nearest(attackers, true)
when any(party_fights, true) -> engage nearest(party_fights, true)
# A quest mob right beside the road is taken on the way (Zygor's sticky kills, and the step's own
# objectives once they are this close) - and kept once the fight is on; a hurt bot rests first.
when not in_combat and self_hp_pct < 80 and any(objectives, distance <= 30) -> rest 80
when not in_combat and eating and any(objectives, distance <= 30) -> rest 95
when not in_combat and (self_mana_pct < 60 or drinking) and any(objectives, distance <= 30) -> rest mana 95
when any(objectives, distance <= 30) -> engage nearest(objectives, distance <= 30)
