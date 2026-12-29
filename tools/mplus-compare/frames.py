"""The archive and the log as Polars frames, each read once a process: the archive over ADBC with a query a party on a connection of its own thread, as
SQLite answers one query with one thread; the log from its merged events. Every calculation is made on these frames.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import functools
import inspect
import itertools
import math
import threading
from concurrent.futures import ThreadPoolExecutor

import adbc_driver_sqlite.dbapi as adbc
import polars as pl
from polars import col, lit, when
from polars.io.plugins import register_io_source

MC = None
READERS = 8          # threads that read archives: more of them wait for each other in the memory they map
BATCH = 50_000       # rows a source hands on at once: a batch is decoded and filtered by one thread
# the payload fields the analyses read, by type; some payloads write the numbers of MIXED as text
NUMBERS = ("spell", "read_ms", "cast_id", "cast", "target_guid", "cast_result", "item", "target_entry")
TEXTS = ("why", "what", "result", "kind", "cover", "state", "target")
MIXED = ("spell", "target_guid")
KINDS = {"rotation": ("cast_verified", "cast_unverified", "cast", "interrupt", "lust_order", "blow_heal", "defensive_order", "dispel_cast", "external_cast",
                      "stop_cast", "after_tank_cast"),
         "controller": ("order",), "heal": ("cast",), "cooldown": ("cast",), "trinket": ("used",), "consumable": ("used",),
         "encounter": ("move_ability",), "pull": ("chain",)}
SHAPE = pl.Struct({**{f: pl.String if f in MIXED else pl.Int64 for f in NUMBERS}, **{f: pl.String for f in TEXTS}})
BLOW = pl.Struct(dict(spell=pl.Int64, amount=pl.Int64, absorbed=pl.Int64, source_entry=pl.Int64, target_guid=pl.String, target_entry=pl.Int64, reflected=pl.Boolean, crit=pl.Boolean, killed=pl.Boolean))
HITS = dict(party=pl.Int64, guid=pl.Int64, t=pl.Int64, id=pl.Int64, spell=pl.Int64, amount=pl.Int64, pet=pl.Int64, crit=pl.Boolean, creature=pl.Int64, entry=pl.Int64,
            own_spell=pl.Int64, reflected=pl.Boolean, by_pet=pl.Boolean, dealt=pl.Int64, killed=pl.Boolean, target=pl.String)
EVENTS = dict(party=pl.Int64, guid=pl.Int64, t=pl.Int64, id=pl.Int64, kind_of=pl.String, **{f: pl.Int64 for f in NUMBERS}, **{f: pl.String for f in TEXTS})
LOG = dict(ts="timestamp", type="type", source="sourceID", source_instance="sourceInstance", target="targetID", target_instance="targetInstance", ability="abilityGameID",
           amount="amount", absorbed="absorbed", hit_type="hitType", overkill="overkill", unmitigated="unmitigatedAmount", blocked="blocked", resource_actor="resourceActor",
           hp="hitPoints", max_hp="maxHitPoints", tick="tick", stack="stack")


def shared(x):
    """A step of a plan that several of its branches start from, computed once. Polars merges only the branches that stay equal after it has pushed each one's
    columns and filters down, so without this every branch reads the archive and computes the step for itself."""
    return x.cache()


def zero(name):
    return col(name).fill_null(0)


def seconds(ms):
    """Milliseconds as the float a Python division gives. Polars divides by a constant as a product with its inverse, which misses the last bit."""
    return ms / (ms * 0 + 1000)


def distances(frame, dx, dy, name):
    """`frame` with `name`, the length of (dx, dy) as `math.dist` gives it to the last bit: CPython's norm, scaled by a power of two and summed in
    double-length arithmetic. Null where a difference is."""
    x, y, top, scale, h = (col(f"_{n}") for n in ("x", "y", "top", "scale", "h"))

    def square(v):      # v * v as (the rounded product, what rounding lost)
        big = v * 134217729.0
        high = big - (big - v)
        low, hi = v - high, v * v
        return hi, high * high - hi + 2.0 * high * low + low * low

    def add(total, lost, part):     # total + part, and `lost` with what rounding lost
        out = total + part
        return out, lost + (total - out + part)
    (xx, xlost), (yy, ylost) = square(col("_a")), square(col("_b"))
    first, lost = add(lit(1.0), lit(0.0), xx)
    total, lost = add(first, lost, yy)
    hh, hlost = square(h)
    last, rest = add(col("_total"), col("_lost"), -hh)
    return (frame.with_columns(_x=dx.abs(), _y=dy.abs()).with_columns(_top=pl.max_horizontal(x, y))
            .with_columns(_exp=when(top > 0).then(top.log(2).floor() + 1).otherwise(0.0))
            .with_columns(_scale=lit(2.0).pow(-col("_exp")))
            .with_columns(_scale=when(top * scale >= 1).then(scale * 0.5).when((top > 0) & (top * scale < 0.5)).then(scale * 2.0).otherwise(scale))
            .with_columns(_a=x * scale, _b=y * scale)
            .with_columns(_total=total, _lost=lost, _parts=xlost + ylost)
            .with_columns(_h=(col("_total") - 1.0 + (col("_parts") + col("_lost"))).sqrt())
            .with_columns(_last=last, _rest=rest, _parts=col("_parts") - hlost)
            .with_columns((when(x.is_null() | y.is_null()).then(None).when(top == 0).then(0.0)
                           .otherwise((h + (col("_last") - 1.0 + (col("_parts") + col("_rest"))) / (2.0 * h)) / scale)).alias(name))
            .drop("_x", "_y", "_top", "_exp", "_scale", "_a", "_b", "_total", "_lost", "_parts", "_h", "_last", "_rest"))


# Polars' own merging of equal parts is off: it takes shared steps that differ in a filter alone for one. What is shared says so (`shared`).
PLAN = pl.QueryOptFlags(comm_subplan_elim=False)


def results(plan):
    """{name: DataFrame} of {name: LazyFrame}: the one place a plan is collected, all its frames together, so that what they share is read and computed once."""
    return dict(zip(plan, pl.collect_all(list(plan.values()), engine="streaming", optimizations=PLAN))) if plan else {}


def attempted(makes):
    """What the functions `makes` return, the MC.Fail one raises in its place. One may return, or be, a generator, which yields a plan, is sent its results, may
    yield another and returns its value: the plans of all of them are collected together."""
    out, waiting = [], []

    def step(i, call):
        try:
            out[i] = call()
        except StopIteration as end:
            out[i] = end.value
        except MC.Fail as e:
            out[i] = e
        else:
            return True
        return False

    for i, make in enumerate(makes):
        out.append(None)
        if inspect.isgenerator(make) or step(i, make) and inspect.isgenerator(out[i]):
            waiting.append((i, make if inspect.isgenerator(make) else out[i], None))
    while waiting:
        running = [(i, made, out[i]) for i, made, got in waiting if step(i, lambda: made.send(got))]       # noqa: B023  (called at once)
        got = results({(i, name): frame for i, _, plan in running for name, frame in plan.items()})
        waiting = [(i, made, {name: got[i, name] for name in plan}) for i, made, plan in running]
    return out


def finished(*makes):
    """`attempted` of these functions; it raises the first failure."""
    out = attempted(makes)
    if failed := next((x for x in out if isinstance(x, MC.Fail)), None):
        raise failed
    return out


def deferred(frame, function, schema=None):
    """`function(DataFrame) -> DataFrame` as a step of a plan, for a rule each row of which depends on the row kept before it, or for what only Python knows. `schema`:
    that of its result, None where it is its input's."""
    return frame.map_batches(function, schema=schema, predicate_pushdown=False, projection_pushdown=False, slice_pushdown=False)


