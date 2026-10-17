strategy native
spec 251
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 15 step(s), 3 condition row(s)) by
# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.
# From here this FILE is the source: tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never
# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.

include _shared/recovery.dsl

# step 0: 47528 Mind Freeze
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role(tank)` is the same test the deleted switch used.
when in_combat and role(tank) and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(47528) and self_level >= 10 and ready(47528) and victim and in_combat and interruptible_caster -> cast 47528 victim
# step 1: 48792 Icebound Fortitude
when knows(48792) and self_level >= 38 and ready(48792) and in_combat and self_hp_pct <= 35 -> cast 48792 self
# step 2: 51271 Pillar of Frost
when knows(51271) and self_level >= 10 and ready(51271) and in_combat and not own_aura_up(51271) and not weapon_imbued(51271) and not poison_class_up(51271) and not heal_not_needed(51271) and not dot_still_running(51271) -> cast 51271
# step 3: 279302 Frostwyrm's Fury
when knows(279302) and self_level >= 44 and ready(279302) and in_combat and not own_aura_up(279302) and not weapon_imbued(279302) and not poison_class_up(279302) and not heal_not_needed(279302) and not dot_still_running(279302) -> cast 279302
# step 4: 1249658 Breath of Sindragosa
when knows(1249658) and self_level >= 10 and ready(1249658) and in_combat and not own_aura_up(1249658) and not weapon_imbued(1249658) and not poison_class_up(1249658) and not heal_not_needed(1249658) and not dot_still_running(1249658) -> cast 1249658
# step 5: 47568 Empower Rune Weapon
when knows(47568) and self_level >= 10 and ready(47568) and in_combat and not own_aura_up(47568) and not weapon_imbued(47568) and not poison_class_up(47568) and not heal_not_needed(47568) and not dot_still_running(47568) -> cast 47568
# step 6: 439843 Reaper's Mark
when knows(439843) and self_level >= 10 and ready(439843) and in_combat and not own_aura_up(439843) and not weapon_imbued(439843) and not poison_class_up(439843) and not heal_not_needed(439843) and not dot_still_running(439843) -> cast 439843
# step 7: 207230 Frostscythe
when knows(207230) and self_level >= 10 and ready(207230) and victim and in_combat and target_enemies_within(10) >= 2 -> cast 207230 victim
# step 8: 49020 Obliterate
when knows(49020) and self_level >= 14 and ready(49020) and in_combat and not own_aura_up(49020) and not weapon_imbued(49020) and not poison_class_up(49020) and not heal_not_needed(49020) and not dot_still_running(49020) -> cast 49020
# step 9: 196770 Remorseless Winter
when knows(196770) and self_level >= 19 and ready(196770) and in_combat and not own_aura_up(196770) and not weapon_imbued(196770) and not poison_class_up(196770) and not heal_not_needed(196770) and not dot_still_running(196770) -> cast 196770
# step 10: 49143 Frost Strike
when knows(49143) and self_level >= 11 and ready(49143) and in_combat and not own_aura_up(49143) and not weapon_imbued(49143) and not poison_class_up(49143) and not heal_not_needed(49143) and not dot_still_running(49143) -> cast 49143
# step 11: 49184 Howling Blast
when knows(49184) and self_level >= 10 and ready(49184) and in_combat and not own_aura_up(49184) and not weapon_imbued(49184) and not poison_class_up(49184) and not heal_not_needed(49184) and not dot_still_running(49184) -> cast 49184
# step 12: 343294 Soul Reaper
when knows(343294) and self_level >= 10 and ready(343294) and in_combat and not own_aura_up(343294) and not weapon_imbued(343294) and not poison_class_up(343294) and not heal_not_needed(343294) and not dot_still_running(343294) -> cast 343294
# step 13: 194913 Glacial Advance
when knows(194913) and self_level >= 10 and ready(194913) and in_combat and not own_aura_up(194913) and not weapon_imbued(194913) and not poison_class_up(194913) and not heal_not_needed(194913) and not dot_still_running(194913) -> cast 194913
# step 14: 316239 Rune Strike
when knows(316239) and self_level >= 1 and ready(316239) and in_combat and not own_aura_up(316239) and not weapon_imbued(316239) and not poison_class_up(316239) and not heal_not_needed(316239) and not dot_still_running(316239) -> cast 316239
