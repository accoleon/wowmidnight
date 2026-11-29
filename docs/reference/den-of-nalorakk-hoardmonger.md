# Den of Nalorakk (map 2825) - The Hoardmonger's offering urns and wake-up

What happens in retail between "Offerings Acquired: 6/6" and The Hoardmonger (241812) turning hostile, reconstructed
from video B of [`den-of-nalorakk.md`](den-of-nalorakk.md) (no sniff exists), the client DB2 and the live world DB.
Every answer is marked **observed** (video time, `s` = seconds into the video) or **inferred**.

## Sources

- **B** - `nVNY_9VSfgo`: Normal, a dungeon-finder party of five players; window 455-490 s (7:35-8:10). Frames were
  read at 1-2 fps at 1920x1080.
- DB2: `SpellName`, `SpellEffect`, `SpellMisc`, `SpellXSpellVisual`, `CreatureDisplayInfo`, `CreatureModelData`.
- Live world DB: the map-2825 spawns within 70 yd of The Hoardmonger, `creature_template(_addon|_model)`.
- Wowhead: the NPC pages of 245821, 252039 and 245825 list no location; 241805's page lists the alternate name
  "Satiated Avatar of Starvation". The spell pages add only "Radius: 80 yards" on Accept Offering.

## Observations

1. **Before the urns** (observed, 455-461 s): "Offerings Acquired: 6/6" is on screen; the chat has the emote
   *"Avatars of Starvation sense a surplus of supplies and twitch in anticipation of a feast!"*, then Nanea's
   297472 *"In de winter there were those like de Hoardmonger whose greed burdened others."* The Hoardmonger sits
   asleep with a green "Z" over his head. The six Avatars of Starvation stand in an arc in front of him, each joined
   to him by a beam.
2. **The urns** (observed, 461 s): **six** translucent yellow urn shapes stand on the ground in front of the Avatars,
   between the Avatars and the camera. Hovering one shows the tooltip **"Food Offering"**. Clicking one from too far
   away gives *"You need to be closer to interact with that target."* (463 s), so the urns are clickable units or
   objects with an interaction range.
3. **Placing** (observed, 461-469 s): the narrator's cast bar reads **"Placing Offering"** while clicking an urn
   (461 and 463 s). A placed urn turns into a solid grey pot (first one by 465 s). Several players place at once, and
   all six are grey by about 469 s. No hand-in window and no item is involved.
4. **The feast** (observed, 463-472 s): the Avatars leave the arc and run to the grey pots. One is already moving at
   463 s. Each Avatar stands at a pot, bends over it (eats), and then disappears in a grey smoke puff (470-472 s).
   No Avatar is attacked or targeted. By 473 s none is left and the pots are gone with them.
5. **The wake-up** (observed, 479-484 s): the "Z" is still over The Hoardmonger at 479.0 s. He gets up from sitting
   (479.5-481 s), stands, and **roars** with his arms spread (482.5 s). An attack during the roar gives
   *"Invalid target"*. His nameplate turns red and the fight starts at about 484 s. The encounter frame shows him
   from 476 s.
6. **Where the urns stand** (inferred, a fitted camera, about 4 yd error): a pinhole camera fitted to the 461 s
   frame, using The Hoardmonger and the six Avatar spawns as ground points, has 8 px rms error. The camera is
   north-east of the boss, 25 yd up, looking south-west and 31 degrees down. The urns' feet project to:

   | urn (screen order at 461 s) | x | y |
   |---|---|---|
   | 1 | 4260.7 | -5219.5 |
   | 2 | 4259.5 | -5212.9 |
   | 3 | 4253.6 | -5217.5 |
   | 4 | 4247.2 | -5221.2 |
   | 5 | 4244.5 | -5215.7 |
   | 6 | 4239.6 | -5218.8 |

   The urns are 30-38 yd north of The Hoardmonger (4242.4, -5250.6, facing north). Their centre (4251, -5218) is
   18 yd from LT Offering Stalker 245825 (4269.0, -5209.7). The 467 s frame shows the grey pots beside the Meat Pile
   tray (spawn 244041 at 4267.3, -5214.1), which agrees with the fit. z is about 109-110 (the arena floor; take it from
   the navmesh).
