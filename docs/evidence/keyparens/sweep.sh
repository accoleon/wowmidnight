#!/bin/bash
# Map the compositor pointer position -> the character list row the game actually selects.
cd /home/accoleon/wowmidnight || exit 1
FIFO=stacks/active/keyparens/client-state/input.fifo
E=stacks/active/keyparens/client-evidence

rowcolors() { # $1 = png: mean RGB of each drawn row rect (x 960..1200, y centre-20..+20)
    for y in 190 290 390 480 570; do
        printf 'row y=%s ' "$y"
        magick "$1" -crop 240x40+960+$((y-20)) +repage -resize 1x1\! -format '%[fx:int(255*r)],%[fx:int(255*g)],%[fx:int(255*b)]' info:
        printf '\n'
    done
}

click() { printf 'move_abs %s %s\nframe\nbutton 272 1\nframe\nsleep 60\nbutton 272 0\nframe\n' "$1" "$2" > "$FIFO"; }

echo "=== baseline (Amelia drawn gold) ==="
rowcolors "$E/20261001-220854-cs-baseline.png"

for y in 190 290 390 480 570; do
    click 1080 "$y"
    sleep 0.8
    p=$(./client.sh keyparens shot --name "cs-row-$y" 2>/dev/null | grep -oE '/[^ ]+\.png' | head -1)
    echo "--- clicked (1080,$y) -> $p"
    rowcolors "$p"
done

echo "=== online check ==="
docker exec wow-keyparens-db mysql -uroot -ptrinitycore -N -B characters -e "SELECT guid,name,online FROM characters WHERE account=1" 2>/dev/null