# ---------------------------------------------------------------- the archive

MAPPED = 1 << 40     # as much of an archive as SQLite can map
WAIT_MS = 5000       # as long as Python's own sqlite3 waits for a locked database


_OPEN = threading.local()       # .found: {path: connection} of a reading thread


def query(path, sql, live=False):
    """`live`: a database the server still writes. A finished one is mapped into memory: a read of a page is then no system call."""
    if live:
        with adbc.connect(f"file:{path}?mode=ro") as con:
            fetched(con, f"pragma busy_timeout={WAIT_MS}")      # the server, or another reader, can hold the file for a moment
            return fetched(con, sql)
    found = _OPEN.__dict__.setdefault("found", {})
    if path not in found:
        found[path] = adbc.connect(f"file:{path}?mode=ro&immutable=1")
        with found[path].cursor() as mapped:
            mapped.execute(f"pragma mmap_size={MAPPED}")
            mapped.fetchall()
    return fetched(found[path], sql)


def fetched(con, sql):
    """What `pl.read_database` gives, without its look for SQLAlchemy at each call: a failed import, which the reading threads would wait for in turn."""
    with con.cursor() as cur:
        cur.execute(sql)
        return pl.DataFrame(cur.fetch_arrow())


@functools.cache
def readers():
    """The threads that read archives, the same for every source of a plan: a pool a source would be hundreds of them."""
    return ThreadPoolExecutor(READERS)


