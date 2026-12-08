#!/usr/bin/env python3
"""client.sh addon dump: argv = raw-json-file out-file; writes indented JSON to out, prints the first 4000 chars."""
import sys

import addon_dump

addon_dump.main([sys.argv[0], "raw"] + sys.argv[1:])
