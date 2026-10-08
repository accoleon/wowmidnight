# Item 347 — the client harness can read and drive a protected UI frame (2026-10-06)

Five live passes against the headless client, eight defects, and the recorded flow that came out of it:
`run-test mail-send` now sends a real mail, opens and composes the frame by *clicking it*, and proves the
send with the **server's** own answer.  This is the narrative — what was measured, which decisions were
taken, and the hazards a later session must not rediscover.  Current guidance lives in
`docs/dev-stacks.md` (the DSL contract), `skill://wow-client-slice` (how to drive it) and
`tools/client-testing/` (the code).

## What the item asked

Make the harness able to **read and drive a protected UI frame**, so a mail (or trade) acceptance runs
headlessly.  Two halves already existed — a pixel-bar readback (an addon module accumulates state into
SavedVariables) and a proven key-binding route (`SetBinding("F9","MACRO 121")` is a real binding action)
— with three gaps, strongest first:

1. an addon-created macro is **tainted**, so its first restricted call is blocked and `SendMail` never runs
   (the untried fix was the untainted file route: `macros-cache.txt` + `bindings-cache.wtf` while logged
   out);
2. the mail frames' `GetLeft`/`GetTop`/`GetCenter` are **nil** (`GetBoundsRect` works) and the addon's own
   aim loop had no oracle for "is the cursor actually over it";
3. `ShowUIPanel(showmail)` is **not enough** — `MailHandler.cpp:72` refuses the packet when
   `CanOpenMailBox(packet.Mailbox)` fails, so the mailbox must be opened by interacting with the real
   object.

## What landed

- **The recorded client-action DSL** (`tools/client-testing/`, commit `7c795db`): `actions/*.txt` and
  `tests/*.test` hold one verb per line; `spots.txt` and `licence-rows.txt` hold the measured pixels and
  picker rows **with their provenance in a `# reads:` header**; `client-actions.py` is the parser, the
  vocabulary (`--list`, `--schema`), `--dry-run` (no stack, no docker) and `--selftest`.  Run them
  through `./client.sh <slice> run-test <name>` / `client-actions <name>`.
