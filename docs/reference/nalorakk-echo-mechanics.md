# Nalorakk 246404: Echo of Nalorakk mechanics from retail video

The Echo lifecycle as retail video shows it. This is the reference for `boss_nalorakk_loa_of_war.cpp` and for the bots'
Echo responses. Spell facts come from DB2 (`dev-tools/wowdb2/bin/wowdb2`); timings and behaviour come from the videos
listed below, with the YouTube time as `mm:ss`.

## Spell data (DB2)

| spell | what |
|---|---|
| 1242860 Echoing Maul | Nalorakk's cast (DB2 cast time 4 s; the in-game tooltip reads 3.6 s), a dummy effect with no target |
| 1242869 Echoing Maul | the mark: a 4 s dummy aura. Its EffectMiscValue is 1242953, the summon of Echo of Nalorakk 247301 |
| 1242887 Echoing Maul | 8 yd Nature damage around the drop point and around every existing Echo |
| 1242976 Echoing Maul | the Echo's own cast (4 s, self) |
| 1243002 Fury of the War God | "commands the Echoes of Nalorakk to charge her position ... collide with the first target encountered casting Echoing Fury ... Any Echo that reaches Zul'jarra triggers Demoralizing Scream. Each Echo remains for one additional Fury of the War God, then vanishes." |
| 1243408 Echoing Fury | a small Nature hit on the player who blocks a charging Echo |
| 1255577 Spectral Slash | a knockback plus a stacking 12 s DoT on players who touch an Echo |
| 1262253 Demoralizing Scream | Physical damage to all players, plus 10% damage taken for 30 s, stacking |

## Observations

| topic | observation | difficulty | evidence |
|---|---|---|---|
| marks per Maul | 3 players | Normal, Mythic+ | B 27:38, 28:38; Sha +19 27:02, 27:28; RaiderIO and Tactyks commentary |
| mark timing | the mark circles appear when the cast starts; the Echo appears when the mark ends, about 5 s after the cast starts | Normal | A 14:13 cast, 14:18 Echo; tooltip "marks players for 4 sec" |
| Mauls per Fury | 2, then Fury about 9-10 s after the second Maul | Normal, Heroic | B: Mauls 27:37 and 28:11, Fury 28:21; Heroic: Mauls 16:53 and 17:26, Fury 17:35 |
| Fury spacing | about 57 s on Normal; 65 s on Mythic+ (Warcraft Logs median 65.0 s; the first Fury at 52.6 s) | Normal, Mythic+ | B: Fury 28:21 and 29:18 |
| Echoes per Fury | 6 at the first Fury, 12 at every later one | all | Sha +19 commentary; B 28:19 |
| charge order | one Echo at a time, about 0.5 s apart; it turns red and leaves a red pool where it stood | Normal, Mythic+ | B 28:23.0-28:25.5; Tactyks "one at a time" |
| Fury length | the channel grows with the Echo count: about 10 s with 6 Echoes, about 20 s with 12 | Mythic+ | Sha +19 cast bar: 10 s at 27:53, 19.1 s at 28:58 |
| charge speed | close to a running player (roughly 5-7 yd/s); players reach the paths easily | Normal | B 28:23-28:27 (no fixed scale in the frames: low confidence) |
| after a block | the Echo goes back to its drop point and turns green again | Mythic+ | Tactyks 11:02-11:04 and commentary |
| after reaching Zul'jarra | the Echo goes back to its drop point, green, within 0.25 s | Normal | B 28:27.5 (red at Zul'jarra) -> 28:31 (green at the drop points) |
| lifetime | an Echo charges at 2 Furies, then vanishes before the next Maul; the cap is 12 | Mythic+ | Sha +19 commentary near 29:41; Kira about 1087 s |
| Maul on existing Echoes | an 8 yd circle shows around every existing Echo at each Maul | Normal | B 28:38, 29:37 |
| blocking | players walk into each charging Echo's path; one player can block many (the tank blocked 9 of 12) | Mythic+ | Sha +19 commentary; guide G "you just walk into them" |
| Zul'jarra | knocked to the middle of the room; the Echoes are dropped near the walls, about 15-25 yd from her | all | RaiderIO, guide G (low confidence on distance) |

