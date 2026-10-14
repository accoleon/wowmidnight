# Telogrus Rift - reconstructed retail timeline (item 530 -> 529)

Generated 2026-10-14 by `tools/video-recon/video-recon merge` from the reference video (see the media manifest in `void-elf-unlock.md`), 7:33 to the end, matched against the LIVE `hotfixes.broadcast_text` table. Times are video timestamps (m:ss); 'chat' is the in-game chat-log time. Regenerate rather than edit.

Reading notes (user, 2026-10-14):
- A line **absent** from the video is not proof it never plays: the player in the video runs straight to Umbric
  and picks the gossip before Alleria gets to say *"There, up ahead. That must be Umbric."* (143640, its own
  one-line conversation 15152). Keep it, triggered by Alleria's approach; the gossip-started meeting
  conversation (15183...) simply supersedes it when the player is fast.
- Short lines are **text-ambiguous**, not wrong: the matcher's pick for "Look out!" (54489) is one of many rows
  with that text; the DB2 ConversationLine chain gives the one used here (135512, line 15189, end of the
  meeting chain). Resolve short lines by their chain/context.

# Reconstruction timeline

| t | kind | source | text | id | col | sound | conf |
|---|---|---|---|---|---|---|---|
| 7:33.00 | gossip | ocr-gossip | ELOGRUS RiFt ; / mbric and his blood elves were cast out of / fieir home for their pursuit of / inderstanding. ] / I know the dangers of the void better than § / most. We should lend them our aid and 4 / ensure they don't do anything too { / foolhardy. i / This rift will take us to their current locations / hope we are not too late to help them. h \| / g / QUEST OBIECHVES ! / Travel to Telogrus Rift and complete the 5 / scenario. (] / : \| / REWARDS \| / ou will receive: 19 PD. 400% / ee Ct / 4 Starcursed. : / 1 Voidstrider: i / i i [option 'hope we are not too late to help them.' = 173005] [option 'Travel to Telogrus Rift and complete the' = 296180] | 136142 | Text1 |  | 0.79 |
| 7:33.00 | system | ocr-chat | The Ghostlands completed. - |  |  |  |  |
| 7:33.00 | system | ocr-chat | Received 19 Gold, 40 Silver. — |  |  |  |  |
| 7:33.00 | line | chat | **Magister Umbric**: His notes said it existed within a rift in the very fabric of reality. He never found this place... but \| have succeeded where he failed. The way will soon be open to us! J (visible-at-window-start) | 143636 | Text | 94661 | 0.99 |
| 7:33.00 | line | chat | **Magister Umbric**: Drathir believed this rift held an ancient object of J unspeakable might. Perhaps this will be the key that allows us to gain control over the » shadows. (visible-at-window-start) | 143637 | Text | 94662 | 0.99 |
| 7:33.00 | line | chat | **Alleria Windrunner**: Based on these notes, \| believe \| can reopen the \| passage to this world he spoke of. Let me see... 4 (visible-at-window-start) | 143639 | Text1 | 94967 | 0.97 |
| 7:35.00 | gossip | ocr-gossip | ELOGRUS RiFt \| / ) / mbric and his blood elves were cast out of / fieir home for their pursuit of / inderstanding. ] / now the dangers of the void better than § / most. We should lend them our aid and 4 / ensure they don't do anything too { / foolhardy. / This rift will take us to t / ope we are not too \|M:Te ER Tf oite TI NTT) / d Unique / QUEST OBJECTIVES [fil / i Use: Teaches you how t / Travel to Telogrus Rift JESTTNE / BCenario. Requires Level 20 / . Requires Apprentice Ri / REW AROS ItemID: / ou will receive: {8 BonusID: / 4 Starcursed\| p / 1 Voidstrider , / 1 / h i / > i [option 'QUEST OBJECTIVES [fil' = 3178] [option 'i Use: Teaches you how' = 124760] [option 'Travel to Telogrus Rift JESTTNE' = 256618] | 131428 | Text |  | 0.85 |
| 7:37.75 | line | speech | **Alleria Windrunner**: We are ready to proceed. Stay on your guard, champion. We do not know what we might find inside. | 142599 | Text1 | 94968 | 1.00 |
| 7:38.00 | system | ocr-chat | Quest accepted: Telogrus Rift |  |  |  |  |
| 7:47.00 | zone | ocr-zone | Dawnstar Spire |  |  |  |  |
| 7:56.00 | stage | ocr-tracker | Stage 1 / Telogrus Rift / Speak with Umbric | step 3519 |  |  | 1.00 |
| 7:56.00 | zone | ocr-zone | Telogrus Rift |  |  |  |  |
| 7:56.00 | system | ocr-chat | [3] Changed Channel: [3. LocalDefense - Telogrus Rift] |  |  |  |  |
| 7:56.00 | system | ocr-chat | Loot Specialization set to: Retribution |  |  |  |  |
| 7:56.00 | system | ocr-chat | Dungeon Difficulty set to Normal Scenario. |  |  |  |  |
| 8:07.00 | gossip | ocr-gossip | e've been working for years to / mprehend the powers the void fight > / fovide. Now, we are on the cusp o \| / pderstanding. / L_IWhat is this place? 4 / A, / Bh 1 / q { / 3 r LT a a pe — PL me / [option 'IWhat is this place?' = 136659] | 136658 | Text |  | 0.83 |
| 8:11.68 | line | speech | **Alleria Windrunner**: Magister Umbric, I am Illyria Windrunner. | 143641 | Text1 | 94937 | 0.97 |
| 8:12.00 | stage | ocr-tracker | Stage 2 / A Walk in Shadow / Walk with Umbric and Alleria. | step 3675 |  |  | 1.00 |
| 8:15.74 | line | speech | **Magister Umbric**: Illyria Windrunner? How did... My, what an unexpected honor! | 143642 | Text | 94645 | 1.00 |
| 8:21.60 | line | speech | **Magister Umbric**: My people and I heard tales of what transpired on Argus. As you might imagine, we have a keen interest in your interaction with the darkened naaru. | 143643 | Text | 94646 | 1.00 |
| 8:27.00 | system | ocr-chat | & [djolisha] (= djolisha) has come online. ii |  |  |  |  |
| 8:31.94 | line | speech | **Alleria Windrunner**: Another time, perhaps. This champion and I have been searching for you. We know of your exile from Silvermoon, and thought we shared common ground. | 143644 | Text1 | 94938 | 0.98 |
| 8:43.04 | line | speech | **Magister Umbric**: Indeed. Like you, we believe the Void can be used to defend life, rather than consume it. We have made great progress, Lady Windrunner, but many mysteries remain. | 143645 | Text | 94647 | 1.00 |
| 8:54.48 | line | speech | **Magister Umbric**: name take this cube for instance it is an ancient device perhaps even predating life on azeroth | 143646 | Text | 94648 | 0.99 |
| 9:01.00 | gossip | ocr-gossip | TS, / " Take th / i device, pe / - It seems t« / y ”~ | 143646 | Text | 94648 | 0.82 |
| 9:03.70 | line | speech | it seems to have been locked and we cannot yet open it careful umbrick answers to such | 132634 (alt 144649) | Text1 |  | 0.68 |
| 9:09.00 | line | chat | **Alleria Windrunner**: Careful, Umbric. Answers to such mysteries often come at a price. - | 143647 | Text1 | 94939 | 1.00 |
| 9:11.00 | gossip | ocr-gossip | - ; - / PE... / Careful, Umbric. A / Ce / ” - | 143647 | Text1 | 94939 | 0.78 |
| 9:11.58 | line | speech | mysteries often come at a price look out the future i foresaw has come to pass | 140579 (alt 108691,146501) | Text1 | 107018/107019 | 0.68 |
| 9:15.00 | line | chat | **Alleria Windrunner**: Look out! = | 132704 (alt 14999,25299,27921,39797,40269,54489) | Text | 86213 | 1.00 |
| 9:17.00 | stage | ocr-tracker | Stage 3 / Revelations / Use the void portal. | step 3490 |  |  | 1.00 |
| 9:17.00 | npcbox | ocr-npcbox | IJETHER-PRINCE DURZAAN . / At last... the future \| foresaw has come to pass. Thank you for opening the way. | 141052 | Text | 94328 | 0.88 |
| 9:20.80 | line | speech | Thank you for opening the way. | 141052 | Text | 94328 | 0.90 |
| 9:24.08 | line | speech | **Alleria Windrunner**: Show yourself! Who are you? | 141053 | Text1 | 94940 | 1.00 |
| 9:26.00 | npcbox | ocr-npcbox | ALLERIA UWINORUNIER / Show yourself! Who are you? | 141053 | Text1 | 94940 | 0.90 |
| 9:30.00 | npcbox | ocr-npcbox | [JETHER-PRINCE DURZAAN / Names are of little consequence. A more interesting’ question is... What shall you become? | 141057 | Text | 94329 | 0.90 |
| 9:30.00 | line | chat | **Nether-Prince Durzaan**: Names are of little consequence. A more interesting question is... What shall you become? ; | 141057 | Text | 94329 | 1.00 |
| 9:32.95 | line | speech | **Nether-Prince Durzaan**: The more evil you become, stripped of the limitations of flesh, we offer you the same gift. | 142672 | Text | 94330 | 1.00 |
| 9:41.00 | npcbox | ocr-npcbox | [JETHER-PRINCE DURZAAT 3 / My people were reshaped by the void. Stripped of the limitations of flesh." We offer you the same gift. | 142672 | Text | 94330 | 0.89 |
| 9:53.00 | line | chat | **Alleria Windrunner**: Over here! | 135513 (alt 36366,40305,44485,54614,55069,57418) | Text1 | 87490 | 1.00 |
| 9:54.11 | line | speech | **Alleria Windrunner**: Resist the whispers, Umbrik. This gift you are offered is little more than enslavement. | 141054 | Text1 | 94941 | 0.99 |
| 9:55.00 | npcbox | ocr-npcbox | ALLER\|A WiNORUN MER, 3 / Resist the whispers, Umbric! This "gift" you are offered is little more than enslavement. | 141054 | Text1 | 94941 | 0.90 |
| 10:00.53 | line | speech | **Magister Umbric**: I feel the power, calling to me. Changing me. | 141055 | Text | 94649 | 0.98 |
| 10:03.00 | npcbox | ocr-npcbox | MAGistER UNBRIC 5 / Rrrrurgaaghh! I feel the power... calling to me... changing me... | 141055 | Text | 94649 | 0.90 |
| 10:11.12 | line | speech | **Alleria Windrunner**: Come, champion. We must stop this transformation before my people are lost. | 141056 | Text1 | 94942 | 1.00 |
| 10:15.00 | npcbox | ocr-npcbox | ALLERIA UWJinoRVNIER .s / Come, Stivenlol. We must stop this transformation before my people are lost! | 141056 (alt 185298) | Text1 | 94942 | 0.90 |
| 10:19.85 | line | speech | Turn as it is. (unmatched) |  |  |  |  |
| 10:25.00 | line | chat | **Nether-Prince Durzaan**: Even shattered as it is, this place echoes with the - whispers of the great ones who were slain... and the hatred of he who broke this world. | 142674 | Text | 94331 | 1.00 |
| 10:26.00 | stage | ocr-tracker | Stage 4 / The Void / Repel the void. | step 3662 |  |  | 1.00 |
| 10:26.00 | npcbox | ocr-npcbox | IJETHER-PRINCE DURZAAT . / Even shattered as it is, this place echoes with the whispers of the great ones who were slain... and the hatred of he who broke this world. | 142674 | Text | 94331 | 0.92 |
| 10:33.00 | npcbox | ocr-npcbox | [JETHER-PRINCE DURZAAT % / Even shattered as it is, this place echoes with the whispers of the great ones who were slain... and the hatred of he who broke this world. | 142674 | Text | 94331 | 0.92 |
| 10:40.15 | line | speech | **Alleria Windrunner**: Forces surge through these ashen stones. No wonder this thing is withdrawing. | 142686 | Text1 | 94943 | 0.99 |
| 10:44.00 | npcbox | ocr-npcbox | ALLERIA WiNORUNIER, 8 / Dark forces surge through these ashen stones. No wonder the ethereals were drawn here. | 142686 | Text1 | 94943 | 0.89 |
| 10:45.87 | line | speech | **Netherguard Transmogrifier**: All humans demand your help! | 130987 | Text1 | 88415 | 1.00 |
| 11:04.18 | line | speech | You will not enslave me, ethereal. Nor will they claim my brothers and sisters. | 141060 | Text1 | 94944 | 0.94 |
| 11:10.00 | line | chat | **Netherguard Adept**: \| serve the end of all things. p | 130997 (alt 136181) | Text | 86802 | 0.93 |
| 11:22.00 | stage | ocr-tracker | Stage 5 / The Rift / Use the void portal. | step 3673 |  |  | 1.00 |
| 11:35.00 | npcbox | ocr-npcbox | ALLERIA WINORUNNER, / Your masters will not enslave me, ethereal... nor will they claim my brothers and sisters! | 141060 | Text1 | 94944 | 0.90 |
| 11:35.00 | line | chat | **Alleria Windrunner**: Your masters will not enslave me, ethereal... nor will they claim my brothers and sisters! ’ | 141060 | Text1 | 94944 | 1.00 |
| 11:42.14 | line | speech | **Alleria Windrunner**: That vortex up ahead pulses with power. Let us investigate, champion. | 142688 | Text1 | 94945 | 1.00 |
| 11:43.00 | npcbox | ocr-npcbox | ALLERIA WiNORUNIER, % / That vortex up ahead pulses with power. Let us investigate, Stivenlol. | 142688 | Text1 | 94945 | 0.90 |
| 11:47.18 | line | speech | **Alleria Windrunner**: It's a conduit a doorway that must be closed | 141061 | Text1 | 94946 | 1.00 |
| 11:53.00 | npcbox | ocr-npcbox | ALLERIA UJiNORUNIER, R / This void storm is a conduit... a doorway that must be closed. | 141061 | Text1 | 94946 | 0.90 |
| 11:54.00 | stage | ocr-tracker | Stage 6 / A Force Approaches / Close the rift. | step 3495 |  |  | 1.00 |
| 11:59.00 | npcbox | ocr-npcbox | IJETHER-PRINCE DURZAAT a / Why do you resist? You stand on the threshold of a grand destiny. | 141062 | Text | 94333 | 0.90 |
| 11:59.00 | line | chat | **Nether-Prince Durzaan**: Why do you resist? You stand on the threshold of a grand destiny. | 141062 | Text | 94333 | 1.00 |
| 12:02.14 | line | speech | There (unmatched) |  |  |  |  |
| 12:07.00 | stage | ocr-tracker | Stage 7 / Nhr'ghesh of the Void / Nhr'ghesh defeated | step 3496 |  |  | 0.75 |
| 12:12.00 | line | chat | **Nether-Prince Durzaan**: A pity you remain defiant. The patience of the masters is vast... but not infinite. ” | 142659 | Text | 94334 | 1.00 |
| 12:13.00 | npcbox | ocr-npcbox | IJEtHER-PRINCE DURZAAN 3 / A pity you remain defiant. The patience of the masters’is vast... but not‘infinite. | 142659 | Text | 94334 | 0.89 |
| 12:23.00 | line | chat | **Alleria Windrunner**: That vortex up ahead pulses with power. Let us investigate, Stivenlol. | 142688 | Text1 | 94945 | 1.00 |
| 12:40.00 | line | chat | **Nether-Prince Durzaan**: A minor setback. What is in motion cannot be undone. Surely you see this. . | 142660 | Text | 94335 | 1.00 |
| 12:41.00 | npcbox | ocr-npcbox | [JEtHER-PRINCE DURZAAT / A minor setback. What is in motion cannot be undone’Surely you see this. | 142660 | Text | 94335 | 0.89 |
| 12:42.00 | stage | ocr-tracker | Stage 8 / The Forge of Durzaan / Use the void portal. | step 3520 |  |  | 1.00 |
| 12:51.00 | npcbox | ocr-npcbox | \| ALLERIA UJiNORVN MER, x / There! Durzaan is using those forges to draw in power. Wé&hust break his hold on Umbric's people. 00 | 142689 | Text1 | 94947 | 0.88 |
| 12:51.68 | line | speech | **Alleria Windrunner**: Design is using those forges to draw in power. We must break his hold on um bricks people | 142689 | Text1 | 94947 | 0.99 |
| 13:05.00 | line | chat | **Nether-Prince Durzaan**: The void will transform you... awaken what you were meant to be. | 142666 | Text | 94336 | 1.00 |
| 13:06.00 | stage | ocr-tracker | Stage 9 / Power of the Voidforge / Voidforges shut down | step 3674 |  |  | 0.73 |
| 13:06.00 | npcbox | ocr-npcbox | IJEtHER-PRINCE DURZAAT R / The void will transform you... awaken what you were meant to be. | 142666 | Text | 94336 | 0.90 |
| 13:14.03 | line | speech | **Alleria Windrunner**: No, these people are not yours they are not lost | 141065 | Text1 | 94948 | 1.00 |
| 13:15.00 | npcbox | ocr-npcbox | ALLERIA WINORVNNER, X / Noglhese people are not yours. They are not os | 141065 | Text1 | 94948 | 0.84 |
| 13:20.00 | line | chat | **Nether-Prince Durzaan**: The void will transform you... awaken what you were meant to be. | 142666 | Text | 94336 | 1.00 |
| 13:36.00 | npcbox | ocr-npcbox | [JEtHER-PRINCE DURZAAN / Do you not see what we offer? The majesty of chaos... the glory of infinite hunger! | 142667 | Text | 94337 | 0.90 |
| 13:38.34 | line | speech | **Nether-Prince Durzaan**: The majesty of chaos, the glory of infinite hunger. Join me and rule by my side. | 142667 | Text | 94337 | 1.00 |
| 13:46.00 | line | chat | **Nether-Prince Durzaan**: Why do you fight your destiny, Windrunner? Join me and rule by my side! | 142668 | Text | 94338 | 1.00 |
| 13:47.00 | npcbox | ocr-npcbox | TETHER-PRIiNCE DURZAAN / Why do you fight your destiny, Windrunner? Join me’and rule by my side! | 142668 | Text | 94338 | 0.89 |
| 13:56.06 | line | speech | **Alleria Windrunner**: I see through your lies, Durzhan. So will the others. | 141063 | Text1 | 94949 | 0.98 |
| 13:57.00 | npcbox | ocr-npcbox | ALLERIA UJINORUNNER, . / \| see through your lies, Durzaan. So will the others. | 141063 | Text1 | 94949 | 0.90 |
| 14:02.00 | npcbox | ocr-npcbox | [JEtHER-PRITCE DURZAAT / So be it. Your death is regrettable... but necessary. | 142670 (alt 26967,144723,146155,146156) | Text | 94339 | 0.90 |
| 14:02.00 | line | chat | **Nether-Prince Durzaan**: So be it. Your death is regrettable... but necessary. foo 56.4: Nether-Prince Durzaan says: \| offer freedom. \| offer strength. Cast off your mortal o° ackles. | 142670 (alt 26967,146155,146156) | Text | 94339 | 0.90 |
| 14:05.74 | line | speech | **Nether-Prince Durzaan**: Ritual, but necessary. Freedom, I offer strength. Cast off your mortal shackles! | 142691 | Text | 94340 | 0.97 |
| 14:22.74 | line | speech | **Alleria Windrunner**: Our destiny is our own, Durzan. We will not define our future. | 142692 | Text1 | 94950 | 1.00 |
| 14:28.20 | line | speech | **Alleria Windrunner**: The only thing that will be finished here is you. | 142697 | Text1 | 94951 | 1.00 |
| 14:38.00 | line | chat | **Nether-Prince Durzaan**: The transformation... incomplete... must... be... finished... | 142696 | Text | 94341 | 1.00 |
| 14:42.00 | line | chat | **Nether-Prince Durzaan**: Nooo0o000000o (unmatched) |  |  |  |  |
| 14:48.94 | line | speech | The right people are free, but we have been changed. | 141066 (alt 69635,277318) | Text | 94650 | 0.79 |
| 14:55.71 | line | speech | **Alleria Windrunner**: Durzan tried to tear away your mortality, to make you like him, a slave to his hunger. | 141067 | Text1 | 94952 | 1.00 |
| 14:56.00 | system | ocr-chat | Ne nee Durzaan y } |  |  |  |  |
| 14:56.00 | line | chat | **Alleria Windrunner**: The only thing that will be finished here... is you. | 142697 | Text1 | 94951 | 1.00 |
| 15:03.83 | line | speech | **Alleria Windrunner**: But your fate is still your own, Umbrik. I can teach you to quiet the whispers. To make the shadows serve you, instead of you serving them. | 141068 | Text1 | 94954 | 0.99 |
| 15:14.83 | line | speech | **Magister Umbric**: My arrogance was nearly our undoing. I dabbled with powers far beyond my control. If you will train us, Illyria, we will follow where you lead. | 143610 | Text | 94651 | 0.99 |
| 15:16.00 | gossip | ocr-gossip | id a / My arroga / with pow / train us, A | 141573 | Text1 |  | 0.79 |
| 15:30.79 | line | speech | **Alleria Windrunner**: I sense the powers at your command. They are considerable. You would make valuable allies of the Alliance. | 143611 | Text1 | 94955 | 1.00 |
| 15:42.92 | line | speech | **Magister Umbric**: Silvermoon turned its back on us long ago. Today, we are reborn. And it is fitting that we walk a new path. From this day forth, the Alliance has our loyalty. | 143612 | Text | 94652 | 1.00 |
| 15:44.00 | gossip | ocr-gossip | A i ) / Silvermoor / we are re / new path / Fa / po r 4 : : = oe! |  |  |  |  |
| 15:59.67 | line | speech | **Alleria Windrunner**: And in turn, I pledge to aid you on your journey. Our champion and I will inform High King Ryn of this news. Then I will return, so that we can begin your training. | 143613 | Text1 | 94956 | 0.98 |
| 16:14.00 | gossip | ocr-gossip | J / It will take some time for \| / forms. We look forward / Windrunner. And Stive / deepest t | 143614 | Text | 94653 | 0.84 |
| 16:14.00 | system | ocr-chat | Magister, Umbric saysuIt will take some time for us'to adjust to our new forms. We look forward to your retuff, Lady Windrunner. And Stivenlol... you have our deepest thanks. 4 y 4 |  |  |  |  |
| 16:14.21 | line | speech | It will take some time for us to adjust to our new forms. We look forward to your return, Lady Windrunner. And Champion, you have our deepest thanks. | 143614 | Text | 94653 | 0.97 |
| 16:37.00 | gossip | ocr-gossip | (XR) Va / e / (Vv b |  |  |  |  |
| 16:40.00 | zone | ocr-zone | Stormwind Embassy |  |  |  |  |
| 16:40.00 | system | ocr-chat | You have been removed fron the group. 4 My |  |  |  |  |
| 16:40.00 | system | ocr-chat | [8] Changed\|Channeli [8 LocalDefense - Stormwind City] [20159:08] Loot Specialization set to: Retribution |  |  |  |  |
| 16:40.00 | system | ocr-chat | Loot Specialization'set to: Retribution y') |  |  |  |  |
| 16:45.80 | line | speech | Stormwind will endure. | 122550 | Text | 71687 | 1.00 |
| 16:46.00 | gossip | ocr-gossip | LOGRUS RiFt - / rmer blood elves willing to pledge to our / use. This is better than dared hope. / EWAROS / fou will receive: 19 > 400s / 4 Starcursed\| / t Voidstrider i / J / fl / y { [option 'use. This is better than dared hope.' = 317749] | 130776 | Text1 |  | 0.66 |
| 16:48.00 | system | ocr-chat | Telogrus Rift completed; i be g |  |  |  |  |
| 16:48.00 | system | ocr-chat | Received 19 Gold, 40 Silver. Y 4 |  |  |  |  |
| 16:48.00 | system | ocr-chat | You receivefitem: [Starcursed Voidstrider], |  |  |  |  |
| 16:48.00 | system | ocr-chat | [110:Stivenlol];has earned the achievement [Allied Races: Void Elf]! |  |  |  |  |
| 16:48.00 | system | ocr-chat | [140:Stivenlol] has earned the achievement [Allied Races: Void Elf]! |  |  |  |  |
| 16:48.38 | line | speech | **Alleria Windrunner**: High King Ryn. Our Champion and I found the Sindorai exiles. | 143172 | Text1 | 94903 | 0.98 |
| 16:49.00 | system | ocr-chat | You receiverite arcurs ad ilar). |  |  |  |  |
| 16:51.00 | system | ocr-chat | AA0:Stiverioll iastearned\|the achievement [Allied Races: Void Elf}! |  |  |  |  |
| 16:51.00 | system | ocr-chat | [110:Stivenlol] has earned the achievement [Allied Races: Void\|EIf]! |  |  |  |  |
| 16:52.00 | system | ocr-chat | Received 19 Gold] 40 Silver. [20759:16] You, recenve ite arcursad ilar). |  |  |  |  |
| 16:52.00 | system | ocr-chat | [2] [Pudim]: im just pissed that theyrergoing\|to make every: realm PVE, essentially, so no point in playing\| rogue anymore |  |  |  |  |
| 16:53.00 | system | ocr-chat | Received 19 Gold] 40 Silver. |  |  |  |  |
| 16:53.94 | line | speech | **Alleria Windrunner**: Like me, they have been changed by the Void. | 143172 | Text1 | 94903 | 0.97 |
| 16:54.00 | system | ocr-chat | Telogrus Rift completed. ww |  |  |  |  |
| 16:57.32 | line | speech | **Alleria Windrunner**: But their hearts and minds remain their own. I will be their guide. I will train them to control the whispers of Shadow. In return, they will fight for the Alliance against all its foes. | 143173 | Text1 | 94904 | 0.98 |
| 16:58.00 | system | ocr-chat | [110:Stivenlol] has earned the achievement [Allied Races: Void\|EIf]! |  |  |  |  |
| 16:58.00 | system | ocr-chat | [2] [Bogacz]; [WiT:S]\| Maybe you want to get some xiMogs or Mats whisper to me Iw Bogacz \| will showiyouimy: collectionifor sale :P {NEW/ITEMS} |  |  |  |  |
| 17:00.00 | system | ocr-chat | You receiverter AF Aj lo) iid |  |  |  |  |
| 17:01.00 | system | ocr-chat | [2] [Pudim]: im just pissed that theyre'going\|to make every: realm PVE, essentially, so no point in playing rogue anymore |  |  |  |  |
| 17:01.00 | system | ocr-chat | [2] [Shadock-Secal: wait'what |  |  |  |  |
| 17:01.00 | system | ocr-chat | Stormwind\| City Guard says: So Ryve has the Doomhammer now? The Horde sure is coming apart at the seams \| guess. |  |  |  |  |
| 17:03.00 | system | ocr-chat | [2] [Bogacz]: [W.T.S] Maybe you wantitoiget'some x\Mogs or Mats whisper to me Iw Bogacz \| will'show youimy: collection for sale :P {NEWITEMS} |  |  |  |  |
| 17:03.00 | system | ocr-chat | Stormwind) City, Guard says: \| can think of no champion more worthy to carry that hammer, Ryve. |  |  |  |  |
| 17:04.00 | system | ocr-chat | [2] [Shadock-Scal: wait what |  |  |  |  |
| 17:04.00 | system | ocr-chat | [2] [Shadock-Scalk I'didnt know’ tats ci ’ |  |  |  |  |
| 17:04.00 | system | ocr-chat | [2] [Elektrikeren]: ‘no point of being a twat? xd |  |  |  |  |
| 17:11.34 | line | speech | **Anduin Wrynn**: It may take time for these Void Elves to earn the trust of some in our ranks, but so long as they adhere to your teachings, they are welcome in the Alliance. | 143175 | Text | 94905 | 1.00 |
| 17:12.00 | system | ocr-chat | BaradiniEtiard yel eiCIoTyaiN ol BATE Neue MV TENHENIOITE offensive is crippled, we need yoUMMMEN BIC GILERC JRHEINEEpNIGEEsai Secure the island |  |  |  |  |
| 17:12.00 | system | ocr-chat | [2] [Dastin]: Please whisper Noraxion, she needs a friend £ |  |  |  |  |
| 17:16.00 | system | ocr-chat | [2] [Shadock-Scal: I'didnt know thats |  |  |  |  |
| 17:16.00 | system | ocr-chat | [2] [Elektrikeren]: you can turn on pvp for bonus things |  |  |  |  |
| 17:17.00 | system | ocr-chat | [2] [Shadock-Scal: I'didnt know that? |  |  |  |  |
| 17:22.00 | system | ocr-chat | [2] [Elektrikeren]: no point of being artiwat? xd! |  |  |  |  |
| 17:22.00 | system | ocr-chat | [2] [Elvith]: DELUXE EDITION wou iis S INCREDIBLE |  |  |  |  |
| 17:22.64 | line | speech | **Anduin Wrynn**: You have done us a great service this day, Lady Windrunner. Champion, you have my thanks. | 143176 | Text | 94906 | 0.99 |
| 17:24.00 | system | ocr-chat | [2] [Pudim]: well} not'just rogue: No playing in playing ai class that can defend itself |  |  |  |  |
| 17:28.00 | system | ocr-chat | [2] [Elvith]: FUCK ME, 60€'S GONE A |  |  |  |  |
| 17:29.02 | line | speech | **Alleria Windrunner**: It is an honor to serve once more, High King. For the Alliance! | 143178 | Text1 | 94907 | 1.00 |
| 17:31.00 | system | ocr-chat | [2] [Almir-Rav]: There will rewards for world/pvp so many people will put it on, and you can't turn it off unless you're in a capital A |  |  |  |  |
| 17:33.00 | line | chat | **Anduin Wrynn**: You have doneius aigreat service this day, Lady Windrunner, Stivenlol. You have my thanks. | 143176 | Text | 94906 | 0.97 |
| 17:35.20 | line | speech | **Anduin Wrynn**: For the Alliance! | 134007 (alt 7327,133069,138251,138422,140043,140044) | Text | 102757 | 1.00 |
| 17:36.00 | system | ocr-chat | [2] [Pudim]: well, not just rogue. No'playing\|in playing a class that can defend itself |  |  |  |  |
| 17:36.00 | system | ocr-chat | [2] [Pudim]: yeah, but those bonus things have to be really good = |  |  |  |  |
| 17:37.00 | system | ocr-chat | [2] [Pudim]: well} not'just rogue. No fg\|iniplaying\|alclass that can defend itself |  |  |  |  |
| 17:40.00 | system | ocr-chat | [2] [Pudim]: well, not just rogue. No'playing\|in playing a class that can defend itself |  |  |  |  |
