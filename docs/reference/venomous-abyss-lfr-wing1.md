# The Venomous Abyss raid finder wing 1 (The Soulcoilers) - retail references

What a retail raid finder clear of LFGDungeons 3316 *The Soulcoilers* (map 3004, difficulty 17; DungeonEncounter
3470 Nek'zali the Soulcoiler, 3421 The Twin Fangs) shows beyond a plain trash and boss walk: the NPC speech in
order with its ConversationLine chains, the Blood Altar sacrifice that opens the door to the Pit of Fangs, the
Waystone behind that door and the "Dungeon" objective tracker. Each scene is checked against what our core has
(world DB rows read-only, `trinitycore/src/server/scripts/QuelThalas/TheVenomousAbyss/`). The reviewed scene spec
is `venomous-abyss-lfr-wing1-spec.json` beside this file.

## Sources

- Video: <https://www.youtube.com/watch?v=fHeIvIFODbA>, a hunter's view of a 25-player raid finder group,
  1080p, 13:52. The player joins the group in progress inside the instance (0:05); Nek'zali is pulled at about
  0:57 and dies at 4:49; the Blood Altar is used 6:05-6:35; The Twin Fangs are pulled at about 8:20 and die at
  13:10; "Dungeon Complete! The Soulcoilers" at 13:12.
- Cross-check: the Normal clear `venomous-abyss-normal-VE5KyPRIoFY.mp4` (`venomous-abyss-normal-clear.md`)
  11:50-12:32 shows the same Blood Altar step, with the door in view while it opens.
- Method: `tools/video-recon` speech (whisper caught only the companions' voiced lines and Nek'zali's first four
  yells over the fight audio) and OCR with regions measured on this UI
  (`build/video-recon/venomous-abyss-lfr-wing1/regions.json`: chat panel 0,935,368,125; tracker 1672,255,245,160).
  The chat font OCR'd too noisily for `merge`'s matcher, so every line below was read from upscaled chat crops
  (frames `chat-*.png`), looked up in the live `hotfixes.broadcast_text` and its time taken as the first OCR
  sample that shows it (+-1 s); the spec's timeline was rebuilt from that reviewed list
  (`build/.../timeline-tool.json` keeps the tool's own pass). `video-recon look` read the Blood Sacrificed bar and
  the cast bar per second (`build/.../look/blood-bar`, `look/castbar`); counts and the door state are from the
  frames themselves.
- Client data: `dev-tools/wowdb2` over `data/dbc/enUS` (ConversationLine, Scenario, ScenarioStep, CriteriaTree,
  Criteria, ModifierTree, SpellName/SpellEffect, Vignette). The UiWidget tables have no wowdb2 layout; they were
  read with a positional reader (all fields as integers, strings resolved per field), so their column meanings
  below are inferred from the values, not from a layout.

## Speech, in order

Speakers as the chat prints them. *Chain* = the client ConversationLine chain (head first); a line with no
ConversationLine row is creature_text material. "Ours" = a row in our world DB (`creature_text` or
`conversation_template`/`conversation_line_template`) and a script that fires it.

| video | speaker | broadcast_text | chain (ConversationLine) | trigger (reviewed) | ours |
|---|---|---|---|---|---|
| before 0:00 | Orweyna, Zul'jarra | 312330, 312329 | 93994 -> 93995 -> 93996 -> 93997 | not in the video | no |
| 0:09 | Zul'jarra | 314052 *Now we know it was to hide de Soulcoiler's unspeakable rituals...* | 93996 | (same conversation) | no |
| 0:12 | Zul'jarra | 314053 *And my brother has dug it all up again!...* | 93997 | | no |
| 0:18 | Zul'jarra | 312331 *We've awakened de spirits!* | 94001 -> 94002 | the raid passes the entrance arch into The Soulcoil Well | no |
| 0:18 | Orweyna | 312332 *There is a dark presence... Nek'zali... is here!* | 94002 | | no |
| 0:31 | Nek'zali (yell) | 312407 *Heh heh. So... you have come again?* | 92663 -> 92664 | pre-pull, while the Well's trash is fought | no |
| 0:34 | Nek'zali | 312412 *Flesh, breath, and bone...* | 92664 | | no |
| 0:43 | Nek'zali | 312408 *Dey thought their bones could hold me...* | 92665 (alone) | pre-pull | no |
| 0:50 | Nek'zali | 312409 *Mmm... de coils still hum with power...* | 92666 (alone) | pre-pull | no |
| 0:59 | Nek'zali | 312410 *Dey buried me with de loa I gave them...* | 92673 -> 92674 | the pull | no |
| 1:00 | Nek'zali | 312411 *But now dey are trapped with me!* | 92674 | | no |
| 1:02 | Nek'zali | 310491 *De first coil unwinds...* | none | Stage One ability | no |
| 1:15 | Nek'zali | 310493 *Soulcoilers!* | 91742 -> 91743 -> 91744 | Stage One ability | no |
| 1:17 / 1:21 | Nek'zali | 310494, 310495 | 91743, 91744 | | no |
| 1:38 | Furious Amani | 312988 *We believed ya, Soulcoiler!* | 93213 -> 92901 -> 93214 -> 93215 -> 92903 -> 92902 | the first Restless Amani rise (boss warning *The [Restless Amani] awaken!* just before) | no |
| 1:39 | Nek'zali | 312995 *I remember your screams, old ones!...* | 92901 | | no |
| 1:45 | Enraged Amani | 312987 *Ya said it was for da Empire...* | 93214 | | no |
| 1:49 | Restless Amani | 312989 *For de Loa... for de glory...* | 93215 | | no |
| 1:55 | Nek'zali | 313000 *Ula'tek brought de Amani salvation...* | 92903 | | no |
| 1:59 | Nek'zali | 312996 *Come now, you guard-dogs...* | 92902 | | no |
| 2:15 | Nek'zali | 313238 *Oooh... You feel de coils slither in?* | none | Stage One ability | no |
| 2:30 | Nek'zali | 313068 *Jawae!* | 92940 -> 92941 | the Intermission (Echoes of Jawae) | no |
| 2:32 | Summoner Jawae | 313070 *Hah... de Soulcoilers.. still coilin' tight together...* | 97721 -> 97722 | an Echo of Jawae appears | no |
| 2:32 | Nek'zali | 313069 *Rise!* | 92941 | | no |
| 2:38 | Summoner Jawae | 313232 *You think you will face only one of me?...* | 97722 | | no |
| 3:46 | Nek'zali | 312997 *Dey made me de last coil...* | 92968 -> 92969 | Stage Two | no |
| 3:51 | Nek'zali | 312998 *I suffer... I serve...* | 92969 | | no |
| 3:54 | Nek'zali | 313229 *Awaken, Ula'tek! Awaken!* | none | after 92968 | no |
| 4:19 | Nek'zali | 312996 again, alone | (92902 is a chain tail) | a Stage Two Restless Amani rise | no |
| 4:49 | Nek'zali | *Ula'tek!* - 313227 (Text = Text1, SoundKit 345143/345144) or 316961 (Text1, SoundKit 353001) | none | death | no |
| 4:50 | Zul'jarra | 312999 *Maybe now de spirits will finally rest.* | 94003 (alone) | Nek'zali's kill | no |
| 6:50 | Orweyna | 312345 *Ula'tek's influence here is overwhelming...* | 97054 -> 97055 | the raid comes through the Blood Altar door (4 s after "Discovery: Waystone") | no |
| 6:55 | Zul'jarra | 312343 *De heart of de temple...* | 97055 | | no |

- Each line plays once except 312996 (1:59 in conversation 93213, 4:19 alone). Speakers that are not in our world
  DB on map 3004: Orweyna (no spawn; many Orweyna templates exist), Summoner Jawae (263473 or 254020; our
  Intermission add is Echo of Jawae 263050), and the speaking Amani spirits Furious Amani 263972, Enraged Amani
  263973, Restless Amani 263974 (our encounter add is Restless Amani 261509).
- Our core's only speech here is Zul'jarra 259319's `creature_text` group 0 = 312348, said by the instance script
  when the first player enters (`OnPlayerEnter`, `Say(0, 312348)`). On retail 312348 *"Ula'tek's venom blocks
  our path..."* is the third line of conversation 94004 (312345 -> 312343 -> 312348 -> 312351), which the Normal
  clear plays on reaching the Pit of Fangs; the raid finder wing plays the two-line 97054 instead and never says
  312348. Nek'zali's boss script (`boss_the_venomous_abyss.cpp`) has no Talk and no conversation.
- The Twin Fangs say nothing in chat; their fight shows only the boss warnings below.
- Two chat lines with an icon and a link are boss warnings, not `broadcast_text` rows (no match in the live
  table): *The [Restless Amani] awaken!* (about 1:37, 3:15, 3:40 and 4:19) and *Ithraz begins to cast
  [Ravenous Feast]!* (from 9:33, each Ravenous Feast). Their source (the 12.x encounter warning messages) was not
  checked here.

## Observations by time, with ids

### 0:00-0:18 - entry and the tracker

- The objective tracker shows **Dungeon / The Soulcoilers / 0/1 Nek'zali the Soulcoiler defeated / 0/1 The Twin
  Fangs defeated** from the first in-instance frame (0:12, frame `0012-0018-...`). 0:10-0:16 the raid kills a
  Venomfang Juggernaut in the yellow-framed entrance arch; at 0:18 the player is inside The Soulcoil Well and
  conversation 94001 plays.

### 4:49 - Nek'zali's kill

- Tracker **1/1 Nek'zali the Soulcoiler defeated** (frame `0559-...`), *You are now saved to this instance*, the
  death yell and Zul'jarra's 312999 (frame `chat-0500-0520-...`).

### 5:20-6:04 - the corridor to the Blood Altar room

- Trash on the way: Venomfang Seers, Venomfang Juggernaut (44% at 5:40), Writhing
  Behemoth and Gorefang the Reaver (dead by 6:00). 6:01-6:04 the player skins Writhing Behemoth, Gorefang the
  Reaver and the Venomfang Juggernaut in the altar room (frame `0601-0604-...`); the Juggernaut's corpse lies near
  the door at 6:43-6:45 (frame `0645-...`). In our world DB Gorefang the Reaver 261492 stands at (409, 0, 516).

### 5:58-6:35 - the Blood Altar sacrifice

- **The altar.** A round altar platform with a stone pedestal in the middle of the room before the door. On
  mouse-over it shows the interact label **"Blood Altar"** (6:06, frame `0606-...`); at 6:28 the tooltip of a
  friendly unit there reads **"Blood Sacrifice Altar"** (green name, frame `0628-...`).
  - Creature: **Blood Sacrifice Altar 266208** (also 266233 and 268746, same name). `CreatureXUiWidgetSet` gives
    266208 widget set **2135**, 266233 set 2136, 268746 set 2197. None of the three has a `creature` spawn in our
    world DB.
  - "Blood Altar" has no GameObjects.db2 row and no `gameobject_template` row in our world DB; Vignette.db2 has
    three **"Blood Altar"** vignettes, 7709, 7711 and 7771 (PlayerConditions 157611 / 157623 / 159456). Whether
    the clicked object is a GameObject or the creature itself is not settled by the video (confidence: medium
    that the click target and the widget owner are two objects).
- **The counter.** A status bar **"Blood Sacrificed"** above the altar (it moves with the camera: a widget
  anchored on the creature). Read per second (`look/blood-bar`): 0 at 5:58-6:05 (shown before anyone clicks),
  13 at 6:09, 16 at 6:10, then about +3 per second (36 at 6:15, 53 at 6:19, 71 at 6:25, 83 at 6:29, 93 at 6:33,
  98 at 6:34); gone at 6:35 (frames `0558-0635-...`, `0633-0639-...`). It is a 0-100 bar, not a count of
  players: about 20 players channelling fill it in about 30 s.
  - UiWidgetStringSource 22915 / 22917 *"Blood Sacrificed"* belong to UiWidget **8093**; 8093 is in widget set
    **2135** (UiWidgetXWidgetSet 22922) and on map 3004 (UiWidgetMap 13806). Its UiWidgetConstantSource rows
    give value 0 for key 16 and **100 for key 17** (the bar's min and max). Its UiWidgetDataSource rows read
    **WorldState 31579** (source type 18) and **spell 1296708 "Sacrifice"** (source type 76). The other two
    altars: widget 8094 (set 2136, WorldState 31595, spell 1296748) and widget 8214 (set 2197, WorldState 31604,
    spell 1302271), all on map 3004. Which of the three this altar is: 8093/266208 by order (confidence: low).
- **The channel.** Each player who clicks gets a red cast bar **"Sacrifice"** counting down from 60 s
  (`look/castbar`: 58.9 at 6:07, 43.3 at 6:20; started 6:05.9), with a red, bloody visual of strands from the
  pedestal to the players (frames `0605-0611-...`, `0620-...`) and health loss while it runs (the hunter 61% ->
  48% over 6:15-6:18, 42% at 6:20).
  - Spell **1296697 Sacrifice**: *"Make a blood sacrifice to Ula'tek, bleeding for $1304475s1 Physical damage
    every $t2 sec."*, duration 60000 ms, effect 0 dummy at ImplicitTarget 38 (a nearby creature by entry: the
    Blood Sacrifice Altar), effect 1 periodic trigger every 1000 ms of **1304475 Sacrifice** (school damage;
    BasePoints 15 raid finder, 20 normal, 25 heroic, 30 mythic). Other "Sacrifice" spells beside it:
    1296692, 1296693, 1296706, 1296708, 1296748, 1296749, 1302272 (dummy auras), 1296715, 1296747, 1302270
    (periodic dummy every 1000 ms: per-second counter ticks are a reasonable reading, not verified).
- **The defenders.** Venomfang Seers (261490) reach the altar at 6:17 while the raid channels and are fought
  6:20-6:40 (frame `0615-0618-...`); whether the sacrifice calls them or they are a nearby pack is not visible.
- **The door.** The large carved door with a glowing green eye behind the altar is shut while the bar fills
  (frame `0606-...`; Normal clear frame `normal-1204-...` with the bar at 59). In the Normal clear the bar stands
  at 100 at 12:16-12:20 with the door still shut and the passage is open at 12:24 (frame `normal-1216-1232-...`):
  the door opens a few seconds after the bar is full. The raid finder player's camera is elsewhere at that moment;
  the bar is gone at 6:35 and the player walks through the open door at 6:46.

### 6:46-7:05 - Discovery: Waystone, the view to The Twin Fangs, the stairs and the bridge

- **Discovery.** As the player steps through the door the banner **DISCOVERY / Waystone** appears and chat prints
  *Discovery: [Waystone].* (6:46, frames `0649-...`, `chat-0648-0720-...`). A tall blue glowing stone stands
  against the wall just inside the door on the left (frame `0649-...`; Normal clear 12:30 the same stone), and
  the minimap shows its icon beside the doorway (frame `minimap-...`, 6:52).
  - Spell **1228297 Waystone**: *"Upon releasing spirit, you will now revive at the most recently discovered
    Waystone."* Spell **1246125 [DNT]Waystone Visual** (aura 428, triggers 1228292 "Collision", effect 50 with
    MiscValue 527975). Vignette **7115 "Waystone"**. Creature templates named Waystone in our world DB: 241961 and
    263669 (display 130232), 247012 (displays 142553/11686, `creature_template_addon` aura 1246125, spawned 3 times
    on map 2825 - the Den of Nalorakk checkpoints), 185457. None is spawned on map 3004. Which entry this one is:
    247012 by the shared aura and use in a Midnight instance (confidence: medium). The Discovery banner and the
    chat link's source (the spell, a criteria or a vignette) are not pinned.
  - Our map 3004 has one `world_safe_locs` row, 200074 (the entrance), and the instance script has no
    `GetEntranceLocation` checkpoint logic: a player who releases after Nek'zali comes back at the entrance, on
    retail at this Waystone.
- **The view north.** Through the door, across the venom, Vexhul and Ithraz's names float above the Twin Fangs'
  platform with a Hatchling of Vexhul flying (frame `0649-...`).
- **The stairs and the bridge.** From the door a wide stair runs down north to a narrow causeway across the venom
  to the triangular platform of the Pit of Fangs (frames `0652-...`, `0703-...`). The causeway is drawn on the
  minimap like the platform (frame `minimap-...`, 6:52 and 7:05), so it is part of the map's geometry, not a
  GameObject or a phase: GameObjects.db2 has no row for map 3004, and our map-3004 `gameobject` spawns are only
  the Instance Portal 253127 and our own 99138501-99138506 (Tomb Bridge, Serpent Warren Causeway, Coiled Altar
  Bridge, Soulcoil Well Gate, Soulcoilers Entrance Door). Creatures on the stairs and causeway: Hatchlings of
  Vexhul (269071) on the stairs (6:57), Venomfang Infusers (261479, casting Venomous Torrent and Toxin Infusion)
  on the causeway (7:03), then Venomfang Seers and a Venomfang Juggernaut at the platform's edge (7:40-8:00).

### 8:20-13:12 - The Twin Fangs

- No NPC speech; boss warnings *Ithraz begins to cast [Ravenous Feast]!*. At the kill the tracker's Dungeon block
  goes away and the toast **Dungeon Complete! The Soulcoilers** shows (13:12, frame `1312-...`).

## The objective tracker

- LFGDungeons 3316 has `ScenarioID` 0. The tracker comes from **Scenario 3505** "The Venomous Abyss" (Type 3, the
  dungeon display type), its one **ScenarioStep 17326** *"The Soulcoilers"* (description = the LFG description),
  **CriteriaTree 231381** "12.1 Raid - Ulatek - LFR Wing 1" (operator 4, all) with children **231382** *"Nek'zali
  the Soulcoiler defeated"* (Criteria **116469**, type 165 DefeatDungeonEncounter, asset 3470) and **231383** *"The
  Twin Fangs defeated"* (Criteria **116470**, type 165, asset 3421); both criteria use ModifierTree 4394 (any of
  difficulty 7 or 17). The other wings: Scenario 3506 / step 17327 *The Essence of Venom* / tree 231384, 3507 /
  17328 *The Serpent Warren* / 231387, 3508 / 17329 *The Tomb of Ula'tek* / 231392 (3509 / 17336, tree 231451,
  is a second *The Tomb of Ula'tek*).
