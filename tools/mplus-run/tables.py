"""The sums the tables of `report` are made of, over the hits, the hits on members and the heals of any number of keys and logs: one lazy plan for all of them.
Each function is a generator for `frames.finished`: it yields its plan and returns what its results say."""
import sys
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

sys.path.append(str(Path(__file__).resolve().parents[1] / "mplus-compare"))
import polars as pl  # noqa: E402
from frames import shared  # noqa: E402
from polars import col, lit  # noqa: E402

BUCKET_S = 20
WINDOW_S = 5         # `struck`: the creatures struck are counted in windows this long


def summed(fights, idle_gap_s, shares):
    """For each of `fights` [(its `KeyRows`, intervals [(from, to)], boss fights [(from, to)])] what its rows add up to:
    `seconds` {second: damage}, `took` {creature: damage}, `strikes` {guid: [(from, to)] of its blows, gaps up to `idle_gap_s` closed}, `windows` [creatures struck
    in each WINDOW_S outside the boss fights], and by interval, in the order of the first row of each: `dealt` [(guid, damage)], `on` [(creature, entry, damage)],
    `struck` the creatures struck in each second added up, `taken` [(guid, entry, spell, hits, damage before absorbs)], `lost` (damage before absorbs, absorbed),
    `healed` [(healer, spell, healing)] and `curve` (damage, last blow, [the second by which each of `shares` is dealt])."""
    number = lit(0, pl.Int64)
    every = lambda name: [getattr(rows, name).lazy().with_row_index("id").with_columns(fight=number + i) for i, (rows, _, _) in enumerate(fights) if getattr(rows, name) is not None]  # noqa: E731
    hits, blows, heals = (pl.concat(x).pipe(shared) if (x := every(name)) else None for name in ("hits", "blows", "heals"))
    asked = [(i, n, float(a), float(b)) for i, (_, intervals, _) in enumerate(fights) for n, (a, b) in enumerate(intervals)]
    bucket = lambda x: (x / BUCKET_S).floor().cast(pl.Int64)  # noqa: E731
    intervals = pl.LazyFrame(asked, schema=dict(fight=pl.Int64, n=pl.Int64, a=pl.Float64, b=pl.Float64), orient="row").with_columns(
        bucket=pl.int_ranges(bucket(col("a")), bucket(col("b")) + 1)).explode("bucket")
    inside = lambda rows: rows.with_columns(bucket=bucket(col("t"))).join(intervals, on=["fight", "bucket"]).filter(col("a") <= col("t"), col("t") < col("b")).drop("bucket")  # noqa: E731
    at, second, dealt = ["fight", "n"], col("t").cast(pl.Int64), col("amount") != 0
    first = lambda rows, by, *sums: rows.group_by(by).agg(*sums, first=col("id").min()).sort("fight", "n", "first").drop("first")  # noqa: E731
    there = inside(hits).pipe(shared)
    run = there.sort(*at, "id").with_columns(run=col("amount").cum_sum().over(at), total=col("amount").sum().over(at))
    bosses = pl.LazyFrame([(i, float(a), float(b)) for i, (_, _, spans) in enumerate(fights) for a, b in spans], schema=dict(fight=pl.Int64, a=pl.Float64, b=pl.Float64), orient="row")
    in_boss = hits.select("fight", "id", "t").join(bosses, on="fight").filter(col("t").is_between("a", "b")).select("fight", "id").unique()
    plan = dict(
        seconds=hits.group_by("fight", second=second).agg(col("amount").sum()), took=hits.group_by("fight", "target").agg(col("amount").sum()),
        strikes=hits.filter(dealt).sort("fight", "guid", "t").with_columns(k=((col("t") - col("t").shift(1)).over("fight", "guid") > idle_gap_s).fill_null(True).cum_sum())
        .group_by("fight", "guid", "k").agg(a=col("t").min(), b=col("t").max(), id=col("id").min()).sort("fight", col("id").min().over("fight", "guid"), "a").drop("k", "id"),
        windows=hits.join(in_boss, on=["fight", "id"], how="anti").group_by("fight", w=(col("t") / WINDOW_S).floor()).agg(creatures=col("target").n_unique()).sort("fight", "w").drop("w"),
        dealt=first(there, [*at, "guid"], col("amount").sum()), on=first(there.filter(dealt), [*at, "target", "entry"], col("amount").sum()),
        struck=there.filter(dealt).group_by(at).agg(struck=pl.struct(second.alias("second"), "target").n_unique()),
        curve=run.group_by(at).agg(col("total").first(), col("t").sort_by("id").last().alias("last"), *[col("t").filter(col("run") >= q * col("total")).min().alias(f"q{k}") for k, q in enumerate(shares)]))
    if blows is not None:
        landed = inside(blows.filter(col("original") > 0)).pipe(shared)
        plan.update(taken=first(landed.filter(col("entry") != 0), [*at, "guid", "entry", "spell"], pl.len().alias("hits"), col("original").sum()),
                    lost=landed.group_by(at).agg(col("original").sum(), col("absorbed").sum()))
    if heals is not None:
        plan["healed"] = first(inside(heals.filter(col("effective") != 0)), [*at, "guid", "spell"], col("effective").sum())
    got = yield plan
    out = []
    for i, (_, intervals, _) in enumerate(fights):
        mine = {name: x.filter(x["fight"] == i).drop("fight").rows() for name, x in got.items()}

        def by_interval(name):
            held = {interval: [] for interval in intervals}       # noqa: B023  (one never asked for is an error, not nothing)
            for n, *row in mine.get(name, ()):      # noqa: B023
                held[intervals[n]].append(tuple(row))       # noqa: B023
            return held
        strikes = defaultdict(list)
        for g, a, b in mine["strikes"]:
            strikes[g].append((a, b))
        one = lambda name: {k: v[0] for k, v in by_interval(name).items() if v}  # noqa: B023, E731
        out.append(SimpleNamespace(seconds=dict(mine["seconds"]), took=dict(mine["took"]), strikes=strikes, windows=[n for n, in mine["windows"]], struck={k: n for k, (n,) in one("struck").items()},
                                   curve={k: (total, last, at_) for k, (total, last, *at_) in one("curve").items()}, lost=one("lost"),
                                   **{name: by_interval(name) for name in ("dealt", "on", "taken", "healed")}))
    return out
