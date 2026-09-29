# WowTestHarness

A self-contained, library-free World of Warcraft test addon that records, on every LFG
(Dungeon Finder) event, the whole chain that ends in the drawn "Your Role: ..." text of the
ready popup:

| Step | Where it comes from |
|---|---|
| queued role | `GetLFGRoles()` / `GetLFGInfoServer(category, lfgID)` (influenced by the role check) |
| proposal role | `GetLFGProposal()` 7th return (`"TANK"`, `"HEALER"`, `"DAMAGER"`, `"NONE"`) |
| per-member roles | `GetLFGProposalMember(i)` for `i = 1..numMembers` |
| **drawn text** | `LFGDungeonReadyDialogRoleLabel:GetText()` — what Blizzard_GroupFinder actually rendered |

It records with **zero user interaction** (watching is on from the moment the addon loads, the
first capture is the login probe) and exports everything as **one JSON string** in
SavedVariables so the dump can be parsed without a Lua interpreter.

Everything leaves the client through exactly one variable:

```lua
WowTestHarnessDB = {
	["json"] = "<the whole dump as an escaped JSON string>",
}
```

## Install / enable

Copy the addon directory into a client tree:

```
tools/client-testing/addons/WowTestHarness/   ->   _retail_/Interface/AddOns/WowTestHarness/
```

`./client.sh <slice> addon install` does exactly this (`cp -a tools/client-testing/addons/. <files>/Interface/AddOns/`),
so this addon does not need any extra step. The required layout inside the client tree is:

```
_retail_/Interface/AddOns/WowTestHarness/WowTestHarness.toc
_retail_/Interface/AddOns/WowTestHarness/Core.lua
_retail_/Interface/AddOns/WowTestHarness/Modules/LFG.lua
_retail_/Interface/AddOns/WowTestHarness/README.md      (not loaded)
```

The directory name, the `.toc` file name and the SavedVariables file name are all
`WowTestHarness` — the client writes `.../SavedVariables/WowTestHarness.lua`, which is what
`client.sh ... addon dump` looks for. The addon must be enabled in the client's AddOns list
(a freshly copied addon is enabled by default); `/wth status` proves it is loaded.

`## Interface: 120100` — that is the interface number this client build accepts. Build
`12.1.0.69933` (`.build.info` `Version!STRING`) ships third-party TOCs declaring
`120100`, so the addon declares the same value.

## Slash commands

| Command | Effect |
|---|---|
| `/wth dump` | print the current counters + the last capture's role chain, then persist the JSON |
| `/wth lfg` | immediate one-shot probe of the whole chain (prints it, persists it) |
| `/wth watch on` / `/wth watch off` | start / stop recording events; persistence keeps working |
| `/wth clear` | empty the journal (events, probes, errors) and persist |
| `/wth status` | config, counters, registered vs. missing events, discovered `LFGDungeonReady*` frames, hooked frames, missing APIs, the role label's current text |
| `/wth overlay` / `/wth overlay on\|off` | toggle the on-screen, large-font readout (`Modules/Overlay.lua`): the proposal tuple, every member's role, the drawn label, `GetLFGRoles()`, `GetLFGInfoServer` and `GetLFGMode` - the frame refreshes on every LFG event, so a *screenshot* is self-describing |
| `/wth` / `/wth help` | list commands |

Two of those exist for the ready popup's role line, whose drawn text cannot tell "NONE" from
"DAMAGER" (the client rewrites the former into the latter, which is what item 88 was): `/wth
overlay` shows the raw tuple next to the drawn text, and `/wth lfg`'s `derived` block encodes the
comparison. Screenshot the overlay while the popup is up rather than reading the popup alone.

`/wth dump` is what `client.sh <slice> addon dump` types before `/reload`.

## Reading the dump

The SavedVariables file is written by the client on `/reload` or logout at

```
_retail_/WTF/Account/<ACCOUNT>#1/SavedVariables/WowTestHarness.lua
```

The client's Lua serializer writes it as `Name = {`, one `["key"] = value,` line per entry
(with a trailing comma) and `}` — which matters for extraction, see below.

Two ways to get the JSON out (the first needs no unescaping at all and is preferred; it uses
the host's Lua 5.1, which parses the client's saved Lua exactly):

