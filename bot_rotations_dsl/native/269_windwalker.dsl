strategy native
spec 269
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_monk.dsl

# step 0: 116705 Spear Hand Strike
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role == tank` is the same test the deleted switch used.
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(116705) and self_level >= 18 and ready(116705) and victim and in_combat and interruptible_caster -> cast 116705 victim
# An encounter's walking add (it walks to where it must not arrive): slowed, rooted or stunned before the damage.
when knows(116095) and ready(116095) and in_combat and victim and victim_walking_add and not victim_slowed and not target_aura(116095) -> cast 116095 victim
when knows(119381) and ready(119381) and in_combat and victim and victim_walking_add and victim_stun_dr == 0 and enemies_within(6) >= 1 -> cast 119381 self
# step 1: 115203 Fortifying Brew
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(115203) and self_level >= 28 and ready(115203) and in_combat and self_deadly and not has_aura(115203) -> cast 115203 self
when knows(115203) and self_level >= 28 and ready(115203) and in_combat and self_hp_pct <= 35 -> cast 115203 self
# Single-target priority after SimulationCraft's midnight Windwalker list (default_st). Chi is power(12); energy is power(3).
# Mastery: Combo Strikes rewards an ability that is not a repeat of the previous one, so each generator and spender skips a
# repeat of last_cast_spell_id. Tiger Palm costs 50 energy and gives 2 chi.
# Zenith (charges): on cooldown in combat; the Zenith Stomp talent stomps on activation.
when knows(1249625) and ready(1249625) and in_combat and victim and not has_aura(1249625) -> cast 1249625
# Invoke Xuen, the White Tiger: the Conduit of the Celestials keystone, on cooldown in combat
when knows(123904) and ready(123904) and in_combat and victim -> cast 123904
# Touch of Death: a target with less health than the bot's maximum health, or (Improved Touch of Death 322113) at or below 15%
when knows(322109) and ready(322109) and in_combat and victim_info and victim_hp > 0 and (victim_hp < max_hp or (knows(322113) and victim_hp <= victim_max_hp / 100 * 15)) -> cast 322109 victim
# Whirling Dragon Punch: usable while Rising Sun Kick and Fists of Fury are both on cooldown (the 196742 aura)
when knows(152175) and ready(152175) and in_combat and has_aura(196742) and last_cast_spell_id != 152175 -> cast 152175
# Tiger Palm before energy caps
when knows(100780) and ready(100780) and in_combat and not has_aura(1249625) and power(12) < 4 and power(3) >= max_power(3) - 30 and aura_stacks(116768) < 2 and last_cast_spell_id != 100780 -> cast 100780
# Strike of the Windlord
when knows(392983) and ready(392983) and in_combat and power(12) >= 2 and last_cast_spell_id != 392983 -> cast 392983
# Fists of Fury whenever its Chi cost is met (Harmonic Combo and Zenith lower it below 3)
when knows(113656) and ready(113656) and in_combat and affordable(113656) and last_cast_spell_id != 113656 -> cast 113656
# Rushing Wind Kick replaces Rising Sun Kick while 1250554 is up
when has_aura(1250554) and ready(467307) and in_combat and victim and last_cast_spell_id != 467307 -> cast 467307 victim
# Rising Sun Kick whenever its Chi cost is met (Zenith lowers it)
when knows(107428) and ready(107428) and in_combat and affordable(107428) and last_cast_spell_id != 107428 -> cast 107428
# Blackout Kick at two Blackout Kick! stacks
when knows(100784) and ready(100784) and in_combat and aura_stacks(116768) >= 2 and last_cast_spell_id != 100784 -> cast 100784
# Spinning Crane Kick: a free one from Dance of Chi-Ji, or 3+ enemies within 8 yd
when knows(101546) and ready(101546) and in_combat and has_aura(325202) and last_cast_spell_id != 101546 -> cast 101546
when knows(101546) and ready(101546) and in_combat and enemies_within(8) >= 3 and power(12) >= 2 and last_cast_spell_id != 101546 -> cast 101546
# Tiger Palm at low chi
when knows(100780) and ready(100780) and in_combat and power(12) < 2 and last_cast_spell_id != 100780 -> cast 100780
# Blackout Kick with Blackout Kick! or chi to spend
when knows(100784) and ready(100784) and in_combat and has_aura(116768) and last_cast_spell_id != 100784 -> cast 100784
when knows(100784) and ready(100784) and in_combat and power(12) >= 3 and last_cast_spell_id != 100784 -> cast 100784
# Tiger Palm below the chi cap
when knows(100780) and ready(100780) and in_combat and power(12) < 5 and last_cast_spell_id != 100780 -> cast 100780
# Fallback when every combo strike is a repeat
when knows(100784) and ready(100784) and in_combat and power(12) >= 1 and last_cast_spell_id != 100784 -> cast 100784
when knows(100780) and ready(100780) and in_combat -> cast 100780
