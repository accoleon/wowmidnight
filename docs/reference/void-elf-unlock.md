# Void Elf allied race unlock - retail references (items 520, 528, 529)

User-provided references for rebuilding the Void Elf unlock chain retail-exact without sniffs
(user, 2026-10-14).

Why there are no sniffs (user, 2026-10-14): an allied race unlock can be done **once per account
(warband)**. Capturing it needs a brand-new account with a level-40+ character (levelled or a paid boost),
and that account gets exactly one chance; once done it cannot be redone. So this content is reconstructed
from the client's own data (ScenarioStep, CriteriaTree, ConversationLine, hotfixes.broadcast_text), Zygor's
coordinates, the Wowhead text and the video (item 530's timeline). Use them with Zygor's walkthrough
(`client/_retail_/Interface/AddOns/ZygorGuidesViewer/Guides-Retail/PetsMounts/ZygorMountsAllianceBFA.lua:576-620`,
`Guides-Retail/Leveling/StartersAlliance.lua:6384-6427`) and the client/hotfix data.

## Files here

- `Void Elf Allied Race Questline Broadcast Text (Spoilers!) - Wowhead News.html` and `.pdf` - the Wowhead
  article (2017-12-02) with the questline's broadcast text in scene order: Alleria tracks Umbric through the
  Ghostlands (flashbacks 1-3), meeting Umbric in Telogrus, the Nether-Prince Durzaan encounter, combat
  dialogue, the ending and the pledge to the Alliance, plus the datamined scenario steps. The PDF keeps the
  section structure; the HTML body is the same text.

## Video

- <https://youtu.be/lDTOdlIA0bQ?t=453> - from 7:33: *The Ghostlands* (49787) turned in and *Telogrus Rift*
  (48962) accepted. Observed (user, 2026-10-14):
  - the rift at the top of Dawnstar Spire **opens when the third note's scene finishes** (before 49787 is
    handed in) and **stays open** after 49787 is turned in and after 48962 is accepted;
  - on accepting 48962, Alleria says (voiced, with text) *"We are ready to proceed. Stay on your guard,
    $p. We do not know what we might find inside."* - BroadcastText **142599**, SoundKit **94968**;
  - the player then clicks the rift and is teleported into the scenario.

## Data notes

- The dialogue's BroadcastText rows are in the **`hotfixes.broadcast_text`** table (live DB): the client's
  `BroadcastText.db2` file only carries ~10.7k rows, so `wowdb2 find BroadcastText` misses most lines.
  Look them up with `tools/observe/observe live db --database hotfixes "SELECT ID,Text,Text1,SoundKitID1,SoundKitID2 FROM broadcast_text WHERE Text LIKE '...%' OR Text1 LIKE '...%'"`
  (`Text` is the male form, `Text1` the female form; one is often empty).

## Inside the scenario (user, 2026-10-14, retail)

- On arrival the client shows the scenario overlay in the objective tracker (scenario-specific, not the
  quest list): **"Stage 1"**, under it **"Telogrus Rift"**, under that **"Speak with Umbric."** - that is
  ScenarioStep 3519 (OrderIndex 0, criteria tree 60800) of scenario 1410, rendered by the client from DB2
  once the server sends the scenario state (SMSG_SCENARIO_STATE) on entering map 1622. Its appearance is the
  first acceptance check that the instance scenario is attached and running.
- Stage 1 on retail (video): the player arrives and runs to **Magister Umbric**, who stands in front of an
  animated round rift; **Alleria walks** to him at the same time (Wowhead order: her line *"There, up ahead.
  That must be Umbric."* - BroadcastText 143640, SoundKit 94936 - belongs to this approach).
  Talking to Umbric opens a gossip window: *"We've been working for years to comprehend the powers the void
  might provide. Now, we are on the cusp of understanding."* (BroadcastText **136658**; npc_text **32740**
  already exists in the world DB but no gossip menu ties it to Umbric 126646) with the option **"What is this
  place?"** (BroadcastText **136659**; menus 13105/13713/14510 already use it as option 0 - check whether one
  is Umbric's retail menu). Choosing it completes stage 1 at once.
- Stage 2: the tracker switches to **"Stage 2" / "A Walk in Shadow" / "Walk with Umbric and Alleria"**
  (ScenarioStep 3675, criteria tree 63712), and Alleria immediately says, voiced, *"Magister Umbric! I am
  Alleria Windrunner."* (BroadcastText **143641**, SoundKit 94937), opening the meeting dialogue in the
  Wowhead text ("Alleria Windrunner!? How did... My, what an unexpected honor!" ...).
  Umbric answers, voiced: *"Alleria Windrunner!? How did... My, what an unexpected honor!"* (BroadcastText
  **143642**, SoundKit 94645). The consecutive ids 143640-143642 suggest the meeting dialogue is one block of
  BroadcastText rows (likely a Conversation in DB2/hotfixes) - look up the following lines from 143643 on.
