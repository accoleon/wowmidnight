"""audit, targets and census as DuckDB SQL over the Parquet columns of columns.py: each query returns finished report rows."""
import math

import duckdb

ORDER_ROWS = "('rotation.dispel_cast', 'rotation.external_cast', 'rotation.stop_cast', 'rotation.after_tank_cast')"
VERIFIED = "('rotation.cast_verified', 'rotation.cast_unverified')"


class Engine:
    def __init__(self, M, w, folder, threads=None):
        self.M, self.w, self.con, self.made = M, w, duckdb.connect(), set()
        if threads:
            self.con.execute(f"set threads = {threads}")
        for f in ("hits", "events", "auras", "names", "log-hits", "log-casts", "log-actors"):
            self.con.execute(f"create view {f.replace('-', '_')} as select * from '{folder}/{f}.parquet'")
        for which in ("run", "cut"):
            self.con.execute(f"create table member_{which} (party int, run bigint, place int, guid bigint, spec int, role text, kick bigint, own bigint[], start bigint, lo bigint, hi bigint)")
            self.con.executemany(f"insert into member_{which} values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                 [(k["party"], k["run"], i, m["guid"], m["spec"], m["role"], m["kick"], m["own"], k["start"], k["lo"], k["hi"])
                                  for k in w[which] for i, m in enumerate(k["members"])])
        self.con.execute("create table spec (spec int, name text)")
        self.con.executemany("insert into spec values (?, ?)", list(enumerate(w["specs"])))

    def rows(self, sql):
        return self.con.execute(sql).fetchall()

    def one(self, sql):
        return self.rows(sql)[0][0]

    def once(self, table, sql):
        """The table, made at its first use: several sections read it."""
        if table not in self.made:
            self.con.execute(f"create temp table {table} as {sql}")
            self.made.add(table)
        return table

    def spaced(self, table, source, part, order, same, other):
        """`source` without the rows too close behind the last one kept of their `part`: nearer than `same` (its spell again) or `other` (another spell).
        A row far enough from every row before it is kept whatever came before, so it starts a stretch of its own; the stretches are walked side by side."""
        p = ", ".join(part)
        self.con.execute(f"""create or replace temp table walk as
            with a as (select *, row_number() over w as n, lag(t) over w as t0, lag(spell) over w as s0 from {source} window w as (partition by {p} order by {order})),
                 b as (select *, max(case when s0 <> spell then t0 end) over (partition by {p} order by n) as t1 from a)
            select * exclude (t0, s0, t1), sum(case when t0 is null or t - t0 >= {same} and (t1 is null or t - t1 >= {other}) then 1 else 0 end)
                   over (partition by {p} order by n) as stretch from b""")
        self.con.execute(f"create or replace temp table {table} as select * from walk qualify row_number() over (partition by {p}, stretch order by n) = 1")
        self.con.execute(f"create or replace temp table last as select {p}, stretch, n, t, spell from {table}")
        while True:
            self.con.execute(f"""create or replace temp table more as select w.* from walk w join last l using ({p}, stretch)
                where w.n > l.n and w.t - l.t >= case when w.spell = l.spell then {same} else {other} end
                qualify row_number() over (partition by {p}, stretch order by w.n) = 1""")
            if not self.one("select count(*) from more"):
                return table
            self.con.execute(f"insert into {table} select * from more")
            self.con.execute(f"create or replace temp table last as select {p}, stretch, n, t, spell from more")

    def casts(self, which, sources):
        """Every cast of our members in their windows, whoever ordered it (mplus-compare's `our_casts`): the rows of `sources`, and each ordered cast
        without a row of its spell near it."""
        table = f"casts_{which}_{'all' if len(sources) > 2 else '_'.join(sources)}"
        if table in self.made:
            return table
        self.made.add(table)
        M, near = self.M, self.M.ORDER_SAME_MS
        lost, kinds, asked = str(M.NOT_CAST), str(M.ORDER_KINDS), ", ".join(f"'{s}'" for s in sources)
        run = self.con.execute
        run(f"""create or replace temp table e as select m.party, m.place, m.kick, m.lo, m.hi, m.start, m.lo - {near} as first, m.hi + {near} as last, v.* exclude (run),
                v.t <= m.hi + {near} as within, v.t - coalesce(v.read_ms, 0) as begun, coalesce(v.why in {lost}, false) as lost
            from events v join member_{which} m using (run, guid) where v.t between m.lo - {near} and m.hi + {near} + {M.VERIFY_MAX_MS}""")
        run("""create or replace temp table override as select party, guid, t, id, spell, cast_id from e
            where within and kind_of = 'rotation.cast' and what = 'override' and coalesce(cast_id, 0) <> 0""")
        run(f"""create or replace temp table b as
            with verified as (select distinct party, guid, spell from e where kind_of in {VERIFIED}),
                 renamed as (select party, guid, t, spell, arg_max(cast_id, id) as cast_id from override group by all),
                 x as (
                select party, place, guid, begun as t, spell, 0 as rank, t as nth, id, 'rotation' as source, target_entry, target
                from e where kind_of in {VERIFIED} and not lost and begun between first and last
                union all
                select e.party, e.place, e.guid, e.t, coalesce(r.cast_id, e.spell) as s, 1, e.t, e.id, 'heal', e.target_entry, e.target
                from e left join renamed r using (party, guid, t, spell) where kind_of = 'heal.cast' and within and 'heal' in ({asked})
                    and not exists (from verified v where v.party = e.party and v.guid = e.guid and v.spell = coalesce(r.cast_id, e.spell))
                union all
                select party, place, guid, t, spell, 2, t, id, 'heal', target_entry, target from e
                where kind_of = 'rotation.blow_heal' and within and what in ('cast', 'own_cast') and 'heal' in ({asked})
                union all
                select party, place, guid, t, spell, 3, t, id, 'cooldown', target_entry, target from e where kind_of = 'cooldown.cast' and within and 'cooldown' in ({asked})
                union all
                select party, place, guid, t, case when what = 'kick' then kick else spell end, 4, t, id, case when what = 'kick' then 'kick' else 'lust' end, target_entry, target
                from e where kind_of in ('rotation.interrupt', 'rotation.lust_order') and within and (what is null or what = 'kick' and kick is not null)
                union all
                select party, place, guid, t, coalesce(nullif(spell, 0), item), case kind_of when 'trinket.used' then 5 else 6 end, t, id, 'item', target_entry, target
                from e where kind_of in ('trinket.used', 'consumable.used') and within
                union all
                select party, place, guid, t, coalesce(nullif(spell, 0), case when result = 'ring' then 116844 end), 7, t, id, 'chain', target_entry, target
                from e where kind_of = 'pull.chain' and within and t >= start and result in ('draw', 'tag_cast', 'ring') and coalesce(cast_result, 0) = 0 and 'chain' in ({asked})
                union all
                select party, place, guid, t, spell, 8, t, id, 'walk', target_entry, target from e
                where kind_of = 'encounter.move_ability' and within and result = 'ok' and 'walk' in ({asked}))
            select * from x where coalesce(spell, 0) <> 0""")
        # the casts ordered for a member, in the order their records are taken
        run(f"""create or replace temp table ordered as
            with own as (select party, guid, unnest(own) as spell from member_{which}
                         union select party, guid, spell from e where kind_of = 'controller.order' and within and kind in ('defensive', 'guard') and spell <> 0
                               and (cover = 'self' or target_guid = guid)),
                 x as (select party, place, guid, t, spell, 0 as rank, id, target_entry, target from e where kind_of in {ORDER_ROWS} and within and coalesce(result, 'ok') = 'ok'
                       union all select party, place, guid, t, coalesce(nullif("cast", 0), spell), 1, id, target_entry, target from e
                                 where kind_of = 'rotation.defensive_order' and within and what is null
                       union all select party, place, guid, t, spell, 2, id, target_entry, target from e
                                 where kind_of = 'controller.order' and within and state = 'fired' and kind in {kinds}
                       union all select m.party, m.place, m.guid, a.t, a.spell, 3, a.id, null, null from auras a join member_{which} m using (run, guid)
                                 join own on own.party = m.party and own.guid = m.guid and own.spell = a.spell where a.t between m.lo - {near} and m.hi + {near})
            select *, row_number() over (partition by party, guid order by rank, t, id) as n from x where coalesce(spell, 0) <> 0""")
        run(f"""create or replace temp table open as
            with other as (select party, guid, spell, cast_id as also from override union select party, guid, cast_id, spell from override),
                 called as (select party, guid, n, t, spell as also from ordered union select o.party, o.guid, o.n, o.t, x.also from ordered o join other x using (party, guid, spell)),
                 seen as (select party, guid, spell, t from b union all select party, guid, spell, begun from e where kind_of in {VERIFIED} and lost),
                 taken as (select distinct c.party, c.guid, c.n from called c join seen s on s.party = c.party and s.guid = c.guid and s.spell = c.also and s.t between c.t - {near} and c.t + {near})
            select o.* exclude (spell), coalesce((select arg_min(v.cast_id, (v.t, v.id)) from override v where v.party = o.party and v.guid = o.guid and v.spell = o.spell
                       and v.t between o.t - {near} and o.t + {near}), o.spell) as spell,
                   (select list(c.also) from called c where c.party = o.party and c.guid = o.guid and c.n = o.n) as also
            from ordered o anti join taken using (party, guid, n)""")
        run(f"""create or replace temp table clash as select x.party, x.guid, x.n, y.n as by from open x join open y
            on x.party = y.party and x.guid = y.guid and y.n < x.n and y.t between x.t - {near} and x.t + {near} and list_contains(x.also, y.spell)""")
        run("create or replace temp table kept as select * from open limit 0")
        while self.one("select count(*) from open"):      # an order counts when none before it that counts is of the same cast
            run("create or replace temp table now as select o.* from open o where not exists (from clash c join open y on y.party = c.party and y.guid = c.guid and y.n = c.by "
                "where c.party = o.party and c.guid = o.guid and c.n = o.n)")
            run("insert into kept select * from now")
            run("""create or replace temp table open as select o.* from open o anti join now using (party, guid, n)
                where not exists (from clash c join now k on k.party = c.party and k.guid = c.guid and k.n = c.by where c.party = o.party and c.guid = o.guid and c.n = o.n)""")
        run(f"""create temp table {table} as
            select x.*, m.spec, m.role, (x.t - m.lo) / 1000 as s from (
                select party, place, guid, t, spell, rank, nth, id, target_entry, target from b where source in ({asked})
                union all select party, place, guid, t, spell, 9 as rank, n as nth, n as id, target_entry, target from kept) x
            join member_{which} m using (party, guid) where x.t between m.lo and m.hi""")
        return table

    def our_hits(self, which):
        return self.once(f"our_hits_{which}", f"""select m.party, m.place, m.spec, h.guid, h.t, h.id, (h.t - m.lo) / 1000 as s, h.spell, h.amount, h.pet, h.crit, h.creature, h.entry
            from hits h join member_{which} m using (run, guid) where h.t between m.lo and m.hi""")

    def log_hits(self):
        zero, w = self.w["zero_ms"], self.w["log_window"]
        return self.once("log_blows", f"""select h.id, a.owner as actor, o.spec, h.ts, (h.ts - {zero}) / 1000 as s, case when h.ability = 1 then 0 else h.ability end as spell,
                h.amount, case when h.source <> a.owner then a.entry else 0 end as pet, h.crit, h.target * 1000 + h.instance as creature, c.entry,
                h.ts between {zero + round(w['lo'] * 1000)} and {zero + round(w['hi'] * 1000)} as within, c.name
            from log_hits h join log_actors a on a.actor = h.source join log_actors o on o.actor = a.owner join log_actors c on c.actor = h.target
            where not c.friend and not c.player""")

    def log_casts(self):
        zero, w = self.w["zero_ms"], self.w["log_window"]
        return self.once("log_presses", f"""select c.id, c.source as actor, a.spec, a.role, c.ts as t, (c.ts - {zero}) / 1000 as s, c.ability as spell, c.target,
                c.ts between {zero + round(w['lo'] * 1000)} and {zero + round(w['hi'] * 1000)} as within
            from log_casts c join log_actors a on a.actor = c.source where a.member and not c.made and c.ability not in ({', '.join(map(str, self.M.NOT_A_CAST))})""")

    def pressed(self):
        """The casts of both sides as abilities, each press once: (side, party, player, spec, s, spell, name). The log's stand in seconds, ours in the
        archive's, as each side's own reader has them."""
        if "pressed" in self.made:
            return "pressed"
        ours = self.casts("run", self.M.ALL_SOURCES)
        self.spaced("ours_once", f"(select * from {ours})", ("party", "guid", "spell"), "t, rank, nth, id", 350, 350)
        self.log_casts()
        self.spaced("log_once", "(select * from log_presses where within)", ("actor", "spell"), "t, id", 250, 250)
        self.con.execute("""create or replace temp table both_once as
            select 1 as side, o.party, o.place, o.guid as player, o.spec, o.t::double as t, o.t / 1000 as s, o.spell, n.name, n.lname, o.rank, o.nth, o.id
            from ours_once o join names n using (spell) where o.spec is not null
            union all select 0, -1, 0, l.actor, x.spec, l.s, l.s, l.spell, n.name, n.lname, 0, l.id, l.id from log_once l join spec x on x.name = l.spec join names n using (spell)""")
        self.spaced("pressed_ours", "(select * from both_once where side = 1)", ("party", "player", "lname"), "t, spell", 250, 1500)
        self.spaced("pressed_log", "(select * from both_once where side = 0)", ("party", "player", "lname"), "t, spell", .25, 1.5)
        self.con.execute("create temp table pressed as from pressed_ours union all by name from pressed_log")
        self.made.add("pressed")
        return "pressed"

    # ---------------------------------------------------------------- audit

    def audit(self):
        M, w, run = self.M, self.w, self.con.execute
        casts, ours, _, _ = self.casts("cut", ("rotation", "heal")), self.our_hits("cut"), self.log_hits(), self.log_casts()
        run("create or replace temp table cuts (copy int, until double)")
        self.con.executemany("insert into cuts values (?, ?)", list(enumerate(w["cuts"])))
        # one copy of each log player for every compared key, cut at that key's stretch
        run(f"""create or replace temp table h as
            select 1 as side, party as copy, party * 10 + place as player, spec, s, floor(s)::bigint as sec, spell, amount, pet, crit, creature, t, id from {ours} where spec is not null
            union all
            select 0, c.copy, c.copy * 100000 + l.actor, x.spec, l.s, floor(l.s)::bigint, l.spell, l.amount, l.pet, l.crit, l.creature, l.ts, l.id
            from log_blows l join spec x on x.name = l.spec join cuts c on l.s <= c.until where l.within""")
        run(f"""create or replace temp table c as
            select 1 as side, party as copy, party * 10 + place as player, spec, s, spell, t, rank, nth, id from {casts} where spec is not null
            union all select 0, c.copy, c.copy * 100000 + l.actor, x.spec, l.s, l.spell, l.t, 0, l.id, l.id
            from log_presses l join spec x on x.name = l.spec join cuts c on l.s <= c.until where l.within""")
        run(f"""create or replace temp table struck as
            select 1 as side, party as copy, floor(s)::bigint as sec, count(distinct creature) as n from {ours} where amount > 0 group by all
            union all select 0, k.copy, x.sec, x.n from (select floor(s)::bigint as sec, count(distinct creature) as n from log_blows where within and amount > 0 group by all) x, cuts k""")
        run(f"""create or replace temp table fights as
            with e as (select side, copy, player, spec, s from h union all select side, copy, player, spec, s from c),
                 g as (select *, s - lag(s) over (partition by side, player order by s) > {M.GAP_S} as gap from e),
                 f as (select *, sum(gap::int) over (partition by side, player order by s rows unbounded preceding) as fight from g)
            select side, copy, player, spec, coalesce(fight, 0) as fight, min(s) as a, max(s) as b from f group by all""")
        run("""create or replace temp table player as
            with bins as (select side, copy, player, spec, sec, count(distinct creature) as n, sum(amount) filter (amount > 0) as amount from h group by all),
                 d as (select side, copy, player, spec, coalesce(sum(amount), 0) as damage, count(*) as bins, sum(n) as struck,
                              coalesce(sum(amount) filter (n >= 7), 0) as damage7, count(*) filter (n >= 7) as secs7 from bins group by all),
                 f as (select side, copy, player, spec, sum(b - a + 1) as secs from fights group by all)
            select f.*, coalesce(damage, 0) as damage, coalesce(bins, 0) as bins, coalesce(struck, 0) as struck, coalesce(damage7, 0) as damage7, coalesce(secs7, 0) as secs7
            from f left join d using (side, copy, player, spec)""")
        run("""create or replace temp table total as select side, spec, sum(damage) as damage, sum(secs) as secs, sum(struck) / nullif(sum(bins), 0) as struck,
                sum(damage7) as damage7, sum(secs7) as secs7, count(*) as players from player group by all""")
        out = {}
        out["spec"] = self.rows(f"""
            select x.name, l.damage / {w['copies']}, l.secs / {w['copies']}, l.damage / nullif(l.secs, 0) as log, o.damage / o.players, o.secs / o.players,
                   o.damage / nullif(o.secs, 0) as ours, ours / nullif(log, 0), l.struck, o.struck, l.damage7 / nullif(l.secs7, 0) as log7, o.damage7 / nullif(o.secs7, 0) as ours7,
                   ours7 / nullif(log7, 0)
            from spec x left join total l on l.spec = x.spec and l.side = 0 left join total o on o.spec = x.spec and o.side = 1 order by x.spec""")
        ends = bool(w["ends"])
        pivot = ", ".join(f"coalesce(sum(o.rate) filter (o.spec = {i}), 0)" for i in range(len(w["specs"])))
        out["party"] = self.rows(f"""
            with o as (select copy, spec, sum(damage) / nullif(sum(secs), 0) as rate from player where side = 1 group by all),
                 l as (select copy, sum(rate) as rate from (select copy, spec, sum(damage) / nullif(sum(secs), 0) as rate from player where side = 0 group by all) group by all),
                 p as (select * from (values {', '.join(f"({i}, {k['party']})" for i, k in enumerate(w['cut']))}) v(i, party))
            select i, sum(o.rate) as all_specs, all_specs / nullif(any_value(l.rate), 0), {pivot}
            from p join o on o.copy = p.party left join l on l.copy = {'p.i' if ends else 0} group by i order by all_specs desc, i""")
        run("""create or replace temp table ability as
            with x as (select side, spec, pet <> 0 as pet, spell, amount, 1 as hit, crit, 0 as pressed, (player, 0, t, 0, id, 0) as nth from h where amount > 0
                       union all select side, spec, false, spell, 0, 0, false, 1, (player, 1, t, rank, nth, id) from c),
                 a as (select side, spec, pet, spell, sum(amount) as amount, sum(hit) as hits, sum(crit::int) as crits, coalesce(sum(amount) filter (not crit), 0) as plain,
                              sum(pressed) as casts, min(nth) as nth from x group by all),
                 n as (select a.*, n.name, n.lname from a join names n using (spell)),
                 -- the same ability under another id on our side
                 alias as (select spec, lname, arg_max(pet, nth) as pet, arg_max(spell, nth) as spell from n where side = 0 group by all),
                 moved as (select o.spec, o.pet, o.spell, arg_min(o.nth, o.nth) as nth, a.pet as to_pet, a.spell as to_spell, row_number() over (partition by o.spec, a.pet, a.spell order by o.nth) as turn
                           from n o join alias a using (spec, lname) where o.side = 1
                               and not exists (from n l where l.side = 0 and l.spec = o.spec and l.pet = o.pet and l.spell = o.spell)
                               and not exists (from n k where k.side = 1 and k.spec = o.spec and k.pet = a.pet and k.spell = a.spell) group by o.spec, o.pet, o.spell, o.nth, a.pet, a.spell)
            select n.side, n.spec, coalesce(m.to_pet, n.pet) as pet, coalesce(m.to_spell, n.spell) as spell, amount, hits, crits, plain, casts, lname
            from n left join moved m on n.side = 1 and m.turn = 1 and m.spec = n.spec and m.pet = n.pet and m.spell = n.spell""")
        out["abilities"] = self.rows("""
            with by_name as (select side, spec, lname, sum(casts) as casts from ability group by all),
                 v as (select a.*, t.damage as total, t.secs, coalesce(nullif(a.casts, 0), case when not a.pet then b.casts end, 0) as per from ability a join total t using (side, spec) join by_name b using (side, spec, lname)),
                 s as (select side, spec, pet, spell, amount, casts, amount / nullif(secs, 0) as rate, casts / nullif(secs / 60, 0) as cpm, hits / nullif(per, 0) as hits_cast, coalesce(amount / nullif(total, 0) * 100, 0) as share,
                              amount / nullif(hits, 0) as per_hit, crits / nullif(hits, 0) * 100 as crit, case when hits - crits >= 5 then plain / (hits - crits) end as plain from v),
                 k as (select distinct spec, pet, spell from s)
            select k.spec, k.spell, ((case when k.pet then '[pet] ' else '' end) || n.name)[:40], l.cpm, l.hits_cast, l.share, l.per_hit, l.crit, l.rate, o.cpm, o.hits_cast, o.share, o.per_hit, o.rate,
                   coalesce(o.rate, 0) / nullif(coalesce(l.rate, 0), 0) as ratio, coalesce(l.rate, 0) - coalesce(o.rate, 0),
                   case when l.amount > 0 and coalesce(o.amount, 0) = 0 then 'MISSING' when o.amount > 0 and coalesce(l.amount, 0) = 0 then 'ours-only'
                        when l.casts > 0 and coalesce(o.casts, 0) = 0 and l.amount = 0 then 'MISSING (cast)' when o.casts > 0 and coalesce(l.casts, 0) = 0 and o.amount = 0 then 'ours-only (cast)'
                        when ratio < 0.6 then 'low' else '' end,
                   o.crit, l.plain, o.plain, o.plain / nullif(l.plain, 0)
            from k join names n using (spell) left join s l on l.side = 0 and (l.spec, l.pet, l.spell) = (k.spec, k.pet, k.spell) left join s o on o.side = 1 and (o.spec, o.pet, o.spell) = (k.spec, k.pet, k.spell)
            where coalesce(l.amount, 0) + coalesce(l.casts, 0) + coalesce(o.amount, 0) + coalesce(o.casts, 0) > 0
            order by k.spec, coalesce(l.rate, 0) + coalesce(o.rate, 0) desc, format('(''{}'', {})', case when k.pet then 'pet' else '' end, k.spell)""")
        classes = " ".join(f"when n between {lo} and {10 ** 9 if hi == math.inf else hi} then {i}" for i, (lo, hi, _) in enumerate(M.CREATURE_CLASSES))
        sides = lambda v: ", ".join(  # noqa: E731
            f"nullif({x}.secs, 0) / {x}.players, {x}.damage / nullif({x}.secs, 0){v}, {x}.hits / nullif({x}.secs, 0), {x}.damage / nullif({x}.hits, 0)" for x in ("l", "o"))
        out["creatures"] = self.rows(f"""
            with st as (select side, copy, sec, case {classes} end as class from struck),
                 secs as (select f.side, f.spec, st.class, count(*) as secs
                          from (select side, copy, spec, unnest(generate_series(floor(a)::bigint, floor(b)::bigint)) as sec from fights) f join st using (side, copy, sec) group by all),
                 hit as (select h.side, h.spec, st.class, h.pet <> 0 as pet, n.lname, n.name, h.amount, (h.player, h.t, h.id) as nth from h join st using (side, copy, sec) join names n using (spell) where h.amount > 0),
                 named as (select spec, pet, lname, arg_max(name, (1 - side, nth)) as name from hit group by all),
                 d as (select side, spec, class, pet, lname, sum(amount) as damage, count(*) as hits from hit group by all),
                 every as (select side, spec, sum(secs) as secs from secs group by all),
                 rate as (select spec, pet, lname, sum(damage / greatest(1, coalesce(secs, 0))) as rate from (select side, spec, pet, lname, sum(damage) as damage from d group by all) left join every using (side, spec) group by all),
                 top as (select *, row_number() over (partition by spec order by rate desc, '(' || (case when pet then 'True' else 'False' end) || ', ' ||
                                (case when contains(lname, '''') then '"' || lname || '"' else '''' || lname || '''' end) || ')') as place
                         from rate qualify place <= {M.CREATURE_ABILITIES}),
                 key as (select spec, 0 as place, null::bool as pet, null as lname, 'all damage' as name from spec
                         union all select t.spec, t.place, t.pet, t.lname, ((case when t.pet then '[pet] ' else '' end) || n.name)[:40] from top t join named n using (spec, pet, lname)),
                 grid as (select x.side, key.*, c.class, coalesce(secs.secs, 0) as secs, greatest(1, coalesce(t.players, 0)) as players
                          from key cross join (values (0), (1)) x(side) cross join range({len(M.CREATURE_CLASSES)}) c(class) left join secs on (secs.side, secs.spec, secs.class) = (x.side, key.spec, c.class)
                          left join total t on t.side = x.side and t.spec = key.spec),
                 v as (select g.*, coalesce(sum(d.damage), 0) as damage, coalesce(sum(d.hits), 0) as hits from grid g left join d on (d.side, d.spec, d.class) = (g.side, g.spec, g.class)
                           and (g.place = 0 or d.pet = g.pet and d.lname = g.lname) group by all)
            select l.spec, l.name, l.class, {sides('')},
                   case when l.secs > 0 and o.secs > 0 then l.damage / l.secs - o.damage / o.secs end as short,
                   case when l.hits > 0 and o.hits > 0 then (l.hits / l.secs - o.hits / o.secs) * l.damage / l.hits else short end as fewer, short - fewer
            from v l join v o on l.side = 0 and o.side = 1 and (l.spec, l.place, l.class) = (o.spec, o.place, o.class)
            where case when l.place = 0 then l.secs + o.secs else l.hits + o.hits end > 0 order by l.spec, l.place, l.class""")
        return out

    # ---------------------------------------------------------------- targets

    def targets(self):
        M, w, run = self.M, self.w, self.con.execute
        self.pressed(), self.log_hits()
        ours, s = self.our_hits("run"), M.TARGETS_S
        run(f"""create or replace temp table blow as select 1 as side, party, guid as player, t / 1000 as s, creature, spell, amount from {ours}
            union all select 0, -1, actor, s, creature, spell, amount from log_blows where within""")
        # a player's blows on a creature no more than two reaches apart hold every moment between them within reach of one
        run(f"""create or replace temp table reach as
            with g as (select side, party, player, creature, s, s - lag(s) over (partition by side, party, player, creature order by s) > {2 * s} as gap from (select distinct side, party, player, creature, s from blow)),
                 f as (select *, sum(gap::int) over (partition by side, party, player, creature order by s rows unbounded preceding) as n from g),
                 r as (select side, party, player, creature, coalesce(n, 0) as n, min(s) as a, max(s) as b from f group by all)
            select side, party, player, creature, a, b, unnest(generate_series(floor((a - {s}) / 10)::bigint, floor((b + {s}) / 10)::bigint)) as bucket from r""")
        first = "(select min(actor) from log_actors l join spec x on x.name = l.spec where l.member and x.spec = p.spec)"
        groups = " ".join(f"when others <= {top} then {i}" for i, (top, _) in enumerate(M.TARGET_GROUPS))
        run(f"""create or replace temp table grouped as
            with p as materialized (select * exclude (n, stretch), row_number() over () as cast_no from pressed p where side = 1 or player = {first}),
                 near as (select p.cast_no, count(distinct r.creature) as others from p join reach r on r.side = p.side and r.party = p.party and r.bucket = floor(p.s / 10)::bigint
                              and r.player <> p.player and r.a <= p.s + {s} and r.b >= p.s - {s} group by all)
            select p.*, case when others is not null then case {groups} end end as grp from p left join near using (cast_no)""")
        out = {}
        out["groups"] = self.rows(f"""
            with dealt as (select g.side, g.spec, g.name, g.grp, sum(h.amount) as damage
                           from (select b.*, n.name, b.s + {M.CAST_LATE_S} as until from blow b join names n using (spell)) h
                           asof join grouped g on g.side = h.side and g.party = h.party and g.player = h.player and g.name = h.name and h.until >= g.s
                           where g.grp is not null and h.s - g.s <= {M.HIT_AFTER_S} group by all),
                 cast_ as (select side, spec, name, grp, count(*) as casts, min((side, party, place, s, name)) as nth from grouped where grp is not null group by all),
                 every as (select spec, name, count(*) filter (side = 0) as c0, count(*) filter (side = 1) as c1, min((side, party, place, s, name)) as nth from grouped where grp is not null group by all),
                 mins as (select spec, sum(hi - lo) / 60000 as ours from member_run where spec is not null group by all),
                 listed as (select e.* from every e join mins using (spec) where (spec, name) in (select (spec, name) from dealt where damage > 0)
                            and (c0 / {(w['log_window']['hi'] - w['log_window']['lo']) / 60} >= {M.TARGETS_CPM} or c1 / ours >= {M.TARGETS_CPM})),
                 v as (select l.spec, l.name, l.c0 as rank, l.nth, i.grp, x.side, coalesce(c.casts, 0) as casts, coalesce(d.damage, 0) as damage
                       from listed l cross join range({len(M.TARGET_GROUPS)}) i(grp) cross join (values (0), (1)) x(side)
                       left join cast_ c on (c.side, c.spec, c.name, c.grp) = (x.side, l.spec, l.name, i.grp) left join dealt d on (d.side, d.spec, d.name, d.grp) = (x.side, l.spec, l.name, i.grp)),
                 t as (select *, sum(casts) over (partition by spec, side, grp) as total from v)
            select spec, name, grp, sum(casts) filter (side = 0), sum(damage) filter (side = 0), any_value(total) filter (side = 0),
                   sum(casts) filter (side = 1), sum(damage) filter (side = 1), any_value(total) filter (side = 1)
            from t group by spec, name, grp, rank, nth order by spec, rank desc, nth, grp""")
        named = self.casts("run", ("rotation",))
        out["aims"] = self.rows(f"""
            with life as (select 0 as side, -1 as party, creature, any_value(entry) as entry, min(s) as a, max(s) as b from log_blows where entry <> 0 group by all
                          union all select 1, party, creature, any_value(entry), min(t / 1000), max(t / 1000) from {ours} group by all),
                 aim as (select row_number() over () as n, * from (
                          select 0 as side, -1 as party, p.s, c.entry from log_presses p join log_actors c on c.actor = p.target
                          where p.role not in ('tank', 'healer') and c.entry in (select entry from log_blows)
                          union all select 1, party, t / 1000, target_entry from {named} where role not in ('tank', 'healer') and coalesce(target_entry, 0) <> 0)),
                 near as (select side, party, creature, entry, a, b, unnest(generate_series(floor(a / 10)::bigint, floor(b / 10)::bigint)) as bucket from life),
                 beside as (select aim.n, aim.side, aim.entry as target, l.entry, count(*) as count from aim join near l on l.side = aim.side and l.party = aim.party and l.bucket = floor(aim.s / 10)::bigint
                            and aim.s between l.a and l.b group by all),
                 v as (select *, sum(count) over (partition by n) as living, count(*) over (partition by n) as entries, bool_or(entry = target) over (partition by n) as there from beside),
                 e as (select side, entry, count(*) as n, count(*) filter (entry = target) / count(*) as aimed, sum(count / living) / count(*) as even from v where entries >= 2 and there group by all having count(*) >= {M.AIM_CASTS}),
                 name as (select entry, name from (select entry, arg_max(name, id) as name, 0 as rank from log_blows group by all
                            union all select target_entry, arg_max(target, (party, place, t, rank, nth)), 1 from {named} where role not in ('tank', 'healer') and coalesce(target_entry, 0) <> 0 group by all)
                          qualify row_number() over (partition by entry order by rank) = 1)
            select l.entry, name.name, l.aimed, l.even, o.aimed, o.even from e l left join e o on o.side = 1 and o.entry = l.entry left join name on name.entry = l.entry
            where l.side = 0 order by l.aimed desc, l.entry::text""")
        return out

    # ---------------------------------------------------------------- census

    def census(self):
        w = self.w
        self.pressed(), self.log_hits()
        ours, minutes = self.our_hits("run"), (w["log_window"]["hi"] - w["log_window"]["lo"]) / 60
        out = {"minutes": self.rows("select spec, sum(hi - lo) / 60000 from member_run where spec is not null group by all")}
        out["abilities"] = self.rows(f"""
            with mins as (select x.spec, coalesce((select sum(hi - lo) / 60000 from member_run m where m.spec = x.spec), 0) as ours,
                                 {minutes} * greatest(1, (select count(*) from log_actors l where l.member and l.spec = x.name)) as log from spec x),
                 hit as (select 1 as side, o.spec, n.lname from {ours} o join names n using (spell) where o.spec is not null and o.spell <> 0 and o.pet = 0
                         union all select 0, x.spec, n.lname from log_blows l join spec x on x.name = l.spec join names n using (spell) where l.within and l.spell <> 0 and l.pet = 0),
                 hits as (select spec, lname, count(*) filter (side = 0) as log, count(*) filter (side = 1) as ours from hit group by all),
                 pressed_ as (select spec, lname, count(*) filter (side = 0) as log, count(*) filter (side = 1) as ours from pressed group by all),
                 -- the id an ability is listed by: the log's last cast of the name up to this specialization, else our last
                 log_id as (select x.spec, b.lname, arg_max(b.spell, (b.spec, b.player, b.t, b.id)) as spell from spec x join both_once b on b.side = 0 and b.spec <= x.spec group by all),
                 our_id as (select lname, arg_max(spell, (party, place, t, rank, nth, id)) as spell from both_once where side = 1 group by all),
                 v as (select p.spec, p.lname, coalesce(l.spell, o.spell) as spell, p.log as log_casts, p.ours as our_casts, p.log / m.log as rcpm, p.ours / nullif(m.ours, 0) as ocpm,
                              coalesce(h.log, 0) / m.log as rhits, coalesce(h.ours, 0) / nullif(m.ours, 0) as ohits
                       from pressed_ p join mins m using (spec) left join hits h using (spec, lname) left join log_id l using (spec, lname) left join our_id o using (lname)),
                 f as (select *, coalesce(ocpm < rcpm and rhits > 0 and ohits > 0 and (ocpm = 0 or rhits / rcpm < 2) and ohits / rhits > 1.25 * ocpm / rcpm, false) as made from v)
            select f.spec, f.spell, n.name, rcpm, ocpm, ocpm / nullif(rcpm, 0), rhits, ohits, case when made then 'triggered' when log_casts > 0 and our_casts = 0 then 'never cast' when log_casts = 0 then 'ours-only' else '' end,
                   case when made then rhits else rcpm end, case when made then ohits else ocpm end
            from f join names n using (spell) order by f.spec, rcpm + coalesce(ocpm, 0) desc, f.lname""")
        return out
