"""`accept`: pass or fail per acceptance point of our keystone runs against a stored run.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import bisect
import contextlib
import json
import math
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

import frames
import polars as pl
from frames import seconds, shared, zero
from polars import col, lit, when

MC = None
BAND = (0.75, 1.33)
# seconds a death adds: MythicPlus.DeathPenalty, and DeathPenaltyFinalAffix under Xal'atath's Guile, which never takes the time
# left below the final minute
DEATH_PENALTY_S, GUILE_PENALTY_S, GUILE_FLOOR_S = 5, 15, 60
PASS, FAILED, UNMEASURED = "pass", "fail", "not measured"
SERVER_ROWS, KILL_ROWS = "server rows", "kill estimate"   # how a party's keystone was read
DONE = dict(party=pl.Int64, guid=pl.Int64, t=pl.Int64)
TAKEN = dict(party=pl.Int64, guid=pl.Int64, t=pl.Int64, source=pl.Int64, original=pl.Int64, spell=pl.Int64)
BEGIN = dict(t=pl.Int64, instance=pl.Int64, caster=pl.Int64, spell=pl.Int64)
KILL = dict(t=pl.Int64, group=pl.String, guid=pl.String, entry=pl.Int64)


def band(r):
    return UNMEASURED if r is None else PASS if BAND[0] <= r <= BAND[1] else FAILED


def parse_plan(path):
    """[(line number, name, sql, low, high)] of `name | SELECT ... | LOW..HIGH` (or >=X, <=X, =X) lines; `#` starts a comment line."""
    out = []
    try:
        lines = Path(path).read_text().splitlines()
    except (OSError, UnicodeDecodeError) as e:
        raise MC.Fail(f"plan {path}: {e}")
    for n, line in enumerate(lines, 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        where = f"plan {path} line {n}"
        name, sep, rest = line.partition("|")
        sql, sep2, rng = rest.rpartition("|")
        name, sql, rng = name.strip(), sql.strip(), rng.strip()
        if not (sep and sep2 and name and sql and rng):
            raise MC.Fail(f"{where}: expected `name | SELECT ... | LOW..HIGH`")
        if not re.match(r"(select|with)\b", sql, re.I):
            raise MC.Fail(f"{where} ({name}): the query is not a SELECT")
        try:
            if ".." in rng:
                low, high = (float(x) for x in rng.split("..", 1))
            else:
                op, num = re.fullmatch(r"(>=|<=|=)\s*(\S+)", rng).groups()
                low = float(num) if op != "<=" else -math.inf
                high = float(num) if op != ">=" else math.inf
        except (AttributeError, ValueError):
            raise MC.Fail(f"{where} ({name}): range {rng!r} is not LOW..HIGH, >=X, <=X or =X")
        out.append((n, name, sql, low, high))
    if not out:
        raise MC.Fail(f"plan {path} holds no check")
    return out


def _select_only(action, *_):
    ok = (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE)
    return sqlite3.SQLITE_OK if action in ok else sqlite3.SQLITE_DENY


def run_plan(checks, o, path):
    """One point per check against one database, opened read-only; only reads are authorized. `:run` is the selected run id."""
    con = sqlite3.connect(f"file:{o.path}?mode=ro&immutable=1", uri=True)
    con.set_authorizer(_select_only)
    params = {"run": min(o.runs)} if o.runs and len(o.runs) == 1 else {}
    out = []
    for n, name, sql, low, high in checks:
        where = f"plan {path} line {n} ({name}) on {o.label}"
        try:
            cur = con.execute(sql, params)
            rows = cur.fetchmany(2)
        except (sqlite3.Error, sqlite3.Warning) as e:
            raise MC.Fail(f"{where}: {e}")
        if not rows:
            raise MC.Fail(f"{where}: the query returned no row")
        if len(rows) > 1 or len(cur.description) != 1:
            raise MC.Fail(f"{where}: the query must return one row of one number")
        v = rows[0][0]
        if v is not None and not isinstance(v, (int, float)):
            raise MC.Fail(f"{where}: the query returned {v!r}, not a number")
        verdict = UNMEASURED if v is None else PASS if low <= v <= high else FAILED
        out.append({"db": o.label, "name": name, "value": v, "low": None if low == -math.inf else low,
                    "high": None if high == math.inf else high, "verdict": verdict})
    con.close()
    return out


# Two spells of one place in a boss's cycle: The Hoardmonger's Earthshatter Slam is Bonespike Slam once he has eaten at the Bone Pile.
SAME_SLOT = {1234021: 1235129}


def slot_name(spells, spell_id):
    return spells.name(SAME_SLOT.get(spell_id, spell_id))


def cast_gaps(t):
    """The gaps of an ability's casts, each as half the time over two gaps: one with two places in the cycle (25 s, 40 s, 25 s ...)
    has two gaps, and their median is one or the other by the number of casts."""
    return [(b - a) / 2 for a, b in zip(t, t[2:])] or [b - a for a, b in zip(t, t[1:])]


def window(ref, lo, hi):
    """Whether an event of the log is in [lo, hi] s, None: the fight's end."""
    if lo is None:
        return col("ts").is_between(ref.start_ms, ref.end_ms or 10 ** 15)
    return col("ts").is_between(ref.zero_ms + int(round(lo * 1000)), ref.zero_ms + int(round(hi * 1000)))


