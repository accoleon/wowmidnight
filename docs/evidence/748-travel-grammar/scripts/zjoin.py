import json,sys,csv,collections,re
rows=json.load(open(sys.argv[1])); drop={}
for r in csv.DictReader(open(sys.argv[2]),delimiter='\t'):
    m=re.match(r'data_transit\.lua:(\d+)',r['src_line'] or '')
    if m: drop.setdefault(int(m.group(1)),r['reason'])
sys.path.insert(0,sys.argv[3]); 
exec(open(sys.argv[3]+'/zgrammar.py').read().split('by=collections')[0].split('rows=[]')[0].split('def verb')[0]) if False else None
src=open(sys.argv[3]+'/zgrammar.py').read(); exec(src[src.index('def verb'):src.index('by=collections')])
c=collections.defaultdict(collections.Counter)
for r in rows:
    if r['k']!='DROPPED': continue
    d=drop.get(r['n'],'(not in dropped.tsv)')
    c[(r['mode'],verb(r['title']))][re.sub(r'\d+','N',d)[:70]]+=1
for k,v in sorted(c.items(),key=lambda x:-sum(x[1].values())):
    print(k, sum(v.values())); [print('    ',n,why) for why,n in v.most_common(4)]
