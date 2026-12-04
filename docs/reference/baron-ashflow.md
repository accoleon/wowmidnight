# Baron Ashflow (192274) - how a player engages and kills him

Quest 66112 Always Be Crafting, objective item Primal Molten Core, The Waking Shores (map 2444, the cave
south-east of Wingrest Embassy, map coordinates 73, 33).

## Sources

- Retail gameplay video, 116-128 s (the fight and the loot), read frame by frame. No speech or text matters here,
  so the speech/OCR pipeline was not run.
- World DB: `creature` guid 99023666 at (3618.57, -1162.92, 138.735), spawntimesecs 120;
  `creature_model_info` display 107780: BoundingRadius 3.73142, CombatReach 5.
- Live bot telemetry: liquid 1174 (magma flag, SpellID Lava 372339, 8% max health a second) with its surface at
  139.25 over the spawn; a bot at about (3613.8, -1169.3) stands dry.

## Observations

- The baron stands still inside the small molten pool under the lavafall, on his spawn, for the whole fight.
  He never leaves the pool to chase the player.
- A level 18 melee player walks across the veined rock floor to the edge of the pool, about 3-6 yd south of
  the baron, and fights in melee from there. The player steps clear of the orange swirls the baron puts on the
  floor.
- The player's health stays full for the whole fight and the loot, with no Lava debuff. The veined rock floor
  is not damaging; only the pool under the lavafall is.
- With CombatReach 5, melee reaches about 7.8 yd from the spawn, so the dry floor at the pool's south edge is
  inside melee range.

## Media manifest (untracked)

| url | file | sha256 | duration (s) | section |
|---|---|---|---|---|
| https://www.youtube.com/watch?v=T5LKIYI9Sa0 | /home/accoleon/wowmidnight-runtime/reference-media/baron-ashflow-T5LKIYI9Sa0.mp4 | bd8d56c8871ca59dca949cc88409d9836203d12caef36e3888814c00ac6acb15 | 163.9 | whole |
