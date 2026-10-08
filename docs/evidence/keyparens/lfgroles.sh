#!/bin/bash
# T2, made observable: does `type '/run SetLFGRoles(2)'` actually reach Lua *with its parens*?
# The chat line alone cannot tell (a bare global name is a valid no-op both ways), so read back
# the role state itself.
cd /home/accoleon/wowmidnight || exit 1
shot() { ./client.sh keyparens shot --name "$1" 2>/dev/null | grep -oE '/[^ ]+\.png' | head -1; }
t() { ./client.sh keyparens type "$1" >/dev/null 2>&1; sleep 0.8; }

t '/run local f=GetLFGRoles if f then print("A",f()) else print("A","no-GetLFGRoles") end'
echo "shot A: $(shot roles-A-before)"
t '/run SetLFGRoles(2)'
t '/run local f=GetLFGRoles if f then print("B",f()) else print("B","no-GetLFGRoles") end'
echo "shot B: $(shot roles-B-after-parens)"
t '/run SetLFGRoles2'
t '/run local f=GetLFGRoles if f then print("C",f()) else print("C","no-GetLFGRoles") end'
echo "shot C: $(shot roles-C-after-brokenform)"
