strategy native
spec 261
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_rogue.dsl

# step 0: 1766 Kick
when knows(1766) and self_level >= 6 and ready(1766) and victim and in_combat and interruptible_caster -> cast 1766 victim
# step 1: 5277 Evasion
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(5277) and self_level >= 21 and ready(5277) and in_combat and self_deadly and not has_aura(5277) -> cast 5277 self
when knows(5277) and self_level >= 21 and ready(5277) and in_combat and self_hp_pct <= 35 -> cast 5277 self
# step 2: 8679 Wound Poison
when knows(8679) and self_level >= 23 and ready(8679) and in_combat and not own_aura_up(8679) and not weapon_imbued(8679) and not poison_class_up(8679) and not heal_not_needed(8679) and not dot_still_running(8679) -> cast 8679
# step 3: 315584 Instant Poison
when knows(315584) and self_level >= 10 and ready(315584) and in_combat and not own_aura_up(315584) and not weapon_imbued(315584) and not poison_class_up(315584) and not heal_not_needed(315584) and not dot_still_running(315584) -> cast 315584
# step 4: 381637 Atrophic Poison
when knows(381637) and self_level >= 10 and ready(381637) and in_combat and not own_aura_up(381637) and not weapon_imbued(381637) and not poison_class_up(381637) and not heal_not_needed(381637) and not dot_still_running(381637) -> cast 381637
# step 5: 5761 Numbing Poison
when knows(5761) and self_level >= 54 and ready(5761) and in_combat and not own_aura_up(5761) and not weapon_imbued(5761) and not poison_class_up(5761) and not heal_not_needed(5761) and not dot_still_running(5761) -> cast 5761
# step 6: 3408 Crippling Poison
when knows(3408) and self_level >= 10 and ready(3408) and in_combat and not own_aura_up(3408) and not weapon_imbued(3408) and not poison_class_up(3408) and not heal_not_needed(3408) and not dot_still_running(3408) -> cast 3408
# step 7: 121471 Shadow Blades - a talent a level-18 bot holds; used on engage while the target has half its health or more
when knows(121471) and ready(121471) and victim and in_combat and (victim_hp * 100) / victim_max_hp >= 50 -> cast 121471
# step 8: 426591 Goremaw's Bite
when knows(426591) and self_level >= 10 and ready(426591) and in_combat and not own_aura_up(426591) and not weapon_imbued(426591) and not poison_class_up(426591) and not heal_not_needed(426591) and not dot_still_running(426591) -> cast 426591
# step 9: 185313 Shadow Dance
when knows(185313) and self_level >= 22 and ready(185313) and in_combat and not own_aura_up(185313) and not weapon_imbued(185313) and not poison_class_up(185313) and not heal_not_needed(185313) and not dot_still_running(185313) -> cast 185313
# step 10: 315496 Slice and Dice - +50% attack speed; kept up at 2-3 combo points while it is down or about to fall off, before the finisher
when knows(315496) and ready(315496) and victim and in_combat and power(4) >= 2 and power(4) < max_power(4) - 1 and self_aura_remaining(315496) <= 2000 and (victim_hp * 100) / victim_max_hp >= 25 -> cast 315496
# step 10a: 319175 Black Powder - the finisher on 3 or more enemies
when knows(319175) and ready(319175) and in_combat and power(4) >= max_power(4) - 1 and target_enemies_within(10) >= 3 -> cast 319175
# step 14: 280719 Secret Technique
when knows(280719) and self_level >= 25 and ready(280719) and in_combat and power(4) >= max_power(4) - 1 and not own_aura_up(280719) and not weapon_imbued(280719) and not poison_class_up(280719) and not heal_not_needed(280719) and not dot_still_running(280719) -> cast 280719
# step 10b: 196819 Eviscerate - the finisher at 4 or more combo points (Cut to the Chase 51667 extends Slice and Dice by 3 s per combo point)
when knows(196819) and ready(196819) and victim and in_combat and power(4) >= max_power(4) - 1 -> cast 196819 victim
# step 11: 197835 Shuriken Storm - the builder on 2 or more enemies; waits for its energy
when knows(197835) and ready(197835) and victim and in_combat and target_enemies_within(10) >= 2 -> cast 197835 victim pool
# step 12: 185438 Shadowstrike
when knows(185438) and self_level >= 10 and ready(185438) and in_combat and not own_aura_up(185438) and not weapon_imbued(185438) and not poison_class_up(185438) and not heal_not_needed(185438) and not dot_still_running(185438) -> cast 185438
# step 13: 1752 Sinister Strike (-> Backstab 53) - the single-target builder; waits for its energy so no lower rule spends it
when knows(1752) and ready(1752) and victim and in_combat -> cast 1752 victim pool
# step 16: 114014 Shuriken Toss - only out of melee
when knows(114014) and ready(114014) and victim and in_combat and target_distance > 8 -> cast 114014 victim
