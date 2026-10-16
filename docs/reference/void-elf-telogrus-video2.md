# Telogrus Rift - second retail video vs the first (item 564)

Video 2: <https://youtu.be/9-sogHGbDw4?t=502>, 8:22-16:47 (level 90 Midnight character, no ID tooltips;
bottom-left is a static image). Video 1: `lDTOdlIA0bQ` ([`void-elf-telogrus-timeline.md`](void-elf-telogrus-timeline.md)).
Media manifest: [`void-elf-unlock.md`](void-elf-unlock.md). Generated 2026-10-15 with `tools/video-recon`
(speech + ocr + merge; work dir `build/video-recon/void-elf-90/`, git-ignored) plus two extra OCR regions this
video's UI needed: chat at `[20, 412, 420, 125]` and the **minimap coordinate readout** at `[1818, 228, 96, 26]`.

What video 2 adds:
- **Player map coordinates every second** (minimap readout). They convert to world X/Y with `UiMapAssignment`
  44888 (UiMap 972, map 1622, area 9188): `X = 2468.75 - y%/100 * 1483.333`, `Y = 3954.17 - x%/100 * 2225.0`.
  Checked: our Umbric spawn (1372.86, 2889.95) -> 47.83, 73.88, and the player standing next to Umbric reads 48.01, 73.74.
- **Chat timestamps** (`01:08:34 PM ...`). The chat clock is video time + 1:00:12, which places every line against
  the teleports to within a second.
- The narrator talks over the audio, so whisper alone misses lines. Line order is taken from the chat log.

## Positions: video 2 vs our implementation (`TelogrusRift.cpp` at bots 1098a711ee)

The player stops beside each object, so a delta of 1-15 yd means the positions match. A landing point is the
first second after the load; the player may already be moving, so allow about 8 yd.

| point | video map% | video world X,Y | ours world X,Y | ours map% | delta yd |
|---|---|---|---|---|---|
| entry / arrival (8:30) | 49.21, 73.04 | 1385.3, 2859.2 | 1381.5, 2873.4 | 48.57, 73.30 | 15 |
| player beside Umbric, meeting (8:36-8:50) | 48.01, 73.74 | 1374.9, 2885.9 | 1372.9, 2890.0 | 47.83, 73.88 | 5 |
| cube spot, player stop (9:42-9:50) | 49.24, 76.62 | 1332.2, 2858.6 | 1328.0, 2860.0 | 49.18, 76.90 | 4 |
| portal 1, player waits (10:11-10:55) | 49.10, 73.04 | 1385.3, 2861.7 | 1387.3, 2864.6 | 48.97, 72.91 | 3 |
| portal 1 landing (10:56) | 44.06, 63.67 | 1524.3, 2973.8 | 1530.5, 2981.6 | 43.71, 63.25 | 10 |
| repel fight spot (11:20-11:52) | 39.68, 55.90 | 1639.6, 3071.3 | 1630.0, 3061.0 (RepelWave centre) | 40.14, 56.54 | 14 |
| portal 2 (12:22-12:25) | 37.37, 49.43 | 1735.5, 3122.7 | 1738.1, 3123.8 | 37.32, 49.26 | 3 |
| **portal 2 landing (12:26)** | 29.79, 43.44 | 1824.4, 3291.3 | 1870.4, 3310.7 | 28.92, 40.34 | **50** |
| Nhr'ghesh fight spot (12:37-12:55) | 29.00, 40.01 | 1875.3, 3308.9 | 1884.4, 3310.7 | 28.92, 39.40 | 9 |
| portal 3 (13:03-13:08) | 28.86, 38.37 | 1899.6, 3312.0 | 1900.6, 3311.4 | 28.89, 38.30 | 1 |
| **portal 3 landing (13:09)** | 27.71, 28.60 | 2044.5, 3337.6 | 2040.0, 3308.0 | 29.04, 28.90 | **30** |
| forge A stop (13:21-13:24) | 28.82, 27.84 | 2055.8, 3312.9 | 2056.2, 3308.9 | 29.00, 27.81 | 4 |
| forge B stop (13:33-13:43) | 28.34, 21.83 | 2144.9, 3323.6 | 2146.9, 3320.3 | 28.49, 21.70 | 4 |
| forge C stop (13:49-13:50) | 26.34, 24.46 | 2105.9, 3368.1 | 2105.9, 3371.0 | 26.21, 24.46 | 3 |
| Durzaan fight (13:57-14:18) | 27.95, 24.12 | 2111.0, 3332.3 | 2111.4, 3333.4 | 27.90, 24.09 | 1 |
| ending conversation (14:48-15:58) | 28.25, 24.62 | 2103.6, 3325.6 | - | - | - |
| exit portal use (16:01-16:12) | 28.07, 24.37 | 2107.3, 3329.6 | 2105.3, 3332.3 | 27.95, 24.50 | 3 |
| **Stormwind landing (16:20)** (UiMap 84) | 53.62, 15.77 | -8178.5, 791.3 | -8148.0, 822.0 (beside Aysa) | - | **43** |

The cube, the forges, portals 2/3, Durzaan and the exit match to within the player's standoff, independently of
the Zygor and video-1 sources they came from. Both retail videos share the same layout.

## Dialogue: common points

