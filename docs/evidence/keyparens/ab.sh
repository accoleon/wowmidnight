#!/bin/bash
# Separate the variants that can each enter the world, at the DRAWN centre of the button.
cd /home/accoleon/wowmidnight || exit 1
FIFO=stacks/active/keyparens/client-state/input.fifo
shot() { ./client.sh keyparens shot --name "$1" 2>/dev/null | grep -oE '/[^ ]+\.png' | head -1; }
online() { docker exec wow-keyparens-db mysql -uroot -ptrinitycore -N -B characters -e "SELECT IFNULL(MAX(online),0) FROM characters WHERE account=1" 2>/dev/null; }

echo "leaving the world (/camp)..."
./client.sh keyparens type '/camp' >/dev/null 2>&1
for i in $(seq 1 12); do sleep 3; o=$(online); echo "  t=$((i*3))s online=$o"; [ "$o" = "0" ] && break; done
[ "$(online)" != "0" ] && { echo "still in world - aborting"; exit 1; }
sleep 3; echo "shot: $(shot ab-charselect)"

t() { # t <label> <printf sequence>
    printf '%b' "$2" > "$FIFO"; sleep 7
    echo "$1 -> online=$(online)  shot=$(shot "ab-$1")"
}
echo "=== A: the shipped click's timing (press 60ms) ==="
t shipped-60ms 'move_abs 642 647\nframe\nbutton 272 1\nframe\nsleep 60\nbutton 272 0\nframe\n'
[ "$(online)" = "1" ] && exit 0
echo "=== B: double click (two 40ms presses, 40ms apart) ==="
t double 'move_abs 642 647\nframe\nbutton 272 1\nframe\nsleep 40\nbutton 272 0\nframe\nsleep 40\nbutton 272 1\nframe\nsleep 40\nbutton 272 0\nframe\n'
[ "$(online)" = "1" ] && exit 0
echo "=== C: single press held 600ms ==="
t hold600 'move_abs 642 647\nframe\nsleep 150\nbutton 272 1\nframe\nsleep 600\nbutton 272 0\nframe\n'
echo "final online=$(online)"
