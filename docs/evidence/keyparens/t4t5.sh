#!/bin/bash
# (a) fix 2 visible: k:28 opens/closes the chat; (b) fix 1's named-keysym path through keyinject
# itself (client.sh's own name table has no `parenleft`, so `key parenleft` cannot reach it);
# (c) a negative control that proves the missing chat line in T2 means "the command ran".
cd /home/accoleon/wowmidnight || exit 1
shot() { ./client.sh keyparens shot --name "$1" 2>/dev/null | grep -oE '/[^ ]+\.png' | head -1; }
K() { ./client.sh keyparens "$@" >/dev/null 2>&1; }

echo "=== T5a: key k:28 (open chat) ==="
K key k:28; sleep 1; echo "shot: $(shot t5a-k28-open)"
echo "=== T5b: key k:28 (close chat) ==="
K key k:28; sleep 1; echo "shot: $(shot t5b-k28-close)"

echo "=== raw client.sh key parenleft (what the assignment asked for) ==="
./client.sh keyparens key parenleft; echo "rc=$?"

echo "=== T4a: chat open, then keyinject key parenleft directly ==="
K key k:28; sleep 0.6
./client.sh keyparens exec keyinject key parenleft >/dev/null 2>&1
sleep 0.6; echo "shot: $(shot t4a-parenleft-typed)"
K key k:28; sleep 1; echo "shot: $(shot t4b-parenleft-sent)"

echo "=== T4c: chat open, keyinject key underscore (shift+minus) ==="
K key k:28; sleep 0.6
./client.sh keyparens exec keyinject key underscore >/dev/null 2>&1
sleep 0.6; echo "shot: $(shot t4c-underscore-typed)"
K key k:28; sleep 1; echo "shot: $(shot t4d-underscore-sent)"

echo "=== NEGATIVE CONTROL: type '/run SetLFGRoles2' (what the OLD bug produced) ==="
./client.sh keyparens type '/run SetLFGRoles2' >/dev/null 2>&1; sleep 1
echo "shot: $(shot neg-run-broken)"
