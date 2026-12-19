# capacity

A quick, repeatable bot capacity measurement on an already-up slice stack. It replaces a hand-driven run
(new characters staged per step, long steps, a retire pass) with one command that takes about 15-20 minutes
and does the same thing every time.

```
tools/capacity/capacity run --slice SLICE [--steps 300,500,...] [--down 900,300] [--stage FILE]...
tools/capacity/capacity compare BASE_DIR CANDIDATE_DIR
```

Run base and candidate slices side by side (`capacity run --slice X` twice in parallel); the tool's own work is
one `server info` per second and one `docker stats` per 10 s.

## What `run` does

1. **Config.** In the slice's `configs/bots.d/bots.conf` it sets `Bot.AutoLogin.Min` = the largest step,
   `Bot.AutoLogin.Max = 1`, `Bot.Perf.Enable = 1`, `Bot.Perf.WindowSeconds = 30`.
2. **Restart** (`--no-restart` to skip). The worldserver container restarts so the pool creates the roster: bots
   are created only at startup (`BotPoolMgr::Initialize` -> `EnsureMinimumRoster`: level 1, class-balanced,
   rotating Alliance races). A reloaded `Bot.AutoLogin.Min` creates nothing, it only logs a shortfall, so a
   slice whose roster is smaller than the largest step needs the restart. The tool waits for that many enabled
   roster rows (`observe SLICE pool`). `--no-restart` fails when the roster is too small.
3. **Stage** the groups once, one `./stack.sh stage` at a time (parallel stages are refused): by default
   `stages/den7.stage` (seven Den of Nalorakk parties) and `stages/raids-3470-3421.stage` (two raid finder
   raids). Staged bots sit outside the pool cap; their count is read once and added to every target.
4. **Steps.** Per step the tool sets `Bot.AutoLogin.Max = N`, sends `reload config`, waits until the quester count
   (`Online players` minus the staged groups) is within 1% of N (`--converge-timeout`), and measures after
   `--settle` seconds (default 60) from the change: it waits for the next BotPerf window row (the boundary), then
   covers `--windows` (default 2) windows. In those windows only it samples `server info` "Update time diff"
   about once a second and `docker stats` for the worldserver; the BotPerf rows (feature `perf`) come from
   `stacks/active/SLICE/logs/worldserver/bots-events.sqlite`.
5. **Ramp down.** `--down` steps (a size not below the last ramp-up step is skipped) show the recovery.
   `--stop-p95 60` ends the ramp up when two BotPerf windows in a row have a diff p95 above it (0 = never).

A step takes about `max(settle, convergence) + boundary wait (0-30 s) + windows x 30 s`, roughly 2-2.5 minutes at
the defaults; the default 7 up + 2 down steps take 15-20 minutes plus the boot, creation and staging.

## Why the step timing is what it is

`BotPoolMgr::Update` reads the config again every `ROSTER_RELOAD_MS` = 30 s (`ReloadPoolConfig`) and reconciles
the online set every `RECONCILE_INTERVAL_MS` = 5 s. `Reconcile` has no per-pass login limit: all missing bots of
the first `min(Max, enabled)` roster rows are logged in in that one pass, and a bot past a lowered Max is logged
out (`over_max`) in it. So a change takes effect within 30-35 s, and the login burst after it is a few seconds of
queued logins plus world-thread load, which the 60 s settle covers; a login that produces no player is judged
after `LOGIN_GRACE_MS` = 30 s and retried after `LOGIN_RETRY_MS` = 15 s, 6 failures park the bot. The tool therefore
waits for the measured count, not for a fixed time.

## Output

`--out DIR` (default `$RUNTIME_ROOT/evidence/SLICE-capacity-STAMP/`): `steps.tsv` (one row per step, rewritten
after each step so an interrupted run keeps its data), `report.md`, `run.json`. The table shows online, active
(questers with a Guide.step.done in the windows + bots on `--instance-maps`), diff p50/p95/p99/max, world_tick
p50/p95 (log2 bucket upper bound, median window), world_maps mean, the top 3 map updates by core share,
ai_update mean and cores, worldserver cores, RSS, and whether the step reached its quester count. Below the
table, the interpolated active and online counts where the diff p95 crosses 17 ms and 50 ms along the ramp up.
`--timer NAME` (repeatable) adds a BotPerf timer to the `timers` column (mean us / cores).

`compare A B` matches steps by (phase, step) and prints A, B and B - A for each key metric plus both
crossings.

## Limits

- Use a fresh slice per run: a slice that already holds staged bots is refused (`--force` overrides), because
  they would log in again at the restart and the stage names would collide.
- The run leaves the slice conf at its last step's Max and Perf on.
- The measurement is slice-wide: other load on the host moves the diff (use the same host state for A and B).

Offline test: `tools/capacity/tests/selftest.sh` (fake observe, stack.sh and docker; no stack, no model).
