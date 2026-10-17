strategy native
spec 270
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 13 step(s), 4 condition row(s)) by
# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.
# From here this FILE is the source: tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never
# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.

include _shared/recovery.dsl

# step 0: 116705 Spear Hand Strike
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role(tank)` is the same test the deleted switch used.
when in_combat and role(tank) and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(116705) and self_level >= 18 and ready(116705) and victim and in_combat and interruptible_caster -> cast 116705 victim
# step 1: 115203 Fortifying Brew
when knows(115203) and self_level >= 28 and ready(115203) and in_combat and self_hp_pct <= 35 -> cast 115203 self
# step 2: 116849 Life Cocoon
when knows(116849) and self_level >= 10 and ready(116849) and target_hp_pct <= 35 -> cast 116849 party_member
# step 3: 115151 Renewing Mist
when knows(115151) and self_level >= 10 and ready(115151) and not target_aura(115151) and target_hp_pct <= 95 -> cast 115151 party_member
# step 4: 124682 Enveloping Mist
when knows(124682) and self_level >= 10 and ready(124682) and in_combat and not own_aura_up(124682) and not weapon_imbued(124682) and not poison_class_up(124682) and not heal_not_needed(124682) and not dot_still_running(124682) -> cast 124682
# step 5 (item 207): 116670 Vivify - the AoE/cleave heal (Essence Font is not castable in this
# build), 2+ party members at <= 80%, on the party (was a self-cast filler before item 207).
when knows(116670) and self_level >= 4 and ready(116670) and count(party_members, hp_pct <= 80) >= 2 and target_hp_pct <= 80 -> cast 116670 party_member
# step 6: 322109 Touch of Death
when knows(322109) and self_level >= 10 and ready(322109) and in_combat and not own_aura_up(322109) and not weapon_imbued(322109) and not poison_class_up(322109) and not heal_not_needed(322109) and not dot_still_running(322109) -> cast 322109
# step 7: 117952 Crackling Jade Lightning
when knows(117952) and self_level >= 10 and ready(117952) and in_combat and not own_aura_up(117952) and not weapon_imbued(117952) and not poison_class_up(117952) and not heal_not_needed(117952) and not dot_still_running(117952) -> cast 117952
# step 8: 388193 Jadefire Stomp
when knows(388193) and self_level >= 10 and ready(388193) and in_combat and not own_aura_up(388193) and not weapon_imbued(388193) and not poison_class_up(388193) and not heal_not_needed(388193) and not dot_still_running(388193) -> cast 388193
# step 9: 107428 Rising Sun Kick
when knows(107428) and self_level >= 10 and ready(107428) and in_combat and not own_aura_up(107428) and not weapon_imbued(107428) and not poison_class_up(107428) and not heal_not_needed(107428) and not dot_still_running(107428) -> cast 107428
# step 10: 100784 Blackout Kick
when knows(100784) and self_level >= 2 and ready(100784) and in_combat and not own_aura_up(100784) and not weapon_imbued(100784) and not poison_class_up(100784) and not heal_not_needed(100784) and not dot_still_running(100784) -> cast 100784
# step 11: 101546 Spinning Crane Kick
when knows(101546) and self_level >= 10 and ready(101546) and in_combat and not own_aura_up(101546) and not weapon_imbued(101546) and not poison_class_up(101546) and not heal_not_needed(101546) and not dot_still_running(101546) -> cast 101546
# step 12: 100780 Tiger Palm
when knows(100780) and self_level >= 1 and ready(100780) and in_combat and not own_aura_up(100780) and not weapon_imbued(100780) and not poison_class_up(100780) and not heal_not_needed(100780) and not dot_still_running(100780) -> cast 100780
