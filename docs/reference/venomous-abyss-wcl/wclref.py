#!/usr/bin/env python3
"""The retail raid finder reference kill of one encounter, in 3-4 Warcraft Logs queries: the first page of the
encounter's character rankings (default order), the first ranked 25-player kill whose report holds no wipe of the
encounter before it, then that fight's damage taken by ability (k/s), damage done by target and by player spec,
enemy casts and phases. Every response is kept in RAWDIR and read from there on a later run, so a reference is
queried once. Credentials from ~/.config/wcl.env (never printed).

Usage: wclref.py ENCOUNTER RAWDIR [OUT_STEM]
         prints the text; with OUT_STEM writes OUT_STEM.txt and OUT_STEM.json instead
       wclref.py --rebuild RAWDIR
         rewrites every <encounter>-<name>.txt and .json beside this script from RAWDIR alone; it sends no query
         and lists the encounters whose responses RAWDIR lacks (their files stay as they are; exit 1)
       wclref.py --fetch-all RAWDIR [PAUSE_S]
         queries what the references without player data lack (default 30 s between encounters), rewrites them,
         and stops with the Retry-After on the first HTTP 429, naming the encounters still missing

The JSON holds every number of the text, unrounded and keyed by spell id (Warcraft Logs' table rows as they come):
damage_taken is table(dataType: DamageTaken, hostilityType: Friendlies, viewBy: Ability), one row per ability id
with every source merged (all melee is ability 1 "Melee"); its `amount` is the row's `total`, which includes absorbed
damage (`absorbed` = total - totalReduced), `hits` = hitCount + tickCount, and `players_hit` counts the row's
`targets`, a list Warcraft Logs cuts to 5 (`players_hit_capped`).

`players` lists the 25 players of the kill (name, spec icon, role from the spec, item level; damage_done, healing_done and
damage_taken as amount and per_s over `table_duration_s`, the tables' totalTime) with `cooldown_casts` counted from the
friendly cast events (the Casts table cuts each player's ability list): spell id -> name, n, cooldown_s. A spell is a
cooldown when its own DB2 SpellCooldowns row (DifficultyID 0) has max(RecoveryTime, CategoryRecoveryTime) >= 60 s; a spell
with no row counts when every spell of its name has such a row."""
import base64, hashlib, json, os, statistics, sys, time, urllib.error, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
SIZE = 25
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
COOLDOWN_MS = 60000   # a spell is a cooldown when its own DB2 row recovers in this long or longer
# role of a player from the spec (Warcraft Logs' icon spelling); every other spec is damage
TANKS = {'Warrior-Protection', 'Paladin-Protection', 'DeathKnight-Blood', 'DemonHunter-Vengeance', 'Druid-Guardian',
         'Monk-Brewmaster'}
HEALERS = {'Priest-Holy', 'Priest-Discipline', 'Paladin-Holy', 'Shaman-Restoration', 'Druid-Restoration', 'Monk-Mistweaver',
           'Evoker-Preservation'}
# the per-fight queries; the strings are the cache keys of the responses already stored, so they never change
TABLE_QUERY = 'query($c:String!,$f:[Int]!){reportData{report(code:$c){table(dataType:%s, fightIDs:$f)}}}'
TABLES = ('Healing', 'DamageDone', 'DamageTaken', 'Casts')
CAST_EVENTS = ('query($c:String!,$f:[Int]!,$s:Float){reportData{report(code:$c){events(dataType:Casts, hostilityType:Friendlies, '
               'fightIDs:$f, startTime:$s, limit:10000){data nextPageTimestamp}}}}')
ACTORS = 'query($c:String!){reportData{report(code:$c){masterData{actors(type:"Player"){id name subType}}}}}'


class CacheMiss(Exception):
    pass


class RateLimited(Exception):
    """Warcraft Logs answered HTTP 429; `wait` is its Retry-After in seconds (None when it sent none)."""
    def __init__(self, wait):
        super().__init__(f'HTTP 429 from Warcraft Logs, Retry-After {wait} s' if wait is not None else 'HTTP 429 from Warcraft Logs')
        self.wait = wait


