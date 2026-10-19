# WowTestHarness

Self-contained, library-free World of Warcraft test addon recording, on every LFG
(Dungeon Finder) event, the chain to the ready popup's drawn "Your Role: ..." text:

| Step | Where it comes from |
|---|---|
| queued role | `GetLFGRoles()` / `GetLFGInfoServer(category, lfgID)` (influenced by the role check) |
| proposal role | `GetLFGProposal()` 7th return (`"TANK"`, `"HEALER"`, `"DAMAGER"`, `"NONE"`) |
| per-member roles | `GetLFGProposalMember(i)` for `i = 1..numMembers` |
| **drawn text** | `LFGDungeonReadyDialogRoleLabel:GetText()` — what Blizzard_GroupFinder rendered (item 88) |

**Zero user interaction** (watching starts at load); everything leaves as **one JSON string** in
SavedVariables:

```lua
WowTestHarnessDB = {
	["json"] = "<the whole dump as an escaped JSON string>",
}
```

This addon is the **read** half (`/wth ...` + the state bar); the **drive** half is the recorded
client-action DSL - `./client.sh <slice> client-actions --list`, one verb per line, in
`tools/client-testing/{actions,tests}/` (`skill://wow-client-slice`, `docs/dev-stacks.md`).

## Install / enable

`./client.sh <slice> addon install` copies the addon in —
`cp -a tools/client-testing/addons/. <files>/Interface/AddOns/`. Required layout there:

```
`_retail_/Interface/AddOns/WowTestHarness/{WowTestHarness.toc, Core.lua, Modules/{LFG,Overlay,Screen,UIFrame,Mail}.lua, README.md (not loaded)}`
```

Directory, `.toc` and SavedVariables names are all `WowTestHarness`; the client writes
`.../SavedVariables/WowTestHarness.lua`, the file `client.sh ... addon dump` reads. Enable it in the
client's AddOns list (a fresh copy is on by default); `/wth status` proves it is loaded.

`## Interface: 120105, 120107` — build `12.1.5.70448` reports `120105` (`select(4, GetBuildInfo())`,
the number its own Blizzard TOCs list); a single `120107` made the client mark the addon INCOMPATIBLE,
so RPC never loaded and `.wth get` said WTHQ not registered (item 560). Keep the client's number in the list.

## Slash commands

| Command | Effect |
|---|---|
| `/wth dump` | print counters + last capture's chain, persist the JSON |
| `/wth lfg` | immediate one-shot probe of the chain (prints, persists) |
| `/wth watch on` / `/wth watch off` | start / stop recording; persistence keeps working |
| `/wth clear` | empty the journal (events, probes, errors), persist |
| `/wth status` | config, counters, registered/missing events, discovered/hooked `LFGDungeonReady*` frames, missing APIs, the role label text |
| `/wth overlay` / `/wth overlay on\|off` | toggle the on-screen readout (`Modules/Overlay.lua`): proposal tuple, member roles, drawn label, `GetLFGRoles()`, `GetLFGInfoServer`, `GetLFGMode`; refreshes per LFG event, so a *screenshot* is self-describing |
| `/wth bar` / `/wth bar on\|off` | toggle the encoded state bar (`Modules/Screen.lua`, item 243); on from login |
| `/wth bar once` | paint one frame now and print its cells as hex plus the fields this client could not supply |
| `/wth bar rate <sec>` / `/wth bar info` | refresh interval (0 = only on demand) / geometry, UI scale and the last frame's gaps |
| `/wth ui mouse\|select <name>\|clear` | the frame group (`Modules/UIFrame.lua`, item 347): follow the cursor (`GetMouseFoci()`, else `GetMouseFocus()`) / pin a widget by its `_G` name - an unknown name **clears** the pin rather than leaving the previous frame pinned, whose rect would look right / drop the pin. The bar's `ui_sel_*` cells then describe that frame - its rect in the pixels `client.sh click` takes, `IsEnabled`, mouse focus |
| `/wth ui info` | the selected frame's fact line: type, text, checked/enabled/shown/protected, screen rect + centre, and the UI->screen factor it converted with |
| `/wth ui find <substr>` / `/wth ui walk <name> [n]` | `_G` widget names containing a substring, with their fact lines / a breadth-first walk of one frame's children (default 3 levels) |
| `/wth mail scan on\|off` / `/wth mail mark` | the mailbox locator (`Modules/Mail.lua`, item 347): one sample per tooltip change while the pointer sweeps / record one now |
| `/wth mail where` / `/wth mail open` / `/wth mail clear` | print + persist the samples / record one and report whether `MailFrame` is visible / drop them |
| `/wth` / `/wth help` | list commands |

