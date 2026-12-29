"""The analyses by place of a dungeon: `abilities` (damage per spec and ability), `uptime` (buffs) and `presses` (damage potions,
raid haste, major cooldowns). A place and where it begins are `mplus-run`'s (`tools/mplus-run/places.py` and the dungeon's data
file).

Each side, a log or a key of ours, is read into one plain dictionary (`ref_side`, `ours_side`); the sections are counted from those.
Times are key seconds. `MC` is the mplus-compare module, set by whoever loads this one.
"""
import functools
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN_DIR = HERE.parent / "mplus-run"
if str(RUN_DIR) not in sys.path:
    sys.path.append(str(RUN_DIR))

import archive as arc  # noqa: E402
import frames  # noqa: E402  (this directory's readers)
import places  # noqa: E402
import phases  # noqa: E402  (the phases of a side by its route's `phase` lines)
import polars as pl  # noqa: E402
from frames import seconds, zero  # noqa: E402
from polars import col, lit, when  # noqa: E402

MC = None
NAMES = ("abilities", "uptime", "presses")
LENGTH_S = 100          # the window from a place's first blow, on both sides
UPTIME_GAP = .10        # a buff is listed when its shares differ by this much
USE_GAP_S = 10          # casts of one potion, raid haste or cooldown by one member this close together are one use
POTION = "damage potion"
HASTE = "raid haste"
PARTY = "party"
POTIONS = {"Light's Potential", "Potion of Recklessness", "Liquid Luster", "Draught of Rampant Abandon", "Potion of Zealotry"}
HASTES = {"Bloodlust", "Heroism", "Time Warp", "Primal Rage", "Fury of the Aspects", "Harrier's Cry"}
# the major cooldowns of a specialization, by name: every spell id of a name is one cooldown
MAJOR = {
    "Warrior-Arms": ("Avatar", "Bladestorm", "Colossus Smash"), "Warrior-Fury": ("Avatar", "Recklessness"),
    "Warrior-Protection": ("Avatar",), "Paladin-Holy": ("Avenging Wrath", "Avenging Crusader"),
    "Paladin-Protection": ("Avenging Wrath",), "Paladin-Retribution": ("Avenging Wrath",),
    "Hunter-BeastMastery": ("Bestial Wrath",), "Hunter-Marksmanship": ("Trueshot",), "Hunter-Survival": ("Takedown",),
    "Rogue-Assassination": ("Deathmark",), "Rogue-Outlaw": ("Adrenaline Rush", "Killing Spree"), "Rogue-Subtlety": ("Shadow Blades",),
    "Priest-Discipline": ("Evangelism",), "Priest-Holy": ("Apotheosis", "Divine Hymn"), "Priest-Shadow": ("Voidform", "Power Infusion"),
    "DeathKnight-Blood": ("Dancing Rune Weapon",), "DeathKnight-Frost": ("Pillar of Frost", "Breath of Sindragosa"),
    "DeathKnight-Unholy": ("Army of the Dead", "Dark Transformation"), "Shaman-Elemental": ("Ascendance", "Stormkeeper", "Ancestral Swiftness"),
    "Shaman-Enhancement": ("Ascendance", "Doom Winds"), "Shaman-Restoration": ("Ascendance",), "Mage-Arcane": ("Arcane Surge",),
    "Mage-Fire": ("Combustion",), "Mage-Frost": ("Icy Veins",), "Warlock-Affliction": ("Summon Darkglare",),
    "Warlock-Demonology": ("Summon Demonic Tyrant",), "Warlock-Destruction": ("Summon Infernal",),
    "Monk-Brewmaster": ("Invoke Niuzao, the Black Ox",), "Monk-Mistweaver": ("Invoke Yu'lon, the Jade Serpent",),
    "Monk-Windwalker": ("Zenith",), "Druid-Balance": ("Celestial Alignment", "Incarnation: Chosen of Elune"),
    "Druid-Feral": ("Berserk", "Incarnation: Avatar of Ashamane"), "Druid-Guardian": ("Berserk", "Incarnation: Guardian of Ursoc"),
    "Druid-Restoration": ("Tranquility",), "DemonHunter-Havoc": ("Metamorphosis",), "DemonHunter-Vengeance": ("Metamorphosis",),
    "DemonHunter-Devourer": ("Metamorphosis", "Void Metamorphosis"), "Evoker-Devastation": ("Dragonrage",),
    "Evoker-Preservation": ("Rewind",), "Evoker-Augmentation": ("Breath of Eons",)}


