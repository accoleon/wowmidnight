# Item 346 · the stefalwow Warband port — durable record (2026-10-06)

Roadmap item **346** ("stefalwow Warband port", rank 340, region open), spun out of item **342** the same
day. This file is the durable copy of what lived in session-scoped artifacts while the work was done
(`local://item342-warband-decisions.md`, `local://item346-warband-port-design.md`,
`local://item346-phase3-map.md`): the decisions verbatim, the phase design, the fork `file:line`
pointers, the client probe's finding, and the hazards a later session must not rediscover.

**Port source**: `third-party-cores/stefalwow/` (git-ignored) @ `33d5265bc037`, fork commits
`336ec79122` ("Core/Player: refactor and move Warband (groups, bank) to auth/account level", 31 files,
+1174/-514), `085bb16ac8` (review fixes), `f9a0fc3f54`, `98ce24bf50` (BtW binding), `40b6023e5f` (taxi +
alt-XP). The `FoundryCoreRepack` mine was dropped 2026-10-04 — same fork, Windows repack, no source of
its own. Since the mine is git-ignored, the `file:line` pointers below are the durable index to it.

## 1. Decisions (verbatim)

Round 1 (six-question digest; all recorded verbatim):

| # | chip | question (short) | answer (verbatim) |
|---|---|---|---|
| 1 | `342 · port scope` | what of the fork's Warband commit to port | **Whole Warband subsystem** |
| 2 | `342 · professions` | how far to go on `ProfessionIds` (unimplemented even in the fork; no live profession data) | **Implement the field now** |
| 3 | `342 · realm scope` | single realm, the `ExtraRealms` config, or the full cross-realm + login redirect | **Single realm only** |
| 4 | `342 · port fidelity` | faithful port of the fork's code shape, or the smallest equivalent on our handler | **Minimal reimplementation** |
| 5 | `342 · acceptance` | what proves it on screen (63 unread mail rows, 35 characters with money) | **Client-slice screenshots** |
| 6 | `342 · bookkeeping` | new item, or 342's Warband half | **File it as its own item** |

Round 2 (same day): the scene-data plumbing is dropped — user, verbatim: **"Skip it entirely"** (see §4).
Round 3 (during phase 3, 2026-10-06): **"Promote now"** (phases 1-2 to the live stack),
**"Continue with phase 3 (the warband bank)"**, **"Every banker gets it (the fork's behaviour)"** (the
banker `npcflag` world row applies to every template that already has `UNIT_NPC_FLAG_BANKER`).

Round 4 (end of the port, 2026-10-06, after all five phases landed): the character bank's
`Deposit All Reagents` — **"Keep upstream's filtered semantics"** (reagents only into tabs the player
flagged `PriorityReagents`; the fork's fall back to any tab is not kept — §5.9, already integrated at
`bots` `a4522d3e7840`); the promotion — **"Promote now"** (phases 3a/3b/4/5 + the revert to the live
stack). Second question in the same digest: the warbound half's mail/trade verdicts stay unpublished —
the harness gap is filed as item **347**.

Round 4's promotion ran the same day: `framework/work.sh promote` rebuilt the image from the clean tree
and re-stood the live stack, so **image == live == `bots` == `df0caa40f3e4`** (the image's
`BUILD-IDENTITY` and both banners `TrinityCore rev. df0caa40f3e4 … (bots branch)`, worldserver ready in
9 s, the bundle already in sync, logs pruned). Phase-2 drift is gone; every 346 landing is live.

