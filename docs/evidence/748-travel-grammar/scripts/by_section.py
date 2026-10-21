# usage: by_section.py transit-lines.json compiler-dropped.tsv scripts/sections.txt -> compiled/dropped per expansion block
import json,sys,csv,re,collections,bisect
rows=json.load(open(sys.argv[1]))
drop={int(m.group(1)):r['reason'] for r in csv.DictReader(open(sys.argv[2]),delimiter='\t') for m in [re.match(r'data_transit\.lua:(\d+)',r['src_line'] or '')] if m}
secs=[(int(a),b) for a,b in (l.strip().split(':',1) for l in open(sys.argv[3]))]; starts=[s for s,_ in secs]
t=collections.defaultdict(collections.Counter)
for r in rows:
    name=secs[bisect.bisect_right(starts,r['n'])-1][1]; d=drop.get(r['n'],'')
    st='compiled' if r['k']!='DROPPED' else 'no-object' if 'near source' in d else 'gate-false' if 'constant false' in d else 'other-drop'
    t[name][st]+=1
print(f"{'section':32} {'lines':>5} {'compiled':>8} {'no-object':>9} {'gate-false':>10} {'other':>5}")
for _,s in secs:
    c=t[s]
    if c: print(f"{s:32} {sum(c.values()):5} {c['compiled']:8} {c['no-object']:9} {c['gate-false']:10} {c['other-drop']:5}")
