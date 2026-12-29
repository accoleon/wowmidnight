"""The Polars engine of on_polars.py reading the archive's SQLite tables themselves: no copy of the archive is written. The log and the spell names, which no
archive holds, are the same files for every engine."""
from concurrent.futures import ThreadPoolExecutor

import adbc_driver_sqlite.dbapi as adbc
import on_polars
import polars as pl
from columns import KINDS, PAYLOAD
from on_polars import col, when, zero

HITS = ("run_id", "guid", "t", "id", "spell", "amount", "absorbed", "flags", "target", "source")
EVENTS = ("run_id", "guid", "t", "id", "feature", "type", "payload")
AURAS = ("run_id", "guid", "t", "id", "spell", "what", "caster")
MIXED = ("spell", "target_guid")     # a few payloads write these numbers as text
SHAPE = pl.Struct({f: pl.String if kind == "VARCHAR" or f in MIXED else pl.Int64 for kind, fields in PAYLOAD.items() for f in fields})


class Engine(on_polars.Engine):
    """`scan`: one `pl.scan_database` a table, its columns and filters pushed into SQLite. Without it each key is a query on an ADBC connection of its own
    thread, as SQLite answers one query with one thread."""

    def __init__(self, M, w, folder, threads=None, path=None, scan=False, lap=lambda name, call: call()):
        super().__init__(M, w, folder, threads)
        self.path, self.reflection = path, M.SPELL_REFLECTION
        near = M.ORDER_SAME_MS
        keys = [([m["guid"] for m in k["members"]], k["lo"] - near, k["hi"] + near + M.VERIFY_MAX_MS) for k in w["run"]]
        tables = {"damage_done": HITS, "event_row": EVENTS, "member_aura": AURAS}
        hits, events, auras = self.scanned(tables, keys) if scan else lap("  the queries", lambda: self.queried(tables, keys, threads))
        frames = [self.as_hits(hits), self.as_events(events), self.as_auras(auras)]
        self.hits, self.events, self.auras = (f.lazy() for f in lap("  the typed columns", lambda: pl.collect_all(frames)))

    def scanned(self, tables, keys):
        uri, features = f"sqlite:///{self.path}", list(KINDS)
        guids, lo, hi = [g for k in keys for g in k[0]], min(k[1] for k in keys), max(k[2] for k in keys)
        found = {}
        for table, columns in tables.items():
            x = pl.scan_database(table, uri).filter(col("guid").is_in(guids), col("t").is_between(lo, hi))
            x = x.filter(col("feature").is_in(features)) if table == "event_row" else x.filter(col("what") == 0) if table == "member_aura" else x
            found[table] = x.select(columns)
        return found.values()

    def queried(self, tables, keys, threads):
        kinds = " or ".join(f"feature = '{f}' and type in ({', '.join(repr(t) for t in types)})" for f, types in KINDS.items())
        also = {"damage_done": "", "event_row": f" and ({kinds})", "member_aura": " and what = 0"}
        queries = [(table, f"select {', '.join(columns)} from {table} where guid in ({', '.join(map(str, guids))}) and t between {lo} and {hi}{also[table]}")
                   for table, columns in tables.items() for guids, lo, hi in keys]

        def read(query):
            with adbc.connect(f"file:{self.path}?mode=ro&immutable=1") as con:
                return pl.read_database(query[1], con)
        with ThreadPoolExecutor(threads) as pool:
            got = list(pool.map(read, queries))
        return [pl.concat([f for (t, _), f in zip(queries, got) if t == table and f.height]).lazy() for table in tables]

    def as_hits(self, x):
        with adbc.connect(f"file:{self.path}?mode=ro&immutable=1") as con:
            unit = pl.read_database("select id, guid, entry from unit", con).lazy()
        target = unit.with_columns(creature=col("id").min().over("guid")).filter(col("entry") != 0).select("creature", "entry", target="id")
        flag = lambda bit: (zero("flags") & bit) != 0  # noqa: E731
        return (x.join(target, on="target").join(unit.select(source="id", pet="entry"), on="source", how="left")
                .select("guid", "t", "id", "creature", "entry", run="run_id", spell=when(flag(4)).then(self.reflection).otherwise(zero("spell")), amount=zero("amount") + zero("absorbed"),
                        pet=zero("pet"), crit=flag(2)))

    @staticmethod
    def as_events(x):
        kinds = [f"{f}.{t}" for f, types in KINDS.items() for t in types]
        return (x.with_columns(kind_of=pl.concat_str("feature", pl.lit("."), "type")).filter(col("kind_of").is_in(kinds))
                .select("guid", "t", "id", "kind_of", col("payload").str.json_decode(SHAPE), run="run_id").unnest("payload")
                .with_columns(col(f).cast(pl.Int64, strict=False) for f in MIXED))

    @staticmethod
    def as_auras(x):
        return x.filter(col("caster").fill_null(col("guid")) == col("guid")).select("guid", "t", "id", "spell", run="run_id")
