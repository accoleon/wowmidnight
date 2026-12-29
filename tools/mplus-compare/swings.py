"""How often a member changes its target, read from its own auto attack, which lands on the selected target whatever else is cast.

Ours: `damage_white` (a member's own swings; `damage_done` with spell 0 holds the pets' too). A log: the player's own ability 1 hits,
not its pets'. Both sides are read from second 0 of the key to the same second. A swing on another creature less than STRIKE_S after a
swing is the extra strike of a proc and no change. A healer, an Elemental Shaman and a member whose side holds no swing have no
measure: None, never 0.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import json
import re
from collections import Counter

import frames
import polars as pl
from frames import seconds
from polars import col

MC = None
STRIKE_S = 0.1      # a swing on another creature this soon after one is an extra strike
GAP_S = 4           # the most seconds between two swings that count as swinging
TURN_S = 4          # the seconds after an interrupt in which the swings may move to the kicked creature
ASSIST_S = 0.3      # a target row this long before the last swing on the earlier target still belongs to the change
RUN_GAP_S = 30      # deaths this many seconds apart or closer are one run of deaths
NO_MEASURE = ("Shaman-Elemental",)


def targets(swings):
    """The swings [(second, creature)] in order, without the extra strikes."""
    out = []
    for t, u in sorted(swings, key=lambda x: x[0]):
        if out and t - out[-1][0] < STRIKE_S and u != out[-1][1]:
            continue
        out.append((t, u))
    return out


def measure(swings, kicks):
    """The counts of one member of one side over a span, None when it has no swing: `minutes` of swinging, `changes` of target, `back`
    (the earlier target is struck again later, so it lived), `kicks` made while it had a swing target, those `off` that target and
    those after which the swings `turned` to the kicked creature. `pairs`: (second of the last swing on the old, of the first on the new)."""
    sw = targets(swings)
    if not sw:
        return None
    later = {u: t for t, u in sw}
    pairs, back = [], 0
    for (a, u), (b, v) in zip(sw, sw[1:]):
        if u != v:
            pairs.append((a, b))
            back += later[u] > b
    made = off = turned = 0
    for t, kicked in kicks:
        on = next((u for s, u in reversed(sw) if t - GAP_S <= s <= t), None)
        if on is None:
            continue
        made += 1
        if kicked != on:
            off += 1
            turned += any(t < s <= t + TURN_S and u == kicked for s, u in sw)
    minutes = sum(min(b[0] - a[0], GAP_S) for a, b in zip(sw, sw[1:])) / 60
    return dict(minutes=minutes, changes=len(pairs), back=back, kicks=made, off=off, turned=turned, pairs=pairs)


def short_reason(reason):
    """A target row's reason without the names and numbers of its occasion."""
    text = re.sub(r"\s*\([^()]*\)", "", reason.split(";")[0])
    return re.sub(r"\d+(\.\d+)?", "N", re.sub(r"(?<![A-Za-z])'.*?'(?![A-Za-z])", "X", text)).strip() or "-"


def reasons(pairs, rows):
    """{reason: changes}: of each change the last `target.assist` drop between its two swings, else the last attack row there. A drop
    that only says the member switches carries the attack row's reason beside it. `rows`: (second, what, reason) in order."""
    out = Counter()
    for a, b in pairs:
        near = [(what, why) for t, what, why in rows if a - ASSIST_S <= t <= b + STRIKE_S / 2]
        drop = next((why for what, why in reversed(near) if what == "drop"), None)
        take = next((why for what, why in reversed(near) if what == "attack"), None)
        word = f"drop: {short_reason(drop)}" if drop is not None else f"attack: {short_reason(take)}" if take is not None else "no target row"
        if drop is not None and take is not None and drop.startswith("it switches to"):
            word += f" (attack: {short_reason(take)})"
        out[word] += 1
    return dict(out)


def span_end(until, wipe, default=None):
    """The second both sides are read to: the earlier of `until` and the party's first wipe, `default` without either."""
    ends = [x for x in (until, wipe) if x is not None]
    return min(ends) if ends else default


def first_wipe(deaths, revived, members, end):
    """(second of the first death of the run of deaths, second the last member died) the first time none is left alive, else None.
    The run: the deaths up to that one, each RUN_GAP_S or less after the one before, those of a member raised again among them.
    `deaths`, `revived`: (second, member)."""
    down = {}
    events = sorted([(t, 1, g) for t, g in deaths if t <= end] + [(t, 0, g) for t, g in revived if t <= end], key=lambda x: (x[0], x[1]))
    for t, died, g in events:
        if not died:
            down.pop(g, None)
        elif g in members:
            down[g] = t
            if len(down) == len(members):
                first = t
                for s in sorted((s for s, _ in deaths if s <= t), reverse=True):
                    if first - s > RUN_GAP_S:
                        break
                    first = s
                return first, t
    return None


def log_side(ref, member, spec, end):
    """A log's swings and interrupts of one player to second `end`: ([(second, creature)], [(second, creature)])."""
    swings = [(t, key) for t, spell, _, pet, _, key in MC.ref_player_damage(ref, 0, end).get(member, []) if spell == 0 and not pet]
    kick = MC.SPEC_KIT.get(MC.SPEC_ID.get(spec), {}).get("kick")
    kicks = [(t, f'{e.get("targetID")}.{e.get("targetInstance", 0)}') for t, spell, _, e in MC.ref_player_casts(ref, 0, end).get(member, [])
             if spell == kick]
    return swings, kicks


