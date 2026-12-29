"""How full a healer keeps its party, each key beside the log its route was read from: the members' health over the seconds in combat, how long
a member stays hurt and who brings it back, what the healer does while somebody is hurt, and the blows that lead to a death.

A log's health is that of its events that carry hit points; between two of them it stands. Ours is the `member_sample` rows with the health
beside every hit and heal. Both are read into the same frames (`log_rows`, `key_rows`) and counted by one rule (`plan`). `MC` is the
mplus-compare module, set by whoever loads this one.
"""
import bisect
from collections import Counter, defaultdict

import frames
import polars as pl
import sides
import timeline
from frames import shared
from polars import col, lit, when

MC = None
STEP_S = 0.25
GCD_S = 1.2          # an instant fills this much, a cast its bar when that is longer
HURT, WHOLE = 80, 95     # an episode begins with a hit that takes a member under the first and ends at the second
LOW = 25                 # a near death
AHEAD_S = 4              # the damage a hurt member takes this long after a damage cast begins
GAP_S, SERIES_S = 3, 12  # the blows of a series follow each other at most the first apart, over at most the second
NEAR_S = 1.2             # samples of a moving healer
MADE_S = 0.35            # a heal made by a cast lands this soon after it
BEFORE_S = (4, 2, 1, 0.3)  # full so many seconds before its death, would the member live
STEPS = ("full", "under 90", "under 70", "under 50")
DOING = ("heal", "damage", "other cast", "broken cast", "nothing, moving", "nothing, standing")
STATES = ("all at 90 and more", "lowest 70 to 90", "lowest 50 to 70", "lowest under 50")


def value(track, t):
    """The last value of [(t, value)] at or before t."""
    i = bisect.bisect_right(track, t, key=lambda r: r[0])
    return track[i - 1][1] if i else None


# ---------------------------------------------------------------- reading

INT, FLOAT = pl.Int64, pl.Float64
# the rows of a side. `seq`, `idx` and `ci` are the places of a row among its side's; `src` says which rows a health value stands beside
ROWS = {"health": dict(member=INT, t=FLOAT, v=FLOAT, src=INT, seq=INT), "taken": dict(t=FLOAT, member=INT, amount=FLOAT, spell=INT),
        "healed": dict(t=FLOAT, own=INT, member=INT, spell=INT, eff=FLOAT, over=FLOAT), "times": dict(t=FLOAT), "hurts": dict(spell=INT),
        "moving": dict(t=FLOAT, moves=pl.Boolean), "casts": dict(a=FLOAT, b=FLOAT, spell=INT, target=INT, broken=pl.Boolean, ci=INT),
        "made": dict(t=FLOAT, spell=INT), "most": dict(member=INT, most=FLOAT)}


def fights_of(times, part):
    """(part, a, b) of the stretches in combat: seconds with a blow, gaps up to COMBAT_GAP_S closed, that last COMBAT_MIN_S or more."""
    x = times.select(*part, t=col("t").cast(INT)).unique().sort(*part, "t")
    begins = (col("t") - col("t").shift(1).over(part, order_by="t") > MC.COMBAT_GAP_S).fill_null(True) if part else (col("t") - col("t").shift(1) > MC.COMBAT_GAP_S).fill_null(True)
    x = x.with_columns(run=begins.cum_sum().over(part, order_by="t"))
    return x.group_by(*part, "run").agg(a=col("t").min(), b=col("t").max()).filter(col("b") - col("a") >= MC.COMBAT_MIN_S).select(*part, "a", "b")


def cast_pairs(abilities):
    """The casts [start, end, spell, target, broken] of a logged healer from its cast events in order: a begun cast ends with the cast of its spell, or is
    broken by the next one begun."""
    def paired(events):
        casts, open_ = [], None
        for kind, t, spell, target, made in events.iter_rows():
            if kind == "cast" and made:
                open_ = None if open_ and open_[1] == spell else open_
                continue
            if kind == "begincast":
                if open_:
                    casts.append([open_[0], min(t, open_[0] + GCD_S), open_[1], open_[2], True])
                open_ = (t, spell, target)
            elif open_ and open_[1] == spell:
                casts.append([open_[0], t, spell, target or open_[2], False])
                open_ = None
            elif not (casts and spell != casts[-1][2] and t - casts[-1][0] <= timeline.WITH_S and abilities.get(spell) == abilities.get(casts[-1][2])):
                casts.append([t, t, spell, target, False])   # a spell of the same name beside it is the one it triggers
        return pl.DataFrame([(*c, i) for i, c in enumerate(casts)], schema=ROWS["casts"], orient="row")
    return paired


def log_rows(side):
    """{name: LazyFrame of ROWS} of one log's side; `side["healer"]` is set."""
    r = side["ref"]
    players, owner, (_, abilities) = r.players(), r.owner(), r.master()
    healer = side["healer"] = next(iter(r.by_role("healer")), None)
    seen = lambda c: col(c).is_in(list(players)).fill_null(False)  # noqa: E731
    second = frames.seconds(col("ts") - r.zero_ms)
    names = dict(t=("timestamp", INT), ts=("timestamp", INT), kind=("type", pl.String), source=("sourceID", INT), target=("targetID", INT), spell=("abilityGameID", INT),
                 amount=("amount", INT), overkill=("overkill", INT), overheal=("overheal", INT))
    events = lambda found, *fields: timeline.table(found, {n: names[n] for n in ("ts", "kind", *fields)})  # noqa: E731
    owners = pl.LazyFrame({"source": list(owner), "owner": list(owner.values())}, schema=dict(source=INT, owner=INT))
    places_ = {g: pl.DataFrame(r.positions().get(f"{g}.0", []) or None, schema=dict(t=FLOAT, x=FLOAT, y=FLOAT, facing=FLOAT, hp=FLOAT, top=FLOAT), orient="row", strict=False).lazy()
               for g in players}
    placed = pl.concat([x.with_columns(member=lit(g, INT)) for g, x in places_.items()]).filter(col("top") != 0)
    members = pl.LazyFrame({"member": list(players), "midx": range(len(players))}, schema=dict(member=INT, midx=INT))
    most = (members.join(placed.group_by("member").agg(most=timeline.median(col("top"))), on="member", how="left")
            .select("member", most=when(col("most") != 0).then("most").otherwise(1.0).fill_null(1.0))).pipe(shared)
    health = placed.select("member", "t", v=100 * col("hp") / col("top")).join(members, on="member").sort("midx", "t", "v")
    health = health.with_row_index("seq").select("member", "t", "v", src=lit(0, INT), seq=col("seq").cast(INT))

    hit = events(r.events("DamageTaken", "Friendlies"), "source", "target", "amount", "overkill", "spell").filter(col("kind") == "damage", seen("target")).with_columns(t=second).pipe(shared)
    taken = (hit.filter(col("amount") != 0).join(most, left_on="target", right_on="member")
             .select("t", member="target", amount=100 * (col("amount") + col("overkill").fill_null(0)) / col("most"), spell=col("spell").fill_null(0)))
    healed = (events(r.events("Healing", "Friendlies"), "source", "target", "amount", "overheal", "spell").filter(col("kind") == "heal", seen("target"))
              .join(owners, on="source", how="left").with_columns(own=when(seen("source")).then("source").otherwise("owner")).filter(col("own").is_not_null())
              .join(most, left_on="target", right_on="member")
              .select(t=second, own="own", member="target", spell="spell", eff=100 * col("amount").fill_null(0) / col("most"), over=100 * col("overheal").fill_null(0) / col("most")))
    struck = (events(MC.ref_damage_events(r, None, None), "source", "target", "spell").filter(col("kind") == "damage", ~seen("target")).join(owners, on="source", how="left")
              .with_columns(t=second).pipe(shared))
    hurts = struck.filter((col("source") == healer) | (col("owner") == healer)).select("spell").unique()
    times = pl.concat([hit.filter(~seen("source")).select("t"), struck.select("t")])

    made = pl.LazyFrame(sorted(timeline.made_of(r)), schema=dict(ts=INT, source=INT, spell=INT), orient="row").unique().with_columns(made=lit(True))
    cast = (events(r.events("Casts", "Friendlies"), "source", "target", "spell")
            .filter(col("source") == healer, col("kind").is_in(["begincast", "cast"]), ~col("spell").is_in([*MC.NOT_A_CAST, *timeline.MELEE]).fill_null(False))
            .join(made, on=["ts", "source", "spell"], how="left", nulls_equal=True, maintain_order="left").sort("seq")
            .select("kind", t=second, spell="spell", target=when(seen("target")).then("target"), made=col("made").fill_null(False)))
    casts = frames.deferred(cast, cast_pairs(abilities), pl.Schema(ROWS["casts"]))
    at = places_.get(healer, pl.LazyFrame(schema=dict(t=FLOAT, x=FLOAT, y=FLOAT))).select("t", "x", "y").with_row_index("n")
    moving = (at.with_columns(dt=col("t").shift(-1, fill_value=None) - col("t"), dx=col("x").shift(-1) - col("x"), dy=col("y").shift(-1) - col("y"), next=col("t").shift(-1))
              .filter(col("dt").is_between(0.2, 3))
              .select(t=(col("t") + col("next")) / 2, moves=(col("dx") * col("dx") + col("dy") * col("dy")).sqrt() / col("dt") > 2))
    spec = players.get(healer, {}).get("spec")
    free = side["freed"].filter(col("member") == healer, col("spell").is_in(list(timeline.MADE.get(spec, {})))).select("t", "spell")
    return {"health": health, "taken": taken, "healed": healed, "times": times, "hurts": hurts, "moving": moving, "casts": casts, "made": free, "most": most}


