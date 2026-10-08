# glue-cap - labelled frames of the battle.net licence picker and the Realm Selection dialog

Roadmap item 348 (`tools/client-testing/screen-state.py`) has a `login-glue` state with **no fixture**:
every glue attempt in the corpus is a Warband character list, and the code's own comment says why
("the Burralis launcher fills the credentials from the slice's `login.txt`, so the licence picker and
the realm dialog never draw"). This slice makes both draw and captures them at 1280x720.

* slice **`glue-cap`**, branch **`slice/glue-cap`** from `bots @ fcc06ab50ca8b4f43310daafcd297c03dff1e977`
  (`bots=2`, `withClient=true`), portless containers under `stacks/active/glue-cap/`.
* Client driven with `wow_client` / `client.sh`; every frame below is a `grim` capture of the whole
  output and passed `client.sh`'s geometry gate (`undecorated and exactly 1280x720 at 0,0`), i.e. no
  `--force` was needed.

## The two facts that make the screens draw

### 1. A second game licence on battle.net account 1 (this is what makes the picker draw)

The slice's own auth DB, the recipe's statement verbatim:

```sql
INSERT INTO account (username,salt,verifier,email,reg_mail,expansion,battlenet_account,battlenet_index)
VALUES ('1#2',UNHEX(REPEAT('00',32)),UNHEX(REPEAT('00',32)),'TEST@TEST','TEST@TEST',11,1,2);
```

Read back immediately (this is the **only** row inserted; `1#1` is the template's own licence):

```
id      username  battlenet_account  battlenet_index  expansion
1       1#1       1                  1                11
38      1#2       1                  2                11
```

**No bnetserver restart was needed.** The bnetserver had been up since the slice's creation, the row
was inserted with the stack live, and the picker drew on the next `launch` - the game-account list is
read per login, not cached in the process.

### 2. The client's cached licence choice did NOT have to be cleared

`stacks/active/glue-cap/client/_retail_/WTF/Config.wtf` still carries the template's
`SET accountList "!WoW1|"` and was never edited in this slice. Once battle.net account 1 had two
licences the picker drew anyway (`glue-picker.png`, taken before any client-tree edit).

**Falsified along the way:** moving the cached account directory `WTF/Account/1#1` out of the tree
(to `WTF/Account-1#1.bak`) changed *nothing* about the picker - both states draw the same three
entries (see `glue-picker.png` vs `glue-picker-with-cached-row.png`, taken before and after the move).

### 3. The Realm Selection dialog is gated on the realm being REACHABLE, not on the licence

With the worldserver up the client accepts the licence and goes **straight to the Warband character
list**: the realm list has exactly one realm (`Trinity`, `flag` 0) and the client takes it silently
(`glue-after-realm.png`). The dialog only draws when the realm is not usable:

```
$ docker stop wow-glue-cap-worldserver ; sleep 15
$ SELECT id, name, address, port, flag, population FROM realmlist;   # auth DB, slice copy
id  name     address    port  flag  population
1   Trinity  127.0.0.1  8185  2     0          <- flag 2 = RealmFlags::OFFLINE
```

Launched into that state (licence picker -> accept) the client draws **`glue-realm.png`**, whose
Population column literally reads `Offline`.

This is exactly what `docs/evidence/347-verify/EVIDENCE.md` recorded from the other direction ("the
slice was stood up with `noWait=true`, so the client launched while the worldserver was still booting
and the first launch stopped on the Realm Selection dialog"). The worldserver was started again after
the capture; its next boot put `flag` back to 0.

## The frames

| path (in this directory) | what it visibly shows |
|---|---|
| `glue-picker.png` | **the licence picker** - popup `World of Warcraft Accounts` titled `Select an account`, over the client's `AccountLogin` screen (Account Name / Password / Log In still visible behind it). List rows, read off a 350% crop: `WoW2` (row 1, **highlighted - blue selection bar**), `WoW1` (row 2), `WoW1` (row 3, **dimmed/greyed**), with the list's scrollbar arrow at the right. Buttons `Accept` (left) and `Cancel` (right) at the bottom of the dialog. |
| `glue-picker-row2.png` | the same dialog and the same three entries, but the blue selection bar is on **row 2 (`WoW1`)** after one `Down` - the default highlight is *not* stable and the recorded `list-pick` is right to press Down explicitly. |
| `glue-picker-with-cached-row.png` | the same dialog captured **before** the cached account dir was moved; identical three entries - the control for fact 2 above. |
| `glue-realm.png` | **the Realm Selection dialog** - title `Realm Selection` + red close `X`; table header `Realm Name \| Type \| Characters \| Population`; one row `Trinity \| Normal \| (5) \| Offline`; a vertical scrollbar on the right; buttons `Okay` and `Cancel` at the bottom (the seat pointer is parked on `Okay`). |
| `glue-character-list.png` | **the control**, and the screen the flow lands on when the realm *is* reachable: `WARBAND CHARACTER LIST` - the logo, the `MODE / SHOP / MENU / REALMS / CAMPSITES` tabs, the Favorites rows `Amelia` (level 17 Paladin, The Stockade), `Rayna` (level 10 Warrior, Stormwind City), `Andra` (level 90 Paladin, Stormwind City) and `Chana` (level 9 Death Knight, **highlighted gold** as the last-played default), the Search box, `Create Character`, the centred `Chana` + `Enter World`, and `Back` bottom-left. No realm dialog is drawn in this state. |
| `glue-realm-session-General.log` | the client's own `Logs/General.log` of the session that drew `glue-realm.png` (see below). |
| `glue-charselect-session-General.log` | the client's own `Logs/General.log` of the session that drew `glue-character-list.png` - the picker and the character list, in one session (see below). |

Measured dialog geometry worth recording (1280x720, from the 350%/220% crops; the numbers agree with
the tables in `tools/client-testing/spots.txt`):

* picker list rows sit at x ~528-748, y ~317 (row 1) / ~336 (row 2) / ~351 (row 3, dim);
* realm dialog: the realm row at y ~183 - the recorded `@realm-row 648 186` is this row; `Okay` at
  ~(735, 563), read off the same frame - within ~8 px of the recorded `@realm-okay 741 568`, which is
  why that spot worked on 347-verify. Both numbers are frame-reading accuracy, not UI rects.

## The client's own screen names

`Logs/*.log` stay 0 bytes while the client runs and flush at **exit**; `client.sh down` (container
stop) does not flush them either. A graceful exit - `client.sh glue-cap key alt+F4`, sent through
keyinject to the running client - flushed `General.log`, and `launch` deletes `Logs/*.log` at the next
start, so the file was copied out before the next cycle. Verbatim (the realm session; the client's
clock is UTC, the shell's is PDT):

```
10/7 00:33:42.654  [N][Lua] Screen invalid. Changing from="none" to="login"
10/7 00:33:42.654  [N][Lua] Switching to screen="AccountLogin" (from "none")
10/7 00:33:42.656  [N][Lua] From EnsureValidScreen
10/7 00:33:42.657  [W][BnetOverlay] Overlay is disabled.  Only internal builds and public China builds have it.
10/7 00:34:13.867  [N][Lua] Screen invalid. Changing from="login" to="realmlist"
10/7 00:34:13.867  [N][Lua] Switching to screen="RealmListUI" (from "login")
10/7 00:34:13.868  [N][Lua] From EnsureValidScreen
10/7 00:35:19.536  [N][Glues] Shutdown()
10/7 00:35:19.536  [N][Glues] Suspend()
```

Three facts a `login-glue` detector should be built on:

* the **licence picker is not a screen of its own** - the client's state is `login` /
  `Switching to screen="AccountLogin"`, and the picker is a popup drawn over that glue screen
  (the very same state a bare login screen has - a detector cannot separate the two by screen name);
* the **realm dialog is `Switching to screen="RealmListUI"`** (state `realmlist`) - the one marker
  that separates it from both the login screen and the character list;
* with a reachable realm the client goes `login` -> `charselect` **without** the realm screen
  (`Switching to screen="CharacterSelect"`).

`glue-charselect-session-General.log` is the same file from the next session, in which the licence
picker was on screen and the worldserver was up - one session covering both the picker and the
character list (verbatim):

```
10/7 00:38:14.106  [N][Lua] Screen invalid. Changing from="none" to="login"
10/7 00:38:14.106  [N][Lua] Switching to screen="AccountLogin" (from "none")
10/7 00:38:50.228  [N][NetClient] Connecting conn="(enum)0" connPtr="000000002449a260" protocol="(enum)0"
10/7 00:38:50.271  [N][Lua] Screen invalid. Changing from="login" to="charselect"
10/7 00:38:50.868  [N][Lua] Switching to screen="CharacterSelect" (from "login")
10/7 00:38:55.820  [N][Glues] Shutdown()
10/7 00:38:55.822  [N][Glues] Suspend()
```

Frame/session mapping, so each frame's state name is the client's own: `glue-realm.png` was captured
at 17:34:15 (PDT) = 00:34:15 in its log, inside the `RealmListUI` window, and `glue-character-list.png`
at 17:38:52 = 00:38:52, inside the `CharacterSelect` window (the net connection that precedes it at
00:38:50 is the realm connect the licence accept triggered). `glue-picker.png` /
`glue-picker-row2.png` were captured in the 17:29 session, whose `General.log` was deleted by the
next `launch` (`client.sh launch` does `rm -f Logs/*.log`) - the **picker's** own screenshot has no
surviving log, so its state name (`AccountLogin`) is the one both later sessions recorded while the
picker was up.

## Fallbacks tried, in order

1. **DB row only, client tree untouched** - the picker drew (`glue-picker.png`). Nothing else was
   needed for it; the `Config.wtf` `accountList` key stayed as shipped.
2. **Cached account dir moved away** (`WTF/Account/1#1` -> `WTF/Account-1#1.bak`, client stopped) -
   same three picker entries, and the realm dialog still did not draw with the worldserver up.
   Falsifies "the cached licence/realm choice suppresses these screens".
3. **Licence accepted with the worldserver up** - straight to the Warband list
   (`glue-character-list.png`, whose session log names `AccountLogin` -> `CharacterSelect`); no realm
   dialog. Repeated after the frame commit to capture that log.
4. **Worldserver stopped** (`docker stop wow-glue-cap-worldserver`) - `realmlist.flag` = 2, the client
   drew the Realm Selection dialog after the licence was accepted (`glue-realm.png`). Worldserver
   started again afterwards; `flag` returned to 0.
5. Not needed: a *fresh* client prefix (slice346-warbound's route). The two frames above are the
   deliverable, and they were reached on the template's own prefix.

## Provenance / commands

```
./stack.sh new glue-cap --bots 2 --with-client
wow_stack db glue-cap --db auth   "INSERT INTO account (...) VALUES ('1#2', ...);"      # the row above
wow_client launch  glue-cap --no-harness --wait 40|45      # picker blocks the :8185 socket -> NOT logged in
wow_client shot    glue-cap --name glue-picker             # 1280x720, geometry gate exact
wow_client client-actions glue-cap licence-pick 2          # key Down ; key Return
wow_client shot    glue-cap --name glue-realm              # with the worldserver stopped
wow_client key     glue-cap alt+F4                         # graceful exit -> Logs/General.log flushes
```

The full-size originals (1 MB PNG, 1280x720) also live in the slice's `client-evidence/` while the
stack is up; the copies here are the committed record.
