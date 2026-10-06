# Item 347 - `run-test mail-send` reaches exit 0 (slice `347-mail3`)

Subject under test: the root repo `/home/accoleon/wowmidnight` at `865e551`
(`tools/client-testing/tests/mail-send.test` + its DSL, read-only).

Slice: `347-mail3` (branch `slice/347-mail3` off `bots`).
Server binary banner (`stack.sh status 347-mail3`):

```
  binary   : TrinityCore rev. fcc06ab50ca8 2026-10-06 12:38:29 -0700 (bots branch) (Linux, x86_64, Release, Static)
```

Client: `wow-347-mail3-client`, container-local headless compositor; the DB is a clone of the
2026-10-01 template.  From a stopped client, the three tests were run in order; each test launches
the client itself.  Between tests the client container was stopped (`./client.sh 347-mail3 down`) so
the worldserver could end the session and write its own logout save - a running session makes
`mail-send`'s opening `wait-db "SELECT online FROM characters WHERE guid=8" == 0 60` poll until it
times out.

## 1. `./client.sh 347-mail3 run-test enters-world` -> EXIT 0

```
=== test enters-world (slice 347-mail3) ===
+ /home/accoleon/wowmidnight/client.sh 347-mail3 launch
  logged in - the client holds a world socket (:8185), i.e. it is at the character list
+ /home/accoleon/wowmidnight/client.sh 347-mail3 enter-world
  in world: Chana is online
+ /home/accoleon/wowmidnight/client.sh 347-mail3 read --wait-for version=1 --timeout 30
  geometry : undecorated and exactly 1280x720 at 0,0 - coordinates are exact
{"version": 1, "sequence": 5, "checksum_ok": true, "field_count": 30, "fields": {"health_max": 545, "power_max": 100, "x": 2414, "y": -5622, "z": 0.0, "facing": 3.65, "aura_count": 3, "bag_free": 60, "bag_items": 4, "lfg_state": 0, "lfg_role_queued": 0, "lfg_role_drawn": 2}}
  ok assert checksum_ok == true
+ /home/accoleon/wowmidnight/client.sh 347-mail3 shot --name enters-world
/home/accoleon/wowmidnight/stacks/active/347-mail3/client-evidence/20261006-142455-enters-world.png  (1280x720 1.2079MB)

ok test enters-world: 5 command(s)
EXIT=0
```

Shot: `20261006-142455-enters-world.png`.

## 2. `./client.sh 347-mail3 run-test character-pick` -> EXIT 0

```
=== test character-pick (slice 347-mail3) ===
  ok assert-db 'SELECT name FROM characters WHERE guid=8' -> Rayna == Rayna
+ /home/accoleon/wowmidnight/client.sh 347-mail3 launch
  in world: Rayna is online
+ /home/accoleon/wowmidnight/client.sh 347-mail3 read --wait-for version=1 --timeout 30
{"version": 1, "sequence": 3, "checksum_ok": true, ..., "x": -8320, ...}
  ok assert-db 'SELECT name FROM characters WHERE guid=8 AND online=1' -> Rayna == Rayna
+ /home/accoleon/wowmidnight/client.sh 347-mail3 shot --name character-pick
/home/accoleon/wowmidnight/stacks/active/347-mail3/client-evidence/20261006-142538-character-pick.png  (1280x720 1.29382MB)

ok test character-pick: 10 command(s)
EXIT=0
```

The required line, verbatim:

```
  ok assert-db 'SELECT name FROM characters WHERE guid=8 AND online=1' -> Rayna == Rayna
```

Shot: `20261006-142538-character-pick.png`.

## 3. `./client.sh 347-mail3 run-test mail-send` -> EXIT 0  (the point)

The opening wait polls the session away first (138 commands total; the wait lines elided):

```
  ok wait-db 'SELECT online FROM characters WHERE guid=8' -> 0 == 0
  ok assert-db 'SELECT name FROM characters WHERE guid=8' -> Rayna == Rayna
...
+ /home/accoleon/wowmidnight/client.sh 347-mail3 enter-world
  in world: Rayna is online
  ok assert-db 'SELECT name FROM characters WHERE guid=8 AND online=1' -> Rayna == Rayna
...clicks at @news-close, @mail-mailbox (x2), @mail-tab-send, @mail-to, @mail-subject, @mail-send;
   keys ctrl+a, Delete, "Havoctest", "wbtest"...
  ok wait-db "SELECT COUNT(*) FROM mail WHERE subject='wbtest'" -> 1 > 0
  ok assert-db "SELECT receiver FROM mail WHERE subject='wbtest'" -> 20 == 20
  ok wait-db 'SELECT money FROM characters WHERE guid=8' -> 99970 < 100000
+ /home/accoleon/wowmidnight/client.sh 347-mail3 shot --name mail-send
/home/accoleon/wowmidnight/stacks/active/347-mail3/client-evidence/20261006-142717-mail-send.png  (1280x720 1.48209MB)

ok test mail-send: 138 command(s)
EXIT=0
```

All three post-send verdicts are `ok` and **in the file's order**:
`wait-db COUNT(*) > 0`, `assert-db receiver == 20`, `wait-db money < 100000` - i.e. the race the
`wait-db` form was introduced for (`865e551`) does not bite: the row is read after it commits.

Shot: `20261006-142717-mail-send.png`.

## Server-side state after the send (`saveall` first)

```
sql slice: saveall -> "All players saved."
```

```
SELECT MAX(id) AS max_id, COUNT(*) AS n FROM mail WHERE subject='wbtest';
max_id  n
64      1

SELECT receiver, subject, money FROM mail WHERE subject='wbtest';
receiver  subject  money
20        wbtest   0

SELECT guid, name, money FROM characters WHERE guid=8;
guid  name   money
8     Rayna  99970
```

One row, receiver 20, sender's money 100000 - 30 c = 99970.  The 30 c postage (100000 -> 99970) is
the money the client was granted by the test's own setup.

## Note on the frames

`run-test` launches the client without `--no-harness`, so every shot carries the harness's
1180x300 TOPLEFT overlay (the capture verbs warn about it).  This is the client's own pixels and the
geometry is exact (undecorated 1280x720 at 0,0); the overlay is the harness UI, not a torn or scaled
frame.

## Reproduce

```
wow_stack op=new slice=347-mail3 bots=2 withClient=true
./client.sh 347-mail3 down; ./client.sh 347-mail3 run-test enters-world
./client.sh 347-mail3 down; ./client.sh 347-mail3 run-test character-pick
./client.sh 347-mail3 down; ./client.sh 347-mail3 run-test mail-send
```
