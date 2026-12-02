# Encounter timeline packets (client 12.x, reverse-engineered)

Source: the decrypted in-memory `Wow.exe` image (`$RUNTIME_ROOT/re/wow-inworld.bin`, base `0x140000000`),
decompiled with Ghidra. Each server message is a class whose constructor deserializes it; the opcode
dispatcher (`0x14064aa60`) constructs the message, calls the handler through a global pointer, then
destroys it. Primitive readers: `0x1438ece80` uint8, `0x1438ecf20` uint16, `0x1438ecfc0` uint32,
`0x14393f1d0` packed `ObjectGuid` (16-bit mask, then the non-zero bytes - TrinityCore's packed format).
A "bits" byte is TrinityCore's `Bits<1>` + `FlushBits()`: the first bit is the byte's MSB (0x80).

Calibration: `SMSG_ENCOUNTER_START` (`0x1405f9030`) reads int32, int16, int32, uint32 count, then
`count` player blocks - exactly what `EncounterStart::Write` sends.

## TimelineEvent (client struct 0x68 bytes, reader `0x14065a730`)

| # | wire | client offset | meaning (traced to `C_EncounterTimeline` event info) |
|---|---|---|---|
| 1 | uint8 | +0x00 | `severity` (`EncounterEventSeverity`) |
| 2 | uint32 | +0x04 | timeline event instance id: key of the client's event map; `CAST_UPDATE` and removal address it |
| 3 | uint32 | +0x08 | sequence key: the client counts events per key and shows the count in the name (`encounterTimelineShowSequenceCount`); `BLOCKED_CHANGED` matches on it |
| 4 | uint32 | +0x0C | `spellID` (`spellName` comes from the spell's name) |
| 5 | uint32 | - | occurrence count N |
| 6 | uint32 | +0x28 | flags; bit 0 set = the client skips the event |
| 7 | uint32 | +0x2C | unknown (not read by the add path) |
| 8 | uint32 | +0x30 | unknown (not read by the add path) |
| 9 | uint32 | +0x34 | `iconFileID` |
| 10 | packed guid | +0x38 | unit guid; `BLOCKED_CHANGED` matches on it |
| 11 | uint32 | +0x4C | unknown (not read by the add path) |
| 12 | uint32 | +0x54 | `icons` (`EncounterEventIconmask`) |
| 13 | int32 | +0x58 | queue hold, ms: `maxQueueDuration` = value + 1000 ms when value >= 0, else 0 |
| 14 | uint32 | +0x5C | unknown (not read by the add path) |
| 15 | uint8 | +0x60 | unknown (not read by the add path) |
| 16 | N x { uint32, bits byte } | +0x10 vector | per occurrence: `duration` in ms; bit 0x80 is copied into the add request (+0x1d) but not into the stored record, so its meaning is untraced (`isApproximate`, record +0x31, is set elsewhere) |
| 17 | bits byte | +0x48, +0x50 | 0x80 = paused (record state 1 Paused instead of 0 Active); 0x40 = blocked |

Each occurrence becomes one Lua timeline event (`ENCOUNTER_TIMELINE_EVENT_ADDED`), source = Encounter (0).

## Messages

| opcode | id | body | handler |
|---|---|---|---|
| `SMSG_INSTANCE_ENCOUNTER_EVENT_SEQUENCE` | 0x45022A | uint32 count; TimelineEvent[count] | `0x1421d22d0`: replace - adds new ids, updates known ones, **removes every stored id not in the list** (an empty list clears the timeline) |
| `SMSG_INSTANCE_ENCOUNTER_TIMELINE_SYNC` | 0x45022B | uint32 count; packed guid; uint32; TimelineEvent[count] | `0x1421d2330`: ignored unless the guid is the active player's; occurrence times are absolute (client time base), converted to remaining time, past ones dropped; then as SEQUENCE |
| `SMSG_INSTANCE_ENCOUNTER_EVENT_APPEND` | 0x45022C | uint32 count; TimelineEvent[count] | `0x1421d2300`: add/update, no removal |
| `SMSG_INSTANCE_ENCOUNTER_EVENT_RESPAWN` | 0x45022D | uint32 count; uint32; TimelineEvent[count] | same handler as SEQUENCE |
| `SMSG_INSTANCE_ENCOUNTER_EVENT_BLOCKED_CHANGED` | 0x45022E | TimelineEvent (one, no count) | `0x1421d28f0`: for stored events with the same sequence key (+0x08) and guid, sets blocked = the 0x40 bit |
| `SMSG_INSTANCE_ENCOUNTER_EVENT_CAST_UPDATE` | 0x45022F | uint32 event id; uint32; packed guid; uint32; uint8 state; int8 occurrence index; uint32; uint32; bits byte (0x80 remove whole event, 0x40 paused, 0x20 blocked) | `0x1421d29d0`: state 1 = cast started on that occurrence, other = finished; without the 0x80 bit only that occurrence is dropped |
| `CMSG_REQUEST_INSTANCE_ENCOUNTER_EVENT_SYNC` | 0x3D0193 | packed guid | client asks for a `TIMELINE_SYNC` |