The Warcraft Wiki tactics page (https://warcraft.wiki.gg/wiki/Nalorakk_(Den_of_Nalorakk_tactics)) adds: "In Mythic
difficulty, players struck by an Echo are also afflicted with Spectral Slash", so a block on Normal or Heroic costs only
Echoing Fury. Its Spectral Slash text gives a 20 s bleed; the in-game tooltip in the Tactyks video reads 12 s. The page
does not say whether the Echoes charge together or in turn, or what an Echo does after a collision.

Not seen: the Heroic mark count, the exact per-Echo gap with 12 Echoes, Spectral Slash's reach and how often it fires,
and whether an Echo vanishes at its second hit or at the end of the channel.

## Media manifest (untracked)

Files are in `/home/accoleon/wowmidnight-runtime/reference-media/`.

| file | url | sha256 |
|---|---|---|
| den-of-nalorakk-a-a1zlQ8wL5Ak.mp4 (A, Normal follower dungeon) | https://www.youtube.com/watch?v=a1zlQ8wL5Ak | 541c8360206e9167eda8af8dc2dde36e0383e0fe3b0abe9a85a1c27a7b59d9d9 |
| den-of-nalorakk-b-nVNY_9VSfgo.mp4 (B, Normal finder group) | https://www.youtube.com/watch?v=nVNY_9VSfgo | 06d7fc1d919632fc9f605c8955d703f0df23ecbb853f80b5a51ce0f6ed1650a9 |
| den-of-nalorakk-guide-e1-AWoHXfUk.mp4 (G, test-realm guide) | https://www.youtube.com/watch?v=e1-AWoHXfUk | 0e5f5a8ff13966040d295f85d32846468b1c2cb7c728d2e22d78479970b9489d |
| nalorakk-sha19-meled65PKfQ-s1600-e1910.mp4 (+19) | https://www.youtube.com/watch?v=meled65PKfQ | 73c6d133eaa150cb28a75a21cbd8fcb7e8ee15ed0ef234890733ce96ff981dfd |
| nalorakk-tactyks-gNJ-3-6k75A.mp4 (+16 guide) | https://www.youtube.com/watch?v=gNJ-3-6k75A | c1d33f14516e9f8c665489e928937f607355cd0e6c453afc23694772966bd28c |
| nalorakk-heroic-trips-sYsQjbusc_s-s860-e1087.mp4 (Heroic) | https://www.youtube.com/watch?v=sYsQjbusc_s | b1641790d7a2cc4ef7e8e8841874e9fd072b4b5ac54401392444945ac4a87a06 |
| nalorakk-raiderio-WVtcwbnikaw.mp4 | https://www.youtube.com/watch?v=WVtcwbnikaw | 343af21829f18975b0e423affadd7bb3a2e074a33d54677d28dc16581141dee0 |
| nalorakk-sha-quick-xFBWuY24vH8.mp4 | https://www.youtube.com/watch?v=xFBWuY24vH8 | 3e214246aa76c424cc4d5538e9acfc6abd9ffc2af49810c466ce4a6cabd1beca |
| nalorakk-awoo-9Hb6lkKMbU4-s1525-e1684.mp4 (+18) | https://www.youtube.com/watch?v=9Hb6lkKMbU4 | db83fb469ac1acf6afa2e11a331baafd7501e48410e3df62ab595cf5821b4d68 |
| nalorakk-kira-kU_qyFmnBYA-s934-e1093.mp4 | https://www.youtube.com/watch?v=kU_qyFmnBYA | bcd8f44106d24272bbcafc4042d76771c96c0242b05c19e2191ee2ca39ba0783 |
