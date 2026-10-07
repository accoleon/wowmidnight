# Item 349 — a dead compositor must not read as a slow login (2026-10-06)

One measured environmental fault inside item 348's acceptance — a sway that segfaulted mid-session —
turned a healthy-looking `status` line into a 150-second lie.  This round made liveness something only
a running compositor can answer, put the question in front of `launch` instead of behind it, and gave
the answer back in full: an offline guard, an enforced trap record, and a live acceptance that kills
the compositor and watches all of it.

## What the item asked

`launch` must tell a **dead compositor** from a **slow login**, and `status` must stop calling a dead
one healthy.  The measured state (2026-10-06, slice `slice-screencap`, during item 348's acceptance):
after sway segfaulted the client container stayed **Up** and `./client.sh <slice> status` still printed
`compositor: 0 globals, ipc ok` — the socket *file* exists, so `ipc ok` was never liveness — and the
`launch` that followed burnt its whole 150 s wait to report only `NOT logged in`.  Wanted: a
compositor-liveness probe (a Wayland registry round-trip, the `sway` process, or the globals count
`status` already reads) so `launch` fails in seconds naming the cure (`./client.sh <slice> restart`
re-runs the entrypoint) and `status` prints the dead state.

## The decision: liveness is a round-trip, not a file

The socket files `wayland-1` and `sway-ipc.<uid>.<pid>` live in the bind-mounted runtime dir
(`/state/xdg`), so they outlive the process that made them — that is the whole trap, and it is why
every file-existence probe in the stack agrees the client is fine while nothing can draw.

Of the item's three candidate probes, the **IPC round-trip** is the authority: `swaymsg -t get_version`
over the compositor's own socket answers in ~10 ms when it is alive and prints `Unable to connect to …`
with a non-zero exit when the socket is stale.  The `sway` **process** alone was rejected — this stack
has already paid once for exactly that shape (`client.sh`'s `inputd_ready` matched a SIGKILLed
**zombie** for two days, 2026-10-03, docs/client-input-isolation.md) — and the **globals count** is
kept as the number the verdict quotes rather than as the test, because it is what the old line showed
and what a human reads: `wayland-info` advertises **48** interfaces on a healthy client and **0** on a
dead one.

Where the question is asked, and why there:

* `launch` probes **before** it starts the launcher, and before the launcher's own prerequisites, so a
  dead compositor costs seconds and no Config.wtf rewrite.  The grace is 3 s when the container was
  already running (the case that cost 150 s) and 20 s when this launch had to create it (the
  entrypoint's own startup budget, so a freshly created container is not refused while sway is still
  coming up).
* `wait_login` returns a third verdict (**3**, "lost compositor") when sway stops answering *during*
  the wait — probed every 5 s and confirmed by a second probe 2 s later, so a transient hiccup cannot
  abort a healthy wait.  The remaining window is not burnt, and the report names the real cause.
* `up`/`restart` wait for the round-trip and print the verdict, so **the cure verifies itself**:
  `restart` re-runs the entrypoint with a new sway and a new `client-inputd`, and says whether it
  worked in the same breath.
* `status` prints `compositor: alive - 48 globals, ipc ok - headless, socket wayland-1` or
  `compositor: DEAD - 0 globals, no sway IPC round-trip - headless, socket wayland-1` plus a second
  line naming the cure.  The old line's shape is kept, with the file-existence claim removed.

## What shipped

| piece | where |
|---|---|
| the probe and its users (`compositor_globals`, `compositor_alive`, `compositor_cure`, `wait_compositor`; `status`, `launch`'s gate, `wait_login`'s 3rd verdict, `up`/`restart`) | `client.sh` (commit `f1b0af3`) |
| the offline guard: 3 arms over a stub `docker` (dead ⇒ `DEAD` and no `ipc ok`; alive ⇒ `48 globals, ipc ok`; launch ⇒ non-zero in seconds naming the cure) | `tools/client-testing/tests/compositor-liveness.sh`, wired into `tools/tests/run-all.sh` SH_ALL |
| the trap: `client-compositor-liveness` (enforced) + its narrative bullet | `tools/traps/registry.jsonl`, `docs/traps.md`, `docs/traps-index.md` (commit `0b31ec5`) |
| the prose an operator or agent reads first | `docs/dev-stacks.md` (Client slice → Traps), `docs/client-input-isolation.md` (oracle 3), `skill://wow-client-slice` |

The guard's failing direction is proved the way this repo proves addon selftests — by pointing it at an
older revision:

```bash
git show <pre-fix-rev>:client.sh > /tmp/old.sh
CLIENT_SH=/tmp/old.sh tools/client-testing/tests/compositor-liveness.sh   # 4 of 9 assertions FAIL
```

(the pre-fix script has no `DEAD` verdict and no launch gate, so the dead arm, the alive arm and both
launch-content assertions fail while the exit-code arms still pass — the assertions that describe the
new behaviour are exactly the ones that catch its absence).

## The live acceptance (slice `slice-comp349`, 2026-10-06)

One slice with a real client, the fix at `f1b0af3` in the **root** checkout (the slice's `tree/` is a
trinitycore worktree — see the hazard below), every step run against the running container.  Verbatim:

| step | command | output |
|---|---|---|
| healthy arm | `./client.sh slice-comp349 launch --wait 180` | `logged in - the client holds a world socket (:8185)` / `sockets: 1119 8181 8185` / `rc=0 elapsed=23s` |
| | `./client.sh slice-comp349 status` | `compositor: alive - 48 globals, ipc ok - headless, socket wayland-1` / `geometry : exact - undecorated and exactly 1280x720 at 0,0` / `rc=0` |
| kill the compositor | `kill -SEGV $(pgrep -x sway)` inside the container | `no sway process` / `srwxrwxrwx … sway-ipc.0.68.sock` / `srwxrwxrwx … wayland-1` / `-rw-rw---- … wayland-1.lock` — **the socket files persist**, which is the trap |
| dead arm | `./client.sh slice-comp349 status` | `compositor: DEAD - 0 globals, no sway IPC round-trip - headless, socket wayland-1` / `the socket file outlives a segfaulted sway, so it says nothing; cure: ./client.sh slice-comp349 restart  (re-runs the entrypoint: new sway + client-inputd)` / `seat`, `inputs`, `inputd`, `geometry`, `processes` all still printed / `rc=0`, no `ipc ok` anywhere |
| fast refusal | `./client.sh slice-comp349 launch` | `compositor: DEAD - 0 globals, no sway IPC round-trip - the container is up but it can draw nothing` / `error: refusing to launch into a dead compositor: the launcher cannot log in.  Cure: ./client.sh slice-comp349 restart  (re-runs the entrypoint: new sway + client-inputd)` / `rc=1 elapsed=3s` |
| the cure | `./client.sh slice-comp349 restart` | `compositor: alive - 48 globals, ipc ok - headless, socket wayland-1` / `elapsed=2` |
| end to end | `launch --wait 180` then `enter-world` | `logged in … rc=0 elapsed=20s` / `in world: Chana is online` / `rc=0` |

`wow_stack op=rm slice=slice-comp349` reaped the stack (`branch slice/slice-comp349 deleted (already in
bots)`), and `op=list` shows only the template — nothing was committed in the slice; the fix, the
guard and the record are root-repo commits.

## Hazards a later session must not rediscover

* **`--from` addresses the trinitycore clone, not this repo.**  `stack.sh` cuts the slice worktree in
  `TREE=$ROOT/trinitycore` (`git -C "$TREE" worktree add "$dir/tree" -b "$branch" "$from"`), so
  `stacks/active/<slice>/tree` is a *TrinityCore* worktree on a branch of the trinitycore clone
  (`bots`/`master`) — a root-repo revision like `f1b0af3` cannot be named there at all, and
  `--from main` dies with `fatal: invalid reference: main`.  Root-repo tooling is exercised from the
  root checkout (`/home/accoleon/wowmidnight/client.sh`), which derives its own ROOT from its path.
* **`pkill`'s exit code is not proof the compositor died.**  In the acceptance, the literal
  `pkill -SEGV -x sway` returned `pkill: no matching criteria specified` on its first invocation while
  `ps -e -o comm=,state=` still showed `sway  S`, and the identical command succeeded (rc 0) minutes
  later.  Kill with `kill -SEGV $(pgrep -x sway)` and **ask `ps`/`pgrep`** whether it is gone; a
  one-shot `pkill` that returns non-zero has not necessarily failed *or* succeeded.
* **The container's health is not the container's state.**  Docker reports the client `running` and the
  entrypoint reports nothing at all once it has exec'd `sleep infinity`; everything about the display
  has to be asked of the display (this round) and everything about the seat of the seat
  (2026-10-03's zombie), not of a file or a pid alone.
