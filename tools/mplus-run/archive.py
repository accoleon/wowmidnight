"""The bot event archive as mplus-run reads it: the one module that knows the archive's tables, rows and payload fields.

`Archive` finds the keystone runs; `Archive.read` returns one key's rows as `KeyRows`: named tuples with seconds from the
key's start. `Archive.scan` returns the raw rows of one feature and type, for `mplus-run changes`. `cut_copy` writes an
archive that ends every key at the same second.
"""
import functools
import json
import math
import re
import sqlite3
import subprocess
import sys
from collections import defaultdict, namedtuple
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
COMPARE = ROOT / "tools" / "mplus-compare"      # its `frames` read an archive into Polars
sys.path.insert(0, str(ROOT / "tools" / "lib"))
import wcl as wcllib  # noqa: E402
import zstcache  # noqa: E402

KEYSTONE_DIFFICULTY = 8
AVOIDED = ("miss", "dodge", "parry", "immune", "evade", "deflect")
LIVE_FILE = "logs/worldserver/bots-events.sqlite"   # under a stack's directory
# The seconds without an open fight above which a party counts as stalled: of a key from the entrance, whose fights follow each other, the run back
# after a wipe among them, and of a key that starts past some of its pulls, whose party first walks by them.
NO_FIGHT_S, NO_FIGHT_LATE_S = 240, 420
LATE_START_S = 5     # the pulls a stage file calls done die within this many seconds of the key's start; no party kills anything so soon
# A server stall: the server stands still, so a party writes no row. Its members are sampled about twice a second, in a fight and out of one.
STALL_ROWS = ("member_sample", "damage_taken", "damage_done")
STALL_MS = 1000                    # a party without a row for this long stood in a stall
STALL_BEFORE_S, STALL_AFTER_S = 6, .3   # a death follows a stall that ended this long before it; its row can be stamped just before the stall's last one
OTHERS_PAD_MS = 10_000             # how far around a stall the rows of the other parties are read

Damage = namedtuple("Damage", "t guid spell amount target entry killed")
Taken = namedtuple("Taken", "t guid source entry name spell hp max_hp lost killed original absorbed", defaults=(0, 0))   # original: before absorbs, 0 when avoided
Engaged = namedtuple("Engaged", "t creature spawn entry name x y", defaults=(None, None))
Chain = namedtuple("Chain", "t guid result chain pack alive")
Decision = namedtuple("Decision", "t chain seq creatures chance limit forced reason refused pulls beside tank_chance", defaults=(0, None))
Encounter = namedtuple("Encounter", "encounter name start end result health_left")
Row = namedtuple("Row", "t guid feature type d")

# The features whose rows `_take` reads, and of these the types it reads alone.
FEATURES = ("death", "wipe", "run", "pull", "controller", "shelter", "passage", "gate", "navlink", "recovery", "prep", "travel", "way", "carry")
CASTS = {"cooldown": ("cast",), "rotation": ("cast_verified", "cast_unverified", "defensive_order", "after_tank_cast", "external_cast")}


# The tables of an archive whose hits and heals are typed columns: `event` is then a view over them. Each has run_id, t, guid.
TYPED_EVENTS = ("damage_done", "heal_done", "damage_taken", "damage_white", "damage_pet_white", "heal_projection")


def tank_chance(members):
    """The tank's own part of a decision's death chance: `Name:t:371k:22.5:30%` in its list of members."""
    for word in (members or "").split():
        part = word.split(":")
        if len(part) == 5 and part[1] == "t" and part[4].endswith("%"):
            return float(part[4][:-1]) / 100
    return None


def next_pull_answer(d):
    """The answer of a `leftover` row in a word: `27:wind,28:behind` is wind, the reason of the pull that comes next."""
    if d.get("result") in ("refused", "not_asked", "too_heavy"):
        why = (d.get("why") or "projection").split(",")[0]
        return why.split(":")[-1]
    return {"overlap": "a pull comes", "joined": "a pull comes", "walk_on": "walks to the next pull"}.get(d.get("result"), d.get("result") or "")


def payloads(texts):
    """[dict] of payload texts, {} for one without. Read as one JSON list, which is faster than one by one and holds the name of a key once."""
    return json.loads("[" + ",".join(p if p and p.startswith("{") else "{}" for p in texts) + "]")


def names_instance(text, instance):
    """Whether a payload can be a row of this instance: most rows without a member are other parties', and are not parsed."""
    return instance is None or f'"instance_id":{instance}' in text.replace(" ", "")


def event_tables(con):
    """The tables that hold the archive's events."""
    typed = con.execute("select 1 from sqlite_master where type='table' and name='event_row'").fetchone()
    return ("event_row", *TYPED_EVENTS) if typed else ("event",)


def seconds_left(pace, forces, bosses):
    """The seconds the log of `pace` still needed when it had at least these forces and bosses."""
    t = next((t for t, n in pace["forces"] if n >= forces), pace["time"]) if forces else 0
    return pace["time"] - max(t, pace["bosses"][min(bosses, len(pace["bosses"])) - 1] if bosses and pace["bosses"] else 0)


def out_of_reach(pace, limit_s, spare_s, death_s, forces, died, kills):
    """The first second from which a key cannot be timed: its clock, the penalty of its deaths and the seconds the fastest log still
    needed from there are together over the limit by more than `spare_s`. None: it never gets there. `forces`: (second, total)."""
    changes = sorted({0.0, *(t for t, _ in forces), *died, *kills})
    for at, until in zip(changes, [*changes[1:], math.inf]):
        have = max((n for t, n in forces if t <= at), default=0)
        rest = death_s * sum(t <= at for t in died) + seconds_left(pace, have, sum(t <= at for t in kills))
        over = max(at, limit_s + spare_s - rest)
        if over < until:
            return over
    return None


class ArchiveError(Exception):
    pass