def role_of(spec):
    return 'tank' if spec in TANKS else 'healer' if spec in HEALERS else 'dps'


class Cooldowns:
    """Cooldown milliseconds of a spell from DB2 (SpellCooldowns, DifficultyID 0): the larger of RecoveryTime and
    CategoryRecoveryTime of its own row. A spell with no row takes the cooldown of the spells of its name when every
    one of them has a row of COOLDOWN_MS or more; otherwise 0."""

    def __init__(self):
        sys.path.insert(0, os.path.join(ROOT, 'dev-tools', 'wowdb2'))
        import wowdb2
        data = os.environ.get('WOWDB2_DATA_DIR') or os.path.join(ROOT, 'data', 'dbc', 'enUS')
        if not os.path.isdir(data): sys.exit(f'wclref: no DB2 directory {data} (WOWDB2_DATA_DIR names one)')
        self.cd = {}
        for r in wowdb2.open_table('SpellCooldowns', directory=data).find(DifficultyID=0):
            self.cd[r.parent_id] = max(self.cd.get(r.parent_id, 0), r['RecoveryTime'], r['CategoryRecoveryTime'])
        self.names = {k: r['Name'] for k, r in wowdb2.open_table('SpellName', directory=data).by_id.items()}
        self.by_name = {}
        for sid, ms in self.cd.items():
            n = self.names.get(sid)
            if n: self.by_name.setdefault(n, []).append(ms)

    def ms(self, sid):
        if sid in self.cd: return self.cd[sid]
        rows = self.by_name.get(self.names.get(sid), [])
        return max(rows) if rows and min(rows) >= COOLDOWN_MS else 0


_t = None
def token():
    global _t
    if not _t:
        env = dict(l.strip().split('=', 1) for l in open(os.path.expanduser('~/.config/wcl.env')) if '=' in l and not l.startswith('#'))
        cid, sec = env['WCL_ID'].strip('"\''), env['WCL_SECRET'].strip('"\'')
        r = urllib.request.Request('https://www.warcraftlogs.com/oauth/token', data=b'grant_type=client_credentials',
            headers={'Authorization': 'Basic ' + base64.b64encode(f'{cid}:{sec}'.encode()).decode()})
        _t = json.load(urllib.request.urlopen(r))['access_token']
    return _t


def q(raw, query, v, cache_only):
    p = os.path.join(raw, hashlib.sha256(json.dumps([query, v], sort_keys=True).encode()).hexdigest() + '.json')
    if os.path.exists(p): return json.load(open(p))
    if cache_only: raise CacheMiss(f'{p} is not cached')
    r = urllib.request.Request('https://www.warcraftlogs.com/api/v2/client', data=json.dumps({'query': query, 'variables': v}).encode(),
        headers={'Authorization': 'Bearer ' + token(), 'Content-Type': 'application/json'})
    try:
        d = json.load(urllib.request.urlopen(r))
    except urllib.error.HTTPError as e:
        if e.code != 429: raise
        wait = e.headers.get('Retry-After')
        raise RateLimited(int(wait) if wait and wait.isdigit() else None)
    if 'errors' in d: sys.exit(f"error {d['errors']}")
    json.dump(d, open(p, 'w'))
    return d


