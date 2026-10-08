#!/bin/bash
cd /home/accoleon/wowmidnight/stacks/active/keyparens || exit 1
E=client-evidence
set -- "$E/20261001-220854-cs-baseline.png" "base" \
       "$E/20261001-221028-cs-row-190.png" "y190" \
       "$E/20261001-221029-cs-row-290.png" "y290" \
       "$E/20261001-221030-cs-row-390.png" "y390" \
       "$E/20261001-221032-cs-row-480.png" "y480" \
       "$E/20261001-221033-cs-row-570.png" "y570"
args=()
while [ $# -gt 0 ]; do
    png="$1"; label="$2"; shift 2
    magick "$png" -crop 400x620+880+110 +repage -resize 200x work/_crop-$label.png
    magick work/_crop-$label.png -background black -fill yellow -pointsize 16 label:"$label" -gravity center -append work/_lab-$label.png
    args+=(work/_lab-$label.png)
done
magick "${args[@]}" +append -quality 85 work/rows-montage.jpg
identify work/rows-montage.jpg
