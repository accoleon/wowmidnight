# capacity

A quick, repeatable bot capacity measurement on an already-up slice stack. It replaces a hand-driven run
(new characters staged per step, long steps, a retire pass) with one command that takes about 20-25 minutes
and does the same thing every time.

```
tools/capacity/capacity run --slice SLICE [--steps 200,300,...] [--down 300] [--repeat N] [--stage FILE]...
tools/capacity/capacity compare BASE_DIR CANDIDATE_DIR
```

Run base and candidate slices side by side (`capacity run --slice X` twice in parallel); the tool's own work is
one `server info` per second and one `docker stats` per 10 s.

## What `run` does

1. **Config and boot.** In the slice's `configs/bots.d/bots.conf` it sets `Bot.AutoLogin.Min = Max` = the smallest
   step (a small boot pool), `Bot.AutoLogin.Races` (default `1`, Humans start in Elwynn, so the questers share one
   map; `--races`), `Bot.AutoLogin.Classes` (default every Alliance class except 6, Death Knight: `1,2,3,4,5,7,8,9,10,11`;
   `--classes`), `Bot.Perf.Enable = 1`, `Bot.Perf.WindowSeconds = 20`. The worldserver container restarts once
   (`--no-restart` sends a `reload config` instead) and the tool waits for that many enabled roster rows.
2. **Stage** the groups once, one `./stack.sh stage` at a time (parallel stages are refused): by default
   `stages/den7.stage` (seven Den of Nalorakk parties) and `stages/raids-3470-3421.stage` (two raid finder
   raids). The stage name suffix is `--suffix` (letters only) plus a letter per stage (`capa`, `capb`). Staged bots
   sit outside the pool cap; their count is read once and added to every target.
3. **Steps.** Per step the tool writes `Bot.AutoLogin.Min = Max = N` and sends `reload config`. The pool grows its
   roster at runtime (about 11 bots/s) and picks the change up at once, so there is no restart. The tool then:
   waits until the enabled roster rows reach N (a down step needs no wait), waits until the **online quester count
   settles** (`Online players` minus the staged groups: within 1% of N, or grew less than 2% over 20 s,
   `--stable-seconds`, `--stable-growth`; bots stopped on a guide step keep a pool slot and never come online, so the
   Max is not waited for), sleeps `--settle` (10 s), waits for the next BotPerf window row (the boundary), and covers
   `--windows` (default 3) windows. In those windows only it samples `server info` "Update time diff" about once a
   second and `docker stats`; the BotPerf rows (feature `perf`) come from
   `stacks/active/SLICE/logs/worldserver/bots-events.sqlite`.
4. **Ramp down.** `--down` steps (a size not below the last ramp-up step is skipped) show the recovery.
   `--stop-p95 60` ends the ramp up after two consecutive steps whose median-window diff p95 is above it (0 = never;
   one noisy step does not end it). The default steps are 200,300,...,800 (100 apart, the knee of the concentrated
   Human population), 1000, 1200; down 300.
5. **Restart detection.** Each `server info` carries the uptime; an uptime that goes backwards, or a new row in the
   events database's `run` table, means the worldserver restarted. The step is written with `valid` = 0, the run
   stops with an error, and invalid steps are left out of the report table, the crossings and `compare`.
6. **Repeats.** `--repeat N` (default 1) walks the up/down steps N times on the same slice (no reboot, roster kept;
   `repeat` column in `steps.tsv`). The report shows each step's median over the repeats and the range of their diff p95;
   crossings come from the per-step median.

Every step is labelled by what was measured: online and active, never the Max setting (`target` stays in the TSV
only to match steps in `compare`). The diff p95 and p99 are the median over the step's windows (a single 30 s window
can spike), with the largest window shown next to them (`diff_p95_max`, `diff_p99_max`, per-window values in
`window_p95`, `window_p99`). Every log line carries a timestamp, and the report and `run.json` carry the total and
per-phase (boot, stage, up, down) wall time. A full default run takes about 25 minutes.

## Output

`--out DIR` (default `$RUNTIME_ROOT/evidence/SLICE-capacity-STAMP/`): `steps.tsv` (one row per step, rewritten
after each step so an interrupted run keeps its data), `report.md`, `run.json`. The table shows online, active
(questers with a Guide.step.done in the windows + bots on `--instance-maps`), diff p50/p95/p99/max, world_tick
p50/p95 (log2 bucket upper bound, median window), world_maps mean, the top 3 map updates by core share,
ai_update mean and cores, worldserver cores, RSS, and whether the online count settled. Below the
table, the interpolated active and online counts where the diff p95 crosses 17 ms and 50 ms along the ramp up (median-window p95).
`--timer NAME` (repeatable) adds a BotPerf timer to the `timers` column (mean us / cores).

`compare A B` matches steps by (phase, step) and prints A, B and B - A for each key metric plus both
crossings. When a run has repeats, the table adds each side's diff p95 range (lowest-highest, repeat count) and a
`noise` column: `within noise` when the two ranges overlap, `differs` when they do not. Invalid steps are listed
under the table and not compared.

## Limits

- Every run needs a fresh database (a new slice, or `./stack.sh reset-db SLICE` and `up`): a slice that already holds staged bots besides the five its template database
  carries (Keelor, Vpdkrune, Vpdkrunf, Lumenhald, Kalvin) is refused (`--force` overrides), because they would log
  in again at the restart and the stage names would collide.
- The run leaves the slice conf at its last step's Max and Perf on.
- The measurement is slice-wide: other load on the host moves the diff (use the same host state for A and B).

Offline test: `tools/capacity/tests/selftest.sh` (fake observe, stack.sh and docker; no stack, no model).
