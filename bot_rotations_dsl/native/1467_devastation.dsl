strategy native
spec 1467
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
# Azure Strike only on 2+ targets or on the move; Living Flame is the filler; Disintegrate
# and Pyre spend Essence.
# Blessing of the Bronze: the buff on the evoker is 381748 (the cast 364342 is not an aura), so the gate reads it.
when knows(364342) and ready(364342) and in_combat and not has_aura(381748) -> cast 364342
when knows(375087) and ready(375087) and in_combat and not own_aura_up(375087) and not weapon_imbued(375087) and not poison_class_up(375087) and not heal_not_needed(375087) and not dot_still_running(375087) -> cast 375087
# Empower ranks after SimulationCraft's midnight Scalecommander list (Mass Disintegrate). Eternity Surge with Eternity's
# Span and Star Salvo strikes twice the rank's targets: rank 4 on 7+ enemies, 3 on 5-6, 2 on 3-4, else rank 1.
when knows(359073) and ready(359073) and in_combat and victim and target_enemies_within(12) >= 7 -> cast 359073 victim
when knows(359073) and ready(359073) and in_combat and victim and target_enemies_within(12) >= 5 -> cast 359073 victim empower 3
when knows(359073) and ready(359073) and in_combat and victim and target_enemies_within(12) >= 3 -> cast 359073 victim empower 2
when knows(359073) and ready(359073) and in_combat and victim -> cast 359073 victim empower 1
# Tip the Scales releases the next empower at its full rank at once: spent on a ready Fire Breath.
when knows(370553) and ready(370553) and ready(357208) and in_combat and victim and not has_aura(370553) -> cast 370553
# Fire Breath: the rank matches the enemy count up to 4 (rank 1 on one target or more than 4).
when knows(357208) and ready(357208) and in_combat and victim and has_aura(370553) -> cast 357208 victim
when knows(357208) and ready(357208) and in_combat and victim and target_enemies_within(8) == 4 -> cast 357208 victim
when knows(357208) and ready(357208) and in_combat and victim and target_enemies_within(8) == 3 -> cast 357208 victim empower 3
when knows(357208) and ready(357208) and in_combat and victim and target_enemies_within(8) == 2 -> cast 357208 victim empower 2
when knows(357208) and ready(357208) and in_combat and victim -> cast 357208 victim empower 1
# Deep Breath flies to the target's spot (minimum range 15 yards, maximum 50) and burns the enemies on the way: on 2+ enemies.
when knows(357210) and ready(357210) and in_combat and victim and target_distance >= 16 and target_distance <= 45 and target_enemies_within(12) >= 2 -> cast_at 357210 at victim
# Hover (358267) on the move: its aura lets Disintegrate and Living Flame be cast and channelled while moving (aura 330,
# class mask 4), so the evoker keeps its spenders and filler through a walk instead of Azure Strike.
when knows(358267) and ready(358267) and in_combat and victim and is_moving and not has_aura(358267) -> cast 358267 self
# Disintegrate spends the Mass Disintegrate stacks (436336) first; Pyre only on 5+ enemies without them.
when knows(356995) and ready(356995) and in_combat and affordable(356995) and (not is_moving or has_aura(358267)) and has_aura(436336) -> cast 356995
when knows(357211) and ready(357211) and in_combat and victim and affordable(357211) and target_enemies_within(10) >= 5 -> cast 357211 victim
when knows(356995) and ready(356995) and in_combat and affordable(356995) and (not is_moving or has_aura(358267)) -> cast 356995
# Azure Strike is the moving filler without Hover; standing or hovering, Living Flame fills (Azure Strike is only the last
# resort below).
when knows(362969) and ready(362969) and in_combat and victim and is_moving and not has_aura(358267) -> cast 362969 victim
when knows(361469) and ready(361469) and in_combat and victim and affordable(361469) and (not is_moving or has_aura(358267)) -> cast 361469 victim
when knows(362969) and ready(362969) and in_combat and victim -> cast 362969 victim
