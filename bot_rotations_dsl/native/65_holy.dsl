strategy native
spec 65
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0
posture melee

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_paladin.dsl

# 1. Devotion Aura 465 stays up in and out of combat: the paladin aura is a permanent self-buff that a
#    death or a cancelled aura removes, and nothing else in this rotation recasts it.
when knows(465) and ready(465) and not has_aura(465) -> cast 465 self

# step 0: 96231 Rebuke
# Roadmap item 269: the peel. The engine's class-taunt switch is gone - this is the tank's own
# taunt spell, *discovered* from the class's ability data (the DSL token `taunt`) rather
# than named here, and `role == tank` is the same test the deleted switch used.
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
when knows(96231) and self_level >= 27 and ready(96231) and victim and in_combat and interruptible_caster -> cast 96231 victim
# step 1: 498 Divine Protection
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(498) and self_level >= 26 and ready(498) and in_combat and self_deadly and not has_aura(498) -> cast 498 self
when knows(498) and self_level >= 26 and ready(498) and in_combat and self_hp_pct <= 35 -> cast 498 self
# Item 1033: Blessing of Sacrifice on the first member a specific timeline ability (a boss ability, or a hit that alone crosses the floor) makes deadly and no claim covers; melee attrition never earns one. The low-HP row below stays as the emergency.
when knows(6940) and ready(6940) -> cast 6940 first(party_members, deadly and deadly_by_ability and not is_self)
# Item 1033: Aura Mastery when Bot.Timeline.GroupCooldownMembers members are projected deadly, one per window (party claim); healers have the first call.
when knows(31821) and ready(31821) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 31821
# A raid cooldown on the raid's damage taken: an encounter's raid damage event (raid_cooldown_window, the boss
# timeline's window after the event), or five or more members at 70 percent or less in a raid of ten or more
# (a boss's raid-wide damage over time, as raid healers press theirs once its stacks have built up), one per window (party claim).
when knows(31821) and ready(31821) and in_combat and group_members >= 10 and (raid_cooldown_window or count(party_members, hp_pct <= 70) >= 5) and not group_cooldown_claimed -> cast 31821
# The healer's dispel (Cleanse) on a party member carrying a debuff it removes; an encounter's carried aura waits
# for its drop spot (BotEncounter::DispelHeld).
when knows(4987) and ready(4987) and in_combat and dispel_magic_disease_poison -> cast 4987 dispel_magic_disease_poison
# step 1b: 6940 Blessing of Sacrifice
# Item 766: on the tank (the blessing cannot be cast on the paladin itself), when the tank's health
# 2.5 s ahead is at or below 30 percent and the paladin is above 80 percent.
when knows(6940) and ready(6940) and in_combat and self_hp_pct > 80 and group_tank and target_projected_hp_pct <= 30 -> cast 6940 group_tank
# step 2: 633 Lay on Hands
when knows(633) and self_level >= 14 and ready(633) and in_combat and target_hp_pct <= 25 -> cast 633 party_member
# step 5: 31884 Avenging Wrath / 216331 Avenging Crusader, on cooldown in combat (retail Holy casts Avenging Wrath
# 0.52 times per minute, on its cooldown). Item 1118: no Tyr's Deliverance 200652 row (no talent tree carries it).
when knows(31884) and ready(31884) and in_combat and not has_aura(31884) -> cast 31884 self
when knows(216331) and self_level >= 10 and ready(216331) and in_combat and not has_aura(216331) -> cast 216331 self
# Item 1073: the Midnight dungeon priority of the Method and Maxroll Holy Paladin guides. The paladin
# stands in melee the whole pull (`posture melee`). Heal rows come first while a member's projected
# health is below 95%; the damage rows that compete with a heal for Holy Power or a Holy Shock charge
# wait until the party is topped off (group_lowest_hp_pct >= 85). Every row is gated by knows(), so the
# Zygor build of either hero tree (Herald of the Sun: Eternal Flame; Lightsmith: Word of Glory) and a
# leveling paladin play the rows they have.
# Item 1033: pre-Holy Shock: the first member with enemy damage worth 15 percent of its health landing within Bot.Heal.LeadMs (item 995, from Discipline's Power Word: Shield row).
when knows(20473) and ready(20473) -> cast 20473 first(party_members, incoming_pct(lead_heal) >= 15)
# Light of Dawn: 5 Holy Power, 3+ hurt members inside its 15 yd radius around the paladin.
when knows(85222) and ready(85222) and power(9) >= 5 and count(party_members, hp_pct < 95 and distance <= 15) >= 3 -> cast 85222
# Eternal Flame (Herald of the Sun) / Word of Glory at 5 Holy Power on the hurt member.
when knows(156322) and ready(156322) and power(9) >= 5 and target_projected_hp_pct < 95 -> cast 156322 party_member
when knows(85673) and ready(85673) and power(9) >= 5 and target_projected_hp_pct < 95 -> cast 85673 party_member
# Divine Toll (Herald of the Sun; under Lightsmith, Holy Armaments takes the Divine Toll button, item 1117): heal-only minor cooldown, on a party member when 3+ members are hurt (item 1118: no Holy Prism 114165
# row, the 12.1.5 Holy build has no Holy Prism).
when not knows(432459) and knows(375576) and ready(375576) and in_combat and count(party_members, hp_pct < 90) >= 3 and target_projected_hp_pct < 90 -> cast 375576 party_member
when knows(304971) and ready(304971) and in_combat and count(party_members, hp_pct < 90) >= 3 and target_projected_hp_pct < 90 -> cast 304971 party_member
# Flash of Light on an Infusion of Light proc (54149).
when knows(19750) and ready(19750) and has_aura(54149) and target_projected_hp_pct < 95 -> cast 19750 party_member
# Holy Shock on the hurt member (below 90 percent).
when knows(20473) and ready(20473) and target_projected_hp_pct < 90 -> cast 20473 party_member
# Flash of Light: the emergency heal.
when knows(19750) and ready(19750) and target_projected_hp_pct < 50 -> cast 19750 party_member
# The Holy Power spenders at 3+.
when knows(85222) and ready(85222) and power(9) >= 3 and count(party_members, hp_pct < 90 and distance <= 15) >= 3 -> cast 85222
when knows(156322) and ready(156322) and power(9) >= 3 and target_projected_hp_pct < 85 -> cast 156322 party_member
when knows(85673) and ready(85673) and power(9) >= 3 and target_projected_hp_pct < 85 -> cast 85673 party_member
# Holy Light (7 percent mana, 32.5 spell power, 2 s) is the situational big heal: a member projected below 75 percent
# with 30 percent mana while Holy Shock is on cooldown and no Infusion of Light is up (a plain Flash of Light would not lift
# the member fast enough), and any member projected below 60 percent with 40 percent mana. Flash of Light (0.6 percent mana)
# tops a member up from below 90 percent projected. Item 1129.
when knows(82326) and ready(82326) and in_combat and self_mana_pct >= 30 and target_projected_hp_pct < 75 and not ready(20473) and not has_aura(54149) -> cast 82326 party_member
when knows(82326) and ready(82326) and in_combat and self_mana_pct >= 40 and target_projected_hp_pct < 60 -> cast 82326 party_member
when knows(19750) and ready(19750) and in_combat and target_projected_hp_pct < 90 -> cast 19750 party_member
# step 10: 53563 Beacon of Light, on a tank, recast only while no tank carries it: one beacon moves between two tanks,
# so "a tank lacks it" recast it every global cooldown in a two-tank raid.
when knows(53563) and self_level >= 16 and ready(53563) and any(party_members, role == tank) and not any(party_members, role == tank and has_aura(53563)) -> cast 53563 first(party_members, role == tank)
# Item 1117: Holy Armaments (Lightsmith), whenever ready in combat (2 shared charges, 60 s), above the damage rows. The
# talent teaches Holy Bulwark 432459; after a Holy Bulwark the Holy Armament Override 432478 turns the button into Sacred
# Weapon 432472 until a Sacred Weapon turns it back, so the rows cast 432459 and the engine casts what the button casts
# now (ready() reads the same override). Holy Bulwark on the tank; Sacred Weapon on a damage member, else the paladin.
when knows(432459) and ready(432459) and in_combat and not has_aura(432478) and group_tank -> cast 432459 group_tank
when knows(432459) and ready(432459) and in_combat and has_aura(432478) and any(party_members, role == damage) -> cast 432459 first(party_members, role == damage)
when knows(432459) and ready(432459) and in_combat and has_aura(432478) -> cast 432459 self
# Damage while no member is below 85 percent: Shield of the Righteous (it returns mana: item 1129) at 5 Holy Power (415091 is Holy's override of 53600).
when knows(415091) and ready(415091) and victim and in_combat and power(9) >= 5 and group_lowest_hp_pct >= 85 -> cast 415091 victim
when not knows(415091) and knows(53600) and ready(53600) and victim and in_combat and power(9) >= 5 and group_lowest_hp_pct >= 85 -> cast 53600 victim
# Holy Shock offensively.
when knows(20473) and ready(20473) and victim and in_combat and group_lowest_hp_pct >= 85 -> cast 20473 victim
# Judgment on cooldown (Righteous Judgment 414113 drops Consecration at the target). With the Hammer of Wrath talent
# 1241288, Avenging Wrath puts the override 1241410 on the paladin and the Judgment button casts Hammer of Wrath 1241413
# (Judgment's charge category 1663, no health requirement); this row casts what the button casts now. Holy has no
# Hammer of Wrath outside Avenging Wrath (24275 is Retribution's and is never known).
when knows(275773) and ready(275773) and victim and in_combat -> cast 275773 victim
# Shield of the Righteous at 3+.
when knows(415091) and ready(415091) and victim and in_combat and power(9) >= 3 and group_lowest_hp_pct >= 85 -> cast 415091 victim
when not knows(415091) and knows(53600) and ready(53600) and victim and in_combat and power(9) >= 3 and group_lowest_hp_pct >= 85 -> cast 53600 victim
# Consecration by hand only before Righteous Judgment is known.
when knows(26573) and not knows(414113) and ready(26573) and in_combat and enemies_within(8) >= 1 and not own_aura_up(26573) -> cast 26573
# Item 1170: the filler for the topped-off window (no member in a heal band, Holy Shock and Judgment recharging, Holy Power
# below 3). Flash of Light (0.6 percent mana) on the tank grants 1 Holy Power through Tower of Radiance 231642 (energize
# 88852 on every Flash of Light and Holy Light cast), which feeds the Shield of the Righteous row (mana back: item 1129).
when knows(19750) and ready(19750) and in_combat and group_tank and power(9) < 5 -> cast 19750 group_tank
