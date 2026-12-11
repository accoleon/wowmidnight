strategy native
spec 1468
comment compiled Single Button Assistant rotation + the config's own combat rules
hold_tank_swing 0
out_of_melee_rotation 0

# Hand-maintained: this file is the source (there is no importer). Tune the rules below, then run
# `tools/rotation-dsl/compile_dsl.py` to regenerate the SQL rows.
#
# Item 1136: the Midnight 12.1.5 dungeon priority (Method playstyle, Maxroll Mythic+) with the spells a level-22
# Preservation knows (Living Flame, Verdant Embrace, Echo, Reversion, Dream Breath, Disintegrate, Azure Strike, Rewind,
# Essence Burst 369299). Emerald Blossom 355913, Fire Breath 357208, Spiritbloom, Temporal Anomaly and Time Dilation keep
# their rows behind knows(). Reversion stays on the tank (pre-applied in combat, refreshed in its last 3 s) and spreads to
# hurt members; Echo goes on the tank ahead of the big heals; Essence Burst is spent first; Living Flame heals only below
# 70% and is otherwise the damage filler on the victim (never a cast with no target: a positive spell with no target goes
# to the bot itself); the non-emergency heals stop below 25% mana, the damage rows below 40%.

# The raid haste spell at a raid boss (at least 80 M maximum health; raid finder trash and adds stay under 50 M), while the
# bot carries no exhaustion aura: Sated 57724, Exhaustion 57723, Temporal Displacement 80354, Exhaustion 390435,
# Fatigued 264689, Insanity 95809. Only the group's raid haste caster casts it (`lust_caster`: the first of mage, shaman, evoker
# on the map, none while a member is exhausted), so one cast serves the raid.
when knows(390386) and ready(390386) and in_combat and lust_caster and victim and victim_max_hp >= 80000000 and not (has_aura(57724) or has_aura(57723) or has_aura(80354) or has_aura(390435) or has_aura(264689) or has_aura(95809)) -> cast 390386

include _shared/recovery.dsl
include _shared/trinkets.dsl
include _shared/leaving_evoker.dsl

# step 0: 351338 Quell
when knows(351338) and self_level >= 10 and ready(351338) and victim and in_combat and interruptible_caster -> cast 351338 victim
# step 1: 363916 Obsidian Scales
# Item 1033: the personal defensive on the bot's own deadly projection (any source; skipped when a claimed external lifts it above the floor), ahead of the HP-threshold row below.
when knows(363916) and self_level >= 60 and ready(363916) and in_combat and self_deadly and not has_aura(363916) -> cast 363916 self
when knows(363916) and self_level >= 60 and ready(363916) and in_combat and self_hp_pct <= 35 -> cast 363916 self
# Item 1033: Time Dilation on the first member a specific timeline ability makes deadly and no claim covers.
when knows(357170) and ready(357170) -> cast 357170 first(party_members, deadly and deadly_by_ability)
when knows(357170) and ready(357170) and group_tank and group_tank_hp > 0 and target_projected_hp_pct <= 45 -> cast 357170 group_tank
# Item 1033: Rewind / Zephyr when Bot.Timeline.GroupCooldownMembers members are projected deadly, one per window (party claim).
when knows(363534) and ready(363534) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 363534
when knows(374227) and ready(374227) and deadly_count >= group_cooldown_members and not group_cooldown_claimed -> cast 374227
# A raid cooldown on the raid's damage taken: an encounter's raid damage event (raid_cooldown_window, the boss
# timeline's window after the event), or five or more members at 70 percent or less in a raid of ten or more
# (a boss's raid-wide damage over time, as raid healers press theirs once its stacks have built up), one per window (party claim).
when knows(359816) and ready(359816) and in_combat and group_members >= 10 and (raid_cooldown_window or count(party_members, hp_pct <= 70) >= 5) and not group_cooldown_claimed -> cast_at 359816 at lowest_friend
when knows(363534) and ready(363534) and in_combat and group_members >= 10 and (raid_cooldown_window or count(party_members, hp_pct <= 70) >= 5) and not group_cooldown_claimed -> cast 363534
# The throughput cooldowns, unclaimed: Dream Flight on five or more members at 80 percent or less in a raid of ten or
# more; Tip the Scales 370553 (the next empowered spell instant at its top rank) with Dream Breath 355936 ready, on
# three or more members at 90 percent or less.
when knows(359816) and ready(359816) and in_combat and group_members >= 10 and count(party_members, hp_pct <= 80) >= 5 -> cast_at 359816 at lowest_friend
when knows(370553) and ready(370553) and in_combat and not has_aura(370553) and ready(355936) and count(party_members, hp_pct <= 90) >= 3 -> cast 370553 self
# The healer's dispel (Naturalize) on a party member carrying a debuff it removes; an encounter's carried aura waits
# for its drop spot (BotEncounter::DispelHeld).
when knows(360823) and ready(360823) and in_combat and dispel_magic_poison -> cast 360823 dispel_magic_poison
# Rewind: 3+ members at <= 30 percent.
when knows(363534) and ready(363534) and count(party_members, hp_pct <= 30) >= 3 -> cast 363534

