strategy native
spec 1473
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

# The raid haste spell at a raid boss (at least 80 M maximum health; raid finder trash and adds stay under 50 M), while the
# bot carries no exhaustion aura: Sated 57724, Exhaustion 57723, Temporal Displacement 80354, Exhaustion 390435,
# Fatigued 264689, Insanity 95809. Only the group's raid haste caster casts it (`lust_caster`: the first of mage, shaman, evoker
# on the map, none while a member is exhausted), so one cast serves the raid.
when knows(390386) and ready(390386) and in_combat and lust_caster and victim and victim_max_hp >= 80000000 and not (has_aura(57724) or has_aura(57723) or has_aura(80354) or has_aura(390435) or has_aura(264689) or has_aura(95809)) -> cast 390386

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_evoker.dsl

# Item 1033: Zephyr when Bot.Timeline.GroupCooldownMembers members are projected deadly, one per window (party claim); healers have the first call.
when knows(374227) and ready(374227) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 374227
# step 0: 351338 Quell
when knows(351338) and self_level >= 10 and ready(351338) and victim and in_combat and interruptible_caster -> cast 351338 victim
# step 1: 363916 Obsidian Scales
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(363916) and self_level >= 60 and ready(363916) and in_combat and self_deadly and not has_aura(363916) -> cast 363916 self
when knows(363916) and self_level >= 60 and ready(363916) and in_combat and self_hp_pct <= 35 -> cast 363916 self
# step 2: 364342 Blessing of the Bronze
# Blessing of the Bronze: the cast 364342 is not an aura; the evoker's own buff is 381748, so the gate reads it
# (the 364342 aura gate never held and recast it on every cooldown).
when knows(364342) and self_level >= 30 and ready(364342) and in_combat and not has_aura(381748) -> cast 364342
# step 3: 409311 Prescience
when knows(409311) and self_level >= 10 and ready(409311) and in_combat and not own_aura_up(409311) and not weapon_imbued(409311) and not poison_class_up(409311) and not heal_not_needed(409311) and not dot_still_running(409311) -> cast 409311
# step 4: 395152 Ebon Might
when knows(395152) and self_level >= 10 and ready(395152) and in_combat and not own_aura_up(395152) and not weapon_imbued(395152) and not poison_class_up(395152) and not heal_not_needed(395152) and not dot_still_running(395152) -> cast 395152
# step 5: 357210 Deep Breath
when knows(357210) and self_level >= 1 and ready(357210) and in_combat and not own_aura_up(357210) and not weapon_imbued(357210) and not poison_class_up(357210) and not heal_not_needed(357210) and not dot_still_running(357210) -> cast 357210
# step 6: 370553 Tip the Scales
when knows(370553) and self_level >= 10 and ready(370553) and in_combat and not own_aura_up(370553) and not weapon_imbued(370553) and not poison_class_up(370553) and not heal_not_needed(370553) and not dot_still_running(370553) -> cast 370553
# step 7: 357208 Fire Breath
when knows(357208) and self_level >= 1 and ready(357208) and in_combat and not own_aura_up(357208) and not weapon_imbued(357208) and not poison_class_up(357208) and not heal_not_needed(357208) and not dot_still_running(357208) -> cast 357208
# step 8: 396286 Upheaval
when knows(396286) and self_level >= 10 and ready(396286) and in_combat and not own_aura_up(396286) and not weapon_imbued(396286) and not poison_class_up(396286) and not heal_not_needed(396286) and not dot_still_running(396286) -> cast 396286
# step 9: 356995 Disintegrate
when knows(356995) and self_level >= 1 and ready(356995) and in_combat and not own_aura_up(356995) and not weapon_imbued(356995) and not poison_class_up(356995) and not heal_not_needed(356995) and not dot_still_running(356995) -> cast 356995
# step 10: 360827 Blistering Scales
when knows(360827) and self_level >= 10 and ready(360827) and in_combat and not own_aura_up(360827) and not weapon_imbued(360827) and not poison_class_up(360827) and not heal_not_needed(360827) and not dot_still_running(360827) -> cast 360827
# step 11: 404977 Time Skip
when knows(404977) and self_level >= 10 and ready(404977) and in_combat and not own_aura_up(404977) and not weapon_imbued(404977) and not poison_class_up(404977) and not heal_not_needed(404977) and not dot_still_running(404977) -> cast 404977
# step 12: 361469 Living Flame
when knows(361469) and self_level >= 1 and ready(361469) and in_combat and not own_aura_up(361469) and not weapon_imbued(361469) and not poison_class_up(361469) and not heal_not_needed(361469) and not dot_still_running(361469) -> cast 361469
