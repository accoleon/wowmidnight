---
name: wow-client-rpc
description: Read a real game client's state (target, quest log, LFG, scenario, anything addon Lua can see) and run secure fixed actions from the GM console via `.wth`, with the answer as one JSON line in Server.log - no screenshot, OCR, typing or /reload. Read before any client-side acceptance, any check of "what does the client see", or before adding a new client query or protected action.
---

# `.wth` - asking the client directly

A worldserver GM command sends the client an addon message, the WowTestHarness `RPC.lua` module (or,
for protected actions, the secure carrier) answers, and the worldserver writes **one** line:

```
INFO WTH reply req=<id> player=<char> ok=<0|1> json=<compact json>
```

That line is the evidence. A script asserts on it and exits non-zero on a mismatch; an agent reports
**the exit status and the reply lines**, never its own reading of a picture. The
acceptance script `docs/evidence/wth-rpc-560/roundtrip.sh` in the `bots` tree is the worked example for
everything below.

## Which tool for which question

| question | use |
|---|---|
| what the **server** holds (rows, positions, quest status, currency) | `tools/observe/observe <t> db` / `console` - not the client |
| what the **client** sees or believes (UI state, quest log as shown, scenario stage, target, LFG popup, tooltip, bags, visible units) | `.wth get` / `.wth eval` |
| a **protected** action without a keypress (targeting) | `.wth do` (a client launched with `--mods Interface`) |
| login/realm/character screens (not in world) | `client.sh` keyinject + the action DSL (`wow-client-slice`); `.wth` needs an in-world client |
| pixels, rendering, layout, a cutscene's look | `client.sh shot` / `record` - the only case left for images |

A client-server desync bug is the strongest use: read the DB **and** `.wth` for the same fact and compare.

## Setup

Slice (agent-only client):
```bash
./stack.sh new <s> --bots 0 --with-client
./client.sh <s> addon install            # BEFORE launch, so no /reload is ever needed
#   ... --secure                          # + the secure carrier, only if you need `.wth do`
./client.sh <s> launch                   # ... --mods Interface   to load the carrier
./client.sh <s> enter-world
tools/observe/observe <s> db "SELECT name FROM characters WHERE online=1"   # the <char> to address
```
A slice iterating on the addon itself installs a working copy: `addon install --from
stacks/active/<s>/addon-wip [--block <WthSecure.lua copy>]` (a slice cannot write `tools/**`).

Live: the commands exist (RBAC 1021, GM level 3), but they answer only for a client running
`RPC.lua` - the human's own client needs the current `tools/client-testing/addons/WowTestHarness` in its
`Interface/AddOns`. `.wth do` needs the secure carrier, which a client has only when launched with
`--mods Interface`. On live, a `.wth` request acts in the human's own client session: ask before sending one.

## The round trip

```bash
tools/observe/observe <s> wth get <char> target                  # -> req=17 player=Andra ok=1 + the JSON
tools/observe/observe <s> wth eval <char> 'return GetZoneText()' # the Lua is one quoted argument
```
- One call: it sends `.wth ...`, reads the request id from the console answer, waits (armed before the
  send, `--timeout 30` by default) for that id's `WTH reply req=<id> player=<name> ok=<0|1> json=<json>`
  line in Server.log, and prints `req= player= ok=` then the JSON. Exit 0 ok=1, 1 ok=0, 2 refused (the
  console's reason, verbatim), 124 no reply.
- Parse the JSON line with `python3 -I` `json.loads`.
- Refusals printed by the console (no request was sent): `player '<x>' is not online`;
  `... has not registered the WTHQ addon prefix (WowTestHarness RPC module not loaded)` (install the
  addon, relaunch); `secure carrier not loaded - launch --mods Interface`; `request text is N bytes,
  the chat limit is 255`.

## In a `.test` file: `expect`

A client acceptance is a line in a `run-test` file (the `wow-client-slice` DSL), not a hand-rolled loop:

```
expect ping pong == true
expect target name == 'Training Dummy'
expect questlog '[questID=26391].isComplete' == true
expect 'eval return {z=GetZoneText()}' 'results[0].z' == 'Elwynn Forest'
expect 'eval return {n=1+UnitHealth("player")}' '$ok' == 0      # the ok flag itself
```
- `<query>` is a `get` verb or `'eval <lua>'`; it asks the character online on the slice's
  `CLIENT_ACCOUNT_ID` (`wth-char <name>` names another). An optional 5th argument is the reply timeout
  (30 s).
- `<path>` walks the reply's `json`: `a.b`, `[n]` (negative from the end), `[field=value]` (the first
  element whose field equals), `'#'` (length; quoted, or it starts a comment), `$` (the whole reply,
  compact JSON). A missing step fails. Values compare as written in the file (`true`/`false`/`null`);
  ops are `== != < <= > >= ~=`.
- `ok=0` fails every path but `$ok`; a refusal (no `wth req=`), a missing reply and a mismatch all stop
  the run non-zero.
- Every request, the console's answer, the verbatim `WTH reply` line and the verdict are appended to
  `stacks/active/<s>/client-evidence/<test>-<UTC stamp>.wth.log`; `run-test` prints its path as
  `evidence: <path>`, on a pass and on a failure.

## Verbs