- What our core lacks: the world `scenarios` table has no map 3004 row, so `InstanceMap` creates no
  InstanceScenario and the client shows no Dungeon block. The table is keyed by (map, difficulty), and all four
  wings are map 3004 difficulty 17, so one row cannot carry the wing's scenario: the instance script, which knows
  the wing (`RaidFinderWings`, `_wing->LfgDungeonsId`), would have to attach
  `sScenarioMgr->CreateInstanceScenario(instance, 3505..3508)` through `InstanceMap::SetInstanceScenario`. The
  rest exists: `InstanceScenario::LoadInstanceData` marks DefeatDungeonEncounter criteria of already-killed
  encounters, `InstanceScript::UpdateEncounterState` calls `DoUpdateCriteria(DefeatDungeonEncounter, id)` at a
  kill, and `Player::UpdateCriteria` forwards it to the scenario. Whether the scenario completion also sends the
  "Dungeon Complete!" toast was not checked.

## Scenes retail has that our core lacks

| scene | ids | confidence |
|---|---|---|
| Entry and Soulcoil Well companion conversations | conversations 93994 (312330, 312329, 314052, 314053) and 94001 (312331, 312332); Zul'jarra 259319, Orweyna (no spawn) | high (lines and order); trigger of 94001 medium (entering the Well) |
| Nek'zali's speech: pre-pull, pull, Stage One, Intermission, Stage Two, death | conversations 92663, 92665, 92666, 92673, 91742, 93213, 92940, 97721, 92968; creature_text 310491, 313238, 313229, 312996 (alone), death 313227 or 316961 | high for lines and order; triggers medium (pre-pull taunts, which ability) |
| Restless Amani spirits' dialogue | conversation 93213 with Furious Amani 263972, Enraged Amani 263973, Restless Amani 263974 | high for lines, medium for actor entries |
| Summoner Jawae's lines at the Intermission | conversation 97721 (313070, 313232); Summoner Jawae 263473 or 254020 | high for lines, low for the entry |
| Zul'jarra after Nek'zali's kill | conversation 94003 (312999) | high |
| Blood Altar sacrifice opening the door to the Pit of Fangs | Blood Sacrifice Altar 266208 (widget set 2135); "Blood Altar" vignettes 7709/7711/7771; spell 1296697 (60 s, bleed 1304475 every 1 s); widget 8093 "Blood Sacrificed" 0-100, WorldState 31579, spell 1296708; door entry unknown | high for the mechanic and spells; medium for which of the three altars/widgets; door GameObject entry not found |
| The door itself | carved door with the green eye between the altar room and the Pit of Fangs stairs; no GameObject on map 3004 in our world DB there (our two doors are at x 74 and 265) | high that it exists and opens when the bar is full; entry unknown |
| Waystone checkpoint inside the door | Discovery: Waystone; spell 1228297, aura 1246125; vignette 7115; creature 247012 likely; our map 3004 has only the entrance safe loc 200074 | high for the scene, medium for the entry |
| Orweyna and Zul'jarra on reaching the Pit of Fangs | conversation 97054 (312345 -> 312343); ours instead says 312348 at instance entry (creature_text group 0) | high |
| Dungeon objective tracker | Scenario 3505, ScenarioStep 17326, CriteriaTree 231381, Criteria 116469/116470 | high |

