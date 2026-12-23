#!/usr/bin/env python3
"""Fake `observe TARGET db SQL`, copied beside the sqlite files it serves: prints what `mysql --batch` prints,
nothing at all for no rows. A file `broken` beside it names a table whose query fails."""
import sqlite3
import sys
from pathlib import Path


class BitOr:
    def __init__(self):
        self.value = 0

    def step(self, v):
        self.value |= int(v or 0)

    def finalize(self):
        return self.value


_target, verb, sql = sys.argv[1:]
here = Path(__file__).resolve().parent
broken = (here / "broken").read_text() if (here / "broken").exists() else ""
if verb != "db" or not sql.startswith("SELECT ") or (broken and broken in sql):
    sys.exit("ERROR 1146 (42S02): no such table %s" % broken)
con = sqlite3.connect(":memory:")
for db in ("world", "characters", "hotfixes"):
    con.execute("ATTACH ? AS " + db, (str(here / (db + ".db")),))
con.create_aggregate("BIT_OR", 1, BitOr)
cur = con.execute(sql)
rows = cur.fetchall()


def cell(v):
    if v is None:
        return "NULL"
    return str(v).replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n")


if rows:
    print("\t".join(c[0] for c in cur.description))
for r in rows:
    print("\t".join(map(cell, r)))
