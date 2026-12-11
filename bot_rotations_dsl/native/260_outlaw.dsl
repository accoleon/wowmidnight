strategy native
spec 260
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
# Single-target priority after SimulationCraft's midnight Outlaw list. Combo points are power(4); energy is power(3).
# Roll the Bones 1214909 lands on one set aura: One of a Kind 1214933, Double Trouble 1214934, Triple Threat 1214935, Jackpot 1214937.
# Cooldowns: Adrenaline Rush, Blade Flurry at 2+ targets, Roll the Bones when no set is up or to raise One of a Kind with
# Loaded Dice 256171, Keep It Rolling at Triple Threat or better, Blade Rush outside Adrenaline Rush, Preparation.
when knows(13750) and ready(13750) and in_combat and victim and not has_aura(13750) -> cast 13750
when knows(13877) and ready(13877) and in_combat and not has_aura(13877) and target_enemies_within(8) >= 2 -> cast 13877
when knows(1214909) and ready(1214909) and in_combat and victim and not has_aura(1214933) and not has_aura(1214934) and not has_aura(1214935) and not has_aura(1214937) -> cast 1214909
when knows(1214909) and ready(1214909) and in_combat and victim and has_aura(1214933) and has_aura(256171) -> cast 1214909
when knows(381989) and ready(381989) and in_combat and (has_aura(1214935) or has_aura(1214937)) -> cast 381989
when knows(271877) and ready(271877) and in_combat and victim and not has_aura(13750) -> cast 271877 victim
when knows(1277933) and ready(1277933) and in_combat and cd_remaining(13750) > 30000 and cd_remaining(315341) > 0 and cd_remaining(51690) > 0 -> cast 1277933
# The Outlaw 12.1 class set 4-piece's 1301405 makes the next Dispatch free at the maximum combo points: spend it first.
when knows(2098) and ready(2098) and in_combat and victim and has_aura(1301405) -> cast 2098
# Finishers at one below the combo point cap: Between the Eyes, Killing Spree, Dispatch (Eviscerate without Dispatch).
when knows(315341) and ready(315341) and in_combat and affordable(315341) and power(4) >= max_power(4) - 1 -> cast 315341
when knows(51690) and ready(51690) and in_combat and victim and affordable(51690) and power(4) >= max_power(4) - 1 -> cast 51690 victim
when knows(2098) and ready(2098) and in_combat and affordable(2098) and power(4) >= max_power(4) - 1 -> cast 2098
when knows(196819) and ready(196819) and in_combat and affordable(196819) and not knows(2098) and power(4) >= max_power(4) - 1 -> cast 196819
# Builders: Pistol Shot spends Opportunity 195627 while its shots fit under the combo point cap; Ambush
# only while it is usable (Audacity or stealth); Sinister Strike otherwise.
when knows(185763) and ready(185763) and in_combat and affordable(185763) and has_aura(195627) and power(4) <= max_power(4) - 2 -> cast 185763
when knows(8676) and ready(8676) and in_combat and affordable(8676) and (has_aura(386270) or has_aura(1784) or has_aura(11327)) -> cast 8676
when knows(193315) and ready(193315) and in_combat and affordable(193315) -> cast 193315
when knows(185763) and ready(185763) and in_combat and affordable(185763) and has_aura(195627) -> cast 185763