## Frames (`build/video-recon/venomous-abyss-lfr-wing1/frames/`, untracked)

| frame | shows |
|---|---|
| `0012-0018-entrance-arch-to-soulcoil-well.jpg` | tracker 0/1, 0/1; Juggernaut in the entrance arch; inside the Well at 0:18 |
| `chat-0006-0025-zuljarra-orweyna.png`, `chat-0030-0100-nekzali-prepull.png`, `chat-0104-0202-nekzali-stage-one-amani.png`, `chat-0222-0306-intermission-jawae.png`, `chat-0226-0502-timing-and-death.png`, `chat-0316-0422-stage-two.png`, `chat-0500-0520-kill-zuljarra.png`, `chat-0648-0720-discovery-orweyna-zuljarra.png`, `chat-0750-1000-twin-fangs.png`, `chat-1140-1332-twin-fangs-end.png` | the chat lines above, with their video second |
| `0559-blood-sacrificed-0-tracker.jpg` | Blood Sacrificed 0 before use; tracker 1/1, 0/1 |
| `0601-0604-gorefang-juggernaut-corpses.jpg` | Writhing Behemoth, Gorefang the Reaver, Venomfang Juggernaut dead in the altar room |
| `0605-0611-blood-altar-sacrifice-start.jpg`, `0606-blood-altar-label-closed-door.jpg` | the "Blood Altar" label, bar 2-23, Sacrifice cast bars, the shut door |
| `0615-0618-venomfang-seers-arrive.jpg`, `0620-sacrifice-cast-bar-health-loss.jpg` | channel visual, health loss, Seers at the altar |
| `0628-blood-sacrifice-altar-tooltip.png` | tooltip "Blood Sacrifice Altar" |
| `0558-0635-blood-sacrificed-0-16-98-gone.png`, `0633-0639-bar-95-then-gone.jpg`, `0635-0646-after-sacrifice.jpg` | the bar at 0, 16, 98 and gone |
| `normal-1204-closed-door-bar59-sacrifice.png`, `normal-1216-1232-bar100-door-opens-waystone.jpg` | Normal clear: shut door, bar 100, door open, the Waystone |
| `0645-juggernaut-corpse-at-door.jpg`, `0649-discovery-waystone-vexhul-ithraz.jpg` | Discovery Waystone, the stone, Vexhul and Ithraz beyond |
| `0652-stairs-to-bridge-orweyna.jpg`, `0657-hatchling-of-vexhul-on-stairs.jpg`, `0703-bridge-venomfang-infusers.jpg`, `minimap-0559-0820.png` | stairs, causeway and platform; minimap |
| `1312-dungeon-complete-toast.jpg` | Dungeon Complete! The Soulcoilers |
| `overview-0000-0120.jpg`, `overview-0730-0850.jpg`, `overview-1200-1320.jpg` | 10 s overview sheets |

## Media manifest (untracked)

| file (in `/home/accoleon/wowmidnight-runtime/reference-media/`) | source | sha256 | notes |
|---|---|---|---|
| `venomous-abyss-lfr-wing1-fHeIvIFODbA.mp4` | https://www.youtube.com/watch?v=fHeIvIFODbA (yt-dlp) | `95fccb61a9d0c5bee4491a657949db814d4815be7de6c05ee129f1230abb67be` | 1920x1080, 13:52; raid finder The Soulcoilers, hunter's view, joined in progress |
