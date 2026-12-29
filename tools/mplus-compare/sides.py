"""Both sides of a comparison over any windows: the casts, hits and presses of our members and of the log's, as Polars frames computed once for every
analysis that reads them.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import functools

import frames
import polars as pl
from frames import deferred, seconds, shared, zero
from polars import col, lit, when

MC = None
ORDER_ROWS = ("rotation.dispel_cast", "rotation.external_cast", "rotation.stop_cast", "rotation.after_tank_cast")
VERIFIED = ("rotation.cast_verified", "rotation.cast_unverified")
WHO = ["party", "guid"]
CAST = ["party", "place", "guid", "t", "spell", "rank", "nth", "id", "source", "target_entry", "target"]
MEMBER = dict(party=pl.Int64, place=pl.Int64, guid=pl.Int64, spec=pl.String, role=pl.String, kick=pl.Int64, own=pl.List(pl.Int64), start=pl.Int64, lo=pl.Float64, hi=pl.Float64)
LONG_MS = 300_000       # a window from here on reads the whole run
FULL = "DamageDone", "Friendlies"


def over(a, b):
    """a / b, null where b is null or 0."""
    return a / when(b != 0).then(b)


def count(x):
    return x.cast(pl.Int64)


@functools.cache
def of(ref, parties):
    """The `Sides` of a log and parties, one for every analysis of a report."""
    return Sides(ref, parties)


class Ours:
    """The members of parties: `wins` is [(party, its window)] in the milliseconds of the archive. `party` in a frame is the party's number among `parties`,
    `place` the member's in its party, `sp` the number of its specialization in `both`, null where that lacks it."""
    whole = False       # a report of many analyses: read each party once

    def __init__(self, parties, both=None):
        self.parties, self.kept = parties, {}
        self.number = {P: i for i, P in enumerate(parties)}
        self.both = sorted({m["spec"] for P in parties for m in P.members.values()}) if both is None else both
        self.specs = pl.LazyFrame({"sp": range(len(self.both)), "spec": self.both}, schema=dict(sp=pl.Int64, spec=pl.String))

    def once(self, key, make):
        """The lazy frame, one for all who ask: a plan with several of its users computes it once."""
        if key not in self.kept:
            self.kept[key] = make().pipe(shared)
        return self.kept[key]

    def read(self, kind, wins):
        """The archive's rows of a kind (a reader of frames.py: `hits`, `events`, `auras`, `taken`, `heals`) that windows ask for: the parties' whole runs where `whole` says that others will ask too, or where
        the windows are long, else the rows around them."""
        pad = MC.VERIFY_MAX_MS + MC.ORDER_SAME_MS
        spans = None if self.whole or any(w.hi - w.lo > LONG_MS for _, w in wins) else {self.number[P]: (w.lo - pad, w.hi + pad) for P, w in wins}
        return self.once((kind, None if spans is None else tuple(spans.items())), lambda: getattr(frames, kind)(self.parties, spans))

    def asked(self, wins):
        return tuple((self.number[P], w.lo, w.hi) for P, w in wins)

    def members(self, wins):
        def make():
            rows = [(self.number[P], i, g, m["spec"], m["role"], MC.SPEC_KIT.get(m["spec_id"], {}).get("kick"), sorted(MC.own_defensives(m["spec_id"])), int(P.start), float(w.lo), float(w.hi))
                    for P, w in wins for i, (g, m) in enumerate(P.members.items())]
            return pl.LazyFrame(rows, schema=MEMBER, orient="row").join(self.specs, on="spec", how="left", maintain_order="left").drop("spec")
        return self.once(("members", self.asked(wins)), make)

    @staticmethod
    def spaced(x, part, order, same, other):
        """`x` without the rows too close behind the last one kept of their `part`: nearer than `same` (its spell again) or `other` (another spell).
        A row far enough from every row before it is kept whatever came before, so it starts a stretch of its own; the stretches are walked side by side."""
        t0, s0 = col("t").shift(1).over(part), col("spell").shift(1).over(part)
        walk = (x.sort(*part, *order).with_columns(n=pl.int_range(pl.len()).over(part), t0=t0, s0=s0)
                .with_columns(t1=when(col("s0") != col("spell")).then("t0").otherwise(None).forward_fill().over(part))
                .with_columns(free=col("t0").is_null() | (col("t") - col("t0") >= same) & (col("t1").is_null() | (col("t") - col("t1") >= other)))
                .with_columns(stretch=col("free").cum_sum().over(part)).drop("t0", "s0", "t1"))
        key = [*part, "stretch"]

        def kept(walk):
            found = [walk.filter("free")]
            last, rest = found[0], walk.filter(~col("free"))
            while last.height:
                last = (rest.join(last.select(*key, n0="n", at="t", by="spell"), on=key)
                        .filter(col("n") > col("n0"), col("t") - col("at") >= when(col("spell") == col("by")).then(same).otherwise(other))
                        .filter(col("n") == col("n").min().over(key)).select(walk.columns))
                found.append(last)
            return pl.concat(found)
        return deferred(walk, kept).drop("n", "stretch", "free")

    # ---------------------------------------------------------------- ours

    def casts(self, wins, sources):
        """Every cast of our members in their windows, whoever ordered it (mplus-compare's `our_casts`): the rows of `sources`, and each ordered cast
        without a row of its spell near it."""
        key = "casts", self.asked(wins), sources
        return self.once(key, lambda: self.read_casts(wins, sources))

    def read_casts(self, wins, sources):
        members, near = self.members(wins), MC.ORDER_SAME_MS
        kind, asked = col("kind_of"), set(sources)
        e = (self.read("events", wins).join(members.drop("own", "sp", "role"), on=WHO).filter(col("t").is_between(col("lo") - near, col("hi") + near + MC.VERIFY_MAX_MS))
             .with_columns(first=col("lo") - near, last=col("hi") + near, begun=col("t") - zero("read_ms"), lost=col("why").is_in(MC.NOT_CAST).fill_null(False), nth=col("t"),
                           within=col("t") <= col("hi") + near)).pipe(shared)
        inside, verified = e.filter("within"), e.filter(kind.is_in(VERIFIED))
        override = inside.filter(kind == "rotation.cast", col("what") == "override", zero("cast_id") != 0).select(*WHO, "t", "id", "spell", "cast_id").sort("t", "id").pipe(shared)

        def part(frame, rank, source, **new):
            return frame.with_columns(rank=lit(rank, pl.Int64), source=lit(source) if isinstance(source, str) else source, **new).select(CAST)
        parts = [part(verified.filter(~col("lost"), col("begun").is_between("first", "last")), 0, "rotation", t=col("begun")),
                 part(inside.filter(kind.is_in(["rotation.interrupt", "rotation.lust_order"]), col("what").is_null() | (col("what") == "kick") & col("kick").is_not_null()), 4,
                      when(col("what") == "kick").then(lit("kick")).otherwise(lit("lust")), spell=when(col("what") == "kick").then("kick").otherwise("spell")),
                 part(inside.filter(kind.is_in(["trinket.used", "consumable.used"])), 5, "item", spell=when(zero("spell") != 0).then("spell").otherwise("item"))
                 .with_columns(rank=lit(5, pl.Int64))]
        if "heal" in asked:
            renamed = override.group_by(*WHO, "t", "spell").agg(as_=col("cast_id").last())
            parts += [part(inside.filter(kind == "heal.cast").join(renamed, on=[*WHO, "t", "spell"], how="left").with_columns(spell=pl.coalesce("as_", "spell"))
                           .join(verified.select(*WHO, "spell").unique(), on=[*WHO, "spell"], how="anti"), 1, "heal"),
                      part(inside.filter(kind == "rotation.blow_heal", col("what").is_in(["cast", "own_cast"])), 2, "heal")]
        if "cooldown" in asked:
            parts.append(part(inside.filter(kind == "cooldown.cast"), 3, "cooldown"))
        if "chain" in asked:
            parts.append(part(inside.filter(kind == "pull.chain", col("t") >= col("start"), col("result").is_in(["draw", "tag_cast", "ring"]), zero("cast_result") == 0), 7, "chain",
                              spell=when(zero("spell") != 0).then("spell").when(col("result") == "ring").then(116844)))
        if "walk" in asked:
            parts.append(part(inside.filter(kind == "encounter.move_ability", col("result") == "ok"), 8, "walk"))
        # the casts ordered for a member, in the order their records are taken
        order = inside.filter(kind == "controller.order", zero("spell") != 0, col("kind").is_in(MC.ORDER_KINDS))
        own = pl.concat([members.select(*WHO, spell="own").explode("spell"),
                         order.filter(col("kind").is_in(["defensive", "guard"]), (col("cover") == "self") | (col("target_guid") == col("guid"))).select(*WHO, "spell")]).unique()
        aura = (self.read("auras", wins).join(members, on=WHO).filter(col("t").is_between(col("lo") - near, col("hi") + near)).join(own, on=[*WHO, "spell"], how="semi")
                .with_columns(target_entry=lit(None, pl.Int64), target=lit(None, pl.String), nth=col("t")))
        ordered = (pl.concat([part(inside.filter(kind.is_in(ORDER_ROWS), col("result").fill_null("ok") == "ok"), 0, "order"),
                              part(inside.filter(kind == "rotation.defensive_order", col("what").is_null()), 1, "order", spell=when(zero("cast") != 0).then("cast").otherwise("spell")),
                              part(order.filter(col("state") == "fired"), 2, "order"), part(aura, 3, "aura")])
                   .filter(zero("spell") != 0).sort(*WHO, "rank", "t", "id").with_columns(n=pl.int_range(pl.len()).over(WHO)))
        base, ordered = pl.concat(parts).filter(zero("spell") != 0).pipe(shared), ordered.pipe(shared)
        other = pl.concat([override.select(*WHO, "spell", also="cast_id"), override.select(*WHO, spell="cast_id", also="spell")]).unique()
        called = pl.concat([ordered.select(*WHO, "n", "t", also="spell"), ordered.join(other, on=[*WHO, "spell"]).select(*WHO, "n", "t", "also")]).unique()
        seen = pl.concat([base.select(*WHO, "t", also="spell"), verified.filter("lost").select(*WHO, t="begun", also="spell")]).drop_nulls().sort("t")
        taken = (called.sort("t").join_asof(seen.with_columns(found="t"), on="t", by=[*WHO, "also"], strategy="nearest", tolerance=near, check_sortedness=False)
                 .filter(col("found").is_not_null()).select(*WHO, "n").unique())
        mapped = (ordered.join(override.select(*WHO, "spell", "cast_id", at="t"), on=[*WHO, "spell"]).filter((col("at") - col("t")).abs() <= near)
                  .group_by(*WHO, "n").agg(as_=col("cast_id").sort_by("at", maintain_order=True).first()))
        left = ordered.join(taken, on=[*WHO, "n"], how="anti").join(mapped, on=[*WHO, "n"], how="left").with_columns(spell=pl.coalesce("as_", "spell")).drop("as_").pipe(shared)
        clash = (called.join(left.select(*WHO, by="n", at="t", also="spell"), on=[*WHO, "also"]).filter(col("by") < col("n"), (col("at") - col("t")).abs() <= near)
                 .group_by(*WHO, "n").agg(waits=col("by").unique()))

        def counted(left):      # an order counts when none before it that counts is of the same cast
            kept, clash = [], left.select(*WHO, "n", by="waits").explode("by").drop_nulls()
            while left.height:
                waits = clash.join(left.select(*WHO, by="n"), on=[*WHO, "by"], how="semi")
                now = left.join(waits, on=[*WHO, "n"], how="anti")
                kept.append(now)
                out = clash.join(now.select(*WHO, by="n"), on=[*WHO, "by"], how="semi")
                left = left.join(now, on=[*WHO, "n"], how="anti").join(out, on=[*WHO, "n"], how="anti")
            return pl.concat(kept) if kept else left
        extra = deferred(left.join(clash, on=[*WHO, "n"], how="left"), counted).with_columns(rank=lit(9, pl.Int64), nth="n", id="n").select(CAST)
        return (pl.concat([base.filter(col("source").is_in(sources)), extra]).join(members.select(*WHO, "sp", "role", "lo", "hi"), on=WHO)
                .filter(col("t").is_between("lo", "hi")).with_columns(s=seconds(col("t") - col("lo"))))

    def our_hits(self, wins):
        """The hits of our members in their windows, `s` seconds from the window's begin."""
        return self.once(("our_hits", self.asked(wins)), lambda: self.read("hits", wins).join(self.members(wins).select(*WHO, "place", "sp", "lo", "hi"), on=WHO)
                         .filter(col("t").is_between("lo", "hi")).with_columns(s=seconds(col("t") - col("lo"))).drop("lo", "hi"))

    def our_minutes(self, wins):
        """{specialization: minutes of its members' windows}, summed in the order of the parties."""
        out = {}
        for P, w in wins:
            for m in P.members.values():
                if m["spec"] in self.both:
                    out[self.both.index(m["spec"])] = out.get(self.both.index(m["spec"]), 0.0) + (w.hi - w.lo) / 60000
        return pl.LazyFrame({"sp": list(out), "ours_min": list(out.values())}, schema=dict(sp=pl.Int64, ours_min=pl.Float64))


