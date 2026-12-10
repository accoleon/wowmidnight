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
         and exits 1 on the first response RAWDIR lacks

The JSON holds every number of the text, unrounded and keyed by spell id (Warcraft Logs' table rows as they come):
damage_taken is table(dataType: DamageTaken, hostilityType: Friendlies, viewBy: Ability), one row per ability id
with every source merged (all melee is ability 1 "Melee"); its `amount` is the row's `total`, which includes absorbed
damage (`absorbed` = total - totalReduced), `hits` = hitCount + tickCount, and `players_hit` counts the row's
`targets`, a list Warcraft Logs cuts to 5 (`players_hit_capped`)."""
import base64, hashlib, json, os, sys, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
SIZE = 25


class CacheMiss(Exception):
    pass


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
    d = json.load(urllib.request.urlopen(r))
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
    return code, fid, d


def who(name, typ, icon):
    """A creature's name; a player as its spec icon (Class-Spec), so the JSON names no retail character."""
    return name if typ in (None, 'NPC', 'Boss', 'Pet') else (icon or typ)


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
        casts={str(aid): dict(name=names.get(aid), n=len(ts), t_s=ts) for aid, ts in sorted(casts.items())},
        ability_names={str(k): v for k, v in sorted(names.items())})
    return '\n'.join(out) + '\n', doc


def write(stem, text, doc):
    with open(stem + '.txt', 'w') as fh: fh.write(text)
    with open(stem + '.json', 'w') as fh: fh.write(json.dumps(doc, indent=1, ensure_ascii=False) + '\n')


def main(argv):
    if len(argv) == 2 and argv[0] == '--rebuild':
        stems = sorted(n[:-4] for n in os.listdir(HERE) if n.endswith('.txt') and n.split('-', 1)[0].isdigit())
        if not stems: sys.exit(f'no <encounter>-<name>.txt in {HERE}')
        for s in stems:
            enc = int(s.split('-', 1)[0])
            try:
                code, fid, d = fetch(enc, argv[1], cache_only=True)
            except CacheMiss as e:
                print(f'wclref: encounter {enc}: {e}', file=sys.stderr)
                sys.exit(1)
            write(os.path.join(HERE, s), *build(enc, code, fid, d))
            print(f'{s}.txt, {s}.json')
        return
    if len(argv) not in (2, 3) or not argv[0].isdigit():
        sys.exit(__doc__.split('\n\n')[1])
    enc, raw = int(argv[0]), argv[1]
    os.makedirs(raw, exist_ok=True)
    code, fid, d = fetch(enc, raw, cache_only=False)
    text, doc = build(enc, code, fid, d)
    if len(argv) == 3:
        write(argv[2], text, doc)
    else:
        sys.stdout.write(text)


if __name__ == '__main__':
    main(sys.argv[1:])
