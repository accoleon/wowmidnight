strategy native
spec 66
comment compiled SBA ladder + the config's own combat rules
hold_tank_swing 0
out_of_melee_ladder 0

# Imported 2026-09-30 from the live `characters.bot_rotation` / `bot_rotation_condition` rows
# (strategy 'native': 11 step(s), 2 condition row(s)) by
# `tools/rotation-compiler/emit_native_dsl.py --write-dsl`.
# From here this FILE is the source: tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows. The importer never
# overwrites a file that differs from a fresh import - it writes a `.reimport` sibling.

include _shared/recovery.dsl

# step 0: 96231 Rebuke
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role(tank)` is the same test the deleted switch used.
when in_combat and role(tank) and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(96231) and self_level >= 27 and ready(96231) and victim and in_combat and interruptible_caster -> cast 96231 victim
# step 1: 498 Divine Protection
when knows(498) and self_level >= 26 and ready(498) and in_combat and self_hp_pct <= 35 -> cast 498 self
# step 2: 31884 Avenging Wrath
when knows(31884) and self_level >= 10 and ready(31884) and in_combat and not own_aura_up(31884) and not weapon_imbued(31884) and not poison_class_up(31884) and not heal_not_needed(31884) and not dot_still_running(31884) -> cast 31884
# step 3: 389539 Sentinel
when knows(389539) and self_level >= 10 and ready(389539) and in_combat and not own_aura_up(389539) and not weapon_imbued(389539) and not poison_class_up(389539) and not heal_not_needed(389539) and not dot_still_running(389539) -> cast 389539
# step 4: 375576 Divine Toll
when knows(375576) and self_level >= 10 and ready(375576) and in_combat and not own_aura_up(375576) and not weapon_imbued(375576) and not poison_class_up(375576) and not heal_not_needed(375576) and not dot_still_running(375576) -> cast 375576
# step 5: 53600 Shield of the Righteous
when knows(53600) and self_level >= 2 and ready(53600) and in_combat and not own_aura_up(53600) and not weapon_imbued(53600) and not poison_class_up(53600) and not heal_not_needed(53600) and not dot_still_running(53600) -> cast 53600
# step 6: 31935 Avenger's Shield
when knows(31935) and self_level >= 10 and ready(31935) and in_combat and not own_aura_up(31935) and not weapon_imbued(31935) and not poison_class_up(31935) and not heal_not_needed(31935) and not dot_still_running(31935) -> cast 31935
# step 7: 24275 Hammer of Wrath
when knows(24275) and self_level >= 10 and ready(24275) and in_combat and not own_aura_up(24275) and not weapon_imbued(24275) and not poison_class_up(24275) and not heal_not_needed(24275) and not dot_still_running(24275) -> cast 24275
# step 8: 275779 Judgment
when knows(275779) and self_level >= 10 and ready(275779) and in_combat and not own_aura_up(275779) and not weapon_imbued(275779) and not poison_class_up(275779) and not heal_not_needed(275779) and not dot_still_running(275779) -> cast 275779
# step 9: 26573 Consecration
when knows(26573) and self_level >= 10 and ready(26573) and in_combat and not own_aura_up(26573) and not weapon_imbued(26573) and not poison_class_up(26573) and not heal_not_needed(26573) and not dot_still_running(26573) -> cast 26573
# step 10: 35395 Crusader Strike
when knows(35395) and self_level >= 1 and ready(35395) and in_combat and not own_aura_up(35395) and not weapon_imbued(35395) and not poison_class_up(35395) and not heal_not_needed(35395) and not dot_still_running(35395) -> cast 35395
