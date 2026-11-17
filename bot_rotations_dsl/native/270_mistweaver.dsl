strategy native
spec 270
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/leaving_monk.dsl

# step 0: 116705 Spear Hand Strike
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role == tank` is the same test the deleted switch used.
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(116705) and self_level >= 18 and ready(116705) and victim and in_combat and interruptible_caster -> cast 116705 victim
# step 1: 115203 Fortifying Brew
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(115203) and self_level >= 28 and ready(115203) and in_combat and self_deadly and not has_aura(115203) -> cast 115203 self
when knows(115203) and self_level >= 28 and ready(115203) and in_combat and self_hp_pct <= 35 -> cast 115203 self
# Item 1033: Life Cocoon on the first member a specific timeline ability (a boss ability, or a hit that alone crosses the floor) makes deadly and no claim covers; melee attrition never earns one. The low-HP row below stays as the emergency.
when knows(116849) and ready(116849) -> cast 116849 first(party_members, deadly and deadly_by_ability)
# step 2: 116849 Life Cocoon
# Item 766: on the projected health 2.5 s ahead, not the health now.
when knows(116849) and self_level >= 10 and ready(116849) and target_projected_hp_pct <= 35 -> cast 116849 party_member
# Item 1033: Revival when Bot.Timeline.GroupCooldownMembers members are projected deadly, one per window (party claim); healers have the first call.
when knows(115310) and ready(115310) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 115310
# Item 1033: pre-Renewing Mist: the first member with enemy damage worth 15 percent of its health landing within Bot.Heal.LeadMs (item 995, from Discipline's Power Word: Shield row).
when knows(115151) and ready(115151) -> cast 115151 first(party_members, incoming_pct(lead_absorb) >= 15 and not has_aura(115151))
# Item 1033: top off with Vivify the member projected below 50 percent.
when knows(116670) and ready(116670) and target_projected_hp_pct <= 49 -> cast 116670 party_member
# step 3: 115151 Renewing Mist
when knows(115151) and self_level >= 10 and ready(115151) and not target_aura(115151) and target_hp_pct <= 95 -> cast 115151 party_member
# step 4: 124682 Enveloping Mist
when knows(124682) and self_level >= 10 and ready(124682) and in_combat and not own_aura_up(124682) and not weapon_imbued(124682) and not poison_class_up(124682) and not heal_not_needed(124682) and not dot_still_running(124682) -> cast 124682
# step 5 (item 207): 116670 Vivify - the AoE/cleave heal (Essence Font is not castable in this
# build), 2+ party members at <= 80%, on the party (was a self-cast filler before item 207).
when knows(116670) and self_level >= 4 and ready(116670) and count(party_members, hp_pct <= 80) >= 2 and target_hp_pct <= 80 -> cast 116670 party_member
# step 6: 322109 Touch of Death
when knows(322109) and self_level >= 10 and ready(322109) and in_combat and not own_aura_up(322109) and not weapon_imbued(322109) and not poison_class_up(322109) and not heal_not_needed(322109) and not dot_still_running(322109) -> cast 322109
# step 8: 388193 Jadefire Stomp
when knows(388193) and self_level >= 10 and ready(388193) and in_combat and not own_aura_up(388193) and not weapon_imbued(388193) and not poison_class_up(388193) and not heal_not_needed(388193) and not dot_still_running(388193) -> cast 388193
# step 9: 107428 Rising Sun Kick
when knows(107428) and self_level >= 10 and ready(107428) and in_combat and not own_aura_up(107428) and not weapon_imbued(107428) and not poison_class_up(107428) and not heal_not_needed(107428) and not dot_still_running(107428) -> cast 107428
# step 10: 100784 Blackout Kick
when knows(100784) and self_level >= 2 and ready(100784) and in_combat and not own_aura_up(100784) and not weapon_imbued(100784) and not poison_class_up(100784) and not heal_not_needed(100784) and not dot_still_running(100784) -> cast 100784
# step 11: 101546 Spinning Crane Kick
when knows(101546) and self_level >= 10 and ready(101546) and in_combat and not own_aura_up(101546) and not weapon_imbued(101546) and not poison_class_up(101546) and not heal_not_needed(101546) and not dot_still_running(101546) -> cast 101546
# step 12: 100780 Tiger Palm
when knows(100780) and self_level >= 1 and ready(100780) and in_combat and not own_aura_up(100780) and not weapon_imbued(100780) and not poison_class_up(100780) and not heal_not_needed(100780) and not dot_still_running(100780) -> cast 100780