- **Same script and order in both videos.** Video 2's chat log lists every line video 1 has inside the scenario
  (meeting 143641-143647, the "Look out!" yell, Durzaan's intro 141052/141057/142672, the stage 4 transformation
  141054/141055/141056, 142674 at the portal 1 landing, the vortex and void-storm lines, Nhr'ghesh, the forges,
  the boss banter, and the outro 141066-141068 and 143610-143614).
- Stage durations line up wherever the character's level doesn't matter: video 1's meeting runs
  7:37.75 -> 9:24.08 and video 2's runs 8:22 -> 9:56 (+29-32 s offset throughout).

## Dialogue: differences and new details

- **143640 "There, up ahead. That must be Umbric." plays in video 2**, at 01:08:42, 8 s after "We are ready to
  proceed" and as the player arrives (8:30). The player in video 1 ran to the gossip before it played. This
  confirms the 2026-10-14 note: keep 143640, and fire it **on arrival**, not on approach.
- Gossip with Umbric comes 11 s after arrival (01:08:53).
- **Portal 1 is not used until the stage 3 conversation has finished.** The player waits at the portal from
  10:11 to 10:55 (44 s); the last line is Alleria's "Come, champion..." at 01:10:59, and the teleport is at
  01:11:07. Video 1 shows the same 69 s between stage 3 and stage 4. Either retail gates the portal on the
  conversation, or both players waited. Durzaan's **142674 "Even shattered as it is..." starts on the landing**
  (01:11:08 vs teleport 01:11:07): it is an arrival trigger.
- Portal 2: Alleria's "That vortex up ahead..." (01:12:35) plays **before** the portal is used (01:12:38), and
  "This void storm is a..." (01:12:45) plays **after the landing**.
- Nhr'ghesh: Durzaan's "Why do you resist" (01:12:52) plays on the pull and "A pity you remain defiant" at
  01:13:05. "A minor setback" (01:13:19) follows Nhr'ghesh's death, 2 s before portal 3 is used.
- Portal 3: Alleria's "There! Durzaan is using those forges..." (01:13:30) plays 9 s after the landing (01:13:21).
- **Forges are guarded**: 13:32 shows combat with a *Coruscating Voidfiend/Voidbeast* nameplate at forge B;
  Durzaan's "The void will transform you" plays at 1/3 forges. Forge C's shutdown is a white burst, then the
  banner **"Stop the Transformation - New Stage - Defeat the Nether-Prince"**; the final-stage objective reads
  **"0/1 Nether-Walker defeated"** (Durzaan: level 90 elite, humanoid).
- The boss dies about 20 s after the pull at level 90 (video 1: about 50 s); "So be it. Your death is
  regrettable..." (01:14:28), Alleria's "The only thing that will be finished..." (01:14:33), then the death yell.
- Fake hits: whisper matched the narrator's commentary to unrelated rows (275489, 126423, 91257, 143699,
  136142, 134761, 1323). Ignore them.

## Visual details (frames 503-1000 s)

- Portal 1 (8:41-9:50) and the exit are both void rifts. **User, 2026-10-15 (verbatim): "The rift portal in
  Telogrus Rift actually looks correct. It is a large floating void ring object, so 127018 is the correct
  creature. Additionally, the castbar/spell for Teleport used in Telogrus rift actually looks like the Teleport
  spell used in The Ghostlands upon clicking the Teleportation Console - it has the same gear spell id."**
  The exit look is therefore not a delta. The Teleport cast (1325707, item 553 hotfix) should match the
  Ghostlands Teleportation Console's teleport spell (same gear icon).
- The scenario ends with the quest tracker reading "Speak with Aysa Cloudsinger in Stormwind to hear the end of
  this tale". Our quest 48962 ender is already Aysa 126332. Video 1 is an older patch, so its Anduin/Embassy
  scene is not the Midnight turn-in.

## Follow-up deltas for our implementation (item 564)

1. Portal 2 landing: `Portal2Dest` 1870.4, 3310.7 -> retail lands at about **1824.4, 3291.3** and walks
   about 50 yd to the Nhr'ghesh spot (1875, 3309). Nhr'ghesh and the mobs stay where they are.
2. Portal 3 landing: `Portal3Dest` 2040.0, 3308.0 -> retail lands at about **2044.5, 3337.6**.
3. Entry point: retail arrives at about **1385.3, 2859.2**, 15 yd from the 553 entry (1381.51, 2873.42). If this is
   adopted, move the 555 graveyard 90555 with it, in a new migration.
4. 143640: fire it on arrival (about 8 s after the entry cast), not on approach.
5. Portal 1: decide whether to gate it on the stage-3 conversation ending (both videos are consistent with a gate).
6. Arrival-triggered lines: 142674 on the portal 1 landing, "This void storm..." on the portal 2 landing, and
   "There! Durzaan is..." on the portal 3 landing; check what our script fires and where.
7. Forge guards (Coruscating Void* mobs at each forge) and the "Stop the Transformation" banner and "Nether-Walker" objective.
8. ~~Exit portal look~~: 127018 is correct (user). Instead, the Teleport cast should match the Ghostlands Teleportation Console spell (gear icon).
9. Stormwind exit: retail lands at about -8178.5, 791.3 (43 yd from Aysa); ours lands beside her.