_KEPT, _LOCK = {}, threading.Lock()       # (archive, SQL) -> the Future of its frame


def answer(db, sql, keep):
    """The Future of a query's frame; `keep`: the same for every plan of the process that asks it of a finished archive."""
    live = getattr(db, "live", False)
    if live or not keep:
        return readers().submit(query, db.path, sql, live)
    with _LOCK:
        if (str(db.path), sql) not in _KEPT:
            _KEPT[str(db.path), sql] = readers().submit(query, db.path, sql)
        return _KEPT[str(db.path), sql]


def shaped(x, want, fixed, span):
    """The columns `want` {name: type} of a query's frame, one value for all rows from `fixed`, with `span` only the rows of that time. Made of its columns: a `select` for each of a
    thousand small frames would wake every thread of Polars a thousand times."""
    if span:
        t = x.get_column("t")
        if t.is_sorted():       # a member's rows come in the order of the index
            a = t.search_sorted(math.floor(span[0]), "left")
            x = x.slice(a, t.search_sorted(math.ceil(span[1]), "right") - a)
        else:
            x = x.filter(t.is_between(math.floor(span[0]), math.ceil(span[1])))
    return pl.DataFrame([pl.Series(c, [fixed[c]], kind).new_from_index(0, x.height) if c in fixed else x.get_column(c).cast(kind) for c, kind in want.items()])


def handed(parts, shape, predicate, n_rows):
    """The frames `parts` as a source of Polars hands them on: about BATCH rows at once, filtered, at most `n_rows` in all."""
    left, held, size = math.inf if n_rows is None else n_rows, [pl.DataFrame(schema=shape)], 0

    def passed():
        for x in pl.concat(held).iter_slices(BATCH) if size else held[:1]:
            yield x if predicate is None else x.filter(predicate)
    for part in itertools.chain(parts, [None]):
        if part is not None:
            held.append(part)
            size += part.height
            if size < BATCH:
                continue
        for x in passed():
            yield x.head(left) if left < x.height else x
            left -= x.height
            if left <= 0:
                return
        held, size = held[:1], 0


def source(shape, asked):
    """The rows of queries as a lazy frame with the columns `shape`, read when a plan that needs them is collected: once for all its frames, and only the columns
    they use. `asked(columns)`: [({column: value} of every row of the query, archive, SQL, and of a query that is kept (`answer`) the span of time (from, to) in ms wanted of
    it)]. The queries run side by side, their rows go on in the order asked."""
    def read(columns, predicate, n_rows, _):
        want = {c: shape[c] for c in columns or shape}
        todo = [(fixed, answer(db, sql, bool(kept)), kept and kept[0]) for fixed, db, sql, *kept in asked(list(want))]
        return handed((shaped(got.result(), want, fixed, span or None) for fixed, got, span in todo), want, predicate, n_rows)
    return shared(register_io_source(read, schema=shape, is_pure=True))