def fetch(enc, raw, cache_only):
    """(report code, fight id, report data) of the reference kill."""
    cr = q(raw, 'query{worldData{encounter(id:%d){characterRankings(difficulty:1, metric:dps)}}}' % enc, {},
           cache_only)['data']['worldData']['encounter']['characterRankings']
    tried = set()
    for r in cr['rankings']:
        code, fid = r['report']['code'], r['report']['fightID']
        if r.get('size') != SIZE or (code, fid) in tried: continue
        tried.add((code, fid))
        rep = q(raw, 'query($c:String!){reportData{report(code:$c){fights{id encounterID difficulty kill startTime endTime}}}}',
                {'c': code}, cache_only)['data']['reportData']['report']
        pulls = [f for f in rep['fights'] if f['encounterID'] == enc and f['difficulty'] == 1 and f['id'] <= fid]
        if any(not f['kill'] for f in pulls): continue
        break
    else:
        sys.exit('no fitting kill on the first rankings page')
    d = q(raw, '''query($c:String!,$f:[Int]!){reportData{report(code:$c){fights(fightIDs:$f){startTime endTime phaseTransitions{id startTime}}
  dt: table(fightIDs:$f, dataType:DamageTaken, hostilityType:Friendlies, viewBy:Ability)
  dd: table(fightIDs:$f, dataType:DamageDone, hostilityType:Friendlies, viewBy:Target)
  deaths: table(fightIDs:$f, dataType:Deaths)
  players: table(fightIDs:$f, dataType:DamageDone, hostilityType:Friendlies)
  casts: events(fightIDs:$f, dataType:Casts, hostilityType:Enemies, limit:5000){data}}}}''', {'c': code, 'f': [fid]},
          cache_only)['data']['reportData']['report']
    d['tables'] = {dt: q(raw, TABLE_QUERY % dt, {'c': code, 'f': [fid]}, cache_only)['data']['reportData']['report']['table']['data']
                   for dt in TABLES}
    events, start = [], None
    while True:
        e = q(raw, CAST_EVENTS, {'c': code, 'f': [fid], 's': start}, cache_only)['data']['reportData']['report']['events']
        events += e['data']
        start = e.get('nextPageTimestamp')
        if not start: break
    d['cast_events'] = events
    d['actors'] = q(raw, ACTORS, {'c': code}, cache_only)['data']['reportData']['report']['masterData']['actors']
    return code, fid, d


def players_of(d, cooldowns):
    """(duration s, players): per player the spec, role, item level, damage done, healing done and damage taken (amount
    and per second over the tables' totalTime) and the cooldown casts counted from the friendly cast events (the Casts
    table cuts each player's ability list)."""
    t = d['tables']
    dur = t['Healing']['totalTime'] / 1000
    ident = {}   # table id -> name, spec icon, item level
    actors = {a['id'] for a in d['actors']}   # the report's players: the tables also list pets and other units
    for dt in TABLES[:3]:
        for e in t[dt]['entries']:
            if e['id'] not in actors: continue
            i = ident.setdefault(e['id'], dict(name=e['name'], spec=e.get('icon'), ilvl=e.get('itemLevel')))
            i['spec'] = i['spec'] or e.get('icon')
            i['ilvl'] = i['ilvl'] or e.get('itemLevel')
    ability = {a['guid']: a['name'] for dt in TABLES for e in t[dt]['entries'] for a in e.get('abilities', []) if a.get('name')}
    casts = {}
    for ev in d['cast_events']:
        if ev.get('type') == 'cast' and ev.get('sourceID') in ident:
            c = casts.setdefault(ev['sourceID'], {})
            c[ev['abilityGameID']] = c.get(ev['abilityGameID'], 0) + 1
    totals = {dt: {e['id']: e['total'] for e in t[dt]['entries']} for dt in TABLES[:3]}
    rows = []
    for pid, i in sorted(ident.items(), key=lambda kv: -totals['DamageDone'].get(kv[0], 0)):
        row = dict(name=i['name'], spec=i['spec'], role=role_of(i['spec']), item_level=i['ilvl'])
        for k, dt in (('damage_done', 'DamageDone'), ('healing_done', 'Healing'), ('damage_taken', 'DamageTaken')):
            row[k] = dict(amount=totals[dt].get(pid, 0), per_s=totals[dt].get(pid, 0) / dur)
        row['cooldown_casts'] = {str(sid): dict(name=cooldowns.names.get(sid) or ability.get(sid) or str(sid), n=n,
                                                cooldown_s=cooldowns.ms(sid) / 1000)
                                 for sid, n in sorted(casts.get(pid, {}).items()) if cooldowns.ms(sid) >= COOLDOWN_MS}
        rows.append(row)
    return dur, rows


def who(name, typ, icon):
    """A creature's name; a player as its spec icon (Class-Spec): the damage-taken sources name no player."""
    return name if typ in (None, 'NPC', 'Boss', 'Pet') else (icon or typ)


