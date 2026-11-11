# Target block (roadmap item 813): grab_and_go - a step that takes one thing and leaves (a gameobject
# click or loot, a single drop or kill, a Use / Cast whose objective needs one). Nothing is pulled on
# the way in: no `in_the_way`, no `in_range`. An object's Opening cast is cancelled by damage, so
# whatever is on the bot is killed first, then the step clicks.
#
# `leaving` holds after the grab (an attacker is still on the bot) and after a break-off from an
# attacker the bot must not fight (above `Bot.Target.MaxLevelAbove`, or an elite other than the
# step's own objective while solo): the block yields, the guide step walks on, and the rotation's
# leaving kit (`_shared/leaving_<class>.dsl`) crowd-controls and escapes. `leaving` turns false when the bot is caught for
# `Bot.Target.Leave.FightBackMs` - the attacker rules below then fight back.
when not leaving and any(attackers, true) -> engage lowest_hp(attackers, distance <= reach + 5)
when not leaving and any(attackers, true) -> engage nearest(attackers, true)
when not leaving and any(party_fights, true) -> engage nearest(party_fights, true)
when not in_combat and self_hp_pct < 80 -> rest ready
when not in_combat and (self_mana_pct < 60 or drinking) -> rest ready
# A single drop or kill: its one creature, nearest first - never from the edge of its pack.
when not leaving and any(objectives, true) -> engage nearest(objectives, true)
