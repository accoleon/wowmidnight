#!/usr/bin/env python3
"""client.sh addon dump (no Lua interpreter): argv = SavedVariables-lua-file out-file; writes the json string, prints 4000 chars."""
import sys

import addon_dump

addon_dump.main([sys.argv[0], "sv"] + sys.argv[1:])
