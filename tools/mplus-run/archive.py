"""The bot event archive as mplus-run reads it: the one module that knows the archive's tables, rows and payload fields.

`Archive` finds the keystone runs; `Archive.read` returns one key's rows as `KeyRows`: named tuples with seconds from the
key's start. `Archive.scan` returns the raw rows of one feature and type, for `mplus-run changes`. `cut_copy` writes an
archive that ends every key at the same second.
"""
import json
import re
import sqlite3
import subprocess
import sys
from collections import defaultdict, namedtuple
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "lib"))
import wcl as wcllib  # noqa: E402
import zstcache  # noqa: E402

KEYSTONE_DIFFICULTY = 8
AVOIDED = ("miss", "dodge", "parry", "immune", "evade", "deflect")
LIVE_FILE = "logs/worldserver/bots-events.sqlite"   # under a stack's directory

Damage = namedtuple("Damage", "t guid spell amount crit target entry killed")
Taken = namedtuple("Taken", "t guid source entry name spell hp max_hp lost killed original absorbed", defaults=(0, 0))   # original: before absorbs, 0 when avoided
Engaged = namedtuple("Engaged", "t creature spawn entry name")
Chain = namedtuple("Chain", "t guid result chain pack alive")
Decision = namedtuple("Decision", "t chain seq creatures chance limit forced reason refused pulls")
Encounter = namedtuple("Encounter", "encounter name start end result health_left")
Row = namedtuple("Row", "t guid feature type d")

# The features `read` decodes. A row of any other feature counts only as a sign that the server ran in that second.
FEATURES = ("damage", "heal", "death", "wipe", "run", "pull", "rotation", "cooldown", "controller", "shelter", "passage", "gate",
            "navlink", "recovery", "prep", "travel", "way", "carry")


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
    key: Key
    end: float = 0.0                 # the second the key is read to
    last: float = 0.0                # the last row of the party in the archive
    complete: dict = None            # {t, elapsed_s, in_time, limit_s}
    run_end: dict = None             # {t, why}: the run's own end row
    forces: list = field(default_factory=list)      # (t, total, added, creature entry)
    forces_need: int = 0
    damage: list = field(default_factory=list)      # Damage on creatures, reflected damage left out
    taken: list = field(default_factory=list)       # Taken
    healed: list = field(default_factory=list)      # (t, target guid, effective, healer guid, spell)
    died: list = field(default_factory=list)        # (t, guid)
    revived: list = field(default_factory=list)     # (t, guid)
    wipes: list = field(default_factory=list)       # seconds
    encounters: list = field(default_factory=list)
    engaged: list = field(default_factory=list)
    chains: list = field(default_factory=list)
    decisions: list = field(default_factory=list)
    route_pulls: list = field(default_factory=list)  # (t, route pull number)
    positions: list = field(default_factory=list)   # the tank's (t, x, y)
    casts: dict = field(default_factory=dict)       # (guid, spell) -> seconds
    holds: list = field(default_factory=list)       # (from, to, cause) the party stands for
    reasons: list = field(default_factory=list)     # (t, guid, "feature.type", result, reason)
    seconds: set = field(default_factory=set)       # whole seconds in which the party wrote a row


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


def guid_low(text):
    return int(text.rsplit("-", 1)[1], 16) if text and "-" in text else 0