def mapped(x, column, name_of):
    """`x` with `name`, `name_of` of its `column`, which only Python knows."""
    def add(df):
        found = df[column].unique(maintain_order=True).to_list()
        named = pl.DataFrame([(i, name_of(i)) for i in found], schema={column: pl.Int64, "name": pl.String}, orient="row")
        return df.join(named, on=column, how="left", nulls_equal=True, maintain_order="left")
    return frames.deferred(x, add, {**x.collect_schema(), "name": pl.String})


def ref_boss_plan(ref, spells, pulls, trash):
    """The reference boss pulls, `boss` the pull's place in `pulls`, times in seconds from its start: `begun` (name, the times of its cast bars begun, their
    casters' entries), `done` (name of the casts landed) and `hits` (name, spec, times, the sum of amount + absorbed up to each) on the players. Trash
    creatures' casts and hits are out."""
    spans = [(ref.of_fight(p["fight_start_s"]), ref.of_fight(p["fight_end_s"])) for p in pulls]
    bounds = pl.LazyFrame([(i, lo, int(round(lo * 1000)), int(round(hi * 1000))) for i, (lo, hi) in enumerate(spans)],
                          schema=dict(boss=pl.Int64, lo=pl.Float64, first=pl.Int64, last=pl.Int64), orient="row")
    actors, _ = ref.master()
    players = ref.players()
    game = pl.LazyFrame([(a, x.get("gameID")) for a, x in actors.items()], schema=dict(source=pl.Int64, game=pl.Int64), orient="row")
    theirs = ~col("source").is_in(list(players)).fill_null(False) & ~col("game").is_in(list(trash)).fill_null(False)

    def events(data_type, hostility):
        for lo, hi in spans:
            ref.events(data_type, hostility, lo, hi)
        inside = col("ts").is_between(ref.zero_ms + col("first"), ref.zero_ms + col("last"))
        return (frames.log_events(ref, data_type, hostility).join(bounds, how="cross").filter(inside)
                .join(game, on="source", how="left").filter(theirs))

    since = seconds(col("ts") - ref.zero_ms) - col("lo")
    casts = mapped(events("Casts", "Enemies"), "ability", lambda i: slot_name(spells, i)).pipe(shared)
    begun = casts.filter(col("type") == "begincast").select("boss", "name", "game", t=since).group_by("boss", "name").agg("t", col("game").unique())
    hits = (events("DamageTaken", "Friendlies").filter(col("type") == "damage", col("target").is_in(list(players)), ~col("ability").is_in(list(MC.REDIRECTS)).fill_null(False))
            .with_columns(amount=zero("amount") + zero("absorbed")).filter(col("amount") != 0))
    spec_of = pl.LazyFrame([(a, p["spec"]) for a, p in players.items()], schema=dict(target=pl.Int64, spec=pl.String), orient="row")
    hits = (mapped(hits, "ability", lambda i: "Melee" if i == 1 else spells.name(i)).join(spec_of, on="target")
            .select("boss", "name", "spec", t=since, total=col("amount").cum_sum().over("boss", "name", "spec", order_by="id"), id="id")
            .group_by("boss", "name", "spec").agg(col("t", "total").sort_by("id")))
    metas = [{"level": ref.record["mythic_level"], "name": p["boss"], "id": p["wow_encounter_id"], "duration": hi - lo} for p, (lo, hi) in zip(pulls, spans)]
    return metas, {"begun": begun, "done": casts.filter(col("type") == "cast").select("boss", "name").unique(), "hits": hits}


def ref_boss_data(metas, got):
    """Each pull of `metas` with casts {name: [t]}, instant {name} of casts with no cast bar, damage {name: {spec: (times, sums)}}."""
    casts, damage = [{} for _ in metas], [defaultdict(dict) for _ in metas]
    for boss, name, t, _ in got["begun"].iter_rows():
        casts[boss][name] = t
    for boss, name, spec, t, total in got["hits"].iter_rows():
        damage[boss][name][spec] = t, total
    return [{**meta, "casts": casts[i], "instant": set(got["done"].filter(col("boss") == i)["name"]) - set(casts[i]), "damage": dict(damage[i])} for i, meta in enumerate(metas)]


def expected(events, length, duration, value=lambda e: 1):
    """What the reference shows in a fight of `length` s: its events up to then; past its own kill, its rate over the rest."""
    if length <= duration:
        return sum(value(e) for e in events if (e if isinstance(e, float) else e[0]) <= length)
    return at_rate(events, length, duration, value)


def at_rate(events, length, duration, value=lambda e: 1):
    """The reference's whole-kill rate over `length` s: what we are held against when we did an ability before it did."""
    return sum(value(e) for e in events) * length / duration


