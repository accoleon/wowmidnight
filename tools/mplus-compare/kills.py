"""`mplus-compare kills`: how long each creature of a dungeon lives, who damages it and the order a gather dies in, over whole keys, every
stored log of about the keys' level beside every key of ours.

Each side, a log or a key, is read into one plain dictionary (`read_log`, `read_key`); `settle` gives every struck creature the second it
appeared, and every number is counted from those by one rule. What a member does to a creature is the damage it deals to it, whatever deals
it: area damage, cleave, pets (on their owner) and damage over time. The casts that name a creature are a column beside that and judge nothing.

A creature is in the fight from its first blow, dealt or taken (places.Side: a stretch of 20 s without one begins its life anew). A summoned
one appears earlier: at the log's summon event, else as its summoner's cast of the summoning spell ends. The spells that summon a creature
are read from the logs' summon events. An appearance read from neither is approximate and marked `~`; an entry with such a creature on either
side counts from the first blow on both, so that both read one clock.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import bisect
import json
import multiprocessing
import os
import statistics
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import accumulate
from pathlib import Path

import byplace
import gathers
import timeline

arc, places = byplace.arc, byplace.places
MC = None
AROUND = 2           # a log is read when its key level is this close to one of ours
SUMMON_S = 10        # a summoning cast belongs to a creature first struck at most this long after it
SAME_S = .3          # the rows of one moment lie this close together
TWIN_S = 3           # two logs of the same players whose lengths differ by less are one key
MIN_LIVES = 3        # a creature is ranked, and a specialization's damage on it compared, from so many killed ones on either side
LEAST = 2            # a gather of fewer creatures has no kill order
CRITTER = 1000       # a creature that dies of less damage is no part of a fight
SHORT_S = .5         # damage a second is not read from a shorter life
SPECS_SHOWN = 3
MELEE = (0, 1)
OVER = ("killed", "yielded")   # how a creature's fight ends for good in creature_combat
ROLES = ("tank", "dps", "healer")


# ---------------------------------------------------------------- reading a side

def struck(layout, fight, damage, hits, killed, ended):
    """{creature: its life and the damage on it}. `hits`: [(s, member, creature, amount)] in the order of s; `killed`: {creature: s};
    `ended`: the encounters won, whose boss is dead at its last blow when nothing says so."""
    totals = defaultdict(lambda: ([], [0]))
    for t, m, _, amount in hits:
        totals[m][0].append(t)
        totals[m][1].append(amount)
    sums = {m: (times, list(accumulate(v))) for m, (times, v) in totals.items()}
    own = lambda m, a, b: sums[m][1][bisect.bisect_right(sums[m][0], b)] - sums[m][1][bisect.bisect_left(sums[m][0], a)]  # noqa: E731
    boss = {c: e for e, c in layout.creature.items() if c}
    ever = {}
    for x in damage:
        ever.setdefault(x.target, x.t)
        ever[x.target] = min(ever[x.target], x.t)
    out = {}
    for key, life in fight.life.items():
        entry = fight.entry[key]
        a, b = life[0][0] if entry in boss else life[-1][0], life[-1][1]
        died = killed.get(key, b if boss.get(entry) in ended else None)
        out[key] = dict(entry=entry, ever=ever[key], first=a, died=died, by={}, at={}, own={})
    for t, m, key, amount in hits:
        u = out.get(key)
        if u and t >= u["first"]:
            u["by"][m] = u["by"].get(m, 0) + amount
            u["at"].setdefault(m, t)
    for u in out.values():
        if u["died"] is not None:
            u["own"] = {m: own(m, u["first"], u["died"]) for m in sums}
    return {k: u for k, u in out.items() if u["died"] is None or sum(u["by"].values()) >= CRITTER}


def by_place(layout, bounds, fight, units, hits, deaths, stand_of, log, end):
    """[{place, boss, dps, to_stand, deaths, killed [(entry, s after the stand, creature)]}] of the places a side reached. `stand_of`: (gather, the next
    one's first blow) -> the second its stand begins or None."""
    creatures = {k: (u["entry"], u["ever"], u["died"]) for k, u in units.items()}
    found = gathers.place_gathers(creatures, bounds, layout.places, set(layout.creature.values()))
    spans, kinds, out = byplace.intervals(bounds, end, log), {p["name"]: p for p in layout.places}, []
    begins = [g["creatures"][0][0] for g in found] + [end]
    died = sorted(u["died"] for u in units.values() if u["died"] is not None)
    for name, (a, b) in spans.items():
        mine = [(g, begins[i + 1]) for i, g in enumerate(found) if g["place"] == name]
        boss = bool(kinds[name].get("boss"))
        if not boss and not mine:
            continue
        a = a if boss else begins[found.index(mine[0][0])]
        killed, stands = [], []
        for g, until in mine:
            stands.append(stand_of(g, until) if len(g["creatures"]) >= LEAST else None)
            if stands[-1] is not None:
                killed += [(c[2], c[3] - stands[-1], c[1]) for c in g["creatures"] if c[3] is not None]
        fought = sum(fight.fight[int(a):int(b)])
        left = died[bisect.bisect_left(died, a) - 1] if died and died[0] < a else 0.0
        arrived = a if boss else stands[0]
        out.append(dict(place=name, boss=boss, dps=sum(x[3] for x in hits if a <= x[0] < b) / fought if fought else None, deaths=sum(a <= t < b for t in deaths),
                        to_stand=None if arrived is None else arrived - left, killed=killed))
    return out


def summons_of(r):
    """{creature: (s, spell, entry)} of the creatures other creatures summon, by the summon events of any cached page: a filtered one tells of
    those it holds."""
    (actors, _), out = r.master(), {}
    ours = lambda i: actors.get(i, {}).get("type") != "NPC" or actors[i].get("petOwner")  # noqa: E731
    for kind in ("Summons", "All"):
        for side in ("Enemies", "Friendlies"):
            for e in r.events(kind, side, extra_ok=True, check=False):
                if e["type"] == "summon" and not ours(e.get("sourceID")):
                    out[f"{e['targetID']}.{e.get('targetInstance', 0)}"] = (r.fs(e["timestamp"]), e.get("abilityGameID"), actors.get(e["targetID"], {}).get("gameID", 0))
    return out


def read_spells(selector, cache_dir):
    """{(creature entry, the spell that summons it)} of one log."""
    return {(entry, spell) for _, spell, entry in summons_of(MC.resolve_ref(selector, MC.WclCache(cache_dir))).values()}


def read_log(selector, layout_path, cache_dir, gather_min):
    layout, r = places.Layout(Path(layout_path)), MC.resolve_ref(selector, MC.WclCache(cache_dir))
    players, (actors, abilities) = r.players(), r.master()
    try:
        damage, taken, fight = places.log_side(MC, layout, r)
    except places.Fail as e:
        raise MC.Fail(str(e))
    entry = lambda i: (actors.get(i) or {}).get("gameID", 0)  # noqa: E731
    key = lambda e, who: f"{e.get(who + 'ID')}.{e.get(who + 'Instance', 0)}"  # noqa: E731
    npc = lambda i: i in actors and i not in players and entry(i)  # noqa: E731
    begun, casts, killed = [], [], dict(fight.killed)
    for e in r.events("Casts", "Enemies"):
        if e["type"] in ("begincast", "cast") and e.get("abilityGameID") not in MELEE and npc(e.get("sourceID")):
            (begun if e["type"] == "begincast" else casts).append((r.fs(e["timestamp"]), entry(e["sourceID"]), e["abilityGameID"]))
    for e in r.events("Deaths", "Enemies", check=False):
        if e["type"] == "death":
            killed.setdefault(key(e, "target"), r.fs(e["timestamp"]))
    aims = Counter(entry(e["targetID"]) for e in r.events("Casts", "Friendlies") if e["type"] == "cast" and e.get("sourceID") in players
                   and npc(e.get("targetID")) and e.get("abilityGameID") not in MELEE and e.get("abilityGameID") not in MC.NOT_A_CAST)
    deaths = [r.fs(e["timestamp"]) for e in r.events("Deaths", "Friendlies", check=False) if e["type"] == "death" and e.get("targetID") in players]
    dealt = defaultdict(Counter)
    for x in taken:
        dealt[x.entry][x.spell] += x.original
    hits = sorted(((x.t, x.guid, x.target, x.amount) for x in damage), key=lambda h: h[0])
    ended = {b["encounter"] for b in layout.bosses}
    units = struck(layout, fight, damage, hits, killed, ended)
    name = str(r.record.get("run_id") or r.selector)
    bounds, notes, tank = places.place_bounds(layout.places, fight, ended, log=name, lead=r.lead_s), [], next(iter(r.by_role("tank")), None)

    def stand_of(g, until):
        if tank is None or not r.positions():
            return None
        track, held = f"{tank}.0", g["creatures"]
        there = gathers.where_fought(lambda t: (p := r.near(track, t, 2.0)) and (p[1], p[2]), [c[3] for c in held if c[3] is not None])
        return gathers.tank_stand(lambda t: r.speed(track, t), held[min(gather_min, len(held)) - 1][0], min(until, max(c[3] or until for c in held)), there)
    rows = []
    if missing := gathers.unplaced(bounds, layout.places):
        notes.append(f"log {name} is in no table by place: {layout.file.name} gives it no start for {', '.join(missing)} (log_fight_s)")
    else:
        rows = by_place(layout, bounds, fight, units, hits, deaths, stand_of, True, fight.n)
    return dict(label=name, log=True, level=r.record.get("mythic_level"), members={m: dict(spec=p["spec"], role=p["role"]) for m, p in players.items()},
                twin=(sorted(str(p["name"]) for p in players.values()), (r.end_ms or 0) - r.start_ms), units=units, begun=begun, casts=casts, summons={k: v[:2] for k, v in summons_of(r).items()}, combat={},
                aims=dict(aims), dealt={e: dict(v) for e, v in dealt.items()}, places=rows, notes=notes, spells={i: n for i, n in abilities.items() if n},
                names={a["gameID"]: a.get("name") for a in actors.values() if a.get("gameID") and a.get("type") != "Player"})


def our_hits(db, key, rows):
    """[(s, member, creature, amount + absorbed)] of the damage on creatures, damage thrown back at them left out, as in `rows.damage`."""
    if not db.typed:
        return [(x.t, x.guid, x.target, x.amount) for x in rows.damage]
    guids = ",".join(str(int(g)) for g in key.members)
    return [((t - key.start_ms) / 1000, g, target, amount) for t, g, target, amount in db.con.execute(
        "select d.t, d.guid, u.guid, coalesce(d.amount, 0) + coalesce(d.absorbed, 0) from damage_done d join unit u on u.id=d.target "
        f"where d.guid in ({guids}) and d.run_id=? and d.t between ? and ? and u.entry and not coalesce(d.flags, 0) & 4 order by d.t, d.id",
        (key.run, key.start_ms, key.start_ms + int(rows.end * 1000)))]


def read_key(path, run, instance, layout_path, label):
    layout, db = places.Layout(Path(layout_path)), arc.Archive(f"{path}:{run}")
    key = next(k for k in db.keys(MC.SPEC_NAMES, layout.mode) if k.instance == instance)
    rows, ours = db.read(key), MC.Ours(str(path))
    P = MC.Party(ours, key.run, key.group, key.start_ms, key.level, key.instance)
    P.members = key.members
    lo, hi, second = key.start_ms, key.start_ms + int(rows.end * 1000), lambda t: (t - key.start_ms) / 1000
    P.chain = [(t, g, json.loads(p)) for g in key.members for t, p in ours.q(
        "select t, payload from event where guid=? and run_id=? and feature='pull' and type='chain' and t between ? and ? order by t", g, run, lo, hi)]
    fight = places.Side(layout, rows.damage, [x for x in rows.taken if x.entry], rows.end)
    killed, combat = dict(fight.killed), {}
    if ours.q("select 1 from sqlite_master where name='creature_combat'"):
        for guid, a, b, how in ours.q("select u.guid, c.begin_ms, c.end_ms, c.end_by from creature_combat c join unit u on u.id=c.unit "
                                      "where c.run_id=? and c.instance_id=? and c.begin_ms between ? and ? order by c.begin_ms", run, instance, lo, hi):
            combat.setdefault(guid, second(a))
            if how in OVER and b is not None and b <= hi:
                killed.setdefault(guid, second(b))
    begun, casts = [], []
    for t, _, kind, d in ours.kind_rows("Combat", "timeline", ("enemy_cast_begin", "enemy_cast"), lo, hi, run):
        if d.get("instance_id") == instance:
            (begun if kind == "enemy_cast_begin" else casts).append((second(t), d.get("caster_entry"), d.get("spell")))
    aims = Counter(d.get("target_entry") for g in key.members for _, _, _, d in MC.dedupe_casts(MC.our_casts(P, g, lo, hi, ("rotation", "heal", "cooldown", "kick", "item")))
                   if d.get("target_entry"))
    hits = our_hits(db, key, rows)
    ended = {e.encounter for e in rows.encounters if e.result == "kill"}
    units = struck(layout, fight, rows.damage, hits, killed, ended)
    chains = P.chains()
    begins = sorted((second(c["begin"]), i) for i, c in chains.items() if c["begin"] is not None)

    def stand_of(g, _):
        held = Counter(next((i for b, i in reversed(begins) if b <= c[0] + .5), None) for c in g["creatures"])
        stand = (chains.get(held.most_common(1)[0][0]) or {}).get("stand")
        return second(stand) if stand is not None and second(stand) >= g["creatures"][0][0] else None
    return dict(label=label, log=False, level=key.level, members={m: dict(spec=p["spec"], role=p["role"]) for m, p in key.members.items()}, units=units, begun=begun,
                casts=casts, summons={}, combat=combat, aims=dict(aims), dealt={}, spells={}, names={}, notes=[],
                places=by_place(layout, places.key_bounds(layout, rows, fight), fight, units, hits, [t for t, _ in rows.died], stand_of, False, rows.end))


# ---------------------------------------------------------------- counting

def one_log_a_fight(logs):
    """(the logs without a second upload of a key already read, notes)."""
    out, notes = [], []
    for s in logs:
        same = next((x for x in out if x["twin"][0] == s["twin"][0] and abs(x["twin"][1] - s["twin"][1]) < TWIN_S * 1000), None)
        if same:
            notes.append(f"log {s['label']} is the key of log {same['label']} and is left out")
        else:
            out.append(s)
    return out, notes


def settle(sides, known, name):
    """Gives every creature `appear` and `how` ("summon", "cast", or "~": approximate, its first blow), and the creatures of an entry that has
    a `~` their first blow as `appear`. `known`: {entry: the spells that summon it}; a cast of another id with such a spell's name is it too.
    Returns {entry: seconds between the summon event and the cast that would stand for it, of each creature with both}."""
    apart, spells, rough = defaultdict(list), {entry: {name(s) for s in ids} for entry, ids in known.items()}, set()
    for side in sides:
        casts = defaultdict(list)
        for t, _, spell in side["casts"]:
            casts[name(spell)].append(t)
        for key, u in side["units"].items():
            seen = min(u["first"], side["combat"].get(key, u["first"])) + SAME_S
            cast = max((t for s in spells.get(u["entry"], ()) for t in casts[s] if seen - SUMMON_S <= t <= seen), default=None)
            event = side["summons"].get(key, (None,))[0]
            if event is not None and cast is not None:
                apart[u["entry"]].append(event - cast)
            u["appear"], u["how"] = (event, "summon") if event is not None else (cast, "cast") if cast is not None else (u["first"], "~")
            u["appear"] = min(u["appear"], u["first"])
            if u["how"] == "~":
                rough.add(u["entry"])
    for side in sides:
        for u in side["units"].values():
            if u["entry"] in rough:
                u["appear"] = u["first"]
    return apart


def lives_of(sides, entry):
    """[(side, creature)] of the killed creatures of an entry."""
    return [(s, u) for s in sides for u in s["units"].values() if u["entry"] == entry and u["died"] is not None and u["died"] >= u["appear"]]


def first_blows(lives):
    """{column: seconds from the appearance} of the tank, the first damage dealer, the last one where all struck, the healer; and the
    dealers that struck a creature, of those in the party."""
    out, struck_by, dealers = defaultdict(list), 0, 0
    for s, u in lives:
        at = defaultdict(list)
        for m, p in s["members"].items():
            at[p["role"]].append(u["at"].get(m))
        for role in ROLES:
            hit = [t - u["appear"] for t in at[role] if t is not None]
            if hit:
                out[role].append(min(hit))
            if role == "dps":
                struck_by, dealers = struck_by + len(hit), dealers + len(at[role])
                if hit and len(hit) == len(at[role]):
                    out["all"].append(max(hit))
    return out, struck_by / dealers if dealers else None


def by_spec(lives):
    """{spec: (lives, damage a second on the creature, share of the party's damage on it, share of the member's own damage from its first blow
    to its death)}, over the summed lives of the parties that hold the specialization."""
    acc = defaultdict(lambda: [0, 0.0, 0, 0, 0])
    for s, u in lives:
        party = sum(u["by"].values())
        for m, p in s["members"].items():
            row = acc[p["spec"]]
            for i, v in enumerate((1, u["died"] - u["appear"], u["by"].get(m, 0), party, u["own"].get(m, 0))):
                row[i] += v
    return {spec: (n, d / secs if secs else None, d / party if party else None, d / own if own else None) for spec, (n, secs, d, party, own) in acc.items()}


def measure(sides, entry, bars):
    """What a creature entry does on one side. `bars`: {name: ids} of its spells with a cast bar; a cast is finished when its `cast` row is there."""
    lives, runs = lives_of(sides, entry), len(sides)
    units = [u for s in sides for u in s["units"].values() if u["entry"] == entry]
    n = len(units)
    per = lambda rows: {b: sum(e == entry and sp in ids for s in sides for _, e, sp in s[rows]) / n if n else None for b, ids in bars.items()}  # noqa: E731
    damage = [sum(u["by"].values()) for _, u in lives]
    long = [(d, u["died"] - u["appear"]) for d, (_, u) in zip(damage, lives) if u["died"] - u["appear"] >= SHORT_S]
    firsts, dealers = first_blows(lives)
    return dict(n=n, a_run=n / runs if runs else 0, killed=len(lives), known=sum(u["how"] != "~" for u in units), life=[u["died"] - u["appear"] for _, u in lives],
                hit=[u["died"] - u["first"] for _, u in lives], damage=damage, dps=[d / t for d, t in long], finished=per("casts"), begun=per("begun"), firsts=firsts,
                dealers=dealers, aims=sum(s["aims"].get(entry, 0) for s in sides) / n if n else None, specs=by_spec(lives),
                seconds=sum((u["died"] if u["died"] is not None else max(u["at"].values(), default=u["first"])) - u["appear"] for u in units))


def creatures(logs, keys, name):
    """{entry: {log, ours, bars, rate, worth}}: `dealt` the damage a second it deals to the party in the logs, `worth` the damage of a
    finished cast of each cast-bar spell there."""
    bars = defaultdict(lambda: defaultdict(set))
    for s in (*logs, *keys):
        for _, entry, spell in s["begun"]:
            bars[entry][name(spell)].add(spell)
    out = {}
    for entry in {u["entry"] for s in (*logs, *keys) for u in s["units"].values()}:
        mine = dict(sorted(bars[entry].items())) if entry in bars else {}
        x = dict(log=measure(logs, entry, mine), ours=measure(keys, entry, mine), bars=mine)
        dealt = Counter()
        for s in logs:
            for spell, amount in s["dealt"].get(entry, {}).items():
                dealt["melee" if spell in MELEE else name(spell)] += amount
        x["dealt"] = sum(dealt.values()) / x["log"]["seconds"] if x["log"]["seconds"] else 0
        x["worth"] = {b: dealt[b] / (x["log"]["finished"][b] * x["log"]["n"]) if x["log"]["finished"][b] else 0 for b in mine}
        out[entry] = x
    return out


def behind(x):
    """[(spec, log's row, our row)] of the specializations on both sides whose damage a second on the creature is below the logged one's,
    the furthest first."""
    a, b = x["log"]["specs"], x["ours"]["specs"]
    got = [(s, a[s], b[s]) for s in a if s in b and a[s][0] >= MIN_LIVES and b[s][0] >= MIN_LIVES and (a[s][1] or 0) > (b[s][1] or 0)]
    return sorted(got, key=lambda r: r[2][1] - r[1][1])


def ranked(found):
    """[(weight, entry, extra seconds)]: the creatures killed MIN_LIVES times on either side that live longer with us."""
    out = []
    for entry, x in found.items():
        if min(x["log"]["killed"], x["ours"]["killed"]) < MIN_LIVES:
            continue
        extra = MC.med(x["ours"]["life"]) - MC.med(x["log"]["life"])
        if extra > 0:
            casts = sum(max(0, x["ours"]["finished"][b] - x["log"]["finished"][b]) * x["worth"][b] for b in x["bars"])
            out.append((x["ours"]["a_run"] * (extra * x["dealt"] + casts), entry, extra))
    return sorted(out, key=lambda r: (-r[0], -r[2], r[1]))


def kill_order(logs, keys, place):
    """[{entry, log, ours (seconds after the stand), log_life, ours_life, log_n, ours_n (kills a run), log_rank, ours_rank, apart}], the largest difference first.
    A rank is the place of the entry's median in the order of its side, over the entries killed there in half its runs or more."""
    seconds, runs, held, lives = [], [], [], []
    for sides in (logs, keys):
        rows = [(s, p["killed"]) for s in sides for p in s["places"] if p["place"] == place and p["killed"]]
        by, present, life = defaultdict(list), Counter(), defaultdict(list)
        for s, killed in rows:
            present.update({e for e, _, _ in killed})
            for e, t, key in killed:
                by[e].append(t)
                life[e].append(s["units"][key]["died"] - s["units"][key]["appear"])
        lives.append(life)
        order = sorted((e for e in by if 2 * present[e] >= len(rows)), key=lambda e: (MC.med(by[e]), e))
        seconds.append(by)
        runs.append(len(rows))
        held.append({e: i for i, e in enumerate(order, 1)})
    out = []
    for e in seconds[0].keys() | seconds[1].keys():
        a, b = (by.get(e, []) for by in seconds)
        out.append(dict(entry=e, log=a, ours=b, log_life=lives[0].get(e, []), ours_life=lives[1].get(e, []), log_n=len(a) / runs[0] if runs[0] else None, ours_n=len(b) / runs[1] if runs[1] else None, log_rank=held[0].get(e),
                        ours_rank=held[1].get(e), apart=MC.med(b) - MC.med(a) if a and b else None))
    return sorted(out, key=lambda r: (r["apart"] is None, -abs(r["apart"] or 0), r["entry"])), runs


# ---------------------------------------------------------------- the tables

def spread(values, scale=1, digits=1):
    """The median and the quartiles as text."""
    v = sorted(x / scale for x in values if x is not None)
    if not v:
        return "-"
    if len(v) == 1:
        return f"{v[0]:.{digits}f}"
    a, b, c = statistics.quantiles(v, n=4, method="inclusive")
    return f"{b:.{digits}f} ({a:.{digits}f}-{c:.{digits}f})"


def share(v):
    return "-" if v is None else f"{v:.0%}"


def thousand(v):
    return "-" if v is None else f"{v / 1000:.{0 if v >= 9950 else 1}f}"


def rate(v):
    return None if v is None else f"{v:.2f}"


def sections(logs, keys, known, notes, top):
    spell_names = {i: n for s in logs for i, n in s["spells"].items()}
    spells = MC.Spells(extra={int(i): n for i, n in spell_names.items()})
    names = {i: n for s in logs for i, n in s["names"].items() if n}
    label = lambda e: f"{names.get(e, 'creature')} {e}"  # noqa: E731
    apart = settle((*logs, *keys), known, spells.name)
    found = creatures(logs, keys, spells.name)
    levels = lambda sides: ", ".join(f"{n} of +{v}" for v, n in sorted(Counter(s["level"] for s in sides).items(), key=lambda x: str(x[0])))  # noqa: E731
    out = []

    sec = MC.Section("kills", "Kills: the creatures that live longer with us, by what their extra life costs")
    sec.sources += [f"logs ({levels(logs)}): " + ", ".join(s["label"] for s in logs), f"ours ({levels(keys)}): " + ", ".join(s["label"] for s in keys),
                    "life s: from the appearance to the death, the median and the quartiles, of the killed ones; ~: approximate, from the first blow on it or by it on both sides",
                    "read from: DamageDone, DamageTaken and Deaths of the whole fight, summon events, Casts/Enemies; ours damage_done, damage_taken, creature_combat, "
                    "Combat.timeline.enemy_cast_begin and enemy_cast. Pets count for their owner, damage thrown back at a creature is left out",
                    "weight a key, thousands of damage: our creatures a key x (extra seconds x the damage a second the creature deals to the party in the logs, all its "
                    "spells, + its extra finished casts a life x the damage of a finished one in the logs)",
                    "furthest below: damage a second on the creature, thousands, over its lives, ours of the log's; in brackets the share of the member's own damage from the creature's first blow to its death"]
    rows = []
    for i, (weight, e, extra) in enumerate(ranked(found)[:top], 1):
        x = found[e]
        casts = "; ".join(f"{b} {x['log']['finished'][b]:.2f}/{x['ours']['finished'][b]:.2f}" for b in x["bars"]) or "-"
        worst = "; ".join(f"{s} {thousand(b[1])} of {thousand(a[1])} ({share(b[3])} of {share(a[3])})" for s, a, b in behind(x)[:SPECS_SHOWN]) or "-"
        mark = "" if all(v["known"] == v["n"] for v in (x["log"], x["ours"])) else "~"
        rows.append([i, label(e), f"{x['ours']['a_run']:.1f}", mark + spread(x["log"]["life"]), mark + spread(x["ours"]["life"]), f"{extra:.1f}", thousand(x["dealt"]), casts, thousand(weight), worst])
    sec.table("Ranked", ["#", "creature", "ours a key", "life s log", "ours", "extra s", "deals k/s", "finished casts a life, log/ours", "weight k", "furthest below the logged ones"], rows)
    sec.notes += notes + [n for s in (*logs, *keys) for n in s["notes"]]
    sec.notes.append(f"not ranked: a creature killed fewer than {MIN_LIVES} times on either side. A cast whose spell deals no damage of its own name adds nothing to the weight; its count stands beside it")
    out.append(sec)

    sec = MC.Section("kills-stage", "By place: damage, the way to the stand, deaths")
    sec.sources += ["damage a second, thousands: all damage on creatures from the place's first blow to the next place's, over the seconds with a blow (gaps up to 5 s closed); "
                    "the damage on a gather dragged into the next place's fight counts there",
                    "to the stand: from the last kill before the place's first blow (the first place: the key's start) to the stand (a log: where its tank first stands near where the gather dies; "
                    "ours: the chain's `stand` row, `-` without one); a boss: to the first blow on it. Deaths: Deaths/Friendlies; death.died; those of all runs over the runs"]
    order = list(dict.fromkeys(p["place"] for s in sorted((*logs, *keys), key=lambda s: -len(s["places"])) for p in s["places"]))
    if keys and logs:
        full = max((*logs, *keys), key=lambda s: len(s["places"]))["places"]
        order.sort(key=lambda n: next((i for i, p in enumerate(full) if p["place"] == n), len(full)))
    rows = []
    for name in order:
        a, b = ([p for s in sides for p in s["places"] if p["place"] == name] for sides in (logs, keys))
        stood = lambda v: spread([p["to_stand"] for p in v])  # noqa: E731
        rows.append([name, len(a), len(b), spread([p["dps"] for p in a], 1000, 0), spread([p["dps"] for p in b], 1000, 0), stood(a), stood(b),
                     *[f"{sum(p['deaths'] for p in v)}/{len(v)}" if v else "-" for v in (a, b)]])
    sec.table("Places", ["place", "logs", "keys", "damage k/s log", "ours", "s to the stand log", "ours", "deaths log", "ours"], rows)
    out.append(sec)

    sec = MC.Section("kills-order", "Kill order of each gather")
    sec.sources.append("seconds from the stand to the kill, over every creature of the entry; order: the entry's place by its median among the entries killed in half the runs of its side or more; "
                       "a negative second is before the stand. The largest difference first")
    for name in order:
        got, runs = kill_order(logs, keys, name)
        if got:
            sec.table(f"{name} ({runs[0]} logs, {runs[1]} keys)", ["creature", "order log", "ours", "kills a run log", "ours", "s after the stand log", "ours", "later with us", "life s log", "ours"],
                      [[label(r["entry"]), r["log_rank"], r["ours_rank"], *[None if r[k] is None else f"{r[k]:.1f}" for k in ("log_n", "ours_n")], spread(r["log"]), spread(r["ours"]),
                        None if r["apart"] is None else f"{r['apart']:+.1f}", spread(r["log_life"]), spread(r["ours_life"])] for r in got])
    out.append(sec)

    sec = MC.Section("kills-creatures", "Every creature: its life, its casts and who damages it")
    sec.sources += ["count: the creatures a party struck; killed: of them, those that died (the rest despawned, were left or outlived the key) and that the seconds are read from",
                    "appears by: a summon event of the log or its summoner's cast, for so many of the creatures; ~: approximate for the rest, or for all, "
                    "and every creature of the entry then counts from the first blow on it or by it, on both sides",
                    "aimed: the members' casts that name such a creature, a creature; it says nothing of area damage, cleave, pets or damage over time",
                    "cast-bar spells: every spell of the creature with a begincast (a log) or enemy_cast_begin row (ours); finished: its cast row"]
    everyone = sorted(found, key=lambda e: (-max(found[e]["log"]["a_run"], found[e]["ours"]["a_run"]), e))
    said = lambda v: "-" if not v["n"] else "~" if not v["known"] else f"{v['known']}/{v['n']}" + (" ~" if v["known"] < v["n"] else "")  # noqa: E731
    lives, blows, casts, specs = [], [], [], []
    for e in everyone:
        a, b = found[e]["log"], found[e]["ours"]
        lives.append([label(e), *[f"{v['a_run']:.1f}" for v in (a, b)], *[f"{v['killed']}/{v['n']}" for v in (a, b)], said(a), said(b), spread(a["life"]), spread(b["life"]),
                      spread(a["hit"]), spread(b["hit"]), spread(a["damage"], 1000, 0), spread(b["damage"], 1000, 0), spread(a["dps"], 1000, 0), spread(b["dps"], 1000, 0)])
        blows.append([label(e), *[spread(v["firsts"][r]) for r in ("tank", "dps", "all", "healer") for v in (a, b)], share(a["dealers"]), share(b["dealers"]), rate(a["aims"]), rate(b["aims"])])
        casts += [[label(e), s, rate(a["begun"][s]), rate(b["begun"][s]), rate(a["finished"][s]), rate(b["finished"][s]), thousand(found[e]["worth"][s])] for s in found[e]["bars"]]
        for s in sorted(a["specs"].keys() | b["specs"].keys()):
            x, y = a["specs"].get(s, (0, None, None, None)), b["specs"].get(s, (0, None, None, None))
            specs.append([label(e), s, x[0], y[0], thousand(x[1]), thousand(y[1]), share(x[2]), share(y[2]), share(x[3]), share(y[3])])
    sec.table("Life, seconds; damage on it, thousands", ["creature", "a run log", "ours", "killed log", "ours", "appears by log", "ours", "appearance to death log", "ours", "first blow to death log",
                                                         "ours", "damage on it log", "ours", "party k/s log", "ours"], lives)
    sec.table("First damage on it, seconds from its appearance", ["creature", "tank log", "ours", "first dealer log", "ours", "last dealer, all struck log", "ours", "healer log", "ours",
                                                                  "dealers that struck log", "ours", "aimed log", "ours"], blows)
    sec.table("Its cast-bar spells, a creature", ["creature", "spell", "begun log", "ours", "finished log", "ours", "damage k of a finished one, logs"], casts)
    sec.table("Damage on it by specialization, over its killed lives", ["creature", "spec", "lives log", "ours", "k/s log", "ours", "of the party's log", "ours", "of its own log", "ours"], specs)
    if apart:
        sec.notes.append("seconds from the summoner's cast, which stands for a summon event where a log or key has none, to the event, of the creatures with both: "
                         + "; ".join(f"{label(e)} {spread(v, digits=2)}, {len(v)} creatures, {max(v, key=abs):.2f} the farthest" for e, v in sorted(apart.items())))
    out.append(sec)
    return out


# ---------------------------------------------------------------- the inputs

def stored_logs(layout, levels, around):
    """The stored runs of the dungeon with a log at the keys' levels or `around` of one."""
    return [str(d["run_id"]) for d in MC.stored_runs() if (MC.MPLUS_STORE / layout.reference / f"{d['run_id']}.json").is_file() and (d.get("wcl") or {}).get("report")
            and any(abs(d.get("mythic_level", 0) - v) <= around for v in levels)]


def collect(specs, refs=None, dungeon=None, party=None, level=None, around=AROUND, cache=None, gather_min=8):
    """(logs, keys, {creature entry: the spells that summon it} by every stored log of the dungeon, notes): every key of the archives and every log of `refs`, else the stored ones of about their level, read in parallel."""
    cache, found, notes = str(cache or MC.runtime_root() / "cache" / "warcraftlogs"), [], []
    for spec in specs:
        try:
            db = arc.Archive(spec, MC.runtime_root())
        except (arc.ArchiveError, RuntimeError) as e:
            raise MC.Fail(str(e))
        found += [(db, k) for k in db.keys(MC.SPEC_NAMES) if (not party or k.label in party) and (not level or k.level == level)]
    if not found:
        raise MC.Fail("no keystone of the archives matches")
    path = timeline.data_file([k for _, k in found], dungeon)
    layout = places.Layout(Path(path))
    found = [(db, k) for db, k in found if k.challenge_mode == layout.mode]
    wanted = list(dict.fromkeys(MC.run_id_of(r) for r in refs)) if refs else stored_logs(layout, {k.level for _, k in found}, around)
    many = len({db.label for db, _ in found}) > 1
    MC.WclCache(cache)      # the index of the cache is written once, before the processes read it
    with ProcessPoolExecutor(os.cpu_count() or 4, mp_context=multiprocessing.get_context("fork")) as pool:
        jobs = [pool.submit(read_key, str(db.path), k.run, k.instance, str(path), f"{db.label} {k.label}" if many else k.label) for db, k in found]
        logs = []
        for run, job in [(run, pool.submit(read_log, run, str(path), cache, gather_min)) for run in wanted]:
            try:
                logs.append(job.result())
            except MC.Fail as e:
                if refs:
                    raise
                notes.append(f"log {run} is not read: {e}")
        keys, known = [j.result() for j in jobs], defaultdict(set)
        others = [d for d in stored_logs(layout, [0], 99) if d not in wanted]
        for job in [pool.submit(read_spells, run, cache) for run in dict.fromkeys([*wanted, *others])]:
            try:
                for entry, spell in job.result():
                    known[entry].add(spell)
            except MC.Fail:      # a stored run without a cached page names no summons
                pass
    if not logs:
        raise MC.Fail("no stored log to compare these keys with: " + "; ".join(notes or [f"none within {around} levels"]))
    logs, twins = one_log_a_fight(logs)
    return logs, keys, dict(known), notes + twins
