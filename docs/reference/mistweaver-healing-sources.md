# Mistweaver Monk: healing sources and tuning (Midnight Season 2, patch 12.1.7)

Reference for judging the bot Mistweaver's heal amounts and rotation. Sources:
- the client DB2 (`dev-tools/wowdb2/bin/wowdb2 spell <id>`);
- Blizzard's hotfix posts on the US forums;
- Icy Veins' Mistweaver guides (overview, rotation, talents, easy mode), saved from a normal browser;
- a `tools/research` run.

## Spell data (DB2)

| spell | id | data |
|---|---|---|
| Soothing Breath | 343737 | periodic heal, 1.5 s tick, 4.5 s, 8 yd, 0.7 spell power per tick; heals the target and up to 2 allies; `SPELL_ATTR2_CANT_CRIT`, `SPELL_ATTR9_IGNORE_CASTER_HEALING_MODIFIERS` |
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