# ---------------------------------------------------------------- reading one side

def dungeon_file(ref, key=None):
    """The data file of `key`, else the one whose `reference` directory holds the reference's stored run."""
    folder = Path(os.environ.get("MPLUS_RUN_DUNGEONS") or RUN_DIR / "dungeons")
    if key:
        path = folder / f"{key}.toml"
        if not path.is_file():
            raise MC.Fail(f"no dungeon data file {path}")
        return path
    for path in sorted(folder.glob("*.toml")):
        if (MC.MPLUS_STORE / places.Layout(path).reference / f"{ref.record.get('run_id')}.json").is_file():
            return path
    raise MC.Fail(f"no dungeon data file under {folder} for {ref.label}: the places are a data file's (--dungeon)")


def intervals(bounds, end, log):
    """{place: [from, to]} in key seconds. A place whose next one has no start while a later one does runs to that later start in a
    key; in a log nothing says where it ends and it is left out."""
    out = {}
    for i, (name, a, b) in enumerate(bounds):
        if a is None:
            continue
        stop = b
        if b is None or b < a:
            later = [s for _, s, _ in bounds[i + 1:] if s is not None and s > a]
            if later and log:
                continue
            stop = min(later) if later else end
        out[name] = [a, min(stop, end)]
    return out


def ref_side(layout_path, selector, cache_dir):
    """One log, kept under $RUNTIME_ROOT/cache/mplus-compare until the tools, the data file or the log's pages change."""
    layout = places.Layout(Path(layout_path))
    r = MC.resolve_ref(selector, MC.WclCache(cache_dir))
    state = hashlib.sha256()
    for f in (HERE / "mplus-compare", HERE / "byplace.py", HERE / "phases.py", HERE / "timeline.py", RUN_DIR / "places.py", HERE.parent / "lib" / "wcl.py",
              *(p for p in phases.files(layout) if p)):
        state.update(f.read_bytes())
    state.update(json.dumps([layout.data, r.record, sorted(r.pages)], sort_keys=True, default=str).encode())
    kept = MC.runtime_root() / "cache" / "mplus-compare" / f"places-{selector.replace('#', '-')}-{state.hexdigest()[:16]}.json"
    try:
        return json.loads(kept.read_text())
    except (OSError, ValueError):
        pass
    try:
        out = read_ref(layout, r)
    except places.Fail as e:
        raise MC.Fail(str(e))
    try:
        kept.parent.mkdir(parents=True, exist_ok=True)
        part = kept.with_suffix(f".{os.getpid()}")
        part.write_text(json.dumps(out))
        part.replace(kept)
    except OSError:
        pass
    return out


def read_ref(layout, r):
    players, owner, (_, abilities) = r.players(), r.owner(), r.master()
    side = places.log_rows(MC, layout, r)[1]
    selector = str(r.record.get("run_id") or r.selector)
    read, _, why = phases.of_log(layout, r, side)
    if why:
        raise places.Fail(f"log {selector} has no phases: {why}")
    bounds = phases.bounds(read)
    creature = {e.get("abilityGameID") for e in r.events("DamageTaken") if e.get("targetID") in players and e.get("sourceID") not in players
                and e.get("sourceID") not in owner} - {places.MELEE}
    dmg, active, recorded = defaultdict(list), defaultdict(lambda: defaultdict(set)), set()
    for e in MC.ref_damage_events(r, None, None):
        src = e.get("sourceID")
        own = src if src in players else owner.get(src)
        if e["type"] != "damage" or own is None or e.get("targetID") in players or e.get("targetID") in owner:
            continue
        t = r.fs(e["timestamp"])
        spell = e.get("abilityGameID") or 0
        dmg[str(own)].append([round(t, 3), spell, e.get("amount", 0) + e.get("absorbed", 0), int(spell in creature)])
        if src == own:
            held = {int(x) for x in (e.get("buffs") or "").split(".") if x}
            active[str(own)][int(t)] |= held
            recorded |= held
    casts = {str(a): [[round(t, 3), spell] for t, spell, _, _ in rows] for a, rows in MC.ref_player_casts(r, None, None).items()}
    return dict(label=selector, log=True, places=intervals(bounds, side.n, True), order=[x["name"] for x in read], wipes=[],
                members=[[str(a), p["spec"]] for a, p in sorted(players.items())], dmg={g: sorted(v) for g, v in dmg.items()},
                active={g: [[s, sorted(v)] for s, v in sorted(by.items())] for g, by in active.items()},
                casts={g: sorted(v) for g, v in casts.items()}, recorded=sorted(recorded), potions=[],
                names={str(i): n for i, n in sorted(abilities.items()) if n})


