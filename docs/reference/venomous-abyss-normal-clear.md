# The Venomous Abyss - Normal full clear (retail video reference)

A retail Normal (difficulty 14) clear of The Venomous Abyss (map 3004), read with `tools/video-recon`: kill order,
route through the subzones, trash seen per section, pull/kill times and stage markers per encounter, and the
raid's broadcast_text lines in the order they fire. Machine-readable copy: `venomous-abyss-normal-clear.json`
(fights, stages, trash sections, every matched yell).

## Sources and method

- Video: <https://www.youtube.com/watch?v=VE5KyPRIoFY> "The Venomous Abyss Full Raid | Normal w/addons | no
  commentary" (101 min, 1080p60), recorded by a Blood death knight tank in a 25-player pick-up group. Video
  chapters mark each boss and each walk.
- `video-recon ocr` at 1 fps with custom regions for this UI (`build/video-recon/venomous-abyss-normal/regions.json`):
  subzone + clock above the minimap, chat (boss yells, the tank's "Threatening alert: <mob>" pull calls), the
  boss frames on the right, the target frame and the target tooltip (name + level).
- `video-recon merge` against live `hotfixes.broadcast_text` with the chat clock stripped
  (`build/video-recon/venomous-abyss-normal-yells/`); only ids in the raid's range (310000+) at confidence
  >= 0.8 are kept here. Whisper caught only the voiced RP before Ula'tek and the ending cutscene.
- Pull = the first second the boss frame shows (checked on frames for Nek'zali 0:03:28 and Vashnik 0:31:00);
  kill = the boss frame's last second (Nek'zali checked at 0% on 0:10:07). OCR times are +-1-2 s.
- Spawn packs: the live world DB's 255 map-3004 spawns clustered at 18 yards (`P00`-`P87`, ordered by x),
  matched to the video sections by mob names and subzone. The spawns' `areaId` is 0, so the
  subzone of a pack is inferred, not read.

## Layout and route

DungeonEncounter `Unknown1115` groups the bosses 1 / 2 / 3 / 4, and the group kills them in that order:

| tier | encounters |
|---|---|
| 1 | Nek'zali the Soulcoiler |
| 2 | Entombed Sentinels, The Lost Explorers |
| 3 | Vashnik the Malignant, Sszorak, The Twin Fangs |
| 4 | The Coiled Altar, Ula'tek |

The raid is a hub with two wings and a final line east:

- **Entry**: portal hall (-31, 4, 558; Lady Liadrin, Zul'jarra, Strongblood Jak'mo), then a corridor east along
  y = 0 into **The Soulcoil Well** (Nek'zali, 206, 0, 522).
- **Pit of Fangs** (the hub, around 550-710, +-60, z 465): reached through a corridor past Gorefang the Reaver
  (409, 0). On arrival Zul'jarra says *"Ula'tek's venom blocks our path. We'll have to find another way ahead."*
  (312348); the east door to The Coiled Altar stays shut.
- **South wing** (y < 0): The Vile Crypt -> The Venomducts (**Entombed Sentinels**, 707, -343, 458) -> Halls of
  the Malignant -> The Chamber of Virulence (**Vashnik**, 437, -299, 558). Returning to the Pit after this wing,
  Zul'jarra: *"De serpent's eye is no longer glowin'! Whatever you did, do it again!"* (312359, 0:38:20).
- **North wing** (y > 0): Crypt of the Soulcoilers (the Soulcoiler gauntlet) -> Mor'zahi's Tomb (**The Lost
  Explorers**, 698, 463, 452) -> The Serpent Warren (wind serpents, Frightmaw) -> Altar of the Six Winds
  (**Sszorak**, 389, 406, 528).
- With both wings done the Pit's venom drains: *"De venom has stopped. De path to Ula'tek is open!"* (312360)
  and *"Wait... the venom stopped but the door is still closed."* (312361); **The Twin Fangs** (707, 0, 465) are
  then fought in the Pit itself.
- **East line**: after Twin Fangs, a corridor east (Venomweaver Vexhiss, 979, 1) -> **The Coiled Altar**
  (1156, 0, 448) -> **The Tomb of Ula'tek** (Ula'tek 1627, 1, 386; eight Gore Rattle spawns ring the
  platform at 1501-1603, +-74).

Subzone timeline (OCR of the minimap label):

| video | subzone |
|---|---|
| 0:00:00 | The Venomous Abyss (portal hall, corridor) |
| 0:01:01 | The Soulcoil Well |
| 0:12:25 | Pit of Fangs |
| 0:14:05 | The Vile Crypt |
| 0:16:19 | The Venomducts |
| 0:25:19 | Halls of the Malignant |
| 0:30:16 | The Chamber of Virulence |
| 0:36:51 | Pit of Fangs |
| 0:39:28 | Crypt of the Soulcoilers |
| 0:42:52 | Mor'zahi's Tomb |
| 0:55:06 | The Serpent Warren |
| 0:58:50-1:01:40 | walk back after the wipe: Pit of Fangs, Crypt, Mor'zahi's Tomb, Serpent Warren |
| 1:01:45 | Altar of the Six Winds |
| 1:11:12 | Pit of Fangs |
| 1:22:58 | The Coiled Altar |
| 1:30:11 | The Tomb of Ula'tek |

## Encounter timings

| # | encounter (DungeonEncounter) | subzone | pull | kill | length |
|---|---|---|---|---|---|
| 1 | Nek'zali the Soulcoiler (3470) | The Soulcoil Well | 0:03:28 | 0:10:07 | 6:39 |
| 2 | Entombed Sentinels (3445) | The Venomducts | 0:17:11 | 0:24:47 | 7:36 |
| 3 | Vashnik the Malignant (3455) | The Chamber of Virulence | 0:31:00 | 0:36:20 | 5:20 |
| 4 | The Lost Explorers (3497) | Mor'zahi's Tomb | 0:45:04 | 0:50:57 | 5:53 |
| 5 | Sszorak (3420) | Altar of the Six Winds | 1:02:03 | 1:10:03 | 8:00 |
| 6 | The Twin Fangs (3421) | Pit of Fangs | 1:12:22 | 1:19:26 | 7:04 |
| 7 | The Coiled Altar (3429) | The Coiled Altar | 1:23:32 | 1:29:10 | 5:38 |
| 8 | Ula'tek (3492) | The Tomb of Ula'tek | 1:31:14 | 1:38:28 | 7:14 |

Full clear 1:38:28 to the last kill. These kills are a pick-up group's: they run longer than the Warcraft
Logs Normal samples (The Lost Explorers 96-110 s there, 353 s here), so the lengths here are the upper end, not
the reference timing. A stage that changes on the clock should still start at the same second here.

### Stage markers (time from pull)

- **Nek'zali**: Stage One to +2:45; Restless Amani and Enraged Amani raised from +0:31 (310495, 312996 at
  +1:04, 313000); **Intermission at +2:45**: two Echo of Jawae replace Nek'zali in the boss frames (Summoner
  Jawae 313232 *"You think you will face only one of me?"*, 313070 +3:23) until about +4:30; **Stage Two
  yell at +4:53** (312997 *"Dey made me de last coil..."*); kill +6:39; Zul'jarra 312999 after the kill.
