"""`uses`: when each side uses its cooldowns in a window, a log beside our keys.

`MC` is the mplus-compare module, set by whoever loads this one.
"""

import functools

import auras
import frames
import polars as pl
import sides
import stretch
from frames import seconds, zero
from polars import col, lit, when

MC = None
# the reasons of a cast that ran and did not land; a face_hold row begins within HOLD_NEAR_MS of its cast; a member_sample row is written each
# SAMPLE_MS and has the flag SAMPLE_CASTING while the member's cast bar runs
LOST_CAST = ("cancelled_by_core", "failed_cast_end")
HOLD_NEAR_MS, SAMPLE_MS, SAMPLE_CASTING = 120, 500, 8
CAST_END = dict(why=pl.String, what=pl.String, spell=pl.String, read_ms=pl.Int64, outcome=pl.String)
BAR = dict(party=pl.Int64, guid=pl.Int64, t=pl.Int64, spell=pl.Int64)
MEMBER, CAST = ["party", "guid"], ["party", "guid", "spell"]


def lost_ends(pairs):
    """(i, gone) of the cooldown rows of `pairs` (i, the lost cast n, its time lost): each takes the first lost cast after it that no row before it
    took. Which one is left depends on the rows before, and both are few: they are walked."""
    taken, gone = set(), {}
    for i, n, at in pairs.sort("i", "lost", "n").select("i", "n", "lost").iter_rows():
        if i not in gone and n not in taken:
            taken.add(n)
            gone[i] = at
    return pl.DataFrame({"i": list(gone), "gone": list(gone.values())}, schema=dict(i=pl.Int64, gone=pl.Int64))


def bar_rows(wins, span):
    """The samples of the members with their cast bar running."""
    for P, _ in wins:
        if P.db.sampled:
            P.db.q("select t, spell from member_sample limit 0")
    make = lambda P, mine: f"select guid, t, spell from member_sample where {mine} and flags & {SAMPLE_CASTING} and spell is not null" if P.db.sampled else None  # noqa: E731
    return pl.defer(lambda: frames.joined(frames.of_parties([P for P, _ in wins], span, make), BAR).collect(), schema=BAR)


