"""`census`: every ability's casts per minute per specialization, a log beside our keys.

`MC` is the mplus-compare module, set by whoever loads this one.
"""
import polars as pl
from frames import zero
from polars import col, lit, when
from sides import over

MC = None


def rows_of(side, wins, rw, spells, blows):
    """The plan: `minutes` of ours a specialization, and `rows`, the ability rows with their gap values in the order they are printed. `blows`: the log's hits."""
    (pressed, once), names, log_min = side.pressed(wins, rw, spells), side.names(spells, wins), (rw.hi - rw.lo) / 60
    listed = lambda x: x.filter(col("sp").is_not_null(), col("spell") != 0, col("pet") == 0).join(names, on="spell").group_by("sp", "lname").agg(n=pl.len())  # noqa: E731
    # without the log's hits none of ours is counted beside them
    mine = side.our_hits(wins) if blows is not None else side.our_hits(wins).clear()
    blows = mine.clear() if blows is None else blows
    ability, players = ["sp", "lname"], side.log_players()
    # the id an ability is listed by: the log's last cast of the name up to this specialization, else our last
    log_id = (once.filter(col("side") == 0).select("lname", "spell", "player", "s", "id", of="sp").join(side.specs.select("sp"), how="cross").filter(col("of") <= col("sp"))
              .sort("of", "player", "s", "id").group_by(ability).agg(log_id=col("spell").last()))
    our_id = once.filter(col("side") == 1).sort("party", "place", "s", "rank", "nth", "id").group_by("lname").agg(our_id=col("spell").last())
    rcpm, ocpm, rhits, ohits = (col(n) for n in ("rcpm", "ocpm", "rhits", "ohits"))
    made = ((ocpm < rcpm) & (rhits > 0) & (ohits > 0) & ((ocpm == 0) | (rhits / rcpm < 2)) & (ohits / rhits > 1.25 * ocpm / rcpm)).fill_null(False)
    rows = (pressed.group_by(ability).agg(log=(col("side") == 0).sum().cast(pl.Int64), ours=(col("side") == 1).sum().cast(pl.Int64)).join(players, on="sp", how="left")
            .join(side.our_minutes(wins), on="sp", how="left").join(listed(blows).rename({"n": "h0"}), on=ability, how="left")
            .join(listed(mine).rename({"n": "h1"}), on=ability, how="left").join(log_id, on=ability, how="left").join(our_id, on="lname", how="left")
            .with_columns(minutes=log_min * zero("players").clip(1), spell=pl.coalesce("log_id", "our_id"))
            .with_columns(rcpm=col("log") / col("minutes"), ocpm=over(col("ours"), col("ours_min")), rhits=zero("h0") / col("minutes"), ohits=over(zero("h1"), col("ours_min")))
            .with_columns(made=made).join(names.select("spell", "name"), on="spell").sort("sp", -(rcpm + ocpm.fill_null(0)), "lname")
            .select("sp", "spell", "name", "rcpm", "ocpm", over(ocpm, rcpm).alias("ratio"), "rhits", "ohits",
                    flag=when("made").then(lit("triggered")).when(col("log") > 0, col("ours") == 0).then(lit("never cast")).when(col("log") == 0).then(lit("ours-only")).otherwise(lit("")),
                    a=when("made").then("rhits").otherwise("rcpm"), b=when("made").then("ohits").otherwise("ocpm")))
    return dict(minutes=side.our_minutes(wins), rows=rows)


def section(ctx):
    sec = MC.Section("census", "Every ability's casts per minute per spec, reference against ours")
    rw = ctx.win.ref(ctx.ref, ctx.parties)
    wp = MC.window_parties(ctx)
    both, ref_only, ours_only = ctx.specs()
    sec.sources += [f"reference {ctx.ref.label}: Casts/Friendlies (type cast, the same ability within 250 ms once), {rw.label}",
                    f"ours {ctx.ours_label()}: rotation, heal, cooldown, kick, item, lust, chain and walk casts (the same spell within 0.35 s "
                    f"once); {len(wp)} parties, {ctx.win.describe()}",
                    "cpm = casts per minute of the window; never cast = the reference casts it and ours never does; abilities of "
                    "the same name merge; hits = its damage events a minute; triggered = the log's casts hold those a talent triggers, the hits compare", MC.PRESSED_NOTE]
    side, blows = ctx.sides(), None
    try:
        blows = side.log_blows(rw)
    except MC.Fail as e:
        sec.notes.append(f"no damage events of the reference, casts alone compared: {e}")
    got = yield rows_of(side, wp, rw, ctx.spells, blows)
    never, minutes, found = 0, dict(got["minutes"].rows()), got["rows"].rows()
    for i, spec in enumerate(both):
        rows = [r for r in found if r[0] == i]
        for _, _, name, *_, flag, log, ours in rows if ctx.ours else ():
            sec.gap(f"{spec} {name} {'hits a minute' if flag == 'triggered' else 'cpm'}", log, ours, f"{spec} cpm", "census")
            never += flag == "never cast"
        sec.table(f"{spec}: casts per minute (reference {(rw.hi - rw.lo) / 60:.1f} min; ours {minutes.get(i, 0):.1f} party-min)",
                  ["spell", "ability", "ref cpm", "ours cpm", "ratio", "ref hits", "ours hits", "flag"], [[r[1], r[2][:36], *r[3:8], r[8] if ctx.ours else ""] for r in rows])
    if ref_only or ours_only:
        sec.notes.append(f"unmatched specs: reference only {ref_only or '-'}, ours only {ours_only or '-'}")
    if ctx.ours:
        sec.headline = {"abilities the reference casts and ours never does": never}
    return sec
