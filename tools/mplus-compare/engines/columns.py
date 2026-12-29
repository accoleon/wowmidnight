"""The typed columns the engines read, written once: of an archive by DuckDB from its SQLite tables and JSON payloads, of a log from its merged events."""
import duckdb
import polars as pl

PAYLOAD = {"BIGINT": ("spell", "read_ms", "cast_id", "cast", "target_guid", "cast_result", "item", "target_entry"),
           "VARCHAR": ("why", "what", "result", "kind", "cover", "state", "target")}
KINDS = {"rotation": ("cast_verified", "cast_unverified", "cast", "interrupt", "lust_order", "blow_heal", "defensive_order", "dispel_cast", "external_cast",
                      "stop_cast", "after_tank_cast"),
         "controller": ("order",), "heal": ("cast",), "cooldown": ("cast",), "trinket": ("used",), "consumable": ("used",),
         "encounter": ("move_ability",), "pull": ("chain",)}


def archive(path, out, reflection, threads):
    """hits, events and auras of the archive at `path` as Parquet in `out`."""
    con = duckdb.connect()
    con.execute(f"set threads = {threads}; install sqlite; load sqlite; attach '{path}' as s (type sqlite, read_only)")
    shape = "{" + ", ".join(f'"{f}": "{kind}"' for kind, fields in PAYLOAD.items() for f in fields) + "}"
    kinds = " or ".join(f"(feature = '{f}' and type in ({', '.join(repr(t) for t in types)}))" for f, types in KINDS.items())
    con.execute(f"""
        copy (with u as (select id, entry, min(id) over (partition by guid) as creature from s.unit)
              select d.run_id as run, d.guid, d.t, d.id, case when d.flags & 4 <> 0 then {reflection} else coalesce(d.spell, 0) end as spell,
                     coalesce(d.amount, 0) + coalesce(d.absorbed, 0) as amount, coalesce(p.entry, 0) as pet, coalesce(d.flags & 2, 0) <> 0 as crit,
                     u.creature, u.entry
              from s.damage_done d join u on u.id = d.target left join s.unit p on p.id = d.source where u.entry <> 0
              order by d.guid, d.t, d.id) to '{out}/hits.parquet' (format parquet);
        copy (select run_id as run, guid, t, id, feature || '.' || type as kind_of, unnest(json_transform(payload, '{shape}'))
              from s.event_row where guid is not null and ({kinds}) order by guid, t, id) to '{out}/events.parquet' (format parquet);
        copy (select run_id as run, guid, t, id, spell from s.member_aura where what = 0 and coalesce(caster, guid) = guid
              order by guid, t, id) to '{out}/auras.parquet' (format parquet)""")


def log(ref, made, out):
    """The damage and casts of a log (mplus-compare's `RefFight`) and its actors as Parquet in `out`. `made`: the keys of the casts no player pressed."""
    get = lambda e, *fields: [e.get(f) for f in fields]  # noqa: E731
    hits = [(i, *get(e, "timestamp", "sourceID", "targetID"), e.get("targetInstance", 0), e.get("abilityGameID"), e.get("amount", 0) + e.get("absorbed", 0),
             e.get("hitType") == 2) for i, e in enumerate(ref.events("DamageDone", "Friendlies")) if e["type"] == "damage"]
    pl.DataFrame(hits, schema=dict(id=pl.Int64, ts=pl.Int64, source=pl.Int64, target=pl.Int64, instance=pl.Int64, ability=pl.Int64, amount=pl.Int64, crit=pl.Boolean),
                 orient="row").write_parquet(f"{out}/log-hits.parquet")
    casts = [(i, *get(e, "timestamp", "sourceID", "targetID", "abilityGameID"), (e["timestamp"], e.get("sourceID"), e.get("abilityGameID")) in made)
             for i, e in enumerate(ref.events("Casts", "Friendlies", check=False)) if e["type"] == "cast"]
    pl.DataFrame(casts, schema=dict(id=pl.Int64, ts=pl.Int64, source=pl.Int64, target=pl.Int64, ability=pl.Int64, made=pl.Boolean),
                 orient="row").write_parquet(f"{out}/log-casts.parquet")
    players, owner, (actors, _) = ref.players(), ref.owner(), ref.master()
    rows = [(i, i if i in players else owner.get(i), i in players, i in players or i in owner, a.get("type") == "Player", a.get("gameID") or 0, a.get("name"),
             (players.get(i) or {}).get("spec"), (players.get(i) or {}).get("role")) for i, a in actors.items()]
    pl.DataFrame(rows, schema=dict(actor=pl.Int64, owner=pl.Int64, member=pl.Boolean, friend=pl.Boolean, player=pl.Boolean, entry=pl.Int64, name=pl.String,
                                   spec=pl.String, role=pl.String), orient="row").write_parquet(f"{out}/log-actors.parquet")


def names(spells, out, archive=None):
    """The name of every spell the other files hold; `archive`: the hits, events and auras where they are frames and no files."""
    hits, events, auras = archive or [pl.scan_parquet(f"{out}/{f}.parquet") for f in ("hits", "events", "auras")]
    blows, casts = (pl.scan_parquet(f"{out}/log-{f}.parquet") for f in ("hits", "casts"))
    ids = pl.concat([f.select(pl.col(c).alias("spell").cast(pl.Int64)) for f, c in ((hits, "spell"), (events, "spell"), (events, "cast"), (events, "cast_id"), (events, "item"),
                                                                                     (auras, "spell"), (blows, "ability"), (casts, "ability"))]).unique().drop_nulls().collect().to_series().to_list()
    ids = sorted({*ids, 0, 116844, *spells.kicks})
    pl.DataFrame({"spell": ids, "name": [spells.name(i) for i in ids]}, schema=dict(spell=pl.Int64, name=pl.String)).with_columns(
        lname=pl.Series([spells.name(i).lower() for i in ids])).write_parquet(f"{out}/names.parquet")
