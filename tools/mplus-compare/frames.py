"""The archive and the log as Polars frames, each read once a process: the archive over ADBC with a query a party on a connection of its own thread, as
SQLite answers one query with one thread; the log from its merged events. Every calculation is made on these frames.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import functools
import math
import os
from concurrent.futures import ThreadPoolExecutor

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")     # numpy, which the ADBC driver loads, starts a thread a core

import adbc_driver_sqlite.dbapi as adbc  # noqa: E402
import polars as pl  # noqa: E402
from polars import col, lit, when  # noqa: E402

MC = None
THREADS = 6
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
AURAS = dict(party=pl.Int64, guid=pl.Int64, t=pl.Int64, id=pl.Int64, spell=pl.Int64)
LOG = dict(ts="timestamp", type="type", source="sourceID", source_instance="sourceInstance", target="targetID", target_instance="targetInstance", ability="abilityGameID",
           amount="amount", absorbed="absorbed", hit_type="hitType")


def zero(name):
    return col(name).fill_null(0)


def seconds(ms):
    """Milliseconds as the float a Python division gives. Polars divides by a constant as a product with its inverse, which misses the last bit."""
    return ms / (ms * 0 + 1000)


def together(frames):
    """The frames, computed together: what they share is computed once."""
    return [f.lazy() for f in pl.collect_all(frames)]


# ---------------------------------------------------------------- the archive

def query(path, sql):
    with adbc.connect(f"file:{path}?mode=ro&immutable=1") as con:
        return pl.read_database(sql, con)


def of_parties(parties, spans, make):
    """[(party number, frame)] of `make(party, its rows)`'s query for each party that has one, the queries side by side. `spans`: {party number: the
    time to read of it}, None for the whole run of every party."""
    asked = [(i, P.db.path, sql) for i, P in enumerate(parties) if P.members and (spans is None or i in spans) and (sql := make(P, members_of(P, spans and spans[i])))]
    with ThreadPoolExecutor(THREADS) as pool:
        return [(i, got) for (i, _, _), got in zip(asked, pool.map(lambda x: query(*x[1:]), asked))]


def joined(found, shape):
    """The frames of `of_parties` with their party, as one of the columns `shape`."""
    rows = [f.lazy().with_columns(party=lit(i, pl.Int64)).select([col(c).cast(kind) for c, kind in shape.items()]) for i, f in found if f.height]
    return pl.concat(rows) if rows else pl.LazyFrame(schema=shape)


def members_of(P, span):
    """The rows of a party's members in its run; `span` (from, to) in ms, None for the whole run."""
    return (f"guid in ({', '.join(str(int(g)) for g in P.members)}) and run_id = {int(P.run)}"
            + (f" and t between {math.floor(span[0])} and {math.ceil(span[1])}" if span else ""))


def hits(parties, spans=None):
    """Every hit of the members on a creature. `spell`: a reflected one as Spell Reflection, `own_spell`: as written; `amount`: with what shields took, `dealt`:
    without; `crit` is null in an archive without typed hits, `target`: the creature's guid, `creature` a number for it."""
    typed = lambda P: P.db.typed and P.db.typed_damage  # noqa: E731
    rows = of_parties(parties, spans, lambda P, mine: "select guid, t, id, spell, amount, absorbed, flags, target, source from damage_done where " + mine if typed(P) else
                      f"select guid, t, id, payload from event where {mine} and feature = 'damage' and type = 'done'")
    units, out = {}, []
    for i, x in rows:
        if not x.height:
            continue
        if not typed(parties[i]):
            x = (x.lazy().select("guid", "t", "id", col("payload").str.json_decode(BLOW)).unnest("payload").filter(zero("target_entry") != 0)
                 .select("guid", "t", "id", spell=when(col("reflected").fill_null(False)).then(MC.SPELL_REFLECTION).otherwise(zero("spell")), amount=zero("amount") + zero("absorbed"),
                         pet=zero("source_entry"), crit=lit(None, pl.Boolean), creature=col("target_guid").rank("dense"), entry="target_entry", own_spell=zero("spell"),
                         reflected=col("reflected").fill_null(False), by_pet=zero("source_entry") != 0, dealt=zero("amount"), killed=col("killed").fill_null(False), target="target_guid"))
        else:
            path = parties[i].db.path
            if path not in units:
                units[path] = query(path, "select id, guid, entry from unit")
            unit = units[path].lazy()
            target = unit.with_columns(creature=col("id").min().over("guid")).filter(col("entry") != 0).select("creature", "entry", name="guid", target="id")
            flag = lambda bit: (zero("flags") & bit) != 0  # noqa: E731
            x = (x.lazy().join(target, on="target").join(unit.select(source="id", pet="entry"), on="source", how="left")
                 .select("guid", "t", "id", "creature", "entry", spell=when(flag(4)).then(MC.SPELL_REFLECTION).otherwise(zero("spell")), amount=zero("amount") + zero("absorbed"),
                         pet=zero("pet"), crit=flag(2), own_spell=zero("spell"), reflected=flag(4), by_pet=col("source").is_not_null(), dealt=zero("amount"), killed=flag(1), target="name"))
        out.append((i, x))
    return joined([(i, f) for i, f in zip([i for i, _ in out], pl.collect_all([x for _, x in out]))], HITS).collect().lazy()