def cast_points(boss, name, pulls):
    """Count, first cast and interval of one ability over our pulls of its boss."""
    ref_t = sorted(boss["casts"].get(name, []))
    got = [(p["length"], p["casts"].get(name, [])) for p in pulls]
    ours_n = sum(len(t) for _, t in got)
    exp_n = sum(expected(ref_t, L, boss["duration"]) for L, _ in got)
    if ours_n and not exp_n:
        exp_n = at_rate(ref_t, sum(L for L, _ in got), boss["duration"])
    count_r = MC.ratio(ours_n, exp_n)
    out = {"ability": name, "boss": boss["name"], "ref_casts": len(ref_t), "ours_casts": ours_n, "expected_casts": exp_n,
           "count_ratio": count_r, "count": band(count_r) if exp_n else FAILED if ours_n else UNMEASURED}
    # a pull that lasted past the band's upper end of the reference's time and never cast counts as never (inf)
    first = [t[0] if t else math.inf for L, t in got if t or (ref_t and L >= ref_t[0] * BAND[1])]
    f_ref, f_ours = ref_t[0] if ref_t else None, MC.med(first)
    f_r = None if f_ours is None or f_ref is None else max(f_ours, 1.0) / max(f_ref, 1.0)
    out.update(ref_first=f_ref, ours_first=f_ours, first_ratio=f_r, first=band(f_r) if ref_t else None)
    gaps = cast_gaps(ref_t)
    if not gaps:
        out.update(ref_interval=None, ours_interval=None, interval_ratio=None, interval=None)
        return out
    ours_gaps = []
    for L, t in got:
        ours_gaps += cast_gaps(sorted(t))
        if len(t) < 2 and L >= ref_t[1] * BAND[1]:
            ours_gaps.append(math.inf)
    i_ref, i_ours = MC.med(gaps), MC.med(ours_gaps)
    i_r = MC.ratio(i_ours, i_ref)
    out.update(ref_interval=i_ref, ours_interval=i_ours, interval_ratio=i_r, interval=band(i_r))
    return out


# One keystone level's step of enemy damage (levels 10 and up): a pull of another level than the reference's is expected at its own level's size.
LEVEL_STEP = 1.1


def damage_points(boss, name, pulls, specs):
    """Damage taken per member of each spec from one ability: ours over the pulls against the reference over the same lengths."""
    out = {}
    for spec in specs:
        times, totals = boss["damage"].get(name, {}).get(spec, ((), ()))
        whole = totals[-1] if totals else 0
        ours = exp = length = 0.0
        for p in pulls:
            members = p["specs"].get(spec)
            if not members:
                continue
            length += p["length"]
            ours += p["damage"].get(name, {}).get(spec, 0) / members
            if p["length"] <= boss["duration"]:
                there = bisect.bisect_right(times, p["length"])
                shown = totals[there - 1] if there else 0
            else:
                shown = whole * p["length"] / boss["duration"]
            exp += shown * LEVEL_STEP ** (p["level"] - boss["level"])
        if not (times or ours):
            continue
        if ours and not exp:
            exp = whole * length / boss["duration"]
        r = MC.ratio(ours, exp)
        out[spec] = {"ref_full_fight": whole, "ours": ours, "expected": exp, "ratio": r,
                     "verdict": band(r) if exp else FAILED if ours else UNMEASURED}
    return out


class Run:
    """What the parties of one run of an archive share: each table of rows is read once."""

    def __init__(self, P):
        self.db, self.run = P.db, P.run
        try:
            self.db.q("select 1 from encounter limit 1")
        except sqlite3.OperationalError:
            raise MC.Fail(f"{self.db.label} has no encounter tables (a telemetry schema before 5)")
        self.begins = pl.defer(lambda: pl.DataFrame(self.rows("timeline", ("enemy_cast_begin",), "Combat", "t, json_extract(payload,'$.instance_id'), "
                                                              "json_extract(payload,'$.caster_entry'), json_extract(payload,'$.spell')"), schema=BEGIN, orient="row")
                               .with_row_index("n"), schema={"n": pl.get_index_type(), **BEGIN}).pipe(shared)
        self.ends = self.rows("run", ("end",), "Group", "json_extract(payload,'$.group'), t")
        self.keystones = self.rows("run", ("keystone_complete", "keystone_forces", "keystone_penalty"), "Group",
                                   "json_extract(payload,'$.group'), json_extract(payload,'$.instance_id'), t, type, payload")
        self.encounters = {}      # id -> (its row, the guids in it), by the time it opened
        for i, *row, guid in self.db.q("select e.id, e.encounter_id, e.opened_ms, e.ended_ms, e.result, e.instance_id, e.map, p.guid from encounter e "
                                       "join encounter_player p on p.encounter=e.id where e.run_id=? order by e.opened_ms, e.id", self.run):
            self.encounters.setdefault(i, (row, set()))[1].add(guid)
        self.kills = pl.defer(self.read_kills, schema=KILL).pipe(shared)

    def rows(self, feature, types, subsystem, columns, order="t, id"):
        # a connection of its own: a step of a plan runs on a thread of Polars
        with contextlib.closing(sqlite3.connect(f"file:{self.db.path}?mode=ro&immutable=1", uri=True)) as con:
            return con.execute(f"select {columns} from {self.db.events_of(feature, types)} where subsystem=? and feature=? and type in "
                               f"({','.join('?' * len(types))}) and run_id=? order by {order}", (subsystem, feature, *types, self.run)).fetchall()

    def read_kills(self):
        got = self.rows("pull", ("kill",), "Group", "t, json_extract(payload,'$.group'), json_extract(payload,'$.guid'), json_extract(payload,'$.entry')", "t")
        return pl.DataFrame([(t, None if g is None else str(g), None if guid is None else str(guid), entry) for t, g, guid, entry in got], schema=KILL, orient="row")


