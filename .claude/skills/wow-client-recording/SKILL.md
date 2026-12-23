---
name: wow-client-recording
description: Record a video of the headless game client - a full LFG/LFR dungeon or raid run, a staged boss, or any scene - as a 60 fps h264/h265 mp4, from one take file and one command (`tools/take/take run`). Use when asked to record, film or capture a video of a run, boss, quest or scene.
---

# Recording a video from the headless client

A take is one take file and one command: `tools/take/take run <file> [--slice NAME]`. The file is a stage file
(the `wow-bot-staging` skill) plus a `take` block (`tools/take/take validate --help`). The run stands up or
restages the client slice at the take's resolution and frame rate, seeds the recording UI, launches the client on
the camera character, confirms the self-bot, records, queues (`content queue`), waits for the end signal, stops,
copies the take to `$RUNTIME_ROOT/evidence/<set>/`, trims it to the signal plus the margin and runs `take check`.
Nothing is typed by hand: no console line, `/run` or click. A recording is a `wow_slice` run.

## The take file

```
include library/.../roster.stage        # or `stage <path>`; a full finder run needs only the camera

bot Taketank human male warrior protection
  level 15

party Taketank
  camera Taketank

take
  video 3840x2160 60 hevc
  camera Taketank view party
  content queue 12 tank
  start in-world
  stop run-end +5
  name stockade-full-run
  evidence stockade-video
```

| line | meaning |
|---|---|
| `video <W>x<H> <fps> <codec>` | default `3840x2160 60 hevc` |
| `camera <Name> [view raid\|party\|close]` | the client's character; it matches the stage file's `camera` line, or the run adds that line to the block that lists the member; the view is a preset in `tools/client-ui/recording/views.txt` |
| `content staged` | the camera's `party`/`raid` block places the group (`finder`, `instance`, `cleared`) |
| `content queue <dungeonId> [tank\|healer\|damage]` | the camera is alone in a `party` of one and joins the finder through `.bots lfg join`; the slice's pool bots fill the group (`bots N`, default 8) |
| `content hunt <questId> <zone>` | the camera takes a Prey hunt from the Hunt Table and plays it to the turn-in |
| `content quest <questId> [route "<guide>" step <N>]` | the camera plays one quest; with a route it starts on that guide step |
| `start in-world \| before-pull` | `before-pull` starts once the camera stands in the instance; staged content only |
| `stop run-end [+S] \| kill <DungeonEncounter id> [+S] \| seconds <N>` | the end signal (`tools/telemetry/telemetry <slice> wait`), then the margin (default +5) |
| `stop hunt-end\|turn-in [+S]` | ends when the hunt, or the quest of `content quest`, is turned in |
| `name`, `evidence`, `bots`, `timeout` | the take's label, its evidence set, the pool size, the end-signal timeout (3600 s) |

A new attempt at a hunt or quest uses a fresh character name: a restaged character keeps its quests, and a hunt is
once a week per character.

* A full finder run: a tank at the content's level alone in its `party` block with `camera`, and `content queue`.
* A staged boss: the encounter's reference `.stage` (`tools/wcl-ref/wcl-ref show <encounter>`), a roster member as
  `camera` (any role), `view raid`, `content staged`, `start before-pull`, `stop kill <DungeonEncounter id> +5`.
* The run itself is organic: the finder or the stage forms the group and the bots play their guide.

## When a phase fails

`take run` stops with exit 1 and names the phase, its command and its output; it never improvises, and neither does
the run that called it. Fix the cause, then `take resume <slice>`. `take retake <slice>` records again on the same
slice; `take status <slice>` lists the phases. A bot route that never reaches its end signal is a route defect
reported with its telemetry, not a tool defect. A step the tool cannot do is reported as a gap in the tool.

## What the tools guarantee

* **The camera.** A stage file's `camera <Name> [self|manual]` line puts that member on the client's game account
  before its first login and clears its deserter and dungeon cooldown auras; the client's login takes the character
  over with its group seat, and the bot AI plays it (`self`, the default) 5 s after it is in the world. Stage before
  the client connects.
* **The recording UI** (`./client.sh <slice> ui-seed <Name> --view V`): the built-in damage meter with Damage Done
  and Healing Done windows under the raid frames, the Edit Mode layout `recording`, the camera view, and
  `latestSplashScreen` above every splash id, so the What's New panel does not open. The layout is changed only in
  `tools/client-ui/recording/`, never by moving windows during a take; `.wth eval` on a UI frame taints the meter.
* **The character.** `launch --character <Name>` selects it through the secure carrier; `enter-world` exits 1 when
  another character comes online.
* **The meter.** `record start` clears its sessions through `.wth do meterreset`. The client answers no `.wth`
  request during a boss encounter, so a take starts before the pull.
* **The check.** `tools/take/take check <video>` refuses a frame rate under 0.97 x the requested one, missing,
  frozen or stale meter windows, the What's New panel and Edit Mode. A take is reported or published only after it
  passes. A take cut after the first pull is checked with `--mid-run`, which cannot see stale names.

## The end signal

The run's own book closes the dungeon on the final encounter's killing blow: `Group.run.end` with `ended_by`
finished (`done` = `total`) a few seconds later, or `finder_complete` when a real player is in the group.
`telemetry <slice> wait run-end` returns on either; `wait kill <DungeonEncounter id>` returns on a boss's kill row.
`wait pull` returns only when the pull closes.

## Viewpoint camera (only when asked for)

An outside camera is a hand recipe: the client character is a GM outside the group (`.gm on`, `.gm visible off`) and
`.bots view <bot>` puts its camera on the bot (`Player::SetViewpoint`); `BotMgr` teleports the observer onto every
map the bot enters, and `.bots view off` ends it. It hides the followed bot's party and raid frames. The all-bot
party queues itself (`Bot.Dungeon.QueueWithoutPlayer = 1`, `Bot.Dungeon.DungeonId`); set `QueueWithoutPlayer` back to
0 right after the stop signal, or the party re-queues and the camera follows it into the next run.

## Costs

| take | MB per minute |
|---|---|
| 4k60 hevc_nvenc 45M | about 117 (a whole Stockade run: 3.4-3.8 GB) |
| 4k60 h264_nvenc 45M | about 169 |
| 1080p60 NVENC 12M | about 90 |

Software encoders cannot keep up at 1080p60 or 4k60. The take in `stacks/active/<slice>/client-evidence/` is reaped by
`./stack.sh rm`; the copy under `$RUNTIME_ROOT/evidence/<set>/` stays. Publishing a take is the `wow-upload-youtube`
skill.
