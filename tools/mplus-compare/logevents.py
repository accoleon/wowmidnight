"""The events of a stored log, merged from its cached Warcraft Logs pages once and kept in a form that loads fast.

A page is JSON and a fight has up to fifty of them for one kind of event, many of which overlap: parsing and merging takes seconds, the merged
list loads in a tenth of one. An entry is named by the pages in their order, the size and time of each page's file and this file's own content,
so another page, a page fetched again or another way to merge makes a new entry. `marshal` belongs to one Python version, which is in the name too.
"""
import functools
import gc
import gzip
import hashlib
import json
import marshal
import os
import sys
from pathlib import Path

try:
    from compression import zstd as codec      # Python 3.14
except ImportError:
    import zlib as codec


MADE_BY = f"py{sys.version_info[0]}{sys.version_info[1]}-{codec.__name__.rpartition('.')[2]}"     # what `load` needs to be to read an entry


@functools.cache
def code_state():
    return hashlib.sha256(Path(__file__).read_bytes() + repr((MADE_BY, marshal.version)).encode()).digest()


def one_text(value):
    """The value with one string object per text, which `marshal` then writes and reads once."""
    if isinstance(value, str):
        return sys.intern(value)
    if isinstance(value, dict):
        return {sys.intern(k): one_text(v) for k, v in value.items()}
    return [one_text(v) for v in value] if isinstance(value, list) else value


def load(path):
    """What `keep` wrote at `path`; None without a readable entry."""
    try:
        data = codec.decompress(path.read_bytes())
    except Exception:       # no entry, or a damaged one: each codec has its own error
        return None
    collects = gc.isenabled()
    gc.disable()            # the collector would walk the growing list again and again
    try:
        return marshal.loads(data)
    except (ValueError, EOFError, TypeError):
        return None
    finally:
        if collects:
            gc.enable()


def keep(path, value):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(f".{os.getpid()}")
        part.write_bytes(codec.compress(marshal.dumps(value), 1))
        part.replace(path)
    except OSError:
        pass


def merge(folder, pages):
    """(the events in the order of time, each once and in its longest form; their timestamps; [(from, to)] of the unfiltered pages) of
    `pages` [(file, filtered, from, to)]."""
    got, spans = {}, []
    for name, filtered, start, end in pages:
        with gzip.open(folder / name, "rt") as f:
            d = json.load(f)["data"]["reportData"]["report"]["events"]
        if not filtered:
            spans.append((start, d.get("nextPageTimestamp") or end))
        for ev in d["data"]:
            get = ev.get
            k = (ev["timestamp"], ev["type"], get("sourceID"), get("sourceInstance"), get("targetID"), get("targetInstance"), get("abilityGameID"),
                 get("amount"), get("hitType"), get("attackerID"), get("extraAbilityGameID"), get("overheal"), get("stack"))
            if k not in got or len(ev) > len(got[k]):
                got[k] = ev
    merged = sorted(got.values(), key=lambda e: e["timestamp"])
    return merged, [e["timestamp"] for e in merged], spans


def entry(folder, pages, kept, name):
    """The file in the directory `kept` that holds `merge` of these pages: `name` and the state of what it is made from."""
    state = hashlib.sha256(code_state())
    for page in pages:
        s = os.stat(folder / page[0])
        state.update(repr((page, s.st_size, s.st_mtime_ns)).encode())
    return Path(kept) / f"events-{name}-{state.hexdigest()[:24]}"


def merged(folder, pages, path):
    """`merge` of these pages from their `entry`, made when it is missing."""
    if (out := load(path)) is None:
        events, stamps, spans = merge(folder, pages)
        out = one_text(events), stamps, spans
        keep(path, out)
    return out
