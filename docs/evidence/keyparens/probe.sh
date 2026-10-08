#!/bin/bash
# Find the compositor-space point whose click actually lands on the drawn Enter World button.
# Oracle: characters.online for the client's account (entering the world is the only thing that sets it).
cd /home/accoleon/wowmidnight || exit 1
FIFO=stacks/active/keyparens/client-state/input.fifo
E=stacks/active/keyparens/client-evidence

online() { docker exec wow-keyparens-db mysql -uroot -ptrinitycore -N -B characters -e "SELECT IFNULL(MAX(online),0) FROM characters WHERE account=1" 2>/dev/null; }

shot() { ./client.sh keyparens shot --name "$1" 2>/dev/null | grep -oE '/[^ ]+\.png' | head -1; }

click() { printf 'move_abs %s %s\nframe\nsleep 100\nbutton 272 1\nframe\nsleep 80\nbutton 272 0\nframe\n' "$1" "$2" > "$FIFO"; }

# hover-only control at the predicted point (no button): does the drawn button react to a hit-test at all?
printf 'move_abs 642 550\nframe\n' > "$FIFO"; sleep 1
echo "hover at (642,550) -> $(shot cs-hover-642-550)"

for y in 552 545 560 535 570; do
  for x in 642 560 720 500 780 460 820 420; do
    click "$x" "$y"
    sleep 0.5
    o=$(online)
    echo "click ($x,$y) -> online=$o"
    if [ "$o" = "1" ]; then
      echo "ENTERED with click ($x,$y)"
      sleep 3
      echo "shot: $(shot probe-entered-x$x-y$y)"
      exit 0
    fi
  done
done
echo "no click entered the world"
