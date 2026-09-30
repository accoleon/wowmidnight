#!/usr/bin/env bash
# item-88 probe, headless, hardened: queue for "Random Classic Dungeon" in a chosen role, prove the
# join reached the server, catch the ready popup, and report what the server sent vs what the client
# drew.  Guards learned the hard way: the finder may already be open (Toggle would close it), the log
# rotates when the worldserver restarts (so "no proposal" can be an artefact), the SavedVariables dump
# is stale unless the file's mtime moved, and `grep -c || echo 0` yields "0\n0".
#
#   lfg_role_test3.sh <slice> <label> [healer|tank|dps]
set -uo pipefail
cd /home/accoleon/wowmidnight
S="${1:?slice}"; L="${2:-probe}"; ROLE="${3:-healer}"
C="wow-$S-client"; LOG="stacks/active/$S/logs/worldserver/Server.log"; EV="stacks/active/$S/client-evidence"
case "$ROLE" in tank) RL="false,true,false,false";; dps) RL="false,false,false,true";; *) RL="false,false,true,false";; esac
x() { docker exec -i "$C" bash -lc "export DISPLAY=:99; $*"; }
count() { grep -ac "$1" "$LOG" 2>/dev/null | head -1; }
shot() { x "import -window root /tmp/$1.png" && docker cp "$C:/tmp/$1.png" "$EV/$1.png" >/dev/null; }

echo "== 1. leave any queue, then set role: $ROLE =="
x 'xdotool mousemove --sync 250 345; sleep 0.3; xdotool click 1; sleep 1.5'          # Leave Queue (harmless if not queued)
./client.sh "$S" type "/run SetLFGRoles($RL) local l,t,h,d=GetLFGRoles() print(\"ROLES tank=\"..tostring(t)..\" healer=\"..tostring(h)..\" damage=\"..tostring(d))" >/dev/null
sleep 1

echo "== 2. finder: open if closed, pick Random Classic Dungeon, Find Group =="
./client.sh "$S" type '/run if not LFDParentFrame:IsShown() then ToggleLFDParentFrame() end' >/dev/null
sleep 2
x 'xdotool mousemove --sync 270 162; sleep 0.3; xdotool click 1; sleep 1.2'          # Type dropdown
x 'xdotool mousemove --sync 280 395; sleep 0.3; xdotool click 1; sleep 1.2'          # Random Classic Dungeon (last row)
join_before=$(count 'CMSG_DF_JOIN')
x 'xdotool mousemove --sync 250 327; sleep 0.3; xdotool click 1'                     # Find Group
for i in $(seq 1 20); do
    [ "$(count 'CMSG_DF_JOIN')" -gt "${join_before:-0}" ] && { echo "  join reached the server after ${i}s"; break; }
    sleep 1
done
[ "$(count 'CMSG_DF_JOIN')" -gt "${join_before:-0}" ] || { echo "  JOIN DID NOT REACH THE SERVER (check the pool selection)"; }

echo "== 3. waiting for the proposal (up to 90 s) =="
prop_before=$(count 'PROPOSAL_UPDATE\[Amelia\]')
for i in $(seq 1 90); do
    [ "$(count 'PROPOSAL_UPDATE\[Amelia\]')" -gt "${prop_before:-0}" ] && { echo "  proposal after ${i}s"; break; }
    sleep 1
done
sleep 1
shot "044-popup-$L"
echo "== 4. what the client has right now =="
./client.sh "$S" type '/run local r=GetLFGProposal() local f=_G["LFGDungeonReadyDialogRoleLabel"] print("MYROLE="..tostring(r).." DRAWN="..tostring(f and f:GetText()))' >/dev/null
sleep 2
x 'import -window root -crop 700x150+0+570 +repage /tmp/p.png' && docker cp "$C:/tmp/p.png" "$EV/045-print-$L.png" >/dev/null
echo "== 5. what the server sent (this proposal's members) =="
grep -a 'PROPOSAL_UPDATE\[Amelia\]' "$LOG" | tail -5 | cut -c1-175
echo "== artefacts: $EV/044-popup-$L.png , $EV/045-print-$L.png =="
