"""The analyses by place of a dungeon: `abilities` (damage per spec and ability), `uptime` (buffs) and `presses` (damage potions,
raid haste, major cooldowns). A place and where it begins are `mplus-run`'s (`tools/mplus-run/places.py` and the dungeon's data
file).

Each side, a log or a key of ours, is read into one plain dictionary (`ref_side`, `ours_side`); the sections are counted from those.
Times are key seconds. `MC` is the mplus-compare module, set by whoever loads this one.
"""
import bisect
import functools
import hashlib
import json
import multiprocessing
import os
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUN_DIR = HERE.parent / "mplus-run"
if str(RUN_DIR) not in sys.path:
    sys.path.append(str(RUN_DIR))

import archive as arc  # noqa: E402
import places  # noqa: E402
import phases  # noqa: E402  (the phases of a side by its route's `phase` lines)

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
    damage, _, side = places.log_side(MC, layout, r)
    selector = str(r.record.get("run_id") or r.selector)
    read, _, why = phases.of_log(layout, r, (damage, side))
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


def our_damage(db, key, lo, hi):
    """(t ms, member, spell, amount + absorbed, reflected, by a pet) of every hit on a creature, in the order of t. A typed archive's
    table is read itself: its view writes every row as JSON."""
    if {"absorbed", "flags", "source"} <= {r[1] for r in db.q("pragma table_info(damage_done)")}:
        guids = ",".join(str(int(g)) for g in key.members)
        return db.q("select d.t, d.guid, coalesce(d.spell, 0), coalesce(d.amount, 0) + coalesce(d.absorbed, 0), (d.flags & 4) != 0, "
                    "d.source is not null from damage_done d join unit u on u.id=d.target "
                    f"where d.guid in ({guids}) and d.run_id=? and d.t between ? and ? and u.entry and coalesce(d.amount, 0) + coalesce(d.absorbed, 0) "
                    "order by d.t, d.id", key.run, lo, hi)
    out = []
    for t, g, d in db.rows(list(key.members), "damage", "done", lo, hi, key.run):
        amount = (d.get("amount") or 0) + (d.get("absorbed") or 0)
        if d.get("target_entry") and amount:
            out.append((t, g, d.get("spell") or 0, amount, int(bool(d.get("reflected"))), int(bool(d.get("source_entry")))))
    return out


def ours_side(db, key, bounds, end, wipes):
    """One key of ours: `db` an mplus-compare `Ours`, `key` an mplus-run `Key`, `bounds` and `wipes` in key seconds."""
    P = MC.Party(db, key.run, key.group, key.start_ms, key.level, key.instance)
    P.members = key.members
    lo, hi, sec = key.start_ms, key.start_ms + int(end * 1000), lambda t: (t - key.start_ms) / 1000
    dmg, blows = defaultdict(list), defaultdict(list)
    for t, g, spell, amount, reflected, pet in our_damage(db, key, lo, hi):
        dmg[str(g)].append([round(sec(t), 3), spell, amount, reflected])
        if not pet:
            blows[g].append(t / 1000)
    auras = bool(db.q("select 1 from sqlite_master where name='member_aura'"))
    held = MC.our_auras(P, hi) if auras else {}
    active = {}
    for g, times in blows.items():
        by, seconds = defaultdict(set), sorted({int(t - lo / 1000) for t in times})
        for spell, rows in held.get(g, {}).items():
            for a, b in aura_up(rows):
                i, j = bisect.bisect_left(times, a), bisect.bisect_right(times, b)
                if i < j:   # the seconds of the first and the last blow under it, and every second with a blow between
                    for s in seconds[bisect.bisect_left(seconds, int(times[i] - lo / 1000)):bisect.bisect_right(seconds, int(times[j - 1] - lo / 1000))]:
                        by[s].add(spell)
        active[str(g)] = [[s, sorted(by.get(s, ()))] for s in seconds]
    casts = {str(g): [[round(sec(t), 3), s] for t, s, _, _ in MC.our_casts(P, g, lo, hi, ("rotation", "heal", "cooldown", "item", "lust"))
                      if isinstance(s, int)] for g in key.members}
    potions = sorted({d["spell"] for _, _, d in db.rows(list(key.members), "consumable", "used", lo, hi, key.run)
                      if d.get("category") == "damage_potion" and d.get("spell")})
    return dict(label=key.label, log=False, places=intervals(bounds, end, False), order=[n for n, _, _ in bounds],
                wipes=sorted(wipes), members=[[str(g), m["spec"]] for g, m in sorted(key.members.items())], dmg=dict(dmg), active=active,
                casts=casts, potions=potions, recorded=[], names={}, auras=auras)


