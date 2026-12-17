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
| 1233904 Sheltered | aura 4 (dummy), infinite, target 25. **Inferred:** applied by a shelter areatrigger on the shelter patches and checked by the wind before it applies 1252825. |
| 1309947 Harsh Winter | aura 395 (areatrigger) -> 44242, 7-day channel; scripted as `at_den_of_nalorakk_harsh_winter` (10 yd, 1309951 + 1309964). |

- The emote *"[Harsh Winds] begin to form."* has **no broadcast_text row** in the live hotfixes DB (searched by text
  and spell id), so a script that sends it needs the row from a later hotfix or a `creature_text` with literal text.
- The Winter Squall 250478 is spawned once at (4519.3,-5300.5,72.9); its SmartAI only casts Harsh Winter on aggro.
- The gauntlet packs (241869, 241872, 241874, 241876, 241911) are spawned from (4260,-5670) to (4556,-5394): the
  path runs from south-east to north-west (x rises, y rises) and ends at the Squall.
- `instance_den_of_nalorakk.cpp` applies Harsh Winds 1252825 and Sheltered 1233904 by each player's position.
- **The wind's streaks and sound** come from Wind Visual 1233875: SpellXSpellVisual 470024 -> SpellVisual 161413,
  whose only SpellVisualEvent (504133) plays kit 231116 (six ModelAttach of `10xp_wind_10.m2` and SoundKit 319129)
  from AreaTriggerStart to AreaTriggerEnd. The visual plays on an areatrigger that names 1233875 as its
  SpellForVisuals; a cast of 1233875 and SMSG_PLAY_SPELL_VISUAL 161413 show nothing. Harsh Winds' own ScreenEffect
  1934 ("World - Area Denial - Generic Wind - Speed Low") gives only a tint and the frostbite aura model
  (SpellVisual 168010, kit 241896) on an unsheltered player.

## Shelter positions (client ground textures and doodads)

The shelters are the bright brown leaf-and-dirt patches with boulders or ice blocks on them or at their rim. They
come from the client terrain, read from the CASC copy in `./client` with TrinityCore's vendored CascLib: the map-2825
WDT (FileDataID 6184659) `MAID` chunk names each tile's minimap, `tex0` and `obj0` files; the gauntlet lies on tiles
row 23-24, column 41-42 (`tex0` 6186984, 6186989, 6187044, 6187049). In each `MCNK` the `MCLY` layers and `MCAL`
alpha maps (64x64 per chunk, 0.52 yd per pixel; layer weight = its alpha, base layer = 1 - the sum) give the dominant
texture per pixel. Snow is 1589955, 1594664, 1595538; ice 4183853, 4183856. Two ground textures are not snow:

- **12zam_grass03 (5888025)**: the bright brown leaf-and-dirt patches at the sides of the route. Each has boulders
  (the unk_exp11_59134xx models) within 0-3.7 yd, or 8dru_icechunk models / 10du_infinitedungeon_ice WMOs within
  0.8-4 yd, in the `obj0` `MDDF`/`MODF` placements. These are the shelters.
- **12zam_dirt02 (5869897)**: the dark dirt strips along the middle of the route, with no rocks. Open ground: the
  wind reaches a player standing on them.

10hgl_browngrass01 (3893153) does not appear in this stretch. Overhead client shots of every kept and dropped patch
confirm the split.

Shelters in path order from the dream edge to The Winter Squall (each fitted with axis-aligned ellipses of equal
area; `ShelterPatches` in `instance_den_of_nalorakk.cpp` holds the same ellipses):

| # | ellipses (centre x, y; radius x, y) | area yd² | rock or ice at the rim | nearby spawns |
|---|---|---|---|---|
| 1 | (4423.1,-5575.2; 6.3,5.2) | 103 | boulder 5913412 | Terra Rumblers (4422,-5578), (4431,-5574) |
| 2 | (4402.7,-5531.5; 4.1,4.4) | 57 | boulders 5913409, 5913412, 5913417 | Frigid Mauler (4408,-5531) |
| 3 | (4423.1,-5506.5; 9.4,9.2) | 273 | boulders 5913409, 5913411, 5913417; icechunk c02 | Frigid Mauler (4432,-5512) |
| 4 | (4517.7,-5538.7; 11.7,9.0), (4499.0,-5533.3; 10.4,14.8), (4523.4,-5498.2; 9.6,9.2), (4533.6,-5515.9; 7.1,12.1) | 1359 | boulders on the ring; its centre is snow | Frigid Maulers (4497,-5535), (4506,-5541); Frostfangs |
| 5 | (4456.5,-5457.8; 8.3,7.3) | 190 | boulders 5913408, 5913409, 5913417 | Glacial Revenant (4461,-5456), Frostfangs |
| 6 | (4467.9,-5394.1; 5.3,4.9) | 83 | icechunk a01, c01, c03 | Frigid Mauler (4479.8,-5427.5) |
| 7 | (4488.1,-5344.6; 3.6,3.5) | 39 | icechunk b02; ice02/ice03 WMOs | Avatar of Determination (4508.4,-5329.7) |
| 8 | (4539.8,-5375.1; 16.9,6.5) | 346 | icechunk a01, b01, b02, c02 | Frostfangs (4547-4556,-5380..-5394), beside the ice pool |