def aura_up(rows):
    """[(from, to)] of one aura's [(s, on|change|off)]; an aura whose first row is no begin was up from before."""
    out, since = [], None
    for i, (t, kind) in enumerate(rows):
        if i == 0 and kind != "on":
            since = -1e18
        if kind == "off":
            if since is not None:
                out.append((since, t))
            since = None
        elif since is None:
            since = t
    if since is not None:
        out.append((since, 1e18))
    return out


def key_sides(layout, keys, labels=None):
    """One side a key of ours, all calculated together. `keys`: [(path, mplus-run `Key`, its `KeyRows`, its places.Side, its `phases.of_key` or None)]; `labels`: their
    names, the keys' own by default."""
    opened, parties, wins, bounds = {}, [], [], []
    for path, key, rows, side, read in keys:
        db = opened.setdefault(str(path), None) or MC.Ours(str(path))
        opened[str(path)] = db
        P = MC.Party(db, key.run, key.group, key.start_ms, key.level, key.instance)
        P.members = key.members
        read, _, why = read or phases.of_key(layout, path, key, rows, side)
        parties.append(P)
        bounds.append((phases.bounds(read), why))
        wins.append((P, MC.Win(key.start_ms, key.start_ms + int(rows.end * 1000))))
    ours = MC.sides.Ours(parties)
    blows, casts = ours.our_hits(wins).filter(col("amount") != 0), ours.casts(wins, ("rotation", "heal", "cooldown", "item", "lust"))
    second = (seconds(col("t")) - seconds(col("start"))).cast(pl.Int64)      # the whole second of the key
    struck = blows.filter(~col("by_pet")).join(ours.members(wins).select("party", "guid", "start"), on=["party", "guid"]).select("party", "guid", "t", second=second).sort("t").pipe(frames.shared)
    held = frames.held(parties, {i: int(w.hi) for i, (_, w) in enumerate(wins)}).with_columns(a=col("a").fill_null(0), b=col("b").fill_null(1 << 60))
    who = ["party", "guid"]
    # the seconds of the first and the last blow under an aura, and every second with a blow between
    under = (held.sort("a").join_asof(struck.select(*who, "t", first="second", since="t").rename({"t": "a"}), on="a", by=who, strategy="forward", check_sortedness=False).sort("b")
             .join_asof(struck.select(*who, "t", last="second", until="t").rename({"t": "b"}), on="b", by=who, strategy="backward", check_sortedness=False).filter(col("since") <= col("until"))
             .select(*who, "spell", second=pl.int_ranges("first", col("last") + 1)).explode("second").unique())
    potion = frames.payload(parties, {"consumable": ("used",)}, dict(spell=pl.Int64, category=pl.String), {i: (w.lo, w.hi) for i, (_, w) in enumerate(wins)}).filter(
        col("category") == "damage_potion", zero("spell") != 0)
    seen = struck.select(*who, "second").unique().pipe(frames.shared)
    member = col("guid").cast(pl.String).alias("member")
    at = seconds(col("t") - col("start")).round(3)
    start = ours.members(wins).select(*who, "start")
    got = dict(
        dmg=blows.join(start, on=who).select("party", member, t=at, spell="own_spell", amount="amount", mark="reflected"),
        active=under.join(seen, on=[*who, "second"], how="semi").select("party", member, "second", "spell"), struck=seen.select("party", member, "second"),
        casts=casts.join(start, on=who).select("party", member, t=at, spell="spell", rank="rank", nth="nth", id="id"),
        potions=potion.join(ours.members(wins).select(*who, "lo", "hi"), on=who).filter(col("t").is_between("lo", "hi")).select("party", "spell").unique())
    out = []
    for i, (path, key, rows, _, _) in enumerate(keys):
        between, why = bounds[i]
        out.append(dict(label=(labels or {}).get(i) or key.label, log=False, places=intervals(between, rows.end, False), order=[n for n, _, _ in between], wipes=sorted(rows.wipes),
                        members=[[str(g), m["spec"]] for g, m in sorted(key.members.items())], recorded=[], names={},
                        auras="member_aura" in parties[i].db.names, party=i, frames=got) | ({"unplaced": why} if why else {}))
    return out


def labels(ctx):
    """{party: the name of its side}."""
    return {P: f"{P.db.label} {P.suffix}" if len(ctx.ours) > 1 else P.suffix for P in ctx.parties}