_cooldowns = None
def cooldowns():
    global _cooldowns
    _cooldowns = _cooldowns or Cooldowns()
    return _cooldowns


def player_text(dur, players):
    """The per-role and per-spec lines of the text: players, summed and median k/s of damage done, healing done and damage taken."""
    k = lambda rows, key, f: f(r[key]['per_s'] for r in rows) / 1e3
    out = [f"\nper role over {len(players)} players, {dur:.1f} s (summed k/s)"]
    for role in ('tank', 'healer', 'dps'):
        rows = [p for p in players if p['role'] == role]
        out.append(f"  {role:<7} {len(rows):>2} players  damage {k(rows, 'damage_done', sum):8.1f}  healing {k(rows, 'healing_done', sum):8.1f}"
                   f"  taken {k(rows, 'damage_taken', sum):8.1f}")
    out.append("per spec (median k/s per player), median item level "
               f"{statistics.median([p['item_level'] for p in players if p['item_level']] or [0]):.1f}")
    for spec in sorted({p['spec'] for p in players}, key=lambda s: (('tank', 'healer', 'dps').index(role_of(s)), s)):
        rows = [p for p in players if p['spec'] == spec]
        out.append(f"  {spec:<24} {len(rows):>2}  damage {k(rows, 'damage_done', statistics.median):8.1f}  healing "
                   f"{k(rows, 'healing_done', statistics.median):8.1f}  taken {k(rows, 'damage_taken', statistics.median):8.1f}")
    return out


def build(enc, code, fid, d):
    """(text, json document) of one reference kill."""
    out = []
    f = d['fights'][0]; dur = (f['endTime'] - f['startTime']) / 1000
    ents = d['dt']['data']['entries']; tot = sum(e['total'] for e in ents)
    phases = [dict(id=p['id'], t_s=(p['startTime'] - f['startTime']) / 1000) for p in f.get('phaseTransitions') or []]
    deaths = len(d['deaths']['data']['entries'])
    out.append(f"reference {code}#{fid}: encounter {enc}, raid finder, {SIZE} players, kill {dur:.1f} s, no wipe before it; "
               f"phases at {[round(p['t_s'], 1) for p in phases]}; "
               f"raid damage taken {tot/dur/1e3:.0f} k/s; deaths {deaths}")
    dd = d['dd']['data']['entries']
    out.append(f"  raid damage done {sum(e['total'] for e in dd)/dur/1e6:.2f} M/s by target:")
    for e in sorted(dd, key=lambda e: -e['total'])[:10]: out.append(f"    {e.get('guid')} {e.get('name')}: {e['total']/1e6:.1f} M")
    casts = {}
    for ev in d['casts']['data']:
        if ev.get('type') == 'cast': casts.setdefault(ev['abilityGameID'], []).append(round((ev['timestamp'] - f['startTime']) / 1000, 1))
    names = {e['guid']: e['name'] for e in ents}
    for aid, ts in sorted(casts.items()): out.append(f"    cast {aid} {names.get(aid, '')}: n {len(ts)} {ts[:14]}")
    pl = d['players']['data']['entries']
    out.append(f"  damage done per player ({len(pl)}):")
    for e in sorted(pl, key=lambda e: -e['total']): out.append(f"    {e.get('icon','?'):<26} {e['total']/dur/1e3:8.1f} k/s")
    tdur, players = players_of(d, cooldowns())
    out += player_text(tdur, players)
    out.append(f"\nmedian damage taken per second by ability over 1 kills (0 where absent)")
    for e in sorted(ents, key=lambda e: -e['total']): out.append(f"  {e['guid']:>8} {e['name']:<32} {e['total']/dur/1e3:8.1f} k/s  in 1/1")
    doc = dict(
        encounter_id=enc, difficulty='raid finder', wcl_difficulty=1, size=SIZE, report=code, fight=fid,
        duration_s=dur, phases=phases, deaths=deaths,
        damage_taken=dict(amount=tot, per_s=tot / dur, by_spell={str(e['guid']): dict(
            name=e['name'], amount=e['total'], absorbed=e['total'] - e.get('totalReduced', e['total']), per_s=e['total'] / dur,
            hits=e.get('hitCount', 0) + e.get('tickCount', 0), misses=e.get('missCount', 0) + e.get('tickMissCount', 0),
            players_hit=len(e.get('targets') or []), players_hit_capped=len(e.get('targets') or []) >= 5,
            source=', '.join(dict.fromkeys(who(s.get('name'), s.get('type'), s.get('icon')) for s in e.get('sources') or [])) or
            who(e.get('actorName'), e.get('actorType'), e.get('actorIcon')))
            for e in sorted(ents, key=lambda e: -e['total'])}),
        damage_done=dict(
            amount=sum(e['total'] for e in dd), per_s=sum(e['total'] for e in dd) / dur,
            targets=[dict(entry=e.get('guid'), name=who(e.get('name'), e.get('type'), e.get('icon')), type=e.get('type'), amount=e['total'], per_s=e['total'] / dur)
                     for e in sorted(dd, key=lambda e: -e['total'])],
            players=[dict(spec=e.get('icon', '?'), type=e.get('type'), amount=e['total'], per_s=e['total'] / dur)
                     for e in sorted(pl, key=lambda e: -e['total'])]),
        table_duration_s=tdur, median_item_level=statistics.median([p['item_level'] for p in players if p['item_level']] or [0]),
        players=players,
        casts={str(aid): dict(name=names.get(aid), n=len(ts), t_s=ts) for aid, ts in sorted(casts.items())},
        ability_names={str(k): v for k, v in sorted(names.items())})
    return '\n'.join(out) + '\n', doc


