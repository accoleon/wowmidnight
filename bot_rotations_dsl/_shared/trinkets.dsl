# On-use trinkets: the first ready on-use effect of the bot's equipped trinkets, used on cooldown in a boss
# fight (`boss_fight`: the instance's encounter in progress, a boss victim, or outside a raid a victim with ten times the
# bot's health), and in a party of five or fewer also against four or more enemies within 10 yards inside an
# instance; a raid keeps its trinkets for the boss. `use_trinket` falls through when nothing is ready or an
# enemy-targeted effect's victim is out of its range or sight.
when in_combat and (boss_fight or (is_in_instance and group_members <= 5 and enemies_within(10) >= 4)) -> use_trinket
