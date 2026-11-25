# Den of Nalorakk (map 2825) - retail traversal and dialogue

How the retail dungeon is entered, crossed and finished on Normal, reconstructed from three retail videos
(no sniff exists), the client DB2 (`JournalEncounter`, `UiMapAssignment`, `ConversationLine`, `AreaTable`),
`hotfixes.broadcast_text` and Zygor's travel data. Boss combat is out of scope (the bosses are already
scripted). Every answer is marked **observed** (video + time) or **inferred**; times are video time `m:ss`.

## Sources

- **A** - `a1zlQ8wL5Ak`: Normal, a follower dungeon (one player, Zul'jarra plus the follower NPCs Captain
  Garrick, Shuja Grimaxe, Meredy Huntswell, Crenna Earth-Daughter). Clean chat frame (every NPC line as
  text), the map opened several times. Queue at 0:15, loading screen 0:24, end 15:19.
- **B** - `nVNY_9VSfgo`: Normal, a dungeon-finder party of five players (narrator Cocidiae). Voiced lines,
  talking-head boxes and speech bubbles; the narrator talks over most of it. Starts at the hub pyre (0:09).
- **G** - `e1-AWoHXfUk`: a healer guide over a Mythic Keystone (+19, test realm) run, commentary on every
  trash pack and boss. Used for the route and the offering mechanic; its differences from Normal are listed
  where they show.