def log_sides(selectors, layout_path, cache_dir):
    """The sides of these logs, their rows as frames."""
    out = []
    for selector in selectors:
        side = dict(ref_side(layout_path, selector, cache_dir))
        rows = lambda kind: [(g, *x) for g, v in side.pop(kind).items() for x in v]  # noqa: B023, E731
        dmg, casts, active, potions = rows("dmg"), rows("casts"), rows("active"), side.pop("potions")
        shape = dict(member=pl.String, t=pl.Float64, spell=pl.Int64)
        order = [lit(0, pl.Int64).alias(name) for name in ("rank", "nth")]
        found = dict(
            dmg=pl.LazyFrame(dmg, schema={**shape, "amount": pl.Int64, "mark": pl.Int64}, orient="row").with_columns(col("mark") != 0),
            casts=pl.LazyFrame(casts, schema=shape, orient="row").with_row_index("id").with_columns(col("id").cast(pl.Int64), *order),
            struck=pl.LazyFrame([x[:2] for x in active], schema=dict(member=pl.String, second=pl.Int64), orient="row"),
            active=pl.LazyFrame(active, schema=dict(member=pl.String, second=pl.Int64, spell=pl.List(pl.Int64)), orient="row").explode("spell").drop_nulls(),
            potions=pl.LazyFrame({"spell": potions}, schema=dict(spell=pl.Int64)))
        side.update(party=0, frames={kind: x.with_columns(party=lit(0, pl.Int64)) for kind, x in found.items()})
        out.append(side)
    return out


_READ = {}      # (data file, archive, run, instance) -> (archive, mplus-run `Key`, `KeyRows`, `phases.of_key`), None without such a key


def read_parties(layout, parties):
    """The entries of `_READ` of these parties, those not read before in one read."""
    names, asked = {P: (str(layout.file), str(P.db.path), P.run, P.instance) for P in parties}, {}
    for name in names.values():
        if name not in _READ and name not in asked:
            db = arc.Archive(f"{name[1]}:{name[2]}", MC.runtime_root())
            key = next((k for k in db.keys(MC.SPEC_NAMES, layout.mode) if k.instance == name[3]), None)
            if key is None:
                _READ[name] = None
            else:
                asked[name] = db, key, None
    for (name, (db, key, _)), rows in zip(asked.items(), arc.read_keys(list(asked.values()), layout) if asked else ()):
        _READ[name] = str(db.path), key, rows, phases.of_key(layout, db.path, key, rows)
    return [_READ[name] for name in names.values()]


def collect(ctx, dungeon=None):
    """(log sides, key sides)."""
    layout = places.Layout(dungeon_file(ctx.ref, dungeon))
    refs, names = list(dict.fromkeys([ctx.ref.selector, *(r.selector for r in ctx.more_refs)])), labels(ctx)
    logs, found = log_sides(refs, str(layout.file), str(ctx.ref.cache.dir)), read_parties(layout, list(names))
    for P, got in zip(names, found):
        if got is None:
            raise MC.Fail(f"{P.db.path} run {P.run} holds no keystone of instance {P.instance} in {layout.name}")
    found = [(path, key, rows, rows.side, read) for path, key, rows, read in found]
    names = dict(enumerate(names.values()))
    return logs, key_sides(layout, found, names) if found else []


# ---------------------------------------------------------------- counting

COLUMNS = dict(dmg=("member", "t", "spell", "amount", "mark"), casts=("member", "t", "spell", "rank", "nth", "id"), struck=("member", "second"), active=("member", "second", "spell"),
               potions=("spell",))


def table(sides, kind):
    """The rows of a kind of every side, `side` its number among them. Sides read together share a frame, each its `party`."""
    held = {}
    for i, s in enumerate(sides):
        held.setdefault(id(s["frames"][kind]), (s["frames"][kind].lazy(), []))[1].append((s["party"], i))
    return pl.concat([x.join(pl.LazyFrame(at, schema=dict(party=pl.Int64, side=pl.Int64), orient="row"), on="party").select("side", *COLUMNS[kind]) for x, at in held.values()])


