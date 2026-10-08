#!/bin/bash
# Step 2/3: the type path (parens), the named-keysym path, and the k:<evdev> form.
cd /home/accoleon/wowmidnight || exit 1
FIFO=stacks/active/keyparens/client-state/input.fifo
E=stacks/active/keyparens/client-evidence

shot() { ./client.sh keyparens shot --name "$1" 2>/dev/null | grep -oE '/[^ ]+\.png' | head -1; }
moveto() { printf 'move_abs %s %s\nframe\n' "$1" "$2" > "$FIFO"; }
type_() { ./client.sh keyparens type "$1" >/dev/null 2>&1; }

echo "=== T1: type 'aaa(bbb)ccc' ==="
type_ 'aaa(bbb)ccc'; sleep 1; echo "shot: $(shot t1-parens)"

echo "=== T2: type '/run SetLFGRoles(2)' ==="
type_ '/run SetLFGRoles(2)'; sleep 1; echo "shot: $(shot t2-run-setlfgroles)"

echo "=== T2b: type '/run print(\"PAREN(OK) shift(_) quote(\\\")\")' ==="
type_ '/run print("PAREN(OK) underscore=A_B quote=D\"E")'; sleep 1; echo "shot: $(shot t2b-run-print)"

echo "=== T3: type 'A_B\"C' ==="
type_ 'A_B"C'; sleep 1; echo "shot: $(shot t3-shift)"

echo "=== T4: key Return (open chat), key parenleft, shot, key Return (send) ==="
./client.sh keyparens key Return  >/dev/null 2>&1
./client.sh keyparens key parenleft >/dev/null 2>&1
sleep 0.5; echo "shot: $(shot t4-parenleft-open)"
./client.sh keyparens key Return >/dev/null 2>&1
sleep 1; echo "shot: $(shot t4-parenleft-sent)"

echo "=== T5 (fix 2): client.sh key k:28 must be accepted (28 = Return) ==="
./client.sh keyparens key k:28; echo "rc=$?"
./client.sh keyparens key k:28; echo "rc=$?"
sleep 1; echo "shot: $(shot t5-k28)"

echo "=== P: cursor mapping probe ==="
moveto 400 300; sleep 0.5
type_ '/run print(GetCursorPosition())'; sleep 1; echo "shot: $(shot p-cursor-400-300)"
moveto 1000 600; sleep 0.5
type_ '/run print(GetCursorPosition())'; sleep 1; echo "shot: $(shot p-cursor-1000-600)"
type_ '/run print(GetScreenWidth(),GetScreenHeight(),UIParent:GetEffectiveScale())'; sleep 1
echo "shot: $(shot p-screen)"
