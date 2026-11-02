# Target block (roadmap item 810): like lowest_health_in_reach, but an objective that is on the bot
# is killed before the other attackers - the credit sooner, at the cost of the add that hits hardest
# staying up longer.
when any(attackers, is_objective) -> engage lowest_hp(attackers, is_objective)
when any(attackers, true) -> engage lowest_hp(attackers, distance <= reach + 5)
when any(attackers, true) -> engage nearest(attackers, true)
when any(party_fights, true) -> engage nearest(party_fights, true)
when not in_combat and self_hp_pct < 80 -> rest 80
when not in_combat and eating -> rest 95
when not in_combat and (self_mana_pct < 60 or drinking) -> rest mana 95
# Item 811: a ranged posture stands and pulls - whatever it can open on from where it stands
# (its stand-off, in sight) is taken from the edge of its pack before it takes a step; only when
# nothing is in range does it walk on. `in_range` is empty for melee, which walks in.
when any(in_range, true) -> engage edge(in_range, true)
when any(in_the_way, true) -> engage edge(in_the_way, true)
when any(objectives, true) -> engage edge(objectives, true)
