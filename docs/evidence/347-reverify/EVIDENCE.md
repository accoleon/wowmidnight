# 347 re-verify — the recorded client flows against root repo `78fb492`

Slice `347-reverify` (branch `slice/347-reverify`, worktree from `bots` @ `fcc06ab50c`), bots 0,
the template client. Subject under test is the **root repo** `/home/accoleon/wowmidnight` at
`78fb492` ("client-testing: a live login run's three real defects") — read-only, no edits.
Every run starts from a stopped client (`./client.sh 347-reverify down`).

## The three flows

### 1. `run-test enters-world` — **exit 0**

```
=== test enters-world (slice 347-reverify) ===
+ /home/accoleon/wowmidnight/client.sh 347-reverify launch
  the launcher refused the prefix's Windows build - stamping .../client-prefix/pfx/system.reg
  logged in - the client holds a world socket (:8185), i.e. it is at the character list
+ /home/accoleon/wowmidnight/client.sh 347-reverify enter-world
  in world: Chana is online
+ /home/accoleon/wowmidnight/client.sh 347-reverify read --wait-for version=1 --timeout 30
{"version": 1, "sequence": 5, "checksum_ok": true, "field_count": 30, ...}
+ /home/accoleon/wowmidnight/client.sh 347-reverify read
  ok assert checksum_ok == true
/home/accoleon/wowmidnight/stacks/active/347-reverify/client-evidence/20261006-135902-enters-world.png  (1280x720 1.20753MB)
ok test enters-world: 5 command(s)
```

