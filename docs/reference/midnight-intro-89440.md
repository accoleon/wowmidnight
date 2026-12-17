# Protecting the Flank (89440) - retail references

References for the Isle of Quel'Danas bonus objective *Protecting the Flank* (quest 89440, QuestType 3, map
2858, UiMap 2432), rebuilt without a sniff. Objectives: 460276 kill Corrupted Squallfin 244094 x20, 462613 kill
Void Manifestation 244096 x1.

## Sources

- quest_poi / quest_poi_points (world DB): blob 0 is the bonus area polygon, x 11035..11372, y -5052..-4794;
  blob 1 (objective 462613) a triangle (11249,-4967) (11318,-4854) (11214,-4914).
- Wowhead map points for Corrupted Squallfin 244094 (14 points, UiMap 2432), converted through UiMapAssignment
  68736: `world_x = 11966.70 - y%/100*2133.37`, `world_y = -2933.33 - x%/100*3200`. Every point lies inside the
  blob 0 polygon. Wowhead has no Isle of Quel'Danas point for Void Manifestation 244096.

## Video

- <https://www.youtube.com/watch?v=-fPyK9RVJl4> (112 s, Warcraft Quest Guide). Observed from the tracker and the
  frames (`build/video-recon/midnight-intro-89440/`, speech holds only the channel intro):
  - entering the area adds the quest with both objectives shown: *0/20 Corrupted Squallfin slain*, *0/1 Void
    Manifestation slain*; the player is then at map 57.70, 28.52;
  - Corrupted Squallfin: level 80 Humanoid, about 43K health, in dense packs;
  - at 12/20 the Void Manifestation already stands at full health (374K) among the squallfin, beside a large void
    rock, about 46 yd from the player (map 59.33, 30.29); it is not summoned by the squallfin count;
  - Void Manifestation: level 80 Elemental, about 360-374K health, casts *Stifling Echo* and *Enveloping
    Shadows*; killed at map 59.84, 29.88 = world (11329, -4848), the north-east corner of the blob 1 triangle;
    loot Glowing Shrub, Darkened Residue;
  - on the last kill the quest is turned in at once with no NPC: *Protecting the Flank completed. Experience
    gained: 11750. Received 30 Gold, 98 Silver.*; Xal'atath then says *"So good of you and your friends to join
    us, Turalyon. I'd hate for these poor little elves to die all alone."*

## Media manifest (untracked)

| url | file | sha256 | duration (s) | section |
|---|---|---|---|---|
| https://www.youtube.com/watch?v=-fPyK9RVJl4 | /home/accoleon/wowmidnight-runtime/reference-media/midnight-intro-89440--fPyK9RVJl4.mp4 | a8a0ed99dc03d39a64e98b060613955f6acba15497704ad446c23b7617420ad2 | 112.2 | whole |
