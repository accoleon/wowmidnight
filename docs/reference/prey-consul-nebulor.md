# Prey hunt: Consul Nebulor (Nightmare), measured from a retail video

Source: https://www.youtube.com/watch?v=L41ItOLfr4M, 7:50, one continuous hunt by a level 90 Hunter with a pet.
The table shows "Hunts Available 12/12", the weekly cap before the Coiled Isle season, so torments and rewards are the
earlier season's. File: `$RUNTIME_ROOT/reference/media/prey-consul-nebulor-nightmare-L41ItOLfr4M.mp4` (sha256 beside it).
Times are video time; frames were sampled every 0.5 s (cast bars), 1 s (health) and 3-5 s (progress).

## Course of the hunt

| time | seen |
|---|---|
| 0:14 | the orb outside takes the player down into Astalor's Sanctum |
| 0:16 | bar "Hunts Available 12/12" over the Hunt Table |
| 0:20 | the map: three targets in each of four zones, tooltip "Consul Nebulor / Difficulty: Nightmare" |
| 0:24 | accepted: "Prey: Consul Nebulor / Nightmare Difficulty / Travel to Eversong Woods to begin the hunt"; the table's bar reads "Hunt in Progress" |
| 1:42-2:03 | red crystal used, Minor Coalesced Anguish fought and killed |
| 2:33 | area banner of the world quest "Prey: Endurance Hunter" |
| 2:51 | cast "Attempting to Disarm Trap" |
| 2:55-2:57, 3:15, 3:21, 4:30, 5:03, 5:12, 5:51 | "+Hunt Progress" over the player with a red drop icon |
| 3:42-4:12 | the world quest's chase; it completes at 4:15 |
| 4:48 | "Ambushed!", while fighting Twilight creatures |
| 5:03 | the ambusher escapes: "I'll feast on you. Just wait." |
| 5:54 | "The crystal burns in your Prey's direction / Open map to view location": progress is full |
| 6:19-6:28 | red beam at the crystal, player beside it; the ground turns red |
| 6:30 | Consul Nebulor targetable at 100% |
| 7:15 | "Consul Nebulor slain: 1/1"; the quest log shows "Click to complete quest": no turn-in NPC |
| 7:21 | rewards: Preyseeker's Champion Chest, Coffer Key Shards, Champion and Hero Dawncrest, Preyseeker's Journey |
| 7:27 | Great Vault slot message "Complete 2 World Activities" |

From entering the zone to full progress: about 4.5 min with at least seven progress events, one of them the survived
ambush. The sampling can miss events, and the video shows no amounts.

## Ambush (4:48-5:05)

1187 K at 96%, so about 1.24 M maximum. Say lines in the frame: "I will devour you!" (the ambusher) and "No... Xal'atath..."
(speaker not read). Umbral Beam (interruptible, seen from 4:51.0 at a third of the bar to 4:52.5), Void Curse 4:55.0-4:57.5
and from 4:59.9, cut short at 5:02 by Fallback (not interruptible, 2 s, 5:02.4-5:04.4), then gone. Health 63% at 4:59.

## Final fight (6:30-7:14, 44 s)

Maximum health 2065 K.

| cast | start | length | interruptible |
|---|---|---|---|
| Void Curse | 6:32.0, 6:38.9, 6:47.8, 6:51.5, 7:01.4, 7:03.7 | 2.5 s | yes: cut at 6:33.8 and 7:01.5 |
| Gravity Well | 6:41.8, 6:55.2, about 7:11 | 2 s | no |
| Null Beam | 6:44, 6:57.6 | about 2.5 s, follows Gravity Well at once | no |

Gravity Well repeats after 13.4 s and about 16 s; the first comes 12 s into the fight. Each leaves a dark circle that
stays: three are on the ground at 7:15.

## Spell ids

Matched by name and cast time in the client data: Void Curse 1255701 (2.5 s), Gravity Well 1255851 (2 s; 1285936 has the
same data), Null Beam 1255822 (2 s; the bar was seen for about 2.5 s), Umbral Beam 1255885 (2.5 s), Fallback 1241601
(2 s, "Your Prey retreats from battle"). 1255819 and 1255884 are the instant targeting halves of the two beams.
Not seen in the video: Umbral Beam in the final fight; Gravity Well and Null Beam in the ambush (17 s long).