| verb | returns |
|---|---|
| `.wth get <char> ping` | `{pong, time, build, version}` - the cheap "is the bridge up" check |
| `.wth get <char> target` | `{exists, name, guid, level, health, healthMax, reaction, classification, isPlayer}` |
| `.wth get <char> questlog` | `[{questID, title, isComplete, objectives:[{text, finished, numFulfilled, numRequired}]}]` |
| `.wth get <char> lfg` | `{available, proposal, queued, members}` from `Modules/LFG.lua` |
| `.wth eval <char> <lua>` | `{results:[...]}` (`ok=1`) or `{err}` (`ok=0`) |
| `.wth do <char> target <unitOrName>` / `cleartarget` | `{action, arg, exists, isSelf, name, secure:true}` |
| `.wth do <char> meterreset` / `uistate` | `{action, player, sessions, latestSplashScreen, cameraSavedDistance, cameraSavedPitch, secure}`: the damage meter's session count after clearing it (`meterreset`) or as it stands (`uistate`) |

### Writing `eval`s that work

- The whole request is <= 255 bytes (`<id>\teval\t<lua>`): about 240 characters of Lua. For a longer
  probe, build it up in globals over several evals (`WTHX = {}` ... `return WTHX`) - the client's Lua
  state persists until a reload or relaunch.
- **Return one table**, not a list of values: `return {zone=GetZoneText(), sub=GetSubZoneText()}`.
  A `nil` among several return values truncates the list.
- Filter in Lua; a reply is capped at 64 chunks of 240 bytes (~15 KB) and must complete within 30 s.
  Past that the server drops it with a WARN and no `WTH reply` line ever appears (the wait times out).
- A tab inside Lua source is `string.char(9)`; a console line cannot carry one.
- Useful reads: `C_QuestLog.*` (`IsQuestFlaggedCompleted`, `GetQuestObjectives`),
  `C_ScenarioInfo.GetScenarioInfo()` / `GetCriteriaInfo(i)`, `C_GossipInfo.GetAvailableQuests()` /
  `GetOptions()` (while a dialog is open), `GetZoneText()`, `C_Map.GetBestMapForUnit("player")`,
  `UnitAura`/`C_UnitAuras`, `C_Container.*`, `GetInboxNumItems()`, `GameTooltipTextLeft1:GetText()`,
  `C_NamePlate.GetNamePlates()` for "which units does the client see".

## What the client will not tell you

- **During a boss encounter** the client answers no `.wth` request.
- **Secret values.** 12.x marks values such as `UnitHealth`/`UnitPower` (even the player's, even out
  of combat) as secret to addon code: `.wth get` encodes them as `"<secret>"`, and arithmetic on one in
  `eval` fails (`ok=0`, `attempt to perform arithmetic on a secret number value`). Only a fixed verb in
  the secure carrier can read one.
- **Protected actions from `eval`.** `eval` is tainted (`return issecure()` -> `[false]`): a protected
  call raises ADDON_ACTION_FORBIDDEN, which `pcall` does **not** catch and which can put Blizzard's
  "blocked" popup on screen. Never call a protected function through `eval`; use `.wth do`.
- **There is no secure eval.** `loadstring`, `RunScript` and `securecallfunction` of a loaded chunk
  taint execution even inside the carrier (`*** ForceTaint_Strong ***`), so there is no `seval` verb.
  Every protected action is a reviewed fixed verb.
- **Not in world, no answer.** Glue screens (login, realm, character list) have no addon channel.
- **Chat messaging lockdown.** For the whole of a running Mythic+ keystone the client is in chat
  messaging lockdown: CHAT_MSG_ADDON is not delivered, `SendAddonMessage` returns 11
  (AddOnMessageLockdown), and a `SendChatMessage` whisper from addon code never reaches the server, so
  no `.wth` request is answered. Read the run from the pixel bar instead (`./client.sh <slice> read`):
  `mplus_map` (unavailable when no run), `mplus_level`, `mplus_deaths`, `mplus_time_lost` (seconds) and
  `chat_lockdown` (1 while locked).

## Adding a query or an action

- **A read** (a new `get` verb): add a function to the `Q` table in
  `tools/client-testing/addons/WowTestHarness/Modules/RPC.lua` (root tooling - a slice edits its
  `addon-wip` copy and hands the diff back). Encode secrets via the module's `sanitize`/`secret` helpers.
  Prefer this over a long `eval` once two items need the same read.
- **A protected action** (a new `do` verb): add it to `tools/client-testing/secure/WthSecure.lua`
  **and** to the server's allow-list in `HandleWthDoCommand` (`src/server/game/Bots/BotCommands.cpp`,
  a slice C++ change), then prove it in a slice with the effect read back by a separate `get`. Carrier
  rules: capture every API as a local at file load; never read a global an addon can write; never call
  WowTestHarness code; never `loadstring`; reply with `"secure": issecure()`.
- The carrier is Blizzard's `Blizzard_SharedXMLBase/Flags.lua` at the client's own build, fetched from
  wow-ui-source by `tools/client-testing/secure/wth-carrier` (cached under `~/.cache/wowmidnight`, never
  committed) plus `WthSecure.lua`. After a client patch: `addon install --secure` again; `launch --mods
  Interface` refuses a stale one (`wth-carrier check`: 0 ok, 1 stale, 2 absent). Only the loose file
  under `_retail_/Interface/AddOns/` works; the launcher's `mappings/` route does not apply.

## Known noise

- Every `.wth do` reply reaches the server twice: the secure carrier is loaded in two separate Lua
  states (no Lua-side discriminator exists). The server drops
  the repeat of a just-completed id (30 s) at DEBUG only, so a `WARN WTH dropped reply ... not issued`
  means a genuinely unissued id.
- A worldserver restart drops the client: `launch` + `enter-world` again (the addon stays installed).

## Reporting a client acceptance

A client acceptance is `run-test`'s exit status and the `evidence:` path it printed (or, for a one-off
console read, the command, the req id and the verbatim `WTH reply` line). An interpretation of a
screenshot is never a client acceptance.
