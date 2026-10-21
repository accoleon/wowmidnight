# usage: name_match.py compiled-transit-edge-refs.tsv compiled-transit-ref-names.tsv
# edge-refs columns: edge id, kind, ref type (1 creature, 2 gameobject), ref id, title, source line
import sys,re,collections
names={(a,b):c for a,b,c in (l.rstrip('\n').split('\t',2) for l in open(sys.argv[2]) if l.count('\t')>=2)}
STOP=set('the a an to of and on in at inside building top tent travel teleport choose leave enter back from into up down downstairs upstairs room tell him her it ask'.split())
res=collections.Counter(); bad=[]
for l in open(sys.argv[1]):
    i,k,rt,ref,title,src=l.rstrip('\n').split('\t')
    nm=names.get((rt,ref),'?')
    if not title: res[(k,'untitled')]+=1; continue
    tw={w for w in re.findall(r"[a-z']+",title.lower().replace('\\n',' ')) if w not in STOP and len(w)>2}
    nw={w for w in re.findall(r"[a-z']+",nm.lower()) if w not in STOP and len(w)>2}
    ok=bool(tw&nw); res[(k,'name matches title' if ok else 'NO MATCH')]+=1
    if not ok: bad.append((k,rt,ref,nm,title[:70],src))
for k,v in sorted(res.items()): print('kind',k[0],k[1],v)
print()
for b in bad: print(' kind',b[0],'| ref',('npc' if b[1]=='1' else 'obj'),b[2],repr(b[3]),'| title',repr(b[4]),b[5])
