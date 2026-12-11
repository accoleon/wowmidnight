strategy native
spec 72
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_warrior.dsl

# Item 1033: Rallying Cry when Bot.Timeline.GroupCooldownMembers members are projected deadly, one per window (party claim); healers have the first call.
when knows(97462) and ready(97462) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 97462
# step 0: 6552 Pummel
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role == tank` is the same test the deleted switch used.
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
# Ranged opener and gap closer: Charge 100 (SpellRange 95: 8-25 yd, off the global cooldown),
# the SimulationCraft/Hekili `charge,if=time<=0.5|movement.distance>8`; no in_combat gate, so it is the pull.
when victim and knows(100) and target_distance > 8 and target_distance <= 25 and ready(100) -> cast 100 victim
# Gap closer past Charge's reach: Heroic Leap 6544 (SpellRange 94: 8-40 yd), the SimulationCraft
# `heroic_leap,if=movement.distance>25`. The core sets the leap's destination to the victim's
# position (Spell::InitExplicitTargets), and Heroic Leap (Damage) 52174 hits it on landing.
when victim and knows(6544) and target_distance > 25 and target_distance <= 40 and ready(6544) -> cast 6544 victim
when knows(6552) and self_level >= 7 and ready(6552) and victim and in_combat and interruptible_caster -> cast 6552 victim
# step 1: 184364 Enraged Regeneration
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(184364) and self_level >= 10 and ready(184364) and in_combat and self_deadly and not has_aura(184364) -> cast 184364 self
when knows(184364) and self_level >= 10 and ready(184364) and in_combat and self_hp_pct <= 35 -> cast 184364 self
# step 2: 6673 Battle Shout
when knows(6673) and self_level >= 10 and ready(6673) and any(party_members, hp_pct > 0 and distance <= 40 and not has_aura(6673)) -> cast 6673 self
# Berserker Stance 386196 (lasts until cancelled): +15% auto-attack damage, +3% auto-attack speed with 1280961;
# retail Fury holds it the whole fight.
when knows(386196) and not has_aura(386196) and ready(386196) -> cast 386196 self
# SimulationCraft midnight warrior_fury (slayer list): Rampage keeps Enrage 184362 up - first when Enrage is about
# to end, then at the rage cap; Bladestorm and Execute inside Recklessness; Raging Blow and Bloodthirst build rage
# and proc Enrage; Whirlwind first on 2+ targets only when its cleave buff 85739 is down.
when knows(190411) and ready(190411) and victim and in_combat and target_enemies_within(10) >= 2 and not has_aura(85739) -> cast 190411 victim
when knows(1719) and ready(1719) and in_combat and victim and not has_aura(1719) -> cast 1719 self
when knows(107574) and ready(107574) and in_combat and victim and not has_aura(107574) -> cast 107574 self
when knows(184367) and ready(184367) and victim and in_combat and affordable(184367) and self_aura_remaining(184362) < 1500 -> cast 184367 victim
when knows(184367) and ready(184367) and victim and in_combat and self_power >= 95 -> cast 184367 victim
when knows(227847) and ready(227847) and victim and in_combat and (has_aura(1719) or target_enemies_within(10) >= 2) -> cast 227847 victim
# Sudden Death: the talent the Fury trees grant is 29725, whose buff is 52437 (SimulationCraft's sudden_death_buff); nothing applies 280776.
when knows(5308) and ready(5308) and victim and in_combat and has_aura(52437) -> cast 5308 victim
when knows(385059) and ready(385059) and victim and in_combat -> cast 385059 victim
when knows(5308) and ready(5308) and victim and in_combat and target_hp_pct <= 35 -> cast 5308 victim
# Bloodthirst (Bloodbath under Recklessness) before Raging Blow and the unconditional Rampage: the reference Fury casts
# Bloodthirst and Bloodbath as often as Raging Blow and Crushing Blow.
when knows(23881) and ready(23881) and victim and in_combat -> cast 23881 victim
when knows(85288) and ready(85288) and victim and in_combat -> cast 85288 victim
when knows(184367) and ready(184367) and victim and in_combat and affordable(184367) -> cast 184367 victim
when knows(190411) and ready(190411) and victim and in_combat and target_enemies_within(10) >= 2 -> cast 190411 victim
when knows(6343) and ready(6343) and victim and in_combat and target_enemies_within(10) >= 2 -> cast 6343 victim
# step 13: 57755 Heroic Throw
when knows(57755) and self_level >= 10 and ready(57755) and in_combat and not own_aura_up(57755) and not weapon_imbued(57755) and not poison_class_up(57755) and not heal_not_needed(57755) and not dot_still_running(57755) -> cast 57755
# step 14: 1464 Slam
when knows(1464) and self_level >= 1 and ready(1464) and in_combat and not own_aura_up(1464) and not weapon_imbued(1464) and not poison_class_up(1464) and not heal_not_needed(1464) and not dot_still_running(1464) -> cast 1464