def recorded_pulls(mine, wanted, map_id):
    """[(number, party, encounter id, opened, ended, result)] of the recorded boss pulls of `mine` [(party, its run, its end)]."""
    pulls = []
    for i, (P, run, end) in enumerate(mine):
        for (enc, lo, hi, result, instance, where), guids in run.encounters.values():
            if (enc in wanted and P.instance is not None and instance == P.instance and map_id is not None and where == map_id and lo is not None
                    and P.start <= lo <= end and not guids.isdisjoint(P.members)):
                pulls.append((len(pulls), i, enc, lo, hi, result))
    return pulls


def pulls_plan(mine, pulls, casters, trash, spells, taken):
    """`casts` (pull, name, the seconds of its cast bars) and `damage` (pull, name, spec, taken) of our pulls. `casters`: (enc, name, caster) of
    the log's cast bars, `taken`: our hits taken."""
    frame = pl.LazyFrame(pulls, schema=dict(pull=pl.Int64, party=pl.Int64, enc=pl.Int64, lo=pl.Int64, hi=pl.Int64, result=pl.String), orient="row")
    begun = []
    for i, (P, run, _) in enumerate(mine):
        of = frame.filter(col("party") == i).select("pull", "enc", "lo", "hi")
        begun.append(run.begins.filter(col("instance").eq_missing(lit(P.instance, pl.Int64)), ~col("caster").is_in(list(trash)).fill_null(False))
                     .join_where(of, col("t") >= col("lo"), col("t") <= col("hi")))
    # a cast bar the log writes for one creature only (an Echo's own Echoing Maul has none there)
    casts = (mapped(pl.concat(begun), "spell", lambda i: slot_name(spells, i))
             .join(casters.select("enc", "name").unique().with_columns(barred=lit(True)), on=["enc", "name"], how="left")
             .join(casters.with_columns(there=lit(True)), on=["enc", "name", "caster"], how="left", nulls_equal=True)
             .filter(col("barred").is_null() | col("there").is_not_null())
             .group_by("pull", "name").agg(at=seconds(col("t") - col("lo")).sort_by("t", "n")))

    specs = pl.LazyFrame([(i, g, m["spec"]) for i, (P, *_) in enumerate(mine) for g, m in P.members.items()], schema=dict(party=pl.Int64, guid=pl.Int64, spec=pl.String),
                         orient="row")
    hit = (taken.filter(col("source") != 0, ~col("source").is_in(list(trash)), col("original") != 0, ~col("spell").is_in(list(MC.REDIRECTS)))
           .join_where(frame.select("pull", of="party", lo="lo", hi="hi"), col("party") == col("of"), col("t") >= col("lo"), col("t") <= col("hi"))
           .join(specs, on=["party", "guid"]))
    damage = mapped(hit, "spell", spells.name).group_by("pull", "name", "spec").agg(col("original").sum())
    return {"casts": casts, "damage": damage}


def party_pulls(mine, pulls, got):
    """[{encounter id: [pull]}] of each of `mine`: length (s), result, casts, damage taken by ability and spec."""
    out = [defaultdict(list) for _ in mine]
    found = {}
    for n, i, enc, lo, hi, result in pulls:
        P = mine[i][0]
        found[n] = {"party": P.label, "level": P.level, "length": (hi - lo) / 1000, "ended": hi, "result": result, "casts": {}, "damage": {},
                    "specs": Counter(m["spec"] for m in P.members.values())}
        out[i][enc].append(found[n])
    for n, name, at in got["casts"].iter_rows() if pulls else ():
        found[n]["casts"][name] = at
    for n, name, spec, amount in got["damage"].iter_rows() if pulls else ():
        found[n]["damage"].setdefault(name, {})[spec] = amount
    return out


def estimated_penalty(P, deaths, limit, guile):
    """The death penalty (s) of the deaths at these times, for a party whose archive has no keystone rows."""
    penalty = 0.0
    for t in deaths:
        add = GUILE_PENALTY_S if guile else DEATH_PENALTY_S
        if guile:
            add = min(add, max(0.0, limit - (t - P.start) / 1000 - penalty - GUILE_FLOOR_S))
        penalty += add
    return penalty


def server_keystone(P, run):
    """The party's keystone as the server's Group.run.keystone_* rows state it, or None when it has no forces and no completion
    row. The completion row's elapsed_ms holds the death penalties."""
    last = {}
    for group, instance, t, kind, p in run.keystones:
        if group == P.group and group is not None and instance == P.instance and instance is not None and t >= P.start:
            last[kind] = (t, json.loads(p))
    done = last.get("keystone_complete")
    total = done or last.get("keystone_forces")
    if not total:
        return None
    pen = done[1] if done else last.get("keystone_penalty", (None, {}))[1]
    out = {"finished": done is not None, "time": done[1]["elapsed_ms"] / 1000 if done else None,
           "forces": total[1]["forces"], "forces_need": total[1]["forces_need"], "penalty": pen.get("penalty_s", 0.0),
           "deaths": pen.get("deaths", 0), "done_ms": done[0] if done else None, "note": None}
    if done:
        out["said"] = done[1]["limit_ms"], bool(done[1]["in_time"])
    return out


