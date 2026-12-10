#!/usr/bin/env python3
"""Nek'zali the Soulcoiler (DungeonEncounter 3470): the client DB2 facts of every spell the encounter casts, one block
per spell (name, description, aura text, cast time, duration, effects with radius and period). Reads the DB2 files
through dev-tools/wowdb2; no game server, no network.
Usage: nekzali_spells.py [--dbc DIR] [SPELL_ID ...]"""
import json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
WOWDB2 = os.path.join(ROOT, 'dev-tools', 'wowdb2', 'bin', 'wowdb2')
SPELLS = [1284032, 1284033, 1284034, 1284103, 1284109, 1284110, 1285681, 1287301, 1287198, 1287426, 1287427, 1287434,
          1287533, 1288554, 1288772, 1288773, 1289683, 1289696, 1289855, 1289902, 1290001, 1290003, 1290322, 1290390,
          1292034, 1292036, 1292248, 1292315, 1292899, 1293211, 1293664, 1294729, 1294742, 1294846, 1294933, 1295085,
          1295124, 1295196, 1295397, 1295585, 1295586, 1299673, 1305421, 1306178, 1307898, 1307939]
DIFFICULTY = {0: 'any', 14: 'normal', 15: 'heroic', 16: 'mythic', 17: 'raid finder'}


def db(dbc, *args):
    out = subprocess.run([WOWDB2, '--dbc', dbc, '--json', *args], capture_output=True, text=True)
    if out.returncode != 0:
        return None
    try:
        return json.loads(out.stdout)
    except json.JSONDecodeError:
        return None


def main():
    argv = sys.argv[1:]
    dbc = '/home/accoleon/wowmidnight/data/dbc/enUS'
    if argv[:1] == ['--dbc']:
        dbc, argv = argv[1], argv[2:]
    ids = [int(a) for a in argv] or SPELLS
    cast, dur, rad = {}, {}, {}
    for sid in ids:
        name = (db(dbc, 'get', 'SpellName', '--id', str(sid)) or {}).get('Name', '?')
        sp = db(dbc, 'get', 'Spell', '--id', str(sid)) or {}
        print(f'== {sid} {name}')
        for key, label in (('Field3', 'description'), ('Field4', 'aura')):
            if sp.get(key):
                print(f'   {label}: {sp[key]}')
        for m in db(dbc, 'find', 'SpellMisc', '--where', f'SpellID={sid}') or []:
            ci, di = m['CastingTimeIndex'], m['DurationIndex']
            if ci not in cast:
                cast[ci] = (db(dbc, 'get', 'SpellCastTimes', '--id', str(ci)) or {}).get('Base', 0)
            if di not in dur:
                dur[di] = (db(dbc, 'get', 'SpellDuration', '--id', str(di)) or {}).get('Duration', 0)
            print(f"   misc[{DIFFICULTY.get(m['DifficultyID'], m['DifficultyID'])}]: cast {cast[ci]} ms, duration {dur[di]} ms, "
                  f"speed {m['Speed']}, launch delay {m['LaunchDelay']}, min duration {m['MinDuration']}, school {m['SchoolMask']}")
        for e in sorted(db(dbc, 'find', 'SpellEffect', '--where', f'SpellID={sid}') or [], key=lambda e: (e.get('DifficultyID', 0), e.get('EffectIndex', 0))):
            radii = []
            for k in ('EffectRadiusIndex1', 'EffectRadiusIndex2'):
                ri = e.get(k)
                if ri:
                    if ri not in rad:
                        rad[ri] = (db(dbc, 'get', 'SpellRadius', '--id', str(ri)) or {}).get('Radius')
                    radii.append(rad[ri])
            fields = {k: e[k] for k in ('Effect', 'EffectAura', 'EffectAuraPeriod', 'EffectBasePoints', 'EffectTriggerSpell',
                                        'EffectMiscValue1', 'ImplicitTarget1', 'ImplicitTarget2') if e.get(k)}
            print(f"   effect {e.get('EffectIndex', 0)} [{DIFFICULTY.get(e.get('DifficultyID', 0), e.get('DifficultyID'))}]: {fields}"
                  + (f' radius {radii}' if radii else ''))


if __name__ == '__main__':
    main()