def asked(db, shape, sql):
    """The rows of one query as a lazy frame, `row` their place in its order."""
    whole = dict(row=pl.Int64, **shape)

    def read(columns, predicate, n_rows, _):
        want = {c: whole[c] for c in columns or whole}
        return handed([shaped(answer(db, sql, False).result().with_row_index("row"), want, {}, None)], want, predicate, n_rows)
    return shared(register_io_source(read, schema=whole, is_pure=True))


def of_parties(parties, spans, shape, make, keep=False, fixed=None):
    """`source` of `make(party, columns, its rows)`'s query for each party that has one, a query a member where it asks for `its rows`. `spans`: {party number:
    the time to read of it}, None for the whole run of every party. `keep`: a large table, read once a process with every column and the whole run. `fixed(party)`: further
    {column: value}."""
    whole = [c for c in shape if fixed is None or c not in fixed(parties[0])] if parties else []

    def queries(columns):
        for i, P in enumerate(parties):
            if not P.members or spans is not None and i not in spans:
                continue
            own, kept = dict(party=i) | (fixed(P) if fixed else {}), keep and not getattr(P.db, "live", False)
            span = spans and spans[i]
            mine = members_of(P, None if kept else span)
            if sql := make(P, whole if kept else [c for c in columns if c not in own] or ["t"], mine):
                for one in [members_of(P, None if kept else span, [guid]) for guid in sorted(P.members)] if mine in sql else [mine]:
                    yield own, P.db, sql.replace(mine, one), *([span] if kept else [])
    return source(dict(party=pl.Int64, **shape), lambda columns: list(queries(columns)))


def members_of(P, span, guids=None):
    """The rows of a party's members, or of `guids`, in its run; `span` (from, to) in ms, None for the whole run."""
    return (f"guid in ({', '.join(str(int(g)) for g in guids or P.members)}) and run_id = {int(P.run)}"
            + (f" and t between {math.floor(span[0])} and {math.ceil(span[1])}" if span else ""))


ROW = dict(guid=pl.Int64, t=pl.Int64, id=pl.Int64)


def hits(parties, spans=None):
    """Every hit of the members on a creature. `spell`: a reflected one as Spell Reflection, `own_spell`: as written; `amount`: with what shields took, `dealt`:
    without; `crit` is null in an archive without typed hits, `target`: the creature's guid, `creature` a number for it."""
    typed = lambda P: bool(P.db.typed and P.db.typed_damage)  # noqa: E731
    out = []
    if any(map(typed, parties)):
        paths = list({str(P.db.path): P.db for P in parties if typed(P)}.items())
        number = {path: n for n, (path, _) in enumerate(paths)}
        unit = source(dict(db=pl.Int64, id=pl.Int64, name=pl.String, entry=pl.Int64), lambda _: [(dict(db=n), db, "select id, guid as name, entry from unit") for n, (_, db) in enumerate(paths)])
        target = unit.with_columns(creature=col("id").min().over("db", "name")).filter(col("entry") != 0).select("db", "creature", "entry", "name", target="id")
        flag = lambda bit: (zero("flags") & bit) != 0  # noqa: E731
        rows = of_parties(parties, spans, {**ROW, **dict.fromkeys(("spell", "amount", "absorbed", "flags", "target", "source", "db"), pl.Int64)},
                          lambda P, columns, mine: f"select {', '.join(columns)} from damage_done where {mine}" if typed(P) else None, True, lambda P: dict(db=number.get(str(P.db.path))))
        out.append(rows.join(target, on=["db", "target"]).join(unit.select("db", source="id", pet="entry"), on=["db", "source"], how="left").select(
            "party", *ROW, spell=when(flag(4)).then(MC.SPELL_REFLECTION).otherwise(zero("spell")), amount=zero("amount") + zero("absorbed"), pet=zero("pet"), crit=flag(2),
            creature="creature", entry="entry", own_spell=zero("spell"), reflected=flag(4), by_pet=col("source").is_not_null(), dealt=zero("amount"), killed=flag(1), target="name"))
    if not all(map(typed, parties)):
        rows = of_parties(parties, spans, {**ROW, "payload": pl.String}, lambda P, columns, mine: None if typed(P) else
                          f"select {', '.join(columns)} from event where {mine} and feature = 'damage' and type = 'done'")
        out.append(rows.with_columns(col("payload").str.json_decode(BLOW)).unnest("payload").filter(zero("target_entry") != 0).select(
            "party", *ROW, spell=when(col("reflected").fill_null(False)).then(MC.SPELL_REFLECTION).otherwise(zero("spell")), amount=zero("amount") + zero("absorbed"),
            pet=zero("source_entry"), crit=lit(None, pl.Boolean), creature=col("target_guid").rank("dense").over("party").cast(pl.Int64), entry="target_entry", own_spell=zero("spell"),
            reflected=col("reflected").fill_null(False), by_pet=zero("source_entry") != 0, dealt=zero("amount"), killed=col("killed").fill_null(False), target="target_guid"))
    return pl.concat([x.select(col(c).cast(kind) for c, kind in HITS.items()) for x in out]).pipe(shared) if out else pl.LazyFrame(schema=HITS)


