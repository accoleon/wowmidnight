---
name: wow-mplus-ref
description: Retail Mythic+ runs that carry a video and a Warcraft Logs fight, stored as one offline pair on one clock - spec rotations from the stored players' casts, BotInstanceController routes and planning from the route key, boss pull times and the video, dungeon fidelity from spawns, enemy forces and abilities. Read before using a retail Mythic+ run as reference for a rotation, a route or a dungeon's behavior.
---

# mplus-ref: a retail Mythic+ run with its log and its video

`tools/mplus-ref/mplus-ref` (uv script; `--help` per command; `tools/mplus-ref/README.md`). raider.io knows the run and its
video; Warcraft Logs holds the combat log; the tool joins them and stores the pair under `docs/reference/mplus/<dungeon>/<run id>.json`
(git, players as `Class-Spec n` labels, no character name) with the Warcraft Logs fight in `docs/reference/wcl/` and the video windows in
`$RUNTIME_ROOT/reference/media` (outside git).

## Find and save

```bash
T=tools/mplus-ref/mplus-ref
$T find den-of-nalorakk --pages 3            # runs with a video: key, videos, the log (code#fight or "no log"), route key
$T find den-of-nalorakk --wcl-key 2 --players 10   # low keys: the best runs of the players Warcraft Logs ranks at +2
$T save 26582959                             # the run, the log through wcl-ref export --store, every video window
$T save den-of-nalorakk --best 3 --video none
$T list; $T show 26582959; $T path 26582959 --file video
```

The listing is the top keys by score and ends at page 100; low keys come from `--character` or `--wcl-key`. A run with a video and no
log is reported as `no log`. Twitch VODs expire: save the video soon after `find`. The calls are slow on purpose (raider.io 6 s,
Warcraft Logs 3 s between live requests; cached after the first); never loop `find` over many pages in parallel.

## Three uses

- **Spec rotations.** The stored fight is a `wcl-ref` reference of encounter 12825 at `dungeon-mythic-plus`: `wcl-ref players 12825
  --difficulty dungeon-mythic-plus --ref CODE#FIGHT` (stats, talents, item level) and `wcl-ref casts 12825 --ability ID --ref ...` give each
  spec's casts per minute; `show` names the run's roster and the video's player (`pov`). The rotation itself is the `wow-spec-recon` and
  `wow-rotation-dsl` skills.
- **Routes and planning.** `route_key` names the run's Mythic Dungeon Tools route (the route itself is not exposed); `pulls` give each
  boss pull in fight time and per-video time, and `enemies` the pack kills with their enemy forces and times. A bot run's pull order,
  timing and forces compare against them (`BotInstanceController`, `wow-bot-framework`).
- **Dungeon fidelity.** `wcl-ref spawns 12825 --difficulty dungeon-mythic-plus --ref CODE#FIGHT` counts enemy NPCs per minute;
  `wcl-ref events` reads an ability's events in the run. The video answers what the log cannot (positions, patrols, phases): cut it
  with `wow-video-recon` at the fight time `show` converts to video time (`file time = fight time + video_s_at_fight_start -
  media.video_s_at_file_start`).

Our parties are measured against a stored run with the `wow-mplus-compare` skill.

## Limits

The run's key level is the key of the retail group, not the bots' +2: scale what is read from it (the spec rotation and a pack's
pull order carry over, health and damage do not). raider.io video offsets agree with the log within about a second.
