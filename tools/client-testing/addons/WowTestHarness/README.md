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

## Install / enable

`./client.sh <slice> addon install` copies the addon in —
`cp -a tools/client-testing/addons/. <files>/Interface/AddOns/`. Required layout there:

```
_retail_/Interface/AddOns/WowTestHarness/{WowTestHarness.toc, Core.lua, Modules/LFG.lua, README.md (not loaded)}
```

Directory, `.toc` and SavedVariables names are all `WowTestHarness`; the client writes
`.../SavedVariables/WowTestHarness.lua`, the file `client.sh ... addon dump` reads. Enable it in the
client's AddOns list (a fresh copy is on by default); `/wth status` proves it is loaded.

`## Interface: 120100` — what this client accepts; build `12.1.0.69933` (`.build.info`
`Version!STRING`) ships third-party TOCs on `120100`; the addon does too.

## Slash commands

| Command | Effect |
|---|---|
| `/wth dump` | print counters + last capture's chain, persist the JSON |
| `/wth lfg` | immediate one-shot probe of the chain (prints, persists) |
| `/wth watch on` / `/wth watch off` | start / stop recording; persistence keeps working |
| `/wth clear` | empty the journal (events, probes, errors), persist |
| `/wth status` | config, counters, registered/missing events, discovered/hooked `LFGDungeonReady*` frames, missing APIs, the role label text |
| `/wth overlay` / `/wth overlay on\|off` | toggle the on-screen readout (`Modules/Overlay.lua`): proposal tuple, member roles, drawn label, `GetLFGRoles()`, `GetLFGInfoServer`, `GetLFGMode`; refreshes per LFG event, so a *screenshot* is self-describing |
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