class Archive:
    """`spec` is PATH or PATH:RUN. `runtime` is where a .zst is unpacked once. `live` reads a database the server still
    writes."""

    def __init__(self, spec, runtime=None, live=False):
        path, self.run = split_spec(str(spec))
        if not path.exists():
            raise ArchiveError(f"no archive {path}")
        self.label, self.source = label_of(path), path
        self.path = zstcache.materialize(path, runtime) if zstcache.is_zst(path) else path
        self.con = sqlite3.connect(f"file:{self.path}?mode=ro{'' if live else '&immutable=1'}", uri=True)

    @property
    def spec(self):
        return f"{self.path}:{self.run}" if self.run is not None else str(self.path)

    def subsystems(self):
        out, last = [], ""
        while row := self.con.execute("select subsystem from event where subsystem>? order by subsystem limit 1", (last,)).fetchone():
            out.append(last := row[0])
        return out

    def _kind(self, subsystem, feature, kind, run=None):
        """(t, guid, payload) of one kind of row, in the order written."""
        sql = "select t, guid, payload from event where subsystem=? and feature=? and type=?" + (" and run_id=?" if run else "")
        args = [subsystem, feature, kind] + ([run] if run else [])
        return [(t, g, json.loads(p)) for t, g, p in self.con.execute(sql + " order by t, id", args)]

    def build(self, run):
        row = self.con.execute("select build from run where run_id=?", (run,)).fetchone()
        return row[0] if row else ""

    def keys(self, spec_names, challenge_mode=None):
        """The keystone runs, in the order of level and label. `spec_names`: ChrSpecialization id -> "Class-Spec"."""
        runs = [r for (r,) in self.con.execute("select run_id from run order by run_id") if self.run in (None, r)]
        out = []
        for run in runs:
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
                suffix = common_suffix([m["name"] for m in key.members.values()])
                key.label = suffix if len(key.members) > 1 and suffix else str(instance)
                keys.append(key)
            if len({k.label for k in keys}) < len(keys):
                for k in keys:
                    k.label = str(k.instance)
            out += keys
        if len({k.run for k in out}) > 1:
            for k in out:
                k.label = f"{k.run}:{k.label}"
        return sorted(out, key=lambda k: (k.level, k.label))

    def _spec(self, rows, guid, at):
        before = [s for t, s in rows if t <= at] or [s for _, s in rows[:1]]
        if before:
            return int(before[-1])
        row = self.con.execute("select spec from encounter_player where guid=? and spec>0 limit 1", (guid,)).fetchone()
        return row[0] if row else None

    def rows(self, key, until_s=None, features=None, kinds=None):
        """Every row of the party from the key's start: its members' rows, and the rows without a member that name its
        instance. A row of a feature outside `features` comes without its payload."""
        guids = ",".join(str(g) for g in key.members)
        hi = key.start_ms + int(until_s * 1000) if until_s else 1 << 62
        where, args = "", []
        if kinds:
            where = " and (" + " or ".join(["(feature=? and type=?)"] * len(kinds)) + ")"
            args = [x for k in kinds for x in k]
        cols = "select t, id, guid, feature, type, payload, x, y from event where run_id=? and t between ? and ?"
        member = self.con.execute(f"{cols} and guid in ({guids}){where}", [key.run, key.start_ms, hi, *args])
        for t, i, g, f, y, p, px, py in member:
            yield (t - key.start_ms) / 1000, i, g, f, y, json.loads(p) if features is None or f in features else None, px, py
        for t, i, g, f, y, p, px, py in self.con.execute(f"{cols} and guid is null{where}", [key.run, key.start_ms, hi, *args]):
            d = json.loads(p)
            if d.get("instance_id") == key.instance:
                yield (t - key.start_ms) / 1000, i, g, f, y, d, px, py

    def read(self, key, span_s=None):
        """One key up to the first of: its completion, `span_s`, one second after the run's end row, the party's last row."""
        kinds = (("run", "keystone_complete"), ("run", "end"))
        ends = sorted(self.rows(key, kinds=kinds), key=lambda r: (r[0], r[1]))
        out = KeyRows(key)
        guids = ",".join(str(g) for g in key.members)
        last = self.con.execute(f"select max(t) from event where run_id=? and guid in ({guids})", (key.run,)).fetchone()[0]
        out.last = (last - key.start_ms) / 1000
        limits = [out.last] + ([span_s] if span_s else [])
        for t, _, _, _, kind, d, _, _ in ends:
            if span_s and t > span_s:
                break
            if kind == "keystone_complete" and not out.complete:
                out.complete = dict(t=t, elapsed_s=d["elapsed_ms"] / 1000, in_time=bool(d["in_time"]), limit_s=d["limit_ms"] / 1000)
                limits.append(t)
            if kind == "end" and not out.run_end:
                out.run_end = dict(t=t, why=d.get("ended_by") or "")
                limits.append(t + 1)
        out.end = min(limits)
        tank, orders = key.role("tank"), {}
        rows = sorted(self.rows(key, out.end, FEATURES), key=lambda r: (r[0], r[1]))
        for t, _, g, f, y, d, x, py in rows:
            if g is not None:
                out.seconds.add(int(t))
            if g == tank and x is not None:
                out.positions.append((t, x, py))
            if d is not None:
                self._take(out, orders, t, g, f, y, d)
        for a, cause in orders.values():
            out.holds.append((a, out.end, cause))
        out.holds.sort()
        out.encounters = self._encounters(key, out.end)
        return out

    @staticmethod
    def _take(o, orders, t, g, f, y, d):
        result = d.get("result")
        if f == "damage" and y == "done":
            if d.get("target_entry") and not d.get("reflected"):
                o.damage.append(Damage(t, g, d.get("spell") or 0, d.get("amount") or 0, bool(d.get("crit")), d.get("target_guid"),
                                       d["target_entry"], bool(d.get("killed"))))
        elif f == "damage" and y == "taken":
            o.taken.append(Taken(t, g, d.get("source_guid") or "", d.get("source_entry") or 0, d.get("source") or "", d.get("spell") or 0,
                                 d.get("hp") or 0, d.get("max_hp") or 1, d.get("health_removed") or 0, bool(d.get("killed")),
                                 0 if d.get("outcome") in AVOIDED else d.get("original") or 0, d.get("absorbed") or 0))
        elif f == "heal" and y == "done":
            o.healed.append((t, guid_low(d.get("target_guid")), d.get("effective") or 0, g, d.get("spell") or 0))
        elif f == "death" and y in ("died", "revived"):
            (o.died if y == "died" else o.revived).append((t, g))
        elif f == "wipe" and result == "detected":
            if not o.wipes or t - o.wipes[-1] > 15:
                o.wipes.append(t)
        elif f == "run" and y == "keystone_forces":
            o.forces.append((t, d.get("forces") or 0, d.get("added") or 0, d.get("entry") or 0))
            o.forces_need = d.get("forces_need") or 0
        elif f == "pull" and y == "engaged":
            o.engaged.append(Engaged(t, d.get("guid"), d.get("spawn_id") or 0, d.get("entry") or 0, d.get("name") or ""))
        elif f == "pull" and y == "chain" and d.get("chain") is not None:
            o.chains.append(Chain(t, g, result, d["chain"], d.get("pack"), d.get("alive")))
        elif f == "pull" and y == "capacity" and result == "decide":
            o.decisions.append(Decision(t, d["chain"], d.get("seq"), d["chosen"] + d["beside"], d["proj_death_chance"],
                                        d.get("max_death_chance"), bool(d["forced"]), d.get("reason") or "", d.get("refused") or "",
                                        pull_numbers(d.get("route_pulls"))))
        elif f == "pull" and y == "route_pull":
            o.route_pulls.append((t, d.get("route_pull")))
        spell = d.get("spell")
        if spell and result != "refused" and d.get("what") != "refused" and (
                (f, y) == ("cooldown", "cast") or f == "rotation" and y in (
                    "cast_verified", "cast_unverified", "defensive_order", "after_tank_cast", "external_cast")):
            o.casts.setdefault((g, int(spell)), []).append(t)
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

    def first_blow(self, key, guid, second, within_s=60):
        """Seconds from `second` to the member's next damage on a creature, or None within `within_s`."""
        at = key.start_ms + int(second * 1000)
        row = self.con.execute("select t from event where guid=? and t>? and t<=? and feature='damage' and type='done' and run_id=? "
                               "and json_extract(payload,'$.target_entry')>0 order by t limit 1",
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

    def newest_ms(self):
        return self.con.execute("select t from event order by id desc limit 1").fetchone()[0]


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
        con.execute(f"delete from event where run_id=? and guid in ({guids}) and t>?", (k.run, cut))
        con.execute("delete from event where run_id=? and guid is null and t>? and json_extract(payload,'$.instance_id')=?",
                    (k.run, cut, k.instance))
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
