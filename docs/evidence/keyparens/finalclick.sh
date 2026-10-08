#!/bin/bash
# The shipped `click` verb, exactly as the session that DID change the selection used it.
cd /home/accoleon/wowmidnight || exit 1
shot() { ./client.sh keyparens shot --name "$1" 2>/dev/null | grep -oE '/[^ ]+\.png' | head -1; }
ae() { magick compare -metric AE "$1" "$2" null: 2>&1 | cut -d' ' -f1; }
online() { docker exec wow-keyparens-db mysql -uroot -ptrinitycore -N -B characters -e "SELECT IFNULL(MAX(online),0) FROM characters WHERE account=1" 2>/dev/null; }

s0=$(shot fc0); sleep 3; s1=$(shot fc1)
echo "control (3s, no input)              AE=$(ae "$s0" "$s1")"
./client.sh keyparens click 1080 480 >/dev/null 2>&1; sleep 1.2; s2=$(shot fc2)
echo "client.sh click 1080 480            AE=$(ae "$s1" "$s2")  online=$(online)"
./client.sh keyparens click 1080 480 >/dev/null 2>&1; sleep 1.2; s3=$(shot fc3)
echo "client.sh click 1080 480 (again)    AE=$(ae "$s2" "$s3")  online=$(online)"
./client.sh keyparens click 1080 290 >/dev/null 2>&1; sleep 1.2; s4=$(shot fc4)
echo "client.sh click 1080 290            AE=$(ae "$s3" "$s4")  online=$(online)"
./client.sh keyparens click 640 650 >/dev/null 2>&1; sleep 1.5; s5=$(shot fc5)
echo "client.sh click 640 650 (EnterWorld) AE=$(ae "$s4" "$s5") online=$(online)"
./client.sh keyparens click 640 650 >/dev/null 2>&1; sleep 3; echo "after 2nd EnterWorld click: online=$(online)"
