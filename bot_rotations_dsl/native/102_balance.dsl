strategy native
spec 102
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/leaving_druid.dsl

# step 0: 106839 Skull Bash
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role == tank` is the same test the deleted switch used.
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(106839) and self_level >= 26 and ready(106839) and victim and in_combat and interruptible_caster -> cast 106839 victim
# An encounter's walking add (it walks to where it must not arrive): slowed, rooted or stunned before the damage.
when knows(102359) and ready(102359) and in_combat and victim and victim_walking_add and victim_stun_dr == 0 and not target_aura(102359) -> cast 102359 victim
when knows(339) and ready(339) and in_combat and victim and victim_walking_add and not target_aura(339) and not target_aura(102359) and not is_moving -> cast 339 victim
# step 1: 22812 Barkskin
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(22812) and self_level >= 10 and ready(22812) and in_combat and self_deadly and not has_aura(22812) -> cast 22812 self
when knows(22812) and self_level >= 10 and ready(22812) and in_combat and self_hp_pct <= 35 -> cast 22812 self
# step 2: 1126 Mark of the Wild
when knows(1126) and self_level >= 9 and ready(1126) and in_combat and not own_aura_up(1126) and not weapon_imbued(1126) and not poison_class_up(1126) and not heal_not_needed(1126) and not dot_still_running(1126) -> cast 1126
# step 3: 24858 Moonkin Form
when knows(24858) and self_level >= 10 and ready(24858) and in_combat and not own_aura_up(24858) and not weapon_imbued(24858) and not poison_class_up(24858) and not heal_not_needed(24858) and not dot_still_running(24858) -> cast 24858
# Sunfire 93402 and Moonfire 8921 are dummy casts (the DoT auras are 164815 and 164812), so
# dot_still_running never held and Sunfire was recast every GCD. The DoT rules read the aura; Starsurge
# spends Astral Power above the fillers; Wrath and Starfire fill.
when knows(93402) and ready(93402) and in_combat and target_aura_remaining(164815) <= 5400 -> cast 93402
when knows(8921) and ready(8921) and in_combat and target_aura_remaining(164812) <= 4800 -> cast 8921
when knows(205636) and ready(205636) and in_combat and not own_aura_up(205636) and not weapon_imbued(205636) and not poison_class_up(205636) and not heal_not_needed(205636) and not dot_still_running(205636) -> cast 205636
when knows(194223) and ready(194223) and in_combat and not own_aura_up(194223) and not weapon_imbued(194223) and not poison_class_up(194223) and not heal_not_needed(194223) and not dot_still_running(194223) -> cast 194223
when knows(202770) and ready(202770) and in_combat and target_enemies_within(8) >= 1 and not own_aura_up(202770) and not weapon_imbued(202770) and not poison_class_up(202770) and not heal_not_needed(202770) and not dot_still_running(202770) -> cast 202770
when knows(191034) and ready(191034) and in_combat and affordable(191034) and target_enemies_within(8) >= 3 -> cast 191034
when knows(1233346) and ready(1233346) and in_combat and not own_aura_up(1233346) and not weapon_imbued(1233346) and not poison_class_up(1233346) and not heal_not_needed(1233346) and not dot_still_running(1233346) -> cast 1233346
when knows(391528) and ready(391528) and in_combat and not own_aura_up(391528) and not weapon_imbued(391528) and not poison_class_up(391528) and not heal_not_needed(391528) and not dot_still_running(391528) -> cast 391528
when knows(88747) and ready(88747) and in_combat and not own_aura_up(88747) and not weapon_imbued(88747) and not poison_class_up(88747) and not heal_not_needed(88747) and not dot_still_running(88747) -> cast 88747
when knows(274281) and ready(274281) and in_combat and not own_aura_up(274281) and not weapon_imbued(274281) and not poison_class_up(274281) and not heal_not_needed(274281) and not dot_still_running(274281) -> cast 274281
# Starweaver: Starweaver's Warp 393942 makes the next Starfall free - it is spent on Starfall ahead of Starsurge
# (the proc is the single-target Starfall's reason to be cast at all).
when knows(191034) and ready(191034) and in_combat and has_aura(393942) -> cast 191034
when knows(78674) and ready(78674) and in_combat and affordable(78674) -> cast 78674
when knows(194153) and ready(194153) and in_combat and target_enemies_within(8) >= 3 -> cast 194153
# Lunar Calling 429523 (Elune's Chosen): Starfire is the filler on any number of targets.
when knows(429523) and knows(194153) and ready(194153) and in_combat -> cast 194153
when knows(190984) and ready(190984) and in_combat -> cast 190984
when knows(194153) and ready(194153) and in_combat -> cast 194153