def estimate_plan(P, run, end, forces, need):
    """One row for a party without keystone rows: the Enemy Forces its kills `have`, when they reached what the key needs, the entries without a value."""
    killed = (run.kills.filter(col("group") == str(P.group), col("t").is_between(P.start, end)).sort("t", "guid").unique("guid", keep="first", maintain_order=True)
              .sort("t", "guid").with_columns(worth=col("entry").replace_strict(forces, default=0.0, return_dtype=pl.Float64)).with_columns(have=col("worth").cum_sum()))
    reached = col("have") >= need if need else lit(False)
    return killed.select(have=col("have").last().fill_null(0.0), forces_at=col("t").filter(reached).min(),
                         unknown=col("entry").filter(~col("entry").is_in(list(forces)).fill_null(False)).unique().implode())


def party_keystone(P, end, pulls, bosses, row, estimate, need, limit, guile):
    """One party's keystone, by the server's keystone rows (`row`) when the archive has them. Without them (`estimate`): finished = every
    reference boss killed and the party's kills reach the forces the key needs; its time is from the key start to the later of the two,
    plus the death penalties."""
    kills = []
    for b in bosses:
        k = [p for p in pulls.get(b["id"], []) if p["result"] == "kill"]
        kills.append(k[0]["ended"] if k else None)
    if row:
        row = dict(row)
        done, reading, unknown = row.pop("done_ms"), SERVER_ROWS, set()
        if said := row.pop("said", None):
            limit_ms, in_time = said
            if limit_ms != round(limit * 1000) or in_time != (row["time"] <= limit):
                row["note"] = (f"the server's completion row says limit {limit_ms / 1000:g} s, {'in' if in_time else 'not in'} time; "
                               f"judged against {limit:g} s")
    else:
        reading = KILL_ROWS
        have, forces_at, unknown = estimate["have"].item(), estimate["forces_at"].item(), estimate["unknown"].item().to_list()
        done = max(kills + [forces_at]) if all(kills) and forces_at else None
        deaths = sorted(t for ts in P.deaths.values() for t in ts if t <= (done or end))
        penalty = estimated_penalty(P, deaths, limit, guile)
        row = {"finished": done is not None, "time": (done - P.start) / 1000 + penalty if done else None, "forces": have,
               "forces_need": need, "penalty": penalty, "deaths": len(deaths), "note": None}
    return {**row, "party": P.label, "reading": reading,
            "verdict": PASS if row["finished"] and row["time"] <= limit else FAILED,
            "bosses_killed": sum(1 for k in kills if k), "wipes": sum(1 for w in P.wipes if w <= (done or end)),
            "unknown_entries": sorted(x for x in unknown if x)}


def read_hits(parties):
    """Of each party's whole run: the times of its members' hits on creatures (`done`), and every hit they took with its source's entry."""
    typed = lambda P, kind: ("damage", kind) in (P.db.typed or ())  # noqa: E731

    def done(P, columns, mine):
        if typed(P, "done"):
            rows = f"select d.guid, d.t from (select guid, t, target from damage_done where {mine}) d join unit u on u.id=d.target where u.entry>0"
        else:
            rows = f"select guid, t from event where {mine} and feature='damage' and type='done' and json_extract(payload,'$.target_entry')>0"
        return f"select {', '.join(columns)} from ({rows})"

    def taken(P, columns, mine):
        if typed(P, "taken"):
            rows = ("select d.guid, d.t, coalesce(u.entry, 0) as source, coalesce(d.original, 0) as original, coalesce(d.spell, 0) as spell from "
                    f"(select guid, t, source, original, spell from damage_taken where {mine}) d left join unit u on u.id=d.source")
        else:
            rows = ("select guid, t, coalesce(json_extract(payload,'$.source_entry'), 0) as source, coalesce(json_extract(payload,'$.original'), 0) as original, "
                    f"coalesce(json_extract(payload,'$.spell'), 0) as spell from event where {mine} and feature='damage' and type='taken'")
        return f"select {', '.join(columns)} from ({rows})"
    return [frames.of_parties(parties, None, {c: kind for c, kind in shape.items() if c != "party"}, make) for make, shape in ((done, DONE), (taken, TAKEN))]


def combat_total(intervals):
    """`combat_seconds` of intervals [(first, last)] in order, added as it adds them."""
    if not intervals:
        return 0.0
    total = 0.0
    for a, b in intervals[:-1]:
        total += b - a + 1
    a, b = intervals[-1]
    return total + b - a + 1


def intervals(times, by):
    """(`by`, `n`, a, b): the stretches of `times` (`by`, `s` seconds) with rows at most GAP_S apart, first and last second."""
    x = times.sort(by, "s").with_columns(n=(~(col("s") - col("s").shift(1).over(by) <= MC.GAP_S)).fill_null(True).cum_sum())
    return x.group_by(by, "n").agg(a=col("s").min(), b=col("s").max()).sort(by, "n")


def by_party(found):
    out = defaultdict(list)
    for key, _, a, b in found.iter_rows():
        out[key].append((a, b))
    return out