7. **Avatar order** (from the same fit): left to right on screen at 461 s, the Avatars are the spawns 11000633,
   11000635, 11000636, 11000637, 11000634 and 11000639.

## Client data

| id | what | data |
|---|---|---|
| creature 245821 | Food Offering (the urn) | displays 140018 (model FileDataID 7479090, a 12.0 model; scale 1.25) and 129815 (FileDataID 987297; scale 1.4); no spawn in our data |
| creature 252039 | Food Offering | displays 129815, 11686 and 169 (the last two are invisible stalker models); no spawn |
| creature 245825 | LT Offering Stalker | one spawn, 4269.0, -5209.7, 110.1 |
| creature 241805 | Avatar of Starvation | six spawns in the arc; template aura 1227959 Mask State; alternate name "Satiated Avatar of Starvation" |
| creature 241812 | The Hoardmonger | template addon `aiAnimKit` 22246 (the sleeping pose) and auras 1236823 (the Zzz), 1235414 (Display Color Override), 422356, 42459 |
| spell 1239489 | Food Offering | self, dummy aura, no duration limit (DurationIndex 21); SpellXSpellVisual 163363 |
| spell 1239491 | Accept Offering | dummy at the caster's position, radius index 31 (80 yd), 1 target |
| spell 1239511 | Create Offering | self, dummy |
| spell 1239522 | [DNT] Food Supply Tracker | self, dummy aura, no duration limit |
| spell 1239537 | Second Helping | self, aura 411 (misc 2409) |
| spell 1239490 | Placing Offering | the urn's cast: 2 s (CastingTimeIndex 5), dummy at the caster's position; the cast bar seen in the video |

All the offering spells are dummies run by a server-side script, so the chain has no client data to follow.
**Inferred:** Food Offering 1239489 (with visual 163363) is the urn's "waiting" look (the yellow shape). Removing it
leaves the plain urn model (the grey pot). Accept Offering 1239491 (80 yd, one target) is what calls an Avatar to a
filled urn.

## Proposed mechanism (to check in a slice)

- At 6/6, six Food Offering 245821 appear at the positions above, showing the yellow waiting look. They are
  clickable (spellclick) with a short "Placing Offering" cast.
- A click fills the urn: it turns grey and loses its spellclick. The nearest Avatar of Starvation that has not been
  sent yet walks to it, eats (an emote) and then despawns with a smoke visual.
- When all six urns are eaten, The Hoardmonger loses the sleep aura, stands, roars, and becomes attackable after the
  roar (about 2 s). In our core today he only stops being immune to players at 6/6.
- Bots: the dungeon gate for The Hoardmonger (`characters.bot_dungeon_gate`) has rows only for the gather stage
  (world state 28803 = 6). The urns need their own uses, so that bots click them before they pull.

## Open

- What 252039 (the second Food Offering, with invisible displays) is for. 245821 is the urn.
- Whether retail uses Accept Offering 1239491 to call an Avatar. Our script sends the nearest Avatar not yet sent to each filled urn.
- Whether the urns can be placed before 6/6 (B shows them only after 6/6).
- What a wipe does: whether the urns and Avatars come back.

## Media manifest (untracked)

| url | file | sha256 | duration (s) | section |
|---|---|---|---|---|
| https://youtu.be/nVNY_9VSfgo | /home/accoleon/wowmidnight-runtime/reference-media/den-of-nalorakk-hoardmonger-nVNY_9VSfgo.mp4 | 69ad7141fea880229b46e165677ed80ddc4cc98e22d7ad197164a1661ba485f2 | 1860.2 | 455-490 s |