@dataclass
class Key:
    run: int
    group: str
    instance: int
    level: int
    challenge_mode: int
    start_ms: int
    route: str
    label: str = ""
    members: dict = field(default_factory=dict)   # guid -> {name, cls, race, spec_id, spec, role}

    def role(self, role):
        return next((g for g, m in self.members.items() if m["role"] == role), None)


@dataclass
class KeyRows:
    key: Key | None                  # None for a log
    end: float = 0.0                 # the second the key is read to
    last: float = 0.0                # the last row of the party in the archive
    complete: dict = None            # {t, elapsed_s, in_time, limit_s}
    run_end: dict = None             # {t, why}: the run's own end row
    forces: list = field(default_factory=list)      # (t, total, added, creature entry)
    forces_need: int = 0
    hits: object = None              # the frame of `Damage` rows on creatures, reflected damage left out
    blows: object = None             # the frame of `Taken` rows
    side: object = None              # its places.Side, where it was read for a dungeon
    heals: object = None             # the frame of heals: t, target guid, effective, guid (the healer), spell
    died: list = field(default_factory=list)        # (t, guid)
    revived: list = field(default_factory=list)     # (t, guid)
    wipes: list = field(default_factory=list)       # seconds
    encounters: list = field(default_factory=list)
    engaged: list = field(default_factory=list)
    chains: list = field(default_factory=list)
    decisions: list = field(default_factory=list)
    route_pulls: list = field(default_factory=list)  # (t, route pull number)
    leftover: list = field(default_factory=list)   # (t, what the planner answered to "is the next pull brought to this fight")
    positions: list = field(default_factory=list)   # the tank's (t, x, y)
    casts: dict = field(default_factory=dict)       # (guid, spell) -> seconds
    holds: list = field(default_factory=list)       # (from, to, cause) the party stands for
    reasons: list = field(default_factory=list)     # (t, guid, "feature.type", result, reason)
    area_hits: list = field(default_factory=list)   # (t, guid, spell, spawn) of an area spell that strikes a creature at rest
    chosen: list = field(default_factory=list)      # (t, spawn) of the pack the tank goes to pull
    patrols: set = field(default_factory=set)       # spawns that walk a path
    seconds: set = field(default_factory=set)       # whole seconds in which the party wrote a row
    pulled: list = field(default_factory=list)      # (t, spawn, added) of the route's pull rows
    approaches: list = field(default_factory=list)  # (t, "blocked" or "way_pull", the creature on the way, its spawn)

    @functools.cached_property
    def damage(self):
        return [Damage(*x) for x in self.hits.rows()]

    @functools.cached_property
    def taken(self):
        return [Taken(*x) for x in self.blows.rows()]

    @functools.cached_property
    def healed(self):
        return self.heals.rows()


def silences(asked):
    """[[(from, to)] in ms of the STALL_MS or more without a row of the party] of [(archive, key, end second)], None where they cannot be told: a plan generator (tables.py)."""
    import frames
    import polars as pl
    from polars import col
    spans = [db.stall_span(key, key.start_ms + round(end_s * 1000)) for db, key, end_s in asked]
    queries = [(dict(key=i), db, f"select t from {table} where guid in ({', '.join(str(int(g)) for g in key.members)}) and t between {span[0]} and {span[1]} and run_id = {int(key.run)}")
               for i, ((db, key, _), span) in enumerate(zip(asked, spans)) if span for table in STALL_ROWS]
    rows = frames.source(dict(key=pl.Int64, t=pl.Int64), lambda columns: queries)
    got = yield dict(silent=rows.unique().sort("key", "t").with_columns(before=col("t").shift(1).over("key")).filter(col("t") - col("before") >= STALL_MS).select("key", "before", "t"))
    out = [[] if span else None for span in spans]
    for i, x, y in got["silent"].rows():
        out[i].append((x, y))
    return out


def stall_before(stalls, second):
    """The longest of a key's `stalls` ((start, length) in seconds) that a death at `second` follows, as (start, length); None without one."""
    near = [(a, s) for a, s in stalls if second - STALL_BEFORE_S <= a + s <= second + STALL_AFTER_S]
    return max(near, key=lambda x: x[1], default=None)


def split_spec(spec):
    m = re.fullmatch(r"(.+?)(?::(\d+))?", spec)
    return Path(m.group(1)), int(m.group(2)) if m.group(2) else None


def label_of(path):
    name = path.name.removesuffix(".zst").removesuffix(".sqlite")
    return path.resolve().parent.name if name == "bots-events" else name


def common_suffix(names):
    out = ""
    for chars in zip(*[n[::-1] for n in names]):
        if len(set(chars)) != 1:
            break
        out = chars[0] + out
    return out


def pull_numbers(text):
    return sorted({int(float(x)) for x in str(text or "").split(",") if x not in ("", "-")})


KEY_FRAMES = "hits", "blows", "heals", "casts", "seconds"      # the fields of `KeyRows` a reader can leave out


