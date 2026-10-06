# 347-mail2 - the verdict on `mail-send` (root repo `ed50b0c`, 2026-10-06)

**Subject under test:** root repo `/home/accoleon/wowmidnight` at `ed50b0c` (branch `main` = `bots`).
`./client.sh run-test` reads `tools/client-testing/` from that root repo; the slice's own tree only
supplies the worldserver binary (banner `TrinityCore rev. fcc06ab50ca8`, `bots` branch).

**Stack:** `slice-347-mail2` (`slice/slice-347-mail2`), bot pool **0**.

- The first stack was created with the default `--bots 2`; `SELECT name FROM characters WHERE online=1`
  then returned `Chana, Trailbot, Furybot, Rayna`, so `character-pick`/`mail-send`'s
  `assert-db ... == Rayna` cannot hold. Both tests' own headers say to run on a `--bots 0` clone, so the
  stack was recreated with `bots=0` and **all three runs below are from that one stack**.
- Each run started from a stopped client (`./client.sh slice-347-mail2 down`, exit 0), since every test
  begins with `launch`.

## Exit codes

| # | command | exit |
|---|---------|------|
| 1 | `./client.sh slice-347-mail2 run-test enters-world` | **0** |
| 2 | `./client.sh slice-347-mail2 run-test character-pick` | **0** |
| 3 | `./client.sh slice-347-mail2 run-test mail-send` (run 1) | **1** |
| 3b | `./client.sh slice-347-mail2 run-test mail-send` (re-run, see below) | **1** |

### 1. enters-world - exit 0

```
  ok assert checksum_ok == true
ok test enters-world: 5 command(s)
```

It entered the last-played default (`in world: Chana is online`), which the test's header explicitly
blesses ("the claim here is 'be in the world', whoever the client had selected").

### 2. character-pick - exit 0

```
  ok assert-db 'SELECT name FROM characters WHERE guid=8' -> Rayna == Rayna
  ok assert-db 'SELECT name FROM characters WHERE online=1' -> Rayna == Rayna
ok test character-pick: 10 command(s)
```

### 3. mail-send - exit 1 (run 1 and the one allowed re-run both fail identically)

Verbatim ok / FAIL lines (run 2; run 1 is byte-identical up to the FAIL):

```
  ok wait-db 'SELECT online FROM characters WHERE guid=8' -> 0 == 0
  ok assert-db 'SELECT name FROM characters WHERE guid=8' -> Rayna == Rayna
  ok assert-db 'SELECT name FROM characters WHERE online=1' -> Rayna == Rayna
```

```
FAIL mail-send: mail-send.test:assert-db "SELECT COUNT(*) FROM mail WHERE subject='wbtest'" > 0
      assert-db failed: "SELECT COUNT(*) FROM mail WHERE subject='wbtest'" -> '0' > 0
```

The failing source line is **`tools/client-testing/tests/mail-send.test:52`**.

The re-run was the single allowed one, used as-is (same command, same stack). It failed at the same
assert with the same `'0' > 0` - i.e. the failure is deterministic, not the 1-in-3-5 click race.

## mail-send's DB, read immediately after the run

```
SELECT MAX(id), COUNT(*) FROM mail WHERE subject='wbtest'   -> 65, 1
SELECT money FROM characters WHERE guid=8                  -> 99970     (100000 - 30 c postage)
```

The row itself: `SELECT id,receiver,subject,deliver_time FROM mail WHERE subject='wbtest'`
-> `id=65  receiver=20  subject=wbtest  deliver_time=1791321620` (2026-10-06 14:20:20 PDT).

## Diagnosis - the test asserts before the server commits the mail

The `@news-close` hypothesis from the previous pass is **cleared**. The moment-of-failure shot is the
**post-send** state of the mail frame: the mailbox opened (MailFrame on the Send-Mail tab), To:/Subject
were composed and the send completed - WoW clears those fields and greys the Send button only after a
successful send. No "What's New" panel is on screen; the panel therefore did not block the mailbox
click, and its Close-button pixel is moot here.

What fails is a race between the send click and the very next line:

- Measured commit latency (faithful replication of the test's exact click/key tail, polling the DB):
  the `wbtest` row appears **0.234 s** after `click @mail-send` (first poll at ~0.1 s reads 0, second
  at ~0.23 s reads 1).
- The test's `assert-db` is the *next command with no intervening wait*: its `docker exec mysql` lands
  at ~0.1 s, inside that 0.2 s window, so it reads 0 while the row is committing. Hence 2/2 failures.

The send is real (row `receiver=20, subject=wbtest`; money dropped by exactly the 30 c postage, which
the row's own `mail` insert also proves). Fix belongs in the test: gate the first assert with a
`wait-db` (the pattern the test already uses for the login), e.g.
`wait-db "SELECT COUNT(*) FROM mail WHERE subject='wbtest'" ">" 0 30` before line 52.

## Shots (copied here from `stacks/active/slice-347-mail2/client-evidence/` before the reap)

| file | what |
|------|------|
| `20261006-141454-enters-world.png` | run 1's own `shot enters-world` (1280x720) |
| `20261006-141535-character-pick.png` | run 2's own `shot character-pick` (1280x720) |
| `20261006-141724-mail2-fail-state.png` | run 1's moment of failure (the test's own `shot mail-send` never ran - the failure precedes it) |
| `20261006-142034-mail2-fail2-state.png` | the re-run's moment of failure |
| `fail1-overview.jpg` / `fail2-overview.jpg` | halves of the two moment-of-failure shots |
| `fail1-mailframe-postsend.jpg` / `fail2-mailframe-postsend.jpg` | cropped mail frame, showing the cleared To:/Subject and greyed Send = post-send |

## Caveat on the DB after this file was written

The three controlled diagnostic sends used for the latency measurement (`racetest`, `racetwo`, and one
`wbtest` re-created) left `mail` rows `id=66,67,68` (all `receiver=20`) and guid 8's money at 99880.
The `MAX(id)/COUNT(*)/money` numbers reported in the section above were captured **immediately after
the test run**, before any diagnostic send.
