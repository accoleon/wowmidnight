# What a screenshot task costs: the LFG ready-popup A/B, measured (2026-10-01)

The measurements behind the 2026-10-01 client-slice speed pass (roadmap items 243, 321, 322). Companion
to [`slice-speed-2026-09-30.md`](slice-speed-2026-09-30.md) (`new`/cycle/`rm` budgets) and
[`slice-dev-speed-2026-10-01.md`](slice-dev-speed-2026-10-01.md) (the db start gate, the binlog, the
slice's own `sql/` mount, `--bots`). Nothing here is current guidance - for that read
[`AGENTS.md`](../../AGENTS.md), [`docs/dev-stacks.md`](../dev-stacks.md) and `skill://wow-client-slice`.

## The run being analysed

Session `01a0f898` ("Repackage LFG dungeon ready role fix", 2026-10-01 17:52:17Z → 19:11:08Z, **79 min
wall**): produce four client screenshots for an upstream TrinityCore PR - the Dungeon Finder's "Dungeon
is ready" popup and its "Your Role:" line, for `Amelia` queued as Tank and as Healer, A (TrinityCore
master's packet) against B (the PR's packet). Four `wow_slice` agents, two parallel rounds of two; the
second round is a **retake** the user ordered because the harness overlay covered the popup in round 1.

Harness-reported durations (the `<task-result duration=…>` attribute, not an estimate):

| arm | wall | `new` | `build` | client | dominant cost |
|---|---|---|---|---|---|
| `LfgRoleBefore` (A, round 1) | 11m43s | 16.1 s | 27.5 s | `launch` 21.9 s | X11 click/screenshot probing **253 s** |
| `LfgRoleAfter` (B, round 1) | 18m07s | 16.9 s | 25.5 s | 3×`launch` 60.3 s + `enter-world` **130 s** | model round trips |
| `LfgRoleBeforeClean` (A, retake) | **27m35s** | 18.3 s | 29.0 s | `launch` 23.0 s | `/reload`+sleep loops **397 s**, proposal waits **287 s** |
| `LfgRoleAfterClean` (B, retake) | ~18m | ~17 s | ~25 s | `launch` ~21 s | reused round 1's recipe |

Tool durations were summed per phase from the four transcripts
(`~/.omp/agent/sessions/-wowmidnight/2026-10-01T17-52-17-086Z_…/{LfgRoleBefore,LfgRoleAfter,LfgRoleBeforeClean}.jsonl`,
each `tool_execution_start` timed to its `toolResult`); "model" is the wall left over.

## 1. Slice standup is not the cost: ~4.4 min of 79 (5.6 %)

`new` + first `build` + client `launch` = **66-70 s per arm**, **4.4 min across the four arms**. The
transcripts confirm the budgets the earlier passes measured:

* `new --with-client` 16.1 / 16.9 / 18.3 s, whose own output names the pieces: db health (start_interval
  1 s), the reflinked ~4.1 GB datadir, the reflinked 126 GB client tree + prefix, the compiled-guide
  checksum (0.23 s, import skipped), then `waiting for …-worldserver to initialize ok (boot line, 12s)`.
* `op=build` 25.5-29.0 s = configure ~3.5 s + 1,618-object build ~8 s (warm ccache) + deploy/restart/boot
  12 s. The seeded build template that would skip part of this was measured and removed on 2026-09-30
  (stale-edit risk; `slice-speed-2026-09-30.md`).
* `launch` 21.9 / 23.0 s to the character list - always a second call after `new`, and the `After` arm
  paid it **three** times (60.3 s) plus a 130 s `enter-world`.

Two trims came out of this and are roadmap item 322: `new --no-wait` (the first boot the next build
discards, ~12 s) and `new --with-client --launch` (one call to the character list).

## 2. Where the other 75 min went

* **Model round trips ~33-35 % of each arm** (565 s of 1,655 s in the retake arm): the observation loop
  was serialized - screenshot → view → decide → next.