def our_side(q, run, guid, start_ms, end):
    """A bot's swings, interrupts and target rows from the key's start to second `end`: a creature is its `unit.low`, which an
    interrupt row names. `q(sql, *args)` answers the archive's rows. All empty for an archive without `damage_white`."""
    if not q("select 1 from sqlite_master where name='damage_white'"):
        return [], [], []
    a, b = start_ms, start_ms + int(end * 1000)
    swings = [((t - start_ms) / 1000, low) for t, low in q("select d.t, u.low from damage_white d join unit u on u.id=d.target "
              "where d.guid=? and d.run_id=? and d.t between ? and ? order by d.t", guid, run, a, b)]
    rows = lambda feature, kind: [((t - start_ms) / 1000, json.loads(p)) for t, p in q(  # noqa: E731
        "select t, payload from event where guid=? and run_id=? and t between ? and ? and subsystem='Combat' and feature=? and type=? order by t",
        guid, run, a, b, feature, kind)]
    kicks = [(t, d.get("victim_guid")) for t, d in rows("rotation", "interrupt") if d.get("what") == "kick"]
    assist = [(t, d.get("what"), d.get("reason") or "") for t, d in rows("target", "assist")]
    return swings, kicks, assist


def our_sides(parties, ends):
    """What `our_side` answers, of every member of the parties, as frames {swings, kicks, assist} of rows (party, guid, ...) in the order of time, a
    party's rows read with one query. `ends`: {party: the second to read it to}."""
    spans = {i: (P.start, P.start + int(ends[P] * 1000)) for i, P in enumerate(parties)}
    white = {P.db.path: bool(P.db.q("select 1 from sqlite_master where name='damage_white'")) for P in parties}
    swings = frames.of_parties(parties, spans, lambda P, mine: "select d.guid, d.t, d.id, u.low from (select * from damage_white where "
                               f"{mine}) d join unit u on u.id=d.target" if white[P.db.path] else None)
    rows = frames.of_parties(parties, spans, lambda P, mine: "select guid, t, id, feature, payload from event where "
                             f"{mine} and subsystem='Combat' and ((feature='rotation' and type='interrupt') or (feature='target' and type='assist'))"
                             if white[P.db.path] else None)
    shape = pl.Struct(dict(what=pl.String, victim_guid=pl.Int64, reason=pl.String))
    starts = pl.LazyFrame([(i, P.start) for i, P in enumerate(parties)], schema=dict(party=pl.Int64, start=pl.Int64), orient="row")

    def timed(x, *columns):
        return x.join(starts, on="party").sort("party", "guid", "t", "id").select("party", "guid", seconds(col("t") - col("start")).alias("s"), *columns)
    low = frames.planned(swings, dict(party=pl.Int64, guid=pl.Int64, t=pl.Int64, id=pl.Int64, low=pl.Int64))
    told = frames.planned(rows, dict(party=pl.Int64, guid=pl.Int64, t=pl.Int64, id=pl.Int64, feature=pl.String, what=pl.String, victim_guid=pl.Int64, reason=pl.String),
                          lambda x: x.select("guid", "t", "id", "feature", col("payload").str.json_decode(shape)).unnest("payload"))
    return dict(swings=timed(low, "low"), kicks=timed(told.filter(col("feature") == "rotation", col("what") == "kick"), "victim_guid"),
                assist=timed(told.filter(col("feature") == "target"), "what", col("reason").fill_null("")))


def log_frames(S, member, spec, end):
    """What `log_side` answers, as frames (swings, kicks), from the log's frames of `S` (a sides.Sides), which every member of a report reads."""
    window = MC.Win(0, end)
    blows = S.log_blows(window).filter(col("actor") == member, col("spell") == 0, col("pet") == 0).sort("id")
    kick = MC.SPEC_KIT.get(MC.SPEC_ID.get(spec), {}).get("kick")
    instance = frames.log_events(S.ref, "Casts", "Friendlies").select("id", "target_instance")
    casts = S.log_casts(window).filter(col("actor") == member, col("spell") == (kick or -1)).join(instance, on="id").sort("id")
    named = pl.format("{}.{}", col("target").cast(pl.String).fill_null("None"), col("target_instance").fill_null(0))
    return blows.select("s", key=pl.format("{}.{}", col("creature") // 1000, col("creature") % 1000)), casts.select("s", key=named)


def summed(measures):
    """The counts of several keys or members added up; None for none."""
    got = [m for m in measures if m]
    return {f: sum(m[f] for m in got) for f in ("minutes", "changes", "back", "kicks", "off", "turned")} if got else None


def rates(m):
    """[changes a minute, of them back a minute, interrupts, of them off the swing target, of them turned to it], "-" without a measure."""
    if not m:
        return ["-"] * 5
    per = lambda n: f"{n / m['minutes']:.1f}" if m["minutes"] else "-"  # noqa: E731
    return [per(m["changes"]), per(m["back"]), m["kicks"], m["off"], m["turned"]]


COLUMNS = ["changes a min", "back to the earlier a min", "interrupts", "off the swing target", "swings turned to it"]
