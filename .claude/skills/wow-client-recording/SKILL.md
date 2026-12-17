---
name: wow-client-recording
description: Record a video of the headless game client - a full LFG/LFR dungeon or raid run, or any scene - as a 60 fps h264/h265 mp4 in a client slice. Use when asked to record, film or capture a video of a run, boss, quest or scene.
---

# Recording a video from the headless client

A recording is a `wow_slice` run. The client slice's compositor output is the video: `client.sh record`
captures it with `wf-recorder` on the GPU's NVENC encoder, inside the client container, with no window anywhere.

## Defaults (when the request names none)

| knob | default | how |
|---|---|---|
| resolution | 3840x2160 | `CLIENT_RESOLUTION=3840x2160` at `./stack.sh new` |
| frame rate | 60 fps | `CLIENT_MAXFPS=60` at `./stack.sh new`; `record start --fps 60` |
| codec | hevc (h265), NVENC | `record start --codec hevc` |
| bitrate | 45M at 4k, 12M up to 1080p | `record start` picks it from the resolution |
| overlay | none | `./client.sh <slice> launch --no-harness` |
| meters | Damage Done and Healing Done windows of the built-in damage meter down the left side under the raid frames | `./client.sh <slice> ui-seed <camera character>` before it logs in; see *The meters* |
| camera | the self-bot tank: the client's own character, in the tank role, is driven by the bot AI as a group member, so the video shows the tank's own view, party/raid frames and meters; a roster camera is `./client.sh <slice> camera <character>` | see *The camera* |
| start | the moment the character is in the world, before the group finder opens | `record start` right after `launch`, before `enter-world` |
| stop | 5 s after the final boss dies | see *The end signal* |

## The full-run recipe (e.g. "record a video of a full LFG Stockade run")

```bash
CLIENT_RESOLUTION=3840x2160 CLIENT_MAXFPS=60 ./stack.sh new <slice> --bots <party fill> --with-client
./client.sh <slice> ui-seed <camera character>   # meters, layout, no What's New popup (see *The meters*)
./client.sh <slice> launch --no-harness
./client.sh <slice> screen --wait-for character-list
./client.sh <slice> record start --codec hevc
./client.sh <slice> enter-world                   # the selected character must be the seeded one
# GM console: .bots self on <character>  (the camera character becomes a bot-driven party member)
# client: open the group finder, type Specific Dungeons for a named dungeon (else Random), Find Group
# the bots fill the party through the finder; the bot AI answers the proposal and plays the run
# wait for the end signal, then 5 s
./client.sh <slice> record stop --name <dungeon>-full-run
# GM console: .bots self off <character>
```

* The run itself is organic: the finder forms the party and the bots play their guide. GM commands only make
  and move the camera, never stand in for the run.
* A deserter or dungeon-cooldown aura on the camera character is removed with `.unaura <id>` before queueing; the run's `## Staging` block lists that `.unaura`.
* The camera character needs a level and a spec the dungeon's finder accepts; the bots seat by guid order
  (the `wow-bot-commands` skill).
* The finder's type resets to Random on every client launch. A specific dungeon's checkbox can sit below the
  visible list; `/run for _,id in pairs(LFDDungeonList) do LFGEnabledList[id]=nil end LFGEnabledList[<id>]=true`
  selects it (the line shows in the video's chat), then Find Group needs a real click.
* The Stockade (finder dungeon 12) completes end to end; a dungeon whose bot route does not finish makes a
  video that never reaches its end signal.
* `record status` reports a recorder's age and file size. The take is a mkv until `record stop` remuxes it to
  mp4 beside it, so a crashed recorder still leaves a playable file.
* The take lives in `stacks/active/<slice>/client-evidence/`, which `./stack.sh rm` reaps: copy it to
  `$RUNTIME_ROOT/evidence/<set>/` first, and report its path, size, and ffprobe duration and packet count.
  A take trimmed to the end signal is a `-c copy` cut (`ffmpeg -i in.mp4 -t <s> -c copy out.mp4`).
* Publishing a take is the `wow-upload-youtube` skill.

## Starting fast

The slice and its worldserver are ready about 2 minutes after `./stack.sh new`. Everything after that is
the run's own steps, so:

* The run's `Bot.*` keys go in before the first boot: `./stack.sh new <slice> --no-start ...`, edit
  `stacks/active/<slice>/configs/bots.d/bots.conf`, then `./stack.sh up <slice>`. On a running slice a key
  changes with `tools/observe/observe <slice> console 'reload config'`, not with a restart.
* `./stack.sh new ... --with-client --launch` starts the client in the same call, so its start-up overlaps the
  bot staging. Run `ui-seed` before that launch, or relaunch after it.
* `screen --wait-for character-list` and `--wait-for in-world` read the client's connection (the world socket held,
  `characters.online`), so they answer within a second at any resolution; the other states are read from the frame.