def read_keys(asked, layout=None, need=KEY_FRAMES):
    """The `KeyRows` of [(archive, key, span_s)], their queries side by side, with a `places.Layout` the `side` of each too; of KEY_FRAMES those of `need`. A key is read up to the first of: its completion, `span_s`, one second after the run's
    end row, the party's last row."""
    if str(COMPARE) not in sys.path:
        sys.path.append(str(COMPARE))
    import frames
    import places
    import polars as pl
    from polars import col
    out = [db._ends(key, span_s) for db, key, span_s in asked]
    parties = [SimpleNamespace(db=db, run=key.run, members=key.members) for db, key, _ in asked]
    spans = {i: (o.key.start_ms, o.key.start_ms + int(o.end * 1000)) for i, o in enumerate(out)}
    at = pl.LazyFrame([(i, a) for i, (a, _) in spans.items()], schema=dict(party=pl.Int64, start=pl.Int64), orient="row")
    typed = pl.LazyFrame([(i, db.typed) for i, (db, _, _) in enumerate(asked)], schema=dict(party=pl.Int64, typed=pl.Boolean), orient="row")
    second = lambda rows: rows.join(at, on="party").with_columns(ms="t", t=frames.seconds(col("t") - col("start")))  # noqa: E731
    ordered = lambda rows, **new: rows.select("party", "ms", "id", "t", "guid", **new).sort("party", "ms", "id").drop("ms", "id")  # noqa: E731
    low = col("target_guid").str.split("-").list.last().str.to_integer(base=16, strict=False).fill_null(0)
    # A hit the target's shields ate whole is a row of a typed archive alone: left out, as older sets have none.
    whole = col("typed") & (col("dealt") <= 0) & (col("amount") != col("dealt"))
    names = " or ".join(f"feature='{f}'" + (""" and type='order' and payload like '%"prep"%'""" if f == "controller" else "") for f in FEATURES)
    struck = second(frames.hits(parties, spans).join(typed, on="party").filter(~col("reflected") & ~whole)).pipe(frames.shared)
    taken = second(frames.taken(parties, spans).join(typed, on="party")).pipe(frames.shared)
    plan = dict(hits=ordered(struck, spell="own_spell", amount="dealt", target="target", entry="entry", killed="killed"),
        blows=ordered(taken, source="source_guid", entry=frames.zero("source_entry"), name=col("source").fill_null(""), spell=frames.zero("spell"), hp=frames.zero("hp"),
            max_hp=pl.when(frames.zero("max_hp") == 0).then(1).otherwise("max_hp"), lost=frames.zero("health_removed"), killed=col("killed").fill_null(False),
            original=pl.when(~col("typed") & col("outcome").is_in(AVOIDED)).then(0).otherwise(frames.zero("original")), absorbed=frames.zero("absorbed")),
        heals=ordered(second(frames.heals(parties, spans)), target=low, effective=frames.zero("effective"), spell=frames.zero("spell")).select("party", "t", "target", "effective", "guid", "spell"),
        casts=second(frames.payload(parties, CASTS, dict(spell=pl.String, result=pl.String, what=pl.String), spans)).with_columns(spell=col("spell").cast(pl.Int64, strict=False)).filter(
            frames.zero("spell") != 0, col("result").ne_missing("refused"), col("what").ne_missing("refused")).group_by("party", "guid", "spell").agg(col("t").sort_by("ms", "id")),
        seconds=frames.source(dict(party=pl.Int64, second=pl.Int64), lambda _: [(dict(party=i), P.db, " union ".join(
            f"select (t - {spans[i][0]}) / 1000 as second from {table} where {frames.members_of(P, spans[i])}" for table in P.db.tables)) for i, P in enumerate(parties) if P.members]),
        rows=frames.of_parties(parties, spans, {**frames.ROW, **dict.fromkeys(("feature", "type", "payload"), pl.String)},
                               lambda P, columns, mine: f"select {', '.join(columns)} from {P.db.tables[0]} where {mine} and ({names})"))
    plan = {name: x for name, x in plan.items() if name in need or name not in KEY_FRAMES}
    if layout:
        plan.update(places.side_plan(layout, struck, taken.filter(frames.zero("source_entry") != 0).select("party", "t", source="source_guid")))
    got = frames.results(plan)
    if layout:
        for o, side in zip(out, places.sides_of(layout, got, [o.end for o in out])):
            o.side = side
    part = lambda rows, i: rows.filter(col("party") == i).drop("party")  # noqa: E731
    for i, o in enumerate(out):
        db, start = asked[i][0], o.key.start_ms
        o.hits, o.blows, o.heals = (part(got[name], i) if name in got else None for name in ("hits", "blows", "heals"))
        if "casts" in got:
            o.casts = {(g, spell): times for g, spell, times in part(got["casts"], i).select("guid", "spell", "t").rows()}
        if "seconds" in got:
            o.seconds = set(part(got["seconds"], i)["second"])
        o.positions = db._positions(o.key, o.end)
        orders, mine = {}, part(got["rows"], i).select("t", "id", "guid", "feature", "type", "payload").rows()
        mine += [(t, n, None, f, y, p) for t, n, f, y, p in db.con.execute(
            f"select t, id, feature, type, payload from {db.tables[0]} where guid is null and run_id=? and t between ? and ? and ({names})", (o.key.run, *spans[i])) if names_instance(p, o.key.instance)]
        mine.sort(key=lambda x: x[:2])
        for (t, _, g, f, y, _), d in zip(mine, payloads([x[5] for x in mine])):
            if g is not None or d.get("instance_id") == o.key.instance:
                Archive._take(o, orders, (t - start) / 1000, g, f, y, d)
        o.holds += [(a, o.end, cause) for a, cause in orders.values()]
        o.holds.sort()
        o.encounters = db._encounters(o.key, o.end)
    return out


