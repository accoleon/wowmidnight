# Mistweaver Monk: healing sources and tuning (Midnight Season 2, patch 12.1.7)

Reference for judging the bot Mistweaver's heal amounts and rotation. Sources:
- the client DB2 (`dev-tools/wowdb2/bin/wowdb2 spell <id>`);
- Blizzard's hotfix posts on the US forums;
- Icy Veins' Mistweaver guides (overview, rotation, talents, easy mode), saved from a normal browser:
  https://www.icy-veins.com/wow/mistweaver-monk-pve-healing-guide (the overview; the other pages are linked from it);
- a `tools/research` run.

## Spell data (DB2)

| spell | id | data |
|---|---|---|
| Soothing Breath | 343737 | periodic heal, 1.5 s tick, 4.5 s, 8 yd, 0.7 spell power per tick; heals the target and up to 2 allies; a channel whose period haste shortens; it can crit (retail logs show 24,623 crits) |
| Invoke Yu'lon, the Jade Serpent | 322118 | 120 s, 25 s; summons creature 165374; effects 5/6 -30% (Enveloping Mist cast time and mana), effects 7/8 +5% |
| Mistweaver Monk | 137024 | spec aura with many percent spell modifiers: effect 9 +589%, others +242%, +193%, +121%, +56%, +41%, -5%, -17%. In this client's DB2, effect 9's class mask covers only Expel Harm |
| Vivify | 116670 | 1.5 s cast; also heals every ally carrying the monk's Renewing Mist (425804, talent 274586) |
| Enveloping Mist | 124682 | 2 s cast, 6 s, heals every 1 s, +10% healing received from the monk's other spells; applies Renewing Mist with talent 388847 |
| Renewing Mist | 119611 | 20 s, heals every 2 s |

In retail Warcraft Logs, Soothing Breath's source is the Yu'lon pet; in the core, `spell_monk_invoke_yulon` casts it from the monk.
No reachable source states what spell power Yu'lon inherits.

## Blizzard tuning (forum hotfix posts, PvE only)

- 12.1 pre-season: all healing +8%.
- September 22: all healing +5%; Vivify +15%; Sheilun's Gift +15%.
- October 6: Invigorating Mists +15%; Enveloping Mist +15%. Developers' note: "raid focused adjustments to Mistweaver
  with the aim of increasing their overall performance in that content".
- 12.1 class tuning (Icy Veins' summary; partly confirmed by a news writeup of Blizzard's PTR notes):
  - new talent Vital Expenditure: Soothing Mist +300% healing, +200% mana;
  - all healing about -10.7%;
  - Mastery: Gust of Mist +225%;
  - Way of the Crane transfers 280% (was 340%);
  - Morning Breeze -60%.

None of these changes Soothing Breath.

## Raid play (Icy Veins)

- Renewing Mist drives most of the healing: keep it on as much of the raid as possible. Vivify cleaves to every
  Renewing Mist target, so a Vivify's healing is spread over many heals.
- Thunder Focus Tea (30 s, off the global cooldown) goes mostly on Renewing Mist (+10 s duration and haste), or on
  Enveloping Mist for a large instant heal.
- Invoke Yu'lon window: cast Enveloping Mist repeatedly (cheaper and faster under Yu'lon; Rapid Diffusion spreads
  Renewing Mist), then Rising Sun Kick on cooldown to extend the heals over time (Rising Mist), then Vivify. Celestial
  Harmony adds Chi Cocoon shields on up to 5 players. Use Yu'lon, Chi-Ji and Revival as often as the fight allows.
- Spiritfont (apex talent): Vivify and Rising Sun Kick make the next Enveloping Mist channel Soothing Mist on up to 5
  targets at 20%; its ranks raise Rising Sun Kick damage and Enveloping Mist healing by 10% / 20%.

## Raid priority, Conduit of the Celestials (Icy Veins)

1. Vivify if someone is about to die
2. Renewing Mist if at 3 charges
3. Mana Tea if at 20 stacks
4. Rushing Wind Kick
5. Vivify if at 2 Zen Pulse stacks
6. Enveloping Mist if at 2 Spiritfont stacks
7. Thunder Focus Tea, spent on Renewing Mist
8. Vivify if a significant part of the raid is injured
9. Enveloping Mist if buffed by Strength of the Black Ox
10. Otherwise deal damage: Tiger Palm into Blackout Kick

The heals depend on the talents:
- Rapid Diffusion spreads Renewing Mist from Enveloping Mist and Rising Sun Kick.
- Rising Mist extends the heals over time with Rising Sun Kick.
- Vivify cleaves to every Renewing Mist target, so Renewing Mist coverage sets Vivify's output.

## Rotation mechanics (Icy Veins)

- **Goal:** keep Renewing Mist up across the raid without over-capping procs or ability charges.
- **Season 2 set:**
  - 2-piece: Rising Sun Kick deals 30% more damage and Rushing Wind Kick heals 100% more.
  - 4-piece: Rising Sun Kick and Rushing Wind Kick can make their next cast ignore its cooldown and cost no mana.
  - Press Rising Sun Kick / Rushing Wind Kick as often as possible.
- **Rising Sun Kick's cooldown:**
  - Haste shortens it in step with the global cooldown.
  - Teachings of the Monastery lets Blackout Kick reset it; spend Blackout Kick stacks where a reset gains the most.
  - Thunder Focus Tea takes 9 s off, before haste, so two Rising Sun Kicks are always a global cooldown apart.
  - It drives healing through Rising Mist, Rapid Diffusion, Ancient Teachings, Crane Style and Pool of Mists.
