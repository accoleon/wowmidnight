# Shared out-of-combat recovery (roadmap item 471, P1), spliced into every native and voidspark
# spec row by its `include _shared/recovery.dsl` line. Rules only: no directive, no nested include.
#
# Standing up (roadmap item 669): once the bot is ready_for_combat (the spec's `ready` condition) a
# Recuperate channel or a food / drink aura is the only thing still holding it, so this rule ends
# the channel and stands the bot up from the aura; the target block's `rest ready` then releases.
when not in_combat and resting and ready_for_combat and (has_aura(1231418) or eating or drinking) -> cancel_channel
#
# Consumables (roadmap item 666, 471 Phase 2). `use_item <category>` uses the strongest usable item
# of the category in the bags on the bot itself and falls through when there is none (empty bags,
# cooldown, the item's aura already up). The rest gate decides when to hold, these rules what to use
# (user 2026-10-16 'Rest gate stops, DSL acts'); thresholds are rule constants (user 2026-10-16).
# Food under the 80 engage line and drink both come before Recuperate: their auras break only on
# standing, and Recuperate casts while sitting, so eating first and then casting it stacks both
# heals, while any item use removes the Recuperate heal aura 1231418 (its ItemUse interrupt flag) and
# its channel holds the whole rotation for 10 s (`eating` is any health-regen aura but that heal). Drink
# below 60 mana only inside a target block's rest (`resting`: its `rest ready` rule then holds while
# the drink aura lasts); a bot that walks on breaks the aura and wastes the item. Neither sits down
# with a hostile inside 15 yd: damage breaks the aura too (user 2026-10-18 'enemies_within(15) == 0').
# Neither re-fires while a food / drink aura holds (`not eating` / `not drinking`: any health-regen /
# mana-regen aura, whichever rule or item put it up): a combined food-and-drink item covers both rules,
# and a second item on top of it is wasted.
when not in_combat and not is_moving and (resting or not movement_is_mounted) and self_hp_pct < 80 and not eating and enemies_within(15) == 0 -> use_item food
when not in_combat and not is_moving and resting and self_mana_pct < 60 and not drinking and enemies_within(15) == 0 -> use_item drink
# Inside an instance the run's own regroup holds the bot still between pulls and `resting` (a quest-run state) never
# holds, so the drink rule also fires there: standing, nothing hostile within 15 yd, below 90 percent mana. The run
# holds its next pull while a healer is under its `ready` line (BotDungeonMgr::HealerReadyHolds), so the drink fills
# that wait.
when not in_combat and not is_moving and is_in_instance and not movement_is_mounted and self_mana_pct < 90 and not drinking and enemies_within(15) == 0 -> use_item drink
#
# Recuperate 1231411 is granted to every class by skill line 2727 (never a character_spell row) and
# heals 5 % per second for 10 s through aura 1231418 (user-verified on live, item 514). The line is
# the target blocks' rest entry line (`self_hp_pct < 80`, `_targeting/`): below it the target layer already holds
# the bot still, so Recuperate fills that wait. Standing only - movement breaks it. Mounted only when
# the rest gate holds (`resting`, the cast dismounts and the pull would anyway): a bot travelling
# mounted regenerates naturally and stopping it to cast wastes the trip (user 2026-10-16).
# The cast also leaves a 30 s dummy aura 1231411 that blocks a recast (SpellAuraRestrictions
# ExcludeCasterAuraSpell) until the bot steps out of its 2 yd campfire area-trigger 38187; damage
# drops the heal aura 1231418 but not it, so the rule waits it out instead of failing
# CASTER_AURASTATE every tick (item 471 run 6).
when not in_combat and not is_moving and (resting or not movement_is_mounted) and self_hp_pct < 80 and knows(1231411) and ready(1231411) and not has_aura(1231418) and not has_aura(1231411) -> cast 1231411 self
# In-combat emergency (user 2026-10-18 'HS<35, potion<25'): a healthstone first (no potion
# cooldown), then the strongest heal potion; a mana potion at 20 % mana for a mana user (heal and
# mana potions share one cooldown, so the engine's fall-through keeps them apart).
when in_combat and self_hp_pct < 35 -> use_item healthstone
when in_combat and self_hp_pct < 25 -> use_item heal_potion
when in_combat and self_mana_pct < 20 -> use_item mana_potion