def json_rows(parties, kinds, spans):
    """The JSON rows of `kinds` {feature: types} of the members, `kind_of` "feature.type". The kinds of a typed archive's own tables are not among them."""
    where = " or ".join(f"feature = '{f}' and type in ({', '.join(repr(t) for t in types)})" for f, types in kinds.items())
    sql = {"kind_of": "feature || '.' || type as kind_of"}
    return of_parties(parties, spans, {**ROW, "kind_of": pl.String, "payload": pl.String},
                      lambda P, columns, mine: f"select {', '.join(sql.get(c, c) for c in columns)} from {P.db.tables[0]} where {mine} and ({where})")


def events(parties, spans=None):
    """The rows of KINDS of the members with the payload fields as columns."""
    return (json_rows(parties, KINDS, spans).with_columns(col("payload").str.json_decode(SHAPE)).unnest("payload")
            .with_columns(col(f).cast(pl.Int64, strict=False) for f in MIXED).select(col(c).cast(kind) for c, kind in EVENTS.items()).pipe(shared))


def held(parties, until):
    """The spans (a, b) in ms in which each member holds each aura, whoever cast it: up while any caster's stands. An aura whose first row is no application was up
    from before (`a` null), one that does not end stays up (`b` null). `until`: {party number: the last ms that is read}."""
    who = ["party", "guid", "spell"]
    last = pl.LazyFrame({"party": list(until), "until": list(until.values())}, schema=dict(party=pl.Int64, until=pl.Int64))
    x = (aura_rows(parties, None)
         .join(last, on="party").filter(col("t") <= col("until")).sort(*who, "id"))
    one = [*who, "caster"]
    # whether the caster's own aura stood before the row, then how many casters' stand after it
    stood = when(col("what") != 1).then(col("what")).otherwise(None).forward_fill().over(one).shift(1).over(one) == 0
    x = (x.with_columns(stood=stood.fill_null(False))
         .with_columns(up=(when(col("what") == 0).then((~col("stood")).cast(pl.Int64)).when(col("what") == 2).then(-col("stood").cast(pl.Int64)).otherwise(0)).cum_sum().over(who))
         .filter((col("what") != 2) | (col("up") == 0)).with_columns(off=col("what") == 2))
    x = x.filter(~(col("off") & ~col("stood") & col("off").shift(1).over(who).fill_null(False)))
    first = pl.int_range(pl.len()).over(who) == 0
    x = x.with_columns(before=first & ~((col("what") == 0) & (col("up") == 1) & ~col("stood")), stretch=col("off").cast(pl.Int64).cum_sum().over(who) - col("off").cast(pl.Int64))
    return (x.group_by(*who, "stretch").agg(before=col("before").any(), a=col("t").filter(~col("off")).min(), b=col("t").filter("off").max())
            .filter(col("before") | col("a").is_not_null()).select(*who, a=when(~col("before")).then("a"), b="b").pipe(shared))


def payload(parties, kinds, fields, spans=None):
    """`json_rows` in the order of the archive, with `fields` {payload field: type} as columns. A number some payloads write as text is asked for as text."""
    return (json_rows(parties, kinds, spans).with_columns(col("payload").str.json_decode(pl.Struct(fields))).unnest("payload")
            .select("party", *ROW, "kind_of", *fields).sort("party", "guid", "t", "id").pipe(shared))