`/wth dump` is what `client.sh <slice> addon dump` types before `/reload`.

## Reading the dump

Written on `/reload`/logout to `_retail_/WTF/Account/<ACCOUNT>#1/SavedVariables/WowTestHarness.lua`;
one `["key"] = value,` line per entry inside `Name = {` ... `}` (single-entry tables keep the
comma). Read exactly by the host's Lua 5.1, no unescaping:

```bash
lua5.1 -e 'dofile(arg[1]); io.write(WowTestHarnessDB.json)' \
  client/_retail_/WTF/Account/<ACCOUNT>#1/SavedVariables/WowTestHarness.lua > dump.json
```

## JSON schema (`schema: "wowtestharness/1"`)

Top level:

| Key | Type | Meaning |
|---|---|---|
| `schema` | string | `"wowtestharness/1"` |
| `addon`, `version` | string | addon name / version |
| `generatedBy` | string | why written: `dump`, `manual-probe`, `throttled`, `forced`, `watch`, `clear`, `PLAYER_LOGOUT` |
| `generated` | timestamp | write time |
| `client` | object | `{version, build, buildDate, tocInterface, locale, addonInterface, addonVersion}` |
| `session` | object | `{started: timestamp, character, realm, class, watching: bool}` |
| `config` | object | `{watching: bool}` |
| `counts` | object | `{events, probes, errors, dropped, seq}`; `dropped` = ring-buffer evictions |
| `unavailableEvents` | string[] | events this client lacks, e.g. `LFG_OPEN_FINDER` |
| `unavailableApis` | string[] | probed functions absent |
| `hookedFrames` | string[] | `LFGDungeonReady*` frames with hooked `OnShow` |
| `errors` | object[] | `{where, error, t}` — harness-side only |
| `events` | record[] | event captures, newest last, cap 400 |
| `probes` | record[] | login/entering-world/manual probes, cap 30 |
| `notes` | string[] | schema/role-mapping self-documentation |
| `mailSamples` | record[] | `/wth mail` samples, cap 64: `{why, at, cursor:{x,y}, pixel:{x,y}\|null, tip, mailbox, mailFrame, focus}` |

`timestamp` = `{unix, serverTime?, uptime, date}` (`date` `"YYYY-MM-DD HH:MM:SS"`, `uptime`
`GetTime()`, `serverTime` `GetServerTime()`).

`record`:

| Key | Type | Meaning |
|---|---|---|
| `seq` | number | monotonic capture number |
| `origin` | string | `event`, `timer`, `hook`, `probe`, `lifecycle` |
| `phase` | string | `immediate`, `delayed` (follow-up), `manual` |
| `delay` | number | s after the triggering event (0 = immediate) |
| `triggerSeq` | number \| null | `seq` of the record this follow-up belongs to |
| `event` | string \| null | name/synthetic label, e.g. `LFGDungeonReadyPopup:OnShow` |
| `t` | timestamp | capture time |
| `argc` / `args` | number / string[] | payload, each `"<lua type>:<pformat value>"` |
| `proposal` | apiCall + `named` | `GetLFGProposal()` |
| `members` | apiCall[] | `GetLFGProposalMember(i)`, per index, with `index` + `named` |
| `queued` | object | see below |
| `drawn` | object | see below |
| `clientConstants` | object | `{idToRoles, numLfdMembers, yourRoleLabel, roleNameTANK, roleNameHEALER, roleNameDAMAGER}` (role vocabulary) |
| `derived` | object | computed comparisons (see below) |