* Staging goes in as one batch: the console lines piped through `./stack.sh console <slice>` in a single
  command, or one SQL file applied with the worldserver stopped. Never one tool call per line.

## The camera

**Self-bot tank (default).** `.bots self on [name]` hands a logged-in client's character to the framework's bot
AI: the server takes its movement (`Player::SetClientControl` off, kept off across fears and world ports),
the finder sees it as the waiting player and fills the party around it, and inside the run it is a party bot
that heals, tanks or fights and dodges mechanics like the others. The client still renders and records it.
`.bots self off` (or the client logging out) hands it back. Seen in a take: "Can't do that while moving"
when a cast meets a server spline, "You are now Away: AFK", and the talent manager re-applying its build.
The camera character queues as tank (a tank spec at the content's level and item level); a request that names
only bots, or a raid, still uses the self-bot tank.

**Staged raid or party (a stage file's roster).** The camera is any roster member, of any role, or the self-bot.
`./client.sh <slice> camera <name>` logs it out (`.bots logout`), moves it to the client's game account
(CLIENT_ACCOUNT_ID; skipped when it is already there), seeds it, launches the client, picks it, enters the world and
runs `.bots self on <name>`. The group keeps the roster's size (25 in raid finder); no member is added.

**Viewpoint camera (only when asked for).** When a request asks for an outside camera: the client
character is a GM outside the group (`.gm on`, `.gm visible off`) and `.bots view <bot>` puts its camera on
the bot (`Player::SetViewpoint`, as Mind Vision does); `BotMgr` teleports the observer onto every map and
instance the bot enters and re-attaches, and `.bots view off` ends it. It hides the followed bot's party and
raid frames. The all-bot party queues itself (`Bot.Dungeon.QueueWithoutPlayer = 1`,
`Bot.Dungeon.DungeonId`); set `QueueWithoutPlayer` back to 0 right after the stop signal, or the party
re-queues and the camera follows it into the next run.

## The meters

Every take shows the built-in damage meter with two windows, Damage Done and Healing Done, from the first frame in
the world to the stop, unless the request says otherwise.

* `./client.sh <slice> ui-seed <camera character>` gives the camera character the layout before it logs in
  (`tools/client-ui/seed`, its files in `tools/client-ui/recording/`): the meter on (`damageMeterEnabled` 1), Damage Done
  under the raid frames and Healing Done under it, the Edit Mode layout `recording`, and `latestSplashScreen` set so
  the What's New popup does not open. It writes the character's client files and the slice's account data rows,
  so any character works, a bot character included. A character is seeded while it is logged out: the client
  reads these files at login and writes them back at logout.
* `ui-seed` writes under the game account the client logs in with and records `<name> <account>`, so it holds
  whether it runs before or after the account move; `enter-world` warns and `record start` refuses (`--force`
  overrides) when the online account differs from the seeded one.
* `record start` refuses until `ui-seed` has run on the slice (`--force` overrides), and `enter-world` warns when
  the character that came online is not the seeded one.
* The layout is changed only by editing `tools/client-ui/recording/` (or seeding from a character arranged in Edit
  Mode and saved), never by moving windows during a take. `.wth eval` on a UI frame taints the meter: its windows
  freeze and an AddOns-errors popup covers the take.
* A screenshot from the first pull shows both windows filling. A take whose meters are missing, frozen or covered by
  a popup, or that shows Edit Mode or a window over the raid, boss or player frames at any point, is recorded again;
  stills from every stage of each boss fight are checked for both before the take is reported or published.

## The end signal

The run's own book closes the dungeon on the final encounter's killing blow: the slice's bot events log a
`Group.lead.drive` row with `result` ending (`ended_by` finished) on the same tick as the final boss's
`Group.pull.kill` row, and `Group.run.end` (`ended_by` finished, `done` = `total`) 5 s later
(`tools/telemetry/telemetry <slice> ...`). Stop the recording 5 s after the kill row. A run with a real
(non-bot) player in it ends instead with `Group.run.end` `ended_by` finder_complete, about 0.4 s after the kill.

## Measured costs

| take | MB per minute |
|---|---|
| 4k60 hevc_nvenc 45M | about 117 (a whole Stockade run: 3.2-3.7 GB) |
| 4k60 h264_nvenc 45M | about 169 |
| 1080p60 NVENC 12M | about 90 |

Software encoders (libx264, libx265) cannot keep up at 1080p60 or 4k60; `record start` falls back to one only
when the container has no NVENC encoder, and says so.
