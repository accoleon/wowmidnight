# Item 348 — the client screen-state detector (2026-10-06)

The round that turned "a flow must guess which screen the client is on" into a measurement.  Item 347
had just delivered the client harness's read-and-drive half (`docs/history/item347-harness-frame-drive-2026-10-06.md`)
and the recorded client-action DSL, and this round started from the question *what is still left*: the
answer was that a flow had no way to name the screen it was waiting for.  `wait-bar` reads the addon's
pixel bar, which exists in world and nowhere else; the login screens have no bar at all; so the
recorded flows slept, and their own comments admitted it — *"the `sleep` is a bound, not a
measurement"* (`tools/client-testing/actions/character-pick-rayna.txt`).

## The decisions, verbatim

Put to the user as one digest round (`docs/decision-digest.md`); the seven answers, verbatim:

| question | answer |
|---|---|
| `labels` | *"i didn't see any images show up in this terminal/omp. i'm running over zellij/tmux, not on my local machine right now. Ask me to label after showing me the image, perhaps one image and one question at a time."* |
| `channel` | *"Tool/image results _do_ reach my terminal. Try again."* / *"One frame per question, show me the image, not ascii."* |
| `scope` | *"4-state: in-world / character-list / loading / login-glue"* |
| `glue` | *"Skip. Because we use burralis launcher, and provide a login.txt, it automatically launches past the user/password screen."* |
| `corpus-home` | *"Root repo as JPEG q90 (~1.5 MB)"* |
| `dark` | *"Enough: mbai caves + Stormwind cover both extremes"* |
| `surface` | *"client.sh <slice> screen op + DSL wait-screen/assert-screen verb"* |
| `roadmap` | *"New open item 'client screen-state detector'"* |

Two of these changed the work.  **The image channel is not the tool device**: the first contact sheet
(two 1500-px JPEGs) reached no one, so the labels were collected one frame per question through the
`read` tool instead, each frame downscaled to fit the read guard (a whole-file read is refused over
100 KB), and every frame was labelled by the user before the next arrived.  **Glue is skipped because
it is unreachable in this workflow**: the Burralis launcher fills the credentials from the slice's
`login.txt`, so the licence picker and the realm dialog never draw — which is why the corpus's
`09-glue-licence` and `10-glue-realm` attempts are Warband lists, and why `login-glue` is a chosen
state with no detector rather than a guess.

## The corpus and the labels

Captured in slice `slice-screencap` (branch `slice/slice-screencap` @ `dfdb9ed157`, committed at
`docs/evidence/slice-screencap/`, 31 PNGs + MANIFEST), as the state the client was driven into, not as
a hunt for pictures.  The human labels (one frame per question) and the statistic that was later
computed on the same frames:

| shot | ring_vote | label |
|---|---|---|
| 01-list-blank | 0.08 | character list |
| 02-list-drawn | 0.07 | character list |
| 03-loading | 0.01 | loading |
| 04-inworld-overlay | 0.54 | in world |
| 05-inworld-noharness | 0.61 | in world |
| 06-inworld-bright | 0.51 | in world |
| 07-inworld-dark | 0.51 | in world (the *name* is wrong: it was aimed at Fargodeep and rendered daylight Stormwind) |
| 08-inworld-panel | 0.61 | in world |
| 09-glue-licence | 0.07 | character list (the glue attempt never left the list) |
| 10-glue-realm | 0.07 | character list |

Every label matched the statistic, with no overlap: in-world 0.51..0.61, not-world 0.01..0.08.

## The statistic

The world beneath the minimap is daylight Stormwind in one frame and a near-black cave in the next, so
*brightness* cannot be the signal — a threshold on it would work in the cave and break in the city.  A
first prototype (the ring's mean minus the interior's mean) was rejected for exactly that reason.  What
is constant is the ring's **shape**: at its radius the frame is brighter than both the pixel just
inside and the pixel just outside, around almost the whole circle.  The statistic is therefore a
radial-gradient **vote**: with the client area pinned at 1280x720 by the one container-local compositor,
at centre (1175,135) radius 90, the fraction of the 360-degree arc where the ring beats its
inner (r-9) and outer (r+11) neighbours by more than 15 grey levels.  It needs no template, no colour
and no scene model.