- **Entombed Sentinels**: Blood of Ula'tek and Breath of Ula'tek are both up the whole fight (no stage in which
  one leaves the boss frames); 312387 +0:28, 312401/312399/312400 +1:24-1:38, 313680 +1:59; no Berserk
  at 7:36.
- **Vashnik**: pre-pull lines 312975, 314047 when the group enters The Chamber of Virulence (44 s before the
  pull); 314378 *"Let the experimentation... begin!"* +0:17; 312578 +0:20; 312569/312576 +0:29; 312570
  *"The shroud falls."* +2:23; 312559 *"Dash of darkness."* +3:29.
- **The Lost Explorers**: RP before the pull - First Mate Nama 312977 at -1:40, Mor'zahi freed 312978 at -0:52 and
  possesses an explorer (312979, Scrollsage Iku 312980, 313292); Mor'zahi 313269 +0:07; Trader Gebbo
  commanded at **+1:04** (313345, 313351); end RP 314062/314063/313354 at +5:31-5:57. (The boss-frame crop
  shows two frames; the third explorer is below it.)
- **Sszorak**: 312981 *"Gorge. Feast! Must eat!"* 41 s before the pull; no other raid-range yell read.
- **The Twin Fangs**: Vexhul and Ithraz up the whole fight; Spawn of Vexhul in the boss frames at +0:45, +2:05,
  +3:50, +6:55.
- **The Coiled Altar**: RP 1:22 before the pull (Malacrass 312966/312967, Zul'jarra 312366, Zul'jan 313030);
  Zul'jan alone to **+1:20**, then Hex Lord Malacrass joins the boss frames (313066 +1:21) and Zul'jan stays;
  Malacrass's soul lines 313115/313086/313092/313098/313090/313100 run +1:43-2:50; **313118 *"Enough. Your
  body will serve me now."* at +3:15**, Zul'jan 313060 *"It hurts!"* +3:51, boss frames drop about 10 s at
  +4:05; 313152/313130/313157/313128 to +5:13; kill +5:38; Zul'jan dies in the RP after (312368, 312367).
- **Ula'tek**: Orweyna's voiced RP 1:18 before the pull (313940, 312369, 313949, 314054); Gore Rattle in the
  boss frames **+0:10 to +2:10**, then Ula'tek alone; Doomscale Warden adds +2:49 to +3:35; kill +7:14;
  cutscene 1:38:40-1:40:50.

## Trash by section

