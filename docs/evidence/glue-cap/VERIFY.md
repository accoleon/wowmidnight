# glue-cap - item 348 (login-glue) end-to-end verification

- Slice: `glue-cap` (`--with-client`, bots 2), branch `slice/glue-cap`.
- Date: 2026-10-06. Verifier: GlueVerify.
- Scope: verify the `login-glue` screen state (`tools/client-testing/screen-state.py`), its DSL
  wiring, and `tests/first-login.test` against the live slice. No code or account data was changed.
- Tooling under test lives in the root checkout (`/home/accoleon/wowmidnight`), not in this worktree.

## 1. Stack up; realm reachable

`./stack.sh status glue-cap`

```
=== slice stack 'glue-cap' ===
  worktree : /home/accoleon/wowmidnight/stacks/active/glue-cap/tree (slice/glue-cap @ b8e6990bd8)
  configs  : /home/accoleon/wowmidnight/stacks/active/glue-cap/configs   logs: /home/accoleon/wowmidnight/stacks/active/glue-cap/logs/worldserver
  mysql    : /home/accoleon/wowmidnight/stacks/active/glue-cap/mysql (2.3G)
wow-glue-cap-bnetserver  Up 20 minutes
wow-glue-cap-client  Up 9 minutes
wow-glue-cap-db  Up 20 minutes (healthy)
wow-glue-cap-worldserver  Up 12 minutes
  binary   : TrinityCore rev. fcc06ab50ca8 2026-10-06 12:38:29 -0700 (bots branch) (Linux, x86_64, Release, Static)
  bots online: 2
  client   : running on 127.0.0.1 - drive it with ./client.sh glue-cap
```

`realmlist` is in the **auth** database, not `world`:

```
# against world:
ERROR 1146 (42S02) at line 1: Table 'world.realmlist' doesn't exist
# against auth, "SELECT name,flag FROM realmlist":
name    flag
Trinity 0
```

Realm reachable, `flag 0`.

Clean client state - `./client.sh glue-cap restart` (re-runs the entrypoint: new sway + `client-inputd`):

```
 Container wow-glue-cap-client Restarting
 Container wow-glue-cap-client Started

=== client restart: running ===
  compositor: alive - 48 globals, ipc ok - headless, socket wayland-1
```

`./client.sh glue-cap status`:

```
=== client 'glue-cap' ===
  container: running   portal: 127.0.0.1
  ...
  compositor: alive - 48 globals, ipc ok - headless, socket wayland-1
  seat     : [{"name":"seat0","capabilities":3,"focus":4,"devices":[{"identifier":"0:0:wlr_virtual_pointer_v1","name":"wlr_virtual_po
  inputs   : 2 device(s) - no /dev/input; client-inputd holds the keyboard+pointer capabilities
  inputd   : ready  1280x720 (pointer fifo: /home/accoleon/wowmidnight/stacks/active/glue-cap/client-state/input.fifo)
  ...
  screen   : Switching to screen="CharacterSelect"   launcher log: /home/accoleon/wowmidnight/stacks/active/glue-cap/client-state/launcher.log
```

Compositor alive, inputd ready.

## 2. `launch --no-wait` returns at once

```
$ ./client.sh glue-cap launch --no-wait          # elapsed 2s, rc 0
=== Launching the game client -> 127.0.0.1 ===
started
  not waiting (--no-wait); watch with: ./client.sh glue-cap logs --which general
```

`--no-wait` is honoured: 2 s, not the default 150 s `launch` wait. (Confirmed necessary - the licence
picker has not opened the world socket :8185, so a waiting `launch` could only time out.)

## 3. The new `login-glue` detector on a live frame

CLI syntax: the timeout is `--timeout SECS`, not a positional. Both the wrong and the right form:

```
$ ./client.sh glue-cap screen --wait-for login-glue 60
error: unknown option for screen: 60
rc=1

$ ./client.sh glue-cap screen --wait-for login-glue --timeout 60
login-glue
rc=0
```

`screen --json` for the facts:

```
$ ./client.sh glue-cap screen --json
warning: this client was launched WITH the harness (launch-mode says harness=on): its overlay is a 1180x300 box anchored TOPLEFT at the TOOLTIP strata, over the LFG ready dialog - this shot may not be usable as evidence; relaunch with: ./client.sh glue-cap launch --no-harness
{"back_red": 0.0, "centre": 17.9, "corners": 5.6, "login_art": 10.1, "ring_vote": 0.0, "state": "login-glue", "warband_bar": 0.0}
rc=0
```

`login_art=10.1` (the account-login art), `warband_bar=0.0`, `ring_vote=0.0`.

## 4. Negative control

```
$ ./client.sh glue-cap screen --wait-for character-list --timeout 5
login-glue
screen --wait-for character-list timed out after 5s
rc=1
```

It prints the *real* state (`login-glue`) and exits 1 - the detector is not just returning success.

## 5. `run-test first-login` - full output

