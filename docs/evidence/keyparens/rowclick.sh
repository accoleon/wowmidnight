#!/bin/bash
# Is the list-row click real (a hit-test) or client drift? Control = two shots with no input.
cd /home/accoleon/wowmidnight || exit 1
FIFO=stacks/active/keyparens/client-state/input.fifo
shot() { ./client.sh keyparens shot --name "$1" 2>/dev/null | grep -oE '/[^ ]+\.png' | head -1; }
click() { printf 'move_abs %s %s\nframe\nsleep 120\nbutton 272 1\nframe\nsleep 80\nbutton 272 0\nframe\n' "$1" "$2" > "$FIFO"; }
ae() { magick compare -metric AE "$1" "$2" null: 2>&1 | cut -d' ' -f1; }

s0=$(shot rc0); sleep 5; s1=$(shot rc1)
echo "control (5s, no input)          AE=$(ae "$s0" "$s1")"
click 1080 480; sleep 1.0; s2=$(shot rc2); echo "click (1080,480) #1             AE=$(ae "$s1" "$s2")"
click 1080 480; sleep 1.0; s3=$(shot rc3); echo "click (1080,480) #2 (same point) AE=$(ae "$s2" "$s3")"
click 1080 290; sleep 1.0; s4=$(shot rc4); echo "click (1080,290) #1             AE=$(ae "$s3" "$s4")"
click 1080 290; sleep 1.0; s5=$(shot rc5); echo "click (1080,290) #2 (same point) AE=$(ae "$s4" "$s5")"
click 1080 390; sleep 1.0; s6=$(shot rc6); echo "click (1080,390) #1             AE=$(ae "$s5" "$s6")"