Round 5 (2026-10-06, after the two closing slices): **D3** — the ported account-bank auto-deposit's
fallback `TryAutoDepositItem` scans every tab with no flag check, so with all tabs flagged *Cleanup:
Ignore this tab* `PickAutoDepositTab` returns -1 and the scan deposits into an ignored tab anyway
(read from the code, then observed live). The call, verbatim: **"Honour the filters in the fallback"**
(the scan skips `DisableAutoSort`, as the function's own comment promises; the stricter "also skip
priority-flagged non-matching tabs" and "keep fork parity" were the alternatives). Second question in
that digest: the fresh-prefix Wine build trap — **"Stamp the keys in client.sh launch"** — so
`client.sh` now repairs the prefix itself instead of every slice paying ~3 min for it.

Fidelity note on decision 2: the fork never actually fills `ProfessionIds` — in its tree the field is
declared (`CharacterPackets.h:269`, upstream, `///< @todo`), zeroed in the `CharacterInfoBasic` ctor
(`CharacterPackets.cpp:259-260`) and written to the wire (`:343-344`), and nothing assigns it. Our port
therefore *leads* the fork here (`ProfessionIds[2]` = the character's `SkillLine.CategoryID == 11` lines,
first two by skill id). Money is the only char-select field where the fork's data equals ours
byte-for-byte (`entry.Money = fields[fieldCount-1]`).

## 2. Scope (do not relitigate)

* **Single realm.** The whole cross-realm carrier is out: `RealmRegistryEntry`, `GetRealmRegistry`,
  `CrossRealmSchema`, `GetCrossRealmSchemas`, `realm_character_schemas`, `_crossRealmCharacters`, the
  `AuthHandler` `VirtualRealms` loop, the cross-realm mail loop, and `worldserver.conf.dist`'s 14-line
  block. **The port adds no config key at all** (not a `Warband.*`, not a `CharacterSelect.*`).
* **Dropped 2026-10-06 (round 2)**: the 8 `WarbandScene*` DB2 stores + `DB2Manager::GetWarbandScenePlacements`
  + their 11 hotfixes tables. Measured: in the fork every one of those stores is referenced **only from
  `src/server/game/DataStores/`** — the fork loads rows nothing reads, and the client draws the camp from
  its own DB2s. `sGlobalStringsStore`'s single user is the default group's localized name, which this port
  writes as the enUS literal `Favorites`.
* **Dropped**: `Warband.StarterScenes.Enable/List` (fork `CollectionMgr.cpp:81-127`) — it needs a **live**
  `configs/worldserver.conf` edit and only grants starter camp scenes.
* **Deviation from the fork (phase 5)**: `CHAR_SEL_WARBAND_MAX_LEVEL_CHARS` is bound to **`m_accountId`**,
  not the fork's `m_battlenetAccountId`. The predicate compares `characters.account`, so binding a
  battlenet id counts the wrong characters (or none); see §4c. Do not "restore parity" here.
* **Deviation from the fork (phase 3b, corrected 2026-10-06)**: the fork's `HandleAutoDepositCharacterBank`
  rewrite is **not** kept. Its only effect on that opcode was `TryAutoDepositItem`'s fall back to *any* tab,
  which let a character-bank deposit override the player's per-tab deposit filters; the upstream body is
  restored instead (slice `slice346-bankreagent`, §5.9), with the fork's helpers kept for the **account**
  path only.
* Migrations go in the **slice's own tree** (`<tree>/sql/updates/<db>/master/`): that is the only stream a
  slice mounts. The outer `local_sql_fixes/` is mounted for `world` + `characters` only, so auth and
  hotfixes have no local stream, and a slice cannot write the outer repo at all. Allocate every id with
  `tools/sql-migration/wow-sql-migration next --db <db> --stream tree`.

## 3. The phases

| # | phase | content | state |
|---|---|---|---|
| 1 | character-selection extras | realmless list + `c.money` + `ProfessionIds` + the two regionwide packets/handler | **DELIVERED** — `slice/slice346-charsel` → `bots` `14deb3acf393`; evidence `docs/evidence/346-charsel/` + `docs/evidence/346-probe/` |
| 2 | warband groups | auth tables + login statements + `WarbandGroups` in the enum + the `Favorites` default + `CMSG_SETUP_WARBAND_GROUPS` + the `Player::DeleteFromDB` member cleanup | **DELIVERED** — `slice/slice346-groups` → `bots` `d43edcb12053`; evidence `docs/evidence/346-groups/` |
| 3 | account-wide warband bank | auth tables, DB layer, `Player` load/save + coinage, `BankHandler` account ops, `BankPackets` money, opcodes, `UpdateFields` `FlushBits`, the banker `npcflag` world row; then the auto-deposit path | **DELIVERED** — 3a: `slice/slice346-bank-core` → `bots` `c9d064379b56` (evidence `docs/evidence/346-bank/`); 3b: `slice/slice346-bank-3b` → `bots` `eeea482688ea` (evidence `docs/evidence/346-bank-3b/`) |
| 4 | warband taxi mask | `warband_taxi_mask` (characters) + `CHAR_SEL/REP_WARBAND_TAXI_MASK` + `PLAYER_LOGIN_QUERY_LOAD_WARBAND_TAXI_MASK` + `PlayerTaxi::MergeAccountTaxiMask` + `TaxiHandler` persists (`:152-158,174-181`) | **DELIVERED** — `slice/slice346-taxi` → `bots` `b087c688a133`; evidence `docs/evidence/346-taxi/` |
| 5 | warband alt-XP + warbound items | `GetWarbandMaxLevelCharCount` (`Player.h:3025,3593`, `Player.cpp:19255-19256`) + `CHAR_SEL_WARBAND_MAX_LEVEL_CHARS` + `KillRewarder.cpp:162-164` + `Player.cpp:15440-15443`; `Item::IsWarbandBound`/`ConvertToSoulbound`/`IsAccountBound` (`Item.cpp:1769-1792`, `Item.h:236-237`) + `MailHandler.cpp:166,218-220` + `TradeHandler.cpp:765-769` | **DELIVERED** — `slice/slice346-altxp` → `bots` `787b33f68171`, evidence `docs/evidence/346-altxp/`; alt-XP **proven** live, the warbound half closed as ported + predicate-verified + **data-limited** (`docs/evidence/346-warbound/`, harness gap = item 347) (§4c) |
| 6 | scene data plumbing | — | **DROPPED** (round 2) |

**Sequential, not parallel**: every phase but 6 edits `Player.{h,cpp}` and/or `CharacterHandler.cpp` /
`CharacterPackets.*` / `Opcodes.cpp`, so concurrent branches would conflict on replay. One slice at a
time, each on its own `slice/*` branch, integrated serially.

### Where the client draws what (measured 2026-10-06, `docs/evidence/346-probe/`, `bots` `14deb3acf393`)

The warband character-select screen has two surfaces and they show **different** fields. The
character-list **ROW** carries the unread-**mail** badge (a brown envelope off the row's left edge); the
3D camp **character HOVER CARD** (hover a character standing in the scene, nothing else) carries the
per-character **gold, exact to the copper**, and the **two primary professions** as two icons plus their
names. No list row, nameplate, bottom bar or tooltip shows gold or professions — which is how phase 1's
first run mistook them for undrawn. So any acceptance that says "the client shows X" must hover the camp
character, and any **negative** result needs the mail badge as a positive control; a same-state
re-capture 24 s apart gives the noise floor (~70 AE on the list panel, ~1.5 AE on a badge box — anything
above ~100 AE is signal). Unrelated and unfixed: the client intermittently renders only a subset of the
rows the server sent (the fork's known issue; our port carries the fork's `ListPosition = 0` fix and still
sees it). Caveat on professions: live `characters` has **0** `SkillLine.CategoryID == 11` rows, so the
profession icons only appear for a character that actually has one.

### Phase 2 finding

The client's member→group layout is **client-derived**, not the server's rows: the evidence shows three
fixtures (including clearing all server-side group state) producing the same layout, and this client
rewrites `warbandSceneId` on its own (it wrote `29` for one group and `1` for the default). Residual worth
keeping: `HandleSetupWarbandGroups` deletes every row for the account and only *then* re-inserts the
groups whose scene id the store knows (`CharacterHandler.cpp:793-798`, after the delete-all at `:780`), so
a future client patch whose scene ids we have not extracted would silently lose groups on any save —
storing the id unvalidated, or clamping an unknown one to 0, degrades gracefully instead.

## 4. Phase 3 — what our tree already had (measured before the port)

Upstream 12.x ships most of the account bank's **presentation** but guards it off and has **no storage**:

| surface | our tree @ `d43edcb12053` |
|---|---|
| `UNIT_NPC_FLAG_ACCOUNT_BANKER` | `=` `0x4` (`UnitDefines.h:322`); `UNIT_NPC_FLAG_BANKER` `0x20000` (`:337`) |
| `PlayerInteractionType::AccountBanker` | present (`DBCEnums.h:2295`) |
| update fields | `NumAccountBankTabs`, `AccountBankTabSettings`, `AccountBankCoinage` all present |
| `BankerActivate` / `BuyBankTab` | `BankHandler.cpp:66-68` early-returns unless Banker/CharacterBanker (its switch *has* an `AccountBanker` case); `:157` returns unless `BankType::Character` (its switch *has* a `BankType::Account` case) |
| `HandleUpdateBankTabSettings` | the `AccountBank` case is live (`:228-263`) |
| `HandleSortAccountBankBags` | a deliberate TODO stub in **both** trees (`ItemHandler.cpp:1224`) — not implemented anywhere |
| opcodes | `CMSG_ACCOUNT_BANK_DEPOSIT_MONEY` (`Opcodes.h:44`), `CMSG_ACCOUNT_BANK_WITHDRAW_MONEY` (`:45`), `CMSG_AUTO_DEPOSIT_ACCOUNT_BANK` (`:90`) all `STATUS_UNHANDLED` |
| storage | **missing entirely**: no `account_bank*` SQL anywhere, no Login/Character DB statements, no `_LoadAccountBank*`/`_SaveAccountBank*`/`CanAccountBankItem`/`AccountBankCoinage` |
| `UpdateFields.cpp` | `BankTabSettings::WriteUpdate` (`:4754`) lacks the leading `data.FlushBits()` the fork added (fork `:4757`) — needed for the client to parse the nested tab-settings updates |

Storage design (fork's, kept): account-global in **auth**, keyed by `battlenetAccountId` —
`account_bank_tab_settings` (PK `bnet,tabId`), `account_bank_item` (PK `bnet,bag,slot` → item guid +
`sourceRealm`), `account_bank_coinage` (PK `bnet`). Item **rows** stay realm-local in
`characters.item_instance`; the slot map joins through `auth.account_bank_item`
(`CharacterDatabase::GetAccountBankItemsQuery`). At login, `Player` loads tabs+coinage synchronously,
pre-creates one `ITEM_ACCOUNT_BANK_TAB_BAG` (208392) bag per purchased tab into inventory bag slots
100..104, then stores the banked items into those bags — they are ordinary `m_items` entries, so the
client receives them in the normal item update stream. There is **no dedicated SMSG** for bank contents
and none exists in the fork.

### Phase 3a — landed and integrated

Branch `slice/slice346-bank-core` (5 commits on `d43edcb120`, replayed onto `bots` `c9d064379b56`):

* `596b6bec37` — the port: `sql/updates/auth/master/2026_10_06_02_auth_warband_bank.sql` (3 `CREATE TABLE
  IF NOT EXISTS`), `sql/updates/world/master/2026_10_06_01_world_warband_bank_npcflag.sql` (the verbatim
  `UPDATE creature_template SET npcflag = npcflag | 0x4 WHERE npcflag & 0x20000;`), the Login/Character
  DB layer, the `Item` predicates (`IsWarbandBound`/`IsAccountBound` + the template flag — the minimum
  the bank code needs to compile; `ConvertToSoulbound` and the Mail/Trade gating stay in phase 5),
  `Player` load/save/coinage/slot-accessors/`CanAccountBankItem`/item-movement arms, `BankPackets` (3
  packets), `BankHandler` (the two gates, the auto-bank dispatch, the account stores, the money
  handlers), the 3 opcode rebinds, the `FlushBits()`.
* `68bb9bccb8` — evidence, the account-bank lock, and the D1 fix.
* `623e1ede45` — D2 fixed: a dedicated account-bank-tab-bag branch in `_LoadInventory`'s not-in-bag path,
  so the tab bag now restores under a **stable guid** and no `item_instance` row is orphaned per login.
  The position-test predicates were deliberately **not** widened: `IsBankPos`/`IsInventoryPos` are shared
  by `CanStoreItem`/`CanBankItem`/`SwapItem` and the guild-bank/ItemHandler gates, and their `(uint16)`
  overload is what `IsAccountBankPos` delegates to.
* `09d981cb24` — evidence: D1/D2 re-fired live (bag guid stable, no stale row) and the money popup driven.
* `423b54f372` — evidence: the account-bank gold deposit/withdraw round trip verified end to end
  (section 7 of `docs/evidence/346-bank/EVIDENCE.md`), and the two money opcodes proven on the wire.

Verified end to end in the slice (evidence `docs/evidence/346-bank/`): the migrations apply through the
real updater; the client reaches the world as **Chana** at *Kirsten Westmill &lt;Banker&gt;*, Trade
District; the Bank frame offers **Bank / Warband Bank** and the Warband Bank tab opens with its purchase
prompt; buying tab 1 writes `auth.account_bank_tab_settings (bnet 1, tabId 0, 'Tab 1')` and drops
`characters.money` 200000000 → 190000000 (the 1,000g cost); right-clicking item 41751 sends
`CMSG_AUTOBANK_ITEM` with `BankType::Account`, landing it in Tab 1 slot 0, and after `saveall`
`auth.account_bank_item` = `(1,0,0,34,1)` with `item_instance` guid 34 still present; after a relog the
item is still in the bank.

**The money opcodes work** (session 3, `423b54f372`). Acceptance step 4 passes end to end and the packet
`Read()` order (`Banker` then `Money`) is now verified against the 12.1.0.69933 client — the two forks
only asserted it. Why the first two sessions saw nothing: the "Amount to deposit:" popup is **one edit box
plus three coin icons**, and the icons are a *denomination selector*, not a value — clicking the gold coin
only highlights the gold column, and an empty box makes the client send **no packet** at all. The working
gesture is click `Deposit` → click into the box and *type* the amount (`client.sh exec keyinject type
<digits>`, without the chat-opening Return that `client.sh type` wraps around the text) → `Accept`; with
the gold column selected, `1` moves 1g (10,000 copper). Measured: `auth.account_bank_coinage` 0 → 10000 →
0 with `characters.money` 190000000 → 189990000 → 190000000, plus a 0 → 100000000 → 0 cycle, the panel's
own row following (`1 0 0` / `0` / `10,000 0 0`). The probes (an inbound-opcode logger plus the two parsed
handler prints, ERROR-level because this stack runs `Logger.root=5`) were reverted — the integrated tree
is probe-free.

Also not fired: the auto-deposit path (3b) and `HandleSortAccountBankBags` (a stub in every tree).

Two defects found in the fork's save/load pair (both inherited, so this port is the first place they
surfaced):

* **D1** (fixed in `68bb9bccb8`, **re-verified live**): the fork's `_SaveInventory` guard *skips* the
  `character_inventory` write for items inside an account-bank tab bag. Right for a new item, wrong for an
  item **moved** from the backpack — its old row survives, and because `_LoadInventory` runs before
  `_LoadAccountBankItems` the next login loads it into the backpack *and* the bank (observed: bag 0 slot
  35 item 34 in `character_inventory` together with `(bag 0, slot 0, item 34)` in `auth.account_bank_item`).
  The branch now emits `CHAR_DEL_CHAR_INVENTORY_BY_ITEM` for account-bank items instead of skipping.
* **D2** (fixed in `623e1ede45`, **re-verified live**): the tab bag could never be restored from `character_inventory`.
  `_LoadInventory`'s not-in-bag branch needs `IsInventoryPos`/`IsEquipmentPos`/`IsBankPos` to match, and
  none covers slots 100-104 (`IsBankPos` stops at 63..69, `IsInventoryPos` at 63, `IsEquipmentPos` at 30).
  The row is orphaned, `_LoadAccountBankItems`'s pre-creation loop builds a fresh bag every login (probe:
  `bagfound false`), and one orphaned `item_instance` row (entry 208392) leaks per login. The fork has the
  identical code. Fixed with the dedicated branch in `_LoadInventory`'s not-in-bag path — deliberately
  **not** by extending `IsBankPos`/`IsInventoryPos`/`IsEquipmentPos`, which are shared by
  `CanStoreItem`/`CanBankItem`/`SwapItem` and the guild-bank/ItemHandler gates. The tab bag now restores
  under a stable guid and the per-login orphan is gone.

### Phase 3b — the auto-deposit path (landed and integrated)

Branch `slice/slice346-bank-3b` (`fde6319a76`, 5 files +309/-15 on top of `c9d064379b56`), replayed onto
`bots` `eeea482688ea`; evidence `docs/evidence/346-bank-3b/`.

* `Handlers/BankHandler.cpp` — the file-local `TryAutoDepositItem(Player*, BankType, Item*)` (fork
  `:298-333`: pick the tab with `PickAutoDepositTab`, try it first, then scan every tab; each attempt goes
  through `CanAccountBankItem`/`CanBankItem` with `swap = false` and refuses the no-op). The
  character-bank handler is rewritten to the fork's body, and the **new** `HandleAutoDepositAccountBank`
  (`CanUseBank` → account-tab-count guard → `GetItemsForBankAutoDeposit(BankType::Account,
  IncludeReagents)`) is what `CMSG_AUTO_DEPOSIT_ACCOUNT_BANK` now reaches.
* `Entities/Player/Player.{h,cpp}` — `GetItemAutoDepositCategory`, `AllPriorityFlags`, `PickAutoDepositTab`,
  `GetItemsForBankAutoDeposit`. The fork's `GetWarboundItemsToDeposit` (`:9766-9782`) is **dead in the
  fork** (no caller anywhere) and was deliberately not ported.
* `Opcodes.cpp` — `CMSG_AUTO_DEPOSIT_ACCOUNT_BANK` (`Opcodes.h:90` = `0x3D02EA`) rebound from
  `STATUS_UNHANDLED`/`Handle_NULL` to `STATUS_LOGGEDIN`, `PROCESS_THREADUNSAFE`.
  `AutoDepositAccountBank::Read()` was already byte-identical to the fork (`Bits<1>(IncludeReagents)` then
  `GUID Banker`) and is unchanged.

Client acceptance: the Warband Bank frame's **"Deposit All Warbound Items"** emits the packet (ERROR probe
`DBGAUTO inbox opcode=0x3D02EA … includeReagents=true accountTabs=1`, then
`DBGAUTO item entry=197795 … deposited=true`; the probe was reverted, the committed tree is probe-free).
The warbound candidate (item entry 197795, `ItemSparse.Bonding = 8 = BIND_BNET_ACCOUNT`, backpack slot 39)
lands in `auth.account_bank_item (1,0,0,9000001,1)` with **no** per-character `character_inventory`
position and its `item_instance` row kept; a soulbound non-account control (entry 34652) does not move; the
account tab bag stays stable (`822454`). Not exercised: the `DisableAutoSort` ("Cleanup: Ignore this tab")
opt-out and the `PickAutoDepositTab` priority-category branches — the fixture had only a `depositFlags = 0`
tab, i.e. the fallback branch.

