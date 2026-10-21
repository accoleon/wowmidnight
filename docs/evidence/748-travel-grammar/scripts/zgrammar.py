import re,sys,collections,json
lua,edges=sys.argv[1],sys.argv[2]
# kinds per source line from the compiled edges file
kinds=collections.defaultdict(set)
for l in open(edges,encoding='utf-8',errors='replace'):
    m=re.match(r"\((\d+),(\d+),.*?'data_transit\.lua:(\d+)'",l)
    if m: kinds[int(m.group(3))].add(int(m.group(2)))
KN={1:'portal-obj',2:'spellclick',3:'areatrigger',4:'gossip',5:'ship',6:'zeppelin',7:'tram',9:'item',10:'entrance',11:'taxi',12:'walk12',13:'walk13'}
rows=[]
for n,l in enumerate(open(lua,encoding='utf-8',errors='replace'),1):
    s=l.strip()
    if s.startswith('--'): continue
    for q in re.findall(r"\"((?:[^\"\\]|\\.)*)\"",s):
        if not re.search(r' -(to|x)- ',q): continue
        tags=dict(re.findall(r'\{([a-z_]+):([^}]*)\}',q))
        op=re.search(r' -(to|x)- ',q).group(1)
        title=re.sub(r'\|c[0-9a-fA-F]{8}|\|r|\\"','',tags.get('title') or tags.get('title_atob') or tags.get('title_btoa') or '')
        rows.append(dict(n=n,op=op,mode=tags.get('mode','-'),title=title,cond='cond' in tags,fac=tags.get('fac',''),tpl=tags.get('template',''),
                         src=q.split(' ')[0],dst=q.split(' -'+op+'- ')[1].split(' ')[0] if ' -'+op+'- ' in q else '',
                         k=','.join(KN.get(k,str(k)) for k in sorted(kinds.get(n,()))) or 'DROPPED'))
def verb(t):
    t=t.strip()
    if not t: return '(no title)'
    for pat,name in [(r'^(Click|Right-click)\b.*\b(Portal|Rift|Gateway|Waygate|Teleport(er)?|Orb|Beacon|Translocat|Crystal|Rune|Pad|Stone|Circle)','Click <portal-like object>'),
                     (r'^(Click|Right-click)\b','Click <other thing>'),
                     (r'^Talk to\b','Talk to <NPC>'),(r'^(Speak|Ask)\b','Talk to <NPC>'),
                     (r'^Use\b','Use <item/ability/object>'),(r'^(Walk|Run|Go|Step|Enter|Jump|Swim|Fly|Climb|Descend|Follow|Head)\b','Walk/enter/jump'),
                     (r'^(Take|Ride|Board)\b','Take/ride/board'),(r'^(Interact|Touch|Open|Pull|Activate|Stand)\b','Interact <object>')]:
        if re.search(pat,t,re.I): return name
    return 'other: '+t.split()[0]
by=collections.defaultdict(list)
for r in rows: by[(r['mode'],verb(r['title']))].append(r)
print(f"{len(rows)} travel lines\n")
for (mode,v),rs in sorted(by.items(),key=lambda x:-len(x[1])):
    kc=collections.Counter(r['k'] for r in rs)
    print(f"== mode:{mode:8} | {v:30} | {len(rs):4} lines | compiled as: {dict(kc.most_common(5))}")
    seen=set()
    for r in rs:
        key=r['title'][:25]
        if key in seen: continue
        seen.add(key)
        print(f"     L{r['n']:<5} {r['src'][:28]:28} -> {r['dst'][:26]:26} {r['op']}  '{r['title'][:80]}' [{r['k']}]")
        if len(seen)>=5: break
json.dump(rows,open(sys.argv[3],'w'))
