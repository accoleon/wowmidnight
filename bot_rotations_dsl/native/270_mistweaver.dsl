strategy native
spec 270
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0
posture melee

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
# Item 1073: the Midnight Mythic+ priority of the Maxroll Mistweaver guide - melee healing: the monk
# stands in melee the whole pull (`posture melee`), its kicks heal through Ancient Teachings / Jadefire
# Teachings / Way of the Crane. Every row is gated by knows(), so either hero tree and a leveling monk
# play the rows they have.
# Thunder Focus Tea on cooldown (its next Rising Sun Kick or Enveloping Mist is empowered).
when knows(116680) and ready(116680) and in_combat and victim and not has_aura(116680) -> cast 116680 self
# Rising Sun Kick on cooldown.
when knows(107428) and ready(107428) and victim and in_combat -> cast 107428 victim
# Mana Tea when mana runs low.
when knows(115294) and ready(115294) and in_combat and self_mana_pct <= 60 and aura_stacks(115867) >= 1 -> cast 115294 self
when knows(115869) and ready(115869) and in_combat and self_mana_pct <= 60 -> cast 115869 self
# Spinning Crane Kick at 4+ enemies in reach.
when knows(101546) and ready(101546) and in_combat and enemies_within(8) >= 4 -> cast 101546
# Renewing Mist on cooldown, on a member without it (spending charges keeps them from capping).
when knows(115151) and ready(115151) and in_combat -> cast 115151 first(party_members, alive and not has_aura(115151))
# Enveloping Mist under Thunder Focus Tea: the instant spot heal.
when knows(124682) and ready(124682) and has_aura(116680) and target_projected_hp_pct < 70 -> cast 124682 party_member
# Sheilun's Gift / Vivify on the hurt member.
when knows(399491) and ready(399491) and target_projected_hp_pct < 80 -> cast 399491 party_member
when knows(205406) and ready(205406) and target_projected_hp_pct < 80 -> cast 205406 party_member
when knows(116670) and ready(116670) and target_projected_hp_pct < 85 -> cast 116670 party_member
# Enveloping Mist: the spot heal on a member below 60% without it.
when knows(124682) and ready(124682) and target_projected_hp_pct < 60 and not target_aura(124682) -> cast 124682 party_member
# step 6: 322109 Touch of Death
when knows(322109) and self_level >= 10 and ready(322109) and victim and in_combat -> cast 322109 victim
# Blackout Kick on Teachings of the Monastery (202090) stacks.
when knows(100784) and ready(100784) and victim and in_combat and aura_stacks(202090) >= 3 -> cast 100784 victim
# Tiger Palm: the filler.
when knows(100780) and ready(100780) and victim and in_combat -> cast 100780 victim
# Blackout Kick without stacks, before Tiger Palm is learned.
when knows(100784) and ready(100784) and victim and in_combat -> cast 100784 victim
