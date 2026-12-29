"""Both sides of a comparison over any windows: the casts, hits and presses of our members and of the log's, as Polars frames computed once for every
analysis that reads them.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import functools
from collections import Counter

import frames
import polars as pl
from frames import deferred, seconds, shared, zero
from polars import col, lit, when

MC = None
ORDER_ROWS = ("rotation.dispel_cast", "rotation.external_cast", "rotation.stop_cast", "rotation.after_tank_cast")
VERIFIED = ("rotation.cast_verified", "rotation.cast_unverified")
WHO = ["party", "guid"]
CAST = ["party", "place", "guid", "t", "spell", "rank", "nth", "id", "source", "target_entry", "target"]
MEMBER = dict(party=pl.Int64, of=pl.Int64, place=pl.Int64, guid=pl.Int64, spec=pl.String, role=pl.String, kick=pl.Int64, own=pl.List(pl.Int64), start=pl.Int64, lo=pl.Float64, hi=pl.Float64)
_READ = {}              # `Ours.read`: (kind, the parties' players, spans) -> the lazy frame
LONG_MS = 300_000       # a window from here on reads the whole run
FULL = "DamageDone", "Friendlies"


def over(a, b):
    """a / b, null where b is null or 0."""
    return a / when(b != 0).then(b)


def classed(rows, kinds):
    """The rows that are of one of `kinds` [(whether a row is of it, `rank`, `source`, `spell`)], which exclude each other, with these three columns."""
    which = pl.coalesce(*(when(is_one).then(n) for n, (is_one, *_) in enumerate(kinds)))
    pick = lambda values: pl.coalesce(*(when(col("which") == n).then(v) for n, v in enumerate(values)))  # noqa: E731
    _, rank, source, spell = zip(*kinds)
    return (rows.with_columns(which=which).filter(col("which").is_not_null())
            .with_columns(rank=pick([lit(n, pl.Int64) for n in rank]), source=pick(source), spell=pick(spell)))


def count(x):
    return x.cast(pl.Int64)


@functools.cache
def of(ref, parties):
    """The `Sides` of a log and parties, one for every analysis of a report."""
    return Sides(ref, parties)


class Ours:
    """The members of parties: `wins` is [(party, its window)] in the milliseconds of the archive. `party` in a frame is the party's number among `parties` (`ids`),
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
        spans = None
        if not self.whole and all(w.hi - w.lo <= LONG_MS for _, w in wins):
            spans = {self.number[P]: (min(w.lo for Q, w in wins if Q is P) - pad, max(w.hi for Q, w in wins if Q is P) + pad) for P, _ in wins}
        # one frame for all who read these players' rows, whichever `Party` objects they hold: its `party` is a number
        name = kind, tuple((str(P.db.path), P.run, tuple(P.members)) for P in self.parties), None if spans is None else tuple(spans.items())
        if name not in _READ:
            _READ[name] = getattr(frames, kind)(self.parties, spans)
        return self.once(name, lambda: _READ[name])

    def asked(self, wins):
        return tuple((self.number[P], w.lo, w.hi) for P, w in wins)

    def ids(self, wins):
        """The `party` of each window in a frame of `members` or `casts`: the party's number, of its second window and the ones after it a number of their own."""
        seen, out = Counter(), []
        for P, _ in wins:
            out.append(self.number[P] + seen[P] * len(self.parties))
            seen[P] += 1
        return out

    def members(self, wins):
        """A row a member and window; `of` is the number of its party, whichever window it is."""
        def make():
            rows = [(n, self.number[P], i, g, m["spec"], m["role"], MC.SPEC_KIT.get(m["spec_id"], {}).get("kick"), sorted(MC.own_defensives(m["spec_id"])), int(P.start), float(w.lo), float(w.hi))
                    for n, (P, w) in zip(self.ids(wins), wins) for i, (g, m) in enumerate(P.members.items())]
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
        each = lambda rows, *drop: rows.rename({"party": "of"}).join(members.drop(drop), on=["of", "guid"]).drop("of")  # noqa: E731  (the rows once for every window)
        kind, asked = col("kind_of"), set(sources)
        e = (each(self.read("events", wins), "own", "sp", "role").filter(col("t").is_between(col("lo") - near, col("hi") + near + MC.VERIFY_MAX_MS))
             .with_columns(first=col("lo") - near, last=col("hi") + near, begun=col("t") - zero("read_ms"), lost=col("why").is_in(MC.NOT_CAST).fill_null(False), nth=col("t"),
                           within=col("t") <= col("hi") + near)).pipe(shared)
        inside, verified = e.filter("within"), e.filter(kind.is_in(VERIFIED))
        override = inside.filter(kind == "rotation.cast", col("what") == "override", zero("cast_id") != 0).select(*WHO, "t", "id", "spell", "cast_id").sort("t", "id").pipe(shared)

        spell, given = zero("spell") != 0, lambda name, other: when(zero(name) != 0).then(name).otherwise(other)
        made = [(kind.is_in(VERIFIED) & ~col("lost") & col("begun").is_between("first", "last"), 0, lit("rotation"), col("spell")),
                (col("within") & kind.is_in(["rotation.interrupt", "rotation.lust_order"]) & (col("what").is_null() | (col("what") == "kick") & col("kick").is_not_null()), 4,
                 when(col("what") == "kick").then(lit("kick")).otherwise(lit("lust")), when(col("what") == "kick").then("kick").otherwise("spell")),
                (col("within") & kind.is_in(["trinket.used", "consumable.used"]), 5, lit("item"), given("spell", "item"))]
        if "heal" in asked:
            made.append((col("within") & (kind == "rotation.blow_heal") & col("what").is_in(["cast", "own_cast"]), 2, lit("heal"), col("spell")))
        if "cooldown" in asked:
            made.append((col("within") & (kind == "cooldown.cast"), 3, lit("cooldown"), col("spell")))
        if "chain" in asked:
            made.append((col("within") & (kind == "pull.chain") & (col("t") >= col("start")) & col("result").is_in(["draw", "tag_cast", "ring"]) & (zero("cast_result") == 0), 7, lit("chain"),
                         when(spell).then("spell").when(col("result") == "ring").then(116844)))
        if "walk" in asked:
            made.append((col("within") & (kind == "encounter.move_ability") & (col("result") == "ok"), 8, lit("walk"), col("spell")))
        parts = [classed(e, made).with_columns(t=when(col("source") == "rotation").then("begun").otherwise("t")).select(CAST)]
        if "heal" in asked:
            renamed = override.group_by(*WHO, "t", "spell").agg(as_=col("cast_id").last())
            parts.append(inside.filter(kind == "heal.cast").join(renamed, on=[*WHO, "t", "spell"], how="left").with_columns(spell=pl.coalesce("as_", "spell"), rank=lit(1, pl.Int64), source=lit("heal"))
                         .join(verified.select(*WHO, "spell").unique(), on=[*WHO, "spell"], how="anti").select(CAST))
        # the casts ordered for a member, in the order their records are taken
        order = inside.filter(kind == "controller.order", spell, col("kind").is_in(MC.ORDER_KINDS))
        own = pl.concat([members.select(*WHO, spell="own").explode("spell"),
                         order.filter(col("kind").is_in(["defensive", "guard"]), (col("cover") == "self") | (col("target_guid") == col("guid"))).select(*WHO, "spell")]).unique()
        aura = (each(self.read("auras", wins)).filter(col("t").is_between(col("lo") - near, col("hi") + near)).join(own, on=[*WHO, "spell"], how="semi")
                .with_columns(target_entry=lit(None, pl.Int64), target=lit(None, pl.String), nth=col("t"), rank=lit(3, pl.Int64), source=lit("aura")))
        orders = classed(inside, [(kind.is_in(ORDER_ROWS) & (col("result").fill_null("ok") == "ok"), 0, lit("order"), col("spell")),
                                  ((kind == "rotation.defensive_order") & col("what").is_null(), 1, lit("order"), given("cast", "spell")),
                                  ((kind == "controller.order") & spell & col("kind").is_in(MC.ORDER_KINDS) & (col("state") == "fired"), 2, lit("order"), col("spell"))])
        ordered = pl.concat([orders.select(CAST), aura.select(CAST)]).filter(spell).sort(*WHO, "rank", "t", "id").with_columns(n=pl.int_range(pl.len()).over(WHO))
        base, ordered = pl.concat(parts).filter(spell).pipe(shared), ordered.pipe(shared)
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

    def landed(self, wins, sources):
        """The casts of `casts` that landed in the windows, each once and at its landing (mplus-compare's `landed_casts`), in the order of `t`."""
        return self.once(("landed", self.asked(wins), sources), lambda: self.read_landed(wins, sources))

    def read_landed(self, wins, sources):
        late = MC.VERIFY_MAX_MS
        wide = [(P, MC.Win(w.lo - late, w.hi)) for P, w in wins]
        spans = {self.number[P]: (w.lo - late, w.hi + late) for P, w in wins}
        cuts = pl.LazyFrame([(self.number[P], float(w.lo), float(w.hi)) for P, w in wins], schema=dict(party=pl.Int64, lo=pl.Float64, hi=pl.Float64), orient="row")
        spell, far = [*WHO, "spell"], 1 << 62
        near = lambda x: x.join(cuts, on="party").filter(col("t").is_between(col("lo") - late, col("hi") + late)).drop("lo", "hi")  # noqa: E731
        rows = near(self.read("events", wide).filter(col("kind_of").is_in(VERIFIED))).pipe(shared)
        lost = rows.filter(col("why").is_in(list(MC.LOST_CAST)).fill_null(False)).select(*spell, x="t")
        begun = rows.filter(~col("why").is_in(list(MC.LOST_CAST)).fill_null(False)).select(*spell, b=col("t") - zero("read_ms"))
        held = near(frames.payload(self.parties, {"rotation": ("cast",)}, dict(spell=pl.String, what=pl.String, outcome=pl.String), spans)
                    .with_columns(col("spell").cast(pl.Int64, strict=False)).filter(col("what").is_in(["face_hold", "face_hold_end"]))).pipe(shared)
        holds = held.filter(col("what") == "face_hold").select(*spell, h="t")
        ends = held.filter(col("what") == "face_hold_end").select(*spell, "outcome", "id", end="t")
        casting = lambda P, columns, mine: (f"select {', '.join(columns)} from member_sample where {mine} and flags & {MC.SAMPLE_CASTING} and spell is not null"  # noqa: E731
                                            if P.db.sampled else None)
        bars = near(frames.of_parties(self.parties, spans, dict(guid=pl.Int64, t=pl.Int64, spell=pl.Int64), casting))
        bars = (bars.sort(*spell, "t").with_columns(run=(col("t") - col("t").shift(1).over(spell) > 1.2 * MC.SAMPLE_MS).fill_null(True).cum_sum().over(spell).cast(pl.Int64))
                .select(*spell, "run", x="t")).pipe(shared)
        order = ["t", "rank", "nth", "id"]
        made = (self.spaced(self.casts(wide, sources), spell, order, 350, 350).sort(*WHO, *order)
                .with_columns(again=col("t").shift(-1).over(spell), row=pl.int_range(pl.len())).pipe(shared))
        asof = dict(by=spell, check_sortedness=False)
        # a cooldown row without a cast begun near it takes the first lost cast after it that no earlier row took
        alone = (made.filter(col("source") == "cooldown").sort("t").join_asof(begun.sort("b"), left_on="t", right_on="b", strategy="nearest", **asof)
                 .filter(~((col("t") - col("b")).abs() < 350).fill_null(False)))
        pairs = (alone.join(lost.with_row_index("lost"), on=spell).filter(col("x") > col("t"), col("x") <= col("t") + late)
                 .sort("row", "x", "lost").select("row", "lost"))

        def claim(found):
            gone, taken = set(), set()
            for row, x in found.iter_rows():
                if row not in gone and x not in taken:
                    gone.add(row)
                    taken.add(x)
            return pl.DataFrame({"row": list(gone)}, schema=dict(row=pl.Int64))
        gone = deferred(pairs, claim, dict(row=pl.Int64))
        x = (made.join(gone.with_columns(gone=lit(True)), on="row", how="left").with_columns(col("gone").fill_null(False), from_=col("t") - MC.HOLD_NEAR_MS)
             .sort("from_").join_asof(holds.sort("h"), left_on="from_", right_on="h", strategy="forward", **asof)
             .with_columns(h=when(col("h") <= col("t") + MC.HOLD_NEAR_MS).then("h"))
             .with_columns(at=col("h").fill_null(far)).sort("at").join_asof(ends.sort("end", "id"), left_on="at", right_on="end", strategy="forward", **asof)
             .filter(~col("outcome").is_in(["cancelled", "refused"]).fill_null(False), ~col("gone") | col("outcome").eq_missing("landed"))
             .sort("t").join_asof(bars.rename({"x": "first"}).sort("first"), left_on="t", right_on="first", strategy="forward", **asof)
             .with_columns(run=when((col("first") - col("t") <= 1.2 * MC.SAMPLE_MS) & (col("first") < col("again").fill_null(far))).then("run").otherwise(-1),
                           before=col("again").fill_null(far) - 1)
             .sort("before").join_asof(bars.sort("x"), left_on="before", right_on="x", strategy="backward", by=[*spell, "run"], check_sortedness=False))
        landed = (when(col("outcome").eq_missing("landed")).then("end").when(col("x").is_not_null())
                  .then(pl.min_horizontal(col("x") + MC.SAMPLE_MS // 2, col("again").fill_null(far))).otherwise("t"))
        return (x.drop("lo", "hi").with_columns(at=landed).join(cuts, on="party").filter(col("at").is_between("lo", "hi"))
                .sort("party", "place", "at", *order).select("party", "place", "guid", "sp", "spell", "source", t="at"))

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

    def bounds(self, rw):
        """The first and the last time stamp of the log's window; `rw` None: of the fight."""
        r = self.ref
        return (r.start_ms, r.end_ms or 10 ** 15) if rw is None else (r.zero_ms + int(round(rw.lo * 1000)), r.zero_ms + int(round(rw.hi * 1000)))

    def in_window(self, rw, at="ts"):
        """Whether an event is in the log's window; `rw` None: in the fight."""
        return col(at).is_between(*self.bounds(rw))

    def log_kind(self, rw):
        """The pages the party's damage in the window is read from."""
        had, self.ref.fallbacks = self.ref.fallbacks, set()
        try:
            MC.ref_damage_events(self.ref, *((None, None) if rw is None else (rw.lo, rw.hi)))
            return ("DamageTaken", "Enemies") if self.ref.fallbacks else FULL
        finally:
            self.ref.fallbacks |= had

    def log_blows(self, rw):
        """The hits of the log's players and their pets on creatures in the window. Raises as `ref_damage_events` does where no page covers it."""
        return self.blows_of(self.log_kind(rw)).filter(self.in_window(rw))

    def blows_of(self, kind):
        """The hits of `log_blows` that the pages of a kind hold, of every window."""
        a = self.actors
        return self.once(("log_blows", kind), lambda: frames.log_events(self.ref, *kind).filter(col("type") == "damage")
                         .join(a.filter(col("owner").is_not_null()).select(source="actor", actor="owner", source_entry="entry"), on="source")
                         .join(a.select("actor", "spec"), on="actor").join(a.filter(~col("friend"), ~col("player")).select("entry", "name", target="actor"), on="target")
                         .join(self.specs, on="spec", how="left")
                         .select("id", "actor", "sp", "ts", "entry", "name", amount=zero("amount") + zero("absorbed"), crit=(col("hit_type") == 2).fill_null(False),
                                 s=seconds(col("ts") - self.ref.zero_ms), spell=when(col("ability") == 1).then(0).otherwise("ability"),
                                 pet=when(col("source") != col("actor")).then("source_entry").otherwise(0), creature=col("target") * 1000 + zero("target_instance")))

    def log_casts(self, rw, check=True):
        """The casts the log's players pressed in the window."""
        lo, hi = (None, None) if rw is None else (rw.lo, rw.hi)
        self.ref.events("Casts", "Friendlies", lo, hi, check=check)
        return self.once("log_casts", self.read_log_casts).filter(self.in_window(rw, "t"))

    def read_log_casts(self):
        return (frames.log_made(self.ref).filter(~col("made"), ~col("ability").is_in(list(MC.NOT_A_CAST)))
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