def typed_rows(parties, table, feature, kind, columns, spans=None):
    """The rows of a typed table with the columns {name: (SQL over the row `d`, its unit `u` and its source `s`, the type)}; in an archive without the table
    the fields of these names of the payloads of (feature, kind)."""
    unit = "u.id = d.source" if table == "damage_taken" else "u.id = d.target"
    more = "" if table == "damage_taken" else " left join unit s on s.id = d.source"
    shape, out = {name: dtype for name, (_, dtype) in columns.items()}, []
    if any(P.db.typed for P in parties):
        out.append(of_parties(parties, spans, {**ROW, **shape}, lambda P, want, mine: (
            f"select {', '.join(f'{columns[c][0]} as {c}' if c in columns else f'd.{c}' for c in want)} from (select * from {table} where {mine}) d "
            f"left join unit u on {unit}{more}") if P.db.typed else None, True))
    if not all(P.db.typed for P in parties):
        rows = of_parties(parties, spans, {**ROW, "payload": pl.String}, lambda P, want, mine: None if P.db.typed else
                          f"select {', '.join(want)} from event where {mine} and feature = '{feature}' and type = '{kind}'")
        out.append(rows.with_columns(col("payload").str.json_decode(pl.Struct(shape))).unnest("payload").select("party", *ROW, *shape))
    whole = dict(party=pl.Int64, **ROW, **shape)
    return pl.concat([x.select(list(whole)) for x in out]).sort("party", "guid", "t", "id").pipe(shared) if out else pl.LazyFrame(schema=whole)


# a hit on a member: `original` after armor and damage-taken modifiers and before absorbs; `front` is null where the row has no defence of the member
TAKEN = {**{f: (f"d.{f}", pl.Int64) for f in ("spell", "original", "damage", "health_removed", "overkill", "absorbed", "blocked", "resisted", "staggered", "own_absorbed", "hp", "max_hp")},
         **{f: (f"coalesce(d.{f}, '')", pl.String) for f in ("outcome", "absorbs")}, "source": ("coalesce(u.name, '')", pl.String), "source_guid": ("coalesce(u.guid, '')", pl.String),
         "source_entry": ("coalesce(u.entry, 0)", pl.Int64), "killed": ("d.killed", pl.Boolean), "front": ("iif(d.clean is null, null, d.front)", pl.Boolean)}
HEALS = {**{f: (f"d.{f}", pl.Int64) for f in ("spell", "amount", "effective", "absorbed", "target_hp", "target_max_hp")}, "target": ("coalesce(u.name, '')", pl.String),
         "target_guid": ("coalesce(u.guid, '')", pl.String), "crit": ("(d.flags & 1) != 0", pl.Boolean), "periodic": ("(d.flags & 2) != 0", pl.Boolean),
         "overheal": ("max(0, max(0, d.amount - d.absorbed) - d.effective)", pl.Int64), "source_entry": ("s.entry", pl.Int64)}


def taken(parties, spans=None):
    """Every hit on a member, avoided ones too (Combat.damage.taken), with the columns of TAKEN."""
    return typed_rows(parties, "damage_taken", "damage", "taken", TAKEN, spans)


def heals(parties, spans=None):
    """Every heal a member gave (Combat.heal.done), with the columns of HEALS."""
    return typed_rows(parties, "heal_done", "heal", "done", HEALS, spans)


def aura_rows(parties, spans):
    """The rows of `member_aura`, of the parties whose archive names the casters."""
    named = [P for P in parties if MC.aura_casters(P.db)]
    return of_parties(parties, spans, {**ROW, **dict.fromkeys(("spell", "what", "caster"), pl.Int64)},
                      lambda P, columns, mine: f"select {', '.join(columns)} from member_aura where {mine}" if P in named else None, True)


def auras(parties, spans=None):
    """The applications of auras the members put on themselves."""
    return aura_rows(parties, spans).filter(col("what") == 0, pl.coalesce("caster", "guid") == col("guid")).select("party", *ROW, "spell")