The Winter Squall stands at (4519.3,-5300.5), north of shelter 7. The first wind's Frigid Mauler pack (4432,-5512) in
A stands on shelter 3. **Inferred:** retail applies Sheltered 1233904 by areatriggers on these patches; their exact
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
| reference/media/den-winds-a-Yge9HQFnKEQ.mp4 | https://www.youtube.com/watch?v=Yge9HQFnKEQ | d07a601d5fa559135b2f8e7ca41e534e75e5355bb7108bd68e01f07758f8504c |
| reference/media/den-winds-b-zjeg6sqM_eo.mp4 | https://www.youtube.com/watch?v=zjeg6sqM_eo | e829a9a88aee62e94f8b6b6bbd6227121ce11d658a58276bc82e0be5f33beaa9 |
| reference/media/den-winds-c-b4pW6VCz4Zs.mp4 | https://www.youtube.com/watch?v=b4pW6VCz4Zs | 9b238657936a36c27ca22faaafe089e5cf2a62cf7860e00d5c118181fcb89fcd |

## Mythic+ videos D-G (second recon)

Four more Mythic+ windows, read for the first wind, the cover, the Glacial Tomb and the end of the winds. Every answer
is marked **observed** (video + time `m:ss`) or **inferred**.

### Sources

- **D** - `4AJLs8k_3Dg` (+22 key, high zoomed-out camera, party voice comms): window 17:20-21:51. No timeline addon,
  and the raid-boss emote does not show. The wind times come from the comms and the 50 s period.
- **E** - `-MuXQmuXYA0` (Method stream, +19 key, top-down camera): window 11:12-14:36. The party frames show each
  member's debuffs (Harsh Winds, Sheltered, Glacial Tomb).
- **F** - `UFyzkhkLk8Y` (+23 key, top-down camera, Blizzard boss timeline at the left, voice comms): window
  12:19-15:26, read up to 15:55. This is the clearest source: the timeline shows `<Cast: Harsh Winds>` and the
  Harsh Winds countdown, and the party frames show Harsh Winds, Sheltered and Glacial Tomb icons per member.
- **G** - `lVyntSZCU-A` (+20 key, normal third-person camera, voice comms): window 10:36-15:35. The raid-boss
  emote shows. The player's own debuff slot (top right) shows Harsh Winds, Sheltered and Harsh Winter.
- Pipeline: `tools/video-recon/video-recon fetch` x4 and `speech` on each window; 1 fps frames OCR'd with tesseract
  for the timeline and nameplate text; contact sheets at 1 frame per 3-4 s; 1 fps strips of the party-frame and
  debuff regions; single frames and minimap crops at each wind.
- DB2: `SpellName`, `SpellEffect`, `SpellMisc` for 1241463, 1241464, 1241468 (Glacial Tomb), 1240280 (Pulverize),
  1233904 (Sheltered), 1252825 (Harsh Winds).

### Observations

1. **The wind schedule** (observed F, G): the F timeline shows `<Cast: Harsh Winds>` at 12:21, 13:11, 14:01 and
   14:51. The Harsh Winds bar then counts down 10 s (12:24-12:34, 13:14-13:24, 14:04-14:14, 14:54-15:04). This is the
   same 4 s warning, 10 s wind and 50 s period that A and B show. G's emote *"[Harsh Winds] begin to form."* is on
   screen at 10:38-10:39. G's player takes Harsh Winds at 13:12, which is exactly three periods later. **Inferred**
   from that period: G's winds are at about 10:42, 11:32, 12:22, 13:12, 14:02 and 14:52, E's at about 11:20, 12:10,
   13:00, 13:50 and 14:40, and D's at about 17:31, 18:21, 19:11, 20:01, 20:51 and 21:41 (D's comms: *"We're getting
   winds in five seconds"* at 19:56).
