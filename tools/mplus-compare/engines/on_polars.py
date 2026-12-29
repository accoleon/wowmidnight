"""audit, targets and census as Polars expressions over the Parquet columns of columns.py: each method returns finished report rows."""
import math

import polars as pl
from polars import col, lit, when

ORDER_ROWS = ("rotation.dispel_cast", "rotation.external_cast", "rotation.stop_cast", "rotation.after_tank_cast")
VERIFIED = ("rotation.cast_verified", "rotation.cast_unverified")
WHO = ["party", "guid"]
CAST = ["party", "place", "guid", "t", "spell", "rank", "nth", "id", "source", "target_entry", "target"]


def over(a, b):
    """a / b, null where b is null or 0."""
    return a / when(b != 0).then(b)


def zero(name):
    return col(name).fill_null(0)


def seconds(ms):
    """Milliseconds as the float every other reader has. Polars divides by a constant as a product with its inverse, which misses the last bit."""
    return ms / (ms * 0 + 1000)


def gather(frames):
    """The frames, computed together: what they share is computed once."""
    return [f.lazy() for f in pl.collect_all(frames)]


class Engine:
    def __init__(self, M, w, folder, threads=None):
        self.M, self.w, self.kept = M, w, {}
        self.hits, self.events, self.auras, self.names, self.log_hits, self.log_presses, self.actors = (
            pl.scan_parquet(f"{folder}/{f}.parquet") for f in ("hits", "events", "auras", "names", "log-hits", "log-casts", "log-actors"))
        shape = dict(party=pl.Int64, run=pl.Int64, place=pl.Int64, guid=pl.Int64, spec=pl.Int64, role=pl.String, kick=pl.Int64, own=pl.List(pl.Int64), start=pl.Int64,
                     lo=pl.Int64, hi=pl.Int64)
        self.members = {which: pl.LazyFrame([(k["party"], k["run"], i, m["guid"], m["spec"], m["role"], m["kick"], m["own"], k["start"], k["lo"], k["hi"])
                                             for k in w[which] for i, m in enumerate(k["members"])], schema=shape, orient="row") for which in ("run", "cut")}
        self.specs = pl.LazyFrame({"sp": range(len(w["specs"])), "spec": w["specs"]}, schema=dict(sp=pl.Int64, spec=pl.String))

    def once(self, name, make):
        """The frame, computed at its first use: several sections read it."""
        if name not in self.kept:
            self.kept[name] = make().collect().lazy()
        return self.kept[name]

    @staticmethod
    def spaced(x, part, order, same, other):
        """`x` without the rows too close behind the last one kept of their `part`: nearer than `same` (its spell again) or `other` (another spell).
        A row far enough from every row before it is kept whatever came before, so it starts a stretch of its own; the stretches are walked side by side."""
        t0, s0 = col("t").shift(1).over(part), col("spell").shift(1).over(part)
        walk = (x.sort(*part, *order).with_columns(n=pl.int_range(pl.len()).over(part), t0=t0, s0=s0)
                .with_columns(t1=when(col("s0") != col("spell")).then("t0").otherwise(None).forward_fill().over(part))
                .with_columns(free=col("t0").is_null() | (col("t") - col("t0") >= same) & (col("t1").is_null() | (col("t") - col("t1") >= other)))
                .with_columns(stretch=col("free").cum_sum().over(part)).drop("t0", "s0", "t1").collect())
        key = [*part, "stretch"]
        found = [walk.filter("free")]
        last, rest = found[0], walk.filter(~col("free")).lazy()
        while last.height:
            last = (rest.join(last.lazy().select(*key, n0="n", at="t", by="spell"), on=key)
                    .filter(col("n") > col("n0"), col("t") - col("at") >= when(col("spell") == col("by")).then(same).otherwise(other))
                    .filter(col("n") == col("n").min().over(key)).select(walk.columns).collect())
            found.append(last)
        return pl.concat(found).drop("n", "stretch", "free").lazy()

    def casts(self, which, sources):
        """Every cast of our members in their windows, whoever ordered it (mplus-compare's `our_casts`): the rows of `sources`, and each ordered cast
        without a row of its spell near it."""
        name = which, sources
        if name not in self.kept:
            self.kept[name] = self.read_casts(self.members[which], sources)
        return self.kept[name]

    def read_casts(self, members, sources):
        M, near = self.M, self.M.ORDER_SAME_MS
        kind, asked = col("kind_of"), set(sources)
        e = (self.events.join(members.drop("own", "spec", "role"), on=["run", "guid"]).filter(col("t").is_between(col("lo") - near, col("hi") + near + M.VERIFY_MAX_MS))
             .with_columns(first=col("lo") - near, last=col("hi") + near, begun=col("t") - zero("read_ms"), lost=col("why").is_in(M.NOT_CAST).fill_null(False), nth=col("t"),
                           within=col("t") <= col("hi") + near)).collect().lazy()
        inside, verified = e.filter("within"), e.filter(kind.is_in(VERIFIED))
        override = inside.filter(kind == "rotation.cast", col("what") == "override", zero("cast_id") != 0).select(*WHO, "t", "id", "spell", "cast_id").sort("t", "id").collect().lazy()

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
        order = inside.filter(kind == "controller.order", zero("spell") != 0, col("kind").is_in(M.ORDER_KINDS))
        own = pl.concat([members.select(*WHO, spell="own").explode("spell"),
                         order.filter(col("kind").is_in(["defensive", "guard"]), (col("cover") == "self") | (col("target_guid") == col("guid"))).select(*WHO, "spell")]).unique()
        aura = (self.auras.join(members, on=["run", "guid"]).filter(col("t").is_between(col("lo") - near, col("hi") + near)).join(own, on=[*WHO, "spell"], how="semi")
                .with_columns(target_entry=lit(None, pl.Int64), target=lit(None, pl.String), nth=col("t")))
        ordered = (pl.concat([part(inside.filter(kind.is_in(ORDER_ROWS), col("result").fill_null("ok") == "ok"), 0, "order"),
                              part(inside.filter(kind == "rotation.defensive_order", col("what").is_null()), 1, "order", spell=when(zero("cast") != 0).then("cast").otherwise("spell")),
                              part(order.filter(col("state") == "fired"), 2, "order"), part(aura, 3, "aura")])
                   .filter(zero("spell") != 0).sort(*WHO, "rank", "t", "id").with_columns(n=pl.int_range(pl.len()).over(WHO)))
        base, ordered = gather([pl.concat(parts).filter(zero("spell") != 0), ordered])
        other = pl.concat([override.select(*WHO, "spell", also="cast_id"), override.select(*WHO, spell="cast_id", also="spell")]).unique()
        called = pl.concat([ordered.select(*WHO, "n", "t", also="spell"), ordered.join(other, on=[*WHO, "spell"]).select(*WHO, "n", "t", "also")]).unique()
        seen = pl.concat([base.select(*WHO, "t", also="spell"), verified.filter("lost").select(*WHO, t="begun", also="spell")]).drop_nulls().sort("t")
        taken = (called.sort("t").join_asof(seen.with_columns(found="t"), on="t", by=[*WHO, "also"], strategy="nearest", tolerance=near, check_sortedness=False)
                 .filter(col("found").is_not_null()).select(*WHO, "n").unique())
        mapped = (ordered.join(override.select(*WHO, "spell", "cast_id", at="t"), on=[*WHO, "spell"]).filter((col("at") - col("t")).abs() <= near)
                  .group_by(*WHO, "n").agg(as_=col("cast_id").sort_by("at", maintain_order=True).first()))
        left = ordered.join(taken, on=[*WHO, "n"], how="anti").join(mapped, on=[*WHO, "n"], how="left").with_columns(spell=pl.coalesce("as_", "spell")).drop("as_").collect()
        clash = (called.join(left.lazy().select(*WHO, by="n", at="t", also="spell"), on=[*WHO, "also"]).filter(col("by") < col("n"), (col("at") - col("t")).abs() <= near)
                 .select(*WHO, "n", "by").unique().collect())
        kept = []
        while left.height:      # an order counts when none before it that counts is of the same cast
            waits = clash.join(left.select(*WHO, by="n"), on=[*WHO, "by"], how="semi")
            now = left.join(waits, on=[*WHO, "n"], how="anti")
            kept.append(now)
            out = clash.join(now.select(*WHO, by="n"), on=[*WHO, "by"], how="semi")
            left = left.join(now, on=[*WHO, "n"], how="anti").join(out, on=[*WHO, "n"], how="anti")
        extra = [pl.concat(kept).lazy().with_columns(rank=lit(9, pl.Int64), nth="n", id="n").select(CAST)] if kept else []
        return (pl.concat([base.filter(col("source").is_in(sources)), *extra]).join(members.select(*WHO, "spec", "role", "lo", "hi"), on=WHO)
                .filter(col("t").is_between("lo", "hi")).with_columns(s=seconds(col("t") - col("lo"))).collect().lazy())

    def our_hits(self, which):
        return self.once(f"our_hits_{which}", lambda: self.hits.join(self.members[which].select("run", "guid", "party", "place", "spec", "lo", "hi"), on=["run", "guid"])
                         .filter(col("t").is_between("lo", "hi")).with_columns(s=seconds(col("t") - col("lo"))).drop("run", "lo", "hi"))

    def in_window(self):
        w, at = self.w["log_window"], self.w["zero_ms"]
        return col("ts").is_between(at + round(w["lo"] * 1000), at + round(w["hi"] * 1000))

    def log_blows(self):
        a = self.actors
        return self.once("log_blows", lambda: self.log_hits.join(a.filter(col("owner").is_not_null()).select(source="actor", actor="owner", source_entry="entry"), on="source")
                         .join(a.select("actor", "spec"), on="actor").join(a.filter(~col("friend"), ~col("player")).select("entry", "name", target="actor"), on="target")
                         .join(self.specs, on="spec", how="left")
                         .select("id", "actor", "sp", "ts", "amount", "crit", "entry", "name", s=seconds(col("ts") - self.w["zero_ms"]), spell=when(col("ability") == 1).then(0).otherwise("ability"),
                                 pet=when(col("source") != col("actor")).then("source_entry").otherwise(0), creature=col("target") * 1000 + col("instance"), within=self.in_window()))

    def log_casts(self):
        return self.once("log_casts", lambda: self.log_presses.filter(~col("made"), ~col("ability").is_in(list(self.M.NOT_A_CAST)))
                         .join(self.actors.filter("member").select("spec", "role", source="actor"), on="source").join(self.specs, on="spec", how="left")
                         .select("id", "sp", "role", "target", t="ts", actor="source", spell="ability", s=seconds(col("ts") - self.w["zero_ms"]), within=self.in_window()))

    def pressed(self):
        """(the casts of both sides as abilities, each press once; the same before other ids of a name are left out). The log's `at` are seconds, ours the
        archive's milliseconds, as each side's own reader has them."""
        if "pressed" not in self.kept:
            shape = ["side", "party", "place", "player", "sp", "t", "s", "spell", "name", "lname", "rank", "nth", "id"]
            ours = (self.spaced(self.casts("run", self.M.ALL_SOURCES), [*WHO, "spell"], ["t", "rank", "nth", "id"], 350, 350).filter(col("spec").is_not_null()).join(self.names, on="spell")
                    .with_columns(side=lit(1), player="guid", sp="spec", s=seconds(col("t"))).select(shape))
            log = (self.spaced(self.log_casts().filter("within"), ["actor", "spell"], ["t", "id"], 250, 250).filter(col("sp").is_not_null()).join(self.names, on="spell")
                   .with_columns(side=lit(0), party=lit(-1, pl.Int64), place=lit(0, pl.Int64), player="actor", t="s", rank=lit(0, pl.Int64), nth="id").select(shape))
            ours, log = gather([ours, log])
            key = ["party", "player", "lname"]
            one = pl.concat([self.spaced(ours, key, ["t", "spell"], 250, 1500).drop("t"), self.spaced(log, key, ["t", "spell"], .25, 1.5).drop("t")])
            self.kept["pressed"] = one, pl.concat([ours.drop("t"), log.drop("t")])
        return self.kept["pressed"]

    def log_minutes(self):
        return (self.w["log_window"]["hi"] - self.w["log_window"]["lo"]) / 60

    def our_minutes(self):
        return self.members["run"].filter(col("spec").is_not_null()).group_by(sp="spec").agg(ours_min=(col("hi") - col("lo")).sum() / 60000)

    # ---------------------------------------------------------------- audit

    def audit(self):
        M, w = self.M, self.w
        casts, ours, log = self.casts("cut", ("rotation", "heal")), self.our_hits("cut"), self.log_blows().filter("within")
        cuts = pl.LazyFrame({"copy": range(len(w["cuts"])), "until": w["cuts"]}, schema=dict(copy=pl.Int64, until=pl.Float64))
        # one copy of each log player for every compared key, cut at that key's stretch
        copied = lambda x: (x.filter(col("sp").is_not_null()).join(cuts, how="cross").filter(col("s") <= col("until"))  # noqa: E731
                            .with_columns(side=lit(0), player=col("copy") * 100000 + col("actor")))
        mine = lambda x: x.filter(col("spec").is_not_null()).with_columns(side=lit(1), copy="party", player=col("party") * 10 + col("place"), sp="spec")  # noqa: E731
        who = ["side", "copy", "player", "sp"]
        second = col("s").floor().cast(pl.Int64)
        h = pl.concat([x.select(*who, "s", "spell", "amount", "pet", "crit", "creature", "t", "id", sec=second) for x in (mine(ours), copied(log.rename({"ts": "t"})))])
        c = pl.concat([mine(casts).select(*who, "s", "spell", "t", "rank", "nth", "id"),
                       copied(self.log_casts().filter("within")).select(*who, "s", "spell", "t", rank=lit(0, pl.Int64), nth="id", id="id")])
        n = col("creature").n_unique().cast(pl.Int64)
        struck = pl.concat([ours.filter(col("amount") > 0).group_by(copy="party", sec=second).agg(n=n).select("copy", "sec", "n", side=lit(1)),
                            log.filter(col("amount") > 0).group_by(sec=second).agg(n=n).join(cuts, how="cross").select("copy", "sec", "n", side=lit(0))])
        h, c, struck = gather([h, c, struck])
        fights = (pl.concat([h.select(*who, "s"), c.select(*who, "s")]).sort("side", "player", "s")
                  .with_columns(fight=((col("s") - col("s").shift(1)).over("side", "player") > M.GAP_S).fill_null(True).cum_sum())
                  .group_by(*who, "fight").agg(a=col("s").min(), b=col("s").max()))
        bins = h.group_by(*who, "sec").agg(n=n, amount=col("amount").filter(col("amount") > 0).sum())
        seven = col("n") >= 7
        player = (fights.group_by(who).agg(secs=(col("b") - col("a") + 1).sum())
                  .join(bins.group_by(who).agg(damage=col("amount").sum(), bins=pl.len().cast(pl.Int64), struck=col("n").sum(), damage7=col("amount").filter(seven).sum(), secs7=seven.sum().cast(pl.Int64)),
                        on=who, how="left").with_columns(pl.col("damage", "bins", "struck", "damage7", "secs7").fill_null(0)))
        fights, player = gather([fights, player])
        total = player.group_by("side", "sp").agg(pl.col("damage", "secs", "damage7", "secs7").sum(), struck=over(col("struck").sum(), col("bins").sum()), players=pl.len().cast(pl.Int64))
        side = lambda x, i: x.filter(col("side") == i).drop("side")  # noqa: E731
        spec = (self.specs.join(side(total, 0), on="sp", how="left").join(side(total, 1), on="sp", how="left", suffix="_o").sort("sp")
                .with_columns(log=over(col("damage"), col("secs")), ours=over(col("damage_o"), col("secs_o")), log7=over(col("damage7"), col("secs7")), ours7=over(col("damage7_o"), col("secs7_o")))
                .select("spec", col("damage") / w["copies"], col("secs") / w["copies"], "log", col("damage_o") / col("players_o"), col("secs_o") / col("players_o"), "ours",
                        ratio=over(col("ours"), col("log")), struck="struck", struck_o="struck_o", log7="log7", ours7="ours7", ratio7=over(col("ours7"), col("log7"))))
        rate = player.group_by("side", "copy", "sp").agg(rate=over(col("damage").sum(), col("secs").sum()))
        keys = pl.LazyFrame({"i": range(len(w["cut"])), "party": [k["party"] for k in w["cut"]]}, schema=dict(i=pl.Int64, party=pl.Int64)).with_columns(
            copy=col("i") if w["ends"] else lit(0, pl.Int64))
        party = (keys.join(side(rate, 1).rename({"copy": "party"}), on="party").group_by("i", "copy")
                 .agg(col("rate").sum().alias("all"), *[col("rate").filter(col("sp") == i).sum().alias(f"s{i}") for i in range(len(w["specs"]))])
                 .join(side(rate, 0).group_by("copy").agg(log=col("rate").sum()), on="copy", how="left").sort(-col("all"), "i")
                 .select("i", "all", over(col("all"), col("log")).alias("of"), *[pl.col(f"s{i}") for i in range(len(w["specs"]))]))
        out = dict(zip(("spec", "party", "abilities", "creatures"), (x.rows() for x in pl.collect_all([spec, party, self.abilities(h, c, total), self.creatures(h, struck, fights, total)]))))
        return out

    def abilities(self, h, c, total):
        """A row per spell of either side, by damage a second."""
        first = ["player", "phase", "t", "rank", "nth", "id"]
        x = pl.concat([h.filter(col("amount") > 0).select("side", "sp", "player", "t", "id", "spell", "amount", "crit", pet=col("pet") != 0, phase=lit(0), rank=lit(0, pl.Int64), nth=lit(0, pl.Int64)),
                       c.select("side", "sp", "player", "t", "id", "spell", amount=lit(0, pl.Int64), crit=lit(None, pl.Boolean), pet=lit(False), phase=lit(1), rank="rank", nth="nth")])
        key = ["sp", "pet", "spell"]
        a = (x.sort(first).with_row_index("seen").group_by("side", *key).agg(col("amount").sum(), hits=(col("phase") == 0).sum().cast(pl.Int64), crits=col("crit").sum().cast(pl.Int64),
             plain=col("amount").filter(~col("crit")).sum(), casts=(col("phase") == 1).sum().cast(pl.Int64), seen=col("seen").min()).join(self.names, on="spell").collect().lazy())
        log, ours = a.filter(col("side") == 0), a.filter(col("side") == 1)
        # the same ability under another id on our side
        alias = log.sort("seen").group_by("sp", "lname").agg(to_pet=col("pet").last(), to_spell=col("spell").last())
        moved = (ours.join(log, on=key, how="anti").join(alias, on=["sp", "lname"]).join(ours.select("sp", to_pet="pet", to_spell="spell"), on=["sp", "to_pet", "to_spell"], how="anti")
                 .sort("seen").unique(["sp", "to_pet", "to_spell"], keep="first", maintain_order=True).select(*key, "to_pet", "to_spell"))
        ours = ours.join(moved, on=key, how="left").with_columns(pet=pl.coalesce("to_pet", "pet"), spell=pl.coalesce("to_spell", "spell")).drop("to_pet", "to_spell")
        plain = col("hits") - col("crits")
        s = (pl.concat([log, ours]).join(total.select("side", "sp", "secs", total="damage"), on=["side", "sp"])
             .with_columns(per=when(col("casts") != 0).then("casts").when(~col("pet")).then(col("casts").sum().over("side", "sp", "lname")).otherwise(0))
             .select("side", *key, "amount", "casts", cpm=over(col("casts"), col("secs") / 60), hits_cast=over(col("hits"), col("per")), share=over(col("amount"), col("total")).fill_null(0) * 100,
                     per_hit=over(col("amount"), col("hits")), crit=over(col("crits"), col("hits")) * 100, rate=over(col("amount"), col("secs")), plain=when(plain >= 5).then(col("plain") / plain)))
        side = lambda i: s.filter(col("side") == i).drop("side")  # noqa: E731
        amount, casts, amount_o, casts_o, r, ro = (zero(n) for n in ("amount", "casts", "amount_o", "casts_o", "rate", "rate_o"))
        ratio = over(ro, r)
        flag = (when(amount > 0, amount_o == 0).then(lit("MISSING")).when(amount_o > 0, amount == 0).then(lit("ours-only"))
                .when(casts > 0, casts_o == 0, amount == 0).then(lit("MISSING (cast)")).when(casts_o > 0, casts == 0, amount_o == 0).then(lit("ours-only (cast)"))
                .when(ratio < 0.6).then(lit("low")).otherwise(lit("")))
        mark = when("pet").then(lit("[pet] ")).otherwise(lit(""))
        return (s.select(key).unique().join(side(0), on=key, how="left").join(side(1), on=key, how="left", suffix="_o").join(self.names, on="spell")
                .filter(amount + casts + amount_o + casts_o > 0)
                .sort("sp", -(r + ro), pl.format("('{}', {})", when("pet").then(lit("pet")).otherwise(lit("")), "spell"))
                .select("sp", "spell", (mark + col("name")).str.slice(0, 40), "cpm", "hits_cast", "share", "per_hit", "crit", "rate", "cpm_o", "hits_cast_o", "share_o", "per_hit_o", "rate_o",
                        ratio=ratio, lost=r - ro, flag=flag, crit_o="crit_o", plain="plain", plain_o="plain_o", plain_ratio=over(col("plain_o"), col("plain"))))

    def creatures(self, h, struck, fights, total):
        """The damage a second by class of creatures struck: all of it, then the largest abilities."""
        M, classes = self.M, len(self.M.CREATURE_CLASSES)
        cls = pl.coalesce(*[when(col("n").is_between(lo, 10 ** 9 if hi == math.inf else hi)).then(i) for i, (lo, hi, _) in enumerate(M.CREATURE_CLASSES)]).cast(pl.Int64)
        st, spell = struck.select("side", "copy", "sec", cls=cls), ["sp", "pet", "lname"]
        secs = (fights.with_columns(sec=pl.int_ranges(col("a").floor().cast(pl.Int64), col("b").floor().cast(pl.Int64) + 1)).explode("sec")
                .join(st, on=["side", "copy", "sec"]).group_by("side", "sp", "cls").agg(secs=pl.len().cast(pl.Int64)))
        hit = h.filter(col("amount") > 0).join(st, on=["side", "copy", "sec"]).join(self.names, on="spell").with_columns(pet=col("pet") != 0)
        named = hit.group_by(*spell, "name").agg(last=pl.struct(1 - col("side"), "player", "t", "id").max()).sort("last").group_by(spell).agg(col("name").last())
        d = hit.group_by("side", "cls", *spell).agg(damage=col("amount").sum(), hits=pl.len().cast(pl.Int64))
        every = secs.group_by("side", "sp").agg(every=col("secs").sum())
        quote = when(col("lname").str.contains("'", literal=True)).then(lit('"')).otherwise(lit("'"))
        text = pl.format("({}, {}{}{})", when("pet").then(lit("True")).otherwise(lit("False")), quote, "lname", quote)
        top = (d.group_by("side", *spell).agg(col("damage").sum()).join(every, on=["side", "sp"], how="left").group_by(spell).agg(rate=(col("damage") / col("every").fill_null(0).clip(1)).sum())
               .sort("sp", -col("rate"), text).with_columns(place=pl.int_range(1, pl.len() + 1).over("sp")).filter(col("place") <= M.CREATURE_ABILITIES).join(named, on=spell)
               .select(*spell, "place", label=(when("pet").then(lit("[pet] ")).otherwise(lit("")) + col("name")).str.slice(0, 40)))
        whole = self.specs.select("sp", pet=lit(None, pl.Boolean), lname=lit(None, pl.String), place=lit(0, pl.Int64), label=lit("all damage"))
        sums = pl.concat([d.group_by("side", "sp", "cls").agg(pl.col("damage", "hits").sum()).with_columns(place=lit(0, pl.Int64)),
                          d.join(top, on=spell).select("side", "sp", "cls", "damage", "hits", "place")])

        def one(i):
            of = lambda x: x.filter(col("side") == i).drop("side")  # noqa: E731
            return (pl.concat([whole, top]).join(pl.LazyFrame({"cls": range(classes)}, schema=dict(cls=pl.Int64)), how="cross").join(of(secs), on=["sp", "cls"], how="left")
                    .join(of(total).select("sp", "players"), on="sp", how="left").join(of(sums), on=["sp", "cls", "place"], how="left")
                    .select("sp", "place", "cls", "label", secs=zero("secs"), damage=zero("damage"), hits=zero("hits"), players=zero("players").clip(1)))
        cells = lambda x: [when(col(f"secs{x}") != 0).then(col(f"secs{x}") / col(f"players{x}")).alias(f"a{x}"), over(col(f"damage{x}"), col(f"secs{x}")).alias(f"b{x}"),  # noqa: E731
                           over(col(f"hits{x}"), col(f"secs{x}")).alias(f"c{x}"), over(col(f"damage{x}"), col(f"hits{x}")).alias(f"d{x}")]
        short = over(col("damage"), col("secs")) - over(col("damage_o"), col("secs_o"))
        fewer = when(col("hits") > 0, col("hits_o") > 0).then((over(col("hits"), col("secs")) - over(col("hits_o"), col("secs_o"))) * col("damage") / col("hits")).otherwise(short)
        return (one(0).join(one(1), on=["sp", "place", "cls"], suffix="_o").filter(when(col("place") == 0).then(col("secs") + col("secs_o")).otherwise(col("hits") + col("hits_o")) > 0)
                .sort("sp", "place", "cls").select("sp", "label", "cls", *cells(""), *cells("_o"), short=short, fewer=fewer, smaller=short - fewer))

    # ---------------------------------------------------------------- targets

    def targets(self):
        M, w, s = self.M, self.w, self.M.TARGETS_S
        (pressed, _), log, ours = self.pressed(), self.log_blows(), self.our_hits("run")
        blow = pl.concat([ours.select("party", "creature", "spell", "amount", "spec", side=lit(1), player="guid", s=seconds(col("t"))),
                          log.filter("within").select("creature", "spell", "amount", side=lit(0), party=lit(-1, pl.Int64), player="actor", s="s", spec="sp").select(
                              "party", "creature", "spell", "amount", "spec", "side", "player", "s")])
        one = ["side", "party", "player", "creature"]
        # a player's blows on a creature no more than two reaches apart hold every moment between them within reach of one
        bucket = lambda x: (x / 10).floor().cast(pl.Int64)  # noqa: E731
        reach = (blow.select(*one, "s").sort(*one, "s").with_columns(n=((col("s") - col("s").shift(1)).over(one) > 2 * s).fill_null(True).cum_sum()).group_by(*one, "n").agg(a=col("s").min(), b=col("s").max())
                 .with_columns(bucket=pl.int_ranges(bucket(col("a") - s), bucket(col("b") + s) + 1)).explode("bucket").rename({"player": "by"}))
        first = self.actors.filter("member").join(self.specs, on="spec").group_by("sp").agg(first=col("actor").min())
        p = pressed.join(first, on="sp", how="left").filter((col("side") == 1) | (col("player") == col("first"))).with_row_index("cast_no").with_columns(bucket=bucket(col("s"))).collect().lazy()
        near = (p.select("cast_no", "side", "party", "player", "s", "bucket").join(reach, on=["side", "party", "bucket"])
                .filter(col("by") != col("player"), col("a") <= col("s") + s, col("b") >= col("s") - s).group_by("cast_no").agg(others=col("creature").n_unique()))
        grp = pl.coalesce(*[when(col("others") <= top).then(i) for i, (top, _) in enumerate(M.TARGET_GROUPS)]).cast(pl.Int64)
        g = p.join(near, on="cast_no", how="left").with_columns(grp=grp).sort("s").collect().lazy()
        dealt = (blow.filter(col("spec").is_not_null()).join(self.names, on="spell").with_columns(until=col("s") + M.CAST_LATE_S).sort("until")
                 .join_asof(g.select("side", "party", "player", "name", "sp", "grp", at="s"), left_on="until", right_on="at", by=["side", "party", "player", "name"], strategy="backward", coalesce=False,
                            check_sortedness=False)
                 .filter(col("grp").is_not_null(), col("s") - col("at") <= M.HIT_AFTER_S).group_by("side", "sp", "name", "grp").agg(damage=col("amount").sum()))
        ability = ["sp", "name"]
        inside = g.filter(col("grp").is_not_null())
        dealt, casts, every = gather([dealt, inside.group_by("side", *ability, "grp").agg(casts=pl.len().cast(pl.Int64)),
                                      inside.sort("side", "party", "place", "s", "name").with_row_index("seen").group_by(ability).agg(
                                          c0=(col("side") == 0).sum().cast(pl.Int64), c1=(col("side") == 1).sum().cast(pl.Int64), seen=col("seen").min())])
        listed = (every.join(self.our_minutes(), on="sp", how="left").join(dealt.filter(col("damage") > 0), on=ability, how="semi")
                  .filter((col("c0") / self.log_minutes() >= M.TARGETS_CPM) | (col("c1") / col("ours_min") >= M.TARGETS_CPM).fill_null(False)))
        both = listed.join(pl.LazyFrame({"grp": range(len(M.TARGET_GROUPS))}, schema=dict(grp=pl.Int64)), how="cross")
        for i in (0, 1):
            at = [*ability, "grp"]
            both = (both.join(casts.filter(col("side") == i).select(*at, col("casts").alias(f"n{i}")), on=at, how="left").join(dealt.filter(col("side") == i).select(*at, col("damage").alias(f"d{i}")), on=at, how="left")
                    .with_columns(zero(f"n{i}"), zero(f"d{i}")).with_columns(col(f"n{i}").sum().over("sp", "grp").alias(f"all{i}")))
        groups = both.sort("sp", -col("c0"), "seen", "grp").select("sp", "name", "grp", "n0", "d0", "all0", "n1", "d1", "all1")
        return dict(zip(("groups", "aims"), (x.rows() for x in pl.collect_all([groups, self.aims(log, ours, bucket)]))))

    def aims(self, log, ours, bucket):
        """What the dealers' targeted casts name while creatures of several entries live."""
        M, dealer = self.M, ~col("role").is_in(["tank", "healer"])
        life = pl.concat([log.filter(col("entry") != 0).group_by("creature").agg(col("entry").first(), a=col("s").min(), b=col("s").max()).select("entry", "a", "b", side=lit(0), party=lit(-1, pl.Int64)),
                          ours.group_by("party", "creature").agg(col("entry").first(), a=seconds(col("t").min()), b=seconds(col("t").max())).select("entry", "a", "b", side=lit(1), party="party")])
        named = self.casts("run", ("rotation",)).filter(dealer, zero("target_entry") != 0)
        aim = (pl.concat([self.log_casts().filter(dealer).join(self.actors.select("entry", target="actor"), on="target").join(log.select("entry").unique(), on="entry", how="semi")
                          .select("s", aimed="entry", side=lit(0), party=lit(-1, pl.Int64)), named.select(s=seconds(col("t")), aimed="target_entry", side=lit(1), party="party")])
               .with_row_index("n").with_columns(bucket=bucket(col("s"))))
        beside = (aim.join(life.with_columns(bucket=pl.int_ranges(bucket(col("a")), bucket(col("b")) + 1)).explode("bucket"), on=["side", "party", "bucket"]).filter(col("s").is_between("a", "b"))
                  .group_by("n", "side", "aimed", "entry").agg(count=pl.len()).with_columns(living=col("count").sum().over("n"), entries=pl.len().over("n"), there=(col("entry") == col("aimed")).any().over("n")))
        e = (beside.filter(col("entries") >= 2, col("there")).group_by("side", "entry").agg(n=pl.len(), on=(col("entry") == col("aimed")).mean(), even=(col("count") / col("living")).mean())
             .filter(col("n") >= M.AIM_CASTS))
        name = pl.concat([log.sort("id").group_by("entry").agg(col("name").last()).with_columns(rank=lit(0)),
                          named.sort("party", "place", "t", "rank", "nth").group_by(entry="target_entry").agg(name=col("target").last()).with_columns(rank=lit(1))]
                         ).sort("rank").unique("entry", keep="first", maintain_order=True)
        return (e.filter(col("side") == 0).join(e.filter(col("side") == 1), on="entry", how="left", suffix="_o").join(name, on="entry", how="left")
                .sort(-col("on"), col("entry").cast(pl.String)).select("entry", "name", "on", "even", "on_o", "even_o"))

    # ---------------------------------------------------------------- census

    def census(self):
        (pressed, once), log = self.pressed(), self.log_blows()
        listed = lambda x, spec: x.filter(col(spec).is_not_null(), col("spell") != 0, col("pet") == 0).join(self.names, on="spell").group_by(sp=spec, lname="lname").agg(n=pl.len())  # noqa: E731
        ability, players = ["sp", "lname"], self.actors.filter("member").group_by("spec").agg(players=pl.len())
        # the id an ability is listed by: the log's last cast of the name up to this specialization, else our last
        log_id = (once.filter(col("side") == 0).select("lname", "spell", "player", "s", "id", of="sp").join(self.specs.select("sp"), how="cross").filter(col("of") <= col("sp"))
                  .sort("of", "player", "s", "id").group_by(ability).agg(log_id=col("spell").last()))
        our_id = once.filter(col("side") == 1).sort("party", "place", "s", "rank", "nth", "id").group_by("lname").agg(our_id=col("spell").last())
        rcpm, ocpm, rhits, ohits = (col(n) for n in ("rcpm", "ocpm", "rhits", "ohits"))
        made = ((ocpm < rcpm) & (rhits > 0) & (ohits > 0) & ((ocpm == 0) | (rhits / rcpm < 2)) & (ohits / rhits > 1.25 * ocpm / rcpm)).fill_null(False)
        rows = (pressed.group_by(ability).agg(log=(col("side") == 0).sum().cast(pl.Int64), ours=(col("side") == 1).sum().cast(pl.Int64)).join(self.specs, on="sp").join(players, on="spec", how="left")
                .join(self.our_minutes(), on="sp", how="left").join(listed(log.filter("within"), "sp").rename({"n": "h0"}), on=ability, how="left")
                .join(listed(self.our_hits("run"), "spec").rename({"n": "h1"}), on=ability, how="left").join(log_id, on=ability, how="left").join(our_id, on="lname", how="left")
                .with_columns(minutes=self.log_minutes() * zero("players").clip(1), spell=pl.coalesce("log_id", "our_id"))
                .with_columns(rcpm=col("log") / col("minutes"), ocpm=over(col("ours"), col("ours_min")), rhits=zero("h0") / col("minutes"), ohits=over(zero("h1"), col("ours_min")))
                .with_columns(made=made).join(self.names.select("spell", "name"), on="spell").sort("sp", -(rcpm + ocpm.fill_null(0)), "lname")
                .select("sp", "spell", "name", "rcpm", "ocpm", over(ocpm, rcpm).alias("ratio"), "rhits", "ohits",
                        flag=when("made").then(lit("triggered")).when(col("log") > 0, col("ours") == 0).then(lit("never cast")).when(col("log") == 0).then(lit("ours-only")).otherwise(lit("")),
                        a=when("made").then("rhits").otherwise("rcpm"), b=when("made").then("ohits").otherwise("ocpm")))
        return dict(zip(("minutes", "abilities"), (x.rows() for x in pl.collect_all([self.our_minutes(), rows]))))
