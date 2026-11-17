strategy native
spec 256
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/leaving_priest.dsl

# step 0: 15487 Silence
when knows(15487) and self_level >= 26 and ready(15487) and victim and in_combat and interruptible_caster -> cast 15487 victim
# step 1: 19236 Desperate Prayer
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(19236) and self_level >= 10 and ready(19236) and in_combat and self_deadly and not has_aura(19236) -> cast 19236 self
when knows(19236) and self_level >= 10 and ready(19236) and in_combat and self_hp_pct <= 35 -> cast 19236 self
# Item 1033: Pain Suppression on the first member a specific timeline ability (a boss ability, or a hit that alone crosses the floor) makes deadly and no claim covers; melee attrition never earns one. The low-HP row below stays as the emergency.
when knows(33206) and ready(33206) -> cast 33206 first(party_members, deadly and deadly_by_ability)
# Item 1033: Power Word: Barrier when Bot.Timeline.GroupCooldownMembers members are projected deadly, one per window (party claim); healers have the first call.
when knows(62618) and ready(62618) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 62618
# step 1b: 33206 Pain Suppression
# Item 766: the emergency external on a falling projection - the member whose health 2.5 s ahead is at or below 30 percent.
when knows(33206) and ready(33206) and in_combat and target_projected_hp_pct <= 30 -> cast 33206 party_member
# step 1c: 17 Power Word: Shield before a predicted hit
# Item 1033: no `in_combat` guard - a healer whose tank alone is engaged is not itself in combat. Item 995: the first party member, shield not up, with enemy casts landing within Bot.Heal.LeadMs.Absorb worth 15 percent of its health - the tank about to take a Shadow Bolt, not only the lowest member.
when knows(17) and self_level >= 10 and ready(17) -> cast 17 first(party_members, incoming_pct(lead_absorb) >= 15 and not has_aura(17))
# step 1d: 194509 Power Word: Radiance before a predicted AoE
# Item 995: 3+ party members each with 10 percent of their health landing within Bot.Heal.LeadMs.Heal.
when knows(194509) and self_level >= 10 and ready(194509) and in_combat and count(party_members, incoming_pct(lead_heal) >= 10) >= 3 -> cast 194509 first(party_members, incoming_pct(lead_heal) >= 10)
# Item 1033: top off with Flash Heal the member projected below 50 percent.
when knows(2061) and ready(2061) and target_projected_hp_pct <= 49 -> cast 2061 party_member
# step 2: 17 Power Word: Shield
when knows(17) and self_level >= 10 and ready(17) and not target_aura(17) and target_hp_pct <= 85 -> cast 17 party_member
# step 3: 139 Renew
when knows(139) and self_level >= 10 and ready(139) and not target_aura(139) and target_hp_pct <= 90 -> cast 139 party_member
# step 3b (item 207): Power Word: Radiance - the AoE heal, 3+ party members at <= 80%.
# (`knows(194509)` holds because Bot.Rotation.LearnSpells, default 1, teaches a bot the spells
# of its selected rotation - the bot never visits a class trainer, so `character_spell` alone is
# not the runtime spellbook.)
when knows(194509) and self_level >= 10 and ready(194509) and count(party_members, hp_pct <= 80) >= 3 and target_hp_pct <= 80 -> cast 194509 party_member
# step 4: 2061 Flash Heal
when knows(2061) and self_level >= 10 and ready(2061) and target_hp_pct <= 60 -> cast 2061 party_member
# step 5: 21562 Power Word: Fortitude
when knows(21562) and self_level >= 6 and ready(21562) and in_combat and not own_aura_up(21562) and not weapon_imbued(21562) and not poison_class_up(21562) and not heal_not_needed(21562) and not dot_still_running(21562) -> cast 21562
# step 6: 589 Shadow Word: Pain
when knows(589) and self_level >= 10 and ready(589) and in_combat and not own_aura_up(589) and not weapon_imbued(589) and not poison_class_up(589) and not heal_not_needed(589) and not dot_still_running(589) -> cast 589
# step 7: 8092 Mind Blast
when knows(8092) and self_level >= 10 and ready(8092) and in_combat and not own_aura_up(8092) and not weapon_imbued(8092) and not poison_class_up(8092) and not heal_not_needed(8092) and not dot_still_running(8092) -> cast 8092
# step 8: 47540 Penance
when knows(47540) and self_level >= 11 and ready(47540) and victim and in_combat -> cast 47540 victim
# step 9: 585 Smite
when knows(585) and self_level >= 1 and ready(585) and in_combat and not own_aura_up(585) and not weapon_imbued(585) and not poison_class_up(585) and not heal_not_needed(585) and not dot_still_running(585) -> cast 585
# step 10: 32379 Shadow Word: Death
when knows(32379) and self_level >= 14 and ready(32379) and in_combat and not own_aura_up(32379) and not weapon_imbued(32379) and not poison_class_up(32379) and not heal_not_needed(32379) and not dot_still_running(32379) -> cast 32379
# step 11: 132157 Holy Nova
when knows(132157) and self_level >= 31 and ready(132157) and in_combat and not own_aura_up(132157) and not weapon_imbued(132157) and not poison_class_up(132157) and not heal_not_needed(132157) and not dot_still_running(132157) -> cast 132157