def our_combat_plan(windows, done, taken):
    """The stretches of each party's members in combat in its window of `windows` (party, lo, hi ms)."""
    times = pl.concat([done.select("party", "t"), taken.filter(col("source") > 0).select("party", "t")])
    return intervals(times.join(windows, on="party").filter(col("t").is_between("lo", "hi")).select("party", s=seconds(col("t"))), "party")


def ref_combat_plan(ref):
    """The stretches of the log's players in combat over the fight."""
    players = list(ref.players())
    own = list(set(players) | set(ref.owner()))

    def events(data_type, *of):
        ref.events(data_type, "Friendlies")
        return frames.log_events(ref, data_type, "Friendlies").filter(window(ref, None, None), col("type") == "damage", *of).select(party=lit(0), ts="ts")
    times = pl.concat([events("DamageDone", col("source").is_in(own), ~col("target").is_in(own).fill_null(False)),
                       events("DamageTaken", col("target").is_in(players), ~col("source").is_in(players).fill_null(False))])
    return intervals(times.select("party", s=seconds(col("ts") - ref.zero_ms)), "party")


def head(ctx):
    """What the plan is written from: the log's boss pulls and forces, and of our parties their runs, ends, keystone rows and boss pulls."""
    ref = ctx.ref
    pulls_ref = [p for p in ref.record.get("pulls") or [] if p.get("fight_start_s") is not None and p.get("is_success")]
    if not pulls_ref or not ref.end_ms:
        raise MC.Fail("accept needs a stored mplus-ref run with its boss pulls")
    forces, need = MC.ref_forces(ref)
    if not need:
        raise MC.Fail("the stored run names no Enemy Forces total")
    trash = {n for n, v in forces.items() if v > 0}
    bosses, theirs = ref_boss_plan(ref, ctx.spells, pulls_ref, trash)
    share = ref_combat_plan(ref)
    runs, mine, ended = {}, [], []
    for P in ctx.parties:
        k = (P.db.path, P.run)
        if k not in runs:
            runs[k] = Run(P)
        end = min((t for group, t in runs[k].ends if group == P.group and group is not None and t >= P.start), default=None)
        ended.append(bool(end))
        mine.append((P, runs[k], end or P.last))
    pulls = recorded_pulls(mine, {b["id"] for b in bosses}, (ref.record.get("dungeon") or {}).get("wow_instance_id"))
    return {"forces": forces, "need": need, "trash": trash, "bosses": bosses, "ref": theirs, "share": share, "mine": mine, "ended": ended, "pulls": pulls,
            "server": [server_keystone(P, run) for P, run, _ in mine]}


def plan(ctx, h):
    out = {"ref_combat": h["share"], **h["ref"]}
    done, taken = read_hits(ctx.parties)
    windows = []
    for i, ((P, run, end), row) in enumerate(zip(h["mine"], h["server"])):
        if row:
            hi = lit(row["done_ms"] or end, pl.Int64)
        else:
            estimate = out[f"estimate{i}"] = estimate_plan(P, run, end, h["forces"], h["need"]).pipe(shared)
            # the time of the last boss kill or of the needed forces, once both are there
            kills = [next((p[4] for p in h["pulls"] if p[1] == i and p[2] == b["id"] and p[5] == "kill"), None) for b in h["bosses"]]
            last = max(kills) if kills and all(kills) else None
            hi = lit(end, pl.Int64) if last is None else when(col("forces_at") != 0).then(pl.max_horizontal(lit(last), "forces_at")).otherwise(end)
        windows.append((estimate if not row else pl.LazyFrame({"one": [0]})).select(party=lit(i, pl.Int64), lo=lit(P.start, pl.Int64), hi=hi.cast(pl.Int64)))
    out["combat"] = our_combat_plan(pl.concat(windows), done, taken)
    if h["pulls"]:
        ids = pl.LazyFrame([(i, b["id"]) for i, b in enumerate(h["bosses"])], schema=dict(boss=pl.Int64, enc=pl.Int64), orient="row")
        casters = h["ref"]["begun"].join(ids, on="boss").select("enc", "name", caster="game").explode("caster")
        out.update(pulls_plan(h["mine"], h["pulls"], casters, h["trash"], ctx.spells, taken))
    return out


def report(ctx, limit, checks, plan_path):
    """Every acceptance point of the parties against the reference, and the information rows beside them, as a generator of its plan."""
    h = head(ctx)
    got = yield plan(ctx, h)
    return accept_report(ctx, h, got, limit, checks, plan_path)


