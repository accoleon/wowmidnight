strategy native
spec 70
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_paladin.dsl

# 1. Devotion Aura 465 stays up in and out of combat: the paladin aura is a permanent self-buff that a
#    death or a cancelled aura removes, and nothing else in this rotation recasts it.
when knows(465) and ready(465) and not has_aura(465) -> cast 465 self

# step 0: 96231 Rebuke
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role == tank` is the same test the deleted switch used.
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(96231) and self_level >= 27 and ready(96231) and victim and in_combat and interruptible_caster -> cast 96231 victim
# step 1: 403876 Divine Protection (Retribution's; 498 is Holy's)
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
# In a raid also on the encounter's raid damage event (raid_cooldown_window), as retail Retribution takes its raid damage under it.
when knows(403876) and ready(403876) and in_combat and self_deadly and not has_aura(403876) -> cast 403876 self
when knows(403876) and ready(403876) and in_combat and group_members >= 10 and raid_cooldown_window and not has_aura(403876) -> cast 403876 self
when knows(403876) and ready(403876) and in_combat and self_hp_pct <= 35 -> cast 403876 self
# Solo self-heals: Lay on Hands 633 on the bot at 20% health (not under Forbearance 25771), then Word of Glory 85673 on
# the bot at 50% health with 3 Holy Power, ahead of the Templar's Verdict 85256 / Divine Storm 53385 spenders.
when in_combat and knows(633) and self_hp_pct <= 20 and not has_aura(25771) and ready(633) -> cast 633 self
when in_combat and knows(85673) and self_hp_pct <= 50 and power(9) >= 3 and ready(85673) -> cast 85673 self
# After SimulationCraft's midnight Retribution list (cooldowns, then generators with the finishers called at 5 Holy Power or
# after the generators that are ready): Avenging Wrath, Execution Sentence, a spender at 5 Holy Power, Wake of Ashes, Divine
# Toll, Blade of Justice, a spender at 3 Holy Power, Judgment (Hammer of Wrath through its override), Crusader Strike.
# A spender is Divine Storm while the 12.1 class set's Divine Arbiter waits for it (aura_stacks(1296661) == 2: a Verdict
# consumed Divine Purpose) or on three or more enemies, else Templar's Verdict (Final Verdict through its override).
when knows(31884) and ready(31884) and in_combat and victim and not has_aura(31884) -> cast 31884 self
when knows(343527) and ready(343527) and in_combat and victim -> cast 343527 victim
when knows(53385) and ready(53385) and in_combat and victim and power(9) >= 5 and (aura_stacks(1296661) == 2 or target_enemies_within(8) >= 3) and affordable(53385) -> cast 53385
when knows(85256) and ready(85256) and in_combat and victim and power(9) >= 5 and affordable(85256) -> cast 85256 victim
when knows(255937) and ready(255937) and in_combat and victim and power(9) <= 2 -> cast 255937 victim
when knows(375576) and ready(375576) and in_combat and victim and power(9) <= 2 -> cast 375576 victim
when knows(184575) and ready(184575) and in_combat and victim and power(9) <= 3 -> cast 184575 victim
when knows(53385) and ready(53385) and in_combat and victim and (aura_stacks(1296661) == 2 or target_enemies_within(8) >= 3) and affordable(53385) -> cast 53385
when knows(85256) and ready(85256) and in_combat and victim and affordable(85256) -> cast 85256 victim
when knows(184575) and ready(184575) and in_combat and victim -> cast 184575 victim
when knows(20271) and ready(20271) and in_combat and victim -> cast 20271 victim
when knows(255937) and ready(255937) and in_combat and victim -> cast 255937 victim
when knows(35395) and ready(35395) and in_combat and victim -> cast 35395 victim