class Archive:
    """`spec` is PATH or PATH:RUN. `runtime` is where a .zst is unpacked once. `live` reads a database the server still
    writes."""

    def __init__(self, spec, runtime=None, live=False):
        path, self.run = split_spec(str(spec))
        if path.is_dir():       # a set `play` wrote
            path = next((path / n for n in ("bots-events.sqlite.zst", "bots-events.sqlite") if (path / n).is_file()), path / "bots-events.sqlite.zst")
        if not path.exists():
            raise ArchiveError(f"no archive {path}")
        self.label, self.source = label_of(path), path
        self.path = zstcache.materialize(path, runtime) if zstcache.is_zst(path) else path
        self.con = sqlite3.connect(f"file:{self.path}?mode=ro{'' if live else '&immutable=1'}", uri=True)
        if not live:
            self.con.execute(f"pragma mmap_size={1 << 40}")      # a read of a page is then no system call
        self.tables, self.live = event_tables(self.con), live
        self.run_ends = {}     # server run -> `_run_ends`
        self.typed = len(self.tables) > 1
        self.typed_damage = {"absorbed", "flags", "source"} <= {r[1] for r in self.con.execute("pragma table_info(damage_done)")}
        self._parties = {}

    @property
    def spec(self):
        return f"{self.path}:{self.run}" if self.run is not None else str(self.path)

    def subsystems(self):
        out, last = [], ""
        while row := self.con.execute(f"select subsystem from {self.tables[0]} where subsystem>? order by subsystem limit 1", (last,)).fetchone():
            out.append(last := row[0])
        return sorted({*out, "Combat"}) if self.typed else out

    def last_ms(self, run, guids):
        """The time of the last row of these players in a run, None without one."""
        last = [self.con.execute(f"select t from {table} where guid=? and run_id=? order by t desc limit 1", (g, run)).fetchone()
                for table in self.tables for g in guids]
        return max((t for t, in filter(None, last)), default=None)

    def _times(self, run, guids, lo, hi):
        """{guid: [t]} of the `STALL_ROWS` of these players between two times."""
        out, marks = defaultdict(list), ",".join(str(g) for g in guids)
        for table in STALL_ROWS:
            for g, t in self.con.execute(f"select guid, t from {table} where guid in ({marks}) and t between ? and ? and run_id=?", (lo, hi, run)):
                out[g].append(t)
        return out

    def _run_parties(self, run):
        """[(member guids)] of every key of a run, whatever its dungeon."""
        if run not in self._parties:
            out = defaultdict(set)
            for key, g in self.con.execute("select k.id, m.guid from keystone_run k join keystone_member m on m.keystone_run=k.id where k.run_id=?", (run,)):
                out[key].add(g)
            self._parties[run] = list(out.values())
        return self._parties[run]

    def _shared(self, key, a, b):
        """Whether the server's other parties bear out that it stood still from `a` to `b`: a stall holds all of them, so at least one of
        those that write rows on both sides has a silence of half as long in between. True without another such party."""
        others = [p for p in self._run_parties(key.run) if not p & key.members.keys()]
        if not others:
            return True
        rows = self._times(key.run, set().union(*others), a - OTHERS_PAD_MS, b + OTHERS_PAD_MS)
        silences = []
        for party in others:
            times = sorted(t for g in party for t in rows.get(g, ()))
            if times and times[0] <= a and times[-1] >= b:
                silences.append(max((y - x for x, y in zip(times, times[1:]) if x < b and y > a), default=0))
        return not silences or max(silences) >= (b - a) / 2

    def stall_span(self, key, until_ms, since_ms=None):
        """(from, to) in ms of the part of a key whose stalls can be told; None where the archive does not sample its members."""
        if not self.typed or not self.con.execute("select 1 from sqlite_master where name='member_sample'").fetchone():
            return None
        marks = ",".join(str(g) for g in key.members)
        if not self.con.execute(f"select 1 from member_sample where guid in ({marks}) and run_id=? limit 1", (key.run,)).fetchone():
            return None
        over = self.con.execute("select ended_ms from keystone_run where run_id=? and instance_id=? and started_ms=?",
                                (key.run, key.instance, key.start_ms)).fetchone()
        return max(key.start_ms, since_ms or 0), min(until_ms, over[0]) if over and over[0] else until_ms   # after its key a party is moved and logs out

    def stalls(self, key, until_ms, since_ms=None):
        """([(start ms, length ms)], the time of the last row read) of the server stalls a key's party stood in, from `since_ms` (default:
        the key's start) to `until_ms`. None where the archive does not sample the members, whose rows alone are too sparse to tell."""
        if (span := self.stall_span(key, until_ms, since_ms)) is None:
            return None
        since, until_ms = span
        times = sorted({t for got in self._times(key.run, key.members, since, until_ms).values() for t in got})
        found = [(x, y - x) for x, y in zip(times, times[1:]) if y - x >= STALL_MS and self._shared(key, x, y)]
        return found, times[-1] if times else since

    def key_stalls(self, key, end_s, silent=None):
        """[(start, length)] in seconds of the key's clock of the stalls up to second `end_s`; None where they cannot be told. `silent`: the key's
        `silences`, when they are read."""
        if silent is not None:
            return [((x - key.start_ms) / 1000, (y - x) / 1000) for x, y in silent if self._shared(key, x, y)]
        got = self.stalls(key, key.start_ms + round(end_s * 1000))
        return None if got is None else [((x - key.start_ms) / 1000, ms / 1000) for x, ms in got[0]]

    def _kind(self, subsystem, feature, kind, run=None):
        """(t, guid, payload) of one kind of row, in the order written."""
        sql = "select t, guid, payload from event where subsystem=? and feature=? and type=?" + (" and run_id=?" if run else "")
        args = [subsystem, feature, kind] + ([run] if run else [])
        return [(t, g, json.loads(p)) for t, g, p in self.con.execute(sql + " order by t, id", args)]

    def build(self, run):
        row = self.con.execute("select build from run where run_id=?", (run,)).fetchone()
        return row[0] if row else ""

    def prepared_parties(self, run, since_ms):
        """{(group, instance): {names, start_ms}} of a run whose preparation for the key is over since `since_ms`: the party's ready check or a
        later step of the key's start has a row, or the party goes on without a key. `names`: its members; `start_ms`: when its key started, None
        before that."""
        over, out = ("ready_check", "countdown", "insert", "running", "skipped"), {}
        for t, _, d in self._kind("Group", "run", "keystone", run):
            if t >= since_ms and d.get("result") in over:
                party = out.setdefault((d.get("group"), d.get("instance_id")), dict(names=set(), start_ms=None))
                if d["result"] == "running" and party["start_ms"] is None:
                    party["start_ms"] = t - (d.get("elapsed_ms") or 0)
        names = dict(self.con.execute("select guid, name from bot"))
        for _, g, d in self._kind("Group", "run", "enter", run) if out else ():
            if (party := out.get((d.get("group"), d.get("instance_id")))) and g in names:
                party["names"].add(names[g])
        return out

    def keys(self, spec_names, challenge_mode=None):
        """The keystone runs, in the order of level and label. `spec_names`: ChrSpecialization id -> "Class-Spec"."""
        runs = [r for (r,) in self.con.execute("select run_id from run order by run_id") if self.run in (None, r)]
        out = []
        for run in runs:
            if self.typed and (keys := self._keystone_runs(run, spec_names, challenge_mode)):
                out += keys
                continue
            found = {}
            for t, _, d in self._kind("Group", "run", "keystone", run):
                if d.get("result") == "running" and challenge_mode in (None, d.get("challenge_mode")):
                    found.setdefault((d["group"], d["instance_id"]), (t, d))
            if not found:
                continue
            members, routes, specs = defaultdict(set), {}, defaultdict(list)
            for _, g, d in self._kind("Group", "run", "enter", run):
                if g is not None:
                    members[d.get("group"), d.get("instance_id")].add(g)
            for _, _, d in self._kind("Group", "pull", "route", run):
                if d.get("difficulty") == KEYSTONE_DIFFICULTY and d.get("route_name"):
                    routes[d.get("instance_id")] = d["route_name"]
            for t, g, d in self._kind("Combat", "spec", "spec_set"):
                specs[g].append((t, d["to"]))
            bots = {g: (n, r, c) for g, n, r, c in self.con.execute("select guid, name, race, class from bot")}
            keys = []
            for (group, instance), (t, d) in found.items():
                key = Key(run, group, instance, d["level"], d.get("challenge_mode"), t - (d.get("elapsed_ms") or 0),
                          routes.get(instance, "default"))
                for g in sorted(members[group, instance]):
                    name, race, cls = bots[g]
                    spec = self._spec(specs.get(g, []), g, t)
                    full = spec_names.get(spec, f"class {cls}")
                    key.members[g] = dict(name=name, race=race, cls=cls, spec_id=spec, spec=full, role=wcllib.spec_role(full))
                keys.append(key)
            out += self._labelled(keys)
        if len({k.run for k in out}) > 1:
            for k in out:
                k.label = f"{k.run}:{k.label}"
        return sorted(out, key=lambda k: (k.level, k.label))

    @staticmethod
    def _labelled(keys):
        """Each key named by what its members' names end in, or all by their instance when two would share a name."""
        for key in keys:
            suffix = common_suffix([m["name"] for m in key.members.values()])
            key.label = suffix if len(key.members) > 1 and suffix else str(key.instance)
        if len({k.label for k in keys}) < len(keys):
            for key in keys:
                key.label = str(key.instance)
        return keys

    def _keystone_runs(self, run, spec_names, challenge_mode):
        """The run's keys from `keystone_run` and `keystone_member`."""
        keys = []
        sql = ("select id, party, instance_id, level, challenge_mode, started_ms, coalesce(route, 'default') from keystone_run "
               "where run_id=? order by started_ms, id")
        for row, group, instance, level, mode, start, route in self.con.execute(sql, (run,)).fetchall():
            if challenge_mode not in (None, mode):
                continue
            key = Key(run, group, instance, level, mode, start, route)
            members = "select guid, name, race, class, spec from keystone_member where keystone_run=? order by guid"
            for g, name, race, cls, spec in self.con.execute(members, (row,)):
                full = spec_names.get(spec, f"class {cls}")
                key.members[g] = dict(name=name, race=race, cls=cls, spec_id=spec, spec=full, role=wcllib.spec_role(full))
            keys.append(key)
        return self._labelled(keys)

    def _spec(self, rows, guid, at):
        before = [s for t, s in rows if t <= at] or [s for _, s in rows[:1]]
        if before:
            return int(before[-1])
        row = self.con.execute("select spec from encounter_player where guid=? and spec>0 limit 1", (guid,)).fetchone()
        return row[0] if row else None

    def rows(self, key, until_s=None, features=None, kinds=None, table="event"):
        """Every row of the party from the key's start: its members' rows, and the rows without a member that name its
        instance. A row of a feature outside `features` comes without its payload. `table`: `event`, or the JSON events of a
        typed archive alone."""
        guids = ",".join(str(g) for g in key.members)
        hi = key.start_ms + int(until_s * 1000) if until_s else 1 << 62
        where, args = "", []
        if kinds:
            where = " and (" + " or ".join(["(feature=? and type=?)"] * len(kinds)) + ")"
            args = [x for k in kinds for x in k]
        cols = f"select t, id, guid, feature, type, payload, x, y from {table} where run_id=? and t between ? and ?"
        member = self.con.execute(f"{cols} and guid in ({guids}){where}", [key.run, key.start_ms, hi, *args]).fetchall()
        read = iter(payloads([r[5] for r in member if features is None or r[3] in features]))
        for t, i, g, f, y, p, px, py in member:
            yield (t - key.start_ms) / 1000, i, g, f, y, next(read) if features is None or f in features else None, px, py
        names = re.compile(rf'"instance_id"\s*:\s*{key.instance}\b' if key.instance is not None else "").search      # most of these rows are other parties': only those that can be ours are parsed
        ours = [r for r in self.con.execute(f"{cols} and guid is null{where}", [key.run, key.start_ms, hi, *args]) if names(r[5])]
        for (t, i, g, f, y, p, px, py), d in zip(ours, payloads([r[5] for r in ours])):
            if d.get("instance_id") == key.instance:
                yield (t - key.start_ms) / 1000, i, g, f, y, d, px, py

    def read(self, key, span_s=None, layout=None):
        """`read_keys` of one key."""
        return read_keys([(self, key, span_s)], layout)[0]

    def _run_ends(self, run):
        """[(t, id, guid, type, payload)] of the rows that end a key of a server run, read once from a finished archive: those of every party lie together in the index of
        the kinds."""
        if run not in self.run_ends or self.live:
            within = ",".join("?" * len(subsystems := self.subsystems()))
            got = self.con.execute(f"select t, id, guid, type, payload from {self.tables[0]} where subsystem in ({within}) and feature='run' and type in ('keystone_complete', 'end') "
                                   "and run_id=? order by t, id", (*subsystems, run)).fetchall()
            self.run_ends[run] = [(*r[:4], d) for r, d in zip(got, payloads([r[4] for r in got]))]
        return self.run_ends[run]

    def _ends(self, key, span_s):
        """The key's `KeyRows` with the second it ends at."""
        ends = [((t - key.start_ms) / 1000, kind, d) for t, _, g, kind, d in self._run_ends(key.run) if t >= key.start_ms and (g in key.members if g is not None else d.get("instance_id") == key.instance)]
        out = KeyRows(key)
        out.last = (self.last_ms(key.run, key.members) - key.start_ms) / 1000
        limits = [out.last] + ([span_s] if span_s else [])
        for t, kind, d in ends:
            if span_s and t > span_s:
                break
            if kind == "keystone_complete" and not out.complete:
                out.complete = dict(t=t, elapsed_s=d["elapsed_ms"] / 1000, in_time=bool(d["in_time"]), limit_s=d["limit_ms"] / 1000)
                limits.append(t)
            if kind == "end" and not out.run_end:
                out.run_end = dict(t=t, why=d.get("ended_by") or "")
                limits.append(t + 1)
        out.end = min(limits)
        return out

    def _positions(self, key, end):
        """The tank's [t, x, y]: its samples where the archive has them, else the places its rows were written at."""
        span = dict(g=key.role("tank"), r=key.run, a=key.start_ms, b=key.start_ms + int(end * 1000))
        where = "guid=:g and run_id=:r and t between :a and :b"
        got = self.con.execute(f"select t, x/100.0, y/100.0 from member_sample where {where} order by t", span).fetchall() if self.typed else []
        if not got:
            written = [f"select t, {i} as part, id, {'x, y' if i == 0 else 'x/100.0 as x, y/100.0 as y'} from {table} where {where} and x is not null" for i, table in enumerate(self.tables)]
            got = self.con.execute(f"select t, x, y from ({' union all '.join(written)}) order by t, part, id", span)
        return [[(t - key.start_ms) / 1000, x, y] for t, x, y in got]

    @staticmethod
    def _take(o, orders, t, g, f, y, d):
        result = d.get("result")
        if f == "death" and y in ("died", "revived"):
            (o.died if y == "died" else o.revived).append((t, g))
        elif f == "wipe" and result == "detected":
            if not o.wipes or t - o.wipes[-1] > 15:
                o.wipes.append(t)
        elif f == "run" and y == "keystone_forces":
            o.forces.append((t, d.get("forces") or 0, d.get("added") or 0, d.get("entry") or 0))
            o.forces_need = d.get("forces_need") or 0
        elif f == "pull" and y == "engaged":
            o.engaged.append(Engaged(t, d.get("guid"), d.get("spawn_id") or 0, d.get("entry") or 0, d.get("name") or "", d.get("x"), d.get("y")))
        elif f == "pull" and y == "area_hit":
            o.area_hits.append((t, g, d.get("spell") or 0, d.get("spawn_id") or 0))
        elif f == "pull" and y == "chain" and d.get("chain") is not None:
            o.chains.append(Chain(t, g, result, d["chain"], d.get("pack"), d.get("alive")))
        elif f == "pull" and y == "capacity" and result == "decide":
            o.decisions.append(Decision(t, d["chain"], d.get("seq"), d["chosen"] + d["beside"], d["proj_death_chance"],
                                        d.get("max_death_chance"), bool(d["forced"]), d.get("reason") or "", d.get("refused") or "",
                                        pull_numbers(d.get("route_pulls")), d["beside"], tank_chance(d.get("members"))))
        elif f == "pull" and y == "leftover":
            o.leftover.append((t, next_pull_answer(d)))
        elif f == "pull" and y == "route_pull":
            o.route_pulls.append((t, d.get("route_pull")))
            o.chosen.append((t, d.get("spawn_id") or 0))
            o.pulled.append((t, d.get("spawn_id") or 0, bool(d.get("added"))))
        elif f == "pull" and y == "approach" and result in ("blocked", "way_pull"):
            o.approaches.append((t, result, d.get("on_way") or "", d.get("on_way_spawn") or 0))
        if f == "pull" and y.startswith("patrol") and d.get("path"):
            o.patrols.add(d.get("spawn_id") or 0)
        if f == "pull" and y == "patrol_pass":
            o.patrols.update(pull_numbers(d.get("patrols")))
        if f == "controller" and y == "order" and d.get("kind") == "prep" and d.get("step") == "hold":
            if d["state"] == "issued":
                orders[d["order_id"]] = (t, "hold: " + d["detail"])
            elif d["state"] in ("landed", "cancelled", "expired") and d["order_id"] in orders:
                a, cause = orders.pop(d["order_id"])
                o.holds.append((a, t, cause))
        elif f == "shelter" and y in ("hold", "arrive"):
            o.holds.append((t - 1, t + 3, "shelter"))
        elif f == "passage":
            o.holds.append((t - 1, t + 1, "passage"))
        elif f == "gate" and y in ("use", "errand"):
            o.holds.append((t - 2, t + 1, "gate use"))
        elif f == "pull" and y in ("patrol_wait", "patrol_pass") and result in ("begin", "holds"):
            o.holds.append((t, t + 1, "patrol"))
        reason = d.get("why") or d.get("reason") or d.get("waiting") or d.get("waits_for") or d.get("waited_for")
        if f in ("pull", "run", "wipe", "carry", "gate", "passage", "way", "recovery", "travel", "navlink", "prep"):
            o.reasons.append((t, g, f"{f}.{y}", str(result or ""), str(reason or "")[:60]))

    def _encounters(self, key, end):
        out = []
        sql = ("select id, encounter_id, name, opened_ms, ended_ms, result from encounter where run_id=? and instance_id=? "
               "and opened_ms between ? and ? order by opened_ms, id")
        args = (key.run, key.instance, key.start_ms, key.start_ms + int(end * 1000))
        for i, encounter, name, a, b, result in self.con.execute(sql, args):
            start, stop = (a - key.start_ms) / 1000, (b - key.start_ms) / 1000 if b else None
            if stop is None or stop > end + 1:
                out.append(Encounter(encounter, name, start, None, "open at the cut", None))
                continue
            row = self.con.execute("select max_health, health_end from encounter_target where encounter=? and name=? "
                                   "order by max_health desc limit 1", (i, name)).fetchone()
            out.append(Encounter(encounter, name, start, stop, result, 100 * row[1] / row[0] if row and row[0] else None))
        return out

    def scan(self, keys, feature, kind, span_s=None):
        """{key label: [Row]} of one feature and type, seconds from the key's start."""
        owner = {(k.run, g): k for k in keys for g in k.members}
        place = {(k.run, k.instance): k for k in keys}
        out = {k.label: [] for k in keys}
        for run in sorted({k.run for k in keys}):
            for s in self.subsystems():
                for t, g, d in self._kind(s, feature, kind, run):
                    k = owner.get((run, g)) or place.get((run, d.get("instance_id")))
                    if k and t >= k.start_ms and not (span_s and t > k.start_ms + span_s * 1000):
                        out[k.label].append(Row((t - k.start_ms) / 1000, g, feature, kind, d))
        for rows in out.values():
            rows.sort(key=lambda r: r.t)
        return out

    def progress(self, key):
        """A running key as `play` watches it: {complete, ended, elapsed_s, last_s, forces, need, bosses}."""
        got = dict(complete=False, ended=None, forces=0, need=0)
        for kind in ("keystone_complete", "keystone_forces", "end"):
            for t, _, d in self._kind("Group", "run", kind, key.run):
                if d.get("instance_id") != key.instance or t < key.start_ms:
                    continue
                if kind == "keystone_complete":
                    got["complete"], got["ended"] = True, (t - key.start_ms) / 1000
                    got["elapsed_s"], got["in_time"] = d["elapsed_ms"] / 1000, bool(d["in_time"])
                elif kind == "keystone_forces":
                    got["forces"], got["need"] = d["forces"], d["forces_need"]
                elif got["ended"] is None:
                    got["ended"] = (t - key.start_ms) / 1000
        got["bosses"] = self.con.execute("select count(*) from encounter where run_id=? and instance_id=? and opened_ms>=? and result='kill'",
                                         (key.run, key.instance, key.start_ms)).fetchone()[0]
        return got

    def milestones(self, key, until_s=None):
        """What `out_of_reach` asks of a key: its forces, deaths and boss kills by the second, up to its completion."""
        out, end = dict(forces=[], died=[], kills=[]), until_s or math.inf
        kinds = (("run", "keystone_forces"), ("run", "keystone_complete"), ("death", "died"))
        for t, _, _, f, y, d, _, _ in sorted(self.rows(key, until_s, kinds=kinds, table=self.tables[0]), key=lambda r: (r[0], r[1])):
            if y == "keystone_complete":
                end = min(end, t)
            elif y == "keystone_forces":
                out["forces"].append((t, d["forces"]))
            else:
                out["died"].append(t)
        out["kills"] = sorted((t - key.start_ms) / 1000 for t, in self.con.execute(
            "select ended_ms from encounter where run_id=? and instance_id=? and opened_ms>=? and result='kill' and ended_ms is not null", (key.run, key.instance, key.start_ms)))
        return {k: [x for x in v if (x[0] if k == "forces" else x) <= end] for k, v in out.items()}, end

    def apart(self, key, second, a, b, within_s=2.5):
        """The yards between two members at a second, from the last sample of each before it; None without samples."""
        if a == b or a is None or b is None or not self.typed:
            return None
        t, at = key.start_ms + int(second * 1000), []
        for g in (a, b):
            row = self.con.execute("select x/100.0, y/100.0 from member_sample where guid=? and run_id=? and t between ? and ? and x is not null order by t desc limit 1",
                                   (g, key.run, t - int(within_s * 1000), t)).fetchone()
            if not row:
                return None
            at.append(row)
        return math.dist(*at)

    def places(self, key, second, within_s=1.5):
        """{member guid: (x, y)} at a second, from the sample of each nearest to it."""
        t, out = key.start_ms + int(second * 1000), {}
        for g in key.members if self.typed else ():
            row = self.con.execute("select x/100.0, y/100.0 from member_sample where guid=? and run_id=? and t between ? and ? and x is not null "
                                   "order by abs(t-?), t limit 1", (g, key.run, t - int(within_s * 1000), t + int(within_s * 1000), t)).fetchone()
            if row:
                out[g] = row
        return out

    def max_health(self, key, creature):
        """The most health a creature of a key had, None where the archive does not record it."""
        if not self.con.execute("select 1 from sqlite_master where name='creature_combat'").fetchone() or \
                "max_hp" not in {r[1] for r in self.con.execute("pragma table_info(creature_combat)")}:
            return None
        return self.con.execute("select max(max_hp) from creature_combat where run_id=? and instance_id=? and unit in (select id from unit where guid=?)",
                                (key.run, key.instance, creature)).fetchone()[0]

    def fight_begins(self, key, engaged):
        """The engagements with the second and the place each creature began to fight at, which its `engaged` row follows; as given where the
        archive has no such rows."""
        columns = {r[1] for r in self.con.execute("pragma table_info(creature_combat)")}
        if not {"unit", "begin_x", "begin_y"} <= columns:
            return list(engaged)
        out = []
        for e in engaged:
            row = self.con.execute("select begin_ms, begin_x, begin_y from creature_combat where run_id=? and instance_id=? and begin_ms between ? and ? "
                                   "and unit in (select id from unit where guid=?) order by begin_ms desc limit 1",
                                   (key.run, key.instance, key.start_ms, key.start_ms + int(e.t * 1000), e.creature)).fetchone()
            out.append(e._replace(t=(row[0] - key.start_ms) / 1000, x=row[1], y=row[2]) if row and row[1] is not None else e)
        return out

    def no_fight(self, key, end):
        """{seconds, from_s, to_s, over_s, long} of the longest time up to second `end` of a key in which no creature is in a fight with the party.
        `over_s`: the most a party that goes on has, by where the key starts; `long`: it is longer. None where the archive does not record the fights."""
        if not self.con.execute("select 1 from sqlite_master where name='creature_combat'").fetchone():
            return None
        stop, free, best = key.start_ms + int(end * 1000), key.start_ms, (0, key.start_ms)
        for a, b in self.con.execute("select begin_ms, end_ms from creature_combat where run_id=? and instance_id=? and begin_ms<=? order by begin_ms",
                                     (key.run, key.instance, stop)):
            best = max(best, (a - free, free), key=lambda x: x[0])
            free = max(free, stop if b is None else b)
        ms, at = max(best, (stop - free, free), key=lambda x: x[0])
        over = NO_FIGHT_LATE_S if self.starts_late(key) else NO_FIGHT_S
        return dict(seconds=ms / 1000, from_s=(at - key.start_ms) / 1000, to_s=(at + ms - key.start_ms) / 1000, over_s=over, long=ms > over * 1000)

    def starts_late(self, key):
        """Whether pulls of the route were dead as the key started (`pulls_done` of its stage file)."""
        return next(self.rows(key, LATE_START_S, kinds=(("run", "keystone_forces"),), table=self.tables[0]), None) is not None

    def first_blow(self, key, guid, second, within_s=60):
        """Seconds from `second` to the member's next damage on a creature, or None within `within_s`."""
        at = key.start_ms + int(second * 1000)
        blow = ("select d.t from damage_done d join unit u on u.id=d.target where d.guid=? and d.t>? and d.t<=? and d.run_id=? and u.entry>0 order by d.t limit 1" if self.typed
                else "select t from event where guid=? and t>? and t<=? and feature='damage' and type='done' and run_id=? "
                     "and json_extract(payload,'$.target_entry')>0 order by t limit 1")
        row = self.con.execute(blow,
                               (guid, at, at + within_s * 1000, key.run)).fetchone()
        return (row[0] - at) / 1000 if row else None

    def kinds_of(self, feature):
        """{type: rows} of a feature, over the whole archive."""
        out = defaultdict(int)
        for s in self.subsystems():
            for kind, n in self.con.execute("select type, count(*) from event where subsystem=? and feature=? group by type", (s, feature)):
                out[kind] += n
        return dict(sorted(out.items()))

    def boot_ms(self):
        """When the server that writes the archive started."""
        return self.con.execute("select max(started_ms) from run").fetchone()[0] or 0

    def newest_ms(self, run=None):
        """The time of the row written last, of one run when given; None when that run has no row."""
        where, args = (" where run_id=?", (run,)) if run else ("", ())
        rows = [self.con.execute(f"select id, t from {table}{where} order by id desc limit 1", args).fetchone() for table in self.tables]
        return max(filter(None, rows), default=(None, None))[1]

    def last_run(self):
        return self.con.execute("select max(run_id) from run").fetchone()[0] or 0

    def restart_ms(self, run):
        """When the server started again after a run: the start of the run that follows it, None without one."""
        row = self.con.execute("select started_ms from run where run_id>? order by run_id limit 1", (run,)).fetchone()
        return row[0] if row else None


