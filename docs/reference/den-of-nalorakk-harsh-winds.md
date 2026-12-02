# Den of Nalorakk (map 2825) - the Harsh Winds gauntlet in Enduring Winter

How the Harsh Winds cycle runs in retail between The Hoardmonger and the Sentinel of Winter, and how parties cross it,
reconstructed from three retail Mythic+ videos (no sniff exists), the client DB2 and the live world DB. Every answer
is marked **observed** (video + time `m:ss`) or **inferred**.

## Sources

- **A** - `Yge9HQFnKEQ` (Method stream, +19 key, top-down camera, Blizzard boss-timeline column right of center):
  window 10:15-15:02, read past it to 16:40.
- **B** - `zjeg6sqM_eo` (+25 key, horizontal timeline bar right of center, voice comms): window 11:57-15:24, read
  from 10:40 to 16:00.
- **C** - `b4pW6VCz4Zs` (Mythic+ key, the narrator's own UI): window 11:51-15:37.
- Pipeline: `tools/video-recon/video-recon fetch` x3 and `speech` on each window; the timeline text was read by
  tesseract over 2 fps crops (the `ocr` command's fixed regions do not fit these layouts); contact sheets at 1 frame
  per 4-5 s and single frames at each wind for the minimap and the fight.
- DB2: `SpellName`, `SpellEffect`, `SpellMisc`, `SpellDuration`. Live world DB: `creature` (map 2825),
  `smart_scripts` of 250478, `areatrigger_create_properties` 44242. Live hotfixes DB: `broadcast_text`.
- The Method guide quotes already in [`den-of-nalorakk-behavior.md`](den-of-nalorakk-behavior.md) (Harsh Winds
  1252825 rows).

## Observations

1. **The warning** (observed, A, B, C): every cycle starts with the raid-boss emote *"[Harsh Winds] begin to form."*
   (the spell link is red in chat) and a timeline entry `<Cast: Harsh Winds>` that counts down about 4 s
   (A 10:27-10:31, 11:17-11:21, 13:47.5-13:51; B 12:29-12:32, 13:19-13:23, 14:09.5-14:13). The emote shows on
   every cycle, not only the first (A 10:27, 11:17.5, 13:48; B 11:38).
2. **The winds** (observed): after the countdown the timeline shows a "Harsh Winds" duration entry for about 10 s
   (A 11:21.5-11:30.5, 13:51.5-14:00.5; B 12:32-12:42.5, 13:23-13:32.5, 14:14-14:22.5). White wind streaks cross the
   whole screen in one direction for that time and stop after it.
3. **The period is 50 s** (observed): warnings in A at 10:27, 11:17, 12:07, 12:57, 13:47, 14:37; in B at 11:39
   (emote only), 12:29, 13:19, 14:09.5, 15:00; winds in C at 11:52, 12:43, 13:33, 14:24, 15:13. So each cycle is
   about 4 s warning, 10 s wind, 36 s calm.
4. **The first cycle starts on reaching Enduring Winter** (observed): B's emote is in chat at 11:38 while the
   subzone text "Enduring Winter" appears at 11:40, with the party still at the dream's edge; A's first emote is at
   10:27 as the party walks from the purple dream into the snow (10:23-10:27); C's first emote is at 11:51 on the same
   edge. **Inferred:** a party-wide (or instance-wide) timer starts when the first player enters Enduring Winter, not
   on combat; whether it restarts per player is not shown.
5. **Cover** (observed, A at every wind 10:31-14:51, frames at 10:36, 11:26, 12:15, 13:05, 13:55): during each wind
   the whole party stands on a brown, snowless patch of ground, and tanks the pack it pulled there; the minimap shows
   those patches as brown areas inside the white snow, and the player arrow is on one at every wind. B's leader
   calls *"Safe one, safe one"* at 12:33.5 during the 12:32 wind and *"Freedom"* (Blessing of Freedom) at 12:30.5 on
   the warning. A's narrator says *"Wait out the winds"* at 13:47.5 on a warning and *"I just wanted to wait out the
   winds and not pull the avatar"* at 14:14 - the party holds position for the wind and moves between winds.
6. **The packs fought in cover, in order** (observed, A, from the target frame and nameplates at each wind):
   10:31 Frigid Mauler pack (with Frostfangs); 11:21 Frigid Mauler + Terra Rumbler; 12:10 Glacial Revenant +
   Avatar of Determination; 13:00 Avatar of Determination; 13:51 Avatar of Determination (pulled early); 14:38 The
   Winter Squall. A crosses the stretch in six cycles (about 5 minutes) at +19; a slower Normal party needs more
   cycles and therefore more stops.
7. **The Winter Squall** (observed, A 14:38-14:58, B 14:44-15:12, C 15:23+): the Squall channels **Harsh Winter**
   1309947 for the whole fight (B's cast bar reads "Harsh Winter 604460", a 7-day channel) inside a swirling white
   ring - the 10 yd areatrigger 44242 (`at_den_of_nalorakk_harsh_winter`). B's 15:00 wind runs during the Squall
   fight.
8. **Killing the Squall stops the winds** (observed): after the Squall dies (A about 14:58, B about 15:12) the
   timeline shows no further `<Cast: Harsh Winds>` through A 16:40 and B 16:00 (one more would be due at A 15:27 and
   B 15:50), the screen has no streaks, and both parties fight the next packs in open snow.

## DB2 and server facts

| spell | facts |
|---|---|
| 1252825 Harsh Winds | instant, duration index 21 (infinite): eff 0 periodic damage every 1000 ms (base points 3 on DifficultyID 2/8/23, 2 on DifficultyID 1); eff 1 aura 336 (mount restrictions); eff 2 aura 260 screen effect 1934. No movement-force or knockback effect: the push is a movement force the server sends separately. |
| 1233904 Sheltered | aura 4 (dummy), infinite, target 25. **Inferred:** applied by a shelter areatrigger on the snowless patches and checked by the wind before it applies 1252825. |
| 1309947 Harsh Winter | aura 395 (areatrigger) -> 44242, 7-day channel; scripted as `at_den_of_nalorakk_harsh_winter` (10 yd, 1309951 + 1309964). |

- The emote *"[Harsh Winds] begin to form."* has **no broadcast_text row** in the live hotfixes DB (searched by text
  and spell id), so a script that sends it needs the row from a later hotfix or a `creature_text` with literal text.
- The Winter Squall 250478 is spawned once at (4519.3,-5300.5,72.9); its SmartAI only casts Harsh Winter on aggro.
- The gauntlet packs (241869, 241872, 241874, 241876, 241911) are spawned from (4260,-5670) to (4556,-5394): the
  path runs from south-east to north-west (x rises, y rises) and ends at the Squall.
- Nothing in the server code or data casts Harsh Winds 1252825 or Sheltered 1233904.

## Shelter positions (client ground textures)

The shelters are the dirt patches the snow does not cover. They come from the client terrain, read from the
CASC copy in `./client` with TrinityCore's vendored CascLib: the map-2825 WDT (FileDataID 6184659) `MAID` chunk
names each tile's minimap and `tex0` files; the gauntlet lies on tiles row 23-24, column 41-42 (`tex0` 6186984,
6186989, 6187044, 6187049). In each `MCNK` the `MCLY` layers and `MCAL` alpha maps (64x64 per chunk, 0.52 yd per
pixel; layer weight = its alpha, base layer = 1 - the sum) give the dominant texture per pixel. Snow is
1589955, 1594664, 1595538; ice 4183853, 4183856; dirt and leaves 5888025, 3893153, 5869897. The minimap tiles
(512 px per tile) show the same patches in brown.

Dirt patches enclosed by snow, in path order from the dream edge to The Winter Squall (centre, extent, area):

| # | centre (x, y) | x range | y range | area yd² | nearby spawns |
|---|---|---|---|---|---|
| 1 | (4423.2, -5575.0) | 4416..4430 | -5583..-5566 | 174 | Terra Rumblers (4422,-5578), (4431,-5574) |
| 2 | (4423.5, -5506.0) | 4413..4434 | -5516..-5496 | 273 | Frigid Maulers (4408,-5531), (4432,-5512) |
| 3 | (4454.9, -5521.2) + (4463.7, -5520.0) | 4447..4466 | -5529..-5514 | 73 | Avatar of Determination (4449.6,-5498) |
| 4 | (4515.6, -5523.6) | 4486..4544 | -5549..-5488 | 1367 | Frigid Maulers (4497,-5535), (4506,-5541); Frostfangs |
| 5 | (4456.9, -5457.3) | 4449..4465 | -5465..-5449 | 190 | Glacial Revenant (4461,-5456), Frostfangs |
| 6 | (4476.3, -5501.1) | 4469..4482 | -5510..-5491 | 64 | Terra Rumbler (4490,-5474) |
| 7 | (4487.3, -5435.2) and (4484.3, -5480.5) | 4481..4491 | -5490..-5417 | 159 | a narrow strip along a ridge |
| 8 | (4468.3, -5393.6) and (4488.0, -5393.8) | 4463..4491 | -5406..-5382 | 163 | Frigid Mauler (4479.8,-5427.5), Glacial Revenant (4496.1,-5383.2) |
| 9 | (4504.2, -5346.6) and (4488.4, -5344.2) | 4485..4509 | -5363..-5335 | 124 | Avatar of Determination (4508.4,-5329.7) |
| 10 | (4540.1, -5374.4) | 4521..4556 | -5382..-5368 | 336 | Frostfangs (4547-4556,-5380..-5394), beside the ice pool |

The Winter Squall stands at (4519.3,-5300.5), north of patch 9. The patches match A's fights: the first wind's
Frigid Mauler pack (4432,-5512) stands in patch 2, and the Avatar of Determination fights (12:10-13:51) are at
patches 3 and 9. **Inferred:** retail applies Sheltered 1233904 by areatriggers on these patches; their exact
retail shapes are not known, so the outlines above are the closest source.

## Open questions

- **Push direction**: the streaks run one way across the screen, but the cameras' headings are unknown. **Inferred
  (unconfirmed):** the wind blows from the Squall down the path (north-west to south-east), pushing players back
  toward the entrance.
- **Damage while sheltered**: no frame shows a player's own aura bar during a wind, so whether Sheltered blocks the
  aura or only its damage is not shown.
- The Snowborne Provisions buff (Night Elf, Troll or bear-form druid: movement forces -50% for 15 min) is not shown
  being picked up in these windows.

## Media manifest (untracked)

| file | url | sha256 |
|---|---|---|
| reference-media/den-winds-a-Yge9HQFnKEQ.mp4 | https://www.youtube.com/watch?v=Yge9HQFnKEQ | d07a601d5fa559135b2f8e7ca41e534e75e5355bb7108bd68e01f07758f8504c |
| reference-media/den-winds-b-zjeg6sqM_eo.mp4 | https://www.youtube.com/watch?v=zjeg6sqM_eo | e829a9a88aee62e94f8b6b6bbd6227121ce11d658a58276bc82e0be5f33beaa9 |
| reference-media/den-winds-c-b4pW6VCz4Zs.mp4 | https://www.youtube.com/watch?v=b4pW6VCz4Zs | 9b238657936a36c27ca22faaafe089e5cf2a62cf7860e00d5c118181fcb89fcd |
