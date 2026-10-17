# Shared out-of-combat recovery (roadmap item 471, P1), spliced into every native and voidspark
# spec row by its `include _shared/recovery.dsl` line. Rules only: no directive, no nested include.
#
# Recuperate 1231411 is granted to every class by skill line 2727 (never a character_spell row) and
# heals 5 % per second for 10 s through aura 1231418 (user-verified on live, item 514). The line is
# the questing engage line (Bot.Questing.EngageHealthPct = 80): below it the rest gate already holds
# the bot still, so Recuperate fills that wait. Standing only - movement breaks it. Mounted only when
# the rest gate holds (`resting`, the cast dismounts and the pull would anyway): a bot travelling
# mounted regenerates naturally and stopping it to cast wastes the trip (user 2026-10-16).
# The cast also leaves a 30 s dummy aura 1231411 that blocks a recast (SpellAuraRestrictions
# ExcludeCasterAuraSpell); damage drops the heal aura 1231418 but not it, so the rung waits it out
# instead of failing CASTER_AURASTATE every tick (item 471 run 6).
when not in_combat and not is_moving and (resting or not movement_is_mounted) and self_hp_pct < 80 and knows(1231411) and ready(1231411) and not has_aura(1231418) and not has_aura(1231411) -> cast 1231411 self
