"""`mplus-compare align`: one stretch of a key, each of our members beside the logged player of its spec on one clock.

Second 0 is the party's first hit on a creature of `--on` (a creature entry), on both sides, so the same fight is compared although it
began at another second of the key. The sections: the life of every creature of the watched entries; per member and `--step` seconds
the creatures its casts named, its casts in order and its damage on each watched entry; and per member and ability what it did to each
watched entry until the logged creature of `--on` was dead, the largest missing damage first.

Also: each member's first damage after the party's first damage of `--window` (the pull), and whether the tank had struck that creature
by then; the party's damage in the first `--first` seconds after the first hit on the first creature of `--on`, that creature's death
and the casts of its `--casts-of` abilities; and how often each member changes its target (swings.py).

Both sides are read into frames of hits (side, seq, t, member, spell, amount, entry, key) and casts (side, seq, t, member, spell, target): `side`
0 is the log, a party follows, `seq` is the row's place in the order of its side, `t` seconds on the side's clock, `key` one creature.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
from collections import Counter

import frames
import polars as pl
from frames import seconds, together, zero
from polars import col, lit, when

MC = None
SOURCES = ("rotation", "heal", "cooldown", "kick", "item", "lust")
OTHER = "others"
OPENING_S = 15      # the seconds from second 0 in which the casts' aims are counted
FIRST_S = 35        # the default seconds of the first damage on the creature of `--on`
SAME_S = 0.25      # casts of one name this close are one press
ECHO_S = 0.7        # a spell cast by an ability comes this soon after the press, sooner than the shortest global cooldown
ECHO_SHARE = 0.8    # the share of an id's casts that do so when the id is never pressed
CAST_GAP_S = 5      # rows of one ability of one creature this far apart are one cast; its ticks are closer
HIT = dict(side=pl.Int64, seq=pl.Int64, t=pl.Float64, member=pl.Int64, spell=pl.Int64, amount=pl.Int64, entry=pl.Int64, key=pl.String)
CAST = dict(side=pl.Int64, seq=pl.Int64, t=pl.Float64, member=pl.Int64, spell=pl.Int64, target=pl.Int64)
OF = dict(side=pl.Int64, t=pl.Float64, spell=pl.Int64, key=pl.String)
DIED = dict(side=pl.Int64, key=pl.String, t=pl.Float64)
WHO = ["side", "member"]
TIMELINE = "enemy_cast_begin", "enemy_cast", "enemy_heal"


# ---------------------------------------------------------------- reading the sides

def shaped(x, shape):
    return x.select([col(c).cast(kind) for c, kind in shape.items()])


def numbered(x, *order):
    """`x` with `seq`, its row's place in `order`."""
    return x.sort(*order, maintain_order=True).with_columns(seq=pl.int_range(pl.len()))


def creature_key(ident, instance):
    """A log's creature as text, "id.instance"."""
    return pl.format("{}.{}", ident.cast(pl.String).fill_null("None"), instance.fill_null(0))


def ref_events(ref, data_type, hostility, rw, notes):
    """The log's cached events of the window as a frame; none, and a note, where no page covers it."""
    try:
        ref.events(data_type, hostility, rw.lo, rw.hi)
    except MC.Fail as e:
        notes.append(str(e))
        return None
    return frames.log_events(ref, data_type, hostility)


