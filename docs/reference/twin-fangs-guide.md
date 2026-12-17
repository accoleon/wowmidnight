# The Twin Fangs (DungeonEncounter 3421): the retail guide, and how ours compares

What retail shows of The Twin Fangs (Vexhul 257361, Ithraz 257368), from a narrated guide video's speech, its
on-screen spell tooltips and its footage, set against our boss script (`boss_twin_fangs` in
`src/server/scripts/QuelThalas/TheVenomousAbyss/boss_the_venomous_abyss.cpp`). The guide's footage is normal or
heroic; its tooltip numbers show what a spell does, not raid finder amounts.

## 1. Source

| id | url | window | media file (reference/media/) | outputs |
|---|---|---|---|---|
| B | <https://www.youtube.com/watch?v=c_nOTzW1sJ0> | 4:22-8:52 (The Twin Fangs; Nek'zali is `venomous-abyss-nekzali-guide.md`) | `nekzali-guide-b-c_nOTzW1sJ0.mp4` | `$RUNTIME_ROOT/evidence/i1712-video/guide-b/` (speech.json, ocr.json, contact sheets every 3 s, `sheetN.jpg` covers 262+30N to 292+30N s) |
| G | <https://www.youtube.com/watch?v=fHeIvIFODbA> | the pre-pull countdown at the Pit of Fangs | `venomous-abyss-lfr-wing1-fHeIvIFODbA.mp4` | raid finder |

Times below are video B seconds.

## 2. The room and the bosses' look

- The Pit of Fangs is a platform shaped as a triangular ring around a centre pool of venom, with venom all round it.
- **Before the pull and through Stage One both twins stand risen out of the venom beside the platform**: two tall
  serpent bodies, necks arched over the platform edge (Ithraz red-frilled with a green scaled body, Vexhul blue/purple
  frilled). Video G's countdown (raid finder) shows both upright at the platform's corners; B 265-380 s shows them
  risen the whole of Stage One. Neither shows a submerged pose before the pull.
- Ithraz's neck reaches down onto the platform for Ravenous Feast (B 289-330 s); Vexhul's head stays above the
  venom while she casts Caustic Deluge and Venomous Emergence (B 373-400 s).

## 3. Mechanics (speech + tooltips)

Fight: one phase with an intermission when the bosses reach 100 energy; Bloodlust on the pull (B 262).

| ability | what retail shows |
|---|---|
| Eternal Venom | Stacking damage-over-time with no duration. Almost every boss attack applies it. At 10 stacks the player takes 85% of maximum health as Nature damage and is stunned for 8 s (tooltip; normal/heroic). Ravenous Feast is the only way to remove stacks (B 281-305). |
| Uncoiled Wrath | When one twin dies, the other gains 10% damage done every 3 s (tooltip B 301; the narration says 4 s). Kill both twins together (B 296-306). |
| Ravenous Feast (Ithraz, 4.25 s cast) | Ithraz roars, knocks the raid back, then marks a large soak circle near him and strikes it 3 times in succession. Each strike's damage is split among the players within 14 yd. Each player struck loses 1 Eternal Venom stack and gets Feasted, so it removes 1 stack per Feast. Players with 1 stack should not soak unless the soak is short of players (B 306-332). |
| Coiling Ichor (Ithraz, 3 s cast) | Several players for 12 s; damage rises as the debuff runs down. It drops a Congealed Gore pool on expiry, so the targets run to the platform edge and use a defensive (B 332-351). |
| Stone Breaker (Ithraz, 1.5 s cast) | The tank mechanic. Ithraz roars and pushes players away, then marks 3 soak circles one by one and slams them in that order. Each impact hits players within 3.5 yd and adds +33% damage taken from Stone Breaker for 1.5 min. A slam that strikes nobody hits the whole raid and knocks it back (B 351-370). |
| Venomous Emergence (Vexhul, 3 s cast) | Three immobile Spawn of Vexhul rise in the centre pool. The cast hits all players and adds Eternal Venom. The spawns' Corrosive Spit (5 s cast) is a frontal line at a player, who steps aside. DPS kill the spawns first (B 370-388). |
| Stir the Depths (Vexhul, 6 s channel) | Raid damage every 2 s. Waves of venom travel across the platform and around the room, to be dodged (B 388-394). |
| Caustic Deluge (Vexhul) | The main mechanic. Vexhul funnels toxin into her tank for 5 s. Each acid splash forms a Caustic Globule at its impact point. A globule nobody touches ruptures after 10 s on the whole raid; touching it affects only that player. Envenomed (+10% Caustic Deluge damage taken for 1.5 min) is on the tank. Tanks swap after both Caustic Deluge and Stone Breaker (B 394-421). |