def cut_copy(archive, keys, span_s, out):
    """A copy of the archive in which every key ends at `span_s`: later rows and encounters are gone, an encounter that spans
    the second ends there with the result `cut`."""
    subprocess.run(["cp", "--reflink=auto", "--", str(archive.path), str(out)], check=True)
    out.chmod(0o600)
    con = sqlite3.connect(out)
    con.execute("pragma journal_mode=off")
    con.execute("pragma synchronous=off")
    for k in keys:
        cut = k.start_ms + int(span_s * 1000)
        guids = ",".join(str(g) for g in k.members)
        tables = event_tables(con)
        has = {name for name, in con.execute("select name from sqlite_master where type='table'")}
        for table in (*tables, *({"member_sample", "member_aura"} & has)):
            con.execute(f"delete from {table} where run_id=? and guid in ({guids}) and t>?", (k.run, cut))
        con.execute(f"delete from {tables[0]} where run_id=? and guid is null and t>? and json_extract(payload,'$.instance_id')=?",
                    (k.run, cut, k.instance))
        if len(tables) > 1:
            con.execute("delete from creature_sample where run_id=? and instance_id=? and t>?", (k.run, k.instance, cut))
            con.execute("delete from creature_combat where run_id=? and instance_id=? and begin_ms>?", (k.run, k.instance, cut))
            con.execute("update creature_combat set end_ms=?, end_by='cut' where run_id=? and instance_id=? and end_ms>?",
                        (cut, k.run, k.instance, cut))
            con.execute("update keystone_run set ended_ms=?, result='cut' where run_id=? and instance_id=? and ended_ms>?",
                        (cut, k.run, k.instance, cut))
        con.execute("delete from encounter where run_id=? and instance_id=? and opened_ms>?", (k.run, k.instance, cut))
        con.execute("update encounter set ended_ms=?, result='cut' where run_id=? and instance_id=? and ended_ms>?",
                    (cut, k.run, k.instance, cut))
    con.commit()
    con.close()


def save(source, out):
    """The archive of a stack as one compressed file, through SQLite's own backup: whole while the server writes, and with the
    rows its write-ahead log still holds after the server stopped."""
    plain = out.with_suffix("")
    src, dst = sqlite3.connect(f"file:{source}?mode=ro", uri=True), sqlite3.connect(plain)
    src.backup(dst)
    src.close()
    check = dst.execute("pragma quick_check").fetchone()[0]
    dst.close()
    if check != "ok":
        raise ArchiveError(f"the copy of {source} is damaged: {check}")
    subprocess.run(["zstd", "-q", "-f", "-T0", "--rm", str(plain), "-o", str(out)], check=True)
