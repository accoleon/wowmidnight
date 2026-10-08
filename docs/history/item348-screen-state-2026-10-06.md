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

*(Retired 2026-10-08: `slice/slice-screencap` is deleted; `MANIFEST.txt` and a new `RAW-WINDOWS.md` live
in the root repo at `docs/evidence/slice-screencap/`, and the 31 PNGs are archived at
`stacks/evidence-archive-20261008/docs/evidence/slice-screencap/`.)*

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

## The follow-up: `login-glue` detected, and the `first-login` gate (item 348's own `what`, same day)

The item was recorded `partial` with its remaining work in the `what` field: *the login-glue state is
chosen but not detected (no fixture exists, and the launcher auto-logins past it, so a glue frame reads
`unknown`); and the licence picker's `first-login` flow still gates on a bound wait rather than
`wait-screen`*.  Both halves landed the same evening — but the two clauses contradicted the round
above, whose glue answer was **"Skip"**, so the conflict went back to the user as a four-question
digest before any work started.  The answers, verbatim:

| question | answer |
|---|---|
| glue scope | *"licence picker + realm dialog, as one `login-glue` state"* |
| fixture | *"A slice gives the client's bnet account a 2nd licence, clears the cached choice, launches"* |
| channel | *"A pixel statistic in `screen-state.py`, like the other four states"* |
| first-login gate | *"`wait-screen login-glue 30` before `licence-pick`, then the flow as-is"* |

### The capture (slice `glue-cap`, evidence `docs/evidence/glue-cap/` of branch `slice/glue-cap`)

*(Retired 2026-10-08: the branch is deleted; `EVIDENCE.md` and `VERIFY.md` are in the root repo at
`docs/evidence/glue-cap/`, with a `RAW-WINDOWS.md` mapping the 10 frames/logs to
`stacks/evidence-archive-20261008/docs/evidence/glue-cap/`.)*

The corpus had no glue frame because the template client never draws the screens.  Two measured facts
make them draw:

* **the licence picker draws when the client's battle.net account carries more than one licence.**
  `auth.account` gives `TEST@TEST` (battle.net account 1, what the slice client logs in as) exactly one
  game account (`1#1`); one inserted row — `1#2`, id 38 — made the picker draw with **no `Config.wtf`
  edit and no bnetserver restart** (the account list is read per login).  Falsified on the way: "the
  cached licence choice suppresses the picker" — moving `WTF/Account/1#1` aside changed nothing.
* **the realm dialog draws only while the realm is OFFLINE.**  With the worldserver up the client goes
  `login` -> `charselect` and never shows it; `docker stop wow-glue-cap-worldserver` leaves
  `realmlist.flag = 2` and the client draws `Realm Selection` after the licence is accepted.

The client names the states itself (the logs flush at exit, so a graceful `key alt+F4` was the read):
`Switching to screen="AccountLogin"` — the picker is a **popup over that screen, not a screen of its
own** — `"RealmListUI"` for the realm dialog and `"CharacterSelect"` for the list.

### The statistic

The ring vote already answers "not world", the list's red Back button answers `character-list` and the
letterbox answers `loading`, so the glue check only had to separate the login screens from what is
left.  What is left is the account-login painting, and it is **full-bleed**: the frame's left margin
(x 0..160, y 150..650) reads 9.0..12.8 grey over the four glue frames, where the Warband list over
black, the letterboxed loading screen and the unmapped frame leave it **0.0**.  A Warband list with the
world drawn behind it lights that margin too (33.8), so glue is named only while the list's own gold
tab bar is absent — 0.051..0.053 of the top-centre band on all five list frames against 0.000 on the
glue frames.

### Fixture, vocabulary, flow

`fixtures/screencap/` gains `11-glue-licence-picker.jpg`, `12-glue-licence-picker-row2.jpg`,
`13-glue-realm.jpg` (all `login-glue`) and `14-list-fresh-prefix.jpg` (`character-list` — that fresh
prefix's own list, as a control), and `screen-state.py`'s selftest now checks 18 frames.  `login-glue`
went into `client-actions.py`'s `SCREEN_STATES` and its `screen` help, into `client.sh`'s op table
(hence the `wow_client` device's enum), and into the skill and `docs/dev-stacks.md`.

The flow change is the second clause: `tests/first-login.test` now launches with **`--no-wait`** and
`actions/first-login.txt`'s first line is its gate, `wait-screen login-glue 60`.  `--no-wait` is not a
style choice — the picker has not opened the world socket, so `launch`'s wait **cannot** succeed on
such a client (measured: `launch --wait 45` -> `NOT logged in` with the picker up), which is minted as
the advisory trap `client-glue-no-world-socket`.  One deliberate deviation: the digest said
`login-glue 30`, the flow ships **60** — this gate covers the whole launcher+client start, where
`enters-world.test`'s 30 sits *after* a `launch` that already waited for the socket.  Still a
measurement with a ceiling, not a sleep.

### The live verification (slice `glue-cap`, `docs/evidence/glue-cap/VERIFY.md` on `slice/glue-cap`)

*(See the retirement note above: `VERIFY.md` now lives at `docs/evidence/glue-cap/VERIFY.md` in the root
repo.)*

`launch --no-wait` returned in 2 s (rc 0); `screen --wait-for login-glue --timeout 60` printed
`login-glue` (rc 0) with `login_art 10.1 / warband_bar 0.0 / ring_vote 0.0`; the negative control
`--wait-for character-list --timeout 5` printed the real state and exited 1; `run-test first-login` ran
all 11 commands and exited 0 (`in world: Chana is online`, `checksum_ok: true`); `screen` read
`in-world` afterwards.  The row finding is the one worth keeping: the picker's **default highlight is
row 1** (`WoW2` = battle.net index 2 = account 38, **no characters**), while the recorded `list-pick`'s
single `Down` lands on **row 2** (`WoW1` = account 1, five characters) — the recorded explicit row, not
the highlight, is what makes the flow work, and the worldserver confirms the session authenticated as
account 1 with no `Account: 38` anywhere.  One CLI note, not a defect: `screen --wait-for login-glue 60`
(a positional timeout) is refused by `client.sh` (`unknown option for screen: 60`) — it wants
`--timeout 60`, which is exactly what the DSL's `wait-screen login-glue 60` expands to.