def labels(ctx):
    """{party: the name of its side}."""
    return {P: f"{P.db.label} {P.suffix}" if len(ctx.ours) > 1 else P.suffix for P in ctx.parties}


def read_key(path, run, instance, layout_path, label):
    """One key of an archive, read and cut into places."""
    layout = places.Layout(Path(layout_path))
    db = arc.Archive(f"{path}:{run}")
    key = next((k for k in db.keys(MC.SPEC_NAMES, layout.mode) if k.instance == instance), None)
    if key is None:
        raise MC.Fail(f"{path} run {run} holds no keystone of instance {instance} in {layout.name}")
    rows = db.read(key)
    side = places.Side(layout, rows.damage, [x for x in rows.taken if x.entry], rows.end)
    out = key_side(layout, path, key, rows, side)
    out["label"] = label or out["label"]
    return out


def key_side(layout, path, key, rows, side, read=None, db=None):
    """`ours_side` of one read key, its places the phases of its route as a log's are. `read`: its `phases.of_key`; `db`: the archive as an
    mplus-compare `Ours`."""
    read, _, why = read or phases.of_key(layout, path, key, rows, side)
    return ours_side(db or MC.Ours(str(path)), key, phases.bounds(read), rows.end, rows.wipes) | ({"unplaced": why} if why else {})


def submit_logs(pool, ctx, layout, **order):
    """The jobs of the sides of a context's reference and `--more-refs`."""
    refs = list(dict.fromkeys([ctx.ref.selector, *(r.selector for r in ctx.more_refs)]))
    return [pool.submit(ref_side, str(layout), r, str(ctx.ref.cache.dir), **order) for r in refs]


def submit_keys(pool, ctx, layout):
    """The jobs of the sides of every party of `--ours`."""
    return [pool.submit(read_key, str(P.db.path), P.run, P.instance, str(layout), label) for P, label in labels(ctx).items()]


def collect(ctx, dungeon=None):
    """(log sides, key sides), read in parallel."""
    layout = dungeon_file(ctx.ref, dungeon)
    count = len(ctx.parties) + len(ctx.more_refs) + 1
    with ProcessPoolExecutor(min(count, len(os.sched_getaffinity(0))), mp_context=multiprocessing.get_context("fork")) as pool:
        return [[j.result() for j in side] for side in (submit_logs(pool, ctx, layout), submit_keys(pool, ctx, layout))]


# ---------------------------------------------------------------- counting

class Book:
    """Spell names across the sides: the logs' ability lists first, the telemetry cache and DB2 SpellName for the rest. Melee is one
    name."""

    def __init__(self, sides):
        self.spells = MC.Spells(extra={int(i): n for s in sides for i, n in s["names"].items()}, db2=False)
        want = {x[1] for s in sides for kind in ("dmg", "casts") for v in s[kind].values() for x in v}
        want |= {x for s in sides for v in s["active"].values() for _, held in v for x in held}
        want |= {x for s in sides for x in (*s["recorded"], *s["potions"])}
        missing = want - set(self.spells.names) - {0, 1}
        if missing:
            table = spell_table()
            self.spells.names.update({i: table[i] for i in missing if table.get(i)})

    def name(self, spell):
        return "Melee" if spell in (0, 1) else self.spells.name(spell)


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