`apiCall` = `{fn: string, ok: bool, argc: number, count: number, returns: any[], formatted: string, error?: string}`;
`formatted` = pformat of the whole tuple; `returns[i]` keeps value **and type** (`null` for Lua
`nil`, `false` stays `false`).

`proposal.named` (positional names of `GetLFGProposal()`, `null` past the returned count):
`hasProposal, proposalID, proposalType, subtypeID, name, backgroundTexture, role,
hasResponded, totalEncounters, completedEncounters, numMembers, isLeader, isHoliday,
proposalCategory, isSilent`.

`members[i].named` = `isLeader, role, level, responded, accepted, name, class`.

`queued`:

| Key | Meaning |
|---|---|
| `roles`, `rolesNamed` | `GetLFGRoles()`; `rolesNamed` = `{leader, tank, healer, damager}` booleans |
| `roleUpdate` | `GetLFGRoleUpdate()` |
| `pvpRoles` | `GetPVPRoles()` |
| `queueStats`, `queueStatsModern` | `GetLFGQueueStats()` / `C_LFGInfo.GetQueueStats(category)` (may be absent) |
| `partyLFGID`, `readyCheck` | `GetPartyLFGID()` / `GetLFGReadyCheckUpdate()` |
| `byCategory[i]` | `{category, mode: apiCall(GetLFGMode), infoServer: apiCall(GetLFGInfoServer), infoServerNamed: {leader, tank, healer, damager}}` |

`drawn` (all reads guarded; the walk recurses regions and children):

| Key | Meaning |
|---|---|
| `candidateNames` | widget `_G` names containing `LFGDungeonReady` (plus probed names) |
| `nonFrameNames` | those names that are **not** widgets (constants etc.) |
| `frames` | flat frame records: `{path, name, objectType, shown, visible, frameStrata, frameLevel, parent, text, textColor, regions[]}` |
| `regions[i]` | `{index, objectType, name, text?, shown?, visible?, font?, textColor?, texture?, atlas?}` |
| `texts` | non-empty rendered strings: `{path, name, objectType, text, shown}` |
| `knownTexts` | the popup's known globals by name (see below), `null` when absent |
| `knownTextsShown` | `IsShown()` of the same |
| `popupShown`, `dialogShown` | `LFGDungeonReadyPopup` / `LFGDungeonReadyDialog` visibility |
| `roleLine`, `roleLinePath`, `roleWord` | best-effort drawn line: label, location, decoded role |

### The exact keys for the role verification

1. **Queued role** — `events[].queued.rolesNamed.{tank,healer,damager,leader}` (booleans, from
   `GetLFGRoles()`), raw tuple in `queued.roles.formatted`;
   `queued.byCategory[i].infoServerNamed.*` = the same four from `GetLFGInfoServer()`.
2. **Proposal role (the server's answer)** — `events[].proposal.named.role`
   (`"TANK"`/`"HEALER"`/`"DAMAGER"`/`"NONE"`, raw), full tuple in
   `events[].proposal.formatted`, per-member role in `events[].members[i].named.role`.
3. **Drawn text (what the popup rendered)** —
   `events[].drawn.knownTexts.LFGDungeonReadyDialogRoleLabel` (e.g. `"Damage"`), plus
   `events[].drawn.knownTexts.LFGDungeonReadyDialogYourRoleDescription` (`"Your Role:"`) and
   `events[].drawn.texts[]` for everything else in the popup.
4. **The comparison** — `events[].derived`: `proposalRole`, `effectiveRole` (after the
   `"NONE"`/unknown -> `"DAMAGER"` rewrite), `expectedDrawnText` (`_G[effectiveRole]`),
   `drawnRoleText`, `drawnRoleKey`, `drawnMatchesProposal`, the four `queued*` booleans,
   `serverRoleIsDamagerWhileQueuedNotDps` (`true` = the bug signature: queued tank and/or healer,
   proposal role `DAMAGER`/`NONE`) and a matching sentence in `derived.notes`.

The client call chain mirrored by `Blizzard_GroupFinder`'s `LFGDungeonReadyPopup_Update`:
`role` from `GetLFGProposal()`; `if role == "NONE" then role = "DAMAGER" end`;
`LFGDungeonReadyDialogRoleLabel:SetText(_G[role])`.

## The encoded state bar (`Modules/Screen.lua`, roadmap item 243)

The addon's second output path: instead of SavedVariables (which the client only writes on
logout/reload), it **paints** thirty fields into a static, one-row bar of 36 one-pixel textures at the
window's top-left corner, and the compositor's own grabber reads it back:

