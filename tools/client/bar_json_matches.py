#!/usr/bin/env python3
"""client.sh bar_json_matches(): JSON on stdin, argv = name value; exit 0 match, 1 no match, 2 unparsable/not ok."""
import json, sys
try:
    doc = json.load(sys.stdin)
except Exception:
    sys.exit(2)
if not isinstance(doc, dict) or doc.get("ok") is False:
    sys.exit(2)
v = doc.get("fields", {}).get(sys.argv[1])
if v is None:
    v = doc.get(sys.argv[1])
    if isinstance(v, (dict, list)):
        v = None
if v is None:
    sys.exit(1)
try:
    sys.exit(0 if float(v) == float(sys.argv[2]) else 1)
except (TypeError, ValueError):
    sys.exit(0 if str(v) == sys.argv[2] else 1)
