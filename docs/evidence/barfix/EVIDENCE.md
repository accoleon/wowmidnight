# barfix - end-to-end acceptance: Contrast CVar fix (item 330 / item 243 bar decode)

Goal: prove a freshly created slice's client decodes the state bar with no manual intervention,
from a tree that starts non-neutral (Config.wtf `Contrast 60`).

Slice: barfix (branch slice/barfix from bots be99815dfcd38021b247075fd1cd39a2d52ec2ef)
Created: `./stack.sh new barfix --with-client` (default 2 bots, harness on).

## Step 1 - pre-launch, NO manual edit

$ grep -n 'SET Contrast' stacks/active/barfix/client/_retail_/WTF/Config.wtf
16:SET Contrast "60"
exit=0

Confirms the fresh slice's client tree carries the non-neutral value BEFORE anything launches.

Root-repo fix under test (read, not edited): client.sh:453 `wtf_set Contrast 50`
(writes `SET Contrast "50"` into the launch's WTF/Config.wtf).

## Step 2 - launch

$ ./client.sh barfix launch --wait 300
=== Launching the game client -> 127.0.0.1 ===
=== addons: parked 165 addon(s) -> Interface/AddOns.disabled (harness=on) ===
started
=== Waiting up to 300s for the character screen ===
  logged in - the client holds a world socket (:8185), i.e. it is at the character list
  sockets: 1119 8181 8185
Wall time: 21.87 seconds

## Step 3 - after launch, the fix wrote the file (not us)

$ grep -n 'SET Contrast' stacks/active/barfix/client/_retail_/WTF/Config.wtf
170:SET Contrast "50"

Fresh launch rewrote Config.wtf (line moved 16 -> 170) with Contrast 50.

## Step 4 - enter world

$ ./client.sh barfix enter-world
=== Enter World ===
injected
  in world: Amelia is online

## Step 5 - decode the state bar (acceptance)

$ ./client.sh barfix read
  geometry : undecorated and exactly 1280x720 at 0,0 - coordinates are exact
{"version": 1, "sequence": 19, "checksum_ok": true, "field_count": 24, "fields": {"health_max": 3280, "power_max": 1605, "aura_count": 2, "bag_free": 155, "bag_items": 13, "lfg_state": 3, "lfg_role_queued": 4, "lfg_role_drawn": 2}}

$ ./client.sh barfix read
{"version": 1, "sequence": 25, "checksum_ok": true, "field_count": 24, "fields": {"health_max": 3280, "power_max": 1605, "aura_count": 2, "bag_free": 155, "bag_items": 13, "lfg_state": 3, "lfg_role_queued": 4, "lfg_role_drawn": 2}}

$ ./client.sh barfix read
{"version": 1, "sequence": 33, "checksum_ok": true, "field_count": 24, "fields": {"health_max": 3280, "power_max": 1605, "aura_count": 2, "bag_free": 155, "bag_items": 13, "lfg_state": 3, "lfg_role_queued": 4, "lfg_role_drawn": 2}}

version 1, checksum_ok true, field_count 24, real values; sequence advances 19 -> 25 -> 33 with
identical fields. NO `unknown bar version 0`.

### wait path

The step suggested `--wait-for field_count=24`, which TIMED OUT (20s). Cause (read, not edited):
client.sh:169-190 `bar_json_matches` matches only inside the JSON's `fields` dict;
`field_count` is a TOP-LEVEL key, so it can never match. Not a regression in the fix under test.
Demonstrated the wait path with a real in-`fields` key instead:

$ ./client.sh barfix read --wait-for lfg_role_drawn=2
  geometry : undecorated and exactly 1280x720 at 0,0 - coordinates are exact
{"version": 1, "sequence": 150, "checksum_ok": true, "field_count": 24, "fields": {"health_max": 3280, "power_max": 1605, "aura_count": 2, "bag_free": 155, "bag_items": 13, "lfg_state": 3, "lfg_role_queued": 4, "lfg_role_drawn": 2}}
exit=0

## Step 6 - clean capture + geometry

$ ./client.sh barfix shot --name barfix-verify
  geometry : undecorated and exactly 1280x720 at 0,0 - coordinates are exact
warning: this client was launched WITH the harness ... this shot may not be usable as evidence
/home/accoleon/wowmidnight/stacks/active/barfix/client-evidence/20261002-092852-barfix-verify.png  (1280x720 926880B)

$ file .../20261002-092852-barfix-verify.png
PNG image data, 1280 x 720, 8-bit/color RGB, non-interlaced

$ ./client.sh barfix status
  inputd   : ready  1280x720
  geometry : exact - undecorated and exactly 1280x720 at 0,0, so captures are trustworthy
  in world : Amelia/17
  sockets  : 8181 8185

geometry still `exact`: the Contrast CVar did not disturb the window.

## Verdict

PASS. A fresh slice carried Contrast 60, `./client.sh launch` wrote Contrast 50 with no manual
Config.wtf edit / `/run SetCVar`, and the client decoded the 24-field state bar (version 1,
checksum_ok true) from the first in-world paint.

Caveat (not the fix): `read --wait-for field_count=24` never matches - it only searches `fields`;
use an in-`fields` key such as `lfg_role_drawn`.

## Landing note (2026-10-08, item 373)

Raised byte-identical from the release tree's top level (`trinitycore/barfix-acceptance.md`; its slice
branch `slice/barfix` has since been pruned). The one capture it names
(`stacks/active/barfix/client-evidence/20261002-092852-barfix-verify.png`, 1280x720) was reaped with the
stack and was never committed anywhere, so its `file` line above is the record.