- **One op table**: `client.sh`'s `CLIENT_OPS` (line 52) is what `--help` prints, what `--ops` publishes
  as JSON (with the DSL's inventory attached) and what the `wow_client` device builds its parameter enum
  from (`.omp/tools/wow_client.ts`, guarded by `.omp/tools/tests/wow_client_surface.ts`).  Before, the
  device's hand-written list named 15 of 18 arms — the trap `tool-vocabulary-from-the-cli`.
- **The frame reader's fixes** (commit `33e38e2`, `Modules/UIFrame.lua`): the group asks the plural
  `GetMouseFoci()` first and falls back to the singular, names which one answered in `unavailableApis`,
  and refuses to emit a `0` where no call answers (so a `--wait-for ui_sel_hover=1` cannot be satisfied
  by a coordinate); `/wth ui select <unknown>` **clears** the pin instead of keeping the previous frame.
  Pinned by `ui-frame-selftest.lua` (20 assertions, run by `tools/client-testing/tests/selftest.sh`).
- **Three recorded flows**: `enters-world` (be in the world), `character-pick` (the row click picks
  Rayna), `mail-send` (mailbox, compose, send, server verdict), plus `first-login` for a fresh prefix.

## The five live passes

| slice | what it proved | what it found |
|---|---|---|
| `347-mail` | the drive half: every mail widget's rect (they answer `GetBoundsRect`, not `GetLeft/GetTop`), the mailbox opened by a real click, `CMSG_SEND_MAIL`, the `mail` row and the 30 c postage | two harness defects: `GetMouseFocus()` is nil on 12.1 (the aim loop had no oracle) and a mistyped `/wth ui select` read the previous frame's rect.  Also: **one click in three-to-five is silently swallowed** |
| `347-verify` | the two fixes live: `unavailableApis: ["GetMouseFocus", …]` (only the singular is absent) and `ui_sel_hover: 1` with the pointer over the pinned `PlayerFrame`; `pin CLEARED` printed | three defects: `stack.sh db` selects **no schema** (`ERROR 1046 (3D000) No database selected`); its capture's first line is mysql's **column header**; and `launch` returns on the **world socket** while the login screens are drawn after that, so `enters-world` exited **0** as "in world: Chana is online" — the wrong character, silently |
| `347-reverify` | fixes 1–3 confirmed; `character-pick` green; **M1 = 1.80 s** (launch → the Rayna row drawn; blank at 1.13 s) with `sleep 3` therefore a safe bound; **M2 = none** (`Logs/General.log` has no live `Switching to screen=` line, so `launch` cannot wait on it) | a fresh client draws its **"What's New" panel over the mailbox pixel** (three runs, `GAMEOBJ_USE`: 0), and `client.sh down` is **not the end of the session** — the worldserver's logout save overwrote the setup SQL (one run logged in 30 yards away with `money` back at 0) |
| `347-mail2` | the flow itself works: the mailbox opened, To/Subject composed, the row committed (id 65, receiver 20, money 99970) | the post-send assert **raced** the commit: the row lands ~**0.23 s** after `click @mail-send` while the assert's query ran at ~0.1 s and read 0 — twice, on a send that had happened.  Also: a slice with bots made `SELECT … WHERE online=1` return Trailbot/Furybot |
| `347-mail3` | **all three flows exit 0** on `865e551`, `mail-send` (138 commands) with `ok wait-db … -> 1 > 0`, `ok assert-db … -> 20 == 20`, `ok wait-db … -> 99970 < 100000` and its shot | nothing open |

## The decisions

- **The macro/taint route (gap 1) was abandoned, not solved.**  The pointer route produced
  `CMSG_SEND_MAIL` with no macro at all, so the file route (`macros-cache.txt` + `bindings-cache.wtf`) is
  neither written nor needed for a mail send.  If a future step needs a *macro*, it starts from the
  prepared recipe in `docs/evidence/346-warbound/EVIDENCE.md` §Retry 3, not from this item.
- **A click is a request, not an action.**  Measured losses (1-in-3-to-5, nothing logged) plus the
  launch-vs-screen timing turned into a rule: every request that matters is *repeated* (the row click,
  the mailbox) and its verdict is taken from the **server**, never from the screen — the harness cannot
  see a highlight.  The bound in `actions/character-pick-rayna.txt` (`sleep 3` + the click twice) is the
  one honest sleep in the DSL, and M1 (1.80 s) is why it is safe.
- **The verdicts wait.**  `wait-db <sql> <op> <value> [timeout]` was added because a *click's
  consequence* reaches the database later than the next command (0.23 s for the mail row); the first
  consequence is a wait, the fields after it are stable facts and can be `assert-db`ed.
- **Character verdicts name the guid** (`… WHERE guid=8 AND online=1`): the claim is "the character I
  clicked entered the world", which stays exact on a slice that also runs bots.
- **The login flow is a property of the prefix**, so `enters-world` (the template's: character list only)
  and `first-login` (a fresh prefix: licence picker → realm dialog) are separate tests; the picker's
  `key Down` on a client that never draws it lands on the character list and *changes the character*.

## The defects, with their fixes

| symptom | fix |
|---|---|
| `run-test mail-send` died at its first assert with `ERROR 1046 (3D000) No database selected` and the server never saw a send | `db`/`assert-db` select `characters` first (`schema_sql`, `DEFAULT_DB`), as `wow_stack`'s db op already did (`78fb492`) |
| the same assert read the column **name** back as the value | `stack.sh db --batch` = mysql `-N -B` (`cmd_db`, `stack.sh:942`); measured on the live db container: `name\nRayna` vs `Rayna` |
| `enters-world` exited 0 as the wrong character | the row click moved out of `enters-world` into `character-pick-rayna` (bound wait + twice) and into the new `character-pick` test, whose verdict is the server's |
| `mail-send` never reached a game object (`GAMEOBJ_USE`: 0) | `spots.txt` gains `news-close` (646,541), read off the run's own shot; the test clicks it before the mailbox (harmless when no panel is drawn) |
| the setup SQL was overwritten by the previous session's logout save | `wait-db "SELECT online FROM characters WHERE guid=8" == 0 180` before the setup (`online=0` is written by that same save; the bound is 180 s, not 60 - see the hazards) |
| the post-send assert raced the commit (0.23 s) and failed on a real send | `wait-db "SELECT COUNT(*) FROM mail WHERE subject='wbtest'" > 0 30`, then the receiver as an assert, then `wait-db … money < 100000 30` for the postage |
| `GetMouseFocus()` returns nil on 12.1 — `ui_sel_hover` could never be set | `Modules/UIFrame.lua` asks `GetMouseFoci()` first, walks up from a child region, and leaves the cell *absent* when neither answers; `ui-frame-selftest.lua` pins it |
| `/wth ui select <unknown>` kept the previous pin | it clears the pin (and the fact line says `pin CLEARED`) |

## Hazards a later session must not rediscover

- **Trap records** (the machine form is `tools/traps/registry.jsonl`; `wow_traps show <id>`):
  `client-launch-precedes-ui` (the launch/screen timing; a lost click that still exits 0),
  `stack-db-no-schema-no-machine-output` (the two ways `stack.sh db`'s output lies to a parser),
  `client-input-chord-syntax` (a chord is written with a plus), `tool-vocabulary-from-the-cli`.
- **Prose-only, documented where the flow lives**: a fresh client's "What's New" panel occludes the
  mailbox pixel; `client.sh down` is not the end of the session - the worldserver's own logout save can
  take the better part of a minute (347-mail3: ~108 of that run's 138 commands were the opening
  `wait-db`'s polls, ≥0.5 s apart, against a 60 s bound that therefore sat at its limit; it is 180 s
  now); a click's consequence arrives ~0.2 s later; the harness overlay covers a dialog
  (`launch --no-harness` parks it); `Logs/General.log` has no live screen line, so `client.sh status`'s
  `screen` field is a *previous* run's answer.
- **The two read surfaces of a frame are different on purpose.**  The *bar* carries the six
  `ui_sel_*` cells (x, y, w, h, `enabled`, `hover`) as pixels, refreshed every paint, so a test can
  `wait-for`/`assert` them; `/wth ui info` prints the rest as *text* for a human or a shot — the
  converted rect and `factor=`, plus `shown= visible= protected=`.  Every getter is pcall-guarded (a
  Frame has no `IsEnabled`, a FontString no `GetChecked`) and a value that does not answer stays
  **absent**, never `0`, so `--wait-for ui_sel_enabled=1` cannot be satisfied by a 6.7 %-out coordinate
  (`ui-frame-selftest.lua` pins both halves).

## The file map

`client.sh` — `CLIENT_OPS:52`, `ops_json():90`, `logged_in():494`, `launcher_refused():509`,
`wait_login():512` (socket poll: this is `launch`'s readiness), `screen_now():557` (the flushed-log
screen, printed by `status`).
`stack.sh` — `cmd_db():942`, the `db` dispatch arm (`db [--batch] <name> "<sql>"`).
`tools/client-testing/client-actions.py` — `DEFAULT_DB:82`, `schema_sql():278`, `_click():404`,
`_read():424`, `_assert_db():489`, `_wait_db():506`, `db_capture():525`, `first_cell():534`.
`tools/client-testing/` — `spots.txt`, `licence-rows.txt`, `actions/*.txt`, `tests/*.test`,
`tests/selftest.sh` (the guard suite: the flows' verbs, the tables, the Lua selftests),
`addons/WowTestHarness/Modules/{UIFrame,Mail,Screen,Overlay}.lua`,
`read-state.py` (the bar's FIELDS, the six `ui_sel_*` cells at 101-106), `ui-frame-selftest.lua`.
`.omp/tools/wow_client.ts` + `.omp/tools/tests/wow_client_surface.ts` — the device and its guard.

## Evidence

- Root repo (the tooling): `4bb7e41` (the DSL + the op table + the device surface; `7c795db` on top of
  it holds the device's discovery fixes), `1d21155` (the device-vocabulary trap), `2dc290c`
  (dev-stacks stops re-listing the ops), `33e38e2` (the frame fixes + the Lua selftest + the first
  tests), `78fb492` (the three live defects), `e27b18c` (the two traps), `ed50b0c` (the popup + the
  logout gate + the mailbox button), `865e551` (the commit-latency gates), `0111deb` (the docs).
- The slice branches (in the `trinitycore` clone, each with `docs/evidence/<slice>/EVIDENCE.md` and its
  shots): `slice/347-mail`, `slice/347-verify`, `slice/347-reverify`, `slice/slice-347-mail2`,
  `slice/347-mail3`.  Every slice was reaped; the branch is the record.
- *(Retired 2026-10-08: those five branch refs are deleted.  Each `EVIDENCE.md` - and `347-mail`'s
  `mail-samples.json` and `347-verify`'s `B-addon-dump.json` - now lives in the root repo under
  `docs/evidence/347-{mail,verify,reverify,mail2,mail3}/`, and every screenshot the five sets produced is
  archived at `stacks/evidence-archive-20261008/`, each set with a sibling `RAW-WINDOWS.md` giving the
  name, path, md5, line count and size.  The branch is no longer the record.)*
- The warbound-mail payoff this unblocks is item 346's: `MailHandler.cpp:166` (the cross-faction
  allowance for a non-GM sender) and `:218-220` (the battlenet gate) can now be driven end to end, as
  can the missing positive character-bank deposit (`key shift+i`, a tab flagged `PriorityReagents`,
  Deposit All Reagents).