def probe(parties):
    """Fails as a query of the tables does where an archive lacks one."""
    for P in parties:
        for sql in ("select t, guid, hp, max_hp, flags from member_sample limit 0",
                    "select t, guid, health_removed, overkill, hp, max_hp, spell, source from damage_taken limit 0",
                    "select d.t, d.guid, u.name, d.spell, d.amount, d.effective, d.absorbed, d.target_hp, d.target_max_hp from heal_done d join unit u on u.id=d.target limit 0",
                    "select t, guid, spell from damage_done limit 0"):
            P.db.q(sql)


def key_rows(keys):
    """{name: LazyFrame of ROWS with `k`, the key's place among `keys`} of keys as `timeline.key_side` has them; their `healer` is set."""
    # the rows here are of the archive's party of the key and timed from its start, which the key's own start may miss by a millisecond
    found = {db: db.parties() for db in {s["party"].db: None for s in keys}}
    parties = tuple(next(p for p in found[s["party"].db] if (p.run, p.instance) == (s["party"].run, s["party"].instance)) for s in keys)
    for s, P in zip(keys, parties):
        s["healer"] = next(iter(P.by_role("healer")), None)
    probe(parties)
    spans = {i: (P.start, P.start + int(s["end"] * 1000)) for i, (s, P) in enumerate(zip(keys, parties))}
    K = pl.LazyFrame({"party": range(len(keys)), "start": [P.start for P in parties], "healer": [s["healer"] for s in keys]}, schema=dict(party=INT, start=INT, healer=INT))
    M = pl.LazyFrame([(i, g, P.members[g]["name"]) for i, P in enumerate(parties) for g in P.members], schema=dict(party=INT, member=INT, name=pl.String), orient="row")
    second = lambda c: frames.seconds(c - col("start"))  # noqa: E731
    timed = lambda x: x.join(K, on="party", how="left", maintain_order="left").rename({"party": "k"})  # noqa: E731
    rows = lambda x, shape: timed(x).with_columns(t=second(col("t"))).select("k", *shape)  # noqa: E731
    read = lambda make, shape: timeline.queried(parties, spans, make, shape).with_row_index("seq").with_columns(col("seq").cast(INT))  # noqa: E731

    samples = read(lambda P, mine: f"select t, guid, hp, max_hp, flags, spell from member_sample where {mine} order by t",
                   dict(t=INT, guid=INT, hp=INT, max_hp=INT, flags=INT, spell=INT))
    samples = timed(samples).with_columns(ms="t", t=second(col("t"))).pipe(shared)
    hit = read(lambda P, mine: f"select t, guid, health_removed, overkill, hp, max_hp, spell, source from damage_taken where {mine} order by t",
               dict(t=INT, guid=INT, health_removed=INT, overkill=INT, hp=INT, max_hp=INT, spell=INT, source=INT))
    hit = timed(hit).with_columns(t=second(col("t"))).pipe(shared)

    def heals(P, _):
        i = parties.index(P)
        guids = ", ".join(str(int(g)) for g in P.members)
        return ("select d.t as t, d.guid as guid, u.name as target, d.spell as spell, d.amount as amount, d.effective as effective, d.absorbed as absorbed, "
                "d.target_hp as hp, d.target_max_hp as max_hp from heal_done d join unit u on u.id=d.target "
                f"where d.guid in ({guids}) and d.run_id={int(P.run)} and d.t between {int(spans[i][0])} and {int(spans[i][1])} order by d.t")
    heal = read(heals, dict(t=INT, guid=INT, target=pl.String, spell=INT, amount=INT, effective=INT, absorbed=INT, hp=INT, max_hp=INT))
    heal = (timed(heal).join(M.select(k="party", target="name", to="member"), on=["k", "target"], how="inner").filter(col("max_hp") != 0)
            .with_columns(t=second(col("t"))).pipe(shared))
    done = read(lambda P, mine: f"select guid, t, spell from damage_done where {mine}", dict(guid=INT, t=INT, spell=INT))
    done = timed(done).with_columns(t=second(col("t"))).pipe(shared)

    hurt = hit.filter(col("health_removed") != 0, col("max_hp") != 0)
    taken = hurt.select("k", "t", member="guid", amount=100 * (col("health_removed") + col("overkill").fill_null(0)) / col("max_hp"), spell=col("spell").fill_null(0))
    healed = heal.select("k", "t", own="guid", member="to", spell=col("spell").fill_null(0), eff=100 * col("effective").fill_null(0) / col("max_hp"),
                         over=100 * pl.max_horizontal(lit(0, INT), col("amount").fill_null(0) - col("absorbed").fill_null(0) - col("effective").fill_null(0)) / col("max_hp"))
    of_sample = samples.filter(col("max_hp") != 0)
    health = pl.concat([of_sample.select("k", member="guid", t="t", v=100 * col("hp") / col("max_hp"), src=lit(0, INT), seq="seq"),
                        hurt.select("k", member="guid", t="t", v=100 * col("hp") / col("max_hp"), src=lit(1, INT), seq="seq"),
                        heal.select("k", member="to", t="t", v=100 * col("hp") / col("max_hp"), src=lit(2, INT), seq="seq")])
    most = of_sample.group_by("k", member="guid").agg(most=col("max_hp").max().cast(FLOAT))
    moving = samples.filter(col("guid") == col("healer")).select("k", "t", moves=(col("flags") & 2) != 0)
    hurts = done.filter(col("guid") == col("healer")).select("k", "spell").unique()
    times = pl.concat([hit.filter(col("source") != 0).select("k", "t"), done.select("k", "t")])

    # the healer's casts: each as long as its cast bar stands in the samples
    bar = (samples.filter(col("guid") == col("healer"), (col("flags") & 24) != 0, col("spell").is_not_null())
           .with_columns(gap=col("ms") - col("ms").shift(1).over("k", order_by="seq"), other=col("spell") != col("spell").shift(1).over("k", order_by="seq"))
           .with_columns(run=((col("gap") > 1.2 * MC.SAMPLE_MS) | col("other")).fill_null(True).cum_sum().over("k", order_by="seq")))
    bar = bar.with_columns(last=col("ms").max().over("k", "run")).select("k", "seq", at="ms", bar="ms", barred="spell", last="last").sort("at", "k", "seq").drop("seq")

    sd = sides.Ours(parties)
    sd.whole = True
    wins = [(P, MC.Win(*spans[i])) for i, P in enumerate(parties)]
    healers = K.select("party", guid="healer")
    cast = sd.casts(wins, MC.ALL_SOURCES).join(healers, on=["party", "guid"], how="semi").filter(col("spell") != 0).with_columns(t=col("t").cast(INT))
    cast = sides.Ours.spaced(cast, ["party", "guid", "spell"], ["t", "rank", "nth", "id"], 350, 350).select(k="party", ms="t", spell="spell", name="target", rank="rank", nth="nth", id="id")
    cast = cast.pipe(shared)
    lost = (sd.read("events", wins).join(healers, on=["party", "guid"], how="semi").join(K.select("party", "start"), on="party")
            .filter(col("kind_of") == "rotation.cast_unverified", col("why").is_in(list(MC.LOST_CAST)), col("t") >= col("start"))
            .join(pl.LazyFrame({"party": list(spans), "end": [hi for _, hi in spans.values()]}, schema=dict(party=INT, end=INT)), on="party").filter(col("t") <= col("end"))
            .select(k="party", ms=col("t") - col("read_ms").fill_null(0), spell="spell", name="target", rank=lit(0, INT), nth="t", id="id"))
    casts = (pl.concat([cast.with_columns(broken=lit(False)), lost.with_columns(broken=lit(True))], how="diagonal_relaxed")
             .with_columns(at="ms").sort("at", "k", "broken", "rank", "nth", "id")
             .join_asof(bar, on="at", by="k", strategy="forward", check_sortedness=False)
             .with_columns(end=when((col("barred") == col("spell")) & (col("bar") - col("ms") <= 1.2 * MC.SAMPLE_MS)).then("last").otherwise("ms"))
             .join(K.select(k="party", start="start"), on="k").join(M.select(k="party", name="name", target="member"), on=["k", "name"], how="left"))
    casts = (casts.with_columns(ci=pl.int_range(pl.len()).over("k", order_by=["ms", "broken", "rank", "nth", "id"]), a=second(col("ms")),
                                                                                b=second(when(col("end") > col("ms")).then(col("end") + MC.SAMPLE_MS // 2).otherwise("ms")))
             .select("k", "a", "b", "spell", "target", "broken", "ci"))

    # a heal the healer's cast of a totem made: of the heals of one strike the first, within MADE_S of such a cast
    specs = pl.LazyFrame([(i, spell, maker) for i, s in enumerate(keys) for spell, makers in timeline.MADE.get(s["members"].get(s["healer"], {}).get("spec"), {}).items()
                          for maker in makers or ()], schema=dict(k=INT, spell=INT, maker=INT), orient="row")
    triggers = (cast.join(specs, left_on=["k", "spell"], right_on=["k", "maker"]).join(K.select(k="party", start="start"), on="k")
                .select("k", made="spell_right", at=second(col("ms")), trigger=second(col("ms"))))
    own = (healed.join(K.select(k="party", healer="healer"), on="k").filter(col("own") == col("healer"))
           .join(specs.select("k", "spell").unique(), on=["k", "spell"], how="semi").select("k", "spell", "t"))
    struck = timeline.walk(own, ["k", "spell"], ["t"], lambda prev: col("t") - prev("t") > MC.STRIKE_S, lambda last: col("t") - last("t") > MC.STRIKE_S)
    made = (struck.with_columns(at="t").sort("at").join_asof(triggers.sort("at"), on="at", by_left=["k", "spell"], by_right=["k", "made"], strategy="backward", check_sortedness=False)
            .filter(col("t") - col("trigger") <= MADE_S).select("k", "t", "spell"))
    return {"health": health, "taken": taken, "healed": healed, "times": times.select("k", "t"), "hurts": hurts, "moving": moving, "casts": casts, "made": made, "most": most}


def finish(rows):
    """The rows of `log_rows` or `key_rows` in the order `plan` and `listed` take them: `casts` cut at the next one's start, `taken` and `healed` in the order of
    their values."""
    part = ["k"] if "k" in rows["casts"].collect_schema().names() else []
    casts = rows["casts"].sort(*part, "a", "ci").drop("ci").with_row_index("ci").with_columns(col("ci").cast(INT))
    following = col("a").shift(-1)
    casts = casts.with_columns(next=following.over(part, order_by="ci") if part else following)
    casts = casts.with_columns(b=when(col("b") > col("next")).then(pl.max_horizontal("a", "next")).otherwise("b")).drop("next")
    ordered = lambda name, by: rows[name].sort(*part, *by).with_row_index("idx").with_columns(col("idx").cast(INT))  # noqa: E731
    return dict(rows, casts=casts, taken=ordered("taken", ("t", "member", "amount", "spell")), healed=ordered("healed", ("t", "own", "member", "spell", "eff", "over")),
                moving=rows["moving"].sort(*part, "t", "moves"))


def listed(side, got):
    """What `read_key` and `read_log` add to timeline's dictionary of a side."""
    health = defaultdict(list)
    for g, t, v, src, seq in got["health"].iter_rows():
        health[g].append((t, v))
    keep = lambda name, *cols: list(got[name].select(*cols).iter_rows())  # noqa: E731
    out = dict(healer=side["healer"], health={g: health[g] for g in (side["members"] if side["log"] else health)}, taken=keep("taken", "t", "member", "amount", "spell"),
               healed=keep("healed", "t", "own", "member", "spell", "eff", "over"), casts=[list(r) for r in keep("casts", "a", "b", "spell", "target", "broken")],
               hurts=set(got["hurts"]["spell"]), moving=keep("moving", "t", "moves"), most=defaultdict(int, got["most"].iter_rows()),
               fights=sorted(keep("fights", "a", "b")), made=keep("made", "t", "spell"))
    return out


def read(side, base, rows):
    """One side as `read_key` and `read_log` give it: timeline's dictionary of its frames `base` and this one's of `rows`, all read at once."""
    rows = finish(rows)
    rows["fights"] = fights_of(rows["times"], [])
    mine = {n: x.sort(*timeline.ORDERS[n], maintain_order=True) for n, x in base.items()}
    rows["health"] = rows["health"].sort("t", "src", "seq")
    got = frames.results({**{("base", n): x for n, x in mine.items()}, **{("own", n): x for n, x in rows.items()}})
    plain = timeline.listed(side, {n: got["base", n] for n in base})
    plain.update(listed(side, {n: got["own", n] for n in rows}))
    return plain


def read_log(selector, layout_path, cache_dir):
    side = timeline.log_side(selector, layout_path, cache_dir)
    return read(side, {**side["rows"], "freed": side["freed"]}, log_rows(side))


def read_key(path, run, instance, layout_path, label):
    side, base = timeline.one_key(path, run, instance, layout_path, label)
    return read(side, base, {n: x.drop("k") for n, x in key_rows([side]).items()})


def rows_of(sides_):
    """{name: LazyFrame with `s`, the side's place among `sides_`} of ROWS, the logs first."""
    n_logs = sum(s["log"] for s in sides_)
    keys = key_rows(sides_[n_logs:])
    of_logs = [log_rows(s) for s in sides_[:n_logs]]
    every = {}
    for name, shape in ROWS.items():
        parts = [x[name].with_columns(s=lit(i, INT)) for i, x in enumerate(of_logs)] + [keys[name].with_columns(s=col("k") + n_logs)]
        every[name] = pl.concat([x.select("s", *(col(c).cast(k) for c, k in shape.items())) for x in parts])
    rows = finish({n: x.rename({"s": "k"}) for n, x in every.items()})
    return {n: x.rename({"k": "s"}).pipe(shared) for n, x in rows.items()}


# ---------------------------------------------------------------- counting

def clamped(changes, key):
    """(key, low) of the health that starts full and takes the changes of each `key` in their order, never over full: its lowest value."""
    def walk(x):
        state = x.select(key).unique().with_columns(at=lit(100.0), low=lit(100.0))
        for step in x.sort(*key, "t", "change").with_columns(n=pl.int_range(pl.len()).over(key)).sort("n", maintain_order=True).partition_by("n", maintain_order=True):
            state = state.join(step.select(*key, "change"), on=key, how="left")
            state = state.with_columns(at=when(col("change").is_not_null()).then(pl.min_horizontal(lit(100.0), col("at") + col("change"))).otherwise("at"))
            state = state.with_columns(low=pl.min_horizontal("low", "at")).drop("change")
        return state.select(*key, "low")
    schema = {**{k: changes.collect_schema()[k] for k in key}, "low": FLOAT}
    return frames.deferred(changes, walk, pl.Schema(schema))


def plan(sides_, rows, spells, groups):
    """{name: LazyFrame} of every figure of the keys and logs, by part of the route (`all` holds the whole). `rows`: `rows_of` the sides; `groups`
    [(log, its keys)] as places among `sides_`."""
    name_of = timeline.named(spells)
    S = pl.LazyFrame([(i, s["healer"]) for i, s in enumerate(sides_)], schema=dict(s=INT, healer=INT), orient="row")
    M = pl.LazyFrame([(i, g, "healer" if g == s["healer"] else m["role"]) for i, s in enumerate(sides_) for g, m in s["members"].items()],
                     schema=dict(s=INT, member=INT, role=pl.String), orient="row")
    dead = pl.LazyFrame([(i, g, float(a), float(b)) for i, s in enumerate(sides_) for g, v in s["dead"].items() for a, b in v], schema=dict(s=INT, member=INT, a=FLOAT, b=FLOAT), orient="row")
    phases = pl.LazyFrame([(i, j, float(p["a"]), float(p["b"]), f"{p['place']}: {p['part']}") for i, s in enumerate(sides_) for j, p in enumerate(s["phases"])],
                          schema=dict(s=INT, pi=INT, a=FLOAT, b=FLOAT, part=pl.String), orient="row")

    def parted(x, t, key):
        """`x` (a row a `key`) with `part`, the phase of its second `t`, `-` outside every phase."""
        found = x.join_where(phases.rename({"s": "ps"}), col("s") == col("ps"), col("a") <= col(t), col(t) < col("b")).group_by(key).agg(part=col("part").sort_by("pi").first())
        return x.join(found, on=key, how="left").with_columns(col("part").fill_null("-"))

    def inside(x, spans, t, key):
        """The `key` of the rows of `x` whose second `t` lies in one of the spans (a, b) of their side."""
        return x.join_where(spans.rename({"s": "ps", "a": "from", "b": "to"}), col("s") == col("ps"), col("from") <= col(t), col(t) < col("to")).select(key).unique()

    def in_fights(x, t, key):
        return inside(x, fights, t, key)

    def of_dead(x, t, key):
        found = x.join(dead, on=["s", "member"]).filter(col("a") <= col(t), col(t) < col("b"))
        return found.select(key).unique()

    fights = fights_of(rows["times"], ["s"]).with_columns(col("a").cast(FLOAT), col("b").cast(FLOAT)).pipe(shared)
    health = rows["health"].with_columns(ord=pl.int_range(pl.len()).over("s", "member", order_by=["t", "src", "seq"]))
    # members in the order their first health value is read
    first = health.group_by("s", "member").agg(src=col("src").min(), seq=col("seq").filter(col("src") == col("src").min()).min())
    health = health.join(first.sort("s", "src", "seq").with_columns(gi=pl.int_range(pl.len()).over("s")).select("s", "member", "gi"), on=["s", "member"]).pipe(shared)
    track = health.sort("t", "s", "member", "ord").select("s", "member", "gi", "v", at="t")

    def alive(x, t, key):
        """(s, `key`, member, v): the health of every living member that has one at the second `t` of each row of `x`."""
        asked = x.select("s", key, at=t).join(M.select("s", "member"), on="s").sort("at", "s", key, "member")
        found = asked.join_asof(track, on="at", by=["s", "member"], strategy="backward", check_sortedness=False).filter(col("v").is_not_null())
        return found.join(of_dead(found, "at", ["s", key, "member"]), on=["s", key, "member"], how="anti").select("s", key, "member", "v")

    grid = (fights.with_columns(n=pl.int_ranges(0, ((col("b") - col("a")) / STEP_S).cast(INT))).explode("n").drop_nulls("n")
            .select("s", t=col("a") + col("n") * STEP_S).with_row_index("g").with_columns(col("g").cast(INT)).pipe(shared))
    grid = parted(grid, "t", "g").pipe(shared)
    now = alive(grid, "t", "g").pipe(shared)
    out = {}
    both = lambda x: pl.concat([x.with_columns(where=lit("all")), x.with_columns(where=col("part"))])  # noqa: E731
    seen = now.join(M, on=["s", "member"]).join(grid.select("g", "part"), on="g")
    out["share"] = both(seen).group_by("s", "where", "role").agg(n=pl.len(), full=(col("v") >= 99).sum(), u90=(col("v") < 90).sum(), u70=(col("v") < 70).sum(),
                                                                u50=(col("v") < 50).sum())
    out["seconds"] = both(grid.select("s", "part")).group_by("s", "where").agg(n=pl.len())

    # what each cast is, by name: a heal is what heals a member, damage what strikes a creature, both of them by the cast's target
    healed = rows["healed"].join(S, on="s").with_columns(name=name_of("spell")).pipe(shared)
    gives = healed.filter(col("own") == col("healer")).select("s", "name").unique().with_columns(gives=lit(True))
    harms = rows["hurts"].filter(col("spell") != 0).select("s", name=name_of("spell")).drop_nulls().unique().with_columns(harms=lit(True))
    casts = (rows["casts"].with_columns(name=name_of("spell")).join(gives, on=["s", "name"], how="left").join(harms, on=["s", "name"], how="left")
             .with_columns(kind=when(col("gives").fill_null(False) & (~col("harms").fill_null(False) | col("target").is_not_null())).then(lit("heal"))
                           .when(col("harms").fill_null(False)).then(lit("damage")).otherwise(lit("other cast")))
             .with_columns(c=col("s") * 10_000_000 + col("ci")).pipe(shared))

    busy = (casts.sort("s", "ci").select("s", "ci", at="a", end=pl.max_horizontal("b", col("a") + GCD_S), what=when("broken").then(lit("broken cast")).otherwise("kind"))
            .with_columns(**{f"{c}{i}": col(c).shift(i).over("s", order_by="ci") for i in (1, 2) for c in ("end", "what")})
            .sort("at", "s", "ci"))
    moving = rows["moving"]
    mine = grid.join(S, on="s").join(now.select("g", healer="member"), on=["g", "healer"], how="semi").with_columns(at="t").sort("at", "g")
    mine = (mine.join_asof(busy, on="at", by="s", strategy="backward", check_sortedness=False)
            .join_asof(moving.sort("t", "s", "moves").select("s", tb="t", mb="moves", at="t"), on="at", by="s", strategy="backward", allow_exact_matches=False, check_sortedness=False)
            .join_asof(moving.sort("t", "s", "moves").select("s", tf="t", mf="moves", at="t"), on="at", by="s", strategy="forward", check_sortedness=False))
    early, late = (col("tb") - col("t")).abs(), (col("tf") - col("t")).abs()
    near = when((early <= NEAR_S).fill_null(False) & ~((late <= NEAR_S) & (late < early)).fill_null(False)).then("mb").when((late <= NEAR_S).fill_null(False)).then("mf")
    idle = when(near.fill_null(False)).then(lit("nothing, moving")).otherwise(lit("nothing, standing"))
    low = now.group_by("g").agg(low=col("v").min())
    mine = (mine.join(low, on="g").with_columns(
        what=pl.coalesce(when(col("end") > col("t")).then("what"), when(col("end1") > col("t")).then("what1"), when(col("end2") > col("t")).then("what2"), idle),
        state=when(col("low") >= 90).then(lit(STATES[0])).when(col("low") >= 70).then(lit(STATES[1])).when(col("low") >= 50).then(lit(STATES[2])).otherwise(lit(STATES[3]))))
    states = pl.concat([mine.with_columns(state=lit("every second")), mine])
    out["doing"] = both(states).group_by("s", "where", "state", "what").agg(n=pl.len())

    fought = casts.join(in_fights(casts, "a", "c"), on="c", how="semi").pipe(shared)
    out["others"] = (fought.filter(~col("broken"), col("kind") == "other cast").group_by("s", "name").agg(n=pl.len(), first=col("c").min())
                     .sort("s", "first").select("s", "name", "n"))
    made = rows["made"].with_row_index("m").with_columns(col("m").cast(INT))
    out["made"] = made.join(in_fights(made, "t", "m"), on="m", how="semi").group_by("s", name=name_of("spell")).agg(n=pl.len())

    # from a hit under HURT % until WHOLE % again: a member is hurt from a first such row to a first one that ends it
    pairs = (health.sort("s", "member", "ord").with_columns(was=col("v").shift(1).over("s", "member", order_by="ord"))
             .filter(col("ord") > 0).with_row_index("r").with_columns(col("r").cast(INT)).pipe(shared))
    begins_ = pairs.join(in_fights(pairs, "t", "r"), on="r", how="semi").filter(col("was") >= HURT, col("v") < HURT).select("r").with_columns(S=lit(True))
    ends_ = pl.concat([pairs.filter(col("v") >= WHOLE).select("r"), of_dead(pairs, "t", "r")]).unique().with_columns(E=lit(True))
    x = (pairs.join(begins_, on="r", how="left").join(ends_, on="r", how="left").with_columns(col("S").fill_null(False), col("E").fill_null(False))
         .with_columns(pure=col("S") != col("E"), toggle=(col("S") & col("E")).cast(INT)))
    x = x.with_columns(run=col("pure").cast(INT).cum_sum().over("s", "member", order_by="ord"), base=when("pure").then(col("S").cast(INT)))
    x = x.with_columns(base=col("base").max().over("s", "member", "run").fill_null(0), turns=col("toggle").cum_sum().over("s", "member", "run", order_by="ord"))
    x = x.with_columns(state=(col("base") + col("turns")) % 2)
    x = x.with_columns(before=col("state").shift(1).over("s", "member", order_by="ord").fill_null(0))
    step = lambda to: x.filter(col("state") == to, col("before") != to).with_columns(n=pl.int_range(pl.len()).over("s", "member", order_by="ord"))  # noqa: E731
    episodes = (step(1).select("s", "member", "n", "gi", begun="t").join(step(0).select("s", "member", "n", end="t", v="v"), on=["s", "member", "n"])
                .with_row_index("e").with_columns(col("e").cast(INT)).pipe(shared))
    by = (episodes.join(healed.select("s", "member", "own", "healer", "eff", "idx", ht="t"), on=["s", "member"]).filter(col("ht") > col("begun"), col("ht") <= col("end"))
          .with_columns(by=when((col("own") == col("healer")) & (col("member") != col("healer"))).then(lit("healer")).when(col("own") == col("member")).then(lit("itself"))
                        .otherwise(lit("others"))).group_by("e")
          .agg(**{w: col("eff").filter(col("by") == w).sort_by(col("idx").filter(col("by") == w)).cum_sum().last() for w in ("healer", "itself", "others")}))
    out["back"] = (parted(episodes, "begun", "e").join(by, on="e", how="left").join(M, on=["s", "member"])
                   .with_columns(col("healer", "itself", "others").fill_null(0.0), span=col("end") - col("begun"), whole=col("v") >= WHOLE)
                   .sort("s", "gi", "begun").select("s", "role", "part", "span", "whole", "healer", "itself", "others"))

    # at the begin of each cast in combat
    begun = fought.filter(~col("broken"), col("kind") != "other cast").with_columns(before=col("a") - 0.01).pipe(shared)
    there = alive(begun, "before", "c").pipe(shared)
    taken = rows["taken"].pipe(shared)
    coming = (there.filter(col("v") < 90).join(begun.select("c", "s", "a"), on=["c", "s"]).join(taken.select("s", "member", "amount", "idx", ht="t"), on=["s", "member"])
              .filter(col("ht") > col("a"), col("ht") <= col("a") + AHEAD_S).group_by("c", "member").agg(sum=col("amount").sort_by("idx").cum_sum().last())
              .group_by("c").agg(coming=col("sum").max()))
    begun = (parted(begun, "a", "c").join(there.group_by("c").agg(low=col("v").min()), on="c").join(there.select("c", target="member", aim="v"), on=["c", "target"], how="left")
             .join(coming, on="c", how="left").with_columns(col("coming").fill_null(0.0), spell_name=col("name")))
    doc = pl.LazyFrame([(i, g, n) for g, (log, keys) in enumerate(groups) for n, i in enumerate((log, *keys))], schema=dict(s=INT, group=INT, doc=INT), orient="row")
    begun = begun.join(doc, on="s").with_columns(ours=col("doc") > 0, rank=col("doc") * 1_000_000 + col("ci"))
    begun = pl.concat([begun.with_columns(name=lit(None, pl.String)), begun.with_columns(name="spell_name")]).pipe(shared)
    out["begins"] = (begun.group_by("group", "kind", "name", "ours").agg(
        n=pl.len(), rank=col("rank").min(), low=timeline.median(col("low")), u90=(col("low") < 90).sum(), u70=(col("low") < 70).sum(), hit=(col("coming") >= 20).sum(),
        aim=timeline.median(col("aim")), aimed=col("aim").count(), whole=(col("aim") >= 90).sum()).sort("group", "kind", "rank", "name", "ours"))

    hurt = parted(taken.with_row_index("r").with_columns(col("r").cast(INT)), "t", "r")
    out["taken"] = both(hurt).group_by("s", "where").agg(taken=col("amount").sort_by("idx").cum_sum().last())
    given = parted(healed.with_row_index("r").with_columns(col("r").cast(INT)), "t", "r")
    own = col("own") == col("healer")
    out["given"] = both(given).group_by("s", "where").agg(
        healer=col("eff").filter(own).sort_by(col("idx").filter(own)).cum_sum().last(), others=col("eff").filter(~own).sort_by(col("idx").filter(~own)).cum_sum().last(),
        over=when(own).then("over").otherwise(0.0).sort_by("idx").cum_sum().last())
    out["spells"] = (healed.filter(own).group_by("s", "name").agg(n=pl.len(), eff=col("eff").sort_by("idx").cum_sum().last(), over=col("over").sort_by("idx").cum_sum().last(),
                                                                  first=col("idx").min()).sort("s", "first").select("s", "name", "n", "eff", "over"))

    # deaths, and the near ones, one a series
    died = dead.join(health.select("s", "member", "gi").unique(), on=["s", "member"]).select("s", "member", "gi", t="a", died=lit(True))
    under = pairs.filter(col("was") >= LOW, col("v") < LOW)
    soon = under.join(dead, on=["s", "member"]).filter((col("t") - col("a")).abs() < SERIES_S, col("t") <= col("a")).select("r").unique()
    under = under.join(soon, on="r", how="anti").select("s", "member", "gi", "t", died=lit(False))
    ends = pl.concat([died, under]).filter(col("died") | (col("t") + SERIES_S >= SERIES_S))
    falls = timeline.walk(ends, ["s", "member"], ["t", "died"], lambda prev: col("died") | (col("t") - prev("t") >= SERIES_S), lambda last: col("died") | (col("t") - last("t") >= SERIES_S))
    falls = falls.sort("s", "t", "gi", "died").with_row_index("f").with_columns(col("f").cast(INT)).pipe(shared)
    hits = falls.join(taken.select("s", "member", "amount", "spell", "idx", ht="t"), on=["s", "member"]).filter(col("ht") <= col("t") + 0.05).pipe(shared)
    # the series of blows that ends at the fall
    series = (hits.filter(col("ht") >= col("t") - SERIES_S).with_columns(gap=(col("ht") - col("ht").shift(1).over("f", order_by="idx") > GAP_S).fill_null(True))
              .with_columns(run=col("gap").cum_sum().over("f", order_by="idx")))
    series = series.filter(col("run") == col("run").max().over("f")).pipe(shared)
    opened = series.group_by("f").agg(s=col("s").first(), member=col("member").first(), t=col("t").first(), t0=col("ht").min(), blows=pl.len()).pipe(shared)
    had = (opened.with_columns(at=col("t0") - 0.001).sort("at", "s", "member")
           .join_asof(track.select("s", "member", "v", at="at"), on="at", by=["s", "member"], strategy="backward", allow_exact_matches=False, check_sortedness=False)
           .select("f", health="v"))
    gets = falls.join(healed.select("s", "member", "eff", "over", ht="t"), on=["s", "member"]).filter(col("ht") <= col("t")).pipe(shared)
    changes = pl.concat([series.select("f", t="ht", change=-col("amount")),
                         gets.join(opened.select("f", "t0"), on="f").filter(col("ht") > col("t0")).select("f", t="ht", change=col("eff") + col("over"))])
    full = clamped(changes, ["f"])
    spans = pl.LazyFrame({"back": BEFORE_S}, schema=dict(back=FLOAT))
    last = hits.join(spans, how="cross").filter(col("ht") > col("t") - col("back")).select("f", "back", t="ht", change=-col("amount"))
    since = gets.join(spans, how="cross").filter(col("ht") > col("t") - col("back")).select("f", "back", t="ht", change=col("eff") + col("over"))
    lived = clamped(pl.concat([last, since]), ["f", "back"])
    saved = (falls.select("f").join(spans, how="cross").join(lived, on=["f", "back"], how="left").filter(col("low").fill_null(100.0) > 0)
             .group_by("f").agg(saved=col("back").max()))
    by = (series.filter(col("amount") >= 3).with_columns(name=when(col("spell") != 0).then(name_of("spell")).otherwise(lit("swing")))
          .group_by("f").agg(by=col("name").sort_by("idx").tail(8), lost=col("amount").sort_by("idx").tail(8)))
    did = (falls.join(S, on="s").filter((col("member") != col("healer")) | ~col("died"))
           .join(casts.select("s", "ci", "a", "name", "broken", to="target"), on="s").filter(col("a") >= col("t") - 8, col("a") <= col("t"))
           .select("f", "ci", ago=col("a") - col("t"), what=when("broken").then(lit("broken cast")).otherwise("name"),
                   on=when(col("to") == col("member")).then(lit("it")).when(col("to").is_not_null()).then(lit("another")).otherwise(lit("")))
           .group_by("f").agg(ago=col("ago").sort_by("ci"), what=col("what").sort_by("ci"), on=col("on").sort_by("ci")))
    out["falls"] = (parted(falls, "t", "f").join(opened.select("f", "t0", "blows"), on="f").join(had, on="f").join(full, on="f").join(saved, on="f", how="left")
                    .join(by, on="f", how="left").join(did, on="f", how="left").sort("f")
                    .select("s", "member", "t", "died", "part", "blows", "health", "low", "saved", "t0", "by", "lost", "ago", "what", "on"))
    return out


def counted(sides_, got):
    """[the figures of each side] from the collected frames of `plan`."""
    docs = [dict(label=s["label"], share={}, doing={}, back=defaultdict(list), made=Counter(), flow=defaultdict(dict), spells={}, falls=[], others=Counter(), end=s["end"])
            for s in sides_]
    for s, where, role, n, *steps in got["share"].iter_rows():
        docs[s]["share"][where, role] = dict(s=n * STEP_S, **{step: k * STEP_S for step, k in zip(STEPS, steps)})
    for s, where, state, what, n in got["doing"].iter_rows():
        c = docs[s]["doing"].setdefault((where, state), {"s": 0})
        c[what], c["s"] = n * STEP_S, c["s"] + n * STEP_S
    for s, name, n in got["others"].iter_rows():
        docs[s]["others"][name] = n
    for s, name, n in got["made"].iter_rows():
        docs[s]["made"][name] = n
    for s, role, part, *episode in got["back"].iter_rows():
        for where in ("all", part):
            docs[s]["back"][where, role].append(tuple(episode))
    for s, where, n in got["seconds"].iter_rows():
        docs[s]["flow"][where]["s"] = n * STEP_S
    for name, fields in (("taken", ("taken",)), ("given", ("healer", "others", "over"))):
        for s, where, *values in got[name].iter_rows():
            docs[s]["flow"][where].update((k, v) for k, v in zip(fields, values) if v is not None)
    for s, name, n, eff, over in got["spells"].iter_rows():
        docs[s]["spells"][name] = [n, eff, over]
    for r in got["falls"].iter_rows(named=True):
        side, g = sides_[r["s"]], r["member"]
        did = [f"{a:.1f} {n}{' on ' + to if to else ''}" for a, n, to in zip(r["ago"] or (), r["what"] or (), r["on"] or ())]
        docs[r["s"]]["falls"].append(dict(t=r["t"], spec=side["members"][g]["spec"], role="healer" if g == side["healer"] else side["members"][g]["role"], died=r["died"],
                                          before=r["health"], from_full=r["low"], blows=r["blows"], span=r["t"] - r["t0"], by=[(n, round(v)) for n, v in zip(r["by"] or (), r["lost"] or ())],
                                          part=r["part"], saved=next((x for x in BEFORE_S if x == r["saved"]), None), did=did))
    return docs


# ---------------------------------------------------------------- --show

def shown(keys, lo, hi):
    """[lo, hi] of each key: the health of every member each half second, the blows of 3 % and more, and the healer's casts and heals."""
    steps, t = [], lo
    while t < hi:
        steps.append(t)
        t += 0.5
    rows = rows_of(keys)
    B = pl.LazyFrame({"n": range(len(steps)), "at": steps}, schema=dict(n=INT, at=FLOAT))

    def binned(x, t):
        """The rows of `x` with `n`, the half second their second `t` falls in."""
        found = x.with_columns(at=t).sort("at", maintain_order=True).join_asof(B.with_columns(begin="at"), on="at", strategy="backward", check_sortedness=False)
        return found.filter(col("at") < col("begin") + 0.5)
    S = pl.LazyFrame([(i, s["healer"]) for i, s in enumerate(keys)], schema=dict(s=INT, healer=INT), orient="row")
    M = pl.LazyFrame([(i, g) for i, s in enumerate(keys) for g in s["members"]], schema=dict(s=INT, member=INT), orient="row")
    dead = pl.LazyFrame([(i, g, float(a), float(b)) for i, s in enumerate(keys) for g, v in s["dead"].items() for a, b in v], schema=dict(s=INT, member=INT, a=FLOAT, b=FLOAT), orient="row")
    track = rows["health"].sort("t", "s", "member", "src", "seq").select("s", "member", "v", at="t")
    asked = M.join(B, how="cross").sort("at", "s", "member").join_asof(track, on="at", by=["s", "member"], strategy="backward", check_sortedness=False).filter(col("v").is_not_null())
    gone = asked.join(dead, on=["s", "member"]).filter(col("a") <= col("at"), col("at") < col("b")).select("s", "member", "n")
    got = frames.results(dict(
        names=timeline.key_frames(keys)["names"].sort("k", "seq").select("k", "spell", "name"),
        now=asked.join(gone, on=["s", "member", "n"], how="anti").select("s", "member", "n", "v"),
        blows=binned(rows["taken"].filter(col("amount") >= 3), col("t")).sort("s", "idx").select("s", "n", "member", "spell", "amount"),
        casts=binned(rows["casts"], col("a")).sort("s", "a", "ci").select("s", "n", "a", "b", "spell", "target", "broken"),
        heals=binned(rows["healed"].join(S, on="s").filter(col("own") == col("healer")), col("t")).sort("s", "idx").select("s", "n", "member", "spell", "eff")))
    now = {(s, n, g): v for s, g, n, v in got["now"].iter_rows()}
    said = defaultdict(dict)
    for k, spell, text in got["names"].iter_rows():
        said[k][spell] = text
    at = {name: defaultdict(list) for name in ("blows", "casts", "heals")}
    for name, found in at.items():
        for s, n, *rest in got[name].iter_rows():
            found[s, n].append(rest)
    out = []
    for i, side in enumerate(keys):
        name = MC.Spells(extra=said[i]).name
        sec = MC.Section("shown", f"{side['label']}, seconds {lo:g}-{hi:g}")
        who = sorted(side["members"], key=lambda g: (side["members"][g]["role"] != "tank", g != side["healer"]))
        spec = {g: side["members"][g]["spec"].split("-")[1] for g in who}
        table = []
        for n, t in enumerate(steps):
            blows = " ".join(f"{spec[g]}:{name(s) if s else 'swing'} {v:.0f}" for g, s, v in at["blows"].get((i, n), ()))
            casts = " ".join(f"{'(broken) ' if broken else ''}{name(s)}{'>' + spec[to] if to in spec else ''} {b - a:.1f}s" for a, b, s, to, broken in at["casts"].get((i, n), ()))
            heals = Counter()
            for g, s, eff in at["heals"].get((i, n), ()):
                heals[spec[g], name(s)] += eff
            table.append([f"{t:.1f}", *(round(now[i, n, g]) if (i, n, g) in now else "dead" for g in who), blows, casts, " ".join(f"{g}+{v:.0f} {s}" for (g, s), v in heals.items() if v >= 3)])
        sec.table("health %", ["s", *(spec[g] for g in who), "blows", "the healer begins", "the healer's heals"], table)
        out.append(sec)
    return out


# ---------------------------------------------------------------- the report

def total(docs, field, key):
    out = Counter()
    for d in docs:
        out.update(d[field].get(key, {}))
    return out


def pct(c, what):
    return 100 * c[what] / c["s"] if c["s"] else None


def pair(a, b):
    return " / ".join("-" if v is None else f"{v:.1f}" if abs(v) < 10 else f"{v:.0f}" for v in (a, b))


def middle(rows, i):
    return MC.med([r[i] for r in rows if r[i] is not None]) if rows else None


def sections(groups, parts, begins):
    """`groups` [(log's label, healer's specialization, the log's count, [our counts])]; `begins` [{(kind, spell or None for all, ours): the figures at
    the begin of each cast}] of each."""
    out = []
    for (label, spec, log, ours), at_begin in zip(groups, begins):
        sec = MC.Section(f"topped-{label}", f"{spec}, log {label}: how full the healer keeps its party; every cell log / ours over {len(ours)} keys")
        sec.sources += [f"in combat: a blow by or on the party, gaps up to {MC.GAP_S:g} s closed; % of maximum health",
                        "a log's health stands between its events, ours is sampled twice a second and at every hit and heal"]
        names = ["all", *[p for p in parts if any(k[0] == p for d in (log, *ours) for k in d["share"])]]
        both = lambda f, k: (total([log], f, k), total(ours, f, k))  # noqa: E731
        sec.table("Member seconds in combat", ["part", "role", "member s a key", "at 99 % and more", "under 90 %", "under 70 %", "under 50 %"],
                  [[p, r, pair(a["s"], b["s"] / len(ours)), *(pair(pct(a, s), pct(b, s)) for s in STEPS)]
                   for p in names for r in ("tank", "healer", "dps") for a, b in [both("share", (p, r))] if a["s"] or b["s"]])
        sec.table("Health taken and given, % of a member's health a second of combat", ["part", "s a key", "taken", "by the healer", "its overheal", "by others", "healer's share of what is taken"],
                  [[p, pair(a["s"], b["s"] / len(ours)), *(pair(*(x[w] / x["s"] if x["s"] else None for x in (a, b))) for w in ("taken", "healer", "over", "others")),
                    pair(*(100 * x["healer"] / x["taken"] if x["taken"] else None for x in (a, b)))] for p in names for a, b in [both("flow", p)]])
        rows = []
        for p in names:
            for r in ("tank", "healer", "dps"):
                a, b = log["back"].get((p, r), []), [x for d in ours for x in d["back"].get((p, r), [])]
                if a or b:
                    by = [[100 * sum(x[i] for x in side) / (sum(sum(x[2:5]) for x in side) or 1) for i in (2, 3, 4)] for side in (a, b)]
                    rows.append([p, r, pair(len(a), len(b) / len(ours)), pair(middle(a, 0), middle(b, 0)), pair(MC.quantile([x[0] for x in a], .9) if a else None,
                                 MC.quantile([x[0] for x in b], .9) if b else None), *(pair(x, y) for x, y in zip(*by))])
        sec.table(f"From a hit under {HURT} % until {WHOLE} % again", ["part", "role", "times a key", "s, middle", "s, 90 %", "by the healer %", "by itself %", "by others %"], rows)
        sec.table("What the healer does, % of the seconds in combat", ["part", "the party", "s a key", *DOING],
                  [[p, s, pair(a["s"], b["s"] / len(ours)), *(pair(pct(a, w), pct(b, w)) for w in DOING)]
                   for p in names for s in ("every second", *STATES)
                   if p == "all" or s in ("every second",) for a, b in [both("doing", (p, s))] if a["s"] or b["s"]])
        rows, free = [], {n for d in (log, *ours) for n in d["made"]}
        for kind in ("heal", "damage"):
            spells = Counter()
            # the spells in the order they are first cast, so that equal counts keep it
            for (k, n, _), x in sorted(at_begin.items(), key=lambda e: e[1]["rank"]):
                if k == kind and n is not None:
                    spells[n] += x["n"]
            for n in [None, *(n for n, c in spells.most_common(14) if c >= 5)]:
                got = [at_begin.get((kind, n, side)) for side in (False, True)]
                of = lambda what, among="n": pair(*(100 * x[what] / x[among] if x and x[among] else None for x in got))  # noqa: E731
                count_ = [x["n"] if x else 0 for x in got]
                rows.append([kind, n or "all", pair(count_[0] / log["end"] * 60, count_[1] / sum(d["end"] for d in ours) * 60),
                             pair(log["made"][n] / log["end"] * 60, sum(d["made"][n] for d in ours) / sum(d["end"] for d in ours) * 60) if n in free else None,
                             pair(*(x["low"] if x else None for x in got)), of("u90"), of("u70"), of("hit"), pair(*(x["aim"] if x else None for x in got)), of("whole", "aimed")])
        sec.table("At the begin of each cast in combat", ["kind", "spell", "pressed a minute", "made by another cast a minute", "lowest member, middle", "somebody under 90, %", "under 70, %",
                                                          f"a member under 90 loses 20 and more in {AHEAD_S} s, %", "target's health, middle", "target at 90 and more, %"], rows,
                  f"a cast another one makes (a totem's free Chain Heal) is in no other column: a log has it as a cast without a cost beside the totem, ours as a heal within {MADE_S:g} s of it")
        other = Counter()
        for d in (log, *ours):
            other.update(d["others"])
        length = log["end"] / 60, sum(d["end"] for d in ours) / 60
        sec.table("Other casts of the healer in combat, a minute", ["spell", "log / ours"],
                  [[n, pair(log["others"][n] / length[0], sum(d["others"][n] for d in ours) / length[1])] for n, c in other.most_common(20)])
        names_ = Counter()
        for d in (log, *ours):
            for n, v in d["spells"].items():
                names_[n] += v[1]
        minutes = log["end"] / 60, sum(d["end"] for d in ours) / 60
        rows = []
        for n, _ in names_.most_common(16):
            a, b = log["spells"].get(n, [0, 0, 0]), [sum(d["spells"].get(n, [0, 0, 0])[i] for d in ours) for i in range(3)]
            rows.append([n, *(pair(a[i] / minutes[0], b[i] / minutes[1]) for i in (0, 1)), pair(*(100 * x[2] / (x[1] + x[2]) if x[1] + x[2] else None for x in (a, b)))])
        sec.table("The healer's heals", ["spell", "heals a minute", "% of a member's health a minute", "overhealing %"], rows)
        falls = [("log", f) for f in log["falls"]] + [(d["label"], f) for d in ours for f in d["falls"]]
        summary = []
        for who, got in (("log", log["falls"]), ("ours", [f for d in ours for f in d["falls"]])):
            for died in (True, False):
                v = [f for f in got if f["died"] == died]
                n = 1 if who == "log" else len(ours)
                summary.append([who, "deaths" if died else f"under {LOW} %", len(v) / n, MC.med([f["before"] for f in v if f["before"] is not None]) if v else None,
                                sum(f["before"] is not None and f["before"] < 90 for f in v), sum(f["from_full"] > 0 for f in v) if died else sum(f["from_full"] >= LOW for f in v), len(v)])
        sec.table("Deaths and near deaths", ["side", "what", "a key", "health before the first blow, middle", "of them under 90", "not from full health", "all"], summary)
        sec.table("Deaths that full health some seconds before the end would have prevented", ["side", *(f"{x:g} s" for x in BEFORE_S), "not even then"],
                  [[who, *(sum(f["saved"] is not None and f["saved"] >= x for f in got) for x in BEFORE_S), sum(f["saved"] is None for f in got)]
                   for who, side in (("log", [log]), ("ours", ours)) for got in [[f for d in side for f in d["falls"] if f["died"]]]])
        sec.table("The deaths", ["key", "s", "part", "member", "health before", "lowest from full", "blows", "over s", "lives when full s before",
                                "the last blows, % of its health", "the healer's casts of the last 8 s"],
                  [[who, f["t"], f["part"], f["spec"], f["before"], f["from_full"], f["blows"], f["span"], f["saved"], ", ".join(f"{n} {v}" for n, v in f["by"]), ", ".join(f["did"])] for who, f in falls if f["died"]])
        out.append(sec)
    return out


def analyse(pairs, spells=None):
    """The sections of [(key, log)] as `timeline.collect` has them."""
    logs, keys = list({id(b): b for _, b in pairs}.values()), [a for a, _ in pairs]
    spells = spells or MC.Spells(extra={int(i): n for s in logs for i, n in s["names"].items()})
    every = [*logs, *keys]
    by = defaultdict(list)
    for i, (_, log) in enumerate(pairs):
        by[next(n for n, x in enumerate(logs) if x is log)].append(len(logs) + i)
    groups = sorted(by.items())
    rows = rows_of(every)
    got = frames.results(plan(every, rows, spells, groups))
    docs = counted(every, got)
    parts = []
    for s in logs:
        parts += [n for p in s["phases"] if (n := f"{p['place']}: {p['part']}") not in parts]
    begins = [{} for _ in groups]
    for r in got["begins"].iter_rows(named=True):
        begins[r["group"]][r["kind"], r["name"], r["ours"]] = r
    return sections([(logs[i]["label"], logs[i]["members"][logs[i]["healer"]]["spec"], docs[i], [docs[k] for k in keys_]) for i, keys_ in groups], parts, begins)