class Book:
    """Spell names across the sides: the logs' ability lists first, the telemetry cache and DB2 SpellName for the rest. Melee is one
    name."""

    def __init__(self, sides):
        self.sides, self.spells = sides, MC.Spells(extra={int(i): n for s in sides for i, n in s["names"].items()}, db2=False)

    def name(self, spell):
        if spell in (0, 1):
            return "Melee"
        if spell not in self.spells.names and (found := spell_table().get(spell)):
            self.spells.names[spell] = found
        return self.spells.name(spell)

    def frame(self, kind, of=lambda name: name):
        """`of` the name of every spell in the sides' rows of a kind."""
        shape = dict(spell=pl.Int64, name=pl.String)
        return frames.deferred(table(self.sides, kind).select("spell").unique(), lambda x: pl.DataFrame({"spell": x["spell"], "name": [of(self.name(i)) for i in x["spell"]]}, schema=shape), shape)


@functools.cache
def spell_table():
    """{id: name} of DB2 SpellName, read once a process; empty without DB2: a spell then stays its number."""
    data = MC.db2_data()
    if not data or not (Path(data) / "SpellName.db2").is_file():
        return {}
    try:
        return MC.spell_names(data)
    except Exception as e:
        print(f"{MC.TOOL}: SpellName not read ({e}): spells without a name stay numbers", file=sys.stderr)
        return {}


def stay(side, place):
    """(from, to) of the seconds of a place that are averaged: to the first wipe there; None: the side did not reach it."""
    if place not in side["places"]:
        return None
    a, b = side["places"][place]
    b = min([w for w in side["wipes"] if a <= w < b], default=b)
    return (a, b) if b - a >= 1 else None


def pairs(logs, keys, place, length):
    """[(log, key, log from, key from, seconds)]: every log with every key that reached the place, over one length for both. A key
    played after one of the logs (`own`) is paired with that log alone."""
    out, labels = [], {j["label"] for j in logs}
    for k in keys:
        for j in logs:
            if k.get("own") in labels and j["label"] != k["own"]:
                continue
            x, y = stay(j, place), stay(k, place)
            if x and y:
                out.append((j, k, x[0], y[0], min(length, x[1] - x[0], y[1] - y[0])))
    return out


def order_of(sides):
    return list(dict.fromkeys(n for s in sides for n in s["order"]))


def specs_of(sides):
    return {spec for s in sides for _, spec in s["members"]}


def both_specs(logs, keys):
    role = MC.wcllib.spec_role
    return sorted(specs_of(logs) & specs_of(keys), key=lambda s: (MC.ROLE_ORDER[role(s)], s))


def compared(logs, keys, length, specs):
    """The windows of every place and specialization of `specs` on both sides: ({(place, spec): (seconds of each pair, labels of the logs, of the keys)}, their frame:
    place, spec, `i` 0 for a log and 1 for a key, `side` its number in logs + keys, member, from `a` to `b`, and in how many pairs they are)."""
    found, rows, number = {}, Counter(), {id(s): i for i, s in enumerate(logs + keys)}
    for place in order_of(logs + keys):
        got = pairs(logs, keys, place, length)
        for spec in specs:
            for j, k, ja, ka, n in got:
                who = of_spec(j, spec), of_spec(k, spec)
                if not all(who):
                    continue
                lengths, *used = found.setdefault((place, spec), ([], set(), set()))
                lengths.append(n)
                for i, (side, a) in enumerate(((j, ja), (k, ka))):
                    used[i].add(side["label"])
                    rows.update((place, spec, i, number[id(side)], g, a, a + n) for g in who[i])
    shape = dict(place=pl.String, spec=pl.String, i=pl.Int64, side=pl.Int64, member=pl.String, a=pl.Float64, b=pl.Float64, pairs=pl.Int64)
    return found, pl.LazyFrame([(*k, n) for k, n in rows.items()], schema=shape, orient="row").with_row_index("window")


def inside(windows, rows, at):
    """`rows` with each window whose member and time `at` they lie in, a <= at < b."""
    bucket = lambda x: (x / 100).floor().cast(pl.Int64)  # noqa: E731
    return (rows.with_columns(bucket=bucket(col(at))).join(windows.with_columns(bucket=pl.int_ranges(bucket(col("a")), bucket(col("b")) + 1)).explode("bucket"), on=["side", "member", "bucket"])
            .filter(col("a") <= col(at), col(at) < col("b")).drop("bucket"))


def of_spec(side, spec):
    return [g for g, s in side["members"] if s == spec]


def sources(logs, keys, extra):
    return [f"logs: {', '.join(s['label'] for s in logs)}; ours: {len(keys)} keys ({', '.join(s['label'] for s in keys)})", *extra]


