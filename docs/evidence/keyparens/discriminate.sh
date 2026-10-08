#!/bin/bash
# Do glue-screen clicks act at the DRAWN position (1:1) or ~100 px off?
# Oracle: the character selection changes -> the 3D model swaps -> ~19% of the frame changes;
# no change -> ~2% (animated background). The arrows at drawn (621,701)/(656,701) cycle the
# selection by -1/+1, the Enter World button enters the world.
cd /home/accoleon/wowmidnight || exit 1
FIFO=stacks/active/keyparens/client-state/input.fifo
shot() { ./client.sh keyparens shot --name "$1" 2>/dev/null | grep -oE '/[^ ]+\.png' | head -1; }
click() { printf 'move_abs %s %s\nframe\nsleep 120\nbutton 272 1\nframe\nsleep 80\nbutton 272 0\nframe\n' "$1" "$2" > "$FIFO"; }
online() { docker exec wow-keyparens-db mysql -uroot -ptrinitycore -N -B characters -e "SELECT IFNULL(MAX(online),0) FROM characters WHERE account=1" 2>/dev/null; }
prev=""; label=""

step() { # step <x> <y> <name>
    click "$1" "$2"; sleep 1.0
    local p; p=$(shot "$3")
    if [ -n "$prev" ]; then
        printf 'click (%s,%s) %-24s AE=%s  online=%s\n' "$1" "$2" "$3" "$(magick compare -metric AE "$prev" "$p" null: 2>&1 | cut -d' ' -f1)" "$(online)"
    fi
    prev="$p"; label="$3"
}

click 300 400; sleep 0.8; prev=$(shot base-pointer-300-400); echo "baseline $prev"
step 656 701 click-arrow-right-drawn
step 656 601 click-arrow-right-minus100
step 621 701 click-arrow-left-drawn
step 621 601 click-arrow-left-minus100
step 642 647 click-enterworld-drawn-centre
step 642 547 click-enterworld-minus100
echo "final online=$(online)"
