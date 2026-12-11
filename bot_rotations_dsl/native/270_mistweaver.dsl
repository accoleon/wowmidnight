strategy native
spec 270
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0
posture melee
posture_from 388023

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.
#
# Item 1135: dungeon healing at every level. Renewing Mist's heal-over-time is 119611 (the cast 115151 applies it), so
# every Renewing Mist test reads 119611. Thunder Focus Tea is spent on the instant Enveloping Mist (it then heals at once
# through 274062) on a hurt member, else on Renewing Mist. Enveloping Mist (3.6% base mana, the costliest heal) goes on a
# member below 70% (the tank) or 60% (anyone) without it. Vivify (3%) is the main heal; with Invigorating Mists it also
# heals every Renewing Mist target, so Renewing Mist (1.8%) is spread in combat. Mana Tea channels as soon as one stack's worth
# of mana is missing and is cut before a tick would overflow, while nobody is in danger. Damage heals only through Ancient Teachings 388023 (learned at 29): the monk
# stands in melee (`posture melee`) only once it knows it (`posture_from 388023`) and heals from the healer's spot
# before; without it it casts only the free Tiger Palm / Blackout Kick while nobody is at or below 90%, and Rising Sun
# Kick / Spinning Crane Kick only at 70% mana or more; with it the fistweaving priority applies. Renewing Mist goes on
# the tank and on hurt members only (its own heal is small; Invigorating Mists on a full-health member is overheal).
# Life Cocoon is kept for the tank (projected at or below 35%); anyone else gets it only at or below 20%.

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_monk.dsl

# A Mana Tea channel (aura 115294 on the monk) is cut when its next tick would overflow the mana pool, or when a member
# drops to 50 percent.
when has_aura(115294) and (max_power(0) - power(0) < effect_value(115294, 0) or any(party_members, hp_pct <= 50)) -> cancel_channel
# Item 1189: Celestial Conduit 443028 is cut only when a member is projected deadly; otherwise it runs to its end, where Unity Within
# 443589 auto-casts 443591 unless the bot recast it through the override 443592 during the channel.
when has_aura(443028) and any(party_members, deadly) -> cancel_channel
# 443028 carries SPELL_ATTR5_ALLOW_ACTIONS_DURING_CHANNEL (SpellMisc Attributes[5] 0x2201), so the bot is not held as casting and
# its next heal / damage row cancels the channel (window 3: Renewing Mist, Mana Tea and Rising Sun Kick ended 6 of 7 channels after
# 1-3 ticks). In its last 1.5 s the bot recasts it through Unity Within's override 443592 (443028 -> 443591); otherwise it casts
# nothing while the channel runs.
when has_aura(443028) and has_aura(443592) and self_aura_remaining(443028) <= 1500 -> cast 443028
when has_aura(443028) -> noop
when in_combat and role == tank and untaunted_enemy and ready(taunt) -> cast taunt untaunted
# step 0: 116705 Spear Hand Strike
when knows(116705) and self_level >= 18 and ready(116705) and victim and in_combat and interruptible_caster -> cast 116705 victim
# step 1: 115203 Fortifying Brew
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(115203) and self_level >= 28 and ready(115203) and in_combat and self_deadly and not has_aura(115203) -> cast 115203 self
when knows(115203) and self_level >= 28 and ready(115203) and in_combat and self_hp_pct <= 35 -> cast 115203 self
# Item 1033: Life Cocoon on the first member a specific timeline ability makes deadly and no claim covers.
when knows(116849) and ready(116849) -> cast 116849 first(party_members, deadly and deadly_by_ability)
# step 2: 116849 Life Cocoon on the projected health 2.5 s ahead (item 766): the tank at or below 35 percent, anyone else
# (the monk included) only at or below 20 percent.
when knows(116849) and self_level >= 10 and ready(116849) and group_tank and target_projected_hp_pct <= 35 -> cast 116849 group_tank
when knows(116849) and self_level >= 10 and ready(116849) and target_projected_hp_pct <= 20 -> cast 116849 party_member
# Item 1033: Revival when Bot.Timeline.GroupCooldownMembers members are projected deadly, one per window (party claim).
when knows(115310) and ready(115310) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 115310
# Item 1188: Restoral 388615 (the Revival choice node: "Heals all party and raid members within 40 yds" and clears Poison and Disease)
# is the group cooldown when the build takes it: on the same deadly projection as Revival, else with 3 members at or below 60 percent.
when knows(388615) and ready(388615) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 388615
# A raid cooldown on the raid's damage taken: an encounter's raid damage event (raid_cooldown_window, the boss
# timeline's window after the event), or five or more members at 70 percent or less in a raid of ten or more
# (a boss's raid-wide damage over time, as raid healers press theirs once its stacks have built up), one per window (party claim).
when knows(115310) and ready(115310) and in_combat and group_members >= 10 and (raid_cooldown_window or count(party_members, hp_pct <= 70) >= 5) and not group_cooldown_claimed -> cast 115310
when knows(388615) and ready(388615) and in_combat and group_members >= 10 and (raid_cooldown_window or count(party_members, hp_pct <= 70) >= 5) and not group_cooldown_claimed -> cast 388615
# The healer's dispel (Detox) on a party member carrying a debuff it removes; an encounter's carried aura waits
# for its drop spot (BotEncounter::DispelHeld).
when knows(115450) and ready(115450) and in_combat and dispel_magic_disease_poison -> cast 115450 dispel_magic_disease_poison
when knows(388615) and ready(388615) and in_combat and count(party_members, hp_pct <= 60) >= 3 -> cast 388615
# Item 1188: Invoke Chi-Ji 325197 (2 min, 25 s): the fistweaving healing cooldown - its gusts come from Blackout Kick, Rising Sun Kick and
# Spinning Crane Kick, so it is cast in combat with an enemy to kick once Ancient Teachings puts the monk in melee and a member is at or
# below 80 percent.
when knows(325197) and knows(388023) and ready(325197) and in_combat and victim and any(party_members, hp_pct <= 80) -> cast 325197
# Invoke Yu'lon, the Jade Serpent 322118 (2 min, 25 s): Yu'lon's Soothing Breath heals three injured allies at a time and Enveloping
# Mist costs 30 percent less while it is out. Retail raid Mistweaver opens the fight with it and casts it again on cooldown: in combat
# once a member is at or below 90 percent.
when knows(322118) and ready(322118) and in_combat and any(party_members, hp_pct <= 90) -> cast 322118
# Item 1189: Celestial Conduit 443028 (Conduit of the Celestials, 90 s): a 4 s channel that heals up to 5 injured allies within 20 yd
# every second (the engine resolves it through Unity Within's override 443592 -> 443591 while that is up), in combat when 3 members are
# at or below 90 percent: in Den of Nalorakk that held in 11 of 14 boss fights and 2 of 417 trash pulls (3 at 80: 4 boss fights, no
# trash pull; docs/evidence/i1189/conduit-threshold.txt).
when knows(443028) and ready(443028) and in_combat and count(party_members, hp_pct <= 90) >= 3 -> cast 443028

