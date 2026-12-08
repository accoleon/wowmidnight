#!/usr/bin/env python3
"""Decode the WowTestHarness addon dump: a JSON document held in a SavedVariables Lua string.

Two entry points share one decoder:
  loads(raw_bytes)          parse the bytes the Lua interpreter wrote (the string value, already unescaped)
  extract_json(lua_bytes)   unescape the `["json"] = "..."` literal of a SavedVariables file, no interpreter
The addon passes bytes >= 127 through unescaped, so the value can hold non-UTF-8 bytes; they decode to
U+FFFD, and control characters inside strings are accepted (strict=False).
"""
import json
import re
import sys

_SIMPLE = {ord(c): v for c, v in (("n", "\n"), ("r", "\r"), ("t", "\t"), ("a", "\a"), ("b", "\b"),
                                  ("f", "\f"), ("v", "\v"), ("\\", "\\"), ('"', '"'), ("'", "'"),
                                  ("\n", "\n"))}
_KEY = re.compile(rb'\[?\s*"?json"?\s*\]?\s*=\s*"')


def loads(raw):
    """Parse the dump's JSON from bytes, replacing undecodable bytes."""
    return json.loads(raw.decode("utf-8", errors="replace"), strict=False)


def lua_string_body(data, start):
    """Unescape a Lua 5.1 double-quoted literal whose body begins at data[start]; one pass over bytes."""
    out = bytearray()
    i, n = start, len(data)
    while i < n:
        c = data[i]
        if c == 0x22:
            return bytes(out)
        if c != 0x5C:
            out.append(c)
            i += 1
            continue
        i += 1
        if i >= n:
            break
        e = data[i]
        if 0x30 <= e <= 0x39:
            j = i
            while j < n and j < i + 3 and 0x30 <= data[j] <= 0x39:
                j += 1
            val = int(data[i:j])
            if val > 255:
                raise ValueError("decimal escape too large in the Lua string")
            out.append(val)
            i = j
        elif e in _SIMPLE:
            out += _SIMPLE[e].encode()
            i += 1
        else:
            out.append(e)
            i += 1
    raise ValueError("unterminated Lua string")


def extract_json(lua_bytes):
    """Return the unescaped bytes of the SavedVariables file's json string."""
    m = _KEY.search(lua_bytes)
    if not m:
        raise ValueError("the SavedVariables file has no json string (addon version?)")
    return lua_string_body(lua_bytes, m.end())


def emit(data, dst):
    text = json.dumps(data, indent=2)
    with open(dst, "w", encoding="utf-8") as f:
        f.write(text)
    print(text[:4000])


def main(argv):
    if len(argv) != 4 or argv[1] not in ("raw", "sv"):
        sys.exit("usage: addon_dump.py raw|sv IN OUT  (raw: the Lua-extracted JSON bytes; sv: a SavedVariables file)")
    with open(argv[2], "rb") as f:
        blob = f.read()
    try:
        data = loads(blob if argv[1] == "raw" else extract_json(blob))
    except ValueError as e:
        sys.exit("%s: %s: %s" % (argv[2], type(e).__name__, e))
    emit(data, argv[3])


if __name__ == "__main__":
    main(sys.argv)