Names from the tank's pull calls, the target frame and the target tooltip. The tooltips read level 91, 92 or 93 Elite for trash and adds (92 the most common: Echo of Jawae, Doomscale
Warden; 91: Restless Amani, Spawn of Vexhul) and "??" Boss for the bosses.
Pack ids refer to the DB clusters (coordinates are the cluster centre).

| section (video) | mobs seen | DB packs it matches |
|---|---|---|
| entry corridor (0:00-3:28) | Venomfang Juggernaut, Venomfang Assassin, Venomfang Seer | P01 (61, 0) 2 Juggernaut; P02 (109, 0) 4 Assassin + 2 Seer; P03 (167, 0) 4 Juggernaut |
| Soulcoil Well -> Pit of Fangs (10:07-12:40) | Seer, Juggernaut, Assassin; **Writhing Behemoth + Gorefang the Reaver** pulled together at 11:16 | P06 (296, 0); P09 (350, 24) Writhing Behemoth; P12 (366, 0); P21 (409, 0) Gorefang |
| Pit of Fangs (12:40-14:05) | Hatchling of Vexhul, Venomfang Infuser, Seer, Juggernaut | P35/P36/P44/P47/P48/P50/P51 Hatchlings of Vexhul; P41/P42 Infusers; P45/P46 (613, +-40) |
| Vile Crypt -> Venomducts (14:05-17:11) | Assassin, Juggernaut, Seer, Infuser, Venomfang Acolyte; **Noxiss Venomcrest** at 14:51; Venomfang Tracker 15:54 | P57 (693, -136); P65 (715, -177) Noxiss pack; P54/P67-P72 Acolytes; P73 (776, -254) 9 mobs |
| Halls of the Malignant (24:47-29:49) | Seer, Venomfang Venomcaller, Infuser, Corrosive Venom; Writhing Behemoth + Thunderous Amazard (27:30) | P49 (655, -468); P39/P33/P26 (7-mob Seer/Juggernaut/Infuser packs); P34 Venomcaller; P31/P32 Behemoths + Amazard; P28 |
| Chamber of Virulence approach (29:49-31:00) | **Shriekcoil**, Corrosive Venom | P14 (379, -399) Shriekcoil; P07/P11/P13/P19 Corrosive Venom pairs |
| Crypt of the Soulcoilers (39:37-42:40) | Soulcoiler Revenant, Vigilant Protector, Soulcoiler Defender, Soulcoiler Oracle, pulled in waves | P60 (700, 223) 19 mobs; P53/P55/P63/P64 single Revenants; P59 (698, 309) 2 Protector |
| Pit of Fangs -> Serpent Warren (53:29-55:07) | Infuser, Hatchling of Vexhul, Seer | Pit north packs (P42, P45) |
| The Serpent Warren (55:06-58:48) | Thunderous Amazard + Ravenous Hatchling (55:06); Venomous Skyfiend + Insatiable Wind Serpent (56:12); Venomfang Tracker (57:06); **Frightmaw** + Infusers (57:45) | P52 (680, 664) 10 Ravenous Hatchling + Amazard + Infuser; P43 (588, 674); P37/P38 (555, 646-704); P30 (488, 675) Frightmaw |
| Pit of Fangs -> Coiled Altar (1:19:26-1:23:32) | Infuser, Writhing Behemoth, Juggernaut, Tracker; **Venomweaver Vexhiss** 1:21:21 | P71 (762, 0); P74/P75 (841-876, 0); P76 (903, 68); P77 (979, 1) Vexhiss |

Observations:

- **Raid wipe on the Frightmaw pack** at 0:58:48 (Frightmaw at 0% in a large explosion as the raid frames grey
  out; Frightmaw casts Massive Stomp, the Infusers Venomous Torrent). The walk back (0:58:50-1:01:40) leads
  through the venom channels, then Pit of Fangs, Crypt, Mor'zahi's Tomb, Serpent Warren: the respawn point
  is on the hub side.
- The video never shows the DB's Ravenous Hatchling packs north-west of Sszorak (P05, P08, P10, P18, P22 at
  286-410, 611-687; with Lurking Venomspitters and Writhing Behemoths); either the route skips them or
  the spawns are placed wrong.
- The video shows Venomfang Trackers in the south wing (15:54, 29:13) and on the east line (1:21:02); the DB
  has Trackers only in the Serpent Warren (P37/P38).
- No trash between Sszorak and Twin Fangs, or between The Coiled Altar and Ula'tek.

## Media manifest (untracked)

| url | file | sha256 | seconds | window |
|---|---|---|---|---|
| https://www.youtube.com/watch?v=VE5KyPRIoFY | /home/accoleon/wowmidnight-runtime/reference-media/venomous-abyss-normal-VE5KyPRIoFY.mp4 | e8cdae74f82dc448c209f79c230bf766470e3801c25e880ade80cd45c60a2b40 | 6059.2 | whole |
