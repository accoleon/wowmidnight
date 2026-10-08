#!/bin/bash
# Does a click at a fixed point select the row drawn at that point (so the mapping is offset),
# or does it just advance the selection by one?
cd /home/accoleon/wowmidnight || exit 1
FIFO=stacks/active/keyparens/client-state/input.fifo
E=stacks/active/keyparens/client-evidence
G=stacks/active/keyparens/work/gold.sh

click() { printf 'move_abs %s %s\nframe\nsleep 100\nbutton 272 1\nframe\nsleep 80\nbutton 272 0\nframe\n' "$1" "$2" > "$FIFO"; }
shot() { ./client.sh keyparens shot --name "$1" 2>/dev/null | grep -oE '/[^ ]+\.png' | head -1; }

echo "== ambient control (two shots, no input) =="
p1=$(shot amb-a); sleep 2; p2=$(shot amb-b)
echo "AE(amb-a,amb-b) = $(magick compare -metric AE "$p1" "$p2" null: 2>&1)"
bash "$G" "$p1"; bash "$G" "$p2"

echo "== three clicks at the SAME point (1080,390) =="
for i in 1 2 3; do
    click 1080 390
    sleep 0.8
    p=$(shot same-1080-390-$i)
    printf 'click %s at (1080,390): ' "$i"; bash "$G" "$p"
done

echo "== two clicks at (1080,290) =="
for i in 1 2; do
    click 1080 290
    sleep 0.8
    p=$(shot same-1080-290-$i)
    printf 'click %s at (1080,290): ' "$i"; bash "$G" "$p"
done
