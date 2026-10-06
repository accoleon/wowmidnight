# 347-verify - live-client verification of the two root-repo deliverables changed after `347-mail`

Slice `347-verify` (bots=0, with-client), branch `slice/347-verify` from `bots` (worktree HEAD
`fcc06ab50c`, the same rev the root repo's `33e38e2` was built on). VERIFY-ONLY: no source edit
anywhere; every check below is a live client run against the root repo's copy of
`tools/client-testing/**` (`./client.sh`, `client-actions.py`, the addon, the tables).

Environment note (not a deliverable): the slice was stood up with `noWait=true`, so the client
launched while the worldserver was still booting and the **first** launch stopped on the Realm
Selection dialog (sockets 1119+8181 only, no 8185). Two recorded spots fixed it
(`click 648 186` = `@realm-row`, `click 741 568` = `@realm-okay`), after which the client went
straight to the character list on every later `launch`. The `enters-world` / `mail-send` tests do not
carry that click, so a slice whose first launch races the worldserver will stop on Realm Selection;
on this run the realm was selected once by hand before A and never reappeared.

---

## A - the template login flow (`run-test enters-world`)

Command: `./client.sh 347-verify down && ./client.sh 347-verify run-test enters-world`

### Run 1 (exit 0)

```
=== test enters-world (slice 347-verify) ===
+ /home/accoleon/wowmidnight/client.sh 347-verify launch
 Container wow-347-verify-db Running
 Container wow-347-verify-client Starting
 Container wow-347-verify-client Started

=== Launching the game client -> 127.0.0.1 ===
started

=== Waiting up to 150s for the character screen ===
  logged in - the client holds a world socket (:8185), i.e. it is at the character list
  sockets: 1119 8181 8185
  next: ./client.sh 347-verify enter-world   (or shot / addon dump)
+ /home/accoleon/wowmidnight/client.sh 347-verify click 1056 300 left
  geometry : undecorated and exactly 1280x720 at 0,0 - coordinates are exact
clicked 1056,300 button left
+ /home/accoleon/wowmidnight/client.sh 347-verify enter-world

=== Enter World ===
injected
  Return did not enter the world yet - sending it again (keyinject, compositor-scoped)
injected
  in world: Chana is online
  screenshot: ./client.sh 347-verify shot --name in-world
+ /home/accoleon/wowmidnight/client.sh 347-verify read --wait-for version=1 --timeout 30
  geometry : undecorated and exactly 1280x720 at 0,0 - coordinates are exact
{"version": 1, "sequence": 5, "checksum_ok": true, "field_count": 30, "fields": {"health_max": 545, "power_max": 100, "x": 2414, "y": -5622, "z": 0.0, "facing": 3.65, "aura_count": 3, "bag_free": 60, "bag_items": 4, "lfg_state": 0, "lfg_role_queued": 0, "lfg_role_drawn": 2}}
+ /home/accoleon/wowmidnight/client.sh 347-verify read
  ok assert checksum_ok == true
+ /home/accoleon/wowmidnight/client.sh 347-verify shot --name enters-world
  geometry : undecorated and exactly 1280x720 at 0,0 - coordinates are exact
warning: this client was launched WITH the harness (launch-mode says harness=on): its overlay is a 1180x300 box anchored TOPLEFT at the TOOLTIP strata, over the LFG ready dialog - this shot may not be usable as evidence; relaunch with: ./client.sh 347-verify launch --no-harness
/home/accoleon/wowmidnight/stacks/active/347-verify/client-evidence/20261006-134108-enters-world.png  (1280x720 1.20844MB)

ok test enters-world: 6 command(s)
=== run-test exit 0 ===
```

**In-world character: `Chana` (guid 1), NOT Rayna.** DB corroboration:
`SELECT guid,name,online FROM characters WHERE online=1` -> `1 Chana 1` (and a stale
`14 Botwarrior 1`). Screenshot committed as `A-run1-enters-world.png` (player frame reads `Chana`).

### Run 2 (exit 0) - identical outcome

```
  logged in - the client holds a world socket (:8185), i.e. it is at the character list
+ /home/accoleon/wowmidnight/client.sh 347-verify click 1056 300 left
clicked 1056,300 button left
+ /home/accoleon/wowmidnight/client.sh 347-verify enter-world
injected
  Return did not enter the world yet - sending it again (keyinject, compositor-scoped)
injected
  in world: Chana is online
...
{"version": 1, "sequence": 2, "checksum_ok": true, "field_count": 30, "fields": {"health_max": 545, "power_max": 100, "x": 2414, "y": -5622, "z": 0.0, "facing": 3.65, "aura_count": 3, "bag_free": 60, "bag_items": 4, "lfg_state": 0, "lfg_role_queued": 0, "lfg_role_drawn": 2}}
  ok assert checksum_ok == true
ok test enters-world: 6 command(s)
=== run-test exit 0 ===
```

Again `in world: Chana is online`. Screenshot `A-run2-enters-world.png`.

### Why it was not Rayna (isolated, three extra cycles)

1. With the client **idle at the character list**, `shot` shows the Warband list panel with Rayna's
   row drawn (`A-character-list.png`): Favorites Amelia / **Rayna** / Andra, then **Chana**
   highlighted (grey-yellow = last-played default). `click 1056 300 left` then `shot`:
   **Rayna is highlighted** (`A-base-highlight-Chana.png` -> `A-after-click-Rayna.png`), and a
   following `enter-world` reports `in world: Rayna is online`. So the spot `@char-list-rayna`
   (1056,300) is correct and the click does land - from an idle list.
2. In the test's order (`launch` then click **immediately**), the click is issued the instant
   `launch` returns, i.e. when the world socket appears - and at that moment the character-list
   panel is **still empty/black** (screenshot `A-immediate-click-empty-list.png`, 119 KB vs ~1.2 MB
   for a drawn list): the rows are not rendered yet, so the click has no row to hit and the client
   falls back to the default (last-played) selection, which was **Chana**.

So the recorded flow's `launch -> character-pick-rayna` has a readiness gap: `launch`'s signal
(`:8185` socket) precedes the character list being interactive, and the recorded click is then a
no-op. Run 1 entered Chana (the last character the previous session had played); run 2 entered Chana
again. `enters-world` still exits 0 - it asserts `checksum_ok`, not the character name - so the
wrong-character outcome is silent.

**A verdict: exit 0, `ok assert checksum_ok == true`, but the in-world character is `Chana` in both
runs, not `Rayna`.** A caller that needs Rayna (e.g. `mail-send`) cannot rely on this click as
recorded.

---

## B - the frame reader's hover fix (the open question)

In world (logged in as Chana), command then output:

```
$ ./client.sh 347-verify type '/wth ui select PlayerFrame'
injected
typed
type exit 0

$ ./client.sh 347-verify read
  geometry : undecorated and exactly 1280x720 at 0,0 - coordinates are exact
{"version": 1, "sequence": 110, "checksum_ok": true, "field_count": 30, "fields": {"health_max": 545, "power_max": 100, "x": 2414, "y": -5622, "z": 0.0, "facing": 3.65, "aura_count": 3, "bag_free": 60, "bag_items": 4, "lfg_state": 0, "lfg_role_queued": 0, "lfg_role_drawn": 2, "ui_sel_x": 141, "ui_sel_y": 392, "ui_sel_w": 218, "ui_sel_h": 94, "ui_sel_enabled": 1}}
read exit 0
```

Read 1 has the rect (`141,392 218x94`) and `ui_sel_enabled=1`; **no `ui_sel_hover`** cell (cursor was
elsewhere). Centre = `141 + 218/2 = 250`, `392 + 94/2 = 439`.

```
$ ./client.sh 347-verify move 250 439
  geometry : undecorated and exactly 1280x720 at 0,0 - coordinates are exact
moved to 250,439
move exit 0

$ ./client.sh 347-verify read
  geometry : undecorated and exactly 1280x720 at 0,0 - coordinates are exact
{"version": 1, "sequence": 129, "checksum_ok": true, "field_count": 30, "fields": {"health_max": 545, "power_max": 100, "x": 2414, "y": -5622, "z": 0.0, "facing": 3.65, "aura_count": 3, "bag_free": 60, "bag_items": 4, "lfg_state": 0, "lfg_role_queued": 0, "lfg_role_drawn": 2, "ui_sel_x": 141, "ui_sel_y": 392, "ui_sel_w": 218, "ui_sel_h": 94, "ui_sel_enabled": 1, "ui_sel_hover": 1}}
read exit 0
```

**Verdict: case 1.** `ui_sel_hover` appears and reads **1** once the pointer is on the pinned frame's
centre - the plural `GetMouseFoci()` exists on this build (client 12.1.0, build 69933) and the aim ->
read loop is live.

`./client.sh 347-verify addon dump` (full JSON committed as `B-addon-dump.json`) - the decisive line:

```
unavailableApis: ["GetMouseFocus", "C_LFGInfo.GetQueueStats"]
```

Only the **singular** `GetMouseFocus` is recorded missing; `GetMouseFoci` is not in the list, which
is the same fact case 1 reports (the module asked the plural first and it answered).

### Pin-clearing fix

```
$ ./client.sh 347-verify type '/wth ui select NoSuchFrameAtAll'
injected
typed
type exit 0
$ ./client.sh 347-verify shot --name pin-cleared
/home/accoleon/wowmidnight/stacks/active/347-verify/client-evidence/20261006-134154-pin-cleared.png  (1280x720 1.20376MB)
shot exit 0
```

`B-pin-cleared.png`'s chat frame (bottom-left) shows, legibly, the harness line:

```
[WTH] ui: no widget named 'NoSuchFrameAtAll' - pin CLEARED; find names with /wth ui find ...
```

(`pin` and `CLEARED` are both readable; the line is partially overlapped by the character portrait
at its right end but the phrase is clear.) The pin is cleared rather than kept.

---

## C - the recorded mail flow (`run-test mail-send`)

Command: `./client.sh 347-verify down && ./client.sh 347-verify run-test mail-send`

The 20 commands (`--dry-run`) are 4 unqualified SQL lines via `stack.sh db`, then
`launch -> click 1056 300 -> enter-world -> click 772 372 (mailbox) -> click 132 519 (Send tab) ->
click 150 148 (To) -> ctrl+a -> Delete -> H a v o c t e s t -> click 202 169 (Subject) ->
w b t e s t -> click 212 492 (Send) -> 3 assert-db -> shot mail-send`.

### Run 1 (exit 1)

```
=== test mail-send (slice 347-verify) ===
+ /home/accoleon/wowmidnight/stack.sh db 347-verify 'SELECT name FROM characters WHERE guid=8'

FAIL mail-send: mail-send.test:assert-db "SELECT name FROM characters WHERE guid=8" == Rayna
      command failed (1): /home/accoleon/wowmidnight/stack.sh db 347-verify SELECT name FROM characters WHERE guid=8
mysql: [Warning] Using a password on the command line interface can be insecure.
ERROR 1046 (3D000) at line 1: No database selected
=== run-test exit 1 ===
```

### Run 2 (exit 1) - identical

```
FAIL mail-send: mail-send.test:assert-db "SELECT name FROM characters WHERE guid=8" == Rayna
      command failed (1): /home/accoleon/wowmidnight/stack.sh db 347-verify SELECT name FROM characters WHERE guid=8
ERROR 1046 (3D000) at line 1: No database selected
=== run-test exit 1 ===
```

It fails at the **first** setup line, before `launch`: no login, no mailbox, no send - so there is
**no C login line** and **no `ok assert-db` notes**.

### Root cause (the ONE implementation, read not edited)

`tools/client-testing/client-actions.py` (`_db`/`_assert_db`) run
`ctx.stack(["db", ctx.slice, <sql>])`; `stack.sh`'s `cmd_db` is
`dbq "wow-$name-db" -e "$*"`; and `tools/stack/lib.sh`'s `dbq` runs
`docker exec <db> mysql -uroot -ptrinitycore -e <sql>` - **with no default database**. Every
`tests/mail-send.test` query is unqualified (`FROM characters`, `FROM mail`), which needs a default
schema of `characters`; without one MySQL answers `ERROR 1046 (3D000) No database selected`.

Proved directly:

```
$ ./stack.sh db 347-verify "SELECT name FROM characters WHERE guid=8"
ERROR 1046 (3D000) at line 1: No database selected            (exit 1)

$ ./stack.sh db 347-verify "SELECT name FROM characters.characters WHERE guid=8"
name
Rayna                                                        (exit 0)
```

So the recorded `mail-send` flow is unrunnable as checked in: the DSL's `db`/`assert-db` verbs emit
SQL with no schema, while the test file assumes one. The three `ok assert-db` notes the test
promises can never print. **C verdict: exit 1, failed at the first `assert-db` because
`stack.sh db` selects no database (fully-qualifying the table fixes the query, not the test).**

### Mail rows and money around the run (queries that produced them)

```
$ ./stack.sh db 347-verify "SELECT COUNT(*) AS cnt, MAX(id) AS maxid FROM characters.mail WHERE subject='wbtest'"
cnt  maxid
0    NULL

$ ./stack.sh db 347-verify "SELECT guid,name,money,online FROM characters.characters WHERE guid=8"
guid  name   money  online
8     Rayna  0      1
```

Both before and after the two runs: no `wbtest` mail row exists and Rayna's money is unchanged at
`0` (the setup `UPDATE ... money=100000` never ran, because the test died on the assert before it).
No `CMSG_SEND_MAIL` was produced by either run.

---

## Summary of verdicts

| check | command | exit | result |
|---|---|---|---|
| A | `run-test enters-world` | 0 | `ok assert checksum_ok == true`, but character is **Chana**, not Rayna (both runs) |
| B (hover) | `type '/wth ui select PlayerFrame'` + `read` + `move 250 439` + `read` | 0 | **case 1**: `ui_sel_hover` appears and = 1; `unavailableApis` = `["GetMouseFocus","C_LFGInfo.GetQueueStats"]` (plural present) |
| B (pin) | `type '/wth ui select NoSuchFrameAtAll'` + `shot` | 0 | chat shows `pin CLEARED` (`B-pin-cleared.png`) |
| C | `run-test mail-send` | 1 | fails at the first `assert-db`: `ERROR 1046 (3D000) No database selected` (both runs) |

Not run / not obtainable: C's login and mail assertions (the test never reached them), therefore no
`CMSG_SEND_MAIL`, no `wbtest` mail row and no `money < 100000` transition.