2. **Where the first warning finds the party.**
   - F (observed): the emote and `<Cast: Harsh Winds> 3.0` appear at 12:21. The party is on the purple dream grass
     at the snow edge, dragging the dream-edge Frostfangs and a Territorial Matriarch. The subzone text "Enduring
     Winter" showed at 12:19.
   - G (observed): the minimap label already reads "Enduring Winter" at 10:32, and the emote shows at 10:38. The
     party is still fighting the dream-edge Frostfang + Territorial Matriarch pack on the grass. Wind streaks cross
     the snow beyond them at 10:45.
   - E (observed): the party is already on the snow, walking up the path, when the wind begins at about 11:18.
   - D (observed): the subzone text is at 17:23. At 17:24-17:25 the chat shows Loa Speaker Nanea: *"Seasons in de
     loa's mind are changin'. All you can do is take shelter from de rising winds."* (This line is not in the earlier
     reading. Its broadcast_text row was not checked.)
3. **How long they stand in the first wind, and what the first cover is.**
   - F (observed): the party keeps running forward into the snow. Harsh Winds shows on three members at 12:24,
     the first second of the wind. The player is Sheltered at 12:25, the druid at 12:29, and the last member
     (Arxbwah) at 12:31. So the party spends 1-7 s in the wind, then stands the rest of it on a dirt patch at the
     foot of a lone dark boulder, about 15-20 yd into the snow (frame 12:26).
   - E (observed): Harsh Winds is on all four other members from 11:20. They are Sheltered between 11:22 and 11:30,
     so they spend 2-10 s in the wind.
   - G (observed): no Harsh Winds icon on the player during 10:42-10:52 while on the dream grass. The dream's own
     buff stays up until 10:47. The party finishes the pack, runs onto the snow in the calm (10:53-11:02) and is
     Sheltered on the first rock patch at 11:03.
   - **Inferred:** the dream ground is outside the wind, so a party that is still at the dream edge when the
     warning comes can wait there.
   - Nobody steps back from the snow into the dream in D-G. F and E push forward through the wind to the first
     rock, and G simply had not left the dream yet.
4. **The safe zone** (observed F, G, E): the cover is a dirt patch with a dark boulder or rock outcrop standing on it
   or at its edge. These are the dirt patches of the table above.
   - **Sheltered 1233904 is a visible aura:** an icon of a white rock overhang (icon file 236351 in DB2) on each
     member who stands on the dirt. It appears within about 1 s of stepping onto the patch, in a wind or in a calm
     (F 12:45, G 11:03, E 11:22). It removes Harsh Winds within about 1 s (F 12:25: Fauni shows both icons, then
     only Sheltered at 12:26).
   - **Sheltered lasts 2-5 s after leaving the dirt:** F 12:34-12:37 and 14:14-14:19, G 13:03 (the icons drop a few
     seconds after the party walks off).
   - **The whole patch counts, not only the boulder's lee** (observed F 12:45-14:12): all five members stay Sheltered
     while they fight a large pull spread over one big leaf-and-dirt patch.
   - **The first F boulder** (12:26, observed): the dirt lies on the side of the boulder away from the streaks, and
     the party stands on that dirt. A member still in the open snow beyond the dirt (Arxbwah) keeps Harsh Winds
     until 12:31.
   - **The screen** (observed): during a wind, white streaks cross the screen whether or not the player is
     Sheltered. No colour or frost change was seen between Sheltered and unsheltered.