# Emergency: Vivify on a member projected below 50 percent (any mana); in a raid (more than five members) below 36 percent.
when knows(116670) and ready(116670) and target_projected_hp_pct <= 49 and (group_members <= 5 or target_projected_hp_pct <= 35) -> cast 116670 party_member
# Thunder Focus Tea when a member is below 80 percent; the next row spends it on the instant Enveloping Mist.
when knows(116680) and ready(116680) and in_combat and not has_aura(116680) and any(party_members, hp_pct <= 80) -> cast 116680 self
# Item 1188: with Emperor's Elixir 1268807 the empowered Rising Sun Kick releases a Jadefire Stomp that heals through Ancient Teachings
# (and Morning Breeze 1277302 resets its cooldown on the Thunder Focus Tea cast): Thunder Focus Tea goes on Rising Sun Kick while nobody is
# at or below 50 percent, else on the instant Enveloping Mist below.
# In a raid (more than five members) Thunder Focus Tea goes on Renewing Mist (the row below; retail's Secret Infusion
# 388497 comes from it), with the instant Enveloping Mist only on a member projected at 35 percent.
when knows(1268807) and knows(107428) and ready(107428) and has_aura(116680) and victim and in_combat and group_members <= 5 and not any(party_members, hp_pct <= 50) -> cast 107428 victim
when knows(124682) and ready(124682) and has_aura(116680) and target_projected_hp_pct < 85 and (group_members <= 5 or target_projected_hp_pct <= 35) -> cast 124682 party_member
# Item 1189: Strength of the Black Ox 443112 (after Xuen's assist) and Spiritfont 1260565 halve the next Enveloping Mist's cast time, and
# only Enveloping Mist spends them (443112: Niuzao's absorbs on 5 allies): on an injured member, ahead of the plain Enveloping Mist rows.
# In a raid (more than five members) Strength of the Black Ox only: retail raid Mistweaver casts Enveloping Mist about
# once per Strength of the Black Ox.
when knows(124682) and ready(124682) and (has_aura(443112) or (has_aura(1260565) and group_members <= 5)) and target_projected_hp_pct < 90 -> cast 124682 party_member
# Thunder Focus Tea up and nobody hurt: spend it on Renewing Mist (duration +10 s) on the tank.
when knows(115151) and ready(115151) and has_aura(116680) and group_tank -> cast 115151 group_tank
# Item 1033: pre-Renewing Mist on the first member with enemy damage worth 15 percent of its health landing within Bot.Heal.LeadMs.
when knows(115151) and ready(115151) -> cast 115151 first(party_members, incoming_pct(lead_absorb) >= 15 and not has_aura(119611))
# Renewing Mist on the tank in combat, refreshed in its last 2 s.
when knows(115151) and ready(115151) and in_combat and group_tank and target_aura_remaining(119611) <= 2000 -> cast 115151 group_tank
# Enveloping Mist: the tank below 70 percent, anyone below 60 percent, without it, while mana is at 30 percent or more.
# Not in a raid (more than five members): there retail Mistweaver casts it on Thunder Focus Tea, Strength of the Black Ox
# or Spiritfont only (the rows above) and heals through Renewing Mist and fistweaving.
when knows(124682) and ready(124682) and self_mana_pct >= 30 and group_members <= 5 and group_tank and target_projected_hp_pct < 70 and not target_aura(124682) -> cast 124682 group_tank
when knows(124682) and ready(124682) and self_mana_pct >= 30 and group_members <= 5 and target_projected_hp_pct < 60 and not target_aura(124682) -> cast 124682 party_member
# Sheilun's Gift / Vivify on the hurt member: below 85 percent while mana is at 30 percent or more, below 70 percent under it.
# The Vivify filler is not cast in a raid (more than five members), where a member is always below 85 percent: Invigorating
# Mists heals every Renewing Mist target, and retail raid Mistweaver casts Vivify a few times a fight.
when knows(399491) and ready(399491) and target_projected_hp_pct < 80 -> cast 399491 party_member
when knows(116670) and ready(116670) and self_mana_pct >= 30 and group_members <= 5 and target_projected_hp_pct < 85 -> cast 116670 party_member
when knows(116670) and ready(116670) and group_members <= 5 and target_projected_hp_pct < 70 -> cast 116670 party_member
# Renewing Mist spread in combat to a hurt member without it (Vivify's Invigorating Mists heals every Renewing Mist
# target; on a full-health member it is overheal).
when knows(115151) and ready(115151) and in_combat and self_mana_pct >= 30 -> cast 115151 first(party_members, hp_pct <= 90 and not has_aura(119611))
# Mana Tea: every stack restores a flat effect_value(115294, 0) mana (0.0288 x the level's Mana Consumable value: 202 at level
# 22, 6480 at 90). The channel starts as soon as one stack's worth of mana is missing and runs while every tick lands in
# full (the cut above), so mana stays near full, the tea is used as often as possible and the stacks never sit at the cap;
# never while a member is at or below 60 percent.
when knows(115294) and ready(115294) and aura_stacks(115867) >= 1 and max_power(0) - power(0) >= effect_value(115294, 0) and not any(party_members, hp_pct <= 60) -> cast 115294 self
# Touch of Death 322109 (3 min): on an enemy with less health than the monk's maximum health, or (Improved Touch of Death 322113) at
# or below 15 percent: a boss's execute, ahead of the fistweaving rows (a member below 90 percent no longer holds it back).
when knows(322109) and ready(322109) and in_combat and victim_info and victim_hp > 0 and (victim_hp < max_hp or (knows(322113) and victim_hp <= victim_max_hp / 100 * 15)) -> cast 322109 victim
# Fistweaving with Ancient Teachings 388023 (Tiger Palm, Blackout Kick, Rising Sun Kick heal through the damage): the Maxroll
# Midnight Mythic+ melee priority.
# Item 1188: Blackout Kick at the 4-stack cap of Teachings of the Monastery 202090 (Celestial Harmony grants 4 on Invoke Chi-Ji) before
# a Tiger Palm would waste a stack.
when knows(388023) and knows(100784) and ready(100784) and victim and in_combat and aura_stacks(202090) >= 4 -> cast 100784 victim
when knows(388023) and knows(107428) and ready(107428) and victim and in_combat and self_mana_pct >= 20 -> cast 107428 victim
# Item 1188: with Way of the Crane 388779 Spinning Crane Kick heals through its damage: at 3 enemies while a member is at or below 90 percent.
when knows(388779) and knows(101546) and ready(101546) and in_combat and self_mana_pct >= 20 and enemies_within(8) >= 3 and any(party_members, hp_pct <= 90) -> cast 101546
when knows(388023) and knows(101546) and ready(101546) and in_combat and self_mana_pct >= 20 and enemies_within(8) >= 4 -> cast 101546
when knows(388023) and knows(100784) and ready(100784) and victim and in_combat and aura_stacks(202090) >= 3 -> cast 100784 victim
when knows(388023) and knows(100780) and ready(100780) and victim and in_combat -> cast 100780 victim
when knows(388023) and knows(100784) and ready(100784) and victim and in_combat -> cast 100784 victim
# Without Ancient Teachings the damage heals nobody: only while nobody is at or below 90 percent; the mana-costing kicks at 70
# percent mana or more.
when knows(107428) and ready(107428) and victim and in_combat and self_mana_pct >= 70 and not any(party_members, hp_pct <= 90) -> cast 107428 victim
when knows(101546) and ready(101546) and in_combat and self_mana_pct >= 70 and enemies_within(8) >= 4 and not any(party_members, hp_pct <= 90) -> cast 101546
when knows(100784) and ready(100784) and victim and in_combat and aura_stacks(202090) >= 3 and not any(party_members, hp_pct <= 90) -> cast 100784 victim
when knows(100780) and ready(100780) and victim and in_combat and not any(party_members, hp_pct <= 90) -> cast 100780 victim
when knows(100784) and ready(100784) and victim and in_combat and not any(party_members, hp_pct <= 90) -> cast 100784 victim