Measured over 21 frames - the corpus's five in-world ones plus the 11 pre-existing
`docs/evidence/mbai-h2h/` cave/snow frames (16 in-world in all), against the corpus's five non-world
ones: **in-world 0.51..0.67, not-world 0.01..0.08**, so the threshold 0.30 sits in a 6x gap and is not
a tuned edge.

Inside the not-world bucket the vote has already answered, so the two remaining states are told apart
by their own affordances, never by the ring:

* the Warband list's saturated-red **Back button** at the bottom-left (x 8..110, y 655..705) measures
  0.074 of its box on all five list frames and <= 0.001 on every other frame — a 74x separation;
* a **loading** frame is the only one whose centre is bright while all four corners are black (centre
  146, corners 0.0 — the art is letterboxed), which also keeps a window-not-mapped black frame out (it
  has no bright centre, so it lands in `unknown`, which is the honest answer).

## What shipped

`tools/client-testing/screen-state.py` (one 1280x720 frame in, one of `in-world` | `character-list` |
`loading` | `unknown` out, Pillow + numpy — it runs host-side, unlike the stdlib-only scripts beside it
that can run inside the client container); `./client.sh <slice> screen [--wait-for STATE] [--timeout N]
[--no-shot] [--force] [--json]`; the DSL's `screen` / `wait-screen` / `assert-screen` (the state name is
validated, so a typo fails at once instead of becoming a 20-second timeout); and `wait-screen
character-list 30` wired into `tests/enters-world.test` and `actions/character-pick-rayna.txt` in place
of their sleeps.  The fixture is `tools/client-testing/fixtures/screencap/` — the ten frames as JPEG q90
(3.0 MB, not the ~1.5 MB the digest guessed) plus `LABELS.tsv` (14 rows, the 11 mbai-h2h frames
referenced in place and one synthetic black frame for `unknown`), and its selftest is wired into
`tools/client-testing/tests/selftest.sh`, hence into `./check.sh`.

One deliberate divergence from the digest answer, and one gap:

* the vocabulary is 4 states, but the **fourth is `unknown`**, not `login-glue`: a rule with no fixture
  is a guess, and the launcher makes glue unreachable in this workflow (the user's own answer above).
  A glue frame — or an unmapped window — reads `unknown`; the rule can be added the day a capture
  exists.
* the **live acceptance** found two defects in the op's own frame fetch, both fixed (commit
  `b784e00`): `shot` prints the geometry gate's `info` line *before* the path, so cutting `${line%% *}`
  into the whole multi-line output landed inside that line and returned nothing - `screen`, `--json`
  and the poll all reported "no frame in .../client-evidence yet" while a valid 1280x720 frame had
  just been written; and `--no-shot`'s `ls -t ... | head -1` dies with SIGPIPE (141) under this
  script's `pipefail`, which reads as a failed assignment and exits 1 **in silence** (measured 9 of 10
  iterations).  A re-acceptance then passed all eight steps: `screen` names `character-list` before
  Enter World in all three forms, the negative control prints the real state and exits 1,
  `run-test enters-world` runs to completion - its `wait-screen character-list 30` line replaces the
  sleep - and exits 0, `screen` names `in-world` afterwards, and a 30-second poll leaves the evidence
  dir unchanged and leaks no frame (a polled frame goes to `${TMPDIR}` via the new `shot --tmp`).
  The same slice also cost one launch 150 s to an *environmental* fault worth remembering: sway had
  segfaulted, so the container stayed Up reporting `compositor: 0 globals` with `ipc ok` and nothing
  could draw - `./client.sh <slice> restart` re-runs the entrypoint and is the cure.  The gap that let
  it happen (a dead compositor is indistinguishable from a slow login to anything but a human reading
  `0 globals`) is minted as roadmap item **349** (`client compositor liveness`).