def write(stem, text, doc):
    with open(stem + '.txt', 'w') as fh: fh.write(text)
    with open(stem + '.json', 'w') as fh: fh.write(json.dumps(doc, indent=1, ensure_ascii=False) + '\n')


def stems():
    found = sorted(n[:-4] for n in os.listdir(HERE) if n.endswith('.txt') and n.split('-', 1)[0].isdigit())
    if not found: sys.exit(f'no <encounter>-<name>.txt in {HERE}')
    return found


def main(argv):
    if len(argv) == 2 and argv[0] == '--rebuild':
        missing = []
        for s in stems():
            enc = int(s.split('-', 1)[0])
            try:
                code, fid, d = fetch(enc, argv[1], cache_only=True)
            except CacheMiss as e:
                print(f'wclref: encounter {enc}: {e}', file=sys.stderr)
                missing.append(s)
                continue
            write(os.path.join(HERE, s), *build(enc, code, fid, d))
            print(f'{s}.txt, {s}.json')
        if missing:
            sys.exit(f"wclref: not rebuilt (responses missing from {argv[1]}): {', '.join(missing)}")
        return
    if len(argv) in (2, 3) and argv[0] == '--fetch-all':
        pause = int(argv[2]) if len(argv) == 3 else 30
        os.makedirs(argv[1], exist_ok=True)
        todo = [s for s in stems() if 'players' not in json.load(open(os.path.join(HERE, s + '.json')))]
        for n, s in enumerate(todo):
            enc = int(s.split('-', 1)[0])
            try:
                code, fid, d = fetch(enc, argv[1], cache_only=False)
            except RateLimited as e:
                sys.exit(f"wclref: {e}; still without the player data: {', '.join(todo[n:])}")
            write(os.path.join(HERE, s), *build(enc, code, fid, d))
            print(f'{s}.txt, {s}.json', flush=True)
            if n + 1 < len(todo): time.sleep(pause)
        return
    if len(argv) not in (2, 3) or not argv[0].isdigit():
        sys.exit(__doc__.split('\n\n')[1])
    enc, raw = int(argv[0]), argv[1]
    os.makedirs(raw, exist_ok=True)
    try:
        code, fid, d = fetch(enc, raw, cache_only=False)
    except RateLimited as e:
        sys.exit(f'wclref: {e}')
    text, doc = build(enc, code, fid, d)
    if len(argv) == 3:
        write(argv[2], text, doc)
    else:
        sys.stdout.write(text)


if __name__ == '__main__':
    main(sys.argv[1:])
