# Item 347 - read a protected UI frame, open a mailbox for real, and send a mail

Slice **`347-mail`** (branch `slice/347-mail`, off `bots`), 2026-10-06, created with
`wow_stack op=new slice=347-mail bots=0 withClient=true noWait=true`
(0 bots: they would sit in `characters.online` and in the Server.log mail grep).
The harness is **`bf9aab8`, unmodified** - `./client.sh 347-mail addon install` was run before the
first launch; nothing under `tools/**` was touched.

Character: **Rayna** (guid 8, Human Warrior 10, game account 1, map 0), moved by SQL on the slice DB
to 2.4 yards from the real mailbox gobject **220465** (`entry 204988`, `gameobject_template.type=19`,
`-8353.33 645.087 95.317`), facing it:

```sql
UPDATE characters SET position_x=-8351.0, position_y=645.5, position_z=95.4,
       orientation=4.537, map=0, online=0 WHERE guid=8;   -- while logged out
UPDATE characters SET money=100000 WHERE guid=8;           -- also while logged out (see Part C)
```

**Result: A + B + C all passed** - the readback, the real-interaction mailbox open, and a
`CMSG_SEND_MAIL` that the server turned into `mail` row **64**.

---

## Coordinates used

Every pixel the run sent, in order. Coordinates are in the 1280x720 output space that
`client.sh move|click x y` takes (the gate reads `undecorated and exactly 1280x720 at 0,0`).

| # | op | what it is | worked? what was seen |
|---|---|---|---|
| 1 | `click 1056 300 left` | character list, the **Rayna** row | yes - shot `03-rayna-selected` shows Rayna highlighted; `enter-world` then logged her in |
| 2 | `move {680,710,740,770,800,830} x {320,350,380,410}` (24 warps) | mailbox hunt with `/wth mail scan on` | yes - the tooltip poller recorded `tip="Mailbox"` at pixel **(680,380)** |
| 3 | `click 680 380 right` | that mailbox pixel | **no** - `/wth mail open` answered `the mail frame is NOT visible` |
| 4 | `move 680 380` + `button right press` + `button right release` | same, as a settled move then a press/release pair | **no** - still not visible |
| 5 | `move 772 372`, `click 772 372 left` | the mailbox's own pixel (the bannered pillar) | **yes** - the mail frame opened (`mailframe=true`); shot `10-leftclick` |
| 6 | `click 132 519 left` | `MailFrameTab2` ("Send Mail"), centre from the bar's rect | yes - `MailFrameTab2:ui_sel_enabled` went 1 -> 0 (it became the selected tab) |
| 7 | `click 150 148 left` | `SendMailNameEditBox` ("To:"), centre from the bar | yes - `SendMailMailButton:ui_sel_enabled` 0 -> 1 after the name was typed |
| 8 | `click 212 492 left` (13:20:58) | `SendMailMailButton` ("Send") | **no** - no CMSG, and no UI-error text (0 red pixels in y100..230); the click was swallowed |
| 9 | `click 772 372 left` (13:22:30) | reopen the mailbox (it had been closed by the second `key Escape`) | yes |
| 10 | `click 132 519 left`, `click 150 148 left` | Send Mail tab, To: box | yes |
| 11 | `key ctrl+a`, `key Delete`, `key H a v o c t e s t` | clear + type the recipient | yes - shot `22-recipient2` shows `havoctest` in the To: field and a **red (enabled) Send button** |
| 12 | `click 212 492 left` (13:23:03) | Send | **the client itself answered**: the UI error `You don't have enough money.` (shot `c-money-refusal`) |
| 13 | `key Escape`, then `/logout` | leave the world so the SQL money grant cannot be overwritten by the logout save | yes |
| 14 | `click 132 519 left`, `click 150 148 left` | after the relog: Send Mail tab, To: box | yes |
| 15 | `key ctrl+a`, `key Delete`, `key H a v o c t e s t` | recipient | yes |
| 16 | `click 202 169 left`, `key w b t e s t` | `SendMailSubjectEditBox` (99,160 206x19), centre (202,169) | yes |
| 17 | `click 212 492 left` (13:24:47) | Send | **YES - `mail` row 64 was created** (shot `c-mail-sent`) |
| 18 | `move 212 492`, `move 5 5` | Part A aim loop, pinned `SendMailMailButton` | the read follows the pin (rect correct); `ui_sel_hover` never appears - see "Harness defects" |
| 19 | `click 300 115 left` | mail-frame chrome, used to *defocus* the To: edit box so `/wth ...` reaches chat | yes |
| 20 | `key Escape` (13:29:25) | close the mail frame again | yes - shot `screens/b-closed-before.jpg` shows no mail frame |
| 21 | `click 680 380 right` (13:29:27) | **the same click as #3, from the same closed state** | **yes** - the mail frame opened; shot `screens/b-rightclick-680-opened.jpg` |

