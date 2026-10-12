#!/usr/bin/env python3
"""client.sh addon dump: argv = raw-json-file out-file; writes indented JSON to out, prints the first 4000 chars."""
import json,sys; d=json.load(open(sys.argv[1])); json.dump(d, open(sys.argv[2],"w"), indent=2); print(json.dumps(d, indent=2)[:4000])