def abilities(logs, keys, length=LENGTH_S):
    """(the section, its ratios by place and spec)."""
    sec = MC.Section("abilities", "Damage by place, spec and ability, reference against ours")
    sec.sources = sources(logs, keys, [
        f"per place a window from its first blow, equal on both sides: {length:g} s, cut at the end of the shorter side (its next place, a wipe "
        "of ours there, or the end of the key); every log is paired with every key that reached the place and holds the spec, and a row is "
        "the mean over the pairs",
        "damage = amount + absorbed on creatures, pets on their owner; a hit = one damage event; white hits are Melee; abilities of one name merge; "
        "missing = reference - ours; creature's spell = damage a member deals with a spell the creatures use on the party"])
    sides, specs, places_ = logs + keys, both_specs(logs, keys), order_of(logs + keys)
    found, windows = compared(logs, keys, length, specs)
    hits = inside(windows, table(sides, "dmg"), "t").join(Book(sides).frame("dmg"), on="spell")
    got = yield dict(hits=hits.group_by("place", "spec", "i", "name").agg((col("amount") * col("pairs")).sum(), n=col("pairs").sum(), mark=col("mark").any()))
    summed, marks = defaultdict(lambda: ({}, {})), defaultdict(set)
    for place, spec, i, name, amount, n, mark in got["hits"].rows():
        summed[place, spec][i][name] = amount, n
        if mark:
            marks[place, spec].add(name)
    summary, detail, ratios = [], {}, []
    for place in places_:
        for spec in specs:
            lengths, *used = found.get((place, spec), ([], set(), set()))
            sums, marked = summed[place, spec], marks[place, spec]
            if not lengths:
                continue
            count = len(lengths)
            total = [sum(x[0] for x in s.values()) / count for s in sums]
            if not any(total):
                continue
            row = dict(place=place, spec=spec, ref=total[0], ours=total[1], ratio=MC.ratio(total[1], total[0]), seconds=sum(lengths) / count,
                       shortest=min(lengths), longest=max(lengths), keys=len(used[1]), logs=len(used[0]))
            ratios.append(row)
            span = f"{row['shortest']:.0f}-{row['longest']:.0f}" if row["longest"] - row["shortest"] >= 1 else f"{row['longest']:.0f}"
            summary.append([place, spec, row["ref"], row["ours"], row["ratio"], f"{row['seconds']:.0f} ({span})", row["keys"], row["logs"]])
            for name in sorted(set(sums[0]) | set(sums[1])):
                (rd, rh), (od, oh) = sums[0].get(name, (0, 0)), sums[1].get(name, (0, 0))
                detail.setdefault(place, []).append(dict(
                    spec=spec, ability=name + (" (creature's spell)" if name in marked else ""), ref=rd / count, ours=od / count,
                    ref_share=MC.ratio(rd / count, total[0]), ours_share=MC.ratio(od / count, total[1]), ref_hits=rh / count,
                    ours_hits=oh / count, ref_each=rd / rh if rh else None, ours_each=od / oh if oh else None))
    cols = ["ability", "reference", "ours", "missing", "ref share", "ours share", "ref hits", "ours hits", "ref a hit", "ours a hit"]
    pct = lambda x: "-" if x is None else f"{100 * x:.0f} %"
    line = lambda r: [r["ability"], r["ref"], r["ours"], r["ref"] - r["ours"], pct(r["ref_share"]), pct(r["ours_share"]), r["ref_hits"], r["ours_hits"],
                      r["ref_each"], r["ours_each"]]
    missing = lambda r: (-(r["ref"] - r["ours"]), r["spec"], r["ability"])
    sec.table("Damage by place and spec", ["place", "spec", "reference", "ours", "ratio", "window s (shortest-longest)", "keys", "logs"], summary)
    everywhere = sorted(((p, r) for p, rows in detail.items() for r in rows), key=lambda x: (missing(x[1]), places_.index(x[0])))
    sec.table("The largest damage missing, all places", ["place", "spec", *cols], [[p, r["spec"], *line(r)] for p, r in everywhere[:30]])
    for place in places_:
        if place in detail:
            sec.table(f"{place}: abilities by the damage missing", ["spec", *cols], [[r["spec"], *line(r)] for r in sorted(detail[place], key=missing)])
    return sec, ratios


