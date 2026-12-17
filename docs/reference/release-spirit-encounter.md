# Release Spirit during a raid encounter (The Venomous Abyss, The Lost Explorers)

What a retail client shows a raider who dies while a boss encounter is in progress, and when Release
Spirit becomes usable again.

## Source

"Normal - PTR - The Lost Explorers N Wipe" (YouTube `4pKc26UTiGQ`, 323.1 s, 1920x804 at 60 fps): the
Normal-difficulty encounter with Trader Gebbo, Morzahi, First Mate Nama and Scrollsage Iku in The Venomous
Abyss. The recording player, Kanė, dies early. The raid wipes at the end. Frames were read at 1 fps from 85 s
to the end, and at 6 fps around the death (89.5-97.5 s) and the wipe (318-323 s). The death popup sits at
about (830-1070, 75-125) in the frame.

## Timeline

| video time | popup text | Release Spirit | Recap | what happens |
|---|---|---|---|---|
| 90.67 s | "A member of your group is in combat." (`CAN_NOT_RELEASE_IN_COMBAT`) | greyed | enabled | the player has just died (popup appears 90.5-90.67 s) |
| 90.67-95.83 s | same | greyed | enabled | about 5.2 s |
| 96.0-96.5 s | popup hidden | - | - | the popup is rebuilt |
| 96.67-321.0 s | "You have died. Release to the nearest graveyard?" (`DEATH_RELEASE_NOTIMER`) | greyed | enabled | the fight goes on for ~3:45 (bosses at 24-99 %); the player never presses Recap |
| ~321.0 s | same | greyed (321.000 frame) | enabled | the last living raider (Vitalz) dies: "Vitalz DIED!" |
| 321.17 s | same | **enabled** | enabled | boss mods start a "Respawn 30" wipe bar; the encounter timer stops at 5:20; the boss bodies and frames are still on screen |
| 323 s (last frame) | same | enabled | enabled | the boss nameplates and boss unit frames are gone; the bodies are still standing |

The client's strings are in `GlobalStrings.db2` (`DEATH_RELEASE` "Release Spirit", `DEATH_RELEASE_NOTIMER`,
`CAN_NOT_RELEASE_IN_COMBAT`).

## How the client decides

- The client API is `C_InstanceEncounter.IsEncounterSuppressingRelease()`. DBM-Core's auto-release
  (`client/_retail_/Interface/AddOns/DBM-Core/modules/CombatDetection.lua:1168-1176`) polls it every 0.1 s
  and calls `RepopMe()` only once it reads false. `DBM-Core/modules/objects/BossMod.lua:110-113` turns its
  own `AutoRelease` option off for every `RAID` and `LAIR` boss mod when the API exists.
- The text "A member of your group is in combat." for the first ~5 s matches the 5 s combat timer that keeps
  a just-dead player flagged in combat. After it, the text changes but the button stays greyed: the
  encounter, not the player's own combat, holds it.
- Release opens when the encounter ends (the wipe), about 0.2 s after the last raider dies, before the bosses
  despawn.
- TrinityCore sends `SMSG_INSTANCE_ENCOUNTER_START` (`InProgress = true`) when a boss goes `IN_PROGRESS` and
  `SMSG_INSTANCE_ENCOUNTER_END` on `DONE`/`FAIL`
  (`trinitycore/src/server/game/Instances/InstanceScript.cpp:437,458,471`): the likely input to the client
  API, unproven in a slice.

## Media manifest (untracked)

| url | file | sha256 | duration (s) | section |
|---|---|---|---|---|
| https://youtu.be/4pKc26UTiGQ | /home/accoleon/wowmidnight-runtime/reference-media/release-spirit-encounter-4pKc26UTiGQ.mp4 | f0d26b8c61a6182e81994febf72d0c733ad73ad178670a7ba787e33c4d6ff9ed | 323.1 | whole |

Frame sheets: `/home/accoleon/wowmidnight-runtime/evidence/i1643/release-spirit-video/` (`pop_1-3.png` 1 fps
popup crops 85-323 s; `start_fine.png` and `end_fine.png` at 6 fps; full frames at 318 s, 321.5 s and the
last frame).