## 4. The intermission

| step | what retail shows |
|---|---|
| Submerge | At 100 energy both twins submerge. They shower their part of the platform with venom (6 yd impacts) that forms **Noxious Slick**, a persistent coat on that part of the platform: damage every 1 s, +30% damage taken (tooltip B 427-433), and a slow (speech). Submerge 1308556 creates areatrigger 44108 (DB2 effect 1). |
| Re-emergence | **Vexhul rises in the centre pool; Ithraz rises in a different corner** from where he was (B 424-436). |
| Vile Flood (Vexhul, 4 s cast) | A ring of orbs spins round Vexhul before the breath, showing its start direction and which way it turns. The breath starts where she faces and turns slowly round the full circle, 14 s (tooltip). The raid moves round the platform away from it, toward Ithraz (B 436-469). |
| Sanguine Storm (Ithraz, 18 s channel) | Globs of gore land as circles all over the platform during the turn, to be dodged (B 457-469). |
| End of the intermission | Vexhul submerges again and rises next to Ithraz in his new corner, and Stage One repeats there (B 460-470). |
| Third submerge | The platform is fully covered in Noxious Slick: the fight becomes a damage race (B 465-474). |

## 5. Role duties (on-screen list, B 475-510)

- Tanks: memorize the Stone Breaker soak order; swap after both Caustic Deluge and Stone Breaker; always stay in melee
  range; don't reach 10 stacks of Eternal Venom.
- Healers: Eternal Venom's damage grows with stacks; Coiling Ichor targets take heavier damage as it expires; expect
  raid damage during Caustic Deluge and Stir the Depths; don't reach 10 stacks.
- DPS: Spawn of Vexhul first; run Coiling Ichor to the outer edge of the platform and use a defensive; soak the
  globules; don't reach 10 stacks.

## 6. Ours against retail

| # | retail | ours | where |
|---|---|---|---|
| 1 | Both twins risen out of the venom before the pull | Both sit sunk in the venom before the pull, only their frills above it (slice take, pre-pull). They spawn at z 464.55 with no `creature_addon`/`creature_template_addon` row (no animation, aura or anim kit) | world `creature` 99401951/99401952 |
| 2 | Submerge leaves Noxious Slick (44108) on the twins' part of the platform, persistent; damage, +30% damage taken, slow | The script casts Submerge at player positions; the script never names Noxious Slick; whether 44108 spawns and lasts is unverified | `EVENT_SUBMERGE` |
| 3 | Ithraz re-emerges in a different corner | Ithraz stays at his spawn (a run's guess with no source) | `EVENT_SUBMERGE_END` |
| 4 | Vexhul turns round the centre pool, then submerges and rises next to Ithraz's new corner | Vexhul returns to her spawn | `EVENT_SUBMERGE_END` and after Vile Flood |
| 5 | A spinning ring of orbs telegraphs Vile Flood's start direction and turn | Not checked | Vile Flood |
| 6 | Third submerge: the whole platform is slicked | Follows from 2-4 | - |
| 7 | Ravenous Feast: roar and knock-back before the soak circle | Not checked against the roar/knock-back | `spell_ithraz_ravenous_feast_strike` |
| 8 | Stone Breaker circles appear one by one, struck in that order | Matches the slam-soak sets; not checked visually | Stone Breaker |