def ref_side(S, ref, rw, on=None, casts_of=()):
    actors, _ = ref.master()
    players = ref.players()
    blows = S.log_blows(rw).select(t="s", member="actor", spell=zero("spell"), amount="amount", entry=when(col("entry") != 0).then("entry"),
                                   key=creature_key(col("creature") // 1000, col("creature") % 1000), id="id")
    creature = pl.LazyFrame([(a, x.get("gameID")) for a, x in actors.items()], schema=dict(target=pl.Int64, entry=pl.Int64), orient="row")
    pressed = (S.spaced(S.log_casts(rw), ["actor", "spell"], ["t", "id"], 250, 250)
               .join(creature.filter(~col("target").is_in(list(players))), on="target", how="left")
               .select(t="s", member="actor", spell=zero("spell"), target="entry", id="id", ms="t"))
    notes, died, of = [], [], []
    if on and (x := ref_events(ref, "Deaths", "Enemies", rw, notes)) is not None:
        died.append(x.filter(S.in_window(rw), col("type") == "death").join(creature.filter(col("entry") == on).select("target"), on="target")
                    .group_by(key=creature_key(col("target"), col("target_instance"))).agg(t=seconds(col("ts").min() - ref.zero_ms)))
    for data_type, hostility in (("Casts", "Enemies"), ("DamageTaken", "Friendlies"), ("Healing", "Enemies")) if casts_of else ():
        if (x := ref_events(ref, data_type, hostility, rw, notes)) is not None:
            of.append(x.filter(S.in_window(rw), col("ability").is_in(list(casts_of))).join(creature.filter(col("entry") == on).select(source="target"), on="source")
                      .select(t=seconds(col("ts") - ref.zero_ms), spell="ability", key=creature_key(col("source"), col("source_instance"))))
    side = lit(0, pl.Int64).alias("side")
    hits = shaped(numbered(blows, "t", "id").with_columns(side), HIT)
    casts = shaped(numbered(pressed, "t", "ms", "id").with_columns(side), CAST)
    meta = {"label": ref.label, "members": {a: p["spec"] for a, p in players.items()}, "tank": next((a for a, p in players.items() if p["role"] == "tank"), None),
            "names": {a.get("gameID"): a.get("name") for a in actors.values() if a.get("gameID")}, "notes": notes}
    return dict(meta=[meta], hits=hits, casts=casts, died=[x.with_columns(side).select(list(DIED)) for x in died],
                of=[x.with_columns(side).select(list(OF)) for x in of])


def member_hits(parties, spans):
    """The hits of the parties' members on creatures (mplus-compare's `our_damage`), each with its creature's guid and whether it killed."""
    def make(P, mine):
        if P.db.typed and P.db.typed_damage:
            return (f"select d.guid, d.t, d.id, iif(coalesce(d.flags, 0) & 4, {MC.SPELL_REFLECTION}, coalesce(d.spell, 0)) as spell, "
                    "coalesce(d.amount, 0) + coalesce(d.absorbed, 0) as amount, coalesce(u.guid, '') as key, u.entry as entry, coalesce(d.flags, 0) & 1 as killed "
                    f"from (select * from damage_done where {mine}) d join unit u on u.id=d.target where u.entry")
        return f"select guid, t, id, payload from event where {mine} and feature = 'damage' and type = 'done'"
    shape = dict(spell=pl.Int64, amount=pl.Int64, absorbed=pl.Int64, target_guid=pl.String, target_entry=pl.Int64, reflected=pl.Boolean, killed=pl.Boolean)

    def decoded(x):
        if "payload" not in x.collect_schema():
            return x
        return (x.select("guid", "t", "id", col("payload").str.json_decode(pl.Struct(shape))).unnest("payload").filter(zero("target_entry") != 0)
                .select("guid", "t", "id", spell=when(col("reflected").fill_null(False)).then(MC.SPELL_REFLECTION).otherwise(zero("spell")),
                        amount=zero("amount") + zero("absorbed"), key=col("target_guid").fill_null(""), entry="target_entry", killed=col("killed").fill_null(False)))
    return frames.planned(frames.of_parties(parties, spans, make), dict(party=pl.Int64, guid=pl.Int64, t=pl.Int64, id=pl.Int64, spell=pl.Int64, amount=pl.Int64,
                                                                        key=pl.String, entry=pl.Int64, killed=pl.Boolean), decoded)


def creature_casts(parties, spans, casts_of, on):
    """The casts of `casts_of` in the timeline rows of the creature `on` in each party's instance, the creature by its guid."""
    low = {}
    for P in parties:
        if P.db.path not in low:
            low[P.db.path] = P.db.q("select guid, low from unit where entry=?", on) if P.db.q("select 1 from sqlite_master where name='unit'") else []
    units = pl.LazyFrame([(i, lo_, guid) for i, P in enumerate(parties) for guid, lo_ in low[P.db.path]],
                         schema=dict(party=pl.Int64, caster_guid=pl.Int64, key=pl.String), orient="row").unique(["party", "caster_guid"], keep="last")
    types = ", ".join(map(repr, TIMELINE))
    make = lambda P, mine: (f"select t, id, payload from {P.db.events_of('timeline', TIMELINE)} where subsystem='Combat' and feature='timeline' and "  # noqa: E731
                            f"type in ({types}) and run_id={int(P.run)} and t between {spans[parties.index(P)][0]} and {spans[parties.index(P)][1]}")
    shape = dict(spell=pl.Int64, caster_entry=pl.Int64, caster_guid=pl.Int64, instance_id=pl.Int64)
    told = frames.planned(frames.of_parties(parties, spans, make), dict(party=pl.Int64, t=pl.Int64, payload=pl.String)).select(
        "party", "t", col("payload").str.json_decode(pl.Struct(shape))).unnest("payload").join(
        pl.LazyFrame([(i, P.instance) for i, P in enumerate(parties)], schema=dict(party=pl.Int64, instance_id=pl.Int64), orient="row"), on=["party", "instance_id"])
    return (told.filter(col("spell").is_in(list(casts_of)), col("caster_entry") == on).join(units, on=["party", "caster_guid"], how="left")
            .select("party", "t", "spell", key=col("key").fill_null("")))


def our_sides(S, parties, windows, on=None, casts_of=()):
    """The sides of the parties, their side numbers from 1 in the order of `parties`."""
    spans = {i: (P.start + int(windows[P][0] * 1000), P.start + int(windows[P][1] * 1000)) for i, P in enumerate(parties)}
    wins = [(P, MC.Win(*spans[i])) for i, P in enumerate(parties)]
    number = pl.LazyFrame([(S.number[P], i, i + 1, int(P.start)) for i, P in enumerate(parties)],
                          schema=dict(party=pl.Int64, own=pl.Int64, side=pl.Int64, start=pl.Int64), orient="row")
    place = S.members(wins).select("party", "place", "guid")
    second = seconds(col("t") - col("start"))

    def sided(x, key):
        """`x` with the columns of `number`, joined on its party number `key`."""
        return x.join(number.select(col(key).alias("party"), "side", "start"), on="party")
    got = member_hits(parties, spans)
    hits = (sided(got, "own").join(place.join(number.select("party", "own"), on="party").select(party="own", guid="guid", place="place"), on=["party", "guid"]))
    hits = shaped(numbered(hits, "side", "t", "place", "id").with_columns(member="guid", t=second), HIT)
    cast = S.spaced(S.casts(wins, SOURCES), ["party", "guid", "spell"], ["t", "rank", "nth", "id"], 350, 350)
    casts = shaped(numbered(sided(cast, "party"), "side", "t", "place", "rank", "nth", "id").with_columns(member="guid", t=second, target="target_entry"), CAST)
    died, of = [], []
    if on:
        died.append(sided(got.filter(col("killed"), col("entry") == on).join(place.join(number.select("party", "own"), on="party").select(party="own", guid="guid"),
                                                                           on=["party", "guid"], how="semi"), "own").group_by("side", "key").agg(t=(col("t") - col("start")).min()).with_columns(
            t=seconds(col("t"))).select(list(DIED)))
    if casts_of:
        taken = frames.taken(parties, spans).filter(col("spell").is_in(list(casts_of)), col("source_entry") == on).select("party", "t", "spell", key="source_guid")
        of.append(sided(pl.concat([taken, creature_casts(parties, spans, casts_of, on)]), "own").select("side", t=second, spell="spell", key="key"))
    meta = [{"label": P.label, "members": {g: m["spec"] for g, m in P.members.items()}, "tank": P.tank(), "names": {}, "notes": []} for P in parties]
    return dict(meta=meta, hits=hits, casts=casts, died=died, of=of)


# ---------------------------------------------------------------- the rules

def lives_of(hits):
    """One row a side and creature key: its entry, first hit `a`, last hit `b` and damage, in the order of the first hits."""
    return hits.group_by("side", "key", maintain_order=True).agg(entry=col("entry").first(), a=col("t").min(), b=col("t").max(), total=col("amount").sum())


def follows(casts):
    """The ids that are not pressed, (side, member, name, spell): nearly all casts of the id follow a cast of another id of the same name up to ECHO_S after
    it, and not the reverse."""
    part = ["side", "member", "name"]
    ids = casts.select(*part, "spell").unique()
    pairs = ids.join(ids, on=part, suffix="_then").filter(col("spell") != col("spell_then"))
    then = casts.join(pairs, left_on=[*part, "spell"], right_on=[*part, "spell_then"]).select(*part, "seq", "t", first="spell", then="spell").sort("seq")
    first = casts.select(*part, "seq", first="spell", at="t").sort("seq")
    share = (then.join_asof(first, on="seq", by=[*part, "first"], strategy="backward", allow_exact_matches=False, check_sortedness=False)
             .group_by(*part, "first", "then").agg(share=((col("t") - col("at") > SAME_S) & (col("t") - col("at") <= ECHO_S)).fill_null(False).mean()))
    back = share.select(*part, first="then", then="first", back="share")
    return share.join(back, on=[*part, "first", "then"]).filter(col("share") >= ECHO_SHARE, col("back") < ECHO_SHARE).select(*part, spell="then").unique()


def presses(left):
    """One row a press of the rows [side, seq, t, member, spell, target, name, hurting, run] (`one_press`): which row stands for a press depends on the
    presses before it in its run, so the runs are walked side by side, one press a turn; few casts lie this close together."""
    key, out = ["side", "member", "name", "run"], []
    columns = ["side", "seq", "t", "member", "spell", "target", "name"]
    while left.height:
        x = left.lazy().with_columns(head=col("seq").first().over(key), begun=col("t").first().over(key))
        hurt = col("hurting") & (col("t") - col("begun") <= SAME_S)
        x = x.with_columns(named=col("seq").filter(hurt).first().over(key)).with_columns(rep=pl.coalesce("named", "head"))
        x = x.with_columns(anchor=col("t").filter(col("seq") == col("rep")).first().over(key)).with_columns(taken=col("t") - col("anchor") <= SAME_S).collect()
        out.append(x.filter(col("seq") == col("rep")).select(*[c for c in columns if c != "seq"], seq="head"))
        left = x.filter(~col("taken")).select(left.columns)
    return pl.concat(out).select(columns) if out else left.select(columns)


def one_press(casts, hurts):
    """The casts with one row for each press: an ability and the spells of the same name it casts are one, named by the id in `hurts`
    (those that deal damage) when they come at once. The row keeps the place of the first cast of its press."""
    part = ["side", "member", "name"]
    walk = (casts.join(follows(casts), on=[*part, "spell"], how="anti").join(hurts.with_columns(hurting=lit(True)), on=["side", "spell"], how="left")
            .with_columns(col("hurting").fill_null(False)).sort("seq")
            .with_columns(run=(col("t") - col("t").shift(1).over(part) > SAME_S).fill_null(True).cum_sum().over(part)))
    schema = casts.collect_schema()
    return walk.map_batches(presses, schema=schema).sort("seq")


def pairs_of(sides):
    """(spec, side, member, the side's name in a table) of every logged member, by specialization, and of the members of the same one on the other sides.
    `sides`: {number: its meta}, the log first."""
    for member, spec in sorted(sides[0]["members"].items(), key=lambda x: x[1]):
        for i, side in sides.items():
            for m in [member] if not i else [g for g, sp in side["members"].items() if sp == spec]:
                yield spec, i, m, "log" if not i else side["label"]


def cast_seconds(of):
    """(side, spell, key, the seconds at which the creature's ability began): its rows, those CAST_GAP_S apart or closer taken as one cast."""
    part = ["side", "spell", "key"]
    return of.sort(*part, "t").filter((col("t") - col("t").shift(1).over(part) > CAST_GAP_S).fill_null(True)).group_by(part).agg(col("t").sort())


def in_order(casts, by):
    """{`by`: the casts as text}: a name once with its count when it repeats without another between."""
    new = (col("name") != col("name").shift(1).over(by)).fill_null(True)
    return (casts.sort("seq").with_columns(run=new.cum_sum().over(by)).group_by(*by, "run").agg(name=col("name").first(), n=pl.len()).sort(*by, "run")
            .with_columns(word=when(col("n") > 1).then(pl.format("{} x{}", "name", "n")).otherwise("name"))
            .group_by(by, maintain_order=True).agg(text=col("word").str.join(", ")))


def aim_text(casts, by):
    """{`by`: the creatures the casts named (`label`), with their counts, the most first, three of them}."""
    return (casts.filter(zero("target") != 0).group_by(*by, "label").agg(n=pl.len(), at=col("seq").min()).sort("n", "at", descending=[True, False])
            .group_by(by, maintain_order=True).agg(text=pl.format("{} {}", col("n"), col("label")).head(3).str.join(", ")))


def time_bins(before, after, step):
    out, second = [], -before
    while second < after:
        out.append((len(out), second, second + step))
        second += step
    return out


def plan(S, r, o, spells, wins, on, watched, before, after, step, first_s, casts_of):
    """The frames of the finished rows of the tables, of the log's side `r` and the parties' `o` (`ref_side`, `our_sides`). A side without a hit on a
    creature of `on` has no row in any of them."""
    meta = r["meta"][0]
    metas = [meta, *o["meta"]]
    both = lambda name: pl.concat([r[name], *([o[name]] if o["meta"] else [])])  # noqa: E731
    named = S.names(spells, wins).select("spell", name=when(col("spell").is_in([0, 1, 6603, 75])).then(lit("Auto Attack")).otherwise("name"))
    labels = pl.LazyFrame([(e, n) for e, n in meta["names"].items() if n], schema=dict(target=pl.Int64, label=pl.String), orient="row")
    raw = both("hits").cache()
    zeros = (lives_of(raw).filter(col("entry") == on).sort("a", "b", maintain_order=True).group_by("side", maintain_order=True).agg(col("a", "b").first())).cache()
    moved = zeros.select("side", zero="a")
    dead = zeros.filter(col("side") == 0).select(dead=col("b") - col("a"))

    def shifted(x):
        """The rows of the sides that hit `on`, second 0 at their first hit on it."""
        return x.join(moved, on="side", maintain_order="left").with_columns(t=col("t") - col("zero")).drop("zero")
    hits = shifted(raw).sort("side", "seq").cache()
    casts = one_press(shifted(both("casts")).join(named, on="spell", how="left", maintain_order="left"), hits.select("side", "spell").unique()).cache()
    lives = lives_of(hits).cache()
    out = dict(zeros=zeros)
    out["watched"] = lives.filter(col("entry").is_in(list(watched)), col("a") <= after).sort("side", "entry", "a", maintain_order=True)

    done = hits.filter(col("amount") > 0)
    tanks = pl.LazyFrame([(i, x["tank"]) for i, x in enumerate(metas) if x["tank"] is not None], schema=dict(side=pl.Int64, member=pl.Int64), orient="row")
    tank_first = done.join(tanks, on=WHO, how="semi").group_by("side", "key").agg(tank=col("t").min())
    out["tags"] = done.group_by("side").agg(col("t").min())
    out["first"] = done.group_by(*WHO, maintain_order=True).agg(col("t", "entry", "key").first()).join(tank_first, on=["side", "key"], how="left")

    keys = lives.filter(col("entry") == on).sort("a", maintain_order=True).group_by("side").agg(col("key").first())
    out["keys"] = keys
    out["opening"] = (hits.filter(col("t") >= 0, col("t") < first_s).join(keys.rename({"key": "target"}), on="side", how="left")
                      .group_by(*WHO).agg(total=col("amount").sum(), on_it=col("amount").filter(col("key") == col("target")).sum()))
    if casts_of:
        out["began"] = cast_seconds(shifted(both_of(r, o, "of")))
    out["died"] = shifted(both_of(r, o, "died")) if on else pl.LazyFrame(schema=DIED)

    members = sorted(meta["members"].items(), key=lambda x: x[1])
    paired = pl.LazyFrame([(spec, i, m) for member, spec in members for i, m in
                           [(0, member), *((i, g) for i, x in enumerate(metas) if i for g, sp in x["members"].items() if sp == spec)]],
                          schema=dict(spec=pl.String, side=pl.Int64, member=pl.Int64), orient="row")
    mine = hits.join(paired, on=WHO, maintain_order="left").with_columns(bucket=when(col("entry").is_in(list(watched))).then("entry")).cache()
    pressed = (casts.join(paired, on=WHO, maintain_order="left").join(labels, on="target", how="left", maintain_order="left")
               .with_columns(label=pl.coalesce("label", col("target").cast(pl.String)))).cache()
    bins = pl.LazyFrame(time_bins(before, after, step), schema=dict(bin=pl.Int64, lo=pl.Float64, hi=pl.Float64), orient="row")
    binned = lambda x: x.sort("t", maintain_order=True).join_asof(bins, left_on="t", right_on="lo", strategy="backward").filter(col("t") < col("hi"))  # noqa: E731
    in_bin, struck = binned(pressed).sort("seq").cache(), binned(mine).cache()
    of_bin = ["spec", "side", "member", "bin"]
    out["aimed"], out["order"] = aim_text(in_bin, of_bin), in_order(in_bin, of_bin)
    out["on_entry"] = struck.group_by(*of_bin, "bucket").agg(col("amount").sum())
    out["struck"] = struck.group_by(of_bin).agg(n=col("key").n_unique())

    who = ["spec", *WHO]
    opening = col("t").is_between(0, OPENING_S)
    until_dead = col("t").is_between(0, col("dead"))
    out["aims"] = (pressed.filter(opening, zero("target") != 0).group_by(*who, "label").agg(n=pl.len(), at=col("seq").min())
                   .sort("n", "at", descending=[True, False]))
    fought = mine.join(dead, how="cross", maintain_order="left").filter(until_dead).cache()
    used = pressed.join(dead, how="cross", maintain_order="left").filter(until_dead).cache()
    out["hurt"] = fought.group_by(who).agg(total=col("amount").sum(), on_it=col("amount").filter(col("entry") == on).sum())
    out["count"] = used.group_by(who).agg(n=pl.len())
    many = (mine.select("spec", "spell").unique().join(named, on="spell").group_by("spec", "name").agg(ids=pl.len())
            .filter(col("ids") > 1, col("name") != "Auto Attack").select("spec", "name", several=lit(True)))

    def by_id(x):
        """`x` with `effect`: its spell's name, with the id behind a name under which several ids deal damage in the rows of the specialization: each
        id is a hit of its own."""
        return x.join(many, on=["spec", "name"], how="left", maintain_order="left").with_columns(
            effect=when(col("several")).then(pl.format("{} ({})", "name", "spell")).otherwise("name"))
    out["done"] = (by_id(fought.join(named, on="spell", how="left", maintain_order="left")).group_by(*who, "effect", "bucket")
                   .agg(amount=col("amount").sum(), n=pl.len(), at=col("seq").min()).sort("at"))
    out["cast"] = by_id(used).group_by(*who, "effect").agg(n=pl.len(), at=col("seq").min()).sort("at")
    return out


def both_of(r, o, name):
    """The rows of `of` or `died` of every side."""
    return pl.concat([*r[name], *o[name]])


def wipe_ends(parties, log_start, log_hi, until, ours_windows=None):
    """{party: (the window's start, the end of the swings, the log's end)} in seconds: from the start of the party's window to `until`, else to its first
    wipe, else to the window's end; the log over as many seconds from `log_start`. These say which seconds the swings are read over, so they are a plan
    of their own."""
    revived = frames.payload(parties, {"death": ("revived",)}, {"why": pl.String}, {i: (P.start, P.start + int(1e8)) for i, P in enumerate(parties)})
    raised, = pl.collect_all([revived.select("party", "guid", "t")])
    raised, out = raised.rows(), {}
    for i, P in enumerate(parties):
        start, hi = (log_start, log_hi) if ours_windows is None else ours_windows[P]
        deaths = [((t - P.start) / 1000, g) for g, times in P.deaths.items() for t in times]
        up = [((t - P.start) / 1000, g) for p, g, t in raised if p == i]
        wipe = MC.swings.first_wipe(deaths, up, set(P.members), float("inf"))
        end = MC.swings.span_end(until, wipe and wipe[0], hi)
        out[P] = start, end, log_start + (end - start)
    return out


def swing_tables(sec, S, ref, parties, log_start, log_hi, until, ours_windows=None):
    """Each member's target changes beside its logged player over the seconds of `wipe_ends`. Without `ours_windows` a party's window is the log's."""
    rows, why, without = [], [], []
    held = [P for P in parties if ours_windows is None or P in ours_windows]
    spans = wipe_ends(held, log_start, log_hi, until, ours_windows)
    players = ref.players()
    ours = MC.swings.our_sides(held, {P: x[1] for P, x in spans.items()})
    members, logs = [], {}
    for i, P in enumerate(held):
        for g, m in sorted(P.members.items(), key=lambda x: x[1]["spec"]):
            logged = next((a for a, p in players.items() if p["spec"] == m["spec"]), None)
            if logged is None or m["role"] == "healer" or m["spec"] in MC.swings.NO_MEASURE:
                logged = None
            elif (logged, spans[P][2]) not in logs:
                logs[logged, spans[P][2]] = MC.swings.log_frames(S, logged, m["spec"], spans[P][2])
            members.append((i, P, g, m, logged))
    plan = [*ours.values(), *(x for pair in logs.values() for x in pair)]
    got = pl.collect_all(plan)
    read = {name: {key: x.drop("party", "guid").rows() for key, x in frame.partition_by("party", "guid", as_dict=True).items()}
            for name, frame in zip(ours, got)}
    logs = {key: (got[len(ours) + 2 * n].rows(), got[len(ours) + 2 * n + 1].rows()) for n, key in enumerate(logs)}
    for i, P, g, m, logged in members:
        start, end, log_end = spans[P]
        if logged is None:
            without.append(m["spec"])
            continue
        mine, kicks, assist = (read[name].get((i, g), []) for name in ("swings", "kicks", "assist"))
        log = logs[logged, log_end]
        a = MC.swings.measure([x for x in log[0] if x[0] >= log_start], [x for x in log[1] if x[0] >= log_start])
        b = MC.swings.measure([x for x in mine if x[0] >= start], [x for x in kicks if x[0] >= start])
        if not a or not b:
            without.append(f"{m['spec']} (no swing in {'the log' if not a else P.label})")
            continue
        rows += [[m["spec"], "log", f"{log_start:g}-{log_end:.0f}", *MC.swings.rates(a)], [m["spec"], P.label, f"{start:g}-{end:.0f}", *MC.swings.rates(b)]]
        why += [[m["spec"], P.label, reason, n] for reason, n in sorted(MC.swings.reasons(b["pairs"], assist).items(), key=lambda x: (-x[1], x[0]))]
    if without:
        sec.notes.append("no target changes by the auto attack for: " + ", ".join(dict.fromkeys(without)))
    sec.table("target changes by the auto attack, key seconds", ["spec", "side", "s", *MC.swings.COLUMNS], rows)
    sec.table("our target changes by the reason of the target row before them", ["spec", "side", "reason", "changes"], why)


def section(ref, parties, spells, on, watched, before, after, step, key_window, first_s=FIRST_S, casts_of=(), until=None,
            ours_windows=None, named=None):
    """`key_window` (lo, hi) key seconds of both sides; a named window gives each party its own in `ours_windows`, and its `named`."""
    sec = MC.Section("align", "One stretch of the key, member beside member on one clock")
    lo, hi = key_window
    if ours_windows is None:
        ours_windows = {P: key_window for P in parties}
    stretch = f"the window {named}" if named else f"{lo:g} to {hi:g} s of the key"
    S = MC.sides.of(ref, tuple(parties))
    r = ref_side(S, ref, MC.Win(lo, hi), on, casts_of)
    have = [P for P in parties if P in ours_windows]
    o = our_sides(S, have, ours_windows, on, casts_of) if have else dict(meta=[], died=[], of=[])
    wins = [(P, MC.Win(P.start + int(ours_windows[P][0] * 1000), P.start + int(ours_windows[P][1] * 1000))) for P in have]
    outputs = plan(S, r, o, spells, wins, on, watched, before, after, step, first_s, casts_of)
    got = dict(zip(outputs, pl.collect_all(outputs.values())))

    meta, metas = r["meta"][0], [r["meta"][0], *o["meta"]]
    label = lambda e: meta["names"].get(e) or str(e)  # noqa: E731
    name = lambda s: "Auto Attack" if not s or s in (1, 6603, 75) else spells.name(s)  # noqa: E731
    zeros = {i: (a, b) for i, a, b in got["zeros"].iter_rows()}
    if 0 not in zeros:
        raise MC.Fail(f"the reference hits no creature {on} from {lo:g} to {hi:g} s")
    dead = zeros[0][1] - zeros[0][0]
    sides, at = {0: dict(meta, zero=zeros[0][0])}, {P: i + 1 for i, P in enumerate(have)}
    for P in parties:
        if P not in ours_windows:
            sec.notes.append(f"{P.label}: no {named}")
        elif at[P] not in zeros:
            sec.notes.append(f"{P.label}: no hit on {label(on)} in {stretch}")
        else:
            sides[at[P]] = dict(metas[at[P]], zero=zeros[at[P]][0])
    side_name = lambda i: "log" if not i else sides[i]["label"]  # noqa: E731
    sec.sources += [f"second 0 = the first hit on {label(on)} ({on}); damage and casts of the party in {stretch}, pets with their owner; damage = amount plus absorbed",
                    f"abilities: seconds 0 to {dead:.0f}, when the logged {label(on)} took its last hit; damage in millions; a cast = one press; ids of one name that deal damage have a row each, the casts on the pressed id's; a cast at a target = one that names a creature, which an area ability does not"]
    rows = [[label(entry), side_name(i), a + sides[i]["zero"], a, b, b - a, total / 1e3]
            for i, entry, a, b, total in got["watched"].select("side", "entry", "a", "b", "total").iter_rows()]
    sec.table("life of the watched creatures", ["creature", "side", "key s", "first hit", "last hit", "lived", "damage k"], rows)
    sec.notes += [n for x in sides.values() for n in x["notes"]]

    tags = dict(got["tags"].iter_rows())
    first = {(i, m): row for i, m, *row in got["first"].iter_rows()}
    rows = []
    for spec, i, m, who in pairs_of(sides):
        side, h = sides[i], first.get((i, m))
        if h is None:
            rows.append([spec, who, "-", "-", "-", "-"])
            continue
        t, entry, _, tank = h
        struck = "-" if m == side["tank"] or side["tank"] is None else "yes" if tank is not None and tank <= t else "no"
        rows.append([spec, who, f"{t + side['zero']:.1f}", f"{t - tags[i]:.1f}", label(entry), struck])
    sec.table(f"first damage after the pull (the first damage of each side in {stretch})",
              ["spec", "side", "key s", "s after the pull", "creature struck", "tank had struck it"], rows)

    of = {(i, m): (a, b) for i, m, a, b in got["opening"].iter_rows()}
    rows = [["party", side_name(i), sum(a for (j, _), (a, _) in of.items() if j == i) / 1e3, sum(b for (j, _), (_, b) in of.items() if j == i) / 1e3] for i in sides]
    for spec, i, m, who in pairs_of(sides):
        a, b = of.get((i, m), (0, 0))
        rows.append([spec, who, a / 1e3, b / 1e3])
    sec.table(f"damage in the first {first_s:g} s after the first hit on {label(on)}", ["member", "side", "all k", f"on {label(on)} k"], rows)

    keys = dict(got["keys"].iter_rows())
    began = {(i, spell, key): t for i, spell, key, t in got["began"].iter_rows()} if casts_of else {}
    died = {(i, key): t for i, key, t in got["died"].select("side", "key", "t").iter_rows()}
    rows = []
    for i, side in sides.items():
        key = keys.get(i)
        rows.append([side_name(i), f"{side['zero']:.1f}", "-" if (i, key) not in died else f"{died[i, key]:.1f}",
                     *[", ".join(f"{t:.0f}" for t in began.get((i, s, key), ())) or "-" for s in casts_of]])
    sec.table(f"{label(on)}: its death and casts, seconds after the first hit on it",
              ["side", "first hit, key s", "died", *[f"{name(s)} ({s})" for s in casts_of]], rows)
    if parties:
        swing_tables(sec, S, ref, parties, lo, hi, until, ours_windows)

    members = sorted(meta["members"].items(), key=lambda x: x[1])
    pairs = {spec: [(0, member)] + [(i, g) for i, x in sides.items() if i for g, sp in x["members"].items() if sp == spec] for member, spec in members}
    edges = time_bins(before, after, step)
    at_row = lambda x: {tuple(row[:4]): row[4] for row in x.iter_rows()}  # noqa: E731
    aimed_, order_, struck = at_row(got["aimed"]), at_row(got["order"]), at_row(got["struck"])
    on_entry = {(*row[:4], OTHER if row[4] is None else row[4]): row[5] for row in got["on_entry"].iter_rows()}
    shares, hurt = {}, {tuple(row[:3]): row[3:] for row in got["hurt"].iter_rows()}
    for spec, side, member, k, n, _ in got["aims"].iter_rows():
        shares.setdefault((spec, side, member), {})[k] = n
    count = {tuple(row[:3]): row[3] for row in got["count"].iter_rows()}
    done = {}
    for spec, side, member, effect, bucket, amount, n, _ in got["done"].iter_rows():
        done.setdefault((spec, side, member), ({}, Counter()))[0][(effect, OTHER if bucket is None else bucket)] = [amount, n]
    for spec, side, member, effect, n, _ in got["cast"].iter_rows():
        done.setdefault((spec, side, member), ({}, Counter()))[1][effect] = n

    whole, tables = [], []
    for member, spec in members:
        own = pairs[spec]
        rows = []
        for b, second, _ in edges:
            for i, m in own:
                at_ = spec, i, m, b
                rows.append([f"{second:g}", "log" if not i else "ours", aimed_.get(at_, ""), order_.get(at_, ""),
                             *[on_entry.get((*at_, e), 0) / 1e3 for e in watched], on_entry.get((*at_, OTHER), 0) / 1e3, struck.get(at_, 0)])
        for i, m in own:
            got_ = shares.get((spec, i, m), {})
            n = sum(got_.values())
            share = {k: v / n for k, v in got_.items()}
            total, on_it = hurt.get((spec, i, m), (0, 0))
            whole.append([spec, side_name(i), total / 1e6, on_it / 1e6, count.get((spec, i, m), 0), n,
                          share.get(label(on), 0.0), ", ".join(f"{k} {v:.0%}" for k, v in list(share.items())[:3])])
        tables.append((f"{spec}: casts and damage every {step:g} s", ["s", "side", "aimed at", "casts", *[label(e) + " k" for e in watched], "others k", "struck"], rows))
        got_ = [done.get((spec, i, m), ({}, Counter())) for i, m in own]
        rows = []
        for ability in {a for done_, _ in got_ for a, _ in done_} | {a for _, cast in got_[:1] for a in cast}:
            ours = got_[1:]
            mean = lambda f: sum(f(x) for x in ours) / len(ours) if ours else None  # noqa: E731
            cols = [ability, got_[0][1][ability], mean(lambda x: x[1][ability])]
            missing = 0
            for e in (*watched, OTHER):
                a, b = got_[0][0][(ability, e)] if (ability, e) in got_[0][0] else (0, 0), mean(lambda x: x[0][(ability, e)][0] if (ability, e) in x[0] else 0)
                cols += [a[0] / 1e6, (b or 0) / 1e6]
                missing += a[0] - (b or 0)
            rh = [v for (n, _), v in got_[0][0].items() if n == ability]
            oh = [v for x in ours for (n, _), v in x[0].items() if n == ability]
            each = lambda v: sum(x[0] for x in v) / sum(x[1] for x in v) / 1e3 if sum(x[1] for x in v) else None  # noqa: E731
            cols += [sum(x[1] for x in rh), sum(x[1] for x in oh) / len(ours) if ours else None, each(rh), each(oh), missing / 1e6]
            if any(cols[3:-1]) or cols[1]:
                rows.append(cols)
        rows.sort(key=lambda x: -x[-1])
        total = ["all", None, None, *[sum(x[k] or 0 for x in rows) for k in range(3, 3 + 2 * len(watched) + 2)], None, None, None, None, sum(x[-1] for x in rows)]
        tables.append((f"{spec}: abilities until {label(on)} is dead in the log",
                  ["ability", "casts log", "ours", *[f"{label(e)} M {w}" for e in watched for w in ("log", "ours")], "others M log", "ours", "hits log", "ours",
                   "a hit k log", "ours", "missing M"], [total] + rows))
    sec.table(f"members: damage until {label(on)} is dead in the log, aims of seconds 0 to {OPENING_S}",
              ["spec", "side", "damage M", f"on {label(on)} M", "casts", f"casts at a target, 0-{OPENING_S} s", f"at {label(on)}", "at"], whole)
    for t in tables:
        sec.table(*t)
    return sec