def accept_report(ctx, h, got, limit, checks, plan_path):
    """The report of what the plan found."""
    ref, ours = ctx.ref, ctx.ours
    need, mine = h["need"], h["mine"]
    guile = "Xal'atath's Guile" in (ref.record.get("affixes") or [])
    bosses = ref_boss_data(h["bosses"], got)
    share_ref = MC.ratio(combat_total(by_party(got["ref_combat"]).get(0, [])), ref.fs(ref.end_ms))
    bosses_of = party_pulls(mine, h["pulls"], got)
    combat = by_party(got["combat"])
    keys, pulls = [], defaultdict(list)
    for i, ((P, _, end), ended, server, of) in enumerate(zip(mine, h["ended"], h["server"], bosses_of)):
        row = party_keystone(P, end, of, bosses, server, got.get(f"estimate{i}"), need, limit, guile)
        # the time of the key's end, which the party's combat window ends with
        stop = server["done_ms"] if server else None
        if not server:
            kills = [next((p["ended"] for p in of.get(b["id"], []) if p["result"] == "kill"), None) for b in bosses]
            forces_at = got[f"estimate{i}"]["forces_at"].item()
            stop = max(kills + [forces_at]) if all(kills) and forces_at else None
        row["combat_share"] = MC.ratio(combat_total(combat.get(i, [])), ((stop or end) - P.start) / 1000)
        row["combat_ratio"] = MC.ratio(row["combat_share"], share_ref)
        row["ended"] = "finished" if row["finished"] else "run ended" if ended else "no run end"
        row["bosses"] = {}
        for b in bosses:
            lst = of.get(b["id"], [])
            pulls[b["id"]] += lst
            kill = next((p["length"] for p in lst if p["result"] == "kill"), None)
            r = MC.ratio(kill, b["duration"])
            row["bosses"][b["name"]] = {"pulls": len(lst), "reached": bool(lst), "killed": (PASS if kill else FAILED) if lst else None,
                                        "kill_time": kill, "kill_ratio": r, "kill_verdict": band(r) if kill else None}
        keys.append(row)
    specs = [p["spec"] for _, p in sorted(ref.players().items(), key=lambda kv: (MC.ROLE_ORDER[kv[1]["role"]], kv[1]["spec"]))]
    points, casts, damage, summary = [], [], [], []

    def point(what, verdict):
        points.append({"point": what, "verdict": verdict})

    for row in keys:
        point(f"{row['party']}: keystone finished in {limit:g} s", row["verdict"])
    for b in bosses:
        of = [r["bosses"][b["name"]] for r in keys]
        for r, x in zip(keys, of):
            if x["reached"]:
                point(f"{r['party']}: {b['name']} killed", x["killed"])
                if x["kill_time"] is not None:
                    point(f"{r['party']}: {b['name']} kill time", x["kill_verdict"])
        reached, killed = sum(x["reached"] for x in of), [x["kill_time"] for x in of if x["kill_time"] is not None]
        if not reached:
            point(f"{b['name']} killed", UNMEASURED)
        if not killed:
            point(f"{b['name']} kill time", UNMEASURED)
        summary.append({"boss": b["name"], "parties": len(keys), "reached": reached, "killed": len(killed),
                        "pulls": len(pulls[b["id"]]), "median_pull": MC.med([p["length"] for p in pulls[b["id"]]]),
                        "ref_time": b["duration"], "kill_time": MC.med(killed), "kill_ratio": MC.ratio(MC.med(killed), b["duration"])})
        mine = pulls[b["id"]]
        for name in sorted(set(b["casts"]) | {n for p in mine for n in p["casts"]}, key=lambda n: (min(b["casts"].get(n, [1e9])), n)):
            c = cast_points(b, name, mine)
            casts.append(c)
            for metric, label in (("count", "casts"), ("first", "first cast"), ("interval", "interval")):
                if c[metric]:
                    point(f"{b['name']}: {name} {label}", c[metric])
        for name in sorted(set(b["damage"]) | {n for p in mine for n in p["damage"]}):
            cells = damage_points(b, name, mine, specs)
            if not cells:
                continue
            damage.append({"boss": b["name"], "ability": name, "specs": cells})
            for spec, c in cells.items():
                point(f"{b['name']}: {name} damage on {spec}", c["verdict"])
    plan = [x for o in ours for x in run_plan(checks, o, plan_path)] if checks else []
    for x in plan:
        point(f"plan {x['name']} ({x['db']})", x["verdict"])
    count = Counter(p["verdict"] for p in points)
    return {"limit_sec": limit, "combat_share_ref": share_ref, "specs": specs, "keystone": keys, "bosses": summary, "casts": casts,
            "damage": damage, "plan": plan, "points": points, "count": {v: count[v] for v in (PASS, FAILED, UNMEASURED)},
            "instant_only": {b["name"]: sorted(b["instant"]) for b in bosses}, "exit": 0 if count[PASS] == len(points) else 1}


