strategy native
spec 257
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
# Item 1033: Guardian Spirit on the first member a specific timeline ability (a boss ability, or a hit that alone crosses the floor) makes deadly and no claim covers; melee attrition never earns one. The low-HP row below stays as the emergency.
when knows(47788) and ready(47788) -> cast 47788 first(party_members, deadly and deadly_by_ability)
# step 1b: 47788 Guardian Spirit
# Item 766: the emergency external on a falling projection - the member whose health 2.5 s ahead is at or below 25 percent.
when knows(47788) and ready(47788) and in_combat and target_projected_hp_pct <= 25 -> cast 47788 party_member
# Item 1033: Divine Hymn when Bot.Timeline.GroupCooldownMembers members are projected deadly, one per window (party claim); healers have the first call.
when knows(64843) and ready(64843) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 64843
# Item 1033: pre-Renew: the first member with enemy damage worth 15 percent of its health landing within Bot.Heal.LeadMs (item 995, from Discipline's Power Word: Shield row).
when knows(139) and ready(139) -> cast 139 first(party_members, incoming_pct(lead_absorb) >= 15 and not has_aura(139))
# Item 1033: top off with Flash Heal the member projected below 50 percent.
when knows(2061) and ready(2061) and target_projected_hp_pct <= 49 -> cast 2061 party_member
# step 2: 139 Renew
when knows(139) and self_level >= 10 and ready(139) and not target_aura(139) and target_hp_pct <= 90 -> cast 139 party_member
# step 3: 33076 Prayer of Mending
when knows(33076) and self_level >= 11 and ready(33076) and target_hp_pct <= 80 -> cast 33076 party_member
# step 3b (item 207): Circle of Healing - the instant AoE heal, 3+ party members at <= 80%.
when knows(204883) and self_level >= 10 and ready(204883) and count(party_members, hp_pct <= 80) >= 3 and target_hp_pct <= 80 -> cast 204883 party_member
# step 3c (item 207): Prayer of Healing - the cast AoE heal, 3+ party members at <= 80%.
when knows(596) and self_level >= 10 and ready(596) and count(party_members, hp_pct <= 80) >= 3 and target_hp_pct <= 80 -> cast 596 party_member
# step 4: 2061 Flash Heal
when knows(2061) and self_level >= 10 and ready(2061) and target_hp_pct <= 60 -> cast 2061 party_member
# step 5: 21562 Power Word: Fortitude
when knows(21562) and self_level >= 6 and ready(21562) and in_combat and not own_aura_up(21562) and not weapon_imbued(21562) and not poison_class_up(21562) and not heal_not_needed(21562) and not dot_still_running(21562) -> cast 21562
# step 6: 589 Shadow Word: Pain
when knows(589) and self_level >= 10 and ready(589) and in_combat and not own_aura_up(589) and not weapon_imbued(589) and not poison_class_up(589) and not heal_not_needed(589) and not dot_still_running(589) -> cast 589
# step 7: 132157 Holy Nova
when knows(132157) and self_level >= 31 and ready(132157) and in_combat and not own_aura_up(132157) and not weapon_imbued(132157) and not poison_class_up(132157) and not heal_not_needed(132157) and not dot_still_running(132157) -> cast 132157
# step 8: 88625 Holy Word: Chastise
when knows(88625) and self_level >= 10 and ready(88625) and in_combat and not own_aura_up(88625) and not weapon_imbued(88625) and not poison_class_up(88625) and not heal_not_needed(88625) and not dot_still_running(88625) -> cast 88625
# step 9: 585 Smite
when knows(585) and self_level >= 1 and ready(585) and in_combat and not own_aura_up(585) and not weapon_imbued(585) and not poison_class_up(585) and not heal_not_needed(585) and not dot_still_running(585) -> cast 585
