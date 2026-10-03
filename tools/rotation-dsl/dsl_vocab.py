"""The rotation DSL's *declared* gate vocabulary (roadmap items 264/268).

One home for the gate table both importers emit against and `dslcheck.py` validates:
`GATES[name] = (kind, arity)`. It is declared vocabulary, not the authority - the engine's own
`GATES[]` in `BotRotationMgr.cpp` is, and `dslcheck.py --check-engine` re-reads it and reports
every name the two sides disagree about, so this table cannot drift silently.

`tools/voidspark-compiler/compile_voidspark.py` depends on this module for the Voidspark APL family;
the native SBA rows were imported once by a tool retired on 2026-10-03 and archived under
`docs/history/retired-rotation-compiler-2026-10-03/`. This module depends on nothing but the standard
library, and in particular never on an importer.
"""

from __future__ import annotations

# --------------------------------------------------------------------------------------------
# The gate vocabulary the importers are *expected* to need. A gate an importer emits that is not
# listed here is still emitted by the Voidspark mapper - it is reported as engine surface to add
# (roadmap item 264: "add whatever the family demands") - so this table is documentation plus the
# one place the C++ evaluator is specified from.
# --------------------------------------------------------------------------------------------
GATES: dict[str, tuple[str, int]] = {
    # self / combat
    "in_combat": ("bool", 0),
    "is_alive": ("bool", 0),
    "self_hp_pct": ("int", 0),
    "is_moving": ("bool", 0),
    "has_pet": ("bool", 0),
    "self_dispellable": ("bool", 0),
    "map_id": ("int", 0),
    "aoe_preference": ("int", 0),
    "role": ("int", 0),
    "can_cast_while_moving": ("bool", 0),
    "last_cast_spell_id": ("int", 0),
    "self_guid": ("int", 0),
    "self_pos_x": ("int", 0),
    "self_pos_y": ("int", 0),
    "self_pos_z": ("int", 0),
    "power": ("int", 1),
    "power_pct": ("int", 1),
    "max_power": ("int", 1),
    "knows": ("bool", 1),
    "ready": ("bool", 1),
    "has_aura": ("bool", 1),
    "aura_stacks": ("int", 1),
    "find_aura": ("bool", 1),
    "has_mechanic": ("bool", 1),
    "buffs_on_self": ("int", 0),
    # enemies
    "enemies_within": ("int", 1),
    "attackers": ("int", 0),
    "fightable_attackers": ("int", 0),
    "alive_nearby_enemies": ("int", 0),
    "alive_attackers": ("int", 0),
    "attacker_max_hp": ("int", 0),
    "enemy_without_my_aura": ("bool", 1),
    # target
    "victim": ("ptr", 0),
    "victim_info": ("ptr", 0),
    "victim_hp": ("int", 0),
    "victim_max_hp": ("int", 0),
    "target_dispellable": ("bool", 0),
    "interruptible_caster": ("ptr", 0),
    "kick_target": ("ptr", 0),
    "untaunted_enemy": ("ptr", 0),
    # group
    "group_tank": ("ptr", 0),
    "group_members": ("int", 0),
    "group_lowest_hp_pct": ("int", 0),
    "lowest_hp_on_map": ("ptr", 0),
    "dead_member": ("ptr", 0),
    "dead_member_priority": ("ptr", 0),
    "dispel_candidate": ("ptr", 0),
    "lowest_mana_caster": ("ptr", 0),
    # ---------------------------------------------------------------------------------------
    # The `native` ladder's own surface (roadmap item 266, follow-on 2: `bot_rotation` +
    # `bot_rotation_condition` re-expressed as DSL rows).  One gate per native column - the
    # emitter (retired 2026-10-03; archived under `docs/history/retired-rotation-compiler-2026-10-03/`)
    # refused rather than emitting a predicate this table does not declare.  The comparing gates are
    # value gates: the emitter always spells the comparison out (`self_hp_pct <= 35`), never a bare
    # boolean.
    # ---------------------------------------------------------------------------------------
    "self_level": ("int", 0),                 # `bot_rotation`.`min_level`
    "self_aura_remaining": ("int", 1),        # `self_aura_remaining_max_ms` (ms on the bot's aura)
    "self_power": ("int", 0),                 # `min_power` / `max_power` (the bot's primary power)
    "target_hp_pct": ("int", 0),              # `target_hp_max` / `target_hp_min` (the step's target)
    "target_aura": ("bool", 1),               # `target_aura` (`target_aura_missing` = `not target_aura(id)`)
    "target_aura_stacks": ("int", 1),         # `target_aura_stacks`
    "target_aura_remaining": ("int", 1),      # `target_aura_remaining_max_ms`
    "target_enemies_within": ("int", 1),      # `min_targets` / `max_targets` / `pile_targets` (hostiles
                                              # within N yards of the step's target)
    "target_distance": ("int", 0),            # `min_range` (yards to the step's target)
    # A step with no `bot_rotation_condition` row takes the engine's own derived default
    # (`BotRotationMgr.cpp`: `DefaultGatesPass` / `DefaultGateResult`).  Each gate below is one
    # of those decisions, and each folds the spell-data half of its clause (is the spell
    # positive? a heal? a periodic-damage spell? does it apply a weapon enchant? a rogue
    # poison?) so that one AND-set of `not <gate>(id)` expresses both the positive and the
    # negative branch the engine takes.
    "own_aura_up": ("bool", 1),               # DefaultGateResult::OwnAuraUp
    "weapon_imbued": ("bool", 1),             # DefaultGateResult::WeaponImbued
    "poison_class_up": ("bool", 1),           # DefaultGateResult::PoisonAlreadyUp
    "heal_not_needed": ("bool", 1),           # DefaultGateResult::HealNotNeeded (>= 90 % hp)
    "dot_still_running": ("bool", 1),         # DefaultGateResult::DotStillRunning
    # pvp
    "in_battleground": ("bool", 0),
    "in_arena": ("bool", 0),
    "under_player_attack": ("bool", 0),
}