Frame rects measured with `/wth ui select <name>` + `./client.sh 347-mail read`
(each read `checksum_ok: true`; `factor=0.9375 = 720/768`):

| frame | `ui_sel_x,y,w,h` | enabled | fact line (chat) |
|---|---|---|---|
| `MailFrame` (container) | 0,720,0,0 | (absent) | `screen=0,720-0,720 centre=0,720 factor=0.9375` |
| `MailFrameTab1` (Inbox) | 28,504,68,30 | 0 (selected) / 1 | - |
| `MailFrameTab2` (Send Mail) | 98,504,68,30 | 1 -> 0 (selected) | - |
| `SendMailFrame` | 15,109,360,480 | - | - |
| `SendMailNameEditBox` | 99,137,102,23 | 1 | `screen=99,136-201,160 centre=150,148 factor=0.9375` |
| `SendMailSubjectEditBox` | 99,160,206,19 | 1 | - |
| `SendMailBodyEditBox` | 41,196,253,188 (56 on the Send tab) | 1 | - |
| `SendMailMailButton` ("Send") | 175,482,75,21 | 0 -> 1 -> 1 | `screen=175,481-250,502 centre=212,492 factor=0.9375` |
| `PlayerFrame` (control) | 141,392,218,94 | 1 | - |

The bar's integer rect and the text fact line agree to the pixel (bar centre 212.5,492.5 vs fact
`centre=212,492`; bar 175,482 75x21 vs fact `175,481-250,502`) - **one conversion feeds both** - and
the rendered button was measured directly out of the PNG (raw PNG scan for the enabled button's red,
no image scaling): the red pixels of the Send + Cancel row span columns 156..298 and rows 483..503,
so the bar's y range (482..502) is the button row's, to a pixel.

## Part A - the protected-frame readback (PASS)

Pinned reads, mail frame open (`./client.sh 347-mail read`, JSON verbatim):

```json
MailFrameTab1   seq 447 cksum True {'ui_sel_x': 28, 'ui_sel_y': 504, 'ui_sel_w': 68, 'ui_sel_h': 30, 'ui_sel_enabled': 0}
MailFrameTab2   seq 459 cksum True {'ui_sel_x': 98, 'ui_sel_y': 504, 'ui_sel_w': 68, 'ui_sel_h': 30, 'ui_sel_enabled': 1}
SendMailNameEditBox seq 473 cksum True {'ui_sel_x': 99, 'ui_sel_y': 137, 'ui_sel_w': 102, 'ui_sel_h': 23, 'ui_sel_enabled': 1}
SendMailSubjectEditBox seq 513 cksum True {'ui_sel_x': 99, 'ui_sel_y': 160, 'ui_sel_w': 206, 'ui_sel_h': 19, 'ui_sel_enabled': 1}
SendMailBodyEditBox seq 526 cksum True {'ui_sel_x': 41, 'ui_sel_y': 196, 'ui_sel_w': 253, 'ui_sel_h': 188, 'ui_sel_enabled': 1}
SendMailMailButton seq 499 cksum True {'ui_sel_x': 175, 'ui_sel_y': 482, 'ui_sel_w': 75, 'ui_sel_h': 21, 'ui_sel_enabled': 0}
SendMailFrame (container) seq 418 cksum True {'ui_sel_x': 15, 'ui_sel_y': 109, 'ui_sel_w': 360, 'ui_sel_h': 480}
```

`MailFrame` itself is a zero-size container: pinned it read `ui_sel_x=0, ui_sel_y=720,
ui_sel_w=0, ui_sel_h=0` and the fact line said `screen=0,720-0,720 centre=0,720 factor=0.9375`.
The two agree, and both are the *zero-size* answer - not a fabricated coordinate.