```
addon paints the matrix  ->  grim -g "0,0 36x1" -t ppm  ->  read-state.py  ->  JSON
```

`tools/client-testing/read-state.py` is the **spec and the decoder**: the cell layout (three magic
cells, version + field count, sequence, checksum, then `(value_hi, value_lo, field_id)` per field),
the catalog, and the affine convention `value = raw * scale + offset`. `Screen.lua` mirrors its
`FIELDS` table; `read-state.py --selftest` loads *this* `Screen.lua` under a stubbed client and decodes
what it paints, so the two tables drifting apart fails the test.

Fields (broad telemetry, decided 2026-09-29): player health/health_max/power/power_max, position
`x`/`y`/`z`/`facing`, target health/health_max/level, aura count and seconds to the next expiry, four
action-slot cooldowns, free/occupied bag slots, and an LFG state code (0 idle, 1 proposal up, 2
queued, 3 in an instance).  Ids 21-24 add the ready-popup quartet (roadmap item 321): the queued role
mask from `GetLFGRoles()`, the popup's **drawn** "Your Role:" label (1 Tank / 2 Healer / 3 Damage -
the assertion that the client draws the role the server sent), the 40 s proposal countdown, and the
party's LFG id.

Ids 25-30 add the **aiming** group (roadmap item 347): the screen rect of the frame the
`/wth ui` command selected (or of whatever holds the mouse focus), its `IsEnabled`, and whether it is
the frame under the pointer.  The frame is the module's choice, not the reader's, so the six values
are one snapshot taken per paint (`WTH.UIFrame.Sample()`), and a frame with no geometry, no
`IsEnabled`, or an unreadable UI->screen factor simply writes **nothing** for that cell - an absent
coordinate, never one 6.7% out (`WTH.PixelRect` refuses that conversion).