5. **Per wind.**

   | video | wind | where the party is | fights a pack there | anyone out in the wind |
   |---|---|---|---|---|
   | F | 12:24-12:34 | first boulder patch (observed) | the dream-edge Frostfangs and Territorial Matriarch dragged along (observed) | 3 members for 1-7 s (observed) |
   | F | 13:14-13:24 | big leaf-and-dirt patch (observed) | big pull: Avatar of Determination, Frigid Maulers, Glacial Revenant, Terra Rumbler, Frostfangs (observed) | no (observed: all Sheltered) |
   | F | 14:04-14:14 | same big patch (observed) | the same pull, finishing it (observed) | no until 14:13, when the party leaves; the player shows Harsh Winds at 14:15 (observed) |
   | F | 14:54-15:04 | at The Winter Squall (observed) | Squall + Avatar of Determination pack (observed) | no Harsh Winds icon on anyone inside the Squall's Harsh Winter ring (observed) |
   | G | about 10:42-10:52 | dream edge, on grass (observed) | Frostfangs + Territorial Matriarch (observed) | no Harsh Winds on the player (observed) |
   | G | about 11:32 and 12:22 | rock patches (observed: Sheltered 11:03-13:02 without a break) | Frigid Maulers, Glacial Revenants, Terra Rumbler (observed) | no (observed, player only) |
   | G | 13:12-13:22 | arriving at the next patch (observed) | the Frigid Mauler / Glacial Revenant / Terra Rumbler pack standing on it (observed) | the player and three members for about 2 s (observed 13:12-13:13) |
   | G | about 14:02 | rock patch (observed: Sheltered 13:14-14:40) | packs (observed) | no (observed, player) |
   | G | about 14:52 | at The Winter Squall (observed) | Squall fight (observed) | the player has only Harsh Winter (observed) |
   | E | about 11:20-11:30 | first patch (observed) | Frigid Mauler + Terra Rumbler pull (observed) | all four other members for 2-10 s (observed) |
   | E | about 12:10, 13:00, 13:50 | patches (observed: Sheltered 11:22-14:08 without a break) | Glacial Revenant, Avatar of Determination packs (observed nameplates) | no (observed) |
   | D | 17:31, 19:11, 20:01 | dirt patch beside a dark rock (observed 17:40) | very large pulls (observed nameplates) | not readable |

   Matching to the patch table (**inferred**, low confidence): F's big leaf-and-dirt patch is the largest one, so
   probably patch 4. F's first boulder lies a short way past the dream edge with no pack on it, so it is patch 1 or a
   small patch the table does not split out. The other covers could not be placed: the minimaps are zoomed out and
   do not show the small patches.
6. **Movement between winds** (observed):
   - The parties cross the snow in the calms. F walks from the first boulder to the big patch during 12:35-12:45.
     It leaves the big patch at 14:13, right at the end of the third wind, and runs about 25 s across open snow to
     The Winter Squall (14:13-14:38).
   - G leaves a patch at 13:03, runs about 9 s and is caught by the 13:12 wind about 2 s short of the next patch
     (comms: *"Get out of here. Are we gonna make it?"* at 13:00 and *"It's so sketchy that there's like no timer"*
     at 13:04).
   - D's comms pick the larger of two patches (*"this spot is like slightly bigger than the other one"* at 19:33).
     D also crosses with the warlock's Demonic Gateway (*"We're all taking gate here"* at 21:18). **Inferred** from
     the comms.
   - Pulls start in calms and the packs are dragged onto the next patch: F engages the Avatar of Determination pack
     at 12:47 in the calm; G arrives at the pack's own patch as the wind starts.
   - A party stays on one patch through two or three winds while it kills a big pull (F 12:45-14:12; G 11:03-13:02;
     E 11:22-14:08).
7. **Glacial Tomb.** The Avatar of Determination casts Glacial Tomb (a 2 s cast bar, F 12:47-12:49). The cast
   1241463 hits every player in range. Glacial Tomb 1241464 roots (aura 26), deals periodic damage every 2 s and
   summons the tomb creature 246591 through 1241468. So 246591 is the tomb's creature entry, not a spell. A tombed
   player is rooted, not stunned, and can still cast.
   - F 12:49 (observed): four of five are tombed (not the player). Three or four "Glacial Tomb" nameplates of 1.2M HP
     lose health. Each member is freed when their tomb dies: most at 12:55 (6 s), Arxbwah at 12:57 (8 s).
   - F 13:08 (observed): four tombed, all free by 13:11 (3 s).
   - F 14:44 (observed): all five are tombed, the player included (the "Rooted" text, and the icon on his own
     debuff bar). The players break their own and each other's tombs: the tomb nameplates fall from 85% to 7-9% in
     about 4 s (14:45-14:48), and all are free by 14:51. Comms: *"can I have freedom here"* at 14:42 (Blessing of
     Freedom) and *"break me up, break me up"* at 14:45.
   - Right after, at 14:47, the Avatar of Determination casts Pulverize (3.9 s cast bar), which is why the tombs must
     be broken quickly.
   - F 15:04-15:09 (observed): another tomb lasts about 5 s.
   - E 14:20-14:25 (observed): a tomb during the Squall fight is freed in 3-5 s.
   - D (observed): *"Glacial Tomb"* text at 20:07, during the 20:01 wind. D's comms before that wind say *"don't get
     rooted out in the wind. Go in, go in"* (19:58).
   - The tank keeps the pack while tombed (**inferred**): F's tank, the bear druid, is among the tombed. The pack
     nameplates stay clumped on the party during 12:49-12:57 and 14:44-14:51. A root does not stop the tank's
     attacks or threat.