- **Soothing Mist:**
  - A cheap channel with a 1 s global cooldown.
  - Vivify and Enveloping Mist cast instantly into it without breaking the channel, so Soothing Mist then Vivify is
    faster than Vivify alone.
  - A cast on another target moves the channel to that target.
- **Thunder Focus Tea:**
  - 30 s cooldown, off the global cooldown, usable during a channel.
  - It empowers the next Renewing Mist (+10 s duration), Enveloping Mist (a large instant heal) or Rising Sun Kick
    (9 s off its cooldown) within 30 s.
  - Mostly spent on Renewing Mist. With Secret Infusion, Renewing Mist gives haste and Rising Sun Kick versatility.
- **Life Cocoon:**
  - A 12 s absorb shield; while it holds, healing over time on the target is 50% stronger.
  - Off the global cooldown, and it doesn't break Soothing Mist on the same target.
- **Spiritfont versus Strength of the Black Ox:**
  - Spiritfont triggers only on Enveloping Mist; Conduit of the Celestials wants Enveloping Mist cast on its Strength
    of the Black Ox proc.
  - An Enveloping Mist is sometimes held to line Spiritfont up with a damage event.
- **Invoke Yu'lon window:**
  1. With Secret Infusion's haste up, spend the Renewing Mist charges before the damage.
  2. At the damage, Invoke Yu'lon and cast 3-4 Enveloping Mists; Rapid Diffusion spreads Renewing Mist.
  3. Rising Sun Kick on every cooldown (Rising Mist extends the heals).
  4. Fill with Vivify, weaving in Enveloping Mist every couple of globals.
- **Invoke Chi-Ji, the Red Crane** (the mana-friendly alternative to Yu'lon):
  - Blackout Kick, Rising Sun Kick and Spinning Crane Kick each trigger a Mastery: Gust of Mists proc on 2 allies.
  - Enveloping Mist becomes instant and costs 20% less mana.
  - Pressing Chi-Ji grants 4 stacks of Teachings of the Monastery: open with Blackout Kick, ideally on several
    targets.
  - Before large damage, cast a few Enveloping Mists, then extend them with Rising Mist.
- **Revival** (3 min, 40 yd): a raid-wide heal that also removes 3 Magic, Disease or Poison effects from every target.
  Restoral is the same heal without the Magic dispel, usable while stunned; take it where a Magic dispel would wipe the
  raid.

## Theorycraft models

- **SimulationCraft and Raidbots have no Mistweaver healing model.** SimulationCraft's monk module supports only
  Brewmaster and Windwalker; Raidbots runs SimulationCraft.
- **QuestionablyEpic Live** (`Voulk/QuestionablyEpic`, branch `dev`, folder
  `src/General/Modules/Player/ClassDefaults/MistweaverMonk/`):
  - It computes a heal as (flat + coeff x Intellect x aura) x secondary stats (`Generic/RampBase.js`).
  - It casts Soothing Breath as the monk's own spell every 1.5 s, with no pet spell power and no +589%.

| spell | id | coeff | aura | at 2,531 Intellect, before crit and versatility |
|---|---|---|---|---|
| Soothing Breath, per tick | 343737 | 0.7 | 0.95 | 1,683 |
| Vivify | 116670 | 2.58 | 4.095 | 26,740 |
| Enveloping Mist, heal over 6 s | 124682 | 1.248 | 0.95 | |
| Enveloping Mist, instant heal | 124682 | 7.488 | 0.95 | |
| Renewing Mist | 115151 | 0.1966 | 0.8 | |
| Invigorating Mists | 425804 | 3.71657 | 0.95 | |
| Rushing Wind Kick, heal | 467307 | 5.0 | 0.95 | |
| Revival (sqrt over 20 targets, minimum 5) | 115310 | 59.8828 | 0.95 | |
| Zen Pulse | 198487 | 1.6 | 0.95 | |
| Soothing Mist, over 8 s | 115175 | 2.1 | 0.95 | |
| Strength of the Black Ox (5 targets) | 443113 | 1.5 | 1 | |
| Rising Sun Kick, damage | 107428 | 1.4955 | 2.679 | |

QE's Soothing Breath (1,683 per tick) agrees with the core's 2,073 per tick, not with the reference log's 12,312. In the
reference kill, Soothing Breath healed 243k per Yu'lon summon (485,689 effective over 2), against our 93k-138k. Warcraft
Logs' "Invoke Yu'lon" healing row is the sum of the Chi Cocoon 406139 absorbs, not Soothing Breath.

QE's raid profile:
- about 5 Enveloping Mists a minute; Vivify as the filler;
- 60% of the Yu'lon window spent on Enveloping Mist;
- Celestial Harmony cuts Enveloping Mist's cast time by 30% and its mana cost by half under Yu'lon.

## Measured against the reference kill (Nek'zali the Soulcoiler, raid finder)

| spell | ours per heal | reference | ratio |
|---|---|---|---|
| Soothing Breath tick (non-crit) | 2,073 | 12,312 | 0.17 |
| Vivify | 20,556 | 42,457-84,962 | 0.24-0.48 |
| Enveloping Mist per cast | 75,025 | 363,754 | 0.2 |
| Renewing Mist tick | about 1,150 | 1,156-1,378 | 0.85-1.0 |

Retail Soothing Breath ticks about every 0.78 s, 5-6 times a breath on 3 targets, against DB2's 1.5 s period.
The spec aura's +589% matches the Soothing Breath gap numerically (2,533 x 0.7 x 6.89 = 12,217). No source shows
it applying to Soothing Breath, so the cause is unknown.