def events(parties, spans=None):
    """The rows of KINDS of the members with the payload fields as columns."""
    kinds = " or ".join(f"feature = '{f}' and type in ({', '.join(repr(t) for t in types)})" for f, types in KINDS.items())
    found = of_parties(parties, spans, lambda P, mine: f"select guid, t, id, feature || '.' || type as kind_of, payload from {P.db.tables[0]} where {mine} and ({kinds})")
    read = [(i, x.lazy().select("guid", "t", "id", "kind_of", col("payload").str.json_decode(SHAPE)).unnest("payload").with_columns(col(f).cast(pl.Int64, strict=False) for f in MIXED))
            for i, x in found if x.height]
    return joined([(i, f) for (i, _), f in zip(read, pl.collect_all([x for _, x in read]))], EVENTS).collect().lazy()


def held(parties, until):
    """The spans (a, b) in ms in which each member holds each aura, whoever cast it: up while any caster's stands. An aura whose first row is no application was up
    from before (`a` null), one that does not end stays up (`b` null). `until`: {party number: the last ms that is read}."""
    found = of_parties(parties, None, lambda P, mine: f"select guid, t, id, spell, what, caster from member_aura where {mine}" if MC.aura_casters(P.db) else None)
    shape = dict(party=pl.Int64, guid=pl.Int64, t=pl.Int64, id=pl.Int64, spell=pl.Int64, what=pl.Int64, caster=pl.Int64)
    who = ["party", "guid", "spell"]
    last = pl.LazyFrame({"party": list(until), "until": list(until.values())}, schema=dict(party=pl.Int64, until=pl.Int64))
    x = joined(found, shape).join(last, on="party").filter(col("t") <= col("until")).sort(*who, "id")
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
            .filter(col("before") | col("a").is_not_null()).select(*who, a=when(~col("before")).then("a"), b="b").collect().lazy())


def payload(parties, kinds, fields, spans=None):
    """The JSON rows of `kinds` {feature: types} of the members, in the order of the archive, with `fields` {payload field: type} as columns and `kind_of`
    "feature.type". A number some payloads write as text is asked for as text. The kinds of a typed archive's own tables are not among them."""
    where = " or ".join(f"feature = '{f}' and type in ({', '.join(repr(t) for t in types)})" for f, types in kinds.items())
    found = of_parties(parties, spans, lambda P, mine: f"select guid, t, id, feature || '.' || type as kind_of, payload from {P.db.tables[0]} where {mine} and ({where})")
    shape = dict(party=pl.Int64, guid=pl.Int64, t=pl.Int64, id=pl.Int64, kind_of=pl.String)
    read = [(i, x.lazy().select("guid", "t", "id", "kind_of", col("payload").str.json_decode(pl.Struct(fields))).unnest("payload")) for i, x in found if x.height]
    return (joined([(i, f) for (i, _), f in zip(read, pl.collect_all([x for _, x in read]))], {**shape, **fields})
            .sort("party", "guid", "t", "id").collect().lazy())