`ui_sel_hover` additionally needs a focus API that **answers**: 12.1's `GetMouseFocus()` returns nil
(measured on slice 347-mail, 2026-10-06 - every `/wth mail` sample recorded `focus=nil`), so the module
asks the plural `GetMouseFoci()` first, falls back to the singular call, and treats a cursor over a
*child* of the selected frame (a button's own label) as hovering it.  When neither call answers, the
cell is **absent** - not a `0`, which a driver would read as "the cursor is elsewhere" - and
`unavailableApis` in the dump names the missing calls so the question "is it absent because nothing is
there or because this client cannot be asked?" is answerable.  The loop it exists for:

```
./client.sh <slice> type '/wth ui select <frame name>'      # pin it (or /wth ui clear + move the pointer)
./client.sh <slice> read                                    # the whole decode; ui_sel_* carries x,y,w,h
./client.sh <slice> move <cx> <cy>                          # cx = x + w/2, cy = y + h/2
./client.sh <slice> read --wait-for ui_sel_hover=1 --timeout 20          # the pointer is over it, now
./client.sh <slice> click <cx> <cy>                         # and only now is the click aimed
```

Rules the encoder keeps:

* a field the client cannot supply is written as **field id 0** and skipped by the decoder, so the
  bar's width never depends on the client's API surface - an absent field reads as absent, never as a
  plausible number;
* **one cell = one screen pixel** whatever the UI scale is (`ignoreParentScale` + `scale 1`); a scaled
  frame blends neighbouring cells and the checksum reports that as a torn/incorrect bar;
* it never touches SavedVariables (a missing API must not mark the document dirty and make the client
  write the file every frame).

Read it with `./client.sh <slice> read` (see `docs/dev-stacks.md` → Client slice).

## Aiming at a protected frame, and the mailbox (roadmap item 347)

Four rounds of the warbound-mail acceptance (item 346) never produced a `CMSG_SEND_MAIL`, and the
cause was never the server.  The driver could not *aim*.  Three measured facts:

* **`GetLeft`/`GetTop` are nil on the mail frames** - they are anchored point-to-point, so the old
  conversion reported "no geometry" for exactly the frames the acceptance needs.
  `WTH.ScreenRect` falls back to `Region:GetBoundsRect()` (`left, bottom, width, height`, bottom-up)
  and y-flips it, and it refuses to convert at all when the UI->screen factor is unreadable: a
  coordinate is either right or absent.
* **A protected button can be disabled without looking it.**  Whether a click *can* work is a
  different question from where the button is, which is why `ui_sel_enabled` and `ui_sel_hover` sit
  beside the rect - `click` is only worth issuing once `enabled=1` has been read back.
* **`ShowUIPanel(MailFrame)` is not a mailbox.**  `MailHandler.cpp:72` is
  `if (!CanOpenMailBox(sendMail.Info.Mailbox)) return;`, and the packet's `Mailbox` guid only comes
  from a real interaction with a mailbox gameobject, so the frame has to be opened by right-clicking
  that object: `./client.sh <slice> click <x> <y> right` on a pixel `/wth mail` reported.

`Modules/Mail.lua` finds that pixel.  The client has no "where is a mailbox" API, so the module
polls the tooltip the object raises under the cursor (`GameTooltipTextLeft1..4`), keeps one sample per
change (the cursor in UI and in pixel space, the tip text, `MailFrame:IsVisible()`) and stores them in
the journal (`mailSamples`, read with `./client.sh <slice> addon dump`).  `/wth mail scan on` + a
pointer sweep + `/wth mail where` leaves a map of what is where, with `mailbox=yes` marking the
object to right-click.

**Driving a protected action is a different problem from reading one.**  A macro *created by* an
addon is tainted: the popup names the addon and the first restricted call is blocked, even though a
hardware key press does execute the macro (`MACRO <n>` is a real binding action - `SetBinding("F9",
"MACRO 121")` + `key F9` runs the body, measured on slice346-warbound).  The untried route is the
client's own file: `WTF/Account/<ACCT>/<realm>/<char>/macros-cache.txt` (`VER 3 <id> "<name>"
"<icon>"`, then the body lines, then `END`) plus `bind <KEY> MACRO <n>` in `bindings-cache.wtf`,
written while the client is stopped.

## The addon-message RPC (`Modules/RPC.lua`, roadmap item 560)

Read client state with no screenshot, OCR, typing or `/reload`: the GM command `.wth` (RBAC 1021,
console allowed) whispers the client an addon message, this module answers, and the worldserver
writes one Server.log line per reply.

```bash
tools/observe/observe <target> console ".wth get <char> target"   # -> wth req=<id> -> <char> (target)
tools/observe/observe <target> wait --grep 'WTH reply req=<id> ' --from now
# INFO WTH reply req=<id> player=<char> ok=1 json={...}
```

Secure fixed actions (slice clients only - `addon install --secure` + `launch --mods Interface`, which
load `tools/client-testing/secure/WthSecure.lua` untainted inside a copy of a Blizzard file):
`.wth do <char> target <unitOrName>|cleartarget` (prefix `WTHS`, reply carries `"secure":true`). There is
no secure eval: `loadstring`/`RunScript` taint even there (measured, item 560), so a new protected
action is a new fixed verb in `WthSecure.lua` + the server's `.wth do` list.

Queries: `ping`, `target`, `questlog`, `lfg`; `.wth eval <char> <lua>` runs Lua under pcall and returns
`{"results":[...]}` (or `ok=0` with the error). Request prefix `WTHQ` (server -> client, `<id>\t<verb>\t<payload>`,
<= 255 bytes; the server drops a client-sent `WTHQ`), reply prefix `WTHR` (`<id>\t<seq>/<total>\t<chunk>`,
240-byte chunks at 50 ms; the server reassembles up to 64 chunks within 30 s and accepts only ids it
issued to that player). Secret values are encoded as `"<secret>"`. The worked example and the 8-case
acceptance script are in the `bots` tree, `docs/evidence/wth-rpc-560/roundtrip.sh`.

## The LibRover oracle verbs (`Modules/Rover.lua`, roadmap item 686)

Three more `.wth get <char> <verb>` queries, registered through `WTH.RPC.Register` (RPC.lua; a verb that answers
`{ok = false, err = ...}` replies `ok=0`). They make the real in-client LibRover answer a case from
`tools/librover-harness/cases/**` as a route.schema object (`oracle:"client"`); the host half is
`tools/librover-harness/client-oracle`.

| query | reply |
|---|---|
| `route <case_id>` | `{"job":"<n>","state":"running"}` at once (async), or `ok=0` with `err`: `no_preload`, `unknown_case`, `busy`, `faction_mismatch`, `no_librover`, or the Lua error |
| `route <case_id> staged` | the same with only the config, world and on-ground overrides: level, race/class, spells, items, quests, auras, cooldowns, bind, position and taxi knowledge are the real character's (GM-staged, item 687); the reply and every `rpoll` carry `"staged":true` and `real` = `UnitPosition` + `UnitLevel` at the start |
| `rpoll <job>` | `{"job","state":"running\|done\|error","route":{...},"err":...,"elapsed_s"}`; `err:"timeout"` after 60 s |
| `rcases` | `{"count":N,"set":"<name>","faction":"A\|H"}` - check the preload before running |
| `rzone` | the REAL character's `{"zone","realzone","subzone","minizone","indoors","map","x","y","z"}` - `client-oracle zones` builds the zones sidecar from it; `busy` while a job runs. An override job answers the four zone texts from `case.zones` (`""` without it, as the offline stubs) (item 687) |

The profile is **never in a request** (the `.wth` limit is 255 bytes); it is `WowTestHarnessRover.cases[case_id]`, a
SavedVariable preloaded by `client-oracle preload` while the client is logged out. For one job's lifetime the
module replaces every `docs/librover-port.md` section 4a API with an answer from the profile (level, race/class,
spells, items/toys, quests, cooldowns, bind, auras, position, fixed on-ground defaults, `GetCFG` keys, events/calendar,
phases, taxi `.known` with save/restore) and puts the originals back on done, error or a thrown error.
`rover-selftest.lua` (offline, in `tests/selftest.sh`) pins that against the real Core.lua + RPC.lua.
**Faction** is fixed when LibRover loads, so a case for the other faction is refused (`faction_mismatch`).
A route over the 64 x 240-byte reply cap would need `rpoll <job> <page>` paging; not built (smoke routes are ~1 KB).

## Robustness notes

* No protected API; every call is `pcall`-guarded, a missing one shows as
  `{fn, ok: false, error: "not present"}`.
* Events this client lacks go in `unavailableEvents` once, not `RegisterEvent` errors.
* `drawn` captures run three times per event (immediately, then at 0.25 s and 1.0 s — `origin:
  "timer"`, `phase: "delayed"`, `triggerSeq` = the event's `seq`), since Blizzard's handler may run
  after ours; plus one `HookScript("OnShow")` on the popup frames, when the text is written.
* Journal caps: `events` 400, `probes` 30, oldest dropped, counted in `counts.dropped`;
  SavedVariables writes throttle to 1.5 s, forced on `/wth dump`, login/`ADDON_LOADED`, proposal
  show/failed/succeeded, logout.
* Lua 5.1 only (`luac5.1 -p` clean); no libraries, XML or external files.
