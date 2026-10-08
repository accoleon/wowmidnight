#!/bin/bash
# Print the y range (screen px) of the gold (selected) band in the character list column.
png="$1"
magick "$png" -crop 300x620+940+110 +repage -resize '1x620!' -depth 8 txt:- \
 | awk -F'[,:() ]+' '
   /^[0-9]+,/ { y=$2; r=$4; g=$5; b=$6;
     if (r>140 && g>110 && b<120 && r>b+60) { if (first=="") first=y+110; last=y+110; n++ } }
   END { if (n>0) printf "gold y %d..%d (centre %d, %d px)\n", first, last, (first+last)/2, n; else print "no gold band" }'