# Emergency: Verdant Embrace on a member projected at or below 40 percent (any mana).
when knows(360995) and ready(360995) and target_projected_hp_pct <= 40 -> cast 360995 party_member
# Reversion on the tank: pre-applied in combat even at full health, refreshed in its last 3 s (any mana).
when knows(366155) and ready(366155) and in_combat and group_tank and target_aura_remaining(366155) <= 3000 -> cast 366155 group_tank

# Dream Breath at rank I (16 s HoT): 2+ members below 85 percent, or the tank below 70 percent; the payload turns the
# bot to face the injured members (spell_evo_dream_breath).
when knows(355936) and ready(355936) and in_combat and (self_mana_pct >= 25 or count(party_members, hp_pct <= 60) >= 2) and (count(party_members, hp_pct <= 85) >= 2 or (group_tank and group_tank_max_hp > 0 and (group_tank_hp * 100) / group_tank_max_hp <= 70)) -> cast 355936 empower 1
# Verdant Embrace on a single member projected below 60 percent.
when knows(360995) and ready(360995) and target_projected_hp_pct <= 60 -> cast 360995 party_member
# Reversion spread to hurt members without it.
when knows(366155) and ready(366155) and in_combat and self_mana_pct >= 25 -> cast 366155 first(party_members, hp_pct <= 90 and not has_aura(366155))
# Item 1033: pre-Reversion on the first member with enemy damage worth 15 percent of its health landing within Bot.Heal.LeadMs.
when knows(366155) and ready(366155) and self_mana_pct >= 25 -> cast 366155 first(party_members, incoming_pct(lead_absorb) >= 15 and not has_aura(366155))
# Spiritbloom / Temporal Anomaly (not known at level 22).
when knows(367226) and ready(367226) and count(party_members, hp_pct <= 65) >= 2 -> cast 367226 lowest_friend
when knows(373861) and ready(373861) and self_mana_pct >= 25 and count(party_members, hp_pct <= 80) >= 2 -> cast 373861
# Essence Burst 369299 up (the next Echo / Emerald Blossom / Disintegrate is free): spend it first.
when knows(355913) and ready(355913) and has_aura(369299) and count(party_members, hp_pct <= 90) >= 2 -> cast 355913 lowest_friend
when knows(364343) and ready(364343) and has_aura(369299) and lowest_friend_hp_pct <= 90 -> cast 364343 lowest_friend
when knows(364343) and ready(364343) and has_aura(369299) and in_combat and group_tank and not target_aura(364343) -> cast 364343 group_tank
when knows(356995) and ready(356995) and has_aura(369299) and victim and in_combat and not any(party_members, hp_pct <= 90) -> cast 356995 victim

# Emerald Blossom with 3 Essence when 3+ members are hurt (ahead of Echo, so Echo does not starve it).
when knows(355913) and ready(355913) and power(19) >= 3 and self_mana_pct >= 25 and count(party_members, hp_pct <= 85) >= 3 -> cast 355913 lowest_friend
# Echo the tank (2 Essence) ahead of Verdant Embrace / Dream Breath while it is taking damage.
when knows(364343) and ready(364343) and power(19) >= 2 and in_combat and group_tank and target_hp_pct <= 90 and not target_aura(364343) and (not knows(355913) or count(party_members, hp_pct <= 85) < 3) -> cast 364343 group_tank
# Echo on the most hurt member below 75 percent (2 Essence), or at 4+ Essence (near the cap) on anyone below 95 percent.
when knows(364343) and ready(364343) and power(19) >= 2 and lowest_friend_hp_pct <= 75 -> cast 364343 lowest_friend
when knows(364343) and ready(364343) and power(19) >= 4 and in_combat and lowest_friend_hp_pct <= 95 -> cast 364343 lowest_friend
# Living Flame as a heal: a member projected below 45 percent at any mana, below 70 percent while mana holds.
when knows(361469) and ready(361469) and target_projected_hp_pct <= 45 -> cast 361469 party_member
when knows(361469) and ready(361469) and self_mana_pct >= 25 and target_projected_hp_pct <= 70 -> cast 361469 party_member

# step 4: 364342 Blessing of the Bronze
# Blessing of the Bronze: the cast 364342 is not an aura; the evoker's own buff is 381748, so the gate reads it
# (the 364342 aura gate never held and recast it on every cooldown).
when knows(364342) and self_level >= 30 and ready(364342) and in_combat and not has_aura(381748) -> cast 364342
# Damage, only while nobody is at or below 90 percent: Fire Breath (rank I) on cooldown, Disintegrate with 3+ Essence,
# Azure Strike while moving, Living Flame on the victim (Essence Burst fishing) while mana is at 40 percent or more.
when knows(357208) and ready(357208) and in_combat and victim and self_mana_pct >= 40 and not any(party_members, hp_pct <= 90) -> cast 357208 victim empower 1
when knows(356995) and ready(356995) and in_combat and victim and power(19) >= 3 and not any(party_members, hp_pct <= 90) -> cast 356995 victim
when knows(362969) and ready(362969) and in_combat and victim and is_moving and self_mana_pct >= 40 and not any(party_members, hp_pct <= 90) -> cast 362969 victim
when knows(361469) and ready(361469) and in_combat and victim and self_mana_pct >= 40 and not any(party_members, hp_pct <= 90) -> cast 361469 victim