**These frames answer nil to `GetLeft`/`GetTop`** (point-to-point anchors, 346's measurement), so the
rects above come from `Region:GetBoundsRect()` - the path under test - and a mail-framed fact line
with a plausible centre and no error is the proof it is in play.

The aim half: pinning `SendMailMailButton` and reading with the cursor at its centre gives the same
rect, and clicking (212,492) provokes the button's own OnClick (the money error proves it). What does
**not** work is the dynamic half of the group - see "Harness defects".

## Part B - the mailbox is opened by a real interaction (PASS)

Tooltip-poller sample that carried the pixel (JSON from
`client-evidence/20261006-131639-addon-dump.json`, `addon dump`):

```json
{"at": {"date": "2026-10-06 20:16:22", "unix": 1791317782, "uptime": 259474.217},
 "cursor": {"x": 725.33331298828, "y": 362.66662597656},
 "mailFrame": false, "mailbox": true,
 "pixel": {"x": 679.99998092651, "y": 380.00003814697},
 "tip": "Mailbox", "why": "scan"}
```

After `move 772 372` + `click 772 372 left`:

```
[WTH] mail: #6 cursor=822.4,372.3 pixel=770,371 tip="Mailbox" mailbox=true mailframe=true focus=nil
[WTH] mail: the mail frame IS visible - a send from here carries a real mailbox
```

and the Inbox/Send Mail tabs are drawn in `screens/b-mailbox-opened-by-click.jpg`.

### The click is occasionally swallowed - and it is not the button or the pixel

In the first session a **right** click at (680,380) - a pixel the tooltip poller had just marked
`mailbox=true` - did not open the frame, twice (as a `click`, and again as a settled `move` followed
by a separate `button right press` / `button right release`); a **left** click at (772,372) then did.
That looked like "the wrong button" or "the tooltip pixel is not the clickable pixel", so it was
re-tested cleanly at the end of the run:

* `key Escape` closes the frame (`screens/b-closed-before.jpg` - no mail frame on screen),
* then `click 680 380 right`, the **identical** command that had failed twice - **it opened the mail
  frame** (`screens/b-rightclick-680-opened.jpg`).

So neither the button nor the pixel discriminates: both buttons open this mailbox, and the pixel the
tooltip poller names is inside the object's click box. What varies is whether the click *lands* -
the same flakiness as coordinate #8 in the table above, where one of three identical clicks on an
enabled `SendMailMailButton` produced neither the client's refusal error nor a packet. The click path
writes `frame` / `button N 1` / `frame` / `sleep 60` / `button N 0` into the fifo right after a
compositor-side cursor warp; a click delivered while the client is still consuming that warp (the
first click after a burst of `move` warps, in both observed misses) is lost, and the failure is
silent.

**Consequence for a driver**: a click is a *request*, not an action. Verify it (a screenshot, the
bar, or the server state) and retry; never assume the frame/packet followed.

## Part C - a `CMSG_SEND_MAIL` reaches the server (PASS)

Before: `SELECT MAX(id) FROM mail` = **63**. After the Send click at (212,492):

```
max_id  n
64      64

id  messageType  subject  body  receiver  deliver_time
64  0            wbtest          20        1791318281
```

`receiver 20` is **Havoctest** (guid 20, Blood Elf - the cross-faction recipient of item 346's `:166`
verdict); subject `wbtest`; body empty. The client cleared the compose form, the player frame reads
`9 99 70` (10 g minus the 30 c postage), and Rayna's row confirms it: `money` 100000 -> **99970**.
The Server.log does **not** record it -
`op=logs grep='sending mail to|MAIL_ERR|SendMail' match=count` -> `0 / 0 / 0` before and after, and
`grep='SEND_MAIL|mail' match=tail` returns only the boot lines (`Loading mail loot templates...`,
`Mail timer set to: 960 ...`) - so this worldserver logs neither the opcode nor the send, and the
`mail` row is the evidence.

Step 8 of the brief (the untainted **file** macro, 346 §7) was **not attempted**: it is conditional on
step 7 emitting nothing, and step 7 emitted `CMSG_SEND_MAIL`. No WTF file was written, so there are no
`macros-cache.txt` / `bindings-cache.wtf` contents to report. The addon-created-macro taint question
(gap 1) is therefore still open; the pointer route makes it moot for a mail send.

Two real findings on the way there:

1. **The Send click is refused by the client itself when the sender has no money.**
   With `money = 0` the click at the same pixel (13:23:03) produced the UI error
   `You don't have enough money.` - `screens/c-money-refusal.jpg` - and no packet. The error is the
   proof that the click *did* reach the enabled button, and it was the only thing standing between
   the click and the packet. (`money` was granted by SQL while logged out, so the logout save could
   not overwrite it.)
2. **An enabled button is not enough to make the click land.** The identical click at 13:20:58 (same
   pixel, `ui_sel_enabled: 1`) left no error text and no packet: one of three clicks at that pixel was
   swallowed. A driver must click, then verify (the money error / the DB), never assume.

### The op sequence (the `.test` file this becomes)

```
client.sh 347-mail launch
client.sh 347-mail click 1056 300 left        # character list: Rayna
client.sh 347-mail enter-world
# (SQL: park the character 2.4 yd from a MAILBOX gobject, facing it)
client.sh 347-mail move 772 372
client.sh 347-mail click 772 372 right        # the mailbox (either button opens it - see Part B)
# verify the frame is up before the next step - a click can be swallowed, and the harness has no
# "is MailFrame visible" cell: the proof is a shot, or /wth mail open's sample in the dump
client.sh 347-mail click 132 519 left         # MailFrameTab2 = "Send Mail"   (rect 98,504 68x30)
client.sh 347-mail click 150 148 left         # SendMailNameEditBox "To:"     (rect 99,137 102x23)
client.sh 347-mail key ctrl+a
client.sh 347-mail key Delete
client.sh 347-mail key H a v o c t e s t
client.sh 347-mail click 202 169 left         # SendMailSubjectEditBox        (rect 99,160 206x19)
client.sh 347-mail key w b t e s t
client.sh 347-mail click 212 492 left         # SendMailMailButton "Send"     (rect 175,482 75x21)
```

Facts a `.test` has to respect, all measured here:

* the character must **have money** (>= the 30 c postage) or the client refuses with its own error;
* `key H` types a **lowercase** `h` (keyinject taps the letter's level; the uppercase keysym name did
  not produce a shifted letter) - harmless for a mail recipient, which is case-insensitive;
* every `./client.sh ... type '/wth ...'` **after** an edit box has focus lands in that edit box, not
  in chat: the Return first advances the mail form (To: -> Subject:) and the rest of the line becomes
  the subject. Defocus first (a click on the frame's chrome, `click 300 115 left`), or the chat
  command silently never runs;
* a second `key Escape` **closes** the mail frame (the first only clears the edit box focus).

---

## The client-action DSL (`tools/client-testing/client-actions.py`, `client.sh run-test`)

Run against this live client, as the addendum asked.

`./client.sh 347-mail run-test enters-world --dry-run` -> **rc 0**, 10 commands:

```
+ /home/accoleon/wowmidnight/client.sh 347-mail launch
+ /home/accoleon/wowmidnight/client.sh 347-mail key Down
+ /home/accoleon/wowmidnight/client.sh 347-mail key Return
+ /home/accoleon/wowmidnight/client.sh 347-mail click 648 186 left
+ /home/accoleon/wowmidnight/client.sh 347-mail click 648 186 left
+ /home/accoleon/wowmidnight/client.sh 347-mail click 741 568 left
+ /home/accoleon/wowmidnight/client.sh 347-mail enter-world
+ /home/accoleon/wowmidnight/client.sh 347-mail read --wait-for version=1 --timeout 30
+ /home/accoleon/wowmidnight/client.sh 347-mail read
  would assert checksum_ok == true (dry run: not read)
+ /home/accoleon/wowmidnight/client.sh 347-mail shot --name enters-world
```

`./client.sh 347-mail run-test enters-world` (after `./client.sh 347-mail down`) -> **rc 0**:

```
ok test enters-world: 10 command(s)
  ok assert checksum_ok == true
  in world: Rayna is online
  {"version": 1, "sequence": 3, "checksum_ok": true, "field_count": 30, "fields": {...}}
```

So the DSL runs end to end on a live client. Two measurement notes:

* **there is no `character-select` step in the committed `enters-world` test** - the dry run above is
  the whole test. It relies on the character the client has selected, which on this slice is the
  last-played one (Rayna).
* `enter-world` **needed Return twice** on the cold launch (`Return did not enter the world yet -
  sending it again`); the one-Return assumption did not hold here, `client.sh` recovered internally.

`./client.sh 347-mail client-actions character-select Amelia` -> rc 0, 5 commands
(`key Down`, `key Return`, `click 648 186` x2, `click 741 568`) - **and it does not select Amelia**:

| recorded | measured |
|---|---|
| `character-select Amelia` selects the Amelia row | the client entered the world as **Andra** (guid 4, lvl 90: `PlayerFrame` reads "Andra 90" in `screens/dsl-character-select-andra.jpg`; the bar reads `x=-8831 y=556 health_max=65535`, Rayna's being `1110`; `characters.online` = Andra) |
| `licence-rows.txt` row 2 = Amelia | the action sends no row click at all |

Cause: this slice's client **never shows the licence picker or the realm list** (the prefix has the
licence accepted and there is exactly one realm). The recorded `key Down` therefore lands on the
*character list*, moving the selection one row down (Rayna -> Andra), and the recorded realm/Okay
clicks land on the character-list scene as no-ops. The recorded numbers were not wrong as
"coordinates of a picker"; they are a **flow that does not happen here**, and on this client the
`key Down` is destructive (it changes what gets logged in).

Also measured: 648,186 double-click and 741,568 are harmless no-ops on both the character list and
in world (no frame was opened or closed by them).

---

## Harness defects / limitations (read-only, `bf9aab8` unchanged)

1. **`ui_sel_hover` can never be set on this client.** `Modules/UIFrame.lua:105` is
   `local ok, focus = pcall(GetMouseFocus); if ok and focus ~= nil then out.ui_sel_hover = (focus == f) ...`.
   On this 12.1 client **`GetMouseFocus()` returns nil** - independently visible in `Modules/Mail.lua:88`,
   which records `focus=nil` in every sample (`... mailframe=true focus=nil`), and in
   `/wth ui clear` + `read`, which yields *no* `ui_sel_*` field at all (UI.Target() is nil). So both
   the mouse-follow mode and the `read --wait-for ui_sel_hover=1` aim loop are dead on this build;
   the pinned mode is the only usable half. A modern replacement (`GetMouseFoci()`) or an
   `OnEnter`-based shadow would restore it.
2. `ui_sel_enabled` **is** emitted and correct (0 -> 1 -> 0 was used to steer the whole compose flow).
3. `/wth ui select <unknown-name>` leaves the previous pin in place (it prints a warning but does not
   clear), so a driver that mis-types a name silently reads the *previous* frame. Cost me one wrong
   reading (`SendMailSendButton`, which does not exist in this build, reported the name box's rect).
4. Fact lines, `/wth ui find`, `/wth mail where` go to the **chat frame only**; the bar is the only
   machine-readable channel. Chat also holds ~10 visible lines, so a find/walk list must be shot and
   read back as an image.

## What passed / failed

| part | verdict | evidence |
|---|---|---|
| A readback of a protected frame | **pass** | the rect table above, bar vs fact line to the pixel, `GetBoundsRect` path (nil `GetLeft/GetTop`), `screens/a-factlines.jpg` |
| A aim -> read loop (`ui_sel_hover`) | **fail** | `ui_sel_hover` never present; `GetMouseFocus()` nil (defect 1) |
| B mailbox opened by a real interaction | **pass** | `mailframe=true` after `click 772 372 left`; `screens/b-mailbox-opened-by-click.jpg` |
| B click reliability | **1 miss in 3-5 identical clicks** | `click 680 380 right` failed twice at 13:16, then worked at 13:29 (`screens/b-closed-before.jpg` -> `screens/b-rightclick-680-opened.jpg`); `click 212 492 left` missed once of three. Verify, never assume |
| C `CMSG_SEND_MAIL` out | **pass** | `mail` id 63 -> 64, `receiver=20`, `subject=wbtest`, sender money -30 c; `screens/c-mail-sent.jpg` |
| DSL `run-test enters-world` | **pass** | rc 0, `assert checksum_ok == true` |
| DSL `character-select Amelia` | **fail (recorded != measured)** | entered as Andra; `screens/dsl-character-select-andra.jpg` |