```bash
# 1) let Lua evaluate the saved file (no escape guesswork)
lua5.1 -e 'dofile(arg[1]); io.write(WowTestHarnessDB.json)' \
  client/_retail_/WTF/Account/<ACCOUNT>#1/SavedVariables/WowTestHarness.lua > dump.json

# 2) python, tolerating the serializer's trailing comma
python3 - <<'PY'
import json, re
text = open(".../WowTestHarness.lua", encoding="utf-8", errors="replace").read()
raw = re.search(r'\["json"\]\s*=\s*"(.*)",?\r?\n\}', text, re.S).group(1)
raw = (raw.replace('\\n','\n').replace('\\r','\r').replace('\\t','\t')
          .replace('\\"','"').replace('\\\\','\\'))
json.dump(json.loads(raw), open("dump.json","w"), indent=2)
PY
```

> Note for `client.sh addon dump`: its extractor regex is
> `\["json"\]\s*=\s*"(.*?)"\s*\n\}` (and the same without the bracket prefix). The client's
> serializer always emits a trailing comma before the closing brace
> (`["json"] = "...",` newline `}`), so that pattern never matches a SavedVariables table and
> the step exits with `the SavedVariables file has no json string`. Fix: allow the comma, i.e.
> `'\["json"\]\s*=\s*"(.*)",?\r?\n\}'`. (Verified against the real saved-file layout:
> single-entry tables such as `idTipConfig = { ["mountEnabled"] = true, }` always carry the
> comma.)

## JSON schema (`schema: "wowtestharness/1"`)

Top level:

| Key | Type | Meaning |
|---|---|---|
| `schema` | string | `"wowtestharness/1"` |
| `addon`, `version` | string | addon name / version |
| `generatedBy` | string | why this dump was written: `dump`, `manual-probe`, `throttled`, `forced`, `watch`, `clear`, `PLAYER_LOGOUT` |
| `generated` | timestamp | when the dump was written |
| `client` | object | `{version, build, buildDate, tocInterface, locale, addonInterface, addonVersion}` |
| `session` | object | `{started: timestamp, character, realm, class, watching: bool}` |
| `config` | object | `{watching: bool}` |
| `counts` | object | `{events, probes, errors, dropped, seq}` — `dropped` counts records evicted by the ring buffer |
| `unavailableEvents` | string[] | events this client does not have (e.g. `LFG_OPEN_FINDER`) |
| `unavailableApis` | string[] | probed functions that are not present |
| `hookedFrames` | string[] | `LFGDungeonReady*` frames whose `OnShow` is hooked |
| `errors` | object[] | `{where, error, t}` — harness-side errors, never client errors |
| `events` | record[] | ring buffer of event captures (newest last, cap 400) |
| `probes` | record[] | login/entering-world/manual probes (cap 30) |
| `notes` | string[] | self-documentation of the schema and of the client's role mapping |

`timestamp` = `{unix, serverTime?, uptime, date}` (`date` is `"YYYY-MM-DD HH:MM:SS"`,
`uptime` is `GetTime()`, `serverTime` is `GetServerTime()`).

`record`:

| Key | Type | Meaning |
|---|---|---|
| `seq` | number | monotonic capture number |
| `origin` | string | `event`, `timer`, `hook`, `probe`, `lifecycle` |
| `phase` | string | `immediate`, `delayed` (follow-up after an event), `manual` |
| `delay` | number | seconds after the triggering event (0 for immediate) |
| `triggerSeq` | number \| null | `seq` of the record this follow-up belongs to |
| `event` | string \| null | event name (or a synthetic label such as `LFGDungeonReadyPopup:OnShow`) |
| `t` | timestamp | capture time |
| `argc` / `args` | number / string[] | event payload, each encoded as `"<lua type>:<pformat value>"` |
| `proposal` | apiCall + `named` | `GetLFGProposal()` |
| `members` | apiCall[] | `GetLFGProposalMember(i)`, one entry per index, each with `index` + `named` |
| `queued` | object | see below |
| `drawn` | object | see below |
| `clientConstants` | object | `{idToRoles, numLfdMembers, yourRoleLabel, roleNameTANK, roleNameHEALER, roleNameDAMAGER}` — the client's own role vocabulary |
| `derived` | object | computed comparisons (see below) |