* **Client state read by UI reload: 397 s** in the retake arm. The arms installed a throwaway
  `RectProbe` addon and read SavedVariables, which the client only flushes on `/reload`, so every
  observation cost a reload plus a 14-16 s sleep. The designed side channel for exactly this - item
  243's encoded pixel bar (`./client.sh <slice> read`, a 26×1 px crop, no reload) - exists but was not
  usable here: the item is **not delivered** (ROADMAP.md row 243) and carried no LFG field.
* **Waiting for transient popups: 287 s** (probe timeouts of 60 s, a ~40 s proposal expiry per role)
  plus **253 s** of X11 click/screenshot probing in the A arm. The retake hand-over names the causes
  verbatim:
  > "the probe's documented click coordinates did not match this client's layout … (`ScenarioQueueFrameFindGroupButton`
  > at screen centre (383.4, 495.9); the Type dropdown (442,232) and the \"Random Classic Dungeon\" row
  > (420,594)) … after a `/reload` the client sends a join with an empty dungeon list even though the
  > Type dropdown still shows the old choice, so the working driver re-selects the row before every join
  > … the dialog's Leave Queue button missed twice at my derived coordinate … the shots were taken 1.5 s
  > after the SMAST proposal line appeared (the client draws the dialog a beat after the packet; an
  > immediate capture at 0.5 s caught an empty dialog region)"

  That is four throwaway scripts and a temporary addon per arm, and it is what roadmap item 321's
  `client.sh queue-shot` + `tools/client-testing/lfg-queue-shot.sh` encode.
* **A forced retake: 27m35s.** `client.sh`'s `addons_isolate()` deliberately keeps `WowTestHarness`
  loaded (`client.sh:138`, `case "$n" in WowTestHarness|Blizzard_*) continue`) so a test runs a default
  UI *with* the harness; its overlay is a 1180×300 black box at 75 % alpha anchored TOPLEFT at
  `SetFrameStrata("TOOLTIP")`, i.e. over the Dungeon Ready dialog. Round 1's two popup shots shipped
  with it in frame and the user ruled them unusable, so all four arms ran again. `launch --no-harness`
  (item 321) is the fix, and `shot` now says when the frame it just wrote came from a harness-loaded
  client.

## 3. What landed (the decisions, verbatim)

User answers to the round this analysis opened (2026-10-01, eight questions, recorded as asked):

| chip | question | answer |
|---|---|---|
| screenshot · scope | driver + standup trims, or one half? | **"Both: client driver + standup trims"** |
| new · boot gate | how should `new`'s 12 s boot gate go? | **"`noWait` flag on wow_stack/stack.sh"** |
| new · client launch | fold `launch` into `new --with-client`? | **"`--launch` opt-in flag"** |
| A/B · shape | four slices or one rebuilt per arm? | **"One slice, rebuild per arm"** |
| shot · harness overlay | how to stop the retake class? | **"`--no-harness` on launch (+ `shot` warns)"** |
| read · client state | which readback for UI state? | **"Finish item 243's pixel bar + LFG fields"** |
| client · UI driver | where does the driver live? | **"`client.sh` op + `tools/client-testing/` script"** |
| roadmap · tracking | how is this tracked? | **"New items + close 243 in the same pass"** |

The A/B answer changes the documented recipe, not just the tooling: the arms differed by one file in
`LFGPackets.cpp`, and a rebuild is ~30 s against ~70 s of `new` + `launch` per extra slice - plus a
second client container, a second reflinked tree and a second reap. `docs/dev-stacks.md`'s client-slice
workflow now says so.

## 4. One honesty bug the run exposed

`stack.sh new` printed `mysql: …/mysql (filesystem gained -7968 MiB; the rest is shared with the
template)` - a **negative** gain, which reads as "the reflink cost 8 GB". The number is
`df --output=used` over the whole filesystem taken either side of the copy, and the four arms were
creating and reaping slices in the same seconds, so the delta measured a sibling's deletion. The claim
the line exists to support (extents shared, ~0 new bytes) is not in doubt - `slice-dev-speed-2026-10-01.md`
measures 27,120 KiB for two fresh clones with `df` in a quiet window - but the metric is not
process-local and must not be read as this stack's cost during a parallel A/B.