- Zygor: `ZygorGuidesViewer/Guides-Retail/Dungeons/ZygorDungeonCommonMID.lua` (boss kill points) and
  `Libs-Retail/LibRover-1.0/data_dungeons.lua:1279-1283` (the dungeon's three teleport links), floors from
  `LibRover-1.0/data.lua:82`: `Den of Nalorakk/0` = UiMap 2564 (the hub cave), `/1` = UiMap 2514 (the dream:
  The Foraging and Enduring Winter), `/2` = UiMap 2513 (The Heart of Rage, Nalorakk's temple).
- Map conversion (`UiMapAssignment`, map 2825): world `x = maxX - uiY*(maxX-minX)`, `y = maxY - uiX*(maxY-minY)`
  with UiMap 2564 x 4395..4535 / y -5015..-4805, UiMap 2514 x 4014.58..4764.58 / y -5856.25..-4731.25,
  UiMap 2513 x 4500..5129.17 / y -5350..-4406.25.
- Spawns compared against: the live DB's map-2825 creature and gameobject spawn lists.

Pipeline (`tools/video-recon/video-recon`, the wow-video-recon skill): `fetch` x3, `speech` on all three,
`ocr` on A and B, `merge` with `--broadcast-dump`, `--creature-text-dump`, `--names`, `--seed-ids
296800-303700`. Two adaptations for A, whose chat frame sits at x 0-385, y 945-1070 and shows no
timestamps: a `--regions` file with that chat box, and a pre-pass that prefixes each `Name says:` OCR line
with a pseudo-clock hashed from its first letters (`parse_chat` keys entries by their clock). The spec is
built from A (the only video with every dungeon line as readable text); B's voice and talking heads
cross-check each line.

## Media manifest (untracked)

| file (in `/home/accoleon/wowmidnight-runtime/reference-media/`) | source | sha256 | notes |
|---|---|---|---|
| `den-of-nalorakk-a-a1zlQ8wL5Ak.mp4` | https://www.youtube.com/watch?v=a1zlQ8wL5Ak (yt-dlp) | `541c8360206e9167eda8af8dc2dde36e0383e0fe3b0abe9a85a1c27a7b59d9d9` | 1920x1080, 15:57; Normal, follower dungeon, chat frame readable |
| `den-of-nalorakk-b-nVNY_9VSfgo.mp4` | https://www.youtube.com/watch?v=nVNY_9VSfgo (yt-dlp) | `06d7fc1d919632fc9f605c8955d703f0df23ecbb853f80b5a51ce0f6ed1650a9` | 1920x1080, 31:00; Normal, five-player finder party, voiced + talking heads |
| `den-of-nalorakk-guide-e1-AWoHXfUk.mp4` | https://www.youtube.com/watch?v=e1-AWoHXfUk (yt-dlp) | `0e5f5a8ff13966040d295f85d32846468b1c2cb7c728d2e22d78479970b9489d` | 1920x1080, 28:33; Mythic Keystone guide with commentary |

## Traversal

The dungeon is a loop: hub cave -> (pyre) -> the dream (The Foraging, The Hoardmonger, Enduring Winter,
Sentinel of Winter) -> (pyre) -> hub cave -> Cave Door -> The Heart of Rage -> Nalorakk. The boss order is
fixed by that layout.

### 1. The start

- **Arrival** (observed, A 0:26-0:27): after the loading screen the party stands at the instance entrance
  and looks up a path to a lit campfire where Zul'jarra stands; banner *"Den of Nalorakk - Prove your
  strength by enduring Nalorakk's Trials."*, objectives 0/1 The Hoardmonger / Sentinel of Winter / Nalorakk.
  The nearest spawns to the arrival are Instance Portal 252248 (4410.7,-4919.9) and the Path Helpers at
  4433-4440,-4914..-4923; the pyre is ~70 yards ahead (+x, north). No talking to Zul'jarra is needed.
- **Zul'jarra's lines** (observed, A 0:35 chat; B 0:09.5 voice): as the player reaches the pyre she says
  *"Dis must be de fire Lilaju spoke of."* (297847) then *"Sit and we will start de ritual--but be ready.
  Dis is de Loa of War. What ever he dreams of, we must complete de trial."* (297849), one conversation
  (ConversationLine 85403 -> 85404).
- **The click** (observed, A 0:36-0:37, frame a-37): right-click Ethereal Pyre -> gossip window *"The bonfire
  dances with whispers of an unproven fate, beckoning you closer."* (BroadcastText 294690) with the one option
  **"<Meditate on the sound of the flames.>"**. No cast bar and no channel follow.
- **What happens** (observed, A 0:38-0:43; B 0:12-0:24): the player sits and gets a green sleep "Z" over the
  head; blue-white wisps rise from the sleepers (A 0:40, B 0:20); the top-centre widget **"Offerings
  Acquired: 0/6"** appears (B 0:19, still at the hub); the screen **fades to black** (A 0:42, B 0:22) - no
  loading screen - and lifts in the dream ("The Foraging" on the map, A 0:44; B 0:24-0:26) with
  "Discovery: Waystone" (G shows "New Respawn Point" in the same place).
- **Per player** (observed, B 0:12-0:21, crop of the pyre): the party members fall asleep one at a time as
  each reaches the pyre (one at 0:12, the next at 0:15, more at 0:18-0:21); the narrator's own gossip window
  is at 0:14. **Inferred:** each player clicks the pyre and is moved alone; no video shows one click moving
  the whole party. In A the follower NPCs and Zul'jarra fall asleep with the player (A 0:38-0:40).
- **Arrival in the dream** (observed, B 0:26: a campfire beside a large glowing Waystone stone): matches
  wing Ethereal Pyre 613266 (4339.5,-4942.7,103.9) and Waystone 247012 (4339.9,-4931.4,105.6). Zygor's link
  `Den of Nalorakk/0 50.84,34.71 -x- /1 19.54,55.31` is hub pyre -> (4349.8,-4951.1), 13 yards from 613266.
  Loa Speaker Nanea greets the party there (Dialogue below); her spawn 244889 stands at (4316.6,-4958.4,100.6).

### 2. Boss order and route

Fixed (observed in A, B and G; Zygor lists the same order): **The Hoardmonger -> Sentinel of Winter ->
Nalorakk**.

- **The Foraging** (observed, A 0:44-4:15; G 0:22-6:00): six offerings must be gathered before The
  Hoardmonger: G names them as one berry bush (a Keen-Eyed Striker eagle spawns when it is clicked: chat
  *"An eagle descends down to nearby berries!"*, B 0:28), four Barrel of Apples and one fishing pool (Salmon
  Pool), gathered in any order; the tank in G fishes while the others click barrels. Nanea answers each
  offering (300982/300983/300984). Trash on the way: Keen-Eyed Strikers, Spirit of Hunger, Territorial
  Matriarch with Curious Yearlings, Earthwhisper Tenders, Thornclaw Gatherers; G's tank picks the middle of
  three paths (left, the river, the middle) - the choice is free.
- At 6/6 (observed, A 4:00-4:07): emote *"Avatars of Starvation sense a surplus of supplies and twitch in
  anticipation of a feast!"*, then Nanea's Hoardmonger lines; the fight starts at ~4:30 in the arena
  where (inferred) the offerings are piled (LT Offering Stalker 245825 at 4269.1,-5209.7; Avatar of Starvation spawns and
  The Hoardmonger 241812 around 4242,-5251,109). Zygor kill point
  `/1 45.36,68.40` = (4251.6,-5241.6).
- **The Hoardmonger dies** 5:33 (A). The party walks on through a cave tunnel past a glowing Waystone
  ("Discovery: Waystone", A 5:36-5:42), into a second Foraging valley (Thornclaw Gatherers, Earthwhisper
  Tenders, A 5:51-6:15), up a hill (6:15-6:24), across a wind-swept bridge (B 12:12 narrator: "crossing
  this bridge is very dangerous... when the wind blows, you can blow off and die"), past the Looming Tempest
  (A 6:45) and into **Enduring Winter** (zone text A 7:00): snow pools with Frostfangs, Terror Rumblers,
  Frigid Maulers, Glacial Revenants, Avatars of Determination and a Winter Squall (G 9:02-14:46; emote
  *"Harsh Winds begin to form."*, A 10:00), to the **Sentinel of Winter** arena (A 10:30-11:56).
- All of that is on foot (observed): no teleport, pyre or loading between the wing start and the Sentinel.

### 3. After The Hoardmonger

- **Observed (A 5:33-7:00):** nothing wakes the party; there is no teleport and the wing pyre 613266 is not
  used again. The party walks out of the Hoardmonger arena (past a second Waystone, A 5:36-5:42) and on to
  Enduring Winter. The waking happens after the **Sentinel of Winter** instead (question 5).
- **Inferred:** Waystone 247012 at the wing start is a respawn point ("New Respawn Point" in G 0:30), not an
  exit; the Waystone beside the Hoardmonger arena has no spawn in our data.

### 4. Cave Door 570512

- **Closed** (observed): A 0:35 (frame a-35, top right) and B 0:19 - the stone door behind the hub pyre
  shows its two green gem panels.
- **Open** (observed): A 12:19-12:21 (frames a-739, a-740, a-741) - an open archway onto a blue-lit outdoor
  temple; the party walks through it at 12:21 (B 21:42). Wisps stream into the door at 12:14-12:16 (a-736);
  the door is gone by 12:19.
- **When** (inferred): it opens when the party wakes back at the hub after the **Sentinel of Winter** (the
  party lands at the hub at 12:10 and the wisps fly at 12:14). No video shows it open earlier, and the hub
  is not visited between the start and that return. Creature Ethereal Pyre 261055 stands exactly on the
  door (4526.5,-4905.7); it may carry the wisp visual (unconfirmed). Zygor's link
  `Den of Nalorakk/0 49.31,20.27 -x- /2 52.18,88.13` is (4506.6,-4908.6) -> (4574.7,-4898.7): the walk
  through this door onto floor 2.

### 5. Sentinel of Winter

- **Where** (observed + client data): in the dream, at the end of Enduring Winter (AreaTable 16390), on the
  same map floor as The Foraging (UiMap 2514). Zygor kill point `/1 42.61,23.57` = (4587.8,-5210.6); the
  journal point (4587.1,-5213.5) is the same place. It is far from the hub (~320 yards: +107 x, -301 y, and in the
  dream, not reachable on foot from the hub), and has nothing to do with the Cave Door or Nalorakk's room.
- **No spawn in den_creatures.tsv is near it**: the nearest are the Foraging spawns at x <= 4350
  (~240 yards south, -x). The whole stretch after The Hoardmonger (second valley, bridge, Looming Tempest,
  Enduring Winter trash) has no spawns in our data. The z 52.2 is unsourced; no video gives a height.
- **How the party gets there**: on foot from The Hoardmonger (question 2), ~5 minutes in A (5:33-10:30).
- **After the kill** (observed, A 11:56-12:10; B 21:15-21:36): an **Ethereal Pyre** campfire appears in the
  arena with Loa Speaker Nanea's blue spirit beside it (A 12:02, frame a-722); she says *"Impressive..."*
  and *"Come back to de fire. Your last trial awaits you."*; each player clicks the pyre (B 21:27 gossip
  window, same option), sleeps, fades (B 21:33) and wakes at the **hub pyre** (A 12:10 "Dreamer's Passage"
  map; B 21:36) with "Discovery: Waystone" and a glowing Waystone beside the hub pyre. Zygor's link
  `/1 39.98,24.10 -x- /0 50.84,34.71` is (4583.8,-5181.0) -> the hub pyre: the snow pyre stands ~30 yards
  west (+y) of the kill point. Two white spirit figures stand at the hub pyre after the return (A 12:12-12:20,
  B 21:36-21:39). No snow pyre and no hub waystone exist in our spawns.

### 6. Nalorakk

- **Approach** (observed, A 12:21-13:04; B 21:42-27:00): through the open Cave Door into an outdoor temple
  ("The Heart of Rage" on the map, A 12:24); down stairs and a stone causeway with packs of Ruthless
  Totemcallers, Stormbound Mystics, Grizzled Warbringers, Bonded Beasttamers with Loyal Saberfangs (A
  12:30-13:00, G 18:15-21:30) - these match our spawns at x 4617-4940, z -56..-10. A Stormbound Mystic
  yells *"We got some worthy challengers to face de Loa of War, now. Good luck, hash'ura!"* on the way down
  (B 21:45, G 18:16; not in the broadcast_text dump). Then stairs up into the square arena (A 13:02-13:04,
  frame a-783: Nalorakk visible at the top).
- **Vine Door 581781** (observed only as absent): nothing blocks the stair entrance when the party arrives
  (A 13:03); no video shows vines closing behind the party. Our spawn is state 0 (open) at (4954.7,-4853.3),
  beside the arena's Zul'jarra.
- **The trial before the boss** (observed, A 13:07-13:40, frame a-787): Zul'jarra stands at the arena edge,
  Loa Speaker Nanea <Devout of Nalorakk> in the middle, Nalorakk <Loa of War> at the far end, not attackable.
  Arrival starts conversation 85315: Zul'jarra *"What took you so long, eh? De loa will not fight me without
  you."* (297501) -> Nanea *"Hold. Before ya face de loa, ya must face an' kill... me."* (297502) -> Nalorakk
  *"Leadership requires sacrifice. Even of the things we cherish."* (297503). The intro lines are on screen by 13:13 (frames chat-788,
  chat-796). **Nanea is then fought** from 13:12 (level 91 elite, Lightning Bolt, Earthquake, Volatile Totems; A 13:12-13:38, G 21:36-23:20). At her death
  conversation 85318: Nanea *"Well done, Amani cub. You have... passed de trial. Take de Burden of Nalorakk."*
  (297514) -> Nalorakk *"She has died honorably. But the death of those loyal to me... that is my burden. It
  will be yours as hash'ey."* (297520), then *"The last trial is at hand. Ready to test your strength and
  face my claws?"* (296841, a yell, on screen at 14:11; frame chat-836). Nalorakk is the target from 13:40;
  the fight ends at 15:19. Nanea's arena spawn is not in our data.
- **Zul'jarra in the fight** (observed, G 24:15-25:40): she fights beside the party and gives Overwhelming
  Onslaught cover (*"I'll give you cover!"* 302770, *"Grah! Help!"* 297096) - boss mechanics, scripted already.

## Dialogue

All Text1 (female) lines are Zul'jarra or Loa Speaker Nanea; Text (male) lines are Nalorakk. Conversation
ids are ConversationLine heads; `NextConversationLineID` holds only the low 16 bits (85403's next 19868 =
85404), so the spec's `chains` follow the wrong rows for these heads - the notes in the spec give the right
chains.

| A | B | speaker | BroadcastText | ConversationLine | trigger (observed / inferred) |
|---|---|---|---|---|---|
| 0:35 | 0:09.5 | Zul'jarra | 297847 *Dis must be de fire Lilaju spoke of.* | 85403 -> 85404 | player reaches the hub pyre (inferred: area/proximity) |
| 0:38 | 0:12 | Zul'jarra | 297849 *Sit and we will start de ritual--but be ready...* | 85404 | continues 85403 |
| 0:55 | 0:23.5 | Loa Speaker Nanea | 297447 *Do not worry about your friend, de would-be hash'ey...* | 85500 -> 85501 -> 85502 | arrival in the dream at the wing pyre |
| 1:05 | - | Loa Speaker Nanea | 297449 *A hash'ey is only as strong as their warriors...* | 85501 | continues |
| - | 0:41.7 | Loa Speaker Nanea | 297451 *The loa dreams of de Amani's past... your first trial.* | 85502 | continues |
| 2:39 | 7:25 | Loa Speaker Nanea | 300984 *Preparin' will help you in de trial ahead.* | 89337 | an offering gathered (inferred) |
| 2:54 | 6:01 | Loa Speaker Nanea | 300982 *Good. Resources will keep you alive.* | 89333 | an offering gathered (inferred) |
| 3:48 | - | Loa Speaker Nanea | 300983 *Well done. You just might survive.* | 89336 | an offering gathered (inferred) |
| 4:07 | 7:36 | Loa Speaker Nanea | 297472 *In de winter there were those like de Hoardmonger...* | 85219 -> 85220 | Offerings Acquired 6/6 (A 4:00-4:07) |
| 4:10 | 7:43 | Loa Speaker Nanea | 297474 *De Amani hash'ey used their most trusted warriors...* | 85220 | continues |
| 5:37 | 10:14 | Loa Speaker Nanea | 297478 *Well done. Like a living vine, some branches must be cut...* | 85222 | The Hoardmonger killed (A 5:33) |
| 7:17 | 13:27 | Loa Speaker Nanea | 297481 *Seasons in de loa's mind are changin'...* | 85471 | entering the storm stretch before Enduring Winter (inferred: area) |
| - | 17:55 | Loa Speaker Nanea | 297480 *De winter do not care who you are...* | 85556 | approaching the Sentinel of Winter (inferred: area) |
| 12:05 | 21:15 | Loa Speaker Nanea | 297485 *Impressive. You have proved your strength and endurance...* | 85313 -> 85314 | Sentinel of Winter killed (A 11:56) |
| 12:05 | 21:24 | Loa Speaker Nanea | 297487 *Come back to de fire. Your last trial awaits you.* | 85314 | continues |
| 13:07 | - | Zul'jarra | 297501 *What took you so long, eh?...* | 85315 -> 85316 -> 85317 | arrival in Nalorakk's arena |
| 13:08 | - | Loa Speaker Nanea | 297502 *Hold. Before ya face de loa, ya must face an' kill... me.* | 85316 | continues; she turns hostile |
| 13:13 | - | Nalorakk | 297503 *Leadership requires sacrifice...* | 85317 | continues |
| 13:4x | 27:06 | Loa Speaker Nanea | 297514 *Well done, Amani cub... Take de Burden of Nalorakk.* | 85318 -> 85320 | Loa Speaker Nanea killed |
| 13:4x | 27:15 | Nalorakk | 297520 *She has died honorably...* | 85320 | continues |
| 14:11 | - | Nalorakk | 296841 *The last trial is at hand...* (yell) | 84848 | after 85320; the Nalorakk fight |
| 15:19 | 30:09 | Nalorakk | 296883 *Well done. Your strength rivals mine. The dream... ends.* | 84955 | Nalorakk defeated |

Chat times in A are when the line first shows whole in the chat frame (+-1 s, more for a line wrapped at
the frame's bottom edge); the `13:4x` lines are on screen by 13:43 (297514) and 13:52 (297520), frames
chat-823 and chat-832. The emotes (*"An eagle descends down
to nearby berries!"*, *"Avatars of Starvation sense a surplus of supplies..."*, *"Harsh Winds begin to
form."*, *"The Sentinel of Winter blankets the arena in an Eternal Winter."*) and the Stormbound Mystic yell
are not in the broadcast_text dump. The follower NPCs' lines in A (Captain Garrick, Shuja Grimaxe, Meredy
Huntswell, Crenna Earth-Daughter) belong to follower dungeons only. Nalorakk's combat yells (296886,
296887, 300964) and Zul'jarra's fight lines belong to the boss script.

## Completion

- **Observed (A 15:19, frame a-919; B 30:09):** at 1% health Nalorakk is defeated, not killed: "Nalorakk
  has been defeated" banner, *"Well done. Your strength rivals mine. The dream... ends."* (296883), and he
  stays standing, now **friendly** (green name "Nalorakk <Loa of War>", B 30:15).
- **Loot** (observed, B 30:12-30:15): a chest - named **Chest of Proven Valor** in the mouseover box at the
  bottom right, B 30:21-30:57 - appears beside him, already open; a loot roll for Nalorakk's item (Amani Ritual Altar,
  Uncommon) opens; the achievement "Den of Nalorakk" is earned (chat). A loots the same Amani Ritual Altar
  (15:25).
- **Finder completion**: A shows "[Dungeon] Den of Nalorakk - Quest Complete" (15:19) and the follower
  dungeon's quest turn-in in Silvermoon after leaving (15:43). **No video shows the dungeon-finder's own
  completion/reward popup**: B stays in the arena until its end (30:57) without one on screen.

## Open

- Whether one pyre click moves the whole party: B shows the sleeps one by one as players arrive, which
  points to per-player clicks, but no video shows a player who did not click being moved or left behind.
- What drives "Offerings Acquired N/6" (a world-state/scenario widget) and which of Nanea's three offering
  lines (300982/300983/300984) plays for which count.
- Spawns missing from our data: the stretch from The Hoardmonger to the Sentinel of Winter (second Foraging
  valley, bridge, Looming Tempest, Enduring Winter trash), the Waystone beside the Hoardmonger arena, the
  snow-arena Ethereal Pyre and Nanea's spirit there, the hub Waystone and the two spirit figures at the hub
  pyre, and Loa Speaker Nanea in Nalorakk's arena. Their entries and positions need a sniff or a guide with
  coordinates; the videos give no positions.
- The exact moment and trigger of the Cave Door opening (A only shows it between 12:16 and 12:19, after
  the wake-up; G cuts that part).
- Whether Vine Door 581781 closes during the Nalorakk encounter (no video looks back at the entrance).
- The Sentinel of Winter's height (z 52.2 is unsourced).
- Mythic differences seen in G: a Keystone timer and "Enemy Forces" count, "New Respawn Point" toasts in
  place of "Discovery: Waystone"; the route, the offerings and the pyres are the same.
