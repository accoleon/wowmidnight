"""`power`: the share of its full power each specialization holds as it casts, a log beside our keys.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import functools

import auras
import frames
import polars as pl
import stretch
from frames import seconds, zero
from polars import col, lit

MC = None
RESOURCE = pl.Struct(dict(type=pl.Int64, amount=pl.Int64, max=pl.Int64, cost=pl.Int64))
CAST = dict(why=pl.String, spell=pl.String, read_ms=pl.Int64, power_before=pl.Int64)
# a druid's `power_before` is the power of the form it stands in: Cat Form's energy, Bear Form's rage, else mana
FORM_OF_SPEC = {"Druid-Feral": 768, "Druid-Guardian": 5487}
# a cast that shifts into the form is written with what it read before the shift, a few milliseconds after the form's row
FORM_SETTLE_MS = 50
# a reading this large is mana: no form's power comes to it, and some casts read mana while the form's row says it stands
MANA_LEAST = 10_000


def held_readings(ref, rw, st, healers, side):
    """[(spec, spell, held %, paid)] rows of the log."""
    casts = (side.log_casts(rw).join(side.actors.filter("member").select("spec", actor="actor"), on="actor")
             .with_columns(first=col("id").min().over("actor")))
    found = frames.log_fields(ref, "Casts", "Friendlies", dict(found=("classResources", pl.List(RESOURCE))))
    mana = col("type").fill_null(-1) == 0
    got = (casts.join(found, on="id").explode("found").with_row_index("at").unnest("found")
           # 0 is mana, which only the healer runs short of; 4 is combo points.
           .filter(zero("max") != 0, col("type").fill_null(-1) != 4, ~mana | col("actor").is_in(healers)))
    ends = lit(1) if st.ends is None else pl.sum_horizontal([(col("s") <= end).cast(pl.Int64) for end in st.ends])
    return (got.sort("id", "at").group_by("id", maintain_order=True)
            .agg(col("spec", "spell", "first", "s").first(), row=pl.struct("amount", "max", "cost").sort_by(zero("cost") == 0, maintain_order=True).first())
            .unnest("row").sort("first", "id").select("spec", "spell", held=100 * col("amount") / col("max"), paid=zero("cost") != 0, times=ends)
            .filter(col("times") > 0).with_columns(copy=pl.int_ranges(0, col("times"))).explode("copy").drop("times", "copy"))


def our_readings(ctx, wins):
    """(spec, spell, held %) of the verified casts of our members that read a power, `held` of the most the member held, in the order of parties,
    members and casts."""
    parties = [P for P, _ in wins]
    members = pl.LazyFrame([(i, place, g, m["spec"], float(w.lo), float(w.hi)) for i, (P, w) in enumerate(wins) for place, (g, m) in enumerate(P.members.items())],
                           schema=dict(party=pl.Int64, place=pl.Int64, guid=pl.Int64, spec=pl.String, lo=pl.Float64, hi=pl.Float64), orient="row")
    reach = MC.ORDER_SAME_MS + MC.VERIFY_MAX_MS
    casts = (frames.payload(parties, {"rotation": ("cast_verified", "cast_unverified")}, CAST, {i: (w.lo - reach, w.hi + reach) for i, (_, w) in enumerate(wins)})
             .join(members, on=["party", "guid"]).with_columns(col("spell").cast(pl.Int64, strict=False), begun=col("t") - zero("read_ms"))
             .filter(~col("why").is_in(MC.NOT_CAST).fill_null(False), col("begun").cast(pl.Float64).is_between("lo", "hi"), zero("spell") != 0,
                     zero("power_before") > 0))
    # of a druid only the casts read in its specialization's form, where the archive records the auras
    druids = [(i, P) for i, (P, w) in enumerate(wins) if any(m["spec"] in FORM_OF_SPEC for m in P.members.values()) and MC.aura_casters(P.db)]
    if druids:
        marks = auras.ours([wins[i] for i, _ in druids], {P: i for i, P in druids})
        form = col("spec").replace_strict(FORM_OF_SPEC, default=None, return_dtype=pl.Int64)
        casts = casts.with_columns(form=form)
        aura = marks.rename({"spell": "form"})
        key = ["party", "guid", "form"]
        held = aura.select(key).unique().with_columns(known=lit(True))
        for ms in (FORM_SETTLE_MS, 1):
            casts = (auras.stands(casts.with_columns(at=seconds(col("begun") - ms)), aura, key).join(held, on=key, how="left")
                     .with_columns(stood=col("known").is_null() | col("up")).drop("at", "up", "known").rename({"stood": f"stood{ms}"}))
        casts = casts.filter(col("form").is_null() | (col("power_before") < MANA_LEAST) & col(f"stood{FORM_SETTLE_MS}") & col("stood1"))
    top = col("power_before").max().over("party", "guid")
    return casts.sort("party", "place", "begun", "t", "id").select("spec", "spell", held=100 * col("power_before") / top)


@functools.cache
def head(ctx):
    """(the section, the log's window, the keys compared)."""
    sec = MC.Section("power", "Power held at each cast, % of the most")
    rw = ctx.win.ref(ctx.ref, ctx.parties)
    st = stretch.compared(ctx, sec, rw)
    sec.sources += [f"reference {ctx.ref.label}: classResources of Casts/Friendlies, {rw.label}; ours {ctx.ours_label()}: `power_before` of the verified casts, "
                    f"{len(st.parties)} parties", "the power is the one a spell costs or the first the log names; full = 97 % of the most or more; ours: the most is the most the member held, "
                    "of a druid only the casts read in its spec's form (member_aura)"]
    return sec, rw, st


def stats(rows, *extra):
    """By spec and spell, in the order they are read, and by spec: the casts, the middle of the held power and the share at full."""
    full = 100 * (col("held") >= 97).sum() / pl.len()
    middle = col("held").sort()
    median = (middle.get((pl.len() - 1) // 2) + middle.get(pl.len() // 2)) / 2
    rows = rows.cache()
    return (rows.group_by("spec", "spell", maintain_order=True).agg(pl.len(), mid=median, full=full, *extra),
            rows.group_by("spec").agg(pl.len(), mid=median, full=full))


def plan(ctx):
    _, rw, st = head(ctx)
    out = {}
    out["ref_spell"], out["ref_spec"] = stats(held_readings(ctx.ref, rw, st, ctx.ref.by_role("healer"), ctx.sides()), col("paid").any())
    if st.parties:
        out["my_spell"], out["my_spec"] = stats(our_readings(ctx, st.parties))
    return out


def by_spell(got, side):
    """{(spec, spell): row} and {(spec, None): row}, and {spec: its spells in order}."""
    out, spells = {}, {}
    if f"{side}_spell" in got:
        for r in got[f"{side}_spell"].iter_rows(named=True):
            out[r["spec"], r["spell"]] = r
            spells.setdefault(r["spec"], {})[r["spell"]] = None
        out.update({(r["spec"], None): r for r in got[f"{side}_spec"].iter_rows(named=True)})
    return out, spells


def section(ctx, got):
    sec, _, st = head(ctx)
    wp = st.parties
    ref, ref_spells = by_spell(got, "ref")
    mine, my_spells = by_spell(got, "my")
    none = dict(len=0, mid=None, full=None, paid=False)
    for spec in ctx.specs()[0]:
        r, m = ref_spells.get(spec, {}), my_spells.get(spec, {})
        a, b = ref.get((spec, None), none), mine.get((spec, None), none)
        rows = [["all casts", None, None, a["len"], a["mid"], a["full"], b["len"], b["mid"], b["full"]]]
        rows += [[ctx.spells.name(s), s, "yes" if x["paid"] else "", x["len"], x["mid"], x["full"], y["len"], y["mid"], y["full"]]
                 for s in sorted(set(r) | set(m), key=lambda s: -ref.get((spec, s), none)["len"] - mine.get((spec, s), none)["len"] / max(1, len(wp)))
                 for x, y in [(ref.get((spec, s), none), mine.get((spec, s), none))]
                 if x["len"] >= 5 or y["len"] >= 5 * max(1, len(wp))]
        sec.table(spec, ["spell", "id", "costs", "ref casts", "ref held %", "ref at full %", "ours casts", "ours held %", "ours at full %"], rows)
    return sec
