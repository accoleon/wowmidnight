strategy native
spec 257
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_priest.dsl

# Midnight 12.1.5 Holy (Method, Maxroll): Prayer of Mending on cooldown, Holy Word: Serenity for
# single-target damage (never sitting on 2 charges), Flash Heal for spikes and to cut Serenity's
# cooldown, Prayer of Healing for group damage. Heal 2060 and the castable Renew are gone from the
# spec. Holy converts no damage to healing: the damage section only runs while no party member is
# hurt or under attack and the bot has 30 percent mana. The priest heals from a ranged spot; Holy Nova
# (12 yd around the priest) is cast only while it escapes a hazard and only instants can start.
# step 0: 15487 Silence
when knows(15487) and self_level >= 26 and ready(15487) and victim and in_combat and interruptible_caster -> cast 15487 victim
# step 1: 19236 Desperate Prayer - the personal defensive on the bot's own deadly projection, then the HP threshold.
when knows(19236) and self_level >= 10 and ready(19236) and in_combat and self_deadly and not has_aura(19236) -> cast 19236 self
when knows(19236) and self_level >= 10 and ready(19236) and in_combat and self_hp_pct <= 35 -> cast 19236 self
# step 2: 47788 Guardian Spirit on the first member a specific timeline ability makes deadly and no claim covers; then on a member projected at or below 25 percent.
when knows(47788) and ready(47788) -> cast 47788 first(party_members, deadly and deadly_by_ability)
when knows(47788) and ready(47788) and in_combat and target_projected_hp_pct <= 25 -> cast 47788 party_member
# step 3: 64843 Divine Hymn when Bot.Timeline.GroupCooldownMembers members are projected deadly, one per window (party claim).
when knows(64843) and ready(64843) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 64843
# A raid cooldown on the raid's damage taken: an encounter's raid damage event (raid_cooldown_window, the boss
# timeline's window after the event), or five or more members at 70 percent or less in a raid of ten or more
# (a boss's raid-wide damage over time, as raid healers press theirs once its stacks have built up), one per window (party claim).
when knows(64843) and ready(64843) and in_combat and group_members >= 10 and (raid_cooldown_window or count(party_members, hp_pct <= 70) >= 5) and not group_cooldown_claimed -> cast 64843
# The healer's dispel (Purify) on a party member carrying a debuff it removes; an encounter's carried aura waits
# for its drop spot (BotEncounter::DispelHeld).
when knows(527) and ready(527) and in_combat and dispel_candidate(1) -> cast 527 dispel_candidate(1)
# step 4: 2050 Holy Word: Serenity - the single-target heal: a member projected below 60 percent or at 65 percent, and any hurt member at 85 percent once both charges are banked.
when knows(2050) and ready(2050) and in_combat and target_projected_hp_pct <= 59 -> cast 2050 party_member
when knows(2050) and ready(2050) and target_hp_pct <= 65 -> cast 2050 party_member
when knows(2050) and ready(2050) and charges(2050) >= 2 and target_hp_pct <= 85 -> cast 2050 party_member
# step 5: 33076 Prayer of Mending on cooldown on the tank (it jumps to the next member it heals).
when knows(33076) and ready(33076) and in_combat and group_tank -> cast 33076 group_tank
when knows(33076) and ready(33076) and in_combat and target_hp_pct <= 95 -> cast 33076 party_member
# step 6: Flash Heal 2061 on a member projected below 50 percent (the spike heal).
when knows(2061) and ready(2061) and target_projected_hp_pct <= 49 -> cast 2061 party_member
# step 7: group damage - Holy Word: Sanctify 34861, Circle of Healing 204883, then Prayer of Healing 596 (3+ members at 80 percent; Prayer of Healing at 75).
when knows(34861) and ready(34861) and count(party_members, hp_pct <= 80) >= 3 and target_hp_pct <= 80 -> cast 34861 party_member
when knows(204883) and ready(204883) and count(party_members, hp_pct <= 80) >= 3 and target_hp_pct <= 80 -> cast 204883 party_member
when knows(596) and ready(596) and count(party_members, hp_pct <= 75) >= 3 and target_hp_pct <= 75 -> cast 596 party_member
# step 8: a Surge of Light 114255 charge makes Flash Heal instant at half cost - spent on any member at 85 percent.
when knows(2061) and ready(2061) and has_aura(114255) and target_hp_pct <= 85 -> cast 2061 party_member
# step 9: Flash Heal (sustained tank damage; each cast cuts Serenity by 6 s): at 80 percent with half the mana, 70 percent with a quarter, 45 percent below that.
when knows(2061) and ready(2061) and self_mana_pct >= 50 and target_hp_pct <= 80 -> cast 2061 party_member
when knows(2061) and ready(2061) and self_mana_pct >= 25 and target_hp_pct <= 70 -> cast 2061 party_member
when knows(2061) and ready(2061) and target_hp_pct <= 45 -> cast 2061 party_member
# step 10: escaping a hazard - only instants start (the engine holds back cast-time spells), so pick the
# instant that helps: Holy Nova when 2+ members within 12 yd need healing; with nobody to heal, Holy
# Word: Chastise, Holy Fire made instant by Empyreal Blaze 372617, Shadow Word: Pain where it is missing,
# then Holy Nova at 3+ enemies within 12 yd.
when knows(132157) and ready(132157) and in_combat and hazard_escaping and count(party_members, hp_pct <= 85 and distance <= 12) >= 2 -> cast 132157
when knows(88625) and ready(88625) and victim and in_combat and hazard_escaping and count(party_members, hp_pct < 90 or incoming_pct(lead_heal) >= 10) == 0 -> cast 88625 victim
when knows(14914) and ready(14914) and victim and in_combat and hazard_escaping and has_aura(372617) and count(party_members, hp_pct < 90 or incoming_pct(lead_heal) >= 10) == 0 -> cast 14914 victim
when knows(589) and ready(589) and in_combat and hazard_escaping and not dot_still_running(589) and count(party_members, hp_pct < 90 or incoming_pct(lead_heal) >= 10) == 0 -> cast 589
when knows(132157) and ready(132157) and in_combat and hazard_escaping and enemies_within(12) >= 3 and count(party_members, hp_pct < 90 or incoming_pct(lead_heal) >= 10) == 0 -> cast 132157
# step 11: 21562 Power Word: Fortitude
when knows(21562) and self_level >= 6 and ready(21562) and any(party_members, hp_pct > 0 and distance <= 40 and not has_aura(21562)) and not weapon_imbued(21562) and not poison_class_up(21562) and not heal_not_needed(21562) and not dot_still_running(21562) -> cast 21562
# Damage (steps 12-15): only while no party member is below 90 percent or has enemy damage worth 10 percent of its
# health landing within Bot.Heal.LeadMs, and the bot has 30 percent mana.
# step 12: 14914 Holy Fire on cooldown (it replaces Shadow Word: Pain when talented).
when knows(14914) and ready(14914) and victim and in_combat and self_mana_pct >= 30 and count(party_members, hp_pct < 90 or incoming_pct(lead_heal) >= 10) == 0 -> cast 14914 victim
# step 13: 88625 Holy Word: Chastise on cooldown (Empyreal Blaze makes the next Holy Fires instant).
when knows(88625) and ready(88625) and victim and in_combat and self_mana_pct >= 30 and count(party_members, hp_pct < 90 or incoming_pct(lead_heal) >= 10) == 0 -> cast 88625 victim
# step 14: 589 Shadow Word: Pain when Holy Fire is not talented.
when knows(589) and not knows(14914) and ready(589) and in_combat and not dot_still_running(589) and self_mana_pct >= 30 and count(party_members, hp_pct < 90 or incoming_pct(lead_heal) >= 10) == 0 -> cast 589
# step 15: 585 Smite (each cast cuts Holy Word: Chastise by 4 s).
when knows(585) and ready(585) and victim and in_combat and self_mana_pct >= 30 and count(party_members, hp_pct < 90 or incoming_pct(lead_heal) >= 10) == 0 -> cast 585 victim
