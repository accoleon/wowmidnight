# usage: guide_classify.py guide-travel-lines.txt  -> verb/noun/directive classes with one example each
import re,sys,collections
c=collections.Counter(); ex={}; dirs=collections.Counter()
for l in open(sys.argv[1],errors='replace'):
    f,n,body=l.split(':',2); body=body.strip()
    ds=tuple(sorted(set(re.findall(r'\|([a-z_]+)',body))))
    for d in ds: dirs[d]+=1
    verb=body.split('|')[0].strip().split()[0].lower()
    noun=next((w for w in ['portal','teleport','zeppelin','boat','ship','tram','gateway','waystone','translocat','rift','flight','hearth'] if w in body.lower()),'-')
    k=(verb,noun,ds); c[k]+=1; ex.setdefault(k,(f,n,body[:150]))
print('directives on travel lines:',dict(dirs.most_common(20)),'\n')
for k,n in c.most_common():
    print(f"{n:4} {k[0]:6} {k[1]:10} |{'|'.join(k[2])}\n       e.g. {ex[k][0]}:{ex[k][1]}  {ex[k][2]}")
