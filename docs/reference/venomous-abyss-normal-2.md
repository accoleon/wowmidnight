# The Venomous Abyss (map 3004), normal: a second full-clear video

A retail normal (difficulty 14) full clear of The Venomous Abyss, read with `tools/video-recon` (speech over the
whole video; OCR of the minimap zone label, the target frame and the centre of the screen at 1 fps). The video's
chat box is covered by a stream overlay, so voiced lines come from speech only. Times are video positions.
Build output: `build/video-recon/venomous-abyss-normal-2/` (git-ignored; `timeline.md`, `ocr.json`, `speech.json`,
`regions.json`).

## Boss order and engage windows

The order is the most common normal sequence in `venomous-abyss-boss-order.md`. Windows are from the target-frame
OCR (first to last sample with the boss targeted), so they include wipes and are approximate.

| boss | zone (minimap) | target frame | window |
|---|---|---|---|
| Nek'zali | The Soulcoil Well | Nek'zali, Echo of Jawae, Restless Amani | 8:20-15:16 |
| Entombed Sentinels | The Venomducts | Breath of Ula'tek, Blood of Ula'tek | 23:16-29:29 |
| Vashnik | The Chamber of Virulence | Vashnik | 36:04-41:18 |
| The Lost Explorers | Mor'zahi's Tomb | Trader Gebbo, Scrollsage, First Mate Nama | 50:25-55:29 |
| Sszorak | Altar of the Six Winds | Sszorak | 64:48-75:53 |
| The Twin Fangs | Pit of Fangs | Ithraz, Spawn of Vexhul, a "...Fang" | 80:24-88:17 |
| The Coiled Altar | The Coiled Altar | Zul'jan, Hex Lord Malacrass | 91:10-131:53, four pulls |
| Ula'tek | The Tomb of Ula'tek | Gore Rattle, Ula'tek, Venomous Heart | 137:49-~150, two pulls |

The Coiled Altar pulls start with Hex Lord Malacrass's "Do not resist." at 91:10, 111:12, 122:01 and 127:33.
Zul'jarra's "Ula'tek's prison is open..." (313940) follows the kill at 132:27.

## Zul'jarra's progress lines (creature 259319)

Whisper put long silences inside the segments for these lines. Re-transcribing the windows on their own puts them at:

| t | broadcast_text | text | where |
|---|---|---|---|
| 42:42 | 312359 | De serpent's eye is no longer glowin'! Whatever you did, do it again! | Pit of Fangs, ~1.5 min after Vashnik's kill (Entombed Sentinels and Vashnik done) |
| ~78:02 | 312360 | De venom has stopped. De path to Ula'tek is open! | Pit of Fangs centre platform, ~2 min after Sszorak's kill |
| 78:06 | 312361 | Wait... the venom stopped but the door is still closed. | same; speech bubble over Zul'jarra |
| 78:11 | 312363 | Somethin' happenin'. Get ready! | same |
| 78:14 | 312364 | Look! De door is finally open! I'm comin', Zul'jan. Just hold on... | same; The Twin Fangs follow |
| 87:03 | 312365 | I hope we're not too late. | after The Twin Fangs, toward The Coiled Altar |
| 132:27-133:17 | 313940, 312369, 313949, 314054 | Ula'tek's prison is open... / I will remain here with my brother... / ...near her eggs | after The Coiled Altar |

All of them are DB2 ConversationLine rows (312359 is 94187, 312360 94332/96607, 312361 94333, 312363 94334, 312364
94243, 312365 94244). In both cases the lines play when the raid reaches the Pit of Fangs, not at the kill.
312360 and 312361 are about 4 s apart, and 312363 and 312364 follow straight after. Only 312348, 312360 and 312361 are
creature_text on the server (259319 groups 0, 2, 3).

## Ula'tek's arena

Ula'tek is fought on an octagonal stone platform standing in the venom pool of The Tomb of Ula'tek. Ula'tek hovers
over the platform's north edge, with three venom pods along that edge (frames at 136:20 and 138:10). Mid-fight the
boss emote "Ula'tek rages and exposes her [Venomous Heart]!" shows, and a Venomous Heart unit (creature
267460 or 273500) is targeted with its own cast bar, beside "Rage of the Shackled" (frame at 145:00). The bots
branch's Venomous Abyss scripts do not name Venomous Heart.

## Boss combat speech seen on screen (none in creature_text)

Vashnik: "Burn the skin!" 312569, "It courses through you!" 312576. The Lost Explorers: "Get out of my mind!" 313333,
"You don't like it? Then get out!" 313351. The Coiled Altar: "You break so easily!" 313024, "Grind dem down!" 313051,
"Stand against me--and break!" 313043, "Drink deep Ula'tek's gift!" 313038, "Feel the venom's bite!" 313046, "Your
strength is outmatched!" 313065, "It hurts! Make it stop!" 313060, "Shadow seeps deeper" 313130/313154, "Defiance ends
here" 313128/313148, "Your fear fuels my crusade." 313098. Entombed Sentinels: "Wither with her poison." 312400, "Her
bloodvenom rains." 312399. Nek'zali: "De first coil unwinds..." 310491, "...livin' seal..." 312997.

## Compared with `venomous-abyss-normal-clear.md`

- Kill order, subzone route and boss names agree.
- Zul'jarra agrees: 312359 there at 0:38:20 on the return to the Pit of Fangs after Vashnik; 312360 at 1:12:02,
  after the Pit arrival at 1:11:12 and ~2 min after Sszorak's kill at 1:10:03.
- Pulls differ: that group kills every boss in one pull and wipes once on the Frightmaw trash pack; this group
  needs four pulls on The Coiled Altar and two on Ula'tek. Its encounter lengths stay the reference.
- Venomous Heart is in that video too (target tooltip "Venomous Heart, Level ?? (Boss) Beast" at 1:33:30, Ula'tek
  +2:16, beside the emotes "Ula'tek marks you for ..." and "Ula'tek prepares a surge of ..."); that doc does not
  list it. Neither emote text is in hotfixes.broadcast_text.

## Media manifest (untracked)

| url | file | sha256 | duration (s) | section |
|---|---|---|---|---|
| https://www.youtube.com/watch?v=tLSeCUWDgGc | /home/accoleon/wowmidnight-runtime/reference-media/venomous-abyss-normal-2-tLSeCUWDgGc.mp4 | b12ec5e8fa5d981038fe0e2571da323024d4adaaaa6ff623f06ac833bf829cb0 | 9264.4 | whole |
