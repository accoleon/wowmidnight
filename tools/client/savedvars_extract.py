#!/usr/bin/env python3
"""client.sh addon dump: argv = SavedVariables-lua-file out-file; extracts the json string, writes it, prints 4000 chars."""
import json, re, sys
src, dst = sys.argv[1], sys.argv[2]
text = open(src, encoding='utf-8', errors='replace').read()
# The client's serializer writes `["json"] = "…",` (trailing comma) and may escape as \[...\].
m = re.search(r'\["json"\]\s*=\s*"(.*?)",?\r?\n\}', text, re.S) or \
    re.search(r'json\s*=\s*"(.*?)",?\r?\n\}', text, re.S)
if not m:
    sys.exit('the SavedVariables file has no json string (addon version?): ' + src)
raw = m.group(1)
raw = raw.replace('\\n', '\n').replace('\\r', '\r').replace('\\t', '\t').replace('\\"', '"').replace('\\\\', '\\')
data = json.loads(raw)
open(dst, 'w', encoding='utf-8').write(json.dumps(data, indent=2, sort_keys=False))
print(json.dumps(data, indent=2)[:4000])
