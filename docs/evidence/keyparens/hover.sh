#!/bin/bash
# Does the game's UI hit-test react to the pointer at all on the char-select screen?
# Hover only (no button): a hit-test that sees the pointer changes the element under it.
cd /home/accoleon/wowmidnight || exit 1
FIFO=stacks/active/keyparens/client-state/input.fifo
shot() { ./client.sh keyparens shot --name "$1" 2>/dev/null | grep -oE '/[^ ]+\.png' | head -1; }
moveto() { printf 'move_abs %s %s\nframe\nsleep 120\n' "$1" "$2" > "$FIFO"; }

moveto 300 400; sleep 1.2; A=$(shot hv-null); echo "A(pointer 300,400) $A"
moveto 1080 480; sleep 1.2; B=$(shot hv-row-1080-480); echo "B $B"
moveto 642 647; sleep 1.2; C=$(shot hv-button-drawn-642-647); echo "C $C"
moveto 642 547; sleep 1.2; D=$(shot hv-button-offset-642-547); echo "D $D"
moveto 628 700; sleep 1.2; E=$(shot hv-arrow-628-700); echo "E $E"

btn="500x100+500+600"   # the drawn Enter World button, padded
row="320x80+920+440"    # the drawn Amelia row, padded
echo "--- button-rect AE vs A ---"
for p in "$B" "$C" "$D" "$E"; do
    printf '%s: ' "$(basename "$p")"
    magick compare -metric AE \( "$A" -crop "$btn" +repage \) \( "$p" -crop "$btn" +repage \) null: 2>&1; echo
done
echo "--- row-rect AE vs A ---"
for p in "$B" "$C" "$D" "$E"; do
    printf '%s: ' "$(basename "$p")"
    magick compare -metric AE \( "$A" -crop "$row" +repage \) \( "$p" -crop "$row" +repage \) null: 2>&1; echo
done
echo "--- whole frame AE vs A ---"
for p in "$B" "$C" "$D" "$E"; do
    printf '%s: ' "$(basename "$p")"
    magick compare -metric AE "$A" "$p" null: 2>&1; echo
done