# ---------------------------------------------------------------- the log

@functools.cache
def log_events(ref, data_type, hostility):
    """Every cached event of a kind in the columns of LOG, `id` its place among them. Whether the pages cover a window is `RefFight.events`' to say."""
    return pl.scan_ipc(ref.table(data_type, hostility, {name: (key, pl.String if name == "type" else pl.Int64) for name, key in LOG.items()}))


def log_fields(ref, data_type, hostility, fields):
    """Further fields of the events of `log_events` by its `id`: `fields` {column: (the event's key, its type)}."""
    return pl.scan_ipc(ref.table(data_type, hostility, fields))


def log_positions(ref):
    """Every place a log gives of its actors: `key` "actor.instance", `t` in the log's seconds, x, y, facing, hp, max_hp, `n` in the order of each actor's time."""
    return pl.scan_ipc(ref.position_table())


@functools.cache
def log_made(ref):
    """The casts of a log, `made`: another ability or the dungeon made it, no player pressed it."""
    made = pl.LazyFrame(sorted(MC.timeline.made_of(ref)), schema=dict(ts=pl.Int64, source=pl.Int64, ability=pl.Int64), orient="row").unique().with_columns(made=lit(True))
    return (log_events(ref, "Casts", "Friendlies").filter(col("type") == "cast").join(made, on=["ts", "source", "ability"], how="left", nulls_equal=True)
            .with_columns(col("made").fill_null(False)).pipe(shared))


@functools.cache
def log_actors(ref):
    players, owner, (actors, _) = ref.players(), ref.owner(), ref.master()
    rows = [(i, i if i in players else owner.get(i), i in players, i in players or i in owner, a.get("type") == "Player", a.get("gameID") or 0, a.get("name"),
             (players.get(i) or {}).get("spec"), (players.get(i) or {}).get("role")) for i, a in actors.items()]
    return pl.LazyFrame(rows, schema=dict(actor=pl.Int64, owner=pl.Int64, member=pl.Boolean, friend=pl.Boolean, player=pl.Boolean, entry=pl.Int64, name=pl.String, spec=pl.String,
                                          role=pl.String), orient="row")


def names(spells, ids):
    """The name of every spell of the frame `ids`, as printed and in small letters."""
    shape = dict(spell=pl.Int64, name=pl.String, lname=pl.String)

    def named(found):
        every = sorted({0, *found.to_series().drop_nulls()})
        name = [spells.name(i) for i in every]
        return pl.DataFrame({"spell": every, "name": name, "lname": [n.lower() for n in name]}, schema=shape)
    return deferred(ids.select("spell").unique(), named, shape)


@functools.cache
def log_resources(ref):
    """The power readings (classResources) of the casts of a log, `id` the cast's place among log_events' casts, `nth` the reading's among its cast's."""
    found = pl.List(pl.Struct(dict(type=pl.Int64, amount=pl.Float64, max=pl.Float64, cost=pl.Float64)))
    return (log_fields(ref, "Casts", "Friendlies", dict(found=("classResources", found))).filter(col("found").list.len() > 0)
            .with_columns(nth=pl.int_ranges(0, col("found").list.len())).explode("found", "nth")
            .select("id", "nth", **{name: col("found").struct.field(field) for name, field in (("rtype", "type"), ("held", "amount"), ("most", "max"), ("cost", "cost"))}).pipe(shared))


PLACES = {**ROW, "x": pl.Float64, "y": pl.Float64}


def samples(parties, spans=None):
    """The position samples of the members (member_sample), x and y in yards; `id` is the sample's time."""
    sql = {"id": "t as id", "x": "x / 100.0 as x", "y": "y / 100.0 as y"}
    return of_parties(parties, spans, PLACES, lambda P, columns, mine: f"select {', '.join(sql.get(c, c) for c in columns)} from member_sample where {mine}"
                      if P.db.sampled else None)


def event_places(parties, spans=None):
    """The places the members' events were written at."""
    return of_parties(parties, spans, PLACES, lambda P, columns, mine: f"select {', '.join(columns)} from event where {mine} and x is not null")