def landed(side, wins, before):
    """The casts of our members that landed from `before` s ahead of each window to its end, each once and at its landing, where a log has its
    cast event: `party`, `guid`, `spell`, `t` ms. A cast on an enemy ends with its `face_hold_end` row; the cast bar of another ends between the
    last sample that shows it and the next one; a cast with neither is an instant or a channel, which the log has at its begin. A cooldown row
    stands for a cast that was begun: one whose cast was cancelled or refused at its end is left out."""
    reach = MC.VERIFY_MAX_MS
    asked = [(P, MC.Win(w.lo - before * 1000 - reach, w.hi)) for P, w in wins]
    casts = side.casts(asked, MC.ALL_SOURCES)
    # the same spell of a member within 0.35 s counts once
    casts = (side.spaced(casts, CAST, ["t", "rank", "nth", "id"], 350, 350).sort(*MEMBER, "t", "rank", "nth", "id")
             .with_row_index("i").with_columns(col("i").cast(pl.Int64)).cache())
    parties = [P for P, _ in wins]
    number = [side.number[P] for P in parties]
    renumber = col("party").replace_strict(dict(enumerate(number)), return_dtype=pl.Int64)
    spans = {i: (w.lo - before * 1000 - reach, w.hi + reach) for i, (_, w) in enumerate(wins)}
    window = pl.LazyFrame({"party": range(len(wins)), "lo": [float(lo) for lo, _ in spans.values()], "hi": [float(hi) for _, hi in spans.values()]},
                          schema=dict(party=pl.Int64, lo=pl.Float64, hi=pl.Float64))

    def inside(rows):
        return rows.join(window, on="party").filter(col("t").cast(pl.Float64).is_between("lo", "hi")).with_columns(party=renumber)
    ran = (inside(frames.payload(parties, {"rotation": ("cast_verified", "cast_unverified", "cast")}, CAST_END, spans))
           .with_columns(col("spell").cast(pl.Int64, strict=False)).cache())
    verified = ran.filter(col("kind_of") != "rotation.cast")
    lost_row = col("why").is_in(LOST_CAST).fill_null(False)
    begun = verified.filter(~lost_row).select(*CAST, begun=col("t") - zero("read_ms"))
    lost = verified.filter(lost_row).select(*CAST, "t").sort(*CAST, "t", maintain_order=True).with_row_index("n")
    holds = ran.filter(col("kind_of") == "rotation.cast", col("what") == "face_hold").select(*CAST, hold="t").sort("hold")
    ends = (ran.filter(col("kind_of") == "rotation.cast", col("what") == "face_hold_end").sort(*CAST, "t", "id")
            .select(*CAST, end="t", outcome="outcome", order=pl.int_range(pl.len()).over(CAST)).sort("end", "order", descending=[False, False]))
    near = casts.filter(col("source") == "cooldown").join(begun, on=CAST).filter((col("t") - col("begun")).abs() < 350).select("i").unique()
    casts = casts.with_columns(unbegun=col("source") == "cooldown").join(near.with_columns(found=lit(True)), on="i", how="left").with_columns(
        unbegun=col("unbegun") & col("found").is_null()).drop("found").cache()
    pairs = (casts.filter("unbegun").select("i", *CAST, "t").join(lost.rename({"t": "lost"}), on=CAST)
             .filter(col("lost") > col("t"), col("lost") <= col("t") + MC.VERIFY_MAX_MS).select("i", "n", "lost"))
    x = casts.join(auras.step(pairs, lost_ends, dict(i=pl.Int64, gone=pl.Int64)), on="i", how="left")
    x = (x.with_columns(again=col("t").shift(-1).over(CAST, order_by="i"), early=col("t") - HOLD_NEAR_MS).sort("early")
         .join_asof(holds, left_on="early", right_on="hold", by=CAST, strategy="forward", check_sortedness=False)
         .with_columns(hold=when(col("hold") <= col("t") + HOLD_NEAR_MS).then("hold")).sort("hold", nulls_last=True)
         .join_asof(ends.unique([*CAST, "end"], keep="first", maintain_order=True), left_on="hold", right_on="end", by=CAST, strategy="forward", check_sortedness=False)
         .filter(~col("outcome").is_in(["cancelled", "refused"]).fill_null(False), col("gone").is_null() | (col("outcome") == "landed").fill_null(False)))
    bars = inside(bar_rows(wins, spans)).sort(*CAST, "t").with_columns(run=(col("t") - col("t").shift(1).over(CAST) > 1.2 * SAMPLE_MS).fill_null(True).cum_sum()).cache()
    first = bars.select(*CAST, "run", seen="t").sort("seen")
    last = bars.select(*CAST, "run", bar="t").sort("bar")
    x = (x.sort("t").join_asof(first, left_on="t", right_on="seen", by=CAST, strategy="forward", check_sortedness=False)
         .with_columns(found=(col("seen") - col("t") <= 1.2 * SAMPLE_MS) & (col("again").is_null() | (col("seen") < col("again"))),
                       until=col("again").fill_null(MC.FOREVER))
         .sort("until").join_asof(last, left_on="until", right_on="bar", by=[*CAST, "run"], strategy="backward", allow_exact_matches=False, check_sortedness=False))
    at_bar = pl.min_horizontal(col("bar") + SAMPLE_MS // 2, col("again"))
    t = when((col("outcome") == "landed").fill_null(False)).then("end").when(col("found").fill_null(False)).then(at_bar).otherwise("t")
    kept = pl.LazyFrame({"party": number, "from": [float(w.lo - before * 1000) for _, w in wins], "to": [float(w.hi) for _, w in wins]},
                        schema={"party": pl.Int64, "from": pl.Float64, "to": pl.Float64})
    return x.with_columns(t=t).join(kept, on="party").filter(col("t").cast(pl.Float64).is_between(col("from"), col("to"))).select(*CAST, "t", "i")


def spaced_uses(uses, part):
    """The uses (`at` s) of each cooldown of `part`, one at most 1.5 s apart."""
    x = uses.with_columns(t=col("at"), spell=lit(0))
    return sides.Sides.spaced(x, part, ["t"], 1.5, 1.5).drop("t", "spell")


@functools.cache
def head(ctx, before):
    """(the section, the log's window, the keys compared, {specialization: the logged player compared})."""
    sec = MC.Section("uses", "The uses of each cooldown on the clock of the window")
    rw = ctx.win.ref(ctx.ref, ctx.parties)
    st = stretch.compared(ctx, sec, rw)
    sec.sources += [f"reference {ctx.ref.label}: Casts/Friendlies, {rw.label}; ours {ctx.ours_label()}: every cast that landed, {len(st.parties)} parties",
                    f"cooldown = cast at most {MC.COOLDOWN_CPM:g} times a minute by the reference over its fight; negative = seconds before the window, from "
                    f"{before:g} s on; ours: the median second of the first, second, … use and the uses a party in the window"]
    return sec, rw, st, {spec: ctx.ref_spec(spec)[0] for spec in ctx.specs()[0]}


def members_of(ctx, wins):
    return [(ctx.sides().number[P], g, m["spec"], float(w.lo)) for P, w in wins for g, m in P.members.items()]


def plan(ctx, before):
    _, rw, st, firsts = head(ctx, before)
    wp = st.parties
    side = ctx.sides()
    pressed = side.spaced(side.log_casts(MC.Win(0, ctx.ref.fs(ctx.ref.end_ms))), ["actor", "spell"], ["t", "id"], 250, 250)
    theirs = auras.named(pressed.filter(col("actor").is_in(list(firsts.values()))), ctx.spells).rename({"name": "cooldown"}).cache()
    ref_uses = spaced_uses(theirs.filter(col("s") <= rw.hi).select("actor", "cooldown", at=(col("s") - rw.lo) / lit(1)).sort("actor", "cooldown", "at"), ["actor", "cooldown"])
    held = col("at") >= 0
    in_window = lit(1) if st.ends is None else pl.sum_horizontal([(lit(rw.lo) + col("at") <= end).cast(pl.Int64) for end in st.ends])
    out = {"made": theirs.group_by("actor", "cooldown").len(),
           "ref": ref_uses.sort("actor", "cooldown", "at").group_by("actor", "cooldown", maintain_order=True).agg(
               at=col("at").filter(held), last=col("at").filter(col("at") >= -before, col("at") < 0).last(), inside=in_window.filter(held).sum())}
    if not wp:
        return out
    members = pl.LazyFrame(members_of(ctx, wp), schema=dict(party=pl.Int64, guid=pl.Int64, spec=pl.String, lo=pl.Float64), orient="row").with_row_index("member")
    ours = (auras.named(landed(side, wp, before), ctx.spells).rename({"name": "cooldown"}).join(members, on=MEMBER)
            .select("member", "spec", "cooldown", "t", at=seconds(col("t") - col("lo"))).sort("member", "cooldown", "at", "t"))
    ours = spaced_uses(ours.drop("t"), ["member", "cooldown"]).sort("member", "cooldown", "at").cache()
    out["per"] = ours.group_by("spec", "cooldown", "member").agg(count=held.sum(), last=col("at").filter(~held).last()).sort("spec", "cooldown", "member")
    nth = (ours.filter(held).with_columns(nth=pl.int_range(pl.len()).over("member", "cooldown", order_by="at")).group_by("spec", "cooldown", "nth")
           .agg(n=pl.len(), at=col("at").sort()))
    out["nth"] = nth.select("spec", "cooldown", "nth", "n", mid=(col("at").list.get((col("n") - 1) // 2) + col("at").list.get(col("n") // 2)) / 2).sort("spec", "cooldown", "nth")
    return out


def section(ctx, got, before):
    sec, _, st, firsts = head(ctx, before)
    minutes = ctx.ref.fs(ctx.ref.end_ms) / 60
    per_key = {(a, n): k for a, n, k in got["made"].iter_rows()}
    ref = {(r["actor"], r["cooldown"]): r for r in got["ref"].iter_rows(named=True)}
    members = members_of(ctx, st.parties)
    found, seconds_of = {}, {}
    for spec, n, _, count, last in got["per"].iter_rows() if st.parties else ():
        found.setdefault((spec, n), []).append((count, last))
    for spec, n, _, k, mid in got["nth"].iter_rows() if st.parties else ():
        seconds_of.setdefault((spec, n), []).append((k, mid))
    for spec in ctx.specs()[0]:
        a = firsts[spec]
        parties = sum(x[2] == spec for x in members)
        rows = []
        for n in sorted({n for x, n in ref if x == a} | {n for s, n in found if s == spec}):
            r = ref.get((a, n), dict(at=[], last=None, inside=0))
            u = found.get((spec, n), [])
            mean = sum(count for count, _ in u) / parties if parties else 0
            made = per_key.get((a, n), 0)
            if made / minutes > MC.COOLDOWN_CPM or not made and mean > 4 or not len(r["at"]) and not mean:
                continue
            middles = [mid for k, mid in seconds_of.get((spec, n), []) if k * 2 >= parties]
            last = [x for _, x in u if x is not None]
            rows.append([n, made, " ".join(f"{x:.0f}" for x in r["at"]), None if r["last"] is None else round(r["last"]),
                         mean, " ".join(f"{x:.0f}" for x in middles), round(MC.med(last)) if last else None, len(last)])
        cols = ["cooldown", "ref uses, key", "ref uses at", "ref last before", "ours uses a party", "ours uses at", "ours last before", "parties"]
        if st.ends is not None:   # beside ours a party: the log's uses in the windows compared, a window
            cols.insert(4, "ref uses a window")
            for row in rows:
                row.insert(4, ref.get((a, row[0]), dict(inside=0))["inside"] / st.copies)
        sec.table(spec, cols, rows)
    return sec
