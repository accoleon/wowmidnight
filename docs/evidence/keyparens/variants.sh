#!/bin/bash
cd /home/accoleon/wowmidnight || exit 1
FIFO=stacks/active/keyparens/client-state/input.fifo
shot() { ./client.sh keyparens shot --name "$1" 2>/dev/null | grep -oE '/[^ ]+\.png' | head -1; }
ae() { magick compare -metric AE "$1" "$2" null: 2>&1 | cut -d' ' -f1; }
online() { docker exec wow-keyparens-db mysql -uroot -ptrinitycore -N -B characters -e "SELECT IFNULL(MAX(online),0) FROM characters WHERE account=1" 2>/dev/null; }

s0=$(shot v0)
# double click at the drawn centre
printf 'move_abs 642 647\nframe\nsleep 150\nbutton 272 1\nframe\nsleep 40\nbutton 272 0\nframe\nsleep 40\nbutton 272 1\nframe\nsleep 40\nbutton 272 0\nframe\n' > "$FIFO"
sleep 2; s1=$(shot v1-double); echo "double-click (642,647) AE=$(ae "$s0" "$s1") online=$(online)"
# long hold
printf 'move_abs 642 647\nframe\nsleep 150\nbutton 272 1\nframe\nsleep 600\nbutton 272 0\nframe\n' > "$FIFO"
sleep 2; s2=$(shot v2-longhold); echo "long-hold 600ms (642,647) AE=$(ae "$s1" "$s2") online=$(online)"
# keyboard still alive? k:28 must open the chat box
./client.sh keyparens key k:28 >/dev/null 2>&1; sleep 1.0; s3=$(shot v3-key-chat-open)
echo "key k:28 (open chat) AE=$(ae "$s2" "$s3")  (a large AE = the edit box appeared)"
./client.sh keyparens key Escape >/dev/null 2>&1; sleep 0.8; s4=$(shot v4-esc)
echo "key Escape (close)   AE=$(ae "$s3" "$s4")"
