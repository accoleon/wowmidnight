strategy native
spec 1467
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/leaving_evoker.dsl

# Item 1033: Zephyr when Bot.Timeline.GroupCooldownMembers members are projected deadly, one per window (party claim); healers have the first call.
when knows(374227) and ready(374227) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 374227
# step 0: 351338 Quell
when knows(351338) and self_level >= 10 and ready(351338) and victim and in_combat and interruptible_caster -> cast 351338 victim
# step 1: 363916 Obsidian Scales
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(363916) and self_level >= 60 and ready(363916) and in_combat and self_deadly and not has_aura(363916) -> cast 363916 self
when knows(363916) and self_level >= 60 and ready(363916) and in_combat and self_hp_pct <= 35 -> cast 363916 self
# Azure Strike only on 2+ targets or on the move; Living Flame is the filler; Disintegrate
# and Pyre spend Essence.
when knows(364342) and ready(364342) and in_combat and not own_aura_up(364342) and not weapon_imbued(364342) and not poison_class_up(364342) and not heal_not_needed(364342) and not dot_still_running(364342) -> cast 364342
when knows(375087) and ready(375087) and in_combat and not own_aura_up(375087) and not weapon_imbued(375087) and not poison_class_up(375087) and not heal_not_needed(375087) and not dot_still_running(375087) -> cast 375087
when knows(357208) and ready(357208) and in_combat and self_mana_pct >= 0 and not own_aura_up(357208) and not weapon_imbued(357208) and not poison_class_up(357208) and not heal_not_needed(357208) and not dot_still_running(357208) -> cast 357208
when knows(370553) and ready(370553) and in_combat and not own_aura_up(370553) and not weapon_imbued(370553) and not poison_class_up(370553) and not heal_not_needed(370553) and not dot_still_running(370553) -> cast 370553
when knows(359073) and ready(359073) and in_combat and not own_aura_up(359073) and not weapon_imbued(359073) and not poison_class_up(359073) and not heal_not_needed(359073) and not dot_still_running(359073) -> cast 359073
when knows(357210) and ready(357210) and in_combat and target_enemies_within(8) >= 3 -> cast 357210
when knows(357211) and ready(357211) and in_combat and victim and affordable(357211) and target_enemies_within(10) >= 3 -> cast 357211 victim
when knows(356995) and ready(356995) and in_combat and affordable(356995) and not is_moving -> cast 356995
when knows(362969) and ready(362969) and in_combat and victim and (is_moving or target_enemies_within(8) >= 2) -> cast 362969 victim
when knows(361469) and ready(361469) and in_combat and victim and affordable(361469) and not is_moving -> cast 361469 victim
when knows(362969) and ready(362969) and in_combat and victim -> cast 362969 victim
