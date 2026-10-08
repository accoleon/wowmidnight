#!/bin/bash
# Where does the CLIENT draw its own cursor for a given move_abs? (grim does not request the
# overlay cursor, so the sprite in the frame is the client's.) Diff two frames where only the
# pointer moved and report the two sprite blobs.
cd /home/accoleon/wowmidnight || exit 1
FIFO=stacks/active/keyparens/client-state/input.fifo
W=/home/accoleon/wowmidnight/stacks/active/keyparens/work
shot() { ./client.sh keyparens shot --name "$1" 2>/dev/null | grep -oE '/[^ ]+\.png' | head -1; }
moveto() { printf 'move_abs %s %s\nframe\nsleep 200\n' "$1" "$2" > "$FIFO"; sleep 0.8; }

moveto 300 300;  A=$(shot cur-300-300)
moveto 1000 100; B=$(shot cur-1000-100)
moveto 200 600;  C=$(shot cur-200-600)

blobs() { # blobs <pngA> <pngB> <label>
    echo "--- $3 ---"
    magick "$1" "$2" -compose difference -composite -colorspace Gray -threshold 8% \
        -define connected-components:verbose=true -connected-components 4 null: 2>&1 \
      | awk '/^[ ]+[0-9]+:/ { print "   " $0 }'
}
blobs "$A" "$B" "A(300,300) -> B(1000,100): commanded delta (+700,-200)"
blobs "$B" "$C" "B(1000,100) -> C(200,600): commanded delta (-800,+500)"
