# Discipline Priest: Atonement sources and raid upkeep (Midnight Season 2, patch 12.1.7)

Reference for judging the bot Discipline rotation and the core's Atonement implementation. Retail facts come
from the client DB2 (`dev-tools/wowdb2/bin/wowdb2 spell <id>`) and the Wowhead Discipline guides (raid talents,
rotation), read through `tools/lib/pageload.py`'s headless Firefox. Icy Veins served a bot challenge to the headless
browser and is not used here.

## Atonement (194384), from DB2

- Lasts 15 s, 60 yd. Effect 0 (50): the share of the priest's spell damage healed to each Atonement target.
  Effect 2 (15): the bonus outside a raid. Healing is reduced as more targets carry it (the tooltip says so; the
  curve is not in DB2's text).
- Applied by Power Word: Shield (17), Flash Heal (2061), Shadow Mend (186263), Plea and Power Word: Radiance
  (194509).
- Penance (47540): an ally Penance heals everyone with the priest's Atonement (tooltip); Penance itself is not a
  listed applier.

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

## Ranked raid finder kills of Nek'zali the Soulcoiler (casts per minute)

From `tools/wcl-ref/wcl-ref casts 3470 --kills 10 --difficulty raid-finder` (median, min-max over the Discipline
priests in those kills): Power Word: Radiance 3.53 (0.31-4.45), Penance 7.95 (5.32-10.31), Power Word: Shield
1.19 (0.38-2.43), Flash Heal 1.14 (0.40-1.15), Evangelism 0.56 (0.31-0.81), Shadow Mend 2.19 (one priest).
