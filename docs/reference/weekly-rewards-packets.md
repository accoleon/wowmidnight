# Great Vault (weekly rewards) packets (client 12.x build 70961, reverse-engineered)

Source: the decrypted in-memory `Wow.exe` image in the Ghidra project `$RUNTIME_ROOT/re/gproj`
(program `wow-inworld.exe`, base `0x140000000`), the same image and primitive readers as
`docs/reference/encounter-timeline-packets.md`: `0x1438ece80` uint8, `0x1438ecfc0` uint32, `0x1438ed060`
uint64; a "bits" byte is TrinityCore's `Bits<1>` + `FlushBits()` with the first bit in the MSB (0x80).
The opcode dispatcher `0x14064aa60` constructs each message (`case 0x450307/8/9`), calls the handler through
a global pointer (`0x144a40af0` RESULT, `0x144a40af8` CLAIM_RESULT, `0x144a40ae8` PROGRESS_RESULT, set in
`0x1426c8af0`), then destroys it. The `C_WeeklyRewards` Lua functions (`0x141897010`-`0x1418a0b40`) carry the
jump-over-junk obfuscation, so the field meanings below come from the plain helper functions they call and
from the Lua struct marshallers (`0x1418a2050`, `0x1418a2480`, `0x1418a2690`, `0x1418a2cb0`).

Calibration: `CMSG_REQUEST_INSTANCE_ENCOUNTER_EVENT_SYNC` (`0x1406cb880`) writes the opcode `0x3D0193` then a
packed guid, as `encounter-timeline-packets.md` documents; `ItemInstance` (`0x1406bbc90`) reads int32 ItemID, an
ItemModList (7-bit count `0x1406bbf70`, then {uint8, uint32}), a bits byte (0x80 = ItemBonus present), then
uint8 Context, uint32 count, uint32[count] BonusListIDs - exactly `ItemPacketsCommon.cpp`'s
`operator<<(ByteBuffer&, ItemInstance const&)`.

## Client state the messages fill

| store | written by | read by |
|---|---|---|
| activities vector `0x146c32d80` (0x120-byte records) | PROGRESS_RESULT, `0x140610230` | GetActivities `0x1426c96f0`, GetActivityEncounterInfo `0x1426ca110`, GetExampleRewardItemHyperlinks `0x1426ca500`, threshold toasts `0x1426c9190` |
| tier-progress vector `0x146c32d98` (0x10-byte records) | PROGRESS_RESULT, `0x1406100d0` | GetNumCompletedDungeonRuns `0x1426c8bd0`, GetSortedProgressForActivity `0x1426caf20` |
| rewards map `0x144839ca0` (key int32 -> vector of 0xa8-byte rewards) | RESULT `0x1426c89a0` | GetActivities (rewards, claimID), GetItemHyperlink `0x1426c9630`, CanClaimRewards, HasGeneratedRewards |
| "rewards generated" flag `0x1450adb88` | RESULT sets 1; CLAIM_RESULT success sets 0 | CanClaimRewards, HasGeneratedRewards, ClaimReward, GetActivities |
| manager `0x146e9ac38` (`0x141896f80`): +0x08 claim pending, +0x0C DisplaySeason ID | +0x0C from RESULT and PROGRESS_RESULT; +0x08 set by ClaimReward, cleared by CLAIM_RESULT | GetActivities (season name, Concession check against 18) |

Each of the three handlers fires `WEEKLY_REWARDS_UPDATE` (event hash `0x58bf8b6c359ca631`, loaded beside the
name string at `0x1418a305c`) when it changes state.

## SMSG_WEEKLY_REWARDS_PROGRESS_RESULT (0x450309) - the vault rows

Constructor `0x1406076c0`, reader `0x1406072c0`, handler `0x1426c8a70`.

| # | wire | client offset | meaning |
|---|---|---|---|
| 1 | uint8 | +0x20 | `WeeklyRewardProgressResult`: 0 Success, 1 NoSeason, 2 TimedOut, 3 DbError, 4 NoPlayer (enum registered at `0x1418a1e3f`). The handler stores nothing unless it is 0 |
| 2 | uint32 | - | activity count A |
| 3 | uint32 | - | tier-progress count B |
| 4 | uint32 | +0x58 | DisplaySeason ID (`DisplaySeason.db2`, store `0x144fd0f30`) the rows belong to; copied to manager +0x0C |
| 5 | A x Activity | +0x28 vector | see below |
| 6 | B x TierProgress | +0x40 vector | see below |

**Activity** (0x120 bytes; mapped to the Lua `WeeklyRewardActivityInfo` by `0x1426c96f0`):