8. **Push and streak direction** (observed F, G):
   - The streaks are long straight bands with no visible head or tail, so the direction they blow cannot be read.
     The axis of the streaks lies about 45 degrees to the path in F (12:26-12:34) and roughly along the path in G
     (13:13).
   - No player is seen sliding or being pushed: F's Arxbwah stands in the open snow 12:24-12:31 and walks onto the
     dirt normally.
   - **Inferred** from the F boulder (dirt and party on the side away from the incoming streaks): the wind comes from
     ahead along the path, which agrees with the earlier inference that it blows from the Squall towards the entrance.
     This is not confirmed.
9. **The Winter Squall and the end of the winds.**
   - F (observed): F pulls the Squall together with an Avatar of Determination pack at 14:38. A Harsh Winter channel
     bar (604510) sits under the Squall's nameplate, and its ring is drawn around the fight. All five carry a Harsh
     Winter debuff icon (a blue swirl, different from the Harsh Winds icon) from 14:40. The 14:54 wind runs during the
     fight; no one inside the ring shows Harsh Winds or Sheltered.
   - F (observed): the Squall's nameplate is last read at 15:24, and the timeline shows no `<Cast: Harsh Winds>` at
     the 15:41 slot or later through 15:55.
   - G (observed): the Harsh Winter icon leaves the player at 15:28, after the Squall fight from 14:42.
   - **Inferred:** inside the Harsh Winter ring the Squall's aura stands in for the wind. Harsh Winds is not applied
     there, or the client does not show it. This confirms that killing the Squall ends the winds (observation 8 of
     the earlier reading).

### Changes to the earlier reading

- **Sheltered 1233904 is a real aura.** Retail shows it on every player standing on a dirt patch, in calm or wind.
  It covers the whole patch, removes Harsh Winds within about 1 s, and lasts 2-5 s after the player leaves the dirt.
  Before, it was only inferred.
- **The first wind can catch a party still at the dream edge** (G) or on its first steps into the snow (F). On the
  dream grass no Harsh Winds applies. In the snow the party runs forward 15-20 yd to the first boulder patch and
  spends 1-7 s in the wind (F) or 2-10 s (E). Nobody steps back.
- **Harsh Winds is not applied inside The Winter Squall's Harsh Winter ring** (F 14:54-15:04). The earlier
  reading had B's wind "during the Squall fight" without the aura detail.
- **The parties stay on one large patch for two or three winds** while they kill a big pull. They leave right as a
  wind ends, so they cross in the calm.
- **Glacial Tomb** is the Avatar of Determination's spell 1241463 / 1241464. It roots every player in range and
  summons the tomb creature 246591 (via 1241468). Players are freed by killing their tombs in 3-8 s; tombed players
  attack too. Pulverize follows the tomb.
- Loa Speaker Nanea's line *"Seasons in de loa's mind are changin'. All you can do is take shelter from de rising
  winds."* is said on entering Enduring Winter (D 17:24).

### Media manifest (untracked)

| file | url | sha256 |
|---|---|---|
| reference/media/den-winds-d-4AJLs8k_3Dg.mp4 | https://www.youtube.com/watch?v=4AJLs8k_3Dg | 9c02482ed1ec53b752e641b823a3a0f0822734d41a23684fc2be7f55a2cac768 |
| reference/media/den-winds-e--MuXQmuXYA0.mp4 | https://www.youtube.com/watch?v=-MuXQmuXYA0 | 911372bbf08e19bcb6da68cbf55dbde092f16f696593447edc340a6b4fef2c5f |
| reference/media/den-winds-f-UFyzkhkLk8Y.mp4 | https://www.youtube.com/watch?v=UFyzkhkLk8Y | 02a76fc067bd87c3299109ea8fb48be982edc047b990ee4e2d87910033071f68 |
| reference/media/den-winds-g-lVyntSZCU-A.mp4 | https://www.youtube.com/watch?v=lVyntSZCU-A | 9321d7685d96ba915bc573b563ea9967bfbd62d7de2add5f27014b7776ee0094 |