def uptime(logs, keys, length=LENGTH_S):
    sec = MC.Section("uptime", "Buffs whose share differs by place and spec, reference against ours")
    sec.sources = sources(logs, keys, [
        f"the windows of `abilities` ({length:g} s); share = of the seconds in which the member itself deals damage, those with the buff up at a "
        "blow: the reference's damage events' `buffs` field, ours `member_aura` (beneficial auras); buffs of one name merge, the damage potions into `damage potion`, Bloodlust, Heroism and their like into `raid haste`",
        f"listed: shares {100 * UPTIME_GAP:.0f} points or more apart, of the buffs both sides record: in a `buffs` field of these logs and in "
        "a key's member_aura"])
    if any(not k.get("auras", True) for k in keys):
        sec.notes.append("an archive has no member_aura table: its keys are left out")
        keys = [k for k in keys if k.get("auras", True)]
    sides = logs + keys
    # one buff for the potions and one for the raid haste: the sides drink and cast different ones
    one = lambda n: POTION if n in POTIONS else HASTE if n in HASTES else n  # noqa: E731
    book = Book(sides)
    recorded = {one(book.name(s)) for x in logs for s in x["recorded"]}
    up = table(sides, "active").join(book.frame("active", one), on="spell").pipe(frames.shared)
    specs = both_specs(logs, keys)
    found, windows = compared(logs, keys, length, specs)
    windows = windows.with_columns(a=col("a").floor())
    got = yield dict(
        blows=inside(windows, table(sides, "struck"), "second").group_by("place", "spec", "i").agg(col("pairs").sum()),
        under=inside(windows, up.select("side", "member", "second", "name").unique(), "second").group_by("place", "spec", "i", "name").agg(col("pairs").sum()),
        ever=up.filter(col("side") >= len(logs)).select("name").unique())
    counts, helds = {x[:3]: x[3] for x in got["blows"].rows()}, defaultdict(Counter)
    for place, spec, i, name, n in got["under"].rows():
        helds[place, spec, i][name] = n
    rows, unrecorded = [], set()
    for place in order_of(sides):
        for spec in specs:
            secs, held = [counts.get((place, spec, i), 0) for i in (0, 1)], [helds[place, spec, i] for i in (0, 1)]
            if not all(secs):
                continue
            unrecorded |= set(held[1]) - recorded
            for buff in sorted((set(held[0]) | set(held[1])) & recorded):
                r, o = held[0][buff] / secs[0], held[1][buff] / secs[1]
                if abs(r - o) >= UPTIME_GAP:
                    rows.append((place, spec, buff, r, o, "not in these windows of ours" if not held[1][buff] else "not in these windows of the logs" if not held[0][buff] else ""))
    at = order_of(logs + keys)
    ever = set(got["ever"]["name"])
    never = defaultdict(set)
    for place, spec, buff, r, o, _ in rows:
        if buff not in ever:
            never[spec, buff].add(place)
    rows = [x for x in rows if x[2] in ever]
    rows.sort(key=lambda x: (at.index(x[0]), -abs(x[3] - x[4]), x[1], x[2]))
    sec.table("Buffs by place", ["place", "spec", "buff", "reference", "ours", "points", "flag"],
              [[p, s, b, f"{100 * r:.0f} %", f"{100 * o:.0f} %", f"{100 * (o - r):+.0f}", f] for p, s, b, r, o, f in rows])
    if never:
        sec.table("Buffs the logs' field holds and no key's member_aura ever does (a debuff, a passive, or one ours lacks)", ["spec", "buff", "places"],
                  [[s, b, ", ".join(sorted(p, key=at.index))] for (s, b), p in sorted(never.items())])
    if unrecorded:
        sec.notes.append("left out, never in a `buffs` field of these logs: " + ", ".join(sorted(unrecorded)))
    return sec, rows


def uses(sides, book):
    """The uses (side, t, who, what, spell name) of the damage potions, the raid haste and each specialization's major cooldowns. A cast within USE_GAP_S of the one
    before it of the same thing is that use."""
    members = pl.LazyFrame([(i, g, spec) for i, s in enumerate(sides) for g, spec in s["members"]], schema=dict(side=pl.Int64, member=pl.String, spec=pl.String), orient="row")
    major = pl.LazyFrame([(spec, name, True) for spec in sorted(specs_of(sides)) for name in sorted(set(MAJOR.get(spec, ())))], schema=dict(spec=pl.String, name=pl.String, major=pl.Boolean), orient="row")
    drunk = pl.concat([table(sides, "potions").join(book.frame("potions"), on="spell").select("name"), pl.LazyFrame({"name": sorted(POTIONS)})]).unique().with_columns(potion=lit(True))
    haste, potion = col("name").is_in(sorted(HASTES)), col("potion").is_not_null()
    one = ["side", "member", "what"]
    return (table(sides, "casts").join(book.frame("casts"), on="spell").join(members, on=["side", "member"]).join(drunk, on="name", how="left").join(major, on=["spec", "name"], how="left")
            .filter(potion | haste | col("major")).with_columns(who=when(~potion & haste).then(lit(PARTY)).otherwise("spec"),
                                                               what=when(potion).then(lit(POTION)).when(haste).then(lit(HASTE)).otherwise("name"))
            .sort(*one, "t", "rank", "nth", "id").filter((col("t") - col("t").shift(1).over(one) >= USE_GAP_S).fill_null(True)).select("side", "t", "who", "what", "name")
            .sort("side", "t", "who", "what", "name"))