| # | wire | offset | meaning |
|---|---|---|---|
| 1 | uint32 | +0x00 | `WeeklyRewardChestThreshold` ID. Lua `id`; `type` = the row's Type (field 0, `WeeklyRewardChestThresholdType`), `index` = field 2, `threshold` = field 1 come from that DB2 row |
| 2 | uint32 | +0x04 | Lua `progress` (divided by 100 for type 2 RankedPvP when a client flag is set) |
| 3 | uint32 | +0x0C | Lua `activityTierID` (`WeeklyRewardChestActivityTier` ID), copied only for type 1 Activities and type 6 World |
| 4 | uint32 | +0x10 | Lua `level`: the key level / difficulty / tier the slot's reward is based on; a rise while the slot is unlocked shows the improved-reward message (`0x1426c9190`) |
| 5 | uint32 | - | encounter count E |
| 6 | E x { uint32, int16 } | +0x18 vector | raid encounter progress. The uint32 keys a client index into `JournalEncounter` (store `0x146986ce0`) - most likely DungeonEncounterID (field 5), not proven; GetActivityEncounterInfo returns `encounterID` = JournalEncounter ID, `instanceID` = JournalInstanceID, `uiOrder` = OrderIndex from that row and `bestDifficulty` = the int16 (a DifficultyID). The raid toast counts entries whose int16 equals `level` |
| 7 | bits byte | | 0x80 -> +0x08 bool, threshold reached: a false->true change shows `WEEKLY_REWARDS_THRESHOLD_DUNGEONS` (type 1), `_PVP` (type 2), `_WORLD` (type 6) or the raid message (type 3); 0x40 -> example reward present; 0x20 -> upgraded example present |
| 8 | ItemInstance (if 0x40) | +0x30 | example reward item: GetExampleRewardItemHyperlinks `hyperlink` |
| 9 | ItemInstance (if 0x20) | +0xA8 | the next-level example item: GetExampleRewardItemHyperlinks `upgradeHyperlink` |

**TierProgress** (0x10 bytes; the Lua `WeeklyRewardActivityTierProgress`):

| # | wire | offset | meaning |
|---|---|---|---|
| 1 | uint32 | +0x00 | `activityTierID` (`WeeklyRewardChestActivityTier` ID; field 2 of that row is a DifficultyID: 2 Heroic, 23 Mythic, 8 Mythic Keystone) |
| 2 | int32 | +0x04 | `difficulty` (GetSortedProgressForActivity groups by it; for Mythic Keystone tiers it is the key level, by the grouping - not proven further) |
| 3 | uint32 | +0x08 | `numPoints`: completed runs; GetNumCompletedDungeonRuns sums it per tier DifficultyID into (heroic, mythic, mythicPlus) |
| 4 | uint8 | +0x0C | `WeeklyRewardChestThresholdType` the entry counts toward; GetSortedProgressForActivity(type) filters on it |

## SMSG_WEEKLY_REWARDS_RESULT (0x450307) - the generated choices

Constructor `0x140607110`, handler `0x1426c89a0`: replaces the rewards map, sets the generated flag, copies
the DisplaySeason ID to manager +0x0C.

| # | wire | client offset | meaning |
|---|---|---|---|
| 1 | uint32 | - | slot count S |
| 2 | uint32 | +0x38 | DisplaySeason ID the rewards were earned in |
| 3 | S x Slot | +0x20 vector | |