def accept_sections(rep):
    def num(x, d=1):
        return "-" if x is None else "never" if x == math.inf else f"{x:.{d}f}"

    def mark(value, verdict):
        if verdict is None:
            return "-"
        return "n/m" if verdict == UNMEASURED else f"{value} {'ok' if verdict == PASS else 'FAIL'}".strip()

    keys, n = rep["keystone"], len(rep["keystone"])
    ks = MC.Section("keystone", "Keystone per party")
    ks.sources.append(f"Group.run.keystone / end, Group.wipe.wipe, Combat.damage.done and taken; limit {rep['limit_sec']:g} s; "
                      f"reading '{SERVER_ROWS}': Group.run.keystone_complete / keystone_forces / keystone_penalty, time = the "
                      f"completion row's elapsed_ms (penalties in it); reading '{KILL_ROWS}': Group.pull.kill and Combat.death.died, "
                      "time = key start to the last boss kill or the needed forces, plus death penalties")
    rows = [[k["party"], mark("yes" if k["finished"] else "no", k["verdict"]), num(k["time"]), f"{k['bosses_killed']}",
             f"{k['forces']:.0f}/{k['forces_need']}", k["wipes"], k["deaths"], num(k["combat_share"], 2), num(k["combat_ratio"], 2),
             k["ended"], k["reading"]] for k in keys]
    rows.append(["all parties", f"{sum(k['finished'] for k in keys)}/{n} finished", num(MC.med([k["time"] for k in keys])),
                 f"{sum(k['bosses_killed'] for k in keys)}", "-", sum(k["wipes"] for k in keys), sum(k["deaths"] for k in keys),
                 num(MC.med([k["combat_share"] for k in keys]), 2), num(MC.med([k["combat_ratio"] for k in keys]), 2), "medians", "-"])
    ks.table("Finished in time (judged); wipes, deaths and the share of time in combat (information)",
             ["party", "finished", "time s", "bosses", "forces", "wipes", "deaths", "combat", "of ref", "end", "reading"], rows)
    ks.notes.append(f"reference share of its fight in combat {num(rep['combat_share_ref'], 2)}; forces per creature in reading "
                    f"'{KILL_ROWS}' are the reference run's values")
    ks.notes += [f"{k['party']}: {k['note']}" for k in keys if k["note"]]
    unknown = sorted({e for k in keys for e in k["unknown_entries"]})
    if unknown:
        ks.notes.append(f"killed creature entries the reference run has no forces value for (counted 0): {unknown}")
    bs = MC.Section("bosses", "Bosses")
    bs.sources.append("the encounter and encounter_player tables; kill time against the reference pull's duration, band "
                      f"{BAND[0]}-{BAND[1]}")
    bs.table("Summed up", ["boss", "parties", "reached", "killed", "pulls", "median pull s", "ref kill s", "median kill s", "ratio"],
             [[s["boss"], s["parties"], s["reached"], s["killed"], s["pulls"], num(s["median_pull"]), num(s["ref_time"]),
               num(s["kill_time"]), num(s["kill_ratio"], 2)] for s in rep["bosses"]])
    bs.table("Per party", ["party", "boss", "pulls", "killed", "kill s", "ratio"],
             [[k["party"], name, x["pulls"], mark("yes" if x["killed"] == PASS else "no", x["killed"]) if x["reached"] else "not reached",
               num(x["kill_time"]), mark(num(x["kill_ratio"], 2), x["kill_verdict"])] for k in keys for name, x in k["bosses"].items()])
    ca = MC.Section("casts", "Boss ability casts")
    ca.sources.append("Casts/Enemies begincast against Combat.timeline.enemy_cast_begin; expected = the reference's casts inside "
                      "each of our pulls' lengths, summed (its whole-kill rate when it had none that early); first cast and interval are "
                      "medians, s from the pull")
    ca.table("Per ability, pooled over the pulls",
             ["boss", "ability", "casts", "expected", "ratio", "ref first", "our first", "ratio", "ref int", "our int", "ratio"],
             [[c["boss"], c["ability"], c["ours_casts"], num(c["expected_casts"]),
               mark(num(c["count_ratio"], 2), c["count"]), num(c["ref_first"]), num(c["ours_first"]),
               mark(num(c["first_ratio"], 2), c["first"]), num(c["ref_interval"]), num(c["ours_interval"]),
               mark(num(c["interval_ratio"], 2), c["interval"])] for c in rep["casts"]])
    for boss, names in rep["instant_only"].items():
        if names:
            ca.notes.append(f"{boss}: casts with no cast bar, which the event log does not record (not judged): {', '.join(names)}")
    dm = MC.Section("damage", "Boss ability damage taken per member")
    dm.sources.append("DamageTaken/Friendlies amount + absorbed against Combat.damage.taken original; ratio = ours per member over "
                      "the reference's inside the same pull lengths (its whole-kill rate when it had none that early); ref 0 = the reference takes "
                      "none; creatures with forces (trash) are left out")

    def cell_(c):
        if not c:
            return "-"
        return mark("ref 0" if c["ratio"] is None else f"{c['ratio']:.2f}", c["verdict"])

    def per_member(d, key):
        v = [c[key] for c in d["specs"].values()]
        return sum(v) / len(rep["specs"]) if v else None

    dm.table("Per ability (ref k = the reference's mean per member over its whole kill; ours/exp k = our summed pulls and the "
             "reference over the same lengths, mean per member)",
             ["boss", "ability", "ref k", "ours k", "exp k"] + [s.split("-")[1] for s in rep["specs"]],
             [[d["boss"], d["ability"][:28], num(per_member(d, "ref_full_fight") / 1e3, 0), num(per_member(d, "ours") / 1e3, 0),
               num(per_member(d, "expected") / 1e3, 0)] + [cell_(d["specs"].get(s)) for s in rep["specs"]] for d in rep["damage"]])
    out = [ks, bs, ca, dm]
    if rep["plan"]:
        pl = MC.Section("plan", "Plan checks")
        pl.table("Per line", ["check", "database", "value", "low", "high", "verdict"],
                 [[x["name"], x["db"], x["value"], x["low"], x["high"], x["verdict"]] for x in rep["plan"]])
        out.append(pl)
    res = MC.Section("result", "Result")
    res.headline = {**{k: str(v) for k, v in rep["count"].items()}, "exit": str(rep["exit"])}
    out.append(res)
    return out