def cut(rows, a, b):
    """The rows [t, ...] in the order of t with a <= t < b."""
    return rows[bisect.bisect_left(rows, [a]):bisect.bisect_left(rows, [b])]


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
    book, specs, places_ = Book(logs + keys), both_specs(logs, keys), order_of(logs + keys)
    summary, detail, ratios = [], {}, []
    for place in places_:
        got = pairs(logs, keys, place, length)
        for spec in specs:
            sums, marked, lengths, used = [defaultdict(lambda: [0, 0]), defaultdict(lambda: [0, 0])], set(), [], [set(), set()]
            for j, k, ja, ka, n in got:
                who = of_spec(j, spec), of_spec(k, spec)
                if not all(who):
                    continue
                lengths.append(n)
                for i, (side, a) in enumerate(((j, ja), (k, ka))):
                    used[i].add(side["label"])
                    for g in who[i]:
                        for _, spell, amount, mark in cut(side["dmg"].get(g, []), a, a + n):
                            name = book.name(spell)
                            x = sums[i][name]
                            x[0] += amount
                            x[1] += 1
                            if mark:
                                marked.add(name)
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
    book = Book(logs + keys)
    spells = {s for x in logs for s in x["recorded"]} | {s for k in keys for v in k["active"].values() for _, held in v for s in held}
    # one buff for the potions and one for the raid haste: the sides drink and cast different ones
    one = lambda n: POTION if n in POTIONS else HASTE if n in HASTES else n
    name = {s: one(book.name(s)) for s in sorted(spells)}
    recorded = {name[s] for x in logs for s in x["recorded"]}
    rows, unrecorded = [], set()
    for place in order_of(logs + keys):
        got = pairs(logs, keys, place, length)
        for spec in both_specs(logs, keys):
            secs, held = [0, 0], [Counter(), Counter()]
            for j, k, ja, ka, n in got:
                who = of_spec(j, spec), of_spec(k, spec)
                if not all(who):
                    continue
                for i, (side, a) in enumerate(((j, ja), (k, ka))):
                    for g in who[i]:
                        for _, up in cut(side["active"].get(g, []), int(a), a + n):
                            secs[i] += 1
                            held[i].update({name[s] for s in up})
            if not all(secs):
                continue
            unrecorded |= set(held[1]) - recorded
            for buff in sorted((set(held[0]) | set(held[1])) & recorded):
                r, o = held[0][buff] / secs[0], held[1][buff] / secs[1]
                if abs(r - o) >= UPTIME_GAP:
                    rows.append((place, spec, buff, r, o, "not in these windows of ours" if not held[1][buff] else "not in these windows of the logs" if not held[0][buff] else ""))
    at = order_of(logs + keys)
    ever = {name[s] for k in keys for v in k["active"].values() for _, held in v for s in held}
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


def uses(side, book, potions):
    """[(t, spec, what, spell name)] of a side, in the order of t."""
    out = []
    for g, spec in side["members"]:
        last = {}
        for t, spell in side["casts"].get(g, []):
            name = book.name(spell)
            if name in potions:
                who, what = spec, POTION
            elif name in HASTES:
                who, what = PARTY, HASTE
            elif name in MAJOR.get(spec, ()):
                who, what = spec, name
            else:
                continue
            if what not in last or t - last[what] >= USE_GAP_S:
                out.append((t, who, what, name))
            last[what] = t
    return sorted(out)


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
    potions = POTIONS | {book.name(s) for k in keys for s in k["potions"]}
    used = [uses(s, book, potions) for s in sides]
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


def sections(name, logs, keys, length=LENGTH_S):
    """One of NAMES as a section; it names the logs that have places without a start."""
    sec = one_section(name, logs, keys, length)
    return sec


def one_section(name, logs, keys, length):
    if name != "presses" and not keys:
        sec = MC.Section(name, f"{name}: not run")
        sec.notes.append("it compares our keys with the logs: no --ours party")
        return sec
    if name == "presses":
        return presses(logs, keys)[0]
    return (abilities if name == "abilities" else uptime)(logs, keys, length)[0]