`apiCall` = `{fn: string, ok: bool, argc: number, count: number, returns: any[], formatted: string, error?: string}`.
`formatted` is the pformat of the full tuple; `returns[i]` keeps the exact value **and type**
(`null` for a Lua `nil`, `false` stays `false`).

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

`drawn` (all reads are guarded; the walk is recursive over regions and children):

| Key | Meaning |
|---|---|
| `candidateNames` | every `_G` name containing `LFGDungeonReady` that is a widget (plus the probed names) |
| `nonFrameNames` | matching `_G` names that are **not** widgets (constants etc.) |
| `frames` | flat frame records: `{path, name, objectType, shown, visible, frameStrata, frameLevel, parent, text, textColor, regions[]}` |
| `regions[i]` | `{index, objectType, name, text?, shown?, visible?, font?, textColor?, texture?, atlas?}` |
| `texts` | every non-empty rendered string: `{path, name, objectType, text, shown}` |
| `knownTexts` | the popup's known globals by name (see below), `null` when absent |
| `knownTextsShown` | `IsShown()` of those same globals |
| `popupShown`, `dialogShown` | `LFGDungeonReadyPopup` / `LFGDungeonReadyDialog` visibility |
| `roleLine`, `roleLinePath`, `roleWord` | best-effort "the drawn line": the role label, where it was found, and the role it decodes to |

### The exact keys for the role verification

1. **Queued role** — `events[].queued.rolesNamed.tank` / `.healer` / `.damager` / `.leader`
   (booleans, from `GetLFGRoles()`), with `queued.roles.formatted` as the raw tuple.
   `queued.byCategory[i].infoServerNamed.*` carries the same four from `GetLFGInfoServer()`.
2. **Proposal role (the server's answer)** — `events[].proposal.named.role`
   (`"TANK"`/`"HEALER"`/`"DAMAGER"`/`"NONE"`, raw and unmodified), with
   `events[].proposal.formatted` for the full tuple and `events[].members[i].named.role` for the
   per-member role string.
3. **Drawn text (what the popup rendered)** —
   `events[].drawn.knownTexts.LFGDungeonReadyDialogRoleLabel` (e.g. `"Damage"`), plus
   `events[].drawn.knownTexts.LFGDungeonReadyDialogYourRoleDescription` (`"Your Role:"`) and
   `events[].drawn.texts[]` for everything else drawn inside the popup.
4. **The comparison** — `events[].derived`:
   `proposalRole`, `effectiveRole` (after the client's `"NONE"`-and-unknown -> `"DAMAGER"`
   rewrite), `expectedDrawnText` (`_G[effectiveRole]`), `drawnRoleText`, `drawnRoleKey`,
   `drawnMatchesProposal`, the four `queued*` booleans, and
   `serverRoleIsDamagerWhileQueuedNotDps` — `true` is the bug signature (queued tank and/or
   healer, proposal role `DAMAGER`/`NONE`), with a matching sentence in `derived.notes`.

The client call chain this mirrors (`Blizzard_GroupFinder`, `LFGDungeonReadyPopup_Update`):
`role` from `GetLFGProposal()`; `if role == "NONE" then role = "DAMAGER" end`;
`LFGDungeonReadyDialogRoleLabel:SetText(_G[role])`. `GetLFGProposal()`'s `role` is also what the
server's LFG proposal byte decodes to, so `proposal.named.role` can be compared against the
worldserver log line for the same proposal.

## Robustness notes

* No protected API is called anywhere; every client call is `pcall`-guarded and appears in the
  dump as `{fn, ok: false, error: "not present"}` when this client lacks it.
* Events that do not exist in this client are recorded once in `unavailableEvents` instead of
  raising `RegisterEvent` errors.
* `drawn` captures happen three times per event: immediately, and again after 0.25 s and 1.0 s
  (`origin: "timer"`, `phase: "delayed"`, `triggerSeq` linking to the event), because Blizzard's
  own handler may run after ours — plus once from a `HookScript("OnShow")` on the popup frames,
  which is the moment the text is definitely written.
* The journal is capped (`events` 400, `probes` 30, oldest dropped, counted in `counts.dropped`)
  and SavedVariables writes are throttled to one per 1.5 s plus a forced write on
  `/wth dump`, login/`ADDON_LOADED`, proposal show/failed/succeeded and logout.
* Lua 5.1 syntax only (`luac5.1 -p` clean), no libraries, no XML, no external files.