```
$ ./client.sh glue-cap run-test first-login
=== test first-login (slice glue-cap) ===
+ /home/accoleon/wowmidnight/client.sh glue-cap launch --no-wait

=== Launching the game client -> 127.0.0.1 ===
started
  not waiting (--no-wait); watch with: ./client.sh glue-cap logs --which general
+ /home/accoleon/wowmidnight/client.sh glue-cap screen --wait-for login-glue --timeout 60
login-glue
+ /home/accoleon/wowmidnight/client.sh glue-cap key Down
injected
sent (evdev keycodes through keyinject): Down
+ /home/accoleon/wowmidnight/client.sh glue-cap key Return
injected
sent (evdev keycodes through keyinject): Return
+ /home/accoleon/wowmidnight/client.sh glue-cap click 648 186 left
  geometry : undecorated and exactly 1280x720 at 0,0 - coordinates are exact
clicked 648,186 button left
+ /home/accoleon/wowmidnight/client.sh glue-cap click 648 186 left
  geometry : undecorated and exactly 1280x720 at 0,0 - coordinates are exact
clicked 648,186 button left
+ /home/accoleon/wowmidnight/client.sh glue-cap click 741 568 left
  geometry : undecorated and exactly 1280x720 at 0,0 - coordinates are exact
clicked 741,568 button left
+ /home/accoleon/wowmidnight/client.sh glue-cap enter-world

=== Enter World ===
injected
  Return did not enter the world yet - sending it again (keyinject, compositor-scoped)
injected
  in world: Chana is online
  screenshot: ./client.sh glue-cap shot --name in-world
+ /home/accoleon/wowmidnight/client.sh glue-cap read --wait-for version=1 --timeout 30
  geometry : undecorated and exactly 1280x720 at 0,0 - coordinates are exact
{"version": 1, "sequence": 6, "checksum_ok": true, "field_count": 30, "fields": {"health_max": 545, "power_max": 100, "x": 2414, "y": -5622, "z": 0.0, "facing": 3.65, "aura_count": 3, "bag_free": 60, "bag_items": 4, "lfg_state": 0, "lfg_role_queued": 0, "lfg_role_drawn": 2}}
+ /home/accoleon/wowmidnight/client.sh glue-cap read
  ok assert checksum_ok == true
+ /home/accoleon/wowmidnight/client.sh glue-cap shot --name first-login
  geometry : undecorated and exactly 1280x720 at 0,0 - coordinates are exact
warning: this client was launched WITH the harness (launch-mode says harness=on): its overlay is a 1180x300 box anchored TOPLEFT at the TOOLTIP strata, over the LFG ready dialog - this shot may not be usable as evidence; relaunch with: ./client.sh glue-cap launch --no-harness
/home/accoleon/wowmidnight/stacks/active/glue-cap/client-evidence/20261006-174751-first-login.png  (1280x720 1.19632MB)

ok test first-login: 11 command(s)
rc=0
```

Every command's line is `ok` (the only assertion, `assert checksum_ok == true`, printed `ok`); the test
exits **rc 0**. The DSL's `wait-screen login-glue 60` is translated by the action parser to
`screen --wait-for login-glue --timeout 60` (visible as the `+` line), so the positional timeout form
works *inside* the test even though the `screen` subcommand itself rejects it.

The client entered the world as **Chana**; `characters.characters` shows Chana online.

## 6. Licence-row finding

Read off a 4x crop of the committed shots (the same three entries the peer's 350% crop in
`EVIDENCE.md` records):

- `licence-picker.png`: the popup `Select an account` lists three entries - **row 1 `WoW2` (blue
  default highlight)**, row 2 `WoW1`, row 3 `WoW1` (dimmed/grey).
- `licence-picker-row2.png`: the highlight is on **row 2 `WoW1`** after one `Down`.

The rows map to the slice's two licences (the dim third entry is a duplicate/placeholder):

```
SELECT a.id,a.username,a.battlenet_index,
       (SELECT COUNT(*) FROM characters.characters c WHERE c.account=a.id) chars
FROM auth.account a WHERE a.battlenet_account=1;
id  username  battlenet_index  chars
1   1#1       1                5
38  1#2       2                0
```

`characters` for those accounts:

```
account 1 : Chana(1), Amelia(2), Kath(3), Andra(4), Rayna(8)
account 38: (none)
```

`WoW1`/`WoW2` are the licence labels for `battlenet_index` 1/2, so the picker's **default highlight is
row 1 = `WoW2` = account 38, which has 0 characters**. The flow's `list-pick Amelia` resolves through
`tools/client-testing/licence-rows.txt` to **row 2** and presses `Down` once - the run shows exactly
one `key Down` then `key Return` (the `+` lines in section 5) - and row 2 is `WoW1` = **account 1**,
whose characters include Amelia and Chana.

That is the row the flow selected, and the server confirms it: the session that entered the world was
account 1, not 38:

```
(worldserver.log) Received not handled opcode [...] from [Player: Chana Player-1-00000001, Account: 1]
```

No `Account: 38` line exists anywhere in the worldserver log. Because the default row (`WoW2`,
account 38) has **no characters**, a login that reached the world at all proves the `Down` moved the
highlight off it - the successful account-1 session is the evidence that `list-pick`'s Down/RETURN
landed on row 2.

The character it entered as, **Chana**, is account 1's last-played default
(`glue-character-list.png`; same landing already noted in `tests/enters-world.test`): `first-login`
does not select a character, it accepts the list's default. The flow's three realm clicks (`648 186`
x2, `741 568`) were no-ops on this run - with the realm reachable (`flag 0`) the client goes licence
-> character list without the Realm Selection dialog - and landed harmlessly on the list.

So nothing is mismatched: the picker's default row is the empty licence, the recorded row-2 pick moves
off it, and the flow enters the world as account 1's last-played character. Reported as a measurement;
nothing was changed (the picker row / account data is the slice's, and the name->row table is
root-checkout tooling outside this worktree).

## 7. Post-flow state

```
$ ./client.sh glue-cap screen
in-world
rc=0
```

The classifier reads **in-world** after the flow (before it, the same client read `login-glue` / on
restart `CharacterSelect`).

## Shots

- `licence-picker.png` - the `login-glue` frame: the battle.net licence picker, row 1 `WoW2` highlighted (default).
- `licence-picker-row2.png` - the picker with row 2 `WoW1` highlighted (the "row 2" state the table names).
- `first-login-in-world.png` - the client in the world after `run-test first-login`
  (the WowTestHarness overlay is present: this run used the default `launch --no-wait`, harness on).
