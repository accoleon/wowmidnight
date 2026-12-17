# Scarlet Halls (map 1001): what opens the doors

The doors on the dungeon's path that the bots depend on, what opens each one on retail, and what the
TrinityCore tree does today.

| door | spawn | position | between | retail trigger | TrinityCore today |
|---|---|---|---|---|---|
| 212160 `Doodad_TolBarad_Gates_024` | 239545 | 946.4 535.9 13.6, state 1 (closed) | the Training Grounds (Commander Lindon 59191, 8 Master Archer 59175) and the tunnel to Houndmaster Braun 59303 | **Commander Lindon's death**: the gate's two leaves start swinging open within about 1 s of his death and stand open about 1.5 s after it | nothing opens it: no `doorData` entry in `instance_scarlet_halls`, no SmartAI on Lindon or on the door, no `creature_text` for Lindon |
| 210097 | 239547 | 1040.3 509.7 13.5, state 1 (closed) | Houndmaster Braun's hall and the way to the Athenaeum | not observed in the videos; the guide and video 3 say Braun's hounds turn on the Scarlet Guardian 59299 line blocking the passage after Braun dies | nothing opens it; Braun, the Obedient Hound 59309, the Scarlet Guardian 59299 and Sergeant Verdone 59302 have no script |
| 210480 Herod's door | 239546 | 1175.0 444.0 13.5, state 0 (open) | Armsmaster Harlan's entrance | encounter door | `doorData`: `DATA_ARMSMASTER_HARLAN`, `OpenWhenNotInProgress` |

## Observations

- **Video 2** (`Sj4x4Ma_xHM`, no commentary, MoP Classic full clear): from 233 s to 235.5 s the party fights
  Commander Lindon in front of the middle arch and the double gate is shut. At 236.5 s Lindon dies ("Scarlet
  Crusaders slain: 11/50", the nameplate turns grey) and the gate leaves have started opening; at 238 s the
  gate is fully open. At 242 s the player walks through it into the corridor toward Braun. The Master Archers
  all died before Lindon.
- **Video 1** (`NFTCQoC-zGg`, commentary): the training ground is crossed behind an archery target shield;
  Lindon yells "Blades at the ready men!" (broadcast_text 58181), "Another down. Do not relent!" (58175) and
  "Keep firing! Let none escape!" (58174). At 01:53 in the video's own timer the party walks through the open
  double gate to Braun. The moment of opening is cut.
- **Video 3** (`r9a9QRC4gpU`, a Challenge Mode commentary): "Commander Lindon and his master archers and we
  kill him." An alternative it mentions, resetting Lindon to respawn the archers for mob count, still ends
  with his death. After Braun dies the hounds "eat through that barricade of shielded guys blocking the door".
  The group is in the corridor past the gate by 54 s.
- **Icy Veins** (MoP Classic guide, PDF) and **Wowhead** (the MoP Classic guide body is rendered by script and
  was not readable; the object pages for 212160 and 210097 return 404; the npc pages for 59191 and 59303 have
  no comments) say nothing about the doors.
- **LoA-Pandaria** (`third-party-cores/LoA-Pandaria-Playerbots`, a 5.4.8 core; an emulator, not retail
  evidence) scripts the same: `GO_COMANDER_LINDON_EXIT = 212160` is a passage door of `DATA_COMANDER_LINDON`
  (closes when Lindon enters combat, opens on his death); `GO_HOUNDMASTER_BRAUN_EXIT = 210097` is a passage
  door of Braun's encounter; Braun's script also closes 212160 while he is in combat.

## Media manifest (untracked)

| file | url | sha256 |
|---|---|---|
| `reference/media/scarlet-halls-NFTCQoC-zGg.mp4` | https://www.youtube.com/watch?v=NFTCQoC-zGg | fd2cfd92e35f238920ae909712d7a18576b492a9e77d8e6e9416fe93a1335847 |
| `reference/media/scarlet-halls-Sj4x4Ma_xHM.mp4` | https://www.youtube.com/watch?v=Sj4x4Ma_xHM | 2cdff785a38792baf5328ee25735396d741adf0904f506be495ba8fa9bd05615 |
| `reference/media/scarlet-halls-r9a9QRC4gpU.mp4` | https://www.youtube.com/watch?v=r9a9QRC4gpU | 6c7bff733a476cac5cc9a2a73d73bb04e5ed0aec0aa782da31d0d5fa8d1e9b5c |
| `reference/media/scarlet-halls-Sj4x4Ma_xHM-gate-233-236.jpg` | frames 233, 234.5, 235.5, 236.5 s of video 2 | d9a61e3876e9a130667d250d05b8e2f10db769e08ededb316e6cf5e2e23fea19 |
| `reference/media/scarlet-halls-Sj4x4Ma_xHM-gate-238.jpg` | frame 238 s of video 2 | a787bf960ffc52fa71465a6fe68c32b0bf50d3942080b163af24ce3bb5ba5940 |