class Sides(Ours):
    """A log beside our parties. `rw` is the log's window in seconds; `both`: the specializations both sides have."""

    def __init__(self, ref, parties):
        theirs, ours = {p["spec"]: p["role"] for p in ref.players().values()}, {m["spec"] for P in parties for m in P.members.values()}
        super().__init__(parties, sorted((s for s in theirs if s in ours or not parties), key=lambda s: (MC.ROLE_ORDER[theirs[s]], s)))
        self.ref = ref

    actors = functools.cached_property(lambda self: frames.log_actors(self.ref))

    def names(self, spells, wins):
        """The names of every spell either side casts or strikes with."""
        def make():
            hits, events, auras = (self.read(kind, wins) for kind in ("hits", "events", "auras"))
            ids = [(hits, "spell"), *((events, c) for c in ("spell", "cast", "cast_id", "item")), (auras, "spell"),
                   *((frames.log_events(self.ref, *kind), "ability") for kind in (FULL, ("DamageTaken", "Enemies"), ("Casts", "Friendlies")))]
            kicks = {k for P in self.parties for m in P.members.values() if (k := MC.SPEC_KIT.get(m["spec_id"], {}).get("kick"))}
            return frames.names(spells, pl.concat([*(f.select(col(c).alias("spell")).unique() for f, c in ids), pl.LazyFrame({"spell": [116844, *kicks]}, schema=dict(spell=pl.Int64))]))
        return self.once(("names", None if self.whole else self.asked(wins)), make)

    # ---------------------------------------------------------------- the log

    def in_window(self, rw):
        """Whether an event is in the log's window; `rw` None: in the fight."""
        r = self.ref
        if rw is None:
            return col("ts").is_between(r.start_ms, r.end_ms or 10 ** 15)
        return col("ts").is_between(r.zero_ms + int(round(rw.lo * 1000)), r.zero_ms + int(round(rw.hi * 1000)))

    def log_blows(self, rw):
        """The hits of the log's players and their pets on creatures in the window. Raises as `ref_damage_events` does where no page covers it."""
        lo, hi = (None, None) if rw is None else (rw.lo, rw.hi)
        kind = self.blows_kind(rw)
        a = self.actors
        return self.once(("log_blows", kind, lo, hi), lambda: frames.log_events(self.ref, *kind).filter(col("type") == "damage", self.in_window(rw))
                         .join(a.filter(col("owner").is_not_null()).select(source="actor", actor="owner", source_entry="entry"), on="source")
                         .join(a.select("actor", "spec"), on="actor").join(a.filter(~col("friend"), ~col("player")).select("entry", "name", target="actor"), on="target")
                         .join(self.specs, on="spec", how="left")
                         .select("id", "actor", "sp", "ts", "entry", "name", amount=zero("amount") + zero("absorbed"), crit=(col("hit_type") == 2).fill_null(False),
                                 s=seconds(col("ts") - self.ref.zero_ms), spell=when(col("ability") == 1).then(0).otherwise("ability"),
                                 pet=when(col("source") != col("actor")).then("source_entry").otherwise(0), creature=col("target") * 1000 + zero("target_instance")))

    def blows_kind(self, rw):
        """(data type, hostility) of the events `log_blows` of the window reads."""
        had, self.ref.fallbacks = self.ref.fallbacks, set()
        try:
            MC.ref_damage_events(self.ref, *((None, None) if rw is None else (rw.lo, rw.hi)))
            return ("DamageTaken", "Enemies") if self.ref.fallbacks else FULL
        finally:
            self.ref.fallbacks |= had

    def log_casts(self, rw, check=True):
        """The casts the log's players pressed in the window."""
        lo, hi = (None, None) if rw is None else (rw.lo, rw.hi)
        self.ref.events("Casts", "Friendlies", lo, hi, check=check)
        return self.once(("log_casts", lo, hi), lambda: frames.log_made(self.ref).filter(~col("made"), ~col("ability").is_in(list(MC.NOT_A_CAST)), self.in_window(rw))
                         .join(self.actors.filter("member").select("spec", "role", source="actor"), on="source").join(self.specs, on="spec", how="left")
                         .select("id", "sp", "role", "target", t="ts", actor="source", spell="ability", s=seconds(col("ts") - self.ref.zero_ms)))

    def log_players(self):
        """{specialization: its players in the log, and the first of them}."""
        return self.actors.filter("member").join(self.specs, on="spec").group_by("sp").agg(players=pl.len(), first=col("actor").min())

    # ---------------------------------------------------------------- both

    def pressed(self, wins, rw, spells):
        """(the casts of both sides as abilities, each press once; the same before other ids of a name are left out). `side` 0 is the log, whose `s` are
        seconds of its clock; ours are the archive's, as each side's own reader has them."""
        key = "pressed", self.asked(wins), rw.lo, rw.hi
        if key not in self.kept:
            shape = ["side", "party", "place", "player", "sp", "t", "s", "spell", "name", "lname", "rank", "nth", "id"]
            names = self.names(spells, wins)
            ours = (self.spaced(self.casts(wins, MC.ALL_SOURCES), [*WHO, "spell"], ["t", "rank", "nth", "id"], 350, 350).filter(col("sp").is_not_null()).join(names, on="spell")
                    .with_columns(side=lit(1), player="guid", s=seconds(col("t"))).select(shape))
            log = (self.spaced(self.log_casts(rw), ["actor", "spell"], ["t", "id"], 250, 250).filter(col("sp").is_not_null()).join(names, on="spell")
                   .with_columns(side=lit(0), party=lit(-1, pl.Int64), place=lit(0, pl.Int64), player="actor", t="s", rank=lit(0, pl.Int64), nth="id").select(shape))
            ours, log = ours.pipe(shared), log.pipe(shared)
            part = ["party", "player", "lname"]
            one = pl.concat([self.spaced(ours, part, ["t", "spell"], 250, 1500).drop("t"), self.spaced(log, part, ["t", "spell"], .25, 1.5).drop("t")])
            self.kept[key] = one.pipe(shared), pl.concat([ours.drop("t"), log.drop("t")]).pipe(shared)
        return self.kept[key]