Fixture gotcha found while seeding: in this tree `INVENTORY_SLOT_ITEM_START = 35`, so bag 0 slots 0…34 are
equipment/profession slots; an item parked at slot 3 is the *shirt* slot, and `_LoadInventory` mails it
back with `EQUIP_ERR_NOT_EQUIPPABLE` (20).

## 4b. Phase 4 — the warband taxi mask (landed and integrated)

Branch `slice/slice346-taxi` (`967a13d23f`, 8 files +256/-4 on top of `eeea482688ea`), replayed onto
`bots` `b087c688a133`; evidence `docs/evidence/346-taxi/`.

* **Storage** — the account-scoped mask lives in the **characters** DB: `warband_taxi_mask`
  (PK `battlenetAccountId`, `taximask` text), migration
  `sql/updates/characters/master/2026_10_06_01_characters_warband_taxi_mask.sql`. It is the one table in
  this port that is account-scoped *inside* `characters` rather than in `auth` — the fork's shape, kept.
* `CharacterDatabase.{h,cpp}` — `CHAR_SEL_WARBAND_TAXI_MASK` / `CHAR_REP_WARBAND_TAXI_MASK` under the
  fork's names and SQL.
* `PlayerTaxi.{h,cpp}` — `LoadTaxiMaskFromString` + `MergeAccountTaxiMask` (OR the account mask into the
  character's own).
* `Player.{h,cpp}` — the `PLAYER_LOGIN_QUERY_LOAD_WARBAND_TAXI_MASK` entry and the merge in `LoadFromDB`;
  `_SaveAccountTaxiMask` writes the account row from `SaveToDB`.
* `TaxiHandler.cpp` — both persistence arms, with the fork's `NotAccountWide` skip.
* `CharacterHandler.cpp` — the `LoginQueryHolder` carries the account's battlenet id and the prepared
  query.

Acceptance, all three driven in the slice: **A** = Andra (guid 4, map 0) is teleported same-map to Thor
(Sentinel Hill, Westfall) and *learns node 4 through the flight master's gossip*; both her
`characters.taximask` and `warband_taxi_mask` for battlenet account 1 move `34 …` → `42 …`
byte-for-byte (learn → persist). **B** = Chana (same battlenet account, map 609, never near a flight
master) gains node 4 on login, `34` → `42`, through the login merge alone (merge). Negative controls: the
**bnet-2** row stays `58 8 0 6 …` (the `REPLACE` targets one battlenet id) and the pre-save same-account
character Amelia (guid 2) stays `34` — a character's own stored mask only converges at *its* next save.

**The merge proof is server-side, not client-side — a fixture limitation, not a port one.** The headless
client on this stack never completes a cross-map teleport, and the second same-account character was on
map 609, so no flight map could be opened with a merged mask. A screen proof needs a same-account
character parked in map 0 whose own mask lacks the node.

Also worth keeping: the flight-master NPC flag is `UNIT_NPC_FLAG_FLIGHTMASTER = 0x2000`
(`UnitDefines.h:333`) — `0x20000` is the *banker* (what phase 3 read). Stormwind's is Dungar Longdrink
(entry 352, spawn guid 314136, map 0 at -8835.3, 490.4, 109.7).

## 4c. Phase 5 — the warband alt-XP bonus and the warbound binding (landed; warbound closed as data-limited)

Branch `slice/slice346-altxp` (`4c803349e9`, 8 files +56/-5, **no migration**), replayed onto `bots`
`787b33f68171`; evidence `docs/evidence/346-altxp/`. The last phase: every phase-1…5 commit is now in
`bots`.

* **Alt-XP** — `CHAR_SEL_WARBAND_MAX_LEVEL_CHARS` (the fork's `SELECT COUNT(*) FROM characters WHERE
  account = ? AND level = ? AND guid != ? AND deleteDate IS NULL`), queued as
  `PLAYER_LOGIN_QUERY_LOAD_WARBAND_MAX_LEVEL_COUNT` from the `LoginQueryHolder` and cached by
  `Player::GetWarbandMaxLevelCharCount()` (clamped to **5**); the bonus is `xp += xp*altCount*5/100`,
  applied in `KillRewarder::_RewardXP` *and* `Player::GetQuestXPReward`.
* **Warbound binding** — `Item::ConvertToSoulbound()` (fork verbatim: bonding **9**
  (`BIND_BNET_ACCOUNT_UNTIL_EQUIPPED`) only, skips when `ITEM_FIELD_FLAG_CONVERTED_WARBOUND`),
  `IsBindedNotWith` switched to `IsAccountBound()`, the `MailHandler` warbound arms (the faction exemption
  at `:166`, the `EQUIP_ERR_NOT_SAME_ACCOUNT` gate at `:218-220`) and the `TRADE_STATUS_NOT_ON_TAPLIST`
  refusal in `TradeHandler` (`:765-769`), plus the `Player::VisualizeItem` equip block — the fork's **only**
  `ConvertToSoulbound` caller (fork `Player.cpp:12348`). The behaviour is therefore: **mail and trade
  *gate*, they do not convert**; the conversion happens on equip.
* **Proven** — alt-XP, from the running server (temporary ERROR probe, reverted; `grep WARBANDPROBE` = 0):
  the login count moved `0 → 1 → 5` as level-90 rows were added to account 4, and the same bot killing the
  same level-30 creature gained `xp 17 → 21` at `alt=5` (exactly `17 + 17*5*5/100`) against `19 → 19`
  controls at `alt=0`. The probe printed the values `GiveXP` receives, not a `characters.xp` column delta —
  exploration/rest XP made a raw column delta impractical in the session.
* **Closed 2026-10-06 as ported + predicate-verified + data-limited** (`bots` `df0caa40f3e4`, evidence
  `docs/evidence/346-warbound/`). No mail or trade was ever driven — four rounds, and no `CMSG_SEND_MAIL`
  ever left the client (`Server.log` count 0, `characters.mail` max id unchanged): the compose frame's
  `Send` button stays disabled when the recipient is only set by `EditBox:SetText`, `SendMail()` from the
  chat box is taint-blocked, and an addon-created macro is tainted too. **The harness gap is item 347**;
  what these rounds did establish, and which is worth more than the verdict:
  a working SavedVariables read channel out of the headless client (a probe module inside the slice's own
  copy of `tools/client-testing/addons/WowTestHarness/`, read from the host at
  `WTF/Account/<ACCOUNT>/SavedVariables/WowTestHarness.lua`); the client's own calibration
  (`pixel = cursorUI*0.9375`, `pixel_y = 720 - cursorUI_y*0.9375`), which kills the earlier aiming misses;
  the mail frames have nil `GetLeft/GetTop/GetCenter` but a working `GetBoundsRect`;
  `SetBinding("F9","MACRO 121")` is a real binding action and a hardware `key F9` executes the macro (the
  untried untainted route is `macros-cache.txt` + `bind <KEY> MACRO <n>` seeded while logged out); and
  `ShowUIPanel(showmail)` is not enough because `MailHandler.cpp:72` refuses when
  `CanOpenMailBox(packet.Mailbox)` fails.
* **Two data findings that make the warbound half inert in *this* build** — not port defects, and the
  reason a verdict would have been cheap to misread: (1) there is **no equippable Bonding-9 item**
  (`wow_db2 find ItemSparse --where Bonding=9` → exactly 247776 / 253455 / 253473, all `InventoryType 0`),
  and `ConvertToSoulbound`'s only caller is `Player::VisualizeItem`, so the conversion — and every
  soulbound-warbound state — is unreachable in gameplay; entry **197795** (`Hoard of Draconic Delicacies`)
  is Bonding **8**, so it can only ever exercise the mail/trade gate, never convert. (2) The `:166`
  cross-faction arm is short-circuited for any account holding `RBAC_PERM_TWO_SIDE_INTERACTION_MAIL`, so a
  *successful* cross-faction send proves nothing unless the sender is a non-GM — the slice client's account
  had to have its `account_access` row deleted for that case to mean anything.
* **Also unexercised**: the quest-XP hook (`Player::GetQuestXPReward`).

## 5. Hazards and notes for the next session

1. **The phase-2 auth migration carries `DROP TABLE IF EXISTS`** (`sql/updates/auth/master/2026_10_06_01_auth_warband_groups.sql:8-9`,
   applied on live, hash `483C8E35…`). An edit to an applied migration re-runs the whole file, so any later
   touch of that file would drop `account_warband_groups` and `account_warband_group_members` (FK
   `ON DELETE CASCADE`) and every account's groups with them. The framework's own tables use `CREATE TABLE
   IF NOT EXISTS` for this reason. The tables were empty at the time of writing, and the promote guard
   reports a changed applied file as a hazard, so the fix (make it `IF NOT EXISTS`) is free at the next
   landing — do not edit it casually. The phase-3 auth file already uses `IF NOT EXISTS`.
2. **Client-launch tax (hit for real in session 3, not just reported)**: the reflinked Wine prefix ends up
   reporting Windows build 22000 (wine's `win11` default stamps over the template's 19045), and the
   Burralis launcher then refuses with *"Unsupported (End of Service) Windows version: Microsoft Windows
   11, 22000"* and closes in 10 s. Clearing it is registry-only: set `CurrentBuild`/`CurrentBuildNumber`
   = `26100` plus `ProductName`/`DisplayVersion` on both `HKLM\Software\Microsoft\Windows NT\CurrentVersion`
   `…\Wow6432Node\…`, then `wineserver -k`. Session 3 did this with a slice-local, uncommitted
   `client-state/fixwin.sh` and lost ~3 minutes; §7.6 of the evidence has the verbatim launcher message.
   **Resolved 2026-10-06**: recorded as the trap `client-prefix-win-build` and then automated in
   `client.sh launch` (`stamp_win_build` — detect the refusal, stop the prefix's wineserver by its
   absolute path, wait for it to be gone, rewrite the four keys, relaunch once). `slice346-d3` paid
   for the two details that make it work: `wineserver` is not on the client container's PATH, and a
   live server writes its in-memory registry back over the stamp as it exits.
   Session 5 also hit two more launch traps: the client container had **no `/etc/machine-id`** (the
   launcher dies on it until one is created), and the slice's **builder must finish before the client is
   launched** if the client's login is to see the new binary.
3. **Do not "fix" `IsAccountBankPos(uint16)`**: in our tree it aliases `IsBankPos(pos >> 8, pos & 255)`, not
   the fork's `(bag, slot)`; its only reachable effect is in `TradeHandler.cpp:328/352`, which passes
   `(GetSlot(), GetBagSlot())` in that order. Preserve it.
4. **The tab bag is saved through `character_inventory`; the items inside it must not be** — getting this
   backwards duplicates positions across characters (this is what D1 is).
5. **`_LoadAccountBankItems` must run after `_LoadInventory`** with the tab-bag pre-creation loop *before*
   the item loop, or the empty-tab bug returns.
6. No `PLAYER_LOGIN_QUERY_*` entry is needed for phase 3 (the account-bank loads are synchronous); the
   fork's new login-query ids belong to phases 4/5.
7. `BankTab.db2` must carry the `BankType::Account` rows `sBankTabStore` is scanned for, and the world DB
   the banker templates: live `creature_template` has **130** rows with `npcflag & 0x20000`, 3 of them
   already flagged `0x4`.
8. The `--version` banner embeds `revision_data.h` from cmake-configure time, so an incremental dev-loop
   relink does not regenerate it; prove the running code functionally, never from the banner (phase 2 hit
   exactly this).
9. **The character bank's "Deposit All Reagents" is upstream's, and 3b's rewrite of it was reverted
   (2026-10-06).** What this core actually does — read it before theorising, an earlier note of this file
   got it wrong and the slice had to falsify it:
   * The separate reagent-bank slot range is **gone**: upstream commit `5cf0c6c8bb` ("Core: Updated to
     11.2.0") deleted the pre-11.2 `IsReagentBankUnlocked()`/`REAGENT_SLOT` model. `CanBankItem(…,
     reagentBankOnly = true)` (`Player.cpp:11233-11260`) stores only into the character bank tab bags
     `BANK_SLOT_BAG_START … 68` whose `CharacterBankTabSettings[i].DepositFlags` carries
     `BagSlotFlags::PriorityReagents`. The unlock flag
     (`characters.playerFlagsEx & PLAYER_FLAGS_EX_REAGENT_BANK_UNLOCKED`, `Player.h:556`) is **not
     consulted** any more; the tab count is `characters.bankTabs`.
   * With **0 purchased tabs** the client's bank frame shows only the purchase prompt — there is **no**
     deposit button, so no `CMSG_AUTO_DEPOSIT_CHARACTER_BANK` is ever sent. A "no-op because
     `tabCount == 0`" is therefore *not* client-reachable; the first note in this file claiming a
     regression from it was wrong.
   * The fork's rewrite (ported as-is in `eeea482688ea`) made the real change through
     `TryAutoDepositItem`: after the priority pick it **falls back to any tab without `DisableAutoSort`**,
     so a character bank deposit could land in a *general* tab, overriding the player's per-tab deposit
     filters. That is the divergence, and it was not what the warband port needed.
   * Fix (slice `slice346-bankreagent`): the upstream body is restored below the existing `CanUseBank`
     guard, so reagents go only to `PriorityReagents`-flagged tabs, else `EQUIP_ERR_REAGENT_BANK_FULL`.
     `TryAutoDepositItem`/`GetItemsForBankAutoDeposit`/`PickAutoDepositTab` stay for the **account** path
     only — their `BankType::Character` arms are unused by design. Evidence
     `docs/evidence/346-bankreagent/`.
     Integrated at `bots` `a4522d3e7840`. Two facts the round produced and that are worth keeping:
     a tab bought through the client is written with `DepositFlags = BagSlotFlags::None`
     (`BankHandler.cpp:240`), so `PriorityReagents` only ever arrives through
     `CMSG_UPDATE_BANK_TAB_SETTINGS` (`Player.cpp:20749`) — the "reagent bank" is a *user-declared* tab.
     Verified live: one tab with `depositFlags = 0` → the packet arrives and the server answers
     `EQUIP_ERR_REAGENT_BANK_FULL` with nothing moved (the new filter is live). **Not proven**: a positive
     deposit into a `PriorityReagents`-flagged tab — the client would not re-open the bank frame in that
     round, because `SHIFT-I` cannot be delivered as a chord (the injector presses shift and `i`
     separately, so the client sees a bare `i`).
10. **A login-time proof does not need a teleport.** The headless client never completes a cross-map
   `.tele` (§4b), but a character can be *moved while offline* by SQL
   (`UPDATE characters.characters SET map=0, zone=1519, position_x=-8835.3, position_y=490.4,
   position_z=109.7 WHERE guid=<guid>`) and then logged in beside Dungar Longdrink — the worldport
   handshake that blocks the live `.tele` never runs on a login. That is the cheap way to re-prove an
   account→character login merge (the taxi mask, the alt-XP count) on screen.

## 6. Pointers

* Roadmap: item **346** (`roadmap show 346`) — `what` carries the phases; `delivered` carries the phase
  evidence lines; `artifact` names the fork revision.
* Evidence in-tree: `docs/evidence/346-charsel/`, `docs/evidence/346-probe/`, `docs/evidence/346-groups/`,
  `docs/evidence/346-bank/`, `docs/evidence/346-bank-3b/`, `docs/evidence/346-taxi/`,
  `docs/evidence/346-altxp/`.
* The fork's own SQL: `sql/custom/auth/Warband/Warband_{groups,bank}_auth.sql`,
  `sql/custom/characters/Warband/Warband_{base,taxi}_characters.sql`,
  `sql/custom/hotfixes/Warband/warband_base_hotfixes.sql`,
  `sql/custom/world/Systems/Warband/Warband_bank_world.sql`.