The character it entered is **Chana** (the account's last-played default) — the file no longer
clicks a row, exactly as intended. Shot: `enters-world.png`.

### 2. `run-test character-pick` — **exit 0**

```
=== test character-pick (slice 347-reverify) ===
  ok assert-db 'SELECT name FROM characters WHERE guid=8' -> Rayna == Rayna
  logged in - the client holds a world socket (:8185), i.e. it is at the character list
+ sleep 3.0
+ /home/accoleon/wowmidnight/client.sh 347-reverify click 1056 300 left
+ sleep 1.0
+ /home/accoleon/wowmidnight/client.sh 347-reverify click 1056 300 left
  in world: Rayna is online
  ok assert-db 'SELECT name FROM characters WHERE online=1' -> Rayna == Rayna
/home/accoleon/wowmidnight/stacks/active/347-reverify/client-evidence/20261006-135941-character-pick.png  (1280x720 1.29251MB)
ok test character-pick: 10 command(s)
```

The row click (twice, after the bound wait) ends with the server naming **Rayna**. Shot:
`character-pick.png`.

### 3. `run-test mail-send` — **exit 1** (three runs, all failing at the same line)

- run A (first `run-test mail-send`): exit 1
- run B (**the one allowed re-run**): exit 1
- run C (third run, with a *changed precondition*, see below): exit 1

The failing line, verbatim and identical in all three runs:

```
FAIL mail-send: mail-send.test:assert-db "SELECT COUNT(*) FROM mail WHERE subject='wbtest'" > 0
      assert-db failed: "SELECT COUNT(*) FROM mail WHERE subject='wbtest'" -> '0' > 0
```

(`mail-send.test`, the `assert-db "SELECT COUNT(*) FROM mail WHERE subject='wbtest'" > 0` line;
exit code 1. The test's own `shot mail-send` is never reached, so that shot does not exist.)

The three fixes in `78fb492` **are** confirmed by this run, including its setup:

- **fix 1 (`db` default schema)** — the setup SQL now runs: `USE \`characters\`; UPDATE characters
  SET position_x=-8351.0, ... WHERE guid=8` executed with no `ERROR 1046 (3D000) No database
  selected`, and every `assert-db` returned a row. In all three runs.
- **fix 2 (`assert-db --batch`)** — the asserted cell is the *value*, not mysql's column header:
  `ok assert-db 'SELECT name FROM characters WHERE guid=8' -> Rayna == Rayna` (not `-> name`).
- **fix 3 (enters-world claims only "be in the world"; the row pick + server verdict live in
  character-pick / mail-send)** — run 1 entered as Chana (last-played default, no row click);
  run 2's verdict is `online=1 -> Rayna`; and mail-send's pre-mail guard
  `ok assert-db 'SELECT name FROM characters WHERE online=1' -> Rayna == Rayna` passed in **all
  three** mail-send runs before any mail was composed.

#### Why the mail was not sent (diagnosis; nothing was fixed)

Immediately after `enter-world`, **before any click**, the client draws the "What's New" news panel
("Midnight Season 2" / "Mythic+ Refresh" / "The Venomous Abyss", a `Close` button) over the centre
of the screen. That panel's rect covers the mailbox pixel `@mail-mailbox` = 772,372, so the flow's
first click lands on the panel, no mailbox opens, and the send click hits nothing.

Evidence:

- `mailbox-occluded-after-enter-world.png` — after `enter-world`, no click yet: the news panel is
  drawn over 772,372.
- `mail-send-fail-3.png` — the client after run C: news panel plus a Friends frame, no mail frame.
- The worldserver never saw the interaction: over the whole `Server.log`,
  `GAMEOBJ_USE|SHOW_MAILBOX|SEND_MAIL|Mailbox|mailbox|SendMail` = **0 matches** of each.
- `SELECT money,position_x,position_y FROM characters WHERE guid=8` after run C →
  `100000  -8351  645.5` (money untouched — the send never happened).

#### A second, independent hazard seen in runs A and B (not in run C)

In runs A and B the mail-send setup SQL was **overwritten before login** by the worldserver still
holding Rayna from the previous run (whose client had been stopped with an abrupt
`compose stop` seconds earlier). Evidence from run B: the client's own bar read after `enter-world`
reported `"x": -8320, "y": 660` (not the setup's -8351.0 / 645.5), and the DB afterwards held
`position_x=-8320.48, position_y=659.81, money=0` (not the setup's 100000). In run C the same setup
was applied after a 20 s settle following `down`, and it stuck: bar
`"x": -8351, "y": 646, "facing": 4.54`, DB `-8351 645.5 95.4 4.537 100000`. So a `mail-send`
run immediately after an abrupt client stop can start from the wrong place and with 0 money.

#### Acceptance reads

- `SELECT MAX(id), COUNT(*) FROM mail WHERE subject='wbtest'` after mail-send → **`MAX(id)=NULL`,
  `COUNT(*)=0`**.
- shots: `character-pick.png` (character-pick); mail-send produced no shot of its own — the two
  cited files above are the closest (`mail-send-fail-3.png`, `mailbox-occluded-after-enter-world.png`).

## M1 — measuring the bound

`actions/character-pick-rayna.txt` waits `sleep 3` before its first row click. Measured on this
slice with `launch` then `shot --name t<N>` every ~0.5 s from the moment `launch` returned
(`launch` itself took 24.9 s wall from the call, including the client container's start):

```
shot t1   elapsed_from_launch_return= 0.48s  ...-t1.png
shot t2   elapsed_from_launch_return= 1.13s  ...-t2.png   "Retrieving character list", panel empty
shot t3   elapsed_from_launch_return= 1.80s  ...-t3.png   Warband list drawn, Rayna row highlighted
```

- **M1 = 1.8 s** from `launch` returning to the first shot whose Rayna row is visibly drawn
  (`20261006-140258-t3.png`, 1.80 s).
- Bracketing shots: the previous shot `20261006-140258-t2.png` (1.13 s) still shows
  "Retrieving character list" with an empty list panel — copied here as
  `m1-t2-1.13s-blank.png`; the row-bearing shot is copied as `m1-t3-1.80s-rayna-row.png`.
- So the recorded `sleep 3` bound is generous by ~1.2 s on this run. One sample.

## M2 — is `Switching to screen=` available while the client runs?

**None.** While the client ran — both in world and sitting at the character list — no client log
contained the line:

```
$ grep -rl 'Switching to screen' <client>/_retail_/Logs/
(no file contains it)
$ ls -la .../Logs/General.log
-rw-r--r-- 1 accoleon accoleon 0 ... General.log        # 0 bytes while running, and 0 after `compose stop`
$ ./client.sh 347-reverify logs --which general
error: no log at /home/accoleon/wowmidnight/stacks/active/347-reverify/client/_retail_/Logs/general.log (has the client logged in yet?)
$ ./client.sh 347-reverify logs --which all --grep 'Switching to screen'
--- last 25 matching line(s) across the client logs ---     # no matches
$ ./client.sh 347-reverify status | grep '^  screen'
  screen   :    launcher log: /home/accoleon/wowmidnight/stacks/active/347-reverify/client-state/launcher.log
```

Two findings: `General.log` is empty while the client runs (the line is not flushed before exit, so
it cannot become a live wait signal here), and `logs --which general` looks up lowercase
`general.log` while the file the client writes is `General.log`, so that op errors regardless.
