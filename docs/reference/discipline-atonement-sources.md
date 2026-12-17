# Discipline Priest: Atonement sources and raid upkeep (Midnight Season 2, patch 12.1.7)

Reference for judging the bot Discipline rotation and the core's Atonement implementation. Retail facts come
from the client DB2 (`dev-tools/wowdb2/bin/wowdb2 spell <id>`) and the Wowhead Discipline guides (raid talents,
rotation), read through `tools/lib/pageload.py`'s headless Firefox, and Icy Veins' Discipline guides (overview, rotation,
talents, easy mode), whose bot challenge refuses an automated browser, saved from a normal browser.

## Atonement (194384), from DB2

- Lasts 15 s, 60 yd. The transfer share is the passive Atonement 81749's effect 0 (46%), with effect 1 (5) the count
  past which it falls off and effect 2 (40) the bonus outside a raid (see Icy Veins below). Healing is reduced as more targets carry it (the tooltip says so; the
  curve is not in DB2's text).
- Applied by Power Word: Shield (17), Flash Heal (2061), Shadow Mend (186263), Plea and Power Word: Radiance
  (194509).
- Penance (47540): an ally Penance heals everyone with the priest's Atonement (tooltip); Penance does not apply
  Atonement.

## Talents that change Atonement or its upkeep (DB2 text)

| talent | id | effect |
|---|---|---|
| Power Word: Radiance | 194509 | heals the target and 4 injured allies within 40 yd; applies Atonement for 60% of its duration; 2 s cast |
| Enduring Luminescence | 278643 | Radiance applies Atonement for a larger share of its duration and heals more |
| Evangelism | 472433 | casts Radiance at 150% on the target; the next 2 Radiance casts are instant at 40% less mana; 90 s |
| Archangel | 81700 | Evangelism raises healing and absorbs for a duration |
| Indemnity | 373049 | Atonement from Power Word: Shield lasts longer |
| Divine Procession | 472361 | Smite extends an active Atonement |
| Binding Heals | 368275 | a share of Flash Heal healing on others heals the priest |
| Lenience | 238063 | Atonement reduces damage taken |
| Harsh Discipline | 373180 | Radiance adds bolts to the next Penance |
| Eternal Barrier | 238135 | Power Word: Shield absorbs more and lasts longer |
| Master the Darkness | 1253590 | Penance has a chance (Mind Blast always, with the set bonus) to upgrade the next Power Word: Shield into Void Shield |
| Void Shield | 1253593 | shields the target and 3 allies within 30 yd for 15 s; Power Word: Shield's category 7500 |
| Greater Smite | 1253724 | Smite raises Smite's damage, stacking |
| Shield Discipline | 47755 | a fully absorbed Power Word: Shield restores mana |

## Raid build (Wowhead, Voidweaver, "Raid (Best)")

Discipline tree: Atonement, Power Word: Radiance, Pain Suppression, Power of the Dark Side, Light's Promise, Pain
Transformation, Dark Indulgence, Enduring Luminescence, Shield Discipline, Ultimate Penitence, Painful
Punishment, Holy Ray, Lenience, Shadow Tap, Purge the Wicked, Castigation, Indemnity, Occultist, Harsh
Discipline 2/2, Evangelism, Divine Procession, Inner Focus, Archangel, Greater Smite, Borrowed Time 2/2, Blaze of
Light 2/2, Eternal Barrier, Master the Darkness 4/4. Not taken: Weal and Woe, Shadow Mend, Divine Aegis,
Expiation, Inescapable Torment.

Class tree includes Surge of Light, Twins of the Sun Priestess, Binding Heals, Protective Light, Translucent
Image, Power Infusion. Hero tree: the full Voidweaver row (Entropic Rift, Void Blast, Darkening Horizon, Embrace
the Shadow, Collapsing Void). Voidweaver is the stronger hero tree for raids; Oracle is the alternative.

## Raid upkeep (Wowhead rotation guide)

- Between major cooldowns a raid Discipline priest keeps **5-10 Atonements** on the raid, rising to **about 20**
  for Evangelism or Ultimate Penitence. Full coverage is less valuable than in earlier expansions.
- Priority: keep Shadow Word: Pain (Purge the Wicked) up; Mind Blast on cooldown (it grants a Void Shield charge
  and empowers the next Penance through Dark Indulgence); Penance on enemies, never overcapping charges; Void
  Blast as often as possible (Voidweaver); **Void Shield any time it is available**; Power Word: Shield often
  when mana allows; Surge of Light / Flash Heal as cheap Atonement appliers; **Power Word: Radiance on cooldown
  for mini-ramps, holding 2 charges for Evangelism / Ultimate Penitence**; Shadow Word: Death below 20%; Smite in
  downtime.
- A mini-ramp is 1-2 Radiance casts with Surge of Light / Flash Heal and Void Shields. Evangelism (Radiance plus two
  instant Radiances) sets up a full ramp in about 8 s; Ultimate Penitence is used apart from Evangelism.
- Atonement converts only the priest's own spell damage: trinkets and non-priest damage do not convert; an area
  spell converts on one enemy struck; damage-taken modifiers on the enemy do not change Atonement healing, and an
  immune enemy yields none.

## Icy Veins (patch 12.1.7 guides, pages saved by the user from a normal browser)

Source: https://www.icy-veins.com/wow/discipline-priest-pve-healing-guide (the overview; the rotation, talents and easy-mode pages are linked from it).

- **Atonement transfer:** the passive Atonement (81749) effect 0 is 46% in the client DB2, matching the hotfix Icy
  Veins relays ("Atonement now transfers 46% of damage into healing (was 32%)", with Discipline damage reduced).
  Effect 1 (5) is the count past which more Atonements are worth less: "Atonement scaling has been adjusted to fall
  off more harshly after 5 targets"; "the effectiveness of additional Atonements past 5 active targets" is reduced.
  The curve itself is not published. Effect 2 (40) is the bonus outside a raid.
- **Penance no longer applies Atonement.**
- **Atonement range:** once applied, it heals at any distance in an encounter room.
- **Void Shield:**
  - It applies Atonement to all three targets.
  - It reflects 10% of the damage it absorbs (hotfixed from 15%); the reflect heals through Atonement.
  - Penance upgrades the next Power Word: Shield on a four-card deck: one proc in every four Penance casts.
  - Mind Blast always procs it, and the 2-piece set bonus raises Mind Blast casts.
  - The proc buff stacks to 2.
  - Never sit on multiple Penance charges.
- **Upkeep:** staying at a low Atonement count is the more efficient play. Radiance on relevant damage events and the
  Atonements from Void Shield cover the raid naturally. Extra Plea or Flash Heal applications past the occasional
  Binding Heals cast cost more than they return. A ramp to 20 is only for coverage.
- **Evangelism ramp (raid):** Shadow Word: Pain refresh, Power Word: Shield, Flash Heal, Evangelism, Radiance 1-2
  times, Shadow Word: Death, Mind Blast, Penance, Void Shield, Penance, Shadow Word: Death, then Smite / Void Blast
  until Penance or Shield is back. Radiance before or after Evangelism is nearly equal; keep Radiance charges
  available for Evangelism.
- **Ultimate Penitence ramp:** Power Word: Shield, Flash Heal, Radiance twice, Mind Blast, Ultimate Penitence (on an
  enemy in a raid), then Void Shield while airborne.
- **What converts to Atonement:**
  - A modifier that raises both damage and healing (versatility) does not double dip: only its healing portion
    applies to the Atonement heal.
  - Atonement range is effectively unlimited inside an encounter room.
  - Damage modifiers on the enemy and external damage buffs do not change Atonement healing; Chaos Brand is the one
    exception.
  - Damage trinkets and racials do not convert.
  - An area spell converts on its first instance of damage only.
- **Voidweaver share:** in the raid build, 75-80% of the priest's output is Atonement healing.

## Atonement count against healing (Warcraft Priests, patch 12.1)

`img/diminishing_value_of_atonements.png`, from the Warcraft Priests community:
- **Healing against the Atonement count:** total Discipline healing rises linearly to 5 Atonements; the first 5 give
  70.7% of the healing at 20. Past 5, a 6th adds +4.66%, a 16th +1.63% over 15, and 20 gives +41.45% over 5.
  Total = (N/5)^0.25 reproduces all three points, so each target's share past 5 is (5/N)^0.75. The core uses that
  curve.
- **Mana per second of Atonement provided** (Indemnity assumed for Power Word: Shield and Void Shield):

| applier | mana per second of Atonement |
|---|---|
| Void Shield (with Shield Discipline) | 48 |
| Flash Heal with Surge of Light, 2 Atonements | 150 |
| Power Word: Radiance | 257 |
| Power Word: Shield (with Shield Discipline) | 276 |
| Flash Heal with Surge of Light, 1 Atonement | 300 |
| Flash Heal without Surge, 2 Atonements | 300 |
| Plea | 367 |
| Flash Heal without Surge, 1 Atonement | 600 |

- **Advice:** keep the Atonement count that the rotation's own buttons maintain; save high counts for Evangelism and
  Ultimate Penitence, where broad raid coverage pays.

## Ranked raid finder kills of Nek'zali the Soulcoiler (casts per minute)

From `tools/wcl-ref/wcl-ref casts 3470 --kills 10 --difficulty raid-finder` (median, min-max over the Discipline
priests in those kills): Power Word: Radiance 3.53 (0.31-4.45), Penance 7.95 (5.32-10.31), Power Word: Shield
1.19 (0.38-2.43), Flash Heal 1.14 (0.40-1.15), Evangelism 0.56 (0.31-0.81), Shadow Mend 2.19 (one priest).
