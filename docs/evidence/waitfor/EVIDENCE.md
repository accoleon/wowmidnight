# `read --wait-for` fix - live-client proof (slice `waitfor`)

Client: in world as Amelia (`enter-world`), display headless compositor, geometry
`undecorated and exactly 1280x720 at 0,0`.

Commit under test: `bots` + landed `client.sh` `bar_json_matches` fix (look name up in
`fields` first, then among the decode's own scalars `version`/`sequence`/`checksum_ok`/`field_count`).

## Commands

### 2. Positive - top-level `field_count` now matches

```
$ time ./client.sh waitfor read --wait-for field_count=24
  geometry : undecorated and exactly 1280x720 at 0,0 - coordinates are exact
{"version": 1, "sequence": 13, "checksum_ok": true, "field_count": 24, "fields": {"health_max": 3280, "power_max": 1605, "aura_count": 2, "bag_free": 155, "bag_items": 13, "lfg_state": 3, "lfg_role_queued": 4, "lfg_role_drawn": 2}}

real    0m0.188s
user    0m0.095s
sys     0m0.051s
EXIT=0
```

Exit 0, 0.188 s - prints the version-1 JSON immediately, not the 20 s timeout.

### 3. Negative control - a wrong value must not false-match

```
$ time ./client.sh waitfor read --wait-for field_count=99 --timeout 4
  geometry : undecorated and exactly 1280x720 at 0,0 - coordinates are exact
{"version": 1, "sequence": 36, "checksum_ok": true, "field_count": 24, "fields": {"health_max": 3280, "power_max": 1605, "aura_count": 2, "bag_free": 155, "bag_items": 13, "lfg_state": 3, "lfg_role_queued": 4, "lfg_role_drawn": 2}}
read --wait-for field_count=99 timed out after 4s

real    0m4.564s
user    0m0.430s
sys     0m0.122s
EXIT=1
```

Exit 1 after 4.564 s (the full `--timeout 4`, not instant) - no false match, and the message
names the offending value correctly: `field_count=99 timed out after 4s`.

### 4. Pre-existing path still works

```
$ time ./client.sh waitfor read --wait-for lfg_role_drawn=2
  geometry : undecorated and exactly 1280x720 at 0,0 - coordinates are exact
{"version": 1, "sequence": 43, "checksum_ok": true, "field_count": 24, "fields": {"health_max": 3280, "power_max": 1605, "aura_count": 2, "bag_free": 155, "bag_items": 13, "lfg_state": 3, "lfg_role_queued": 4, "lfg_role_drawn": 2}}

real    0m0.179s
user    0m0.093s
sys     0m0.055s
EXIT=0
```

### 5. Other two new scalars

```
$ time ./client.sh waitfor read --wait-for checksum_ok=1
  geometry : undecorated and exactly 1280x720 at 0,0 - coordinates are exact
{"version": 1, "sequence": 44, "checksum_ok": true, "field_count": 24, "fields": {"health_max": 3280, "power_max": 1605, "aura_count": 2, "bag_free": 155, "bag_items": 13, "lfg_state": 3, "lfg_role_queued": 4, "lfg_role_drawn": 2}}

real    0m0.178s
user    0m0.085s
sys     0m0.063s
EXIT=0
=== version=1 ===
  geometry : undecorated and exactly 1280x720 at 0,0 - coordinates are exact
{"version": 1, "sequence": 44, "checksum_ok": true, "field_count": 24, "fields": {"health_max": 3280, "power_max": 1605, "aura_count": 2, "bag_free": 155, "bag_items": 13, "lfg_state": 3, "lfg_role_queued": 4, "lfg_role_drawn": 2}}

real    0m0.176s
user    0m0.081s
sys     0m0.065s
EXIT=0
```

## Verdict

| wait-for | exit | wall time | result |
|---|---|---|---|
| `field_count=24` | 0 | 0.188 s | matched (new top-level scalar) |
| `field_count=99 --timeout 4` | 1 | 4.564 s | timed out, correct value in message |
| `lfg_role_drawn=2` | 0 | 0.179 s | matched (existing path) |
| `checksum_ok=1` | 0 | 0.178 s | matched (new scalar) |
| `version=1` | 0 | 0.176 s | matched (new scalar) |

Both halves proven live: the top-level scalars resolve, and a wrong value fails closed with a
correctly-named timeout. No `bot`/worldserver changes were needed for this slice.

## Landing note (2026-10-08, item 373)

Raised byte-identical from the release tree's top level (`trinitycore/EVIDENCE-waitfor.md`; its slice
branch `slice/waitfor` has since been pruned). It produced no artifact of its own - the transcripts above
are the evidence.