**Slot**: uint32 key (+0x00) = the `WeeklyRewardChestThreshold` ID of the slot (GetActivities matches it to
the activity by the row's type and index and returns it as `claimID`), uint32 reward count R, then R x Reward.

**Reward** (0xa8 bytes, reader `0x1406df520`; Lua `{type, id, quantity, itemDBID}` built at `0x1426c9f0b`):

| # | wire | offset | meaning |
|---|---|---|---|
| 1 | uint32 | +0x00 | `CachedRewardType`: 0 None, 1 Item, 2 Currency, 3 Quest (enum at `0x1418a1a87`); GetActivities lists only 1 and 2 |
| 2 | uint32 | +0x04 | `quantity` |
| 3 | bits byte | | 0x80 ItemDBID present, 0x40 untraced uint64 present, 0x20 CurrencyID present, 0x10 ItemInstance present |
| 4 | uint64 (if 0x80) | +0x08 | `itemDBID`: the key `GetItemHyperlink(itemDBID)` (`0x1426c9630`) looks up |
| 5 | uint64 (if 0x40) | +0x18 | untraced (no reader found) |
| 6 | uint32 (if 0x20) | +0x28 | currency ID: Lua `id` for type 2 |
| 7 | ItemInstance (if 0x10) | +0x30 | the item: Lua `id` = its ItemID for type 1; GetItemHyperlink builds the link from it. A type 1 reward is listed only when both ItemDBID and ItemInstance are present |

## SMSG_WEEKLY_REWARD_CLAIM_RESULT (0x450308)

Constructor `0x140607270`, handler `0x1426c89d0`. Body: one uint8, `WeeklyRewardChestClaimRewardResult`
(enum at `0x1418a1c39`): 0 Success, 1 InvalidThreshold, 2 PlayerNotFound, 3 InvalidSlot, 4 TooManyItems,
5 DbError, 6 LockFailure, 7 CountExceeded. The handler clears claim-pending; on 0 it empties the rewards map,
clears the generated flag and fires `WEEKLY_REWARDS_UPDATE`; otherwise it shows a game error: 3 ->
`ERR_INV_FULL` (2), 7 -> `ERR_TRADE_MAX_COUNT_EXCEEDED` (251), any other -> `ERR_INTERNAL_ERROR` (1). It does
not add the item: the item arrives through the server's normal item push.

## Client messages

| opcode | id | body | sent by |
|---|---|---|---|
| `CMSG_REQUEST_WEEKLY_REWARDS` | 0x3D0269 | empty (writer `0x1406cd8b0`, vtable `0x143fb3a48`) | the module init `0x1426c8af0` (when a world connection exists) and `C_WeeklyRewards.OnUIInteract` (`0x1418a02a4`, throttled by `0x1448f85b8`-`0x1448f85c4`) |
| `CMSG_CLAIM_WEEKLY_REWARD` | 0x3D0268 | uint32 (writer `0x1406cd860`, vtable `0x143fb3a20`) | `C_WeeklyRewards.ClaimReward(id)` (`0x141897a53`): the Lua `id` argument as given - the UI passes an activity's `claimID`, i.e. the slot's `WeeklyRewardChestThreshold` ID from RESULT |

The client does not name the reply to the request; since the activities only come from PROGRESS_RESULT and
the choices only from RESULT, a server answers `CMSG_REQUEST_WEEKLY_REWARDS` with PROGRESS_RESULT, plus
RESULT while generated rewards are unclaimed.

## Gates

- **Claim**: ClaimReward and CanClaimRewards (`0x141897527`) require the current player interaction
  (`0x1402a45d0` +0x30) to be 0x31 = `PlayerInteractionType::WeeklyRewards` (49), the generated flag set,
  the rewards map non-empty and (ClaimReward) no claim pending. The interaction comes from
  `SMSG_NPC_INTERACTION_OPEN_RESULT` with InteractionType 49 (TrinityCore `NPCInteractionOpenResult`);
  `C_WeeklyRewards.CloseInteraction` ends it. The vault object is `GAMEOBJECT_TYPE_WEEKLY_REWARD_CHEST` (59),
  which TrinityCore's `GameObject::Use` does not handle. `CurrencyGainSource::WeeklyRewardChest` (43) is the
  currency source for a currency reward, not an interaction type.
- **HasGeneratedRewards** (`0x14189f4a2`): generated flag and rewards map non-empty.
- **HasAvailableRewards** (`0x14189f00c`) and **AreRewardsForCurrentRewardPeriod** (`0x14189706c`) read
  active-player +0x8034 (non-zero = available; compared with the current period from `0x1421d6da0`). This
  matches `ActivePlayerData::WeeklyRewardsPeriodSinceOrigin` and ModifierTree 313; the offset is not proven
  against the update-field layout.
- `SMSG_SEASON_INFO`'s `WeeklyRewardChestsEnabled` bit: no read traced in this pass (untraced).

## Lua API to client function

AreRewardsForCurrentRewardPeriod `0x141897010`, CanClaimRewards `0x1418974d0`, ClaimReward `0x141897980`,
CloseInteraction `0x141897ea0`, GetActivities `0x1418982c0` (builder `0x1426c96f0`), GetActivityEncounterInfo
`0x141899080` (`0x1426ca110`), GetConquestWeeklyProgress `0x14189a150`, GetDifficultyIDForActivityTier
`0x14189b010`, GetExampleRewardItemHyperlinks `0x14189b8b0` (`0x1426ca500`), GetItemHyperlink `0x14189c9c0`
(`0x1426c9630`), GetNextActivitiesIncrease `0x14189d270`, GetNextMythicPlusIncrease `0x14189d800` (reads
`MythicPlusSeasonRewardLevels`, store `0x1469600c0`), GetNumCompletedDungeonRuns `0x14189dd20` (`0x1426c8bd0`),
GetSortedProgressForActivity `0x14189e1f0` (`0x1426caf20`), HasAvailableRewards `0x14189efb0`,
HasGeneratedRewards `0x14189f450`, HasInteraction `0x14189f8f0`, IsWeeklyChestRetired `0x14189fd80`,
OnUIInteract `0x1418a0240`, ShouldShowFinalRetirementMessage `0x1418a06b0`, ShouldShowRetirementMessage
`0x1418a0b40` (registration `0x1418a110f`-`0x1418a19c5`). This build has no `AreRewardsLocked`.