- During that exchange **both NPCs walk past the player** toward the next objective point (stage 2 is
  literally "Walk with Umbric and Alleria"). Zygor's path for it (UiMap "Void Elf Scenario"):
  `49.59,73.87` -> `49.91,75.43` -> `49.33,76.66` (the stage-2 goal point), then `50.15,74.91` and the void
  portal at `48.97,72.91` for stage 3 ("Use the void portal").

## Media manifest (not in git; item 530)

| file (in `/home/accoleon/wowmidnight-runtime/reference-media/`) | source | sha256 | notes |
|---|---|---|---|
| `void-elf-unlock-lDTOdlIA0bQ.mp4` | https://www.youtube.com/watch?v=lDTOdlIA0bQ (yt-dlp, 2026-10-14) | `114503282c09c7ed28c031d876e78e772bf84369018c3f300c01bdb4f17847f4` | 1920x1080, 17:42; Ghostlands turn-in + Telogrus Rift from 7:33 |
| `void-elf-unlock-9-sogHGbDw4.mkv` | https://www.youtube.com/watch?v=9-sogHGbDw4 (downloaded by the user, 2026-10-15; yt-dlp got 403 without a PO token) | `00cd7abc02c4debb0479b59d8e43fe8694786cb28ce933070065def9f5277917` | 1920x1080, 20:22; level 90 Midnight run, minimap coordinates + chat timestamps; 8:22-16:47 analysed in `void-elf-telogrus-video2.md` (item 564) |
- Stage 2 continued (user, video): the player walks **with** Umbric and Alleria along a short, non-straight
  path to a **cube** (an object with an animation). There Umbric says *"Take this cube, for instance..."*
  (**143646**) and Alleria *"Careful, Umbric. Answers to such mysteries often come at a price."* (**143647**),
  then Alleria **yells** (red chat text) *"Look out!"* - several female-voice "Look out!" rows exist
  (135512 SoundKit 87492, 136326, 136327, 137387 SoundKit 97570); the right one is still to be pinned (the
  sound kit heard in the video, or the creature_text/Conversation row that uses it).
- Then the tracker shows **"Stage 3" / "Revelations" / "Use the void portal"** (ScenarioStep 3490, criteria
  tree 62874) - speech-to-text timing (item 530) gives the exact moment - and **Nether-Prince Durzaan** says
  *"At last... the future I foresaw has come to pass. Thank you for opening the way."* (**141052**,
  SoundKit 94328).
- **Pinned via client DB2 `ConversationLine`** (the conversation chains are in the client data, with per-line
  `AdditionalDuration` timing and speech type): the meeting is ONE chain
  `15183 (143641 Alleria) -> 15184 (143642) -> 15185 (143643) -> 15186 (143644) -> 15187 (143645) ->
  15188 (143646 cube) -> 15432 (143647) -> 15189 (135512 "Look out!", SpeechType 1 = yell, SoundKit 87492)`.
  "There, up ahead..." (143640) is the single-line conversation 15152; Alleria's spire line 143639 is 15129;
  Durzaan's arrival 141052 starts chain 14247 -> 14248 -> ... The world DB has **no `conversation_template`**
  for any of these first lines yet. The cube "explodes" (a void wave) at the same moment the tracker shows
  Stage 3 - i.e. right after the "Look out!" line ends.
- **Stage 3 "Revelations"** (user, video; timeline 9:16-10:26): Durzaan starts *"At last... the future I
  foresaw..."* (141052) and Alleria answers *"Show yourself! Who are you?"* (141053). It is a **combat**
  stage: 3-4 hostiles stand between the arrival point and an **already-open void portal/rift** a short
  distance away - **Netherguard Transmogrifier** (126493, 1-2 of them) and **Netherguard Phaseblade**
  (126491); Alleria fights alongside the player. Objective **"0/1 Use the void portal."** (ScenarioStep 3490,
  tree 62874). Full line/stage timing for stages 3-9: `void-elf-telogrus-timeline.md`.
- **Follower names are per viewer** (user, retail, 2026-10-14): *other players* see the summoned follower under
  its generic template name **"High Elf Ranger"** (130919); the quest-holder sees **"Alleria Windrunner"**.
  Same on other quest lines (e.g. Arator). On relog with the quest still active, "High Elf Ranger" can show for
  a few seconds before it is replaced by the proper name - i.e. an owner-only object/swap appears after login,
  not a template rename. (TrinityCore's zone_ghostlands.cpp already uses `SummonPersonalClone` for her.)