def presses(logs, keys):
    """(the section, its flagged rows)."""
    sec = MC.Section("presses", "Damage potions, raid haste and major cooldowns: when they are used, reference against ours")
    sec.sources = sources(logs, keys, [
        "seconds of the key's clock; logs: Casts/Friendlies; ours: cast_verified, cast_unverified (not-cast reasons left out), heal, "
        "cooldown, consumable, trinket and lust_order rows",
        f"one member's rows of one of them within {USE_GAP_S} s are one use; a place runs from its first blow to the next one's; share = of the "
        "logs (of our keys) that hold the spec and reached the place, those that used it there; flagged: more than half on one side, fewer "
        "than half on the other"])
    sides = logs + keys
    book = Book(sides)
    got = yield dict(uses=uses(sides, book))
    used = [[] for _ in sides]
    for i, *use in got["uses"].rows():
        used[i].append(tuple(use))
    at = order_of(sides)
    things = sorted({(who, what) for u in used for _, who, what, _ in u}, key=lambda x: (x[0] != PARTY, x[0], x[1] != POTION, x[1]))
    place_of = lambda side, t: next((p for p, (a, b) in side["places"].items() if a <= t < b), "-")
    has = lambda side, who: who == PARTY or bool(of_spec(side, who))
    if keys:   # a spec only the logs hold has nothing to stand beside
        things = [x for x in things if x[0] == PARTY or x[0] in specs_of(keys)]
    table = []
    for who, what in things:
        for place in at:
            count = [[0, 0], [0, 0]]
            for side, u in zip(sides, used):
                if has(side, who) and place in side["places"]:
                    a, b = side["places"][place]
                    x = count[0 if side["log"] else 1]
                    x[1] += 1
                    x[0] += any(w == who and h == what and a <= t < b for t, w, h, _ in u)
            (lu, ln), (ku, kn) = count
            if not lu and not ku or not ln or not kn:
                continue
            r, o = lu / ln, ku / kn
            flag = "logs use it, ours do not" if r > .5 > o else "ours use it, logs do not" if o > .5 > r else ""
            table.append(dict(place=place, spec=who, what=what, logs=f"{lu}/{ln}", keys=f"{ku}/{kn}", log_share=r, ours_share=o, flag=flag))
    table.sort(key=lambda x: (not x["flag"], -abs(x["log_share"] - x["ours_share"]) if x["flag"] else 0, at.index(x["place"]), x["spec"], x["what"]))
    sec.table("By place", ["place", "spec", "what", "logs", "ref share", "our keys", "ours share", "flag"],
              [[x["place"], x["spec"], x["what"], x["logs"], f"{100 * x['log_share']:.0f} %", x["keys"], f"{100 * x['ours_share']:.0f} %", x["flag"]]
               for x in table])
    for who, what in things:
        lines = []
        for side, u in zip(sides, used):
            if has(side, who):
                got = [f"{t:.0f} {place_of(side, t)}" + (f" ({n})" if what in (POTION, HASTE) else "") for t, w, h, n in u if w == who and h == what]
                lines.append([("log " if side["log"] else "ours ") + side["label"], "; ".join(got) or "none"])
        sec.table(f"{who}: {what}, every use (second of the key, place)", ["side", "uses"], lines)
    return sec, [x for x in table if x["flag"]]


def section(name, logs, keys, length=LENGTH_S):
    """One of NAMES: a generator as the other analyses are, of (its Section, its rows)."""
    if name == "presses":
        return presses(logs, keys)
    return (abilities if name == "abilities" else uptime)(logs, keys, length) if keys else none(name)


def none(name):
    sec = MC.Section(name, f"{name}: not run")
    sec.notes.append("it compares our keys with the logs: no --ours party")
    yield {}
    return sec, None
