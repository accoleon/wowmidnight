#!/usr/bin/env python3
"""The retail raid finder reference kill of one encounter, in 3-4 Warcraft Logs queries: the first page of the
encounter's character rankings (default order), the first ranked 25-player kill whose report holds no wipe of the
encounter before it, then that fight's damage taken by ability (k/s), damage done by target and by player spec,
enemy casts and phases. Every response is kept in RAWDIR and read from there on a later run, so a reference is
queried once. Credentials from ~/.config/wcl.env (never printed). Usage: wclref.py ENCOUNTER RAWDIR"""
import base64, hashlib, json, os, sys, urllib.request
ENC, RAW = int(sys.argv[1]), sys.argv[2]
os.makedirs(RAW, exist_ok=True)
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
def q(query, v):
    p = os.path.join(RAW, hashlib.sha256(json.dumps([query, v], sort_keys=True).encode()).hexdigest() + '.json')
    if os.path.exists(p): return json.load(open(p))
    r = urllib.request.Request('https://www.warcraftlogs.com/api/v2/client', data=json.dumps({'query': query, 'variables': v}).encode(),
        headers={'Authorization': 'Bearer ' + token(), 'Content-Type': 'application/json'})
    d = json.load(urllib.request.urlopen(r))
    if 'errors' in d: sys.exit(f"error {d['errors']}")
    json.dump(d, open(p, 'w'))
    return d
cr = q('query{worldData{encounter(id:%d){characterRankings(difficulty:1, metric:dps)}}}' % ENC, {})['data']['worldData']['encounter']['characterRankings']
tried = set()
for r in cr['rankings']:
    code, fid = r['report']['code'], r['report']['fightID']
    if r.get('size') != 25 or (code, fid) in tried: continue
    tried.add((code, fid))
    rep = q('query($c:String!){reportData{report(code:$c){fights{id encounterID difficulty kill startTime endTime}}}}', {'c': code})['data']['reportData']['report']
    pulls = [f for f in rep['fights'] if f['encounterID'] == ENC and f['difficulty'] == 1 and f['id'] <= fid]
    if any(not f['kill'] for f in pulls): continue
    break
else:
    sys.exit('no fitting kill on the first rankings page')
d = q('''query($c:String!,$f:[Int]!){reportData{report(code:$c){fights(fightIDs:$f){startTime endTime phaseTransitions{id startTime}}
  dt: table(fightIDs:$f, dataType:DamageTaken, hostilityType:Friendlies, viewBy:Ability)
  dd: table(fightIDs:$f, dataType:DamageDone, hostilityType:Friendlies, viewBy:Target)
  deaths: table(fightIDs:$f, dataType:Deaths)
  players: table(fightIDs:$f, dataType:DamageDone, hostilityType:Friendlies)
  casts: events(fightIDs:$f, dataType:Casts, hostilityType:Enemies, limit:5000){data}}}}''', {'c': code, 'f': [fid]})['data']['reportData']['report']
f = d['fights'][0]; dur = (f['endTime'] - f['startTime']) / 1000
ents = d['dt']['data']['entries']; tot = sum(e['total'] for e in ents)
print(f"reference {code}#{fid}: encounter {ENC}, raid finder, 25 players, kill {dur:.1f} s, no wipe before it; "
      f"phases at {[round((p['startTime']-f['startTime'])/1000,1) for p in f.get('phaseTransitions') or []]}; "
      f"raid damage taken {tot/dur/1e3:.0f} k/s; deaths {len(d['deaths']['data']['entries'])}")
dd = d['dd']['data']['entries']
print(f"  raid damage done {sum(e['total'] for e in dd)/dur/1e6:.2f} M/s by target:")
for e in sorted(dd, key=lambda e: -e['total'])[:10]: print(f"    {e.get('guid')} {e.get('name')}: {e['total']/1e6:.1f} M")
casts = {}
for ev in d['casts']['data']:
    if ev.get('type') == 'cast': casts.setdefault(ev['abilityGameID'], []).append(round((ev['timestamp'] - f['startTime']) / 1000, 1))
names = {e['guid']: e['name'] for e in ents}
for aid, ts in sorted(casts.items()): print(f"    cast {aid} {names.get(aid, '')}: n {len(ts)} {ts[:14]}")
pl = d['players']['data']['entries']
print(f"  damage done per player ({len(pl)}):")
for e in sorted(pl, key=lambda e: -e['total']): print(f"    {e.get('icon','?'):<26} {e['total']/dur/1e3:8.1f} k/s")
print(f"\nmedian damage taken per second by ability over 1 kills (0 where absent)")
for e in sorted(ents, key=lambda e: -e['total']): print(f"  {e['guid']:>8} {e['name']:<32} {e['total']/dur/1e3:8.1f} k/s  in 1/1")
