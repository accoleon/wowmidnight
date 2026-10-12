#!/usr/bin/env python3
"""client.sh ops_json(): argv = ROOT then the CLIENT_OPS rows; prints the ops + DSL schema as JSON."""
import json, subprocess, sys

root, rows = sys.argv[1], sys.argv[2:]
ops = []
for row in rows:
    parts = (row.split("|", 2) + ["", ""])[:3]
    ops.append({"op": parts[0], "args": parts[1], "summary": parts[2]})

dsl = None
try:
    run = subprocess.run(
        [sys.executable, f"{root}/tools/client-testing/client-actions.py", "--schema"],
        capture_output=True, text=True, check=True)
    dsl = json.loads(run.stdout)
except Exception as exc:                                  # a consumer must still get the ops
    dsl = {"error": f"{type(exc).__name__}: {exc}"}

dsl.pop("program", None)
print(json.dumps({"program": "client.sh", "ops": ops, "dsl": dsl}, indent=2))