def typed_rows(parties, table, feature, kind, columns, spans=None):
    """The rows of a typed table with the columns {name: (SQL over the row `d`, its unit `u` and its source `s`, the type)}; in an archive without the table
    the fields of these names of the payloads of (feature, kind)."""
    unit = "u.id = d.source" if table == "damage_taken" else "u.id = d.target"
    source = "" if table == "damage_taken" else " left join unit s on s.id = d.source"
    shape = {name: dtype for name, (_, dtype) in columns.items()}
    asked = ", ".join(f"{sql} as {name}" for name, (sql, _) in columns.items())

    def make(P, mine):
        if P.db.typed:
            return f"select d.guid, d.t, d.id, {asked} from (select * from {table} where {mine}) d left join unit u on {unit}{source}"
        return f"select guid, t, id, payload from event where {mine} and feature = '{feature}' and type = '{kind}'"
    found = [(i, x.lazy().select("guid", "t", "id", col("payload").str.json_decode(pl.Struct(shape))).unnest("payload").collect() if "payload" in x.columns else x)
             for i, x in of_parties(parties, spans, make) if x.height]
    return joined(found, dict(party=pl.Int64, guid=pl.Int64, t=pl.Int64, id=pl.Int64, **shape)).sort("party", "guid", "t", "id").collect().lazy()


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


def auras(parties, spans=None):
    """The applications of auras the members put on themselves."""
    return joined(of_parties(parties, spans, lambda P, mine: f"select guid, t, id, spell from member_aura where {mine} and what = 0 and coalesce(caster, guid) = guid"
                             if MC.aura_casters(P.db) else None), AURAS).collect().lazy()


# ---------------------------------------------------------------- the log

@functools.cache
def log_events(ref, data_type, hostility):
    """Every cached event of a kind in the columns of LOG, `id` its place among them. Whether the pages cover a window is `RefFight.events`' to say."""
    merged = ref._merged(ref._event_pages(data_type, hostility, False))[0]
    text = lambda name: pl.String if name == "type" else pl.Int64  # noqa: E731
    return pl.DataFrame({name: [e.get(f) for e in merged] for name, f in LOG.items()}, schema={name: text(name) for name in LOG}).with_row_index("id").with_columns(
        col("id").cast(pl.Int64)).lazy()


@functools.cache
def log_made(ref):
    """The casts of a log, `made`: another ability or the dungeon made it, no player pressed it."""
    made = pl.LazyFrame(sorted(MC.timeline.made_of(ref)), schema=dict(ts=pl.Int64, source=pl.Int64, ability=pl.Int64), orient="row").unique().with_columns(made=lit(True))
    return (log_events(ref, "Casts", "Friendlies").filter(col("type") == "cast").join(made, on=["ts", "source", "ability"], how="left", nulls_equal=True)
            .with_columns(col("made").fill_null(False)).collect().lazy())


@functools.cache
def log_actors(ref):
    players, owner, (actors, _) = ref.players(), ref.owner(), ref.master()
    rows = [(i, i if i in players else owner.get(i), i in players, i in players or i in owner, a.get("type") == "Player", a.get("gameID") or 0, a.get("name"),
             (players.get(i) or {}).get("spec"), (players.get(i) or {}).get("role")) for i, a in actors.items()]
    return pl.LazyFrame(rows, schema=dict(actor=pl.Int64, owner=pl.Int64, member=pl.Boolean, friend=pl.Boolean, player=pl.Boolean, entry=pl.Int64, name=pl.String, spec=pl.String,
                                          role=pl.String), orient="row")


def names(spells, ids):
    """The name of every spell of `ids`, as printed and in small letters."""
    ids = sorted({0, *ids})
    found = [spells.name(i) for i in ids]
    return pl.LazyFrame({"spell": ids, "name": found, "lname": [n.lower() for n in found]}, schema=dict(spell=pl.Int64, name=pl.String, lname=pl.String))
