strategy native
spec 71
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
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
when knows(6552) and self_level >= 7 and ready(6552) and victim and in_combat and interruptible_caster -> cast 6552 victim
# step 1: 184364 Enraged Regeneration
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(184364) and self_level >= 10 and ready(184364) and in_combat and self_deadly and not has_aura(184364) -> cast 184364 self
when knows(184364) and self_level >= 10 and ready(184364) and in_combat and self_hp_pct <= 35 -> cast 184364 self
# step 2: 6673 Battle Shout
when knows(6673) and self_level >= 10 and ready(6673) and in_combat and not own_aura_up(6673) and not weapon_imbued(6673) and not poison_class_up(6673) and not heal_not_needed(6673) and not dot_still_running(6673) -> cast 6673
# step 3: 845 Cleave
when knows(845) and self_level >= 10 and ready(845) and in_combat and not own_aura_up(845) and not weapon_imbued(845) and not poison_class_up(845) and not heal_not_needed(845) and not dot_still_running(845) -> cast 845
# step 4: 772 Rend
when knows(772) and self_level >= 10 and ready(772) and in_combat and not own_aura_up(772) and not weapon_imbued(772) and not poison_class_up(772) and not heal_not_needed(772) and not dot_still_running(772) -> cast 772
# step 5: 260708 Sweeping Strikes
when knows(260708) and self_level >= 10 and ready(260708) and in_combat and not own_aura_up(260708) and not weapon_imbued(260708) and not poison_class_up(260708) and not heal_not_needed(260708) and not dot_still_running(260708) -> cast 260708
# step 6: 228920 Ravager
when knows(228920) and self_level >= 10 and ready(228920) and in_combat and not own_aura_up(228920) and not weapon_imbued(228920) and not poison_class_up(228920) and not heal_not_needed(228920) and not dot_still_running(228920) -> cast 228920
# step 7: 167105 Colossus Smash
when knows(167105) and self_level >= 10 and ready(167105) and in_combat and not own_aura_up(167105) and not weapon_imbued(167105) and not poison_class_up(167105) and not heal_not_needed(167105) and not dot_still_running(167105) -> cast 167105
# step 8: 107574 Avatar
when knows(107574) and self_level >= 10 and ready(107574) and in_combat and not own_aura_up(107574) and not weapon_imbued(107574) and not poison_class_up(107574) and not heal_not_needed(107574) and not dot_still_running(107574) -> cast 107574
# step 9: 1680 Whirlwind
when knows(1680) and self_level >= 10 and ready(1680) and in_combat and not own_aura_up(1680) and not weapon_imbued(1680) and not poison_class_up(1680) and not heal_not_needed(1680) and not dot_still_running(1680) -> cast 1680
# step 10: 436358 Demolish
when knows(436358) and self_level >= 10 and ready(436358) and in_combat and not own_aura_up(436358) and not weapon_imbued(436358) and not poison_class_up(436358) and not heal_not_needed(436358) and not dot_still_running(436358) -> cast 436358
# step 11: 227847 Bladestorm
when knows(227847) and self_level >= 10 and ready(227847) and in_combat and not own_aura_up(227847) and not weapon_imbued(227847) and not poison_class_up(227847) and not heal_not_needed(227847) and not dot_still_running(227847) -> cast 227847
# step 12: 1464 Slam
when knows(1464) and self_level >= 1 and ready(1464) and in_combat and not own_aura_up(1464) and not weapon_imbued(1464) and not poison_class_up(1464) and not heal_not_needed(1464) and not dot_still_running(1464) -> cast 1464
# step 13: 12294 Mortal Strike
when knows(12294) and self_level >= 10 and ready(12294) and in_combat and not own_aura_up(12294) and not weapon_imbued(12294) and not poison_class_up(12294) and not heal_not_needed(12294) and not dot_still_running(12294) -> cast 12294
# step 14: 163201 Execute
when knows(163201) and self_level >= 10 and ready(163201) and in_combat and not own_aura_up(163201) and not weapon_imbued(163201) and not poison_class_up(163201) and not heal_not_needed(163201) and not dot_still_running(163201) -> cast 163201
# step 15: 7384 Overpower
when knows(7384) and self_level >= 10 and ready(7384) and in_combat and not own_aura_up(7384) and not weapon_imbued(7384) and not poison_class_up(7384) and not heal_not_needed(7384) and not dot_still_running(7384) -> cast 7384
# step 16: 57755 Heroic Throw
when knows(57755) and self_level >= 10 and ready(57755) and in_combat and not own_aura_up(57755) and not weapon_imbued(57755) and not poison_class_up(57755) and not heal_not_needed(57755) and not dot_still_running(57755) -> cast 57755
