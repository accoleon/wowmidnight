# Dracthyr starts - recon for item 519 (2026-10-16)

Recon for the item 519 brief: why both Dracthyr bot starts never leave their map, what the Evoker zone
needs to be playable, and what the retail video shows, in quest order. Sources:

- **Video**: 3-part retail let's-play (Horde Evoker), [`dracthyr/media.md`](dracthyr/media.md). Run through
  `tools/video-recon` (speech + OCR + merge, seed BT range 214000-227000, ConversationLine chains).
  Caveat: the narrator talks over the game and reads quest text aloud, so the voiced-line matches are the
  reliable part. The fixed OCR regions do not fit this video's UI layout (zone/tracker/gossip OCR is noise);
  only the talking-head box was read (Lapisagos, p1 01:42).
- **Zygor** (the bot's own route source): `client/_retail_/Interface/AddOns/ZygorGuidesViewer/Guides-Retail/
  Leveling/ZygorLevelingCommonDRAGON.lua:92-818` (*Dracthyr Starter (10-15)*, Evoker) and
  `.../StartersHorde.lua:4800` / `StartersAlliance.lua:4523` (*Non-Evoker Dracthyr Starter*).
- **Live DB** (read-only, `tools/observe/observe live db`), `bot_guide_step` (characters) and the upstream
  script `trinitycore/src/server/scripts/DragonIsles/zone_the_forbidden_reach.cpp`.
- **Wowhead** [guide](https://www.wowhead.com/guide/classes/evoker/forbidden-reach-starting-zone)
  (RenataKane, written for 2023, so its levels are stale: it says Evokers start at 58, and they now start at
  10 per Zygor's *10-15*). The user saved it as a PDF (2026-10-16). It is 41 pages / 31 MB, so it is kept in
  `reference-media/dracthyr-wowhead-guide.pdf` (sha256 `a69b2f9c06f5a0370ffc5bdcd41852e10751b6ffa3becc969ff8bba577503dad`),
  not the repo. Text extract: `pdftotext -layout`. It adds these points beyond Zygor: the
  skyriding quests give a **Try Again** action item that restarts a ring course; the Soar Enhancer is a purple pad that
  casts *Enhanced Soar* (65075/65057); in the last chapter (Run! → Final Orders) the player **cannot Soar or
  mount** (Glide only); and Alliance ends at Stormwind Keep, Horde at the Valley of Wisdom.

## 1. The two failures (item 505 matrix, `docs/evidence/guide505/` on `bots`)

| case | bot ended at | cause (from DB + script) |
|---|---|---|
| `dracthyr-evoker-2570` | map 2570 (5808.6, -2914.3, 446.4), XP 0 | **Clientless scene gate.** `playercreateinfo_cast_spell` (race mask 98304, class 13) casts 97709 Altered Form, **365560 Stasis** (freeze) and **369728 Dracthyr Login** (teleports to a random room and plays the room's scene, 394245/394279/394281/394282). `scene_dracthyr_evoker_intro` (`zone_the_forbidden_reach.cpp:110`) casts 369735 → 366620 → 366636 only **on scene complete/cancel**. 366636 removes the freeze and sends quest 64864, and the chain summons the personal questgiver (369731 *Maintain Dervishian* for Alliance, 370112 *Maintain Kodethi* for Horde). A bot session never acknowledges a scene, so it stays frozen. Dervishian 181494 / Kodethi 187223 have **0 static spawns** (personal summons only), so guide step 0 `talk 181494/187223` + `accept 64864` finds no NPC → 180 s timeout → skipped. |
| `dracthyr-nonevoker-2785` | map 2785 (5751.6, -3024.0, 250.2) = exactly at Emberthal 229075, XP 0 | **The guide's first accept has no starter.** Step 0 is `accept 84423` *Shaking the Dust Off* + `accept 84424` *Forward, to Adventure!*. 84424 has a starter (229075) and is fine. 84423 has **only an ender** (229075), `QuestType 0` (auto-complete style; on retail it is pushed, not offered). The accept waits for an offer that never comes. The rest of that guide is short: `use` portal (5812, -3033) → Chromie 167032 in Stormwind/Orgrimmar (map 0/1), which the framework already routes. Phasing is wired: 24727 (Emberthal up) until 84424 is taken, then 24726 (down). |

The non-Evoker start is a **small fix** (guide/quest data or treating 84423 as auto-accepted). The Evoker
start is a **content build**, see 2.

## 2. Evoker zone (map 2570) - DB coverage

The whole Evoker zone, surface included, is **map 2570**. `bot_guide_step` places steps 0-126 on 2570, then
109-123 on map 0 (Stormwind) and 128-149 on map 1 (Orgrimmar). The world DB holds:

- **creatures on 2570: 49 rows, 3 entries**: Dark Widow 187163 ×38, Ancient Construct 185272 ×7 and
  Conjured Guardian 186853 ×4 (the 64863 kill targets). Gameobjects: 39 rows / 25 entries (start-room
  collision, braziers, edicts, forge/anvil, Rune of Guardians, Dark Talons banners).
- **every other guide NPC has 0 spawns**: all Scalecommanders (Azurathel 181056/181594/182168/182251/
  182274/182275/182609/183380, Emberthal 181054/182258/182441/191780, Cindrethresh 182317/184214/184269/
  186883, Viridia 182610/184163, Sarkareth 182297/182611/184308), Dervishian 181596/182069/186210/186218/
  192889, Kodethi 192893, Tethalash 181680, Wrathion 182601, Ebyssian 192697, Lapisagos 186854, Ekrazathal
  190974, To'no 184166, Little Ko 184165, Explorer Ko'nali 184212, Treysh 198429, every hostile (Infused
  Tarasek 181310, Tarasek Shockbringer 181377 / Shockshaman 191224, Conjured Stormling 181840, Scalerender
  Beetle 182007 / Mature 194957, Scythid Steamstalker 182008, Deatheater Scythid 182394, Trueborn Rainmaker
  184404) and every clickable heal/rescue target (Dracthyr Talon 187133/187335, Injured Talon 182349,
  Injured Drakonid 187904, Atrenosh Hailstone 188652/190480, Katrinasa 191445, Rethenash 191444, Tenezeth
  188146, Azuresworn Drakonid 184420, Tactical Mender 190529, Mage Talon 183794). Snapshot:
  `build/video-recon/dracthyr/db-npcs.tsv`.
- **quest relations**: 64864 is complete (starters 181494/187223, ender 181056, `quest_awaken_dracthyr`).
  After that, only **64865, 64863, 64866, 64871** have an ender and **no quest from 64865 onward has a
  starter** in the zone. `quest_template_addon` has no `PrevQuestID` chain. Objectives exist for every quest
  (`build/video-recon/dracthyr/db-quests.tsv`).
- **scripts/text**: no SmartAI on any zone NPC. Only the 64864 login/stasis/room-scene C++ exists (upstream
  `abab484156`, `345a08970d`, `e370e47183`, `7e7c4dad33`). 26 `creature_text` rows reference BTs in
  214000-227000. **0 `conversation_template` / 0 `conversation_line_template`** rows exist for any of the 38
  ConversationLine chains the video shows (`chains.tsv`).
- **the out-of-zone tail is spawned**: Azurathel 189603 (Stormwind, starts 72240) has 1 spawn. The
  Stormwind/Orgrimmar follow-ups 65286/66513/66577/65101 (A) and 66237/66534/65437/65613/65443/72256 (H)
  mostly lack starters too (66577 and 65443/72256 enders exist), but they are **outside** item 519's
  done-when (leave 2570 + gain XP).

So "unscripted" undersells it: past the first quest the zone is **empty**. Making it playable for bots means
about 60 creature entries spawned with phasing, 30 quests (64864 → 65100) chained with starters/enders, and the mechanics below.
That is a multi-slice content build, not a fix.

### Mechanics the zone needs (Zygor + video)

| quest | mechanic | bot difficulty |
|---|---|---|
| 64864 Awaken, Dracthyr | login room scene + stasis chain, personal-summon questgiver, click 4 stasis pods | scene gate (1) |
| 64866 Into the Cauldron | **glide** into the Earth-Warder's Cauldron (`64866/1`), heal/rescue 5 with Living Flame | glide = fall; heal-click |
| 64871 The Dragon at the Door | reach the exit, kill Lapisagos 186854 (talking-head boss, p1 01:42 / 04:08) | boss + area objective |
| 64872 The Fire Within | cast Empowered I/II/III Fire Breath (`criteria 95469/95471/95473`, objective type 14) | empower casts |
| 65615 Arcane Intrusion | investigate the beacon → **vision cutscene** (p1 ~15:34) | scene |
| 64873 / 65036 | **skyriding** tutorial: soar through rings 5+5+3, dive, *Practice Soar* | flying - the framework has no skyriding |
| 65075 / 65057 | ride the **Soar Enhancer** vehicle to the Old Weyrn Grounds | `|invehicle` (skipped today) |
| 66324 Never Forgotten | antidote debuff/bar mechanic inside the Support Creche, carry crystal 371552, collect 3 horn signets, **"succumb to the toxicity"** ends the quest (forced teleport out) | custom aura script |
| 72263 Cavalry Has Its Place | Treysh: pick a Vorquin mount colour (gossip choice) | gossip |
| 65046 The Primalists | 3 discovery objectives (`type 2` gameobjects 376982-376984) | objects unspawned |
| 65052 The Ebon Scales | *Signal the Attack* → **cutscene** (p2 ~21:35), kill Ekrazathal 190974 | scene + boss |
| 65701 | choose a specialization (talent-spec criterion 95173) | bot spec pick |
| 65087 The Prize Inside | defend Froststone Vault: kill/heal counters (25/50/10/100) → **Raszageth risen cutscene** (p3 ~08:09) | event |
| 65097 Run! | outrun the Avatar of the Storm (area 24382), heal Wrathion 182601 | chase event |
| 65100 Final Orders | Nozdormu speech (Sands of Time), speak to Viridia/Sarkareth, then the **time-skip to the faction city** (p3 18:16-19:13) | scene + teleport |

## 3. Video timeline, quest by quest

`t` = video time (part mm:ss). `BT` = `hotfixes.broadcast_text` id, `CL` = ConversationLine id from the
client DB2 (a CL id means the line belongs to a conversation, not `creature_text`). Only matches ≥ 0.80 that
belong to the zone are listed. The full per-part list is `build/video-recon/dracthyr/zone-lines.tsv`, raw
timelines `{p1,p2,p3}/timeline.md`.

### Part 1 - the War Creche to the Old Weyrn Grounds (64864 → accept 65060)

| t | quest / event | voiced line (BT / CL) |
|---|---|---|
| p1 00:57 | login: stasis room, quest text of 64864 read (pushed, not gossip) | - |
| p1 01:30 | awakened ally | "Something is wrong here..." 224112 / CL50330 |
| p1 01:40 | Lapisagos talking head while freeing pods | "The dracthyr are breaking free! Contain them!" 216864 / CL46050 |
| p1 01:50 | **cutscene** (narrator: "looked like Neltharion ordering us") - the room scene or the 64864 completion movie | - |
| p1 03:16-03:57 | turn in 64864 to Azurathel, accept 64865 + 64863 (Dervishian) | "Gear up, $n. Then we rendezvous with the Earth-Warder." 216883 / CL46055 → "Neltharion can explain what has happened..." 216884 / CL46056 (chain 46055, 2 lines); "The dracthyr will find a place in this world." 216935 |
| p1 04:08 | Lapisagos talking head | "If they will not sleep, then they must be..." (OCR) |
| p1 07:25 | turn in 64865/64863, accept 64866 Into the Cauldron | quest text only |
| p1 08:11-08:31 | Cauldron fight | Lapisagos "Show no mercy to these aberrations!" 223223 / CL48761, "Well, this should be fun!" 219362 / CL48762 (chain 48752, 11 lines) |
| p1 08:42 | ambient talon conversation | "What do you remember, Zury? Before the stasis?" 223230 / CL48315 (chain, 4) |
| p1 10:54-11:14 | turn in 64866, accept 64871 | "We were trained to defend dragons, not to fight them. This feels... wrong." 214370 / CL44828 (chain, 4) |
| p1 12:35-12:41 | Lapisagos killed, surface, accept 64872 (Fire Breath ranks) | "And I do not expect your mercy." 215710 / CL45515 (chain 45237, 23 lines - the Lapisagos fight) |
| p1 13:30 | accept 65615 Arcane Intrusion | "We are bound by duty." 216931 (gossip greeting) |
| p1 15:34 | beacon **vision cutscene** | - |
| p1 17:01-17:31 | 64873 Stretch Your Wings from Emberthal | "Must... regain... strength!" 226973 (bark); Emberthal/Azurathel conversation 221743 / CL48733 → 221745 / CL48735 "May their names be ever remembered." (chain 48733, 4) |
| p1 18:30-20:41 | skyriding lessons, rings, 65036 Practice Soar | "Fair skies and strong winds." 216956 |
| p1 20:56-21:28 | turn in 65036, accept 65060 Caldera of the Menders | 224748 / CL48713 "Dervishian, scout the creche of the Ebon Scales..." → 221852 / CL48714 "Fly with caution, my friends. Dragons are watching." (chain 48713, 2) |

### Part 2 - Caldera of the Menders to the dragons' arrival (65060 → turn in 65057)

| t | quest / event | voiced line (BT / CL) |
|---|---|---|
| p2 00:07 | ambient | "Children of Neltharion." 226114 / CL49349 (chain 49341, 14 - Nozdormu, see p3 18:16) |
| p2 00:52-01:53 | meet Cindrethresh, turn in 65060, accept 65063 Into the Hive, enter the gas → **knocked out** | "You call that a uniform?" 216939; "%s takes a deep breath." (emote) |
| p2 02:22-03:14 | wake at Viridia, turn in 65063, accept 65073 A Toxic Problem + 65074 Easy Prey (+ 65071 Halp! from To'no) | "Let's have a look at you." 224470; "Take care of yourself." 224487; "You should lie down, Viridia. You need to rest." 225773 / CL49180 (chain, 2) |
| p2 05:19-05:43 | turn ins, accept 65307 Mercy First | quest text only |
| p2 06:27-06:29 | healed talons bark | "How fare you?" 220956, "Good health to you." 220963 |
| p2 08:28 | accept 66324 Never Forgotten (antidote, horn signets) | quest text only |
| p2 11:41-12:08 | turn in 66324, accept 65075 The Healing Wings | "I am proud to serve others." 224475, "You have my gratitude." 219798 |
| p2 12:30 | Viridia | "My people need time to recover..." 217442 / CL46387 (chain, 3) |
| p2 12:54-13:07 | Soar Enhancer flight; Wrathion + Ebyssian fly over | "While we slumbered, the kingdom of dragons rose and fell..." 226322 / CL49387 (chain 49408, 8) |
| p2 13:29-14:24 | turn in 65075 to Emberthal, accept 65045 Stormsunder Crater | "Then our people are in even more danger than we thought." 221960 / CL46032; "The Ebon Scales need our aid. To Stormsunder Crater!" 225781 / CL49186 |
| p2 14:32-15:25 | 72263 Treysh, Vorquin mount colour choice | "Right. Straight to business." 221114, "These goods will serve you well." 221117 |
| p2 16:18-17:46 | Azurathel at the crater: turn in 65045, accept 65049/65050; Dervishian 65046 | "I know we have faced an enemy like this before..." 224778 / CL48740 → 224779 / CL48741 (chain 48740, 2) |
| p2 18:57 | Primalist bark | "Embrace the gift of the Storm-Eater!..." 214567 / CL44877 |
| p2 20:55-21:35 | accept 65052 The Ebon Scales, *signal the attack* → **cutscene**, Ekrazathal | - |
| p2 22:03-22:48 | Sarkareth: turn in 65052, accept 65057 Rally to Emberthal (Soar Enhancer back) | quest text only |
| p2 23:26-24:45 | Old Weyrn Grounds: **Wrathion + Ebyssian arrive** (conversation, 18 lines, 15 heard) | "The Primalists' power weakens." 228753 / CL50356; chain **48672**: 222427 "These cultists speak of unleashing a storm." … 222432 "I am Ebyssian, and this is Wrathion." … 222434 "...you do not give the orders here, dragons." … 224675 (CL48672-48689) |

### Part 3 - specialization to Orgrimmar (65701 → 66534)

| t | quest / event | voiced line (BT / CL) |
|---|---|---|
| p3 00:31-01:56 | 65701 Preservation, Augmentation, or Devastation (spec choice) | quest text only |
| p3 02:02-03:01 | accept 65084 The Froststone Vault, Sarkareth: turn in, accept 65087 The Prize Inside | "This vault holds our legacy! We will not let invaders claim it!" 215479 / CL45289 |
| p3 05:45-06:34 | defend the vault, heal defenders | "We protect the Isles." 221465, "Aspects watch over you." 221432; Primalist "Let the storm be unleashed! At long last, she shall be free!" 219199 / CL47239 |
| p3 08:09 | **Raszageth risen cutscene** | - |
| p3 10:41-11:41 | 65097 Run!: outrun the Avatar, find and heal Wrathion, accept 65098 | quest text only |
| p3 11:48-13:34 | find/heal Ebyssian, turn in 65098, accept 65100 Final Orders (Emberthal stays behind) | "The Earth-Warder... dead?! Then we stand alone." 221914 / CL47700 (chain, 4) |
| p3 13:43-13:56 | **Nozdormu** arrives | 222845 / CL48173 "Children of Neltharion, harken to me!..." → 222846 / CL48174 "I refuse to bow to another Aspect!" (chain 48172, 3) |
| p3 15:35-15:50 | Nozdormu | 222853 / CL48730 (chain 48726, 5), 222854 / CL48181 "Wrathion. Ebyssian... Guide the dracthyr on their journey." |
| p3 16:07-16:53 | speak to Viridia (stays), Sarkareth | 215601, 215606 (gossip); 222856 / CL45457 "I am sorry, dear friend. My weyrn will remain..." (chain 48394, 4) |
| p3 17:12-17:36 | **Sarkareth defects** (Sundered Flame) | chain **48393** (5): 222857 / CL45460 → 222858 / CL45461 → 222859 / CL48193 → 224774 / CL48732 |
| p3 18:04-18:13 | turn in 65100 to Cindrethresh (Horde) | "Dark Talons, fall in!" 228712, "We have to leave the Reach." 228736, "Lead the way, Ebyssian." 228713, "The Warders will follow Wrathion." 228715 (no CL: likely `creature_text`) |
| p3 18:16-18:47 | **Nozdormu's Sands of Time → time-skip** to the faction city | chain **49341** (14): 226115 "You have awakened to face a shattered past..." … 226118 "Tell the world of what you have witnessed." (CL49350-49353) |
| p3 19:13-20:17 | Orgrimmar gate: Ebyssian assumes his visage (66237 Spiritual Allies) | chain **50245** (14, 9 heard): 228464 "Orgrimmar." … 228471 "Before we enter, I will assume another form." … 228477 |
| p3 20:35-21:54 | Spiritwalker Ebonhorn, gate guards stand down | 224050, 224054 (gossip/text, no CL) |
| p3 22:18-24:10 | 66534 Ground Leave (portal room, AH, bank, embassy), then the Dragonflight intro quest | quest text only |

The **zone exit for item 519's done-when** is the Final Orders turn-in → the Sands of Time time-skip
(p3 18:16) that delivers the character to Stormwind gate (A, Wrathion 189322) / the Orgrimmar gate
(H, Spiritwalker Ebonhorn 189386).

## 4. What the brief has to decide

1. **Non-Evoker (2785)**: fix it now: make the 84423 accept succeed (push it on login / treat ender-only
   QuestType 0 as auto-accepted / drop it from the compiled step), and the portal → Chromie path already exists.
2. **Evoker (2570) scope**, with three realistic shapes:
   - **A. Unsupported + fallback** (user's word required by the done-when): the bot skips the scene/stasis gate
     (complete the scene server-side for bot sessions), then **fast-forwards**: mark the Forbidden Reach quests
     rewarded, grant the zone's XP/level (the Zygor guide ends at 10-15), teleport to the faction city
     (Stormwind gate / Orgrimmar gate, as the Sands of Time does) and hand over to the existing Stormwind/
     Orgrimmar routing. One slice.
   - **B. Minimal playable spine**: scene auto-complete for bots, spawn only the questgivers/enders and
     kill/click targets on the main chain, quest relations + `PrevQuestID` chain, skip the skyriding/vehicle/
     cutscene objectives with the framework's existing skip, and complete them server-side where the
     objective is a criteria (type 14). Several slices (one per quest hub: Creche, Weyrn Grounds, Caldera,
     Stormsunder, Froststone/Run!/Final Orders).
   - **C. Retail-exact** (spawns with positions + phases, SmartAI, the 38 conversations from this video,
     scenes, Soar Enhancer vehicles, Lapisagos/Ekrazathal/Raszageth events): a multi-item content project.
     Positions would come from Zygor coords + `tools/spawn-scout` (no sniffs), dialogue from these drafts.
3. **The scene gate on its own** (needed by A and B): a bot session that is sent a scene should complete it
   (`OnSceneComplete`/cancel path) so the scripted chain (stasis removal, quest push, personal summon) runs.
   Check that this is general (other starters with scenes: Exile's Reach, allied races) before scoping it to
   2570.
4. **Live park count** (from 505): 2785 ×6 and 2570 ×1 bots parked on live (2026-10-14). The done-when wants
   this at 0, so either the fix promotes and those bots move on, or they are re-homed.
