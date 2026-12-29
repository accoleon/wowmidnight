"""The kept events of a stored log (logevents.py) as Arrow files, which Polars scans lazily: a plan reads the columns and rows it needs, no event becomes a Python object.
Beside them the spans of time an entry's pages cover."""
import hashlib
import itertools
import json
import os

import polars as pl


class Events:
    """Events that are loaded when they are first looked at: whether the pages cover a window is told without them."""

    def __init__(self, load):
        self._load, self._rows = load, None

    @property
    def rows(self):
        if self._rows is None:
            self._rows = self._load()
        return self._rows

    def __iter__(self):
        return iter(self.rows)

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        return self.rows[i]

    def __add__(self, other):
        return [*self, *other]

    def __radd__(self, other):
        return [*other, *self]


def beside(path, suffix, write):
    """The file of an entry's `suffix`, written by `write(part)` when it is missing."""
    out = path.with_name(path.name + suffix)
    if not out.is_file():
        out.parent.mkdir(parents=True, exist_ok=True)
        part = out.with_name(f"{out.name}.{os.getpid()}")
        write(part)
        part.replace(out)
    return out


def spans_of(path, merged_):
    """[(from, to)] of the unfiltered pages of an entry; `merged_()` gives `merge` of them."""
    return json.loads(beside(path, ".spans", lambda part: part.write_text(json.dumps(merged_()[2]))).read_text())


def table(path, columns, merged_):
    """The Arrow file of an entry with `id`, an event's place, and `columns` {name: (the event's key, its Polars type)}, for a lazy scan."""
    def write(part):
        events = merged_()[0]
        pl.DataFrame({"id": range(len(events)), **{name: [e.get(key) for e in events] for name, (key, _) in columns.items()}},
                     schema={"id": pl.Int64, **{name: kind for name, (_, kind) in columns.items()}}, strict=False).write_ipc(part, compression="zstd")
    return beside(path, f"-{hashlib.sha256(repr(columns).encode()).hexdigest()[:8]}.arrow", write)


def positions(path, read):
    """The Arrow file beside `path` of the samples `read()` gives, {actor's key: [[t, x, y, facing, health, most health]]}."""
    shape = dict(t=pl.Float64, x=pl.Float64, y=pl.Float64, facing=pl.Float64, hp=pl.Int64, max_hp=pl.Int64)

    def write(part):
        found = read()
        columns = list(zip(*itertools.chain.from_iterable(found.values()))) or [()] * len(shape)
        keys = list(itertools.chain.from_iterable(map(itertools.repeat, found, map(len, found.values()))))
        pl.DataFrame([pl.Series("key", keys, pl.String), *(pl.Series(name, values, kind, strict=False) for (name, kind), values in zip(shape.items(), columns)),
                      pl.Series("n", range(len(keys)), pl.Int64)]).write_ipc(part, compression="zstd")
    return beside(path, ".arrow", write)
